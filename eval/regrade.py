"""
Re-grade a finished experiment with the current judge, WITHOUT regenerating anything.

Why: Experiment 1's judge (v1) decided "added content" by comparing with the answer
key instead of the students' notes, so genuine student details counted as made up.
The system outputs were saved, so they can be graded again with judge v2 for a few
cents. Nothing in the original run folder is changed; results go to a sub-folder.

    python eval/regrade.py eval/runs/E1-20261015-2152 --effort high
    python eval/regrade.py eval/runs/E1-20261015-2152 --effort low
    python eval/regrade.py eval/runs/E1-20261015-2152 --agreement   (compare the two)
"""
import argparse
import json
import re
import statistics as st
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "eval"))
import experiment_1 as E  # noqa: E402

FILE = re.compile(r"w(\d)-r(\d)-(baseline|pipeline)\.json$")


def unit_lookup(units):
    return {(u["author"], u["text"]): u for u in units.values()}


def regrade(run_dir: Path, effort: str, fake=False, workers=8):
    llm, split, _, _ = E.fake_engines() if fake else E.real_engines_light()
    tag = "high" if effort in (None, "", "high") else effort
    out_dir = run_dir / f"regraded-{tag}"
    out_dir.mkdir(exist_ok=True)
    jobs = []
    for f in sorted(run_dir.glob("w*-r*-*.json")):
        m = FILE.search(f.name)
        if m:
            jobs.append((int(m.group(1)), int(m.group(2)), m.group(3), f))
    cache = {}

    def week(wk):
        if wk not in cache:
            gold, smap, notes = E.load_week(wk)
            cache[wk] = (gold, smap, notes, E.build_units(smap, split))
        return cache[wk]

    for wk in {j[0] for j in jobs}:
        week(wk)   # build units once, in the main thread (spaCy)

    def one(job):
        try:
            return one_inner(job)
        except Exception as e:
            print(f"  w{job[0]} r{job[1]} {job[2]:8} FAILED: {type(e).__name__}: {str(e)[:200]}", flush=True)
            return {"week": job[0], "run": job[1], "system": job[2], "error": f"{type(e).__name__}: {e}"}

    def one_inner(job):
        wk, run, system, f = job
        gold, smap, notes, units = cache[wk]
        E.ALL_LINES[:] = [l for s in E.STUDENTS for l in smap["students"][s]["lines"]]
        d = json.loads(f.read_text())
        out = d["output"]
        sents = [c["text"] for c in out["shown"]] if system == "pipeline" else E.split_output(out["text"], split)
        graded = E.judge(llm, gold, sents, notes, effort=None if tag == "high" else tag)
        rec = {"week": wk, "run": run, "system": system, **E.score(gold, graded)}
        if system == "pipeline":
            look = unit_lookup(units)
            pairs = [{"a": look.get((c["a_by"], c["a"])), "b": look.get((c["b_by"], c["b"]))} for c in d.get("conflicts", [])]
            pairs = [p for p in pairs if p["a"] and p["b"]]
            rec.update(E.score_pipeline(gold, {**out, "conflicts": pairs}, units, graded))
        (out_dir / f.name).write_text(json.dumps({"graded": graded, "score": rec}, indent=1, ensure_ascii=False, default=str))
        print(f"  w{wk} r{run} {system:8} facts {rec['facts_present']}/{rec['facts_total']} extra {rec['extra']}/{rec['sentences']} "
              f"leak {rec['personal_leaked']}/{rec['personal_total']} {list(rec['contradictions'].values())}", flush=True)
        return rec

    with ThreadPoolExecutor(1 if fake else workers) as ex:
        recs = list(ex.map(one, jobs))
    usage = getattr(llm, "usage_log", [])
    cost = sum(u.get("prompt_tokens", 0) * 0.15e-6 + u.get("completion_tokens", 0) * 0.60e-6 for u in usage)
    failed = [r for r in recs if "error" in r]
    recs = [r for r in recs if "error" not in r]
    summary = summarise(recs)
    summary["failed_outputs"] = [f"w{r['week']} r{r['run']} {r['system']}: {r['error'][:120]}" for r in failed]
    (out_dir / "SUMMARY.json").write_text(json.dumps({"effort": tag, "judge_version": E.JUDGE_VERSION,
                                                      "cost_usd": round(cost, 4), "summary": summary,
                                                      "records": recs}, indent=1, default=str))
    print(f"\nRe-graded {len(recs)} outputs with judge v{E.JUDGE_VERSION} (effort {tag}), ~${cost:.3f}")
    print(json.dumps(summary, indent=1))
    return out_dir


def summarise(recs):
    out = {}
    for system in ("baseline", "pipeline"):
        rs = [r for r in recs if r["system"] == system]
        if not rs:
            continue
        tot = lambda k: sum(r[k] for r in rs)
        c = {"both kept": 0, "right only": 0, "wrong only": 0, "dropped": 0}
        for r in rs:
            for v in r["contradictions"].values():
                c[v] += 1
        n_runs = len({r["run"] for r in rs})
        s = {"outputs": len(rs), "coverage": tot("facts_present") / tot("facts_total"),
             "gaps": tot("gaps_present") / tot("gaps_total"), "extra": tot("extra") / max(1, tot("sentences")),
             "leak": tot("personal_leaked") / max(1, tot("personal_total")),
             "contradictions_per_run": {k: v / n_runs for k, v in c.items()}}
        if system == "pipeline":
            s.update({"cite_precision": st.mean([r["cite_precision"] for r in rs if r.get("cite_precision") is not None]),
                      "cite_recall": st.mean([r["cite_recall"] for r in rs if r.get("cite_recall") is not None]),
                      "nli_e1_detected": sorted({f"w{r['week']}{c}" for r in rs for c in r["contradictions_detected"]}),
                      "nli_e1_true_pairs": f"{tot('conflicts_true')}/{tot('conflicts_flagged')}"})
        out[system] = s
    return out


def agreement(run_dir: Path):
    hi, lo = run_dir / "regraded-high", run_dir / "regraded-low"
    rows, fact_j, extra_a, sent_n = [], [], [], 0
    for f in sorted(hi.glob("w*-r*-*.json")):
        g = lo / f.name
        if not g.exists():
            continue
        a, b = json.loads(f.read_text())["graded"], json.loads(g.read_text())["graded"]
        pa = {x for s in a for x in s["facts"]}; pb = {x for s in b for x in s["facts"]}
        fact_j.append(len(pa & pb) / max(1, len(pa | pb)))
        for sa, sb in zip(a, b):
            extra_a.append(sa["extra"] == sb["extra"]); sent_n += 1
        rows.append(f"| {f.stem} | {len(pa)} | {len(pb)} | {fact_j[-1]:.2f} |")
    jm = st.mean(fact_j) if fact_j else 0
    em = st.mean(extra_a) if extra_a else 0
    choose = "low" if jm >= 0.95 and em >= 0.90 else "high"
    txt = "\n".join(["# Judge agreement: thinking high vs low", "",
                     f"Same saved outputs, judge v{E.JUDGE_VERSION}. {len(fact_j)} outputs, {sent_n} sentences.", "",
                     f"- Facts found per output, overlap (Jaccard), mean: **{jm:.3f}**",
                     f"- 'Added content' label, same answer: **{em:.1%}** of sentences",
                     f"- Decision rule: use low if overlap >= 0.95 and labels agree >= 90%. **Chosen: {choose}**", "",
                     "| Output | facts (high) | facts (low) | overlap |", "|---|---|---|---|"] + rows)
    (run_dir / "JUDGE-AGREEMENT.md").write_text(txt + "\n")
    (run_dir / "JUDGE-CHOICE.txt").write_text(choose)
    print(txt)
    return choose


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--effort", default="high")
    ap.add_argument("--agreement", action="store_true")
    ap.add_argument("--fake", action="store_true")
    a = ap.parse_args()
    rd = Path(a.run_dir)
    if not rd.is_absolute():
        rd = ROOT / rd
    if a.agreement:
        agreement(rd)
    else:
        regrade(rd, a.effort, a.fake)

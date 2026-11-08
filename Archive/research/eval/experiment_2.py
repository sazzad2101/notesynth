"""
Experiment 2 - Do the fixes work?  (same LLM outputs as Experiment 1, new checking)

Plain English: Experiment 1 showed two pipeline weaknesses: the fact-checker
withheld some TRUE sentences, and the disagreement detector raised many false
alarms and missed planted mistakes. Experiment 2 re-uses the exact sentences the
LLM wrote in Experiment 1 and only changes what happens AFTER the LLM, so any
difference is caused by the fixes and nothing else (an ablation).

Part A - fact-checker
  Every sentence the LLM wrote (shown or withheld in E1) is graded by the judge:
  is it grounded in what students wrote, or not? Then the fact-checker scores each
  sentence two ways: alone (E1) and with the previous line of the student's note
  as context (fix). The withhold threshold is TUNED ON WEEKS 1-2 ONLY and reported
  on weeks 3-4, so the test weeks are never used to choose it.

Part B - disagreement detector
  E1 detector (NLI only)  vs  new detector (skip headings, wider NLI net, then the
  LLM confirms "same subject and incompatible"). Scored with the fairer rule (v2).

Writes eval/runs/E2-<date>/RESULTS.md and details.json.
    python eval/experiment_2.py --e1 eval/runs/E1-20261015-2152 [--effort low]
"""
import argparse
import json
import re
import statistics as st
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "eval"))
import experiment_1 as E  # noqa: E402

DEV, TEST = (1, 2), (3, 4)
GRID = [round(x * 0.05, 2) for x in range(2, 19)]   # 0.10 ... 0.90
FILE = re.compile(r"w(\d)-r(\d)-pipeline\.json$")


def context_of(units):
    """Previous statement by the same student (the line before in their note)."""
    ids = list(units)
    ctx = {}
    for k, i in enumerate(ids):
        if k and units[ids[k - 1]]["author"] == units[i]["author"]:
            ctx[i] = units[ids[k - 1]]["text"]
    return ctx


def engines(fake):
    if fake:
        llm, split, _, _ = E.fake_engines()
        import difflib

        def probs(pairs):
            out = []
            for a, b in pairs:
                r = difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()
                out.append({"entailment": r, "neutral": 0.0, "contradiction": 1 - r if r > 0.3 else 0.0})
            return out

        def sim(texts):
            return [[difflib.SequenceMatcher(None, x, y).ratio() for y in texts] for x in texts]

        class FakeConfirm:
            usage_log = []
            def json_obj(self, prompt, **k):
                n = len(re.findall(r"^\d+\. A:", prompt, re.M))
                return {"pairs": [{"n": i, "same": True, "incompatible": i % 2 == 0} for i in range(1, n + 1)]}
        return llm, split, probs, sim, FakeConfirm()
    llm, split, _, _ = E.real_engines_light()
    from notesynth.pipeline import nli as N
    from sentence_transformers import SentenceTransformer, util
    import torch
    emb = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2",
                              device="mps" if torch.backends.mps.is_available() else "cpu")

    def sim(texts):
        e = emb.encode(texts, convert_to_tensor=True)
        return util.cos_sim(e, e).cpu().tolist()
    return llm, split, N.probs, sim, llm


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1", required=True)
    ap.add_argument("--effort", default=None, help="judge thinking: high | low (default: JUDGE-CHOICE.txt or high)")
    ap.add_argument("--fake", action="store_true")
    a = ap.parse_args()
    e1 = Path(a.e1) if Path(a.e1).is_absolute() else ROOT / a.e1
    effort = a.effort or ((e1 / "JUDGE-CHOICE.txt").read_text().strip() if (e1 / "JUDGE-CHOICE.txt").exists() else "high")
    llm, split, probs, sim, confirm_llm = engines(a.fake)
    import notesynth.pipeline.verify as V
    import notesynth.pipeline.conflict as C
    V.probs = probs   # same function in real runs; the stand-in in --fake runs

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out_dir = ROOT / "eval" / "runs" / (f"E2-{stamp}" + ("-fake" if a.fake else ""))
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    weeks = {}
    for wk in (1, 2, 3, 4):
        gold, smap, notes = E.load_week(wk)
        units = E.build_units(smap, split)
        weeks[wk] = {"gold": gold, "smap": smap, "notes": notes, "units": units, "ctx": context_of(units)}

    # ---------------------------------------------------------------- Part A: grade every LLM sentence
    items = []
    for f in sorted(e1.glob("w*-r*-pipeline.json")):
        m = FILE.search(f.name)
        wk, run = int(m.group(1)), int(m.group(2))
        claims = [{"text": c["text"], "cites": [int(x) for x in c.get("cites", [])]}
                  for c in json.loads(f.read_text())["output"]["claims"]]
        items.append({"week": wk, "run": run, "claims": claims})
    print(f"Part A: grading {sum(len(i['claims']) for i in items)} sentences from {len(items)} E1 pipeline outputs "
          f"(judge v{E.JUDGE_VERSION}, thinking {effort})", flush=True)
    lock = threading.Lock()

    def grade(item):
        w = weeks[item["week"]]
        with lock:
            E.ALL_LINES[:] = [l for s in E.STUDENTS for l in w["smap"]["students"][s]["lines"]]
            g = E.judge(llm, w["gold"], [c["text"] for c in item["claims"]], w["notes"],
                        effort=None if effort == "high" else effort) if a.fake else None
        if g is None:
            g = E.judge(llm, w["gold"], [c["text"] for c in item["claims"]], w["notes"],
                        effort=None if effort == "high" else effort)
        item["graded"] = g
        print(f"  graded w{item['week']} r{item['run']}", flush=True)

    with ThreadPoolExecutor(8) as ex:
        list(ex.map(grade, items))

    print("Part A: fact-checking every sentence, without and with context (local model)...", flush=True)
    for item in items:
        w = weeks[item["week"]]
        ut = {i: u["text"] for i, u in w["units"].items()}
        item["s_old"] = V.score_claims(item["claims"], ut, None)
        item["s_new"] = V.score_claims(item["claims"], ut, w["ctx"])
        for c, g in zip(item["claims"], item["graded"]):
            c["grounded"] = bool((g["facts"] or g["wrong"]) and not g["personal"] and not g["extra"])
            c["facts"], c["wrong"] = g["facts"], g["wrong"]

    def evaluate(subset, key, thr):
        """keep/withhold decisions vs the judge's grounded label"""
        tp = fn = fp = tn = 0
        for item in subset:
            for c, s in zip(item["claims"], item[key]):
                keep = max(s["cited"], s["best"]) >= thr
                if c["grounded"]:
                    tp += keep; fn += not keep
                else:
                    fp += keep; tn += not keep
        bal = 0.5 * (tp / max(1, tp + fn) + tn / max(1, tn + fp))
        return {"kept_true": tp, "withheld_true": fn, "kept_ungrounded": fp, "withheld_ungrounded": tn, "balanced": bal}

    def coverage(subset, key, thr):
        cov, gaps, both = [], [], []
        for item in subset:
            gold = weeks[item["week"]]["gold"]
            shown = [c for c, s in zip(item["claims"], item[key]) if max(s["cited"], s["best"]) >= thr]
            present = {f for c in shown for f in c["facts"]}
            wrongs = {w for c in shown for w in c["wrong"]}
            cov.append(len(present) / len(gold["facts"]))
            gaps.append(len(set(gold["gaps"]) & present) / len(gold["gaps"]))
            both.append(sum(1 for cid, cc in gold["contradictions"].items() if cc["fact"] in present and cid in wrongs))
        return {"coverage": st.mean(cov), "gaps": st.mean(gaps), "both_kept_per_week": st.mean(both)}

    dev = [i for i in items if i["week"] in DEV]
    test = [i for i in items if i["week"] in TEST]
    tune = {}
    for key in ("s_old", "s_new"):
        best = max(GRID, key=lambda t: (round(evaluate(dev, key, t)["balanced"], 4), -t))
        tune[key] = {"threshold": best, "dev": evaluate(dev, key, best), "test": evaluate(test, key, best),
                     "test_cov": coverage(test, key, best), "all_cov": coverage(items, key, best),
                     "test_at_0.5": evaluate(test, key, 0.5), "test_cov_at_0.5": coverage(test, key, 0.5)}
        print(f"  {key}: tuned threshold {best} on weeks 1-2", flush=True)
    grid_rows = [(t, evaluate(dev, "s_old", t)["balanced"], evaluate(dev, "s_new", t)["balanced"]) for t in GRID]

    # ---------------------------------------------------------------- Part B: disagreement detection
    print("Part B: disagreement detection, E1 detector vs new two-stage detector...", flush=True)
    det = {}
    for wk, w in weeks.items():
        units = w["units"]
        S = sim([u["text"] for u in units.values()])
        old = C.nli_only_e1(units, probs, S)
        cands = C.candidates(units, probs, S)
        conf = C.confirm(cands, units, confirm_llm) if cands else []
        wide = C.candidates(units, probs, S, sim_only=C.SIM_ONLY)
        conf_w = C.confirm(wide, units, confirm_llm) if wide else []

        def as_pairs(lst):
            return [{"a": units[p["a"]], "b": units[p["b"]]} for p in lst]
        r = {}
        for name, lst in (("e1_nli_only", old), ("stage1_candidates", cands), ("two_stage", conf),
                          ("stage1_wide", wide), ("two_stage_wide", conf_w)):
            tp, found = E.score_conflicts(w["gold"], as_pairs(lst))
            r[name] = {"flagged": len(lst), "true": tp, "caught": sorted(found),
                       "pairs": [f"[{units[p['a']]['author']}] {units[p['a']]['text']}  <>  [{units[p['b']]['author']}] {units[p['b']]['text']}" for p in lst]}
        det[wk] = r
        print(f"  week {wk}: E1 {r['e1_nli_only']['flagged']} flagged/{len(r['e1_nli_only']['caught'])} caught | "
              f"new {r['two_stage']['flagged']} flagged/{len(r['two_stage']['caught'])} caught "
              f"(from {r['stage1_candidates']['flagged']} candidates) | wide {r['two_stage_wide']['flagged']} flagged/"
              f"{len(r['two_stage_wide']['caught'])} caught (from {r['stage1_wide']['flagged']})", flush=True)

    def det_sum(name, wks=(1, 2, 3, 4)):
        fl = sum(det[w][name]["flagged"] for w in wks); tp = sum(det[w][name]["true"] for w in wks)
        caught = sum(len(det[w][name]["caught"]) for w in wks)
        total = sum(len(weeks[w]["gold"]["contradictions"]) for w in wks)
        return fl, tp, caught, total

    # ---------------------------------------------------------------- baseline numbers (re-graded E1)
    base = None
    sj = e1 / f"regraded-{effort}" / "SUMMARY.json"
    if sj.exists():
        base = json.loads(sj.read_text())["summary"]

    usage = getattr(llm, "usage_log", [])
    cost = sum(u.get("prompt_tokens", 0) * 0.15e-6 + u.get("completion_tokens", 0) * 0.60e-6 for u in usage)
    o, n = tune["s_old"], tune["s_new"]
    pct = lambda x: f"{x:.0%}"
    L = ["# Experiment 2: the fixes, measured on Experiment 1's own LLM outputs", "",
         f"{datetime.now():%d %B %Y, %H:%M}. Source: {e1.name}. Judge v{E.JUDGE_VERSION}, thinking {effort}. "
         f"Time {time.time()-t0:.0f}s, API cost ~${cost:.3f}." + (" FAKE self-test - not real results." if a.fake else ""), "",
         "## A. Fact-checker: does adding the previous line as context stop true sentences being withheld?", "",
         f"Threshold tuned on weeks 1-2 only (grid {GRID[0]}-{GRID[-1]}); results reported on weeks 3-4.", "",
         "| | E1 checker (statement alone) | New checker (with previous line) |", "|---|---|---|",
         f"| Tuned threshold (weeks 1-2) | {o['threshold']} | {n['threshold']} |",
         f"| Weeks 3-4: true sentences withheld | {o['test']['withheld_true']} of {o['test']['withheld_true']+o['test']['kept_true']} | {n['test']['withheld_true']} of {n['test']['withheld_true']+n['test']['kept_true']} |",
         f"| Weeks 3-4: ungrounded sentences withheld | {o['test']['withheld_ungrounded']} of {o['test']['withheld_ungrounded']+o['test']['kept_ungrounded']} | {n['test']['withheld_ungrounded']} of {n['test']['withheld_ungrounded']+n['test']['kept_ungrounded']} |",
         f"| Weeks 3-4: coverage of gold facts (shown) | {pct(o['test_cov']['coverage'])} | {pct(n['test_cov']['coverage'])} |",
         f"| Weeks 3-4: both versions of a planted mistake shown (per week, of 2) | {o['test_cov']['both_kept_per_week']:.2f} | {n['test_cov']['both_kept_per_week']:.2f} |",
         f"| All weeks: coverage (shown) | {pct(o['all_cov']['coverage'])} | {pct(n['all_cov']['coverage'])} |",
         f"| Weeks 3-4 at E1's untuned 0.5: true withheld | {o['test_at_0.5']['withheld_true']} | {n['test_at_0.5']['withheld_true']} |", "",
         "Dev-set balanced accuracy by threshold (weeks 1-2):", "", "| threshold | alone | with context |", "|---|---|---|"]
    L += [f"| {t} | {x:.3f} | {y:.3f} |" for t, x, y in grid_rows]
    names = [("e1_nli_only", "E1 (NLI only)"), ("stage1_candidates", "Stage 1 (wider NLI net)"),
             ("two_stage", "Two-stage (NLI + LLM confirm)"), ("stage1_wide", "Stage 1 + very similar pairs"),
             ("two_stage_wide", "Two-stage, wide (final)")]
    rows = {k: det_sum(k) for k, _ in names}
    L += ["", "## B. Disagreement detector", "", "| | " + " | ".join(n for _, n in names) + " |", "|---" * (len(names) + 1) + "|",
          "| Planted mistakes caught | " + " | ".join(f"{rows[k][2]}/{rows[k][3]}" for k, _ in names) + " |",
          "| Pairs flagged | " + " | ".join(str(rows[k][0]) for k, _ in names) + " |",
          "| Flagged pairs that are real | " + " | ".join(f"{rows[k][1]}/{rows[k][0]}" for k, _ in names) + " |", ""]
    if base:
        b, p = base.get("baseline", {}), base.get("pipeline", {})
        L += ["## C. Baseline vs pipeline with the corrected judge (E1 outputs re-graded)", "",
              "| | Baseline | Pipeline (E1 checker) |", "|---|---|---|",
              f"| Coverage | {pct(b.get('coverage',0))} | {pct(p.get('coverage',0))} |",
              f"| Single-student facts kept | {pct(b.get('gaps',0))} | {pct(p.get('gaps',0))} |",
              f"| Sentences adding content no student wrote | {pct(b.get('extra',0))} | {pct(p.get('extra',0))} |",
              f"| Personal remarks leaked | {pct(b.get('leak',0))} | {pct(p.get('leak',0))} |",
              f"| Planted mistakes: both versions kept (per run, of 8) | {b.get('contradictions_per_run',{}).get('both kept',0):.1f} | {p.get('contradictions_per_run',{}).get('both kept',0):.1f} |",
              f"| Planted mistakes: only the right version (per run) | {b.get('contradictions_per_run',{}).get('right only',0):.1f} | {p.get('contradictions_per_run',{}).get('right only',0):.1f} |", ""]
    (out_dir / "RESULTS.md").write_text("\n".join(L) + "\n")
    (out_dir / "details.json").write_text(json.dumps({"tuning": tune, "grid": grid_rows, "detection": det,
        "sentences": [{"week": i["week"], "run": i["run"], "claims": i["claims"], "s_old": i["s_old"], "s_new": i["s_new"]} for i in items]},
        indent=1, ensure_ascii=False, default=str))
    with open(ROOT / "eval" / "experiments.jsonl", "a") as f:
        f.write(json.dumps({"experiment": "E2", "at": stamp, "fake": a.fake, "source": e1.name, "judge_effort": effort,
                            "cost_usd": round(cost, 4), "tuning": {k: {"threshold": v["threshold"], "test": v["test"]} for k, v in tune.items()},
                            "detection": {k: det_sum(k) for k in ("e1_nli_only", "stage1_candidates", "two_stage", "stage1_wide", "two_stage_wide")}}, default=str) + "\n")
    print("\n" + "\n".join(L))
    print(f"\nSaved: {out_dir.relative_to(ROOT)}/RESULTS.md")


if __name__ == "__main__":
    main()

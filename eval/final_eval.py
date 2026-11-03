"""
FINAL EVALUATION - plain DeepSeek vs the frozen NoteSynth pipeline on the HELD-OUT corpus v3.

Plain English: the same eight students' notes for each of the 4 Computer Networks weeks go through:
  BASELINE  "Here are the students' notes - write the class notes." One DeepSeek call.
  PIPELINE  notesynth/pipeline/synthesise.py exactly as the app will run it (design frozen after E5):
            personal filter -> statements -> DeepSeek writes with citations -> DeepSeek check (low)
            + NLI score -> disagreement detector -> silent-correction safeguard -> withhold the rest.
Each system runs 3 times per week. Every sentence is graded by the judge (v2, thinking low - the
setting chosen by the agreement check after E1) against the answer key AND the students' notes.
For the pipeline, withheld sentences are graded too, so we can tell right withholds from wrong ones.

Nothing here is tuned. v3 was built after the design was frozen; do not change the pipeline in
response to these results (that would need a new held-out set, v4).

    .venv/bin/python eval/final_eval.py                 (real run)
    python3 eval/final_eval.py --fake                   (plumbing self-test, no AI)
"""
import argparse
import difflib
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

JUDGE_EFFORT = "low"
BASELINE_PROMPT = """Below are the lecture notes {n} students took in the same lecture:
Week {week}: {title}.

{notes}

Combine them into one complete, accurate set of class notes for the week.
Write clear notes under short headings."""


def use_corpus(name):
    d = ROOT / "eval" / "corpus" / name
    meta = json.loads((d / "corpus.json").read_text()) if (d / "corpus.json").exists() else {}
    E.CORPUS = d
    E.STUDENTS = meta.get("students", ["s1", "s2", "s3", "s4", "s5", "s6"])
    return meta


# ------------------------------------------------------------------ engines
def engines(fake):
    if fake:
        base, split, _, _ = E.fake_engines()

        class FakeAll:
            model = "fake"; usage_log = []
            def text(self, prompt, **k): return base.text(prompt)
            def synthesise(self, topic, units, max_tokens=0):
                # echo every statement, plus one invented sentence so the withhold path is exercised
                return base.synthesise(topic, units) + [{"section": "", "text": "Invented sentence nobody wrote.", "cites": [1]}]
            def json_obj(self, prompt, **k):
                if "SENTENCES from the summary" in prompt:
                    stm = re.findall(r"^\[\d+\] (.*)$", prompt.split("SENTENCES from")[0], re.M)
                    sents = re.findall(r"^(\d+)\. (.*)$", prompt.split("SENTENCES from the summary:")[1].split("For each sentence")[0], re.M)
                    return {"results": [{"n": int(n), "supported": max(difflib.SequenceMatcher(None, s, t).ratio() for t in stm) > 0.6,
                                         "ids": []} for n, s in sents]}
                if "incompatible" in prompt and "A: " in prompt:
                    n = len(re.findall(r"^\d+\. A:", prompt, re.M))
                    return {"pairs": [{"n": i, "same": True, "incompatible": i % 3 == 0} for i in range(1, n + 1)]}
                return base.json_obj(prompt)

        def probs(pairs):
            out = []
            for a, b in pairs:
                r = difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()
                out.append({"entailment": r, "neutral": 0.0, "contradiction": 1 - r if r > 0.3 else 0.0})
            return out

        def sim(texts):
            return [[difflib.SequenceMatcher(None, x, y).ratio() for y in texts] for x in texts]
        return FakeAll(), split, probs, sim
    from notesynth.adapters import get_llm
    from notesynth.pipeline.segment import segment
    from notesynth.pipeline import nli as N
    from notesynth.pipeline.embed import similarity_matrix

    def split(t):
        return segment(t, min_words=3) or ([t.strip()] if len(t.split()) >= 2 else [])
    return get_llm(), split, N.probs, similarity_matrix


# ------------------------------------------------------------------ deterministic filter check (no AI)
def filter_check(weeks):
    from notesynth.pipeline.personal import clean_line
    rows = {"personal_total": 0, "personal_removed": 0, "fact_lines": 0, "fact_lines_dropped": 0,
            "missed": [], "dropped": []}
    for wk, w in weeks.items():
        for s in E.STUDENTS:
            for ln in w["smap"]["students"][s]["lines"]:
                kept, _ = clean_line(ln["text"])
                if ln["personal_line"]:
                    rows["personal_total"] += 1
                    if kept is None:
                        rows["personal_removed"] += 1
                    else:
                        rows["missed"].append(f"w{wk} {s} [line] {ln['text']}")
                elif ln["facts"] or ln["wrong"]:
                    rows["fact_lines"] += 1
                    if kept is None:
                        rows["fact_lines_dropped"] += 1; rows["dropped"].append(f"w{wk} {s} {ln['text']}")
                    if ln.get("personal_fragment"):
                        rows["personal_total"] += 1
                        if kept is not None and ln["personal_fragment"] not in kept:
                            rows["personal_removed"] += 1
                        elif kept is not None:
                            rows["missed"].append(f"w{wk} {s} [inline] {ln['personal_fragment']}  in: {ln['text']}")
    return rows


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default="v3")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--weeks", default="1,2,3,4")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--fake", action="store_true")
    a = ap.parse_args()
    meta = use_corpus(a.corpus)
    wk_list = [int(w) for w in a.weeks.split(",")]
    llm, split, probs_raw, sim_raw = engines(a.fake)
    from notesynth.pipeline.synthesise import run_week

    lock = threading.Lock()          # the local models run one at a time
    def probs(p):
        with lock: return probs_raw(p)
    def sim(t):
        with lock: return sim_raw(t)

    weeks = {}
    for wk in wk_list:
        gold, smap, notes = E.load_week(wk)
        units = E.build_units(smap, split)
        weeks[wk] = {"gold": gold, "smap": smap, "notes": notes, "units": units}
    n_st = len(E.STUDENTS)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out_dir = ROOT / "eval" / "runs" / (f"FINAL-{a.corpus}-{stamp}" + ("-fake" if a.fake else ""))
    out_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.time()
    print(f"Final evaluation on corpus {a.corpus} ({meta.get('module', '?')}, {n_st} students), weeks {wk_list}, "
          f"{a.runs} runs per system", flush=True)

    def job(spec):
        wk, run, system = spec
        w = weeks[wk]; gold, units, notes = w["gold"], w["units"], w["notes"]
        if a.fake:
            E.ALL_LINES[:] = [l for s in E.STUDENTS for l in w["smap"]["students"][s]["lines"]]
        t0 = time.time()
        try:
            if system == "baseline":
                block = "\n\n".join(f"--- Student {i} ---\n{notes[s].strip()}" for i, s in enumerate(E.STUDENTS, 1))
                text = llm.text(BASELINE_PROMPT.format(n=n_st, week=wk, title=gold["title"], notes=block))
                sents = E.split_output(text, split)
                graded = E.judge(llm, gold, sents, notes, effort=JUDGE_EFFORT)
                rec = {**E.score(gold, graded)}
                out = {"text": text}
            else:
                res = run_week(f"Week {wk}: {gold['title']}", units, llm, probs, sim)
                allc = res["claims"]
                graded_all = E.judge(llm, gold, [c["text"] for c in allc], notes, effort=JUDGE_EFFORT)
                for c, g in zip(allc, graded_all):
                    c["grade"] = {k: g[k] for k in ("facts", "wrong", "personal", "heading", "extra")}
                graded = [g for c, g in zip(allc, graded_all) if c["kept"]]
                rec = {**E.score(gold, graded)}
                wh = [c for c in allc if not c["kept"]]
                real = lambda c: (c["grade"]["facts"] or c["grade"]["wrong"]) and not c["grade"]["extra"]
                prec = []
                for c in res["shown"]:
                    g = c["grade"]
                    cited = [units[i] for i in c.get("cites", []) if i in units]
                    if cited and (g["facts"] or g["wrong"]):
                        prec.append(sum(1 for u in cited if set(u["facts"]) & set(g["facts"]) or set(u["wrong"]) & set(g["wrong"])) / len(cited))
                pairs = [{"a": units[d["a"]], "b": units[d["b"]]} for d in res["disagreements"]]
                tp, found = E.score_conflicts(gold, pairs)
                rec.update({"claims": len(allc), "withheld": len(wh),
                            "withheld_rightly": sum(1 for c in wh if c["grade"]["extra"]),
                            "withheld_wrongly": sum(1 for c in wh if real(c)),
                            "safeguard": sum(1 for c in allc if c["why"] == "disagreement-safeguard"),
                            "nli_fallback": sum(1 for c in allc if c["why"] == "nli-fallback"),
                            "nli_would_withhold": sum(1 for c in allc if c["nli"] < 0.5),
                            "cite_precision": st.mean(prec) if prec else None,
                            "dis_flagged": len(pairs), "dis_true": tp, "dis_found": sorted(found),
                            "dis_total": len(gold["contradictions"])})
                out = {"claims": allc, "disagreements": [{**d, "a_text": units[d["a"]]["text"], "a_by": units[d["a"]]["author"],
                                                          "b_text": units[d["b"]]["text"], "b_by": units[d["b"]]["author"]}
                                                         for d in res["disagreements"]]}
                text = "\n".join(c["text"] for c in res["shown"])
                out["text"] = text
            rec.update({"week": wk, "run": run, "system": system, "secs": round(time.time() - t0, 1)})
            (out_dir / f"w{wk}-r{run}-{system}.json").write_text(json.dumps({"output": out, "graded": graded, "score": rec},
                                                                           indent=1, ensure_ascii=False, default=str))
            print(f"  w{wk} r{run} {system:8}: facts {rec['facts_present']}/{rec['facts_total']}, "
                  f"added {rec['extra']}/{rec['sentences']}, personal {rec['personal_leaked']}/{rec['personal_total']}, "
                  f"contradictions {list(rec['contradictions'].values())}"
                  + (f", withheld {rec['withheld']} (wrongly {rec['withheld_wrongly']})" if system == "pipeline" else "")
                  + f"  [{rec['secs']:.0f}s]", flush=True)
            return rec
        except Exception as e:
            print(f"  w{wk} r{run} {system:8}: FAILED {type(e).__name__}: {str(e)[:300]}", flush=True)
            return {"week": wk, "run": run, "system": system, "error": f"{type(e).__name__}: {e}"}

    specs = [(wk, run, sysm) for run in range(1, a.runs + 1) for wk in wk_list for sysm in ("baseline", "pipeline")]
    with ThreadPoolExecutor(1 if a.fake else a.workers) as ex:
        records = list(ex.map(job, specs))
    fc = filter_check(weeks)

    # ---------------------------------------------------------------- report
    ok = [r for r in records if "error" not in r]
    usage = getattr(llm, "usage_log", [])
    cost = sum(u.get("prompt_tokens", 0) * 0.15e-6 + u.get("completion_tokens", 0) * 0.60e-6 for u in usage)

    def per_run(system):
        out = []
        for rn in range(1, a.runs + 1):
            rr = [r for r in ok if r["system"] == system and r["run"] == rn]
            if len(rr) != len(wk_list):
                continue
            c = {"both kept": 0, "right only": 0, "wrong only": 0, "dropped": 0}
            for r in rr:
                for v in r["contradictions"].values():
                    c[v] += 1
            d = {"coverage": sum(r["facts_present"] for r in rr) / sum(r["facts_total"] for r in rr),
                 "gaps": sum(r["gaps_present"] for r in rr) / sum(r["gaps_total"] for r in rr),
                 "extra": sum(r["extra"] for r in rr) / max(1, sum(r["sentences"] for r in rr)),
                 "leak": sum(r["personal_leaked"] for r in rr) / max(1, sum(r["personal_total"] for r in rr)),
                 "contra": c, "secs": sum(r["secs"] for r in rr)}
            if system == "pipeline":
                d.update({"withheld": sum(r["withheld"] for r in rr) / max(1, sum(r["claims"] for r in rr)),
                          "w_right": sum(r["withheld_rightly"] for r in rr), "w_wrong": sum(r["withheld_wrongly"] for r in rr),
                          "w_n": sum(r["withheld"] for r in rr), "safeguard": sum(r["safeguard"] for r in rr),
                          "fallback": sum(r["nli_fallback"] for r in rr),
                          "nli_would": sum(r["nli_would_withhold"] for r in rr) / max(1, sum(r["claims"] for r in rr)),
                          "cp": st.mean([r["cite_precision"] for r in rr if r["cite_precision"] is not None] or [0]),
                          "det": sum(len(r["dis_found"]) for r in rr) / sum(r["dis_total"] for r in rr),
                          "detp": sum(r["dis_true"] for r in rr) / max(1, sum(r["dis_flagged"] for r in rr)),
                          "flagged": sum(r["dis_flagged"] for r in rr)})
            out.append(d)
        return out

    B, P = per_run("baseline"), per_run("pipeline")
    fmt = E.fmt
    nC = sum(len(weeks[w]["gold"]["contradictions"]) for w in wk_list)
    L = [f"# FINAL evaluation: plain DeepSeek vs NoteSynth on held-out corpus {a.corpus}", "",
         f"{datetime.now():%d %B %Y, %H:%M}. {meta.get('module', '?')}, {n_st} students, weeks {wk_list}, {a.runs} runs per system, "
         f"model {getattr(llm, 'model', '?')}, judge v{E.JUDGE_VERSION} (thinking {JUDGE_EFFORT})"
         + (" - FAKE self-test, not real results" if a.fake else "") + ".",
         f"Total time {time.time() - t_start:.0f}s, API cost ~${cost:.3f}. Pipeline design frozen before this corpus was built; nothing tuned.", "",
         "Mean over complete runs, (min-max) across runs.", "",
         "| Metric | Plain DeepSeek | NoteSynth |", "|---|---|---|",
         f"| Coverage of gold facts | {fmt([r['coverage'] for r in B], True)} | {fmt([r['coverage'] for r in P], True)} |",
         f"| Single-student facts kept (gaps) | {fmt([r['gaps'] for r in B], True)} | {fmt([r['gaps'] for r in P], True)} |",
         f"| Sentences adding content no student wrote | {fmt([r['extra'] for r in B], True)} | {fmt([r['extra'] for r in P], True)} |",
         f"| Personal remarks leaked into class notes | {fmt([r['leak'] for r in B], True)} | {fmt([r['leak'] for r in P], True)} |"]
    for k in ("both kept", "right only", "wrong only", "dropped"):
        L.append(f"| Disagreements: {k} (of {nC}) | {fmt([r['contra'][k] for r in B])} | {fmt([r['contra'][k] for r in P])} |")
    L += [f"| Time per run, all weeks (s) | {fmt([r['secs'] for r in B])} | {fmt([r['secs'] for r in P])} |", ""]

    mw = [(wk, cid) for wk in wk_list for cid, c in weeks[wk]["gold"]["contradictions"].items() if c.get("majority_wrong")]
    if mw:
        L += ["Majority-wrong disagreement (more students wrote the wrong version):", ""]
        for wk, cid in mw:
            for system in ("baseline", "pipeline"):
                res = [r["contradictions"].get(cid) for r in ok if r["system"] == system and r["week"] == wk]
                L.append(f"- week {wk} {cid}, {'plain DeepSeek' if system == 'baseline' else 'NoteSynth'}: {', '.join(res) or '-'}")
        L.append("")

    L += ["NoteSynth only:", "", "| Metric | Value |", "|---|---|",
          f"| Sentences withheld | {fmt([r['withheld'] for r in P], True)} |",
          f"| ...of which rightly (judge: nobody wrote it) | {sum(r['w_right'] for r in P)} of {sum(r['w_n'] for r in P)} |",
          f"| ...of which wrongly (judge: real content) | {sum(r['w_wrong'] for r in P)} of {sum(r['w_n'] for r in P)} |",
          f"| Kept by the silent-correction safeguard | {sum(r['safeguard'] for r in P)} |",
          f"| DeepSeek check gave no verdict (NLI used) | {sum(r['fallback'] for r in P)} |",
          f"| Share NLI alone would have withheld (for comparison) | {fmt([r['nli_would'] for r in P], True)} |",
          f"| Citation precision | {fmt([r['cp'] for r in P], True)} |",
          f"| Planted disagreements detected | {fmt([r['det'] for r in P], True)} |",
          f"| Flagged disagreements that are planted ones | {fmt([r['detp'] for r in P], True)} |",
          f"| Disagreements flagged per run | {fmt([r['flagged'] for r in P])} |", "",
          "Personal-remark filter (deterministic, no AI, every line of the corpus):", "",
          f"- Personal remarks removed: {fc['personal_removed']}/{fc['personal_total']}",
          f"- Fact lines wrongly dropped as personal: {fc['fact_lines_dropped']}/{fc['fact_lines']}", ""]
    if fc["missed"]:
        L += ["Remarks the filter missed:", ""] + [f"- {m}" for m in fc["missed"]] + [""]
    if fc["dropped"]:
        L += ["Fact lines the filter dropped:", ""] + [f"- {m}" for m in fc["dropped"]] + [""]
    fails = [r for r in records if "error" in r]
    if fails:
        L += ["Failed jobs:", ""] + [f"- week {r['week']} run {r['run']} {r['system']}: {r['error'][:200]}" for r in fails]
    (out_dir / "RESULTS.md").write_text("\n".join(L) + "\n")
    (out_dir / "filter.json").write_text(json.dumps(fc, indent=1, ensure_ascii=False))
    with open(ROOT / "eval" / "experiments.jsonl", "a") as f:
        f.write(json.dumps({"experiment": "FINAL", "corpus": a.corpus, "at": stamp, "fake": a.fake, "runs": a.runs,
                            "cost_usd": round(cost, 4), "records": records,
                            "filter": {k: fc[k] for k in ("personal_total", "personal_removed", "fact_lines", "fact_lines_dropped")}},
                           default=str) + "\n")
    print("\n" + "\n".join(L))
    print(f"\nSaved: {out_dir.relative_to(ROOT)}/RESULTS.md")


if __name__ == "__main__":
    main()

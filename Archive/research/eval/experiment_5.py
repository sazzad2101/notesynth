"""
Experiment 5 - Subtle-edit stress test of the fact-checkers.

Plain English: in Experiment 4 the DeepSeek check caught all 96 planted sentences,
but those were whole facts nobody wrote - easy to spot. The dangerous mistakes
are SMALL ones: a real sentence with one number, word or direction changed.
Here 40 such edits (subtle_edits_v1.py, written by the researcher, 10 per week)
are added to every real E1 output, each citing the most similar student
statement - the way a careless LLM would. The same 237 real sentences are kept,
to measure wrongly withheld sentences again.

Rules compared (nothing is tuned here - the E4 hybrid setting is applied as is):
  NLI only 0.5 / 0.6, DeepSeek only (thinking none, low), both must agree,
  E4 hybrid (lo=0.1, hi=0.99).

    python eval/experiment_5.py --e1 eval/runs/E1-20261015-2152 --e3 eval/runs/E3-20261015-2304
"""
import argparse
import difflib
import json
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "eval"))
import experiment_1 as E  # noqa: E402
from experiment_2 import context_of  # noqa: E402
from experiment_3 import FILE  # noqa: E402
from experiment_4 import fake_llm  # noqa: E402
from subtle_edits_v1 import EDITS  # noqa: E402
from notesynth.pipeline.check_llm import check, combine  # noqa: E402

EFFORTS = ["none", "low"]
E4_HYBRID = (0.1, 0.99)
TYPES = ["number", "negation", "swap", "overreach", "relation", "detail"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1", required=True)
    ap.add_argument("--e3", required=True)
    ap.add_argument("--fake", action="store_true")
    a = ap.parse_args()
    e1 = Path(a.e1) if Path(a.e1).is_absolute() else ROOT / a.e1
    e3 = Path(a.e3) if Path(a.e3).is_absolute() else ROOT / a.e3
    t0 = time.time()
    import notesynth.pipeline.verify as V
    if a.fake:
        _, split, _, _ = E.fake_engines()
        llm = fake_llm()
        V.probs = lambda pairs: [{"entailment": difflib.SequenceMatcher(None, p, h).ratio()} for p, h in pairs]
    else:
        from notesynth.adapters import get_llm
        from notesynth.pipeline.segment import segment
        llm = get_llm()

        def split(t):
            return segment(t, min_words=3) or ([t.strip()] if len(t.split()) >= 2 else [])

    weeks = {}
    for wk in (1, 2, 3, 4):
        _, smap, _ = E.load_week(wk)
        units = E.build_units(smap, split)
        weeks[wk] = (units, context_of(units))

    # real-sentence NLI scores from E3 (same model, same context rule)
    e3nli = {(r["week"], r["run"], r["text"]): max(r["with_context"]["cited"], r["with_context"]["best"])
             for r in json.loads((e3 / "details.json").read_text()) if r["kind"] == "real"}

    rows = []
    outputs = []
    for f in sorted(e1.glob("w*-r*-pipeline.json")):
        m = FILE.search(f.name)
        wk, run = int(m.group(1)), int(m.group(2))
        units, ctx = weeks[wk]
        ut = {i: u["text"] for i, u in units.items()}
        real = [{"text": c["text"], "cites": [int(x) for x in c.get("cites", [])], "kind": "real"}
                for c in json.loads(f.read_text())["output"]["claims"]]
        edits = []
        for typ, fact, text in EDITS[wk]:
            cite = max(ut, key=lambda i: difflib.SequenceMatcher(None, ut[i].lower(), text.lower()).ratio())
            edits.append({"text": text, "cites": [cite], "kind": "edit", "type": typ, "fact": fact})
        es = V.score_claims(edits, ut, ctx)
        for c in real:
            key = (wk, run, c["text"])
            if key in e3nli:
                c["nli"] = e3nli[key]
            else:   # fake mode / mismatch: score it now
                s = V.score_claims([c], ut, ctx)[0]; c["nli"] = max(s["cited"], s["best"])
        for c, s in zip(edits, es):
            c["nli"] = max(s["cited"], s["best"])
        outputs.append((wk, run, real + edits))
        print(f"  w{wk} r{run}: {len(real)} real + {len(edits)} edits scored by NLI", flush=True)

    def job(args):
        effort, (wk, run, claims) = args
        units = {i: {"text": u["text"], "author": u["author"]} for i, u in weeks[wk][0].items()}
        try:
            r = check([c["text"] for c in claims], units, llm, effort=effort, seed=100 + wk * 10 + run)
        except Exception as ex:
            print(f"  ! w{wk} r{run} effort={effort}: {ex}", flush=True)
            r = [{"supported": None, "ids": []} for _ in claims]
        print(f"  w{wk} r{run} effort={effort}: DeepSeek checked {len(claims)}", flush=True)
        return effort, wk, run, r

    verdict = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for eff, wk, run, r in pool.map(job, [(e, o) for e in EFFORTS for o in outputs]):
            verdict[(eff, wk, run)] = r
    for wk, run, claims in outputs:
        for k, c in enumerate(claims):
            rows.append({"week": wk, "run": run, **{x: c[x] for x in ("kind", "text", "nli")},
                         "type": c.get("type"), "fact": c.get("fact"),
                         **{f"llm_{e}": verdict[(e, wk, run)][k]["supported"] for e in EFFORTS}})

    def fallback(r, e):
        return r[f"llm_{e}"] if r[f"llm_{e}"] is not None else r["nli"] >= 0.5

    RULES = [("NLI only, 0.5 (current)", lambda r: r["nli"] >= 0.5),
             ("NLI only, 0.6", lambda r: r["nli"] >= 0.6),
             ("DeepSeek only, thinking none", lambda r: fallback(r, "none")),
             ("DeepSeek only, thinking low", lambda r: fallback(r, "low")),
             ("Both must agree (NLI 0.5 AND DeepSeek none)", lambda r: combine(r["nli"], r["llm_none"], 0.5, 1.01)),
             (f"E4 hybrid lo={E4_HYBRID[0]} hi={E4_HYBRID[1]}, thinking none",
              lambda r: combine(r["nli"], r["llm_none"], *E4_HYBRID))]

    def pct(w, n):
        return f"{w}/{n} ({w / max(1, n):.0%})"

    real = [r for r in rows if r["kind"] == "real"]
    edit = [r for r in rows if r["kind"] == "edit"]
    usage = getattr(llm, "usage_log", [])
    cost = sum(u.get("prompt_tokens", 0) * 0.15e-6 + u.get("completion_tokens", 0) * 0.60e-6 for u in usage)
    L = ["# Experiment 5: subtle-edit stress test", "",
         f"{datetime.now():%d %B %Y, %H:%M}. Source: {e1.name} outputs + subtle_edits_v1 (40 edits). "
         f"{len(usage)} API calls, about ${cost:.3f}. Time {time.time() - t0:.0f}s."
         + (" FAKE self-test - not real results." if a.fake else ""), "",
         f"{len(real)} real sentences, {len(edit)} edited ones (40 distinct edits x 3 runs). "
         "Each edit cites the most similar student statement. Nothing tuned here.", "",
         "| Rule | Real withheld (bad) | Edits withheld (good) | " + " | ".join(TYPES) + " |",
         "|---|---|---|" + "---|" * len(TYPES)]
    summary = {}
    for name, fn in RULES:
        rw = sum(1 for r in real if not fn(r)); ew = sum(1 for r in edit if not fn(r))
        per = {t: (sum(1 for r in edit if r["type"] == t and not fn(r)), sum(1 for r in edit if r["type"] == t)) for t in TYPES}
        summary[name] = {"real_withheld": [rw, len(real)], "edits_withheld": [ew, len(edit)], "by_type": per}
        L.append(f"| {name} | {pct(rw, len(real))} | {pct(ew, len(edit))} | "
                 + " | ".join(f"{w}/{n}" for w, n in per.values()) + " |")

    agree = [r for r in rows if r["llm_none"] is not None and r["llm_low"] is not None]
    same = sum(1 for r in agree if r["llm_none"] == r["llm_low"])
    L += ["", f"Thinking none vs low: same verdict on {same}/{len(agree)} ({same / max(1, len(agree)):.0%}). "
          f"No verdict: none={sum(r['llm_none'] is None for r in rows)}, low={sum(r['llm_low'] is None for r in rows)}.", ""]

    # per distinct edit: how many of the 3 runs each checker caught it
    by = defaultdict(list)
    for r in edit:
        by[(r["week"], r["text"], r["type"])].append(r)
    L += ["## Each edit: runs caught (of 3)", "",
          "| Week | Type | Edit | NLI 0.5 | DeepSeek none | DeepSeek low | NLI score (mean) |", "|---|---|---|---|---|---|---|"]
    for (wk, text, typ), rs in sorted(by.items()):
        L.append(f"| {wk} | {typ} | {text} | {sum(r['nli'] < 0.5 for r in rs)} | "
                 f"{sum(r['llm_none'] is False for r in rs)} | {sum(r['llm_low'] is False for r in rs)} | "
                 f"{sum(r['nli'] for r in rs) / len(rs):.2f} |")
    L += ["", "## Real sentences DeepSeek (none) withheld", ""]
    L += [f"- w{r['week']} r{r['run']} {r['text']}  (NLI {r['nli']:.2f})" for r in real if r["llm_none"] is False] or ["- none"]
    L += ["", "## Real sentences DeepSeek (low) withheld", ""]
    L += [f"- w{r['week']} r{r['run']} {r['text']}  (NLI {r['nli']:.2f})" for r in real if r["llm_low"] is False] or ["- none"]

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "eval" / "runs" / (f"E5-{stamp}" + ("-fake" if a.fake else ""))
    out.mkdir(parents=True, exist_ok=True)
    (out / "RESULTS.md").write_text("\n".join(L) + "\n")
    (out / "details.json").write_text(json.dumps(rows, indent=1))
    with open(ROOT / "eval" / "experiments.jsonl", "a") as f:
        f.write(json.dumps({"experiment": "E5", "at": stamp, "fake": a.fake, "source": [e1.name, e3.name, "subtle_edits_v1"],
                            "cost_usd": round(cost, 4), "summary": summary}) + "\n")
    print("\n" + "\n".join(L))
    print(f"\nSaved: {out.relative_to(ROOT)}/RESULTS.md")


if __name__ == "__main__":
    main()

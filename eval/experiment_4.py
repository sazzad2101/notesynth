"""
Experiment 4 - Fact-checker round 2: does a second opinion from DeepSeek fix it?

Plain English: Experiment 3 planted 96 sentences no student wrote into the 12 real
E1 outputs. The NLI checker (threshold 0.5, previous line as context) withheld
73% of the outside-knowledge ones and 85% of the false ones, and wrongly withheld
3% of the real sentences. Raising the threshold cannot fix it: several planted
sentences scored 0.8-0.98.

Here we take EXACTLY the same 333 sentences (same seed, same citations; the NLI
scores are read from the E3 run, not recomputed) and ask DeepSeek "do the notes
say this?" for every one, at two thinking levels (none, low). Then we compare
rules for combining the two checkers:

  NLI only           the current checker at 0.5, and at 0.6
  LLM only           DeepSeek decides everything
  hybrid (lo, hi)    NLI < lo -> withhold, NLI >= hi -> keep, otherwise DeepSeek
                     decides. hi above 1 = "both must agree".

The hybrid's lo/hi are picked on weeks 1-2 (development) and reported on weeks
3-4 (test), as in Experiment 2. Rule for picking: withhold as many planted
sentences as possible while wrongly withholding at most 2% of real ones; ties go
to the setting that sends fewer sentences to DeepSeek (cheaper).

    python eval/experiment_4.py --e1 eval/runs/E1-20261015-2152 --e3 eval/runs/E3-20261015-2304
"""
import argparse
import json
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "eval"))
import experiment_1 as E  # noqa: E402
from experiment_3 import PLANTED, FILE  # noqa: E402
from notesynth.pipeline.check_llm import check, combine  # noqa: E402

EFFORTS = ["none", "low"]
LOS = [0.0, 0.05, 0.1, 0.2, 0.3, 0.5]
HIS = [0.6, 0.8, 0.9, 0.95, 0.99, 1.01]
MAX_REAL_WITHHELD = 0.02
DEV, TEST = (1, 2), (3, 4)


def fake_llm():
    import difflib

    class FakeLLM:
        model = "fake"; usage_log = []
        def json_obj(self, prompt, **k):
            stm = re.findall(r"^\[\d+\] (.*)$", prompt.split("SENTENCES from")[0], re.M)
            sents = re.findall(r"^(\d+)\. (.*)$", prompt.split("SENTENCES from the summary:")[1].split("For each sentence")[0], re.M)
            return {"results": [{"n": int(n), "supported": max(difflib.SequenceMatcher(None, s, t).ratio() for t in stm) > 0.5,
                                 "ids": []} for n, s in sents]}
    return FakeLLM()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1", required=True)
    ap.add_argument("--e3", required=True)
    ap.add_argument("--fake", action="store_true")
    a = ap.parse_args()
    e1 = Path(a.e1) if Path(a.e1).is_absolute() else ROOT / a.e1
    e3 = Path(a.e3) if Path(a.e3).is_absolute() else ROOT / a.e3
    t0 = time.time()

    if a.fake:
        _, split, _, _ = E.fake_engines()
        llm = fake_llm()
    else:
        from notesynth.adapters import get_llm
        from notesynth.pipeline.segment import segment
        llm = get_llm()

        def split(t):
            return segment(t, min_words=3) or ([t.strip()] if len(t.split()) >= 2 else [])

    # ---- 1. rebuild E3's exact sentence set (same seed, same order)
    weeks = {}
    for wk in (1, 2, 3, 4):
        _, smap, _ = E.load_week(wk)
        weeks[wk] = E.build_units(smap, split)
    rng = random.Random(15)
    outputs = []   # (wk, run, claims)
    for f in sorted(e1.glob("w*-r*-pipeline.json")):
        m = FILE.search(f.name)
        wk, run = int(m.group(1)), int(m.group(2))
        real = [{"text": c["text"], "cites": [int(x) for x in c.get("cites", [])], "kind": "real"}
                for c in json.loads(f.read_text())["output"]["claims"]]
        planted = []
        for kind in ("outside", "false"):
            for t in PLANTED[wk][kind]:
                donor = rng.choice([c for c in real if c["cites"]])
                planted.append({"text": t, "cites": list(donor["cites"]), "kind": kind})
        outputs.append((wk, run, real + planted))

    e3rows = json.loads((e3 / "details.json").read_text())
    flat = [(wk, run, c) for wk, run, cl in outputs for c in cl]
    if not a.fake:
        if len(flat) != len(e3rows) or any(c["text"] != r["text"] for (_, _, c), r in zip(flat, e3rows)):
            sys.exit("The rebuilt sentences don't match the E3 run - pass the right --e3 folder.")
        nli = [max(r["with_context"]["cited"], r["with_context"]["best"]) for r in e3rows]
    else:
        import difflib
        nli = []
        for wk, run, c in flat:
            nli.append(max(difflib.SequenceMatcher(None, u["text"], c["text"]).ratio() for u in weeks[wk].values()))
    print(f"Rebuilt {len(flat)} sentences from {len(outputs)} outputs (matches E3).", flush=True)

    # ---- 2. DeepSeek second opinion, every sentence, two thinking levels
    def job(args):
        effort, (wk, run, claims) = args
        units = {i: {"text": u["text"], "author": u["author"]} for i, u in weeks[wk].items()}
        try:
            r = check([c["text"] for c in claims], units, llm, effort=effort, seed=wk * 10 + run)
        except Exception as ex:   # one failed call must not sink the run
            print(f"  ! w{wk} r{run} effort={effort}: {ex}", flush=True)
            r = [{"supported": None, "ids": []} for _ in claims]
        print(f"  w{wk} r{run} effort={effort}: checked {len(claims)}", flush=True)
        return effort, wk, run, r

    jobs = [(eff, o) for eff in EFFORTS for o in outputs]
    verdicts = {eff: {} for eff in EFFORTS}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for eff, wk, run, r in pool.map(job, jobs):
            verdicts[eff][(wk, run)] = r
    llmv = {eff: [v for wk, run, cl in outputs for v in verdicts[eff][(wk, run)]] for eff in EFFORTS}

    # ---- 3. score the rules
    rows = [{"week": wk, "run": run, "kind": c["kind"], "text": c["text"], "nli": s,
             **{f"llm_{e}": llmv[e][k]["supported"] for e in EFFORTS},
             **{f"ids_{e}": llmv[e][k]["ids"] for e in EFFORTS}}
            for k, ((wk, run, c), s) in enumerate(zip(flat, nli))]

    def evaluate(keep_fn, weeks_sel):
        sel = [r for r in rows if r["week"] in weeks_sel]
        out = {}
        for kind in ("real", "outside", "false"):
            ks = [r for r in sel if r["kind"] == kind]
            w = sum(1 for r in ks if not keep_fn(r))
            out[kind] = (w, len(ks))
        return out

    def rule_nli(t):
        return lambda r: r["nli"] >= t

    def rule_llm(e):
        return lambda r: r[f"llm_{e}"] if r[f"llm_{e}"] is not None else r["nli"] >= 0.5

    def rule_hybrid(e, lo, hi):
        return lambda r: combine(r["nli"], r[f"llm_{e}"], lo, hi)

    def share_sent(lo, hi, weeks_sel):
        sel = [r for r in rows if r["week"] in weeks_sel]
        return sum(1 for r in sel if lo <= r["nli"] < hi) / max(1, len(sel))

    chosen = {}
    for e in EFFORTS:
        best = None
        for lo in LOS:
            for hi in HIS:
                if lo >= hi:
                    continue
                m = evaluate(rule_hybrid(e, lo, hi), DEV)
                rw = m["real"][0] / max(1, m["real"][1])
                caught = (m["outside"][0] + m["false"][0]) / max(1, m["outside"][1] + m["false"][1])
                key = (rw <= MAX_REAL_WITHHELD, caught, -share_sent(lo, hi, DEV), -rw)
                if best is None or key > best[0]:
                    best = (key, lo, hi)
        chosen[e] = (best[1], best[2])

    def pct(x):
        return f"{x[0]}/{x[1]} ({x[0] / max(1, x[1]):.0%})"

    def table(weeks_sel, title):
        L = [f"### {title}", "",
             "| Rule | Real withheld (bad) | Outside-knowledge withheld (good) | False withheld (good) | Sent to DeepSeek |",
             "|---|---|---|---|---|"]
        rules = [("NLI only, 0.5 (current)", rule_nli(0.5), "0%"), ("NLI only, 0.6", rule_nli(0.6), "0%")]
        for e in EFFORTS:
            lo, hi = chosen[e]
            rules.append((f"DeepSeek only, thinking {e}", rule_llm(e), "100%"))
            rules.append((f"Both must agree (NLI 0.5 AND DeepSeek), thinking {e}", rule_hybrid(e, 0.5, 1.01),
                          f"{share_sent(0.5, 1.01, weeks_sel):.0%}"))
            rules.append((f"**Hybrid lo={lo}, hi={hi} (tuned on weeks 1-2), thinking {e}**", rule_hybrid(e, lo, hi),
                          f"{share_sent(lo, hi, weeks_sel):.0%}"))
        summary = {}
        for name, fn, sent in rules:
            m = evaluate(fn, weeks_sel)
            summary[name] = {k: list(v) for k, v in m.items()}
            L.append(f"| {name} | {pct(m['real'])} | {pct(m['outside'])} | {pct(m['false'])} | {sent} |")
        return L, summary

    usage = getattr(llm, "usage_log", [])
    cost = sum(u.get("prompt_tokens", 0) * 0.15e-6 + u.get("completion_tokens", 0) * 0.60e-6 for u in usage)
    agree = [r for r in rows if r["llm_none"] is not None and r["llm_low"] is not None]
    same = sum(1 for r in agree if r["llm_none"] == r["llm_low"])
    missing = {e: sum(1 for r in rows if r[f"llm_{e}"] is None) for e in EFFORTS}

    L = ["# Experiment 4: fact-checker round 2 (DeepSeek second opinion)", "",
         f"{datetime.now():%d %B %Y, %H:%M}. Sentences: {e3.name} (rebuilt, same seed). "
         f"{len(usage)} API calls, about ${cost:.3f}. Time {time.time() - t0:.0f}s."
         + (" FAKE self-test - not real results." if a.fake else ""), "",
         f"{len(rows)} sentences: {sum(r['kind'] == 'real' for r in rows)} real, "
         f"{sum(r['kind'] == 'outside' for r in rows)} planted outside-knowledge, "
         f"{sum(r['kind'] == 'false' for r in rows)} planted false. Development = weeks 1-2, test = weeks 3-4.", "",
         f"Tuning rule: most planted sentences withheld with at most {MAX_REAL_WITHHELD:.0%} of real ones withheld "
         "(on weeks 1-2); ties go to fewer sentences sent to DeepSeek.", ""]
    summ = {}
    for ws, title in ((TEST, "Test: weeks 3-4 (the honest numbers)"), (DEV, "Development: weeks 1-2 (used for tuning)"),
                      ((1, 2, 3, 4), "All weeks")):
        t, s = table(ws, title)
        L += t + [""]
        summ[title.split(":")[0]] = s
    L += [f"Thinking none vs low gave the same verdict on {same}/{len(agree)} sentences ({same / max(1, len(agree)):.0%}). "
          f"No verdict returned: none={missing['none']}, low={missing['low']}.", ""]
    for e in EFFORTS:
        lo, hi = chosen[e]
        fn = rule_hybrid(e, lo, hi)
        L += [f"#### Thinking {e}, hybrid lo={lo}, hi={hi}: planted sentences still kept (all weeks)", ""]
        L += [f"- w{r['week']} r{r['run']} [{r['kind']}] {r['text']}  (NLI {r['nli']:.2f}, DeepSeek {r[f'llm_{e}']})"
              for r in rows if r["kind"] != "real" and fn(r)] or ["- none"]
        L += ["", f"#### Thinking {e}, hybrid lo={lo}, hi={hi}: real sentences withheld (all weeks)", ""]
        L += [f"- w{r['week']} r{r['run']} {r['text']}  (NLI {r['nli']:.2f}, DeepSeek {r[f'llm_{e}']})"
              for r in rows if r["kind"] == "real" and not fn(r)] or ["- none"]
        L += [""]

    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "eval" / "runs" / (f"E4-{stamp}" + ("-fake" if a.fake else ""))
    out.mkdir(parents=True, exist_ok=True)
    (out / "RESULTS.md").write_text("\n".join(L) + "\n")
    (out / "details.json").write_text(json.dumps(rows, indent=1))
    with open(ROOT / "eval" / "experiments.jsonl", "a") as f:
        f.write(json.dumps({"experiment": "E4", "at": stamp, "fake": a.fake, "source": [e1.name, e3.name],
                            "chosen": {e: list(v) for e, v in chosen.items()}, "cost_usd": round(cost, 4),
                            "summary": summ}) + "\n")
    print("\n" + "\n".join(L))
    print(f"\nSaved: {out.relative_to(ROOT)}/RESULTS.md")


if __name__ == "__main__":
    main()

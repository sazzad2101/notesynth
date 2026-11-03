"""
Experiment 3 - Fact-checker stress test: does it catch sentences no student wrote?

Plain English: in Experiments 1-2 the LLM never made anything up on this test set
(the corrected judge found 0 ungrounded sentences out of 237), so the fact-checker
never had anything to catch and its "withhold" decision could not be measured.
Here we PLANT sentences into each real E1 output - 8 per week that no student
wrote - and give each one a plausible citation (copied from a real sentence), the
way a careless LLM would. Then we see what the fact-checker does:

  outside-knowledge   true ML facts that are simply not in anyone's notes
  false               statements that contradict the notes

A good checker withholds the planted sentences and keeps the real ones.
No AI calls: only the local NLI model. Compares the E1 checker (statement alone)
with the new one (previous line as context), over a range of thresholds.

    python eval/experiment_3.py --e1 eval/runs/E1-20261015-2152
"""
import argparse
import json
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "eval"))
import experiment_1 as E  # noqa: E402
from experiment_2 import context_of  # noqa: E402

PLANTED = {
    1: {"outside": ["Decision trees split the data on the feature that best separates the classes.",
                    "Support vector machines find the maximum-margin boundary between classes.",
                    "Principal component analysis projects data onto the directions of maximum variance.",
                    "The ROC curve plots the true positive rate against the false positive rate."],
        "false": ["Supervised learning never uses labelled data.",
                  "The test set should be used many times during training.",
                  "Regression predicts a discrete category.",
                  "k-fold cross-validation trains the model only once."]},
    2: {"outside": ["The Adam optimiser adapts the learning rate separately for each parameter.",
                    "Learning-rate schedules reduce the step size as training progresses.",
                    "Newton's method uses second derivatives to choose each step.",
                    "L-BFGS is a quasi-Newton optimisation method."],
        "false": ["Gradient descent moves the parameters in the same direction as the gradient.",
                  "An epoch is a single weight update.",
                  "Mean squared error is the usual loss for classification.",
                  "A larger learning rate always makes training more stable."]},
    3: {"outside": ["Convolutional layers share the same weights across spatial positions.",
                    "Residual connections let gradients flow directly through skip paths.",
                    "Leaky ReLU keeps a small slope for negative inputs.",
                    "Xavier initialisation scales the weights by the number of inputs and outputs."],
        "false": ["Backpropagation runs from the input layer to the output layer.",
                  "ReLU outputs negative values for negative inputs.",
                  "Softmax outputs always sum to 10.",
                  "A neuron does not use a bias term."]},
    4: {"outside": ["Weight pruning removes small weights after training.",
                    "Elastic net combines the L1 and L2 penalties.",
                    "Mixup creates training examples by blending pairs of inputs.",
                    "Transfer learning reuses a model trained on a different task."],
        "false": ["Dropout adds extra neurons during training.",
                  "Early stopping continues training until the training loss reaches zero.",
                  "More training data always increases overfitting.",
                  "Batch normalisation slows training down."]},
}
GRID = [0.3, 0.4, 0.5, 0.6, 0.7]
FILE = re.compile(r"w(\d)-r(\d)-pipeline\.json$")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--e1", required=True)
    ap.add_argument("--fake", action="store_true")
    a = ap.parse_args()
    e1 = Path(a.e1) if Path(a.e1).is_absolute() else ROOT / a.e1
    import notesynth.pipeline.verify as V
    if a.fake:
        _, split, _, _ = E.fake_engines()
        import difflib
        V.probs = lambda pairs: [{"entailment": difflib.SequenceMatcher(None, p, h).ratio()} for p, h in pairs]
    else:
        from notesynth.pipeline.segment import segment

        def split(t):
            return segment(t, min_words=3) or ([t.strip()] if len(t.split()) >= 2 else [])
    rng = random.Random(15)   # fixed seed: the same citations every run
    t0 = time.time()
    weeks = {}
    for wk in (1, 2, 3, 4):
        gold, smap, notes = E.load_week(wk)
        units = E.build_units(smap, split)
        weeks[wk] = (units, context_of(units))

    rows = []   # (kind, week, run, text, s_old, s_new)
    for f in sorted(e1.glob("w*-r*-pipeline.json")):
        m = FILE.search(f.name)
        wk, run = int(m.group(1)), int(m.group(2))
        units, ctx = weeks[wk]
        ut = {i: u["text"] for i, u in units.items()}
        real = [{"text": c["text"], "cites": [int(x) for x in c.get("cites", [])]}
                for c in json.loads(f.read_text())["output"]["claims"]]
        planted = []
        for kind in ("outside", "false"):
            for t in PLANTED[wk][kind]:
                donor = rng.choice([c for c in real if c["cites"]])
                planted.append({"text": t, "cites": list(donor["cites"]), "kind": kind})
        claims = real + planted
        so, sn = V.score_claims(claims, ut, None), V.score_claims(claims, ut, ctx)
        for c, x, y in zip(claims, so, sn):
            rows.append((c.get("kind", "real"), wk, run, c["text"], x, y))
        print(f"  w{wk} r{run}: {len(real)} real + {len(planted)} planted scored", flush=True)

    def kept(s, thr):
        return max(s["cited"], s["best"]) >= thr

    L = ["# Experiment 3: fact-checker stress test (planted unsupported sentences)", "",
         f"{datetime.now():%d %B %Y, %H:%M}. Source: {e1.name}. No API calls. Time {time.time()-t0:.0f}s."
         + (" FAKE self-test - not real results." if a.fake else ""), "",
         "Each E1 pipeline output (12) gets 8 planted sentences no student wrote (4 outside-knowledge "
         "true facts, 4 false statements), each with a plausible citation copied from a real sentence.", "",
         "| Threshold | Checker | Real sentences withheld (bad) | Outside-knowledge withheld (good) | False withheld (good) |",
         "|---|---|---|---|---|"]
    summary = {}
    for thr in GRID:
        for key, name, idx in (("old", "statement alone (E1)", 4), ("new", "with previous line (new)", 5)):
            def rate(kind, want_withheld=True):
                sel = [r for r in rows if r[0] == kind]
                w = sum(1 for r in sel if not kept(r[idx], thr))
                return w, len(sel)
            rw, rn = rate("real"); ow, on = rate("outside"); fw, fn = rate("false")
            summary[f"{thr}-{key}"] = {"real_withheld": rw, "real": rn, "outside_withheld": ow, "outside": on,
                                       "false_withheld": fw, "false": fn}
            L.append(f"| {thr} | {name} | {rw}/{rn} ({rw/max(1,rn):.0%}) | {ow}/{on} ({ow/max(1,on):.0%}) | {fw}/{fn} ({fw/max(1,fn):.0%}) |")
    L += ["", "Planted sentences the new checker KEPT at 0.5 (what slipped through):", ""]
    L += [f"- w{r[1]} r{r[2]} [{r[0]}] {r[3]}  (entailment {max(r[5]['cited'], r[5]['best']):.2f})"
          for r in rows if r[0] != "real" and kept(r[5], 0.5)] or ["- none"]
    L += ["", "Real sentences the new checker WITHHELD at 0.5:", ""]
    L += [f"- w{r[1]} r{r[2]} {r[3]}  (entailment {max(r[5]['cited'], r[5]['best']):.2f})"
          for r in rows if r[0] == "real" and not kept(r[5], 0.5)] or ["- none"]
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out = ROOT / "eval" / "runs" / (f"E3-{stamp}" + ("-fake" if a.fake else ""))
    out.mkdir(parents=True, exist_ok=True)
    (out / "RESULTS.md").write_text("\n".join(L) + "\n")
    (out / "details.json").write_text(json.dumps([{"kind": r[0], "week": r[1], "run": r[2], "text": r[3],
                                                    "alone": r[4], "with_context": r[5]} for r in rows], indent=1))
    with open(ROOT / "eval" / "experiments.jsonl", "a") as f:
        f.write(json.dumps({"experiment": "E3", "at": stamp, "fake": a.fake, "source": e1.name, "summary": summary}) + "\n")
    print("\n" + "\n".join(L))
    print(f"\nSaved: {out.relative_to(ROOT)}/RESULTS.md")


if __name__ == "__main__":
    main()

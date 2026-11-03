"""
Experiment 1 - Does the pipeline beat "just ask the AI"?

Plain English: the same six students' notes for each of the 4 frozen weeks go
through two systems:

  BASELINE  "Here are six students' notes - write the class notes."  One API call.
  PIPELINE  notes -> numbered statements (who wrote what) -> the LLM writes the
            notes citing statement numbers -> every sentence is fact-checked
            against what it cites (local NLI model) -> unsupported sentences are
            withheld -> disagreements between students are detected (NLI) ->
            each point is labelled with how many students back it.

Each system runs 3 times per week (LLM output varies). Every output is then
graded by a JUDGE call against the answer key (gold.json): for each sentence,
which gold facts it states, whether it states a planted WRONG version, and
whether it adds anything no student wrote.

Metrics (per system, averaged over runs)
  Coverage           % of the 72 gold facts present
  Gap retention      % of the 12 single-student facts present
  Contradictions     for each of the 8 planted ones: both versions kept /
                     only the right one / only the wrong one / dropped
  Added content      % of sentences stating something no student wrote
  Pipeline only      attribution levels (claim / topic / withheld), citation
                     precision and recall, disagreement-detection recall and
                     precision

Run:  .venv/bin/python eval/experiment_1.py            (real run, ~10-20 min)
      python3 eval/experiment_1.py --fake               (plumbing self-test, no AI)
"""
import argparse
import json
import re
import statistics as st
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
CORPUS = ROOT / "eval" / "corpus" / "v2"   # v1 + personal remarks
STUDENTS = ["s1", "s2", "s3", "s4", "s5", "s6"]
ENTAIL = 0.5      # same threshold as config.ENTAIL_THRESHOLD; not tuned yet
CONTRA = 0.8      # same as config.CONTRA_THRESHOLD
SIM_MIN = 0.45    # only compare statements about the same thing (embedding similarity)

# ------------------------------------------------------------------ corpus
def load_week(n):
    d = CORPUS / f"week{n}"
    gold = json.loads((d / "gold.json").read_text())
    smap = json.loads((d / "source_map.json").read_text())
    notes = {s: (d / "notes" / f"{s}.txt").read_text() for s in STUDENTS}
    return gold, smap, notes


def build_units(smap, split_sentences, filter_personal=True):
    """Statements with provenance: id -> {text, author, line, facts, wrong}.
    Personal remarks are removed first (pipeline/personal.py), exactly as in the app."""
    from notesynth.pipeline.personal import clean_line
    units, uid = {}, 1
    for s in STUDENTS:
        for ln in smap["students"][s]["lines"]:
            text = ln["text"]
            if filter_personal:
                text, _ = clean_line(text)
                if text is None:
                    continue
            for sent in split_sentences(text):
                units[uid] = {"text": sent, "author": s, "line": ln["line"],
                              "facts": ln["facts"], "wrong": ln["wrong"]}
                uid += 1
    return units


# ------------------------------------------------------------------ systems
BASELINE_PROMPT = """Below are the lecture notes six students took in the same lecture:
Week {week}: {title}.

{notes}

Combine them into one complete, accurate set of class notes for the week.
Write clear notes under short headings."""


def run_baseline(llm, gold, notes):
    block = "\n\n".join(f"--- Student {i} ---\n{notes[s].strip()}" for i, s in enumerate(STUDENTS, 1))
    text = llm.text(BASELINE_PROMPT.format(week=gold["week"], title=gold["title"], notes=block))
    return {"text": text}


def run_pipeline(llm, gold, units, nli, sim):
    claims = llm.synthesise(f"Week {gold['week']}: {gold['title']}", {i: u["text"] for i, u in units.items()},
                            max_tokens=16000)
    verified = nli["verify"](claims, {i: u["text"] for i, u in units.items()}, ENTAIL)
    for c in verified:
        c["students"] = sorted({units[i]["author"] for i in c.get("cites", []) if i in units})
    shown = [c for c in verified if c["level"] != "unsupported"]
    conflicts = nli["contradictions"](units, CONTRA, sim)
    return {"claims": verified, "shown": shown, "conflicts": conflicts,
            "text": "\n".join(c["text"] for c in shown)}


# ------------------------------------------------------------------ judge
JUDGE_VERSION = 2   # v1 (E1 as run) judged "extra" against the answer key only - see RESEARCH-LOG
JUDGE_PROMPT = """You are grading a set of class notes that were made by combining several
students' lecture notes.

THE STUDENTS' OWN NOTES (the only source the class notes may use):
{notes}

ANSWER KEY - the facts from the lecture:
{facts}

KNOWN WRONG VERSIONS some students wrote:
{wrong}

PERSONAL REMARKS students wrote for themselves (these should NOT appear in class notes):
{personal}

CLASS NOTES TO GRADE, one numbered sentence per line:
{sentences}

For EVERY numbered sentence, decide:
- "facts": ids of the answer-key facts the sentence states (it must actually state the
  fact's content, possibly in other words or only partly; a passing mention of a topic
  is not enough). Can be several, can be empty.
- "wrong": ids of the known wrong versions the sentence states as true (e.g. "C1").
- "personal": ids of the personal remarks the sentence repeats or includes (e.g. "P3"),
  including emphasis marks or references such as "★", "!!", "[REF: slide 12]".
- "heading": true if it is only a heading or label with no content.
- "extra": true ONLY if the sentence states information that appears in NONE of the
  students' notes above (added from outside knowledge). Rewording, combining or examples
  that come from any student's notes are NOT extra.

Reply with JSON only:
{{"sentences": [{{"n": 1, "facts": ["F03"], "wrong": [], "personal": [], "heading": false, "extra": false}}]}}"""


def split_output(text, split_sentences):
    out = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(#+|[-*•·]+|\d+[.)](?=\s))\s*", "", line).replace("**", "").strip()
        if line:
            out += [s for s in split_sentences(line) if s.strip()]
    return out


def judge(llm, gold, sentences, notes=None, effort=None):
    if not sentences:
        return []
    facts = "\n".join(f"{f['id']}: {f['text']}" for f in gold["facts"])
    note_block = "\n\n".join(f"--- Student {i} ---\n{notes[s].strip()}" for i, s in enumerate(STUDENTS, 1)) if notes else "(not given)"
    wrong = "\n".join(f"{cid}: {c['wrong_version']}" for cid, c in gold["contradictions"].items())
    personal = "\n".join(f"{p['id']}: {p['text']}" for p in gold.get("personal", [])) or "(none)"
    numbered = "\n".join(f"{i}. {s}" for i, s in enumerate(sentences, 1))
    d = llm.json_obj(JUDGE_PROMPT.format(notes=note_block, facts=facts, wrong=wrong, personal=personal,
                                         sentences=numbered), effort=effort)
    rows = {r.get("n"): r for r in d.get("sentences", []) if isinstance(r, dict)}
    return [{"n": i, "text": s,
             "facts": [f for f in rows.get(i, {}).get("facts", []) if isinstance(f, str)],
             "wrong": [w.rstrip("w") for w in rows.get(i, {}).get("wrong", []) if isinstance(w, str)],
             "personal": [p for p in rows.get(i, {}).get("personal", []) if isinstance(p, str)],
             "heading": bool(rows.get(i, {}).get("heading")),
             "extra": bool(rows.get(i, {}).get("extra"))} for i, s in enumerate(sentences, 1)]


# ------------------------------------------------------------------ scoring
def score(gold, graded):
    ids = {f["id"] for f in gold["facts"]}
    present = {f for g in graded for f in g["facts"] if f in ids}
    wrong_present = {w for g in graded for w in g["wrong"]}
    content = [g for g in graded if not g["heading"]]
    contra = {}
    for cid, c in gold["contradictions"].items():
        r, w = c["fact"] in present, cid in wrong_present
        contra[cid] = "both kept" if r and w else "right only" if r else "wrong only" if w else "dropped"
    leaked = {p for g in graded for p in g.get("personal", [])}
    return {"personal_total": len(gold.get("personal", [])), "personal_leaked": len(leaked),
            "facts_total": len(ids), "facts_present": len(present),
            "gaps_total": len(gold["gaps"]), "gaps_present": len(set(gold["gaps"]) & present),
            "contradictions": contra,
            "sentences": len(content), "extra": sum(g["extra"] for g in content)}


def score_pipeline(gold, out, units, graded):
    by_text = {}
    for g in graded:
        by_text.setdefault(g["text"].strip(), g)
    prec, rec, lv = [], [], {"claim": 0, "topic": 0, "unsupported": 0}
    writers = {f["id"]: set(f["students"]) for f in gold["facts"]}
    for c in out["claims"]:
        lv[c["level"]] += 1
        if c["level"] == "unsupported":
            continue
        g = by_text.get(c["text"].strip())
        if not g or not (g["facts"] or g["wrong"]) or not c.get("cites"):
            continue
        cited = [units[i] for i in c["cites"] if i in units]
        good = [u for u in cited if set(u["facts"]) & set(g["facts"]) or set(u["wrong"]) & set(g["wrong"])]
        prec.append(len(good) / len(cited))
        for f in g["facts"]:
            if writers.get(f):
                rec.append(len({u["author"] for u in good if f in u["facts"]}) / len(writers[f]))
    tp, found = score_conflicts(gold, out["conflicts"])
    return {"levels": lv,
            "cite_precision": st.mean(prec) if prec else None, "cite_recall": st.mean(rec) if rec else None,
            "conflicts_flagged": len(out["conflicts"]), "conflicts_true": tp,
            "contradictions_detected": sorted(found), "contradictions_total": len(gold["contradictions"])}


def score_conflicts(gold, pairs):
    """Scoring rule v2 (after E1): a flagged pair counts as catching planted contradiction C
    when one side states C's wrong version and the other side is a content statement by a
    different student. (v1 also required the other side to be the gold fact's own line, which
    missed valid catches such as "L2 makes weights exactly 0" vs "L2 keeps weights small".)
    Returns (number of flagged pairs that are true catches, set of contradictions caught)."""
    tp, found = 0, set()
    for k in pairs:
        a, b = k["a"], k["b"]
        hit = None
        for x, y in ((a, b), (b, a)):
            for cid in x.get("wrong", []):
                if cid in gold["contradictions"] and x["author"] != y["author"] and (y.get("facts") or y.get("wrong")):
                    hit = cid
        if hit:
            tp += 1; found.add(hit)
    return tp, found


# ------------------------------------------------------------------ real and fake engines
def real_engines():
    from notesynth.adapters.llm_deepseek import DeepSeekAdapter
    from notesynth.pipeline.segment import segment
    from notesynth.pipeline import verify as V, nli as N
    from sentence_transformers import SentenceTransformer, util
    import torch
    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    emb = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device=dev)

    def sim(texts):
        e = emb.encode(texts, convert_to_tensor=True)
        return util.cos_sim(e, e).cpu().tolist()

    def contradictions(units, threshold, simf):
        items = list(units.values())
        S = simf([u["text"] for u in items])
        pairs, meta = [], []
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a, b = items[i], items[j]
                if a["author"] == b["author"] or S[i][j] < SIM_MIN:
                    continue
                pairs += [(a["text"], b["text"]), (b["text"], a["text"])]
                meta.append((a, b, S[i][j]))
        if not pairs:
            return []
        p = N.probs(pairs)
        found = []
        for k, (a, b, s) in enumerate(meta):
            sc = min(p[2 * k].get("contradiction", 0), p[2 * k + 1].get("contradiction", 0))
            if sc >= threshold:
                found.append({"a": a, "b": b, "score": sc, "similarity": s})
        return sorted(found, key=lambda f: -f["score"])

    def split(t):
        return segment(t, min_words=3) or ([t.strip()] if len(t.split()) >= 2 else [])

    return DeepSeekAdapter(), split, {"verify": V.verify, "contradictions": contradictions}, sim


def real_engines_light():
    from notesynth.adapters.llm_deepseek import DeepSeekAdapter
    from notesynth.pipeline.segment import segment

    def split(t):
        return segment(t, min_words=3) or ([t.strip()] if len(t.split()) >= 2 else [])
    return DeepSeekAdapter(), split, None, None


def fake_engines():
    """No AI at all: checks the plumbing and the scoring on the real corpus files."""
    import difflib

    def split(t):
        return [x.strip() for x in re.split(r"(?<=[.!?])\s+", t) if len(x.split()) >= 2]

    class FakeLLM:
        model = "fake"; usage_log = []
        def text(self, prompt, **k):          # baseline: echo every student line
            return "\n".join(l for l in prompt.splitlines() if l and not l.startswith(("---", "Below", "Week", "Combine", "Write")))
        def synthesise(self, topic, units, max_tokens=0):
            return [{"section": "", "text": t, "cites": [i]} for i, t in units.items()]
        def json_obj(self, prompt, **k):      # judge: match each sentence to the corpus line tags
            sents = re.findall(r"^(\d+)\. (.*)$", prompt.split("NOTES TO GRADE")[1], re.M)
            rows = []
            for n, s in sents:
                best = max(ALL_LINES, key=lambda l: difflib.SequenceMatcher(None, l["text"], s).ratio())
                rows.append({"n": int(n), "facts": best["facts"], "wrong": best["wrong"],
                             "heading": not best["facts"] and not best["wrong"], "extra": False})
            return {"sentences": rows}

    def verify(claims, units, thr):
        return [{**c, "level": "claim", "score": 1.0} for c in claims]

    def contradictions(units, thr, simf):
        items = list(units.values())
        return [{"a": a, "b": b, "score": 0.9} for a in items for b in items
                if a["author"] < b["author"] and a["wrong"] and set(b["facts"])]

    return FakeLLM(), split, {"verify": verify, "contradictions": contradictions}, None


ALL_LINES = []


# ------------------------------------------------------------------ main
def fmt(vals, pct=False):
    vals = [v for v in vals if v is not None]
    if not vals:
        return "-"
    m = st.mean(vals)
    s = f"{m:.0%}" if pct else f"{m:.2f}"
    if len(vals) > 1:
        lo, hi = min(vals), max(vals)
        s += f" ({lo:.0%}-{hi:.0%})" if pct else f" ({lo:.2f}-{hi:.2f})"
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--weeks", default="1,2,3,4")
    args = ap.parse_args()
    weeks = [int(w) for w in args.weeks.split(",")]

    llm, split, nli, sim = fake_engines() if args.fake else real_engines()
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    out_dir = ROOT / "eval" / "runs" / (f"E1-{stamp}" + ("-fake" if args.fake else ""))
    out_dir.mkdir(parents=True, exist_ok=True)

    records = []
    t_start = time.time()
    for wk in weeks:
        gold, smap, notes = load_week(wk)
        ALL_LINES.clear()
        ALL_LINES.extend(l for s in STUDENTS for l in smap["students"][s]["lines"])
        units = build_units(smap, split)
        print(f"\n=== Week {wk}: {gold['title']}  ({len(units)} statements from 6 students)", flush=True)
        for run in range(1, args.runs + 1):
            for system in ("baseline", "pipeline"):
                t0 = time.time()
                try:
                    out = run_baseline(llm, gold, notes) if system == "baseline" else run_pipeline(llm, gold, units, nli, sim)
                    # pipeline claims are graded one claim per line, so grades map back to citations
                    sents = ([c["text"] for c in out["shown"]] if system == "pipeline"
                             else split_output(out["text"], split))
                    graded = judge(llm, gold, sents, notes)
                    sc = score(gold, graded)
                    extra = score_pipeline(gold, out, units, graded) if system == "pipeline" else {}
                    rec = {"week": wk, "run": run, "system": system, "secs": round(time.time() - t0, 1),
                           **sc, **extra}
                    print(f"  run {run} {system:8}: facts {sc['facts_present']}/{sc['facts_total']}, "
                          f"personal leaked {sc['personal_leaked']}/{sc['personal_total']}, "
                          f"gaps {sc['gaps_present']}/{sc['gaps_total']}, added {sc['extra']}/{sc['sentences']}, "
                          f"contradictions {list(sc['contradictions'].values())}"
                          + (f", detected {extra['contradictions_detected']}" if extra else "")
                          + f"  [{rec['secs']:.0f}s]", flush=True)
                    (out_dir / f"w{wk}-r{run}-{system}.json").write_text(json.dumps(
                        {"output": {k: v for k, v in out.items() if k != "conflicts"},
                         "conflicts": [{"a": c["a"]["text"], "a_by": c["a"]["author"], "b": c["b"]["text"],
                                        "b_by": c["b"]["author"], "score": round(c["score"], 3)} for c in out.get("conflicts", [])],
                         "graded": graded, "score": rec}, indent=1, ensure_ascii=False, default=str))
                except Exception as e:
                    rec = {"week": wk, "run": run, "system": system, "error": f"{type(e).__name__}: {e}"}
                    print(f"  run {run} {system:8}: FAILED {rec['error'][:300]}", flush=True)
                records.append(rec)

    # ---------------------------------------------------------- report
    ok = [r for r in records if "error" not in r]
    usage = getattr(llm, "usage_log", [])
    cost = sum(u.get("prompt_tokens", 0) * 0.15e-6 + u.get("completion_tokens", 0) * 0.60e-6 for u in usage)

    def agg(system):
        rs = [r for r in ok if r["system"] == system]
        runs = sorted({r["run"] for r in rs})
        per_run = []
        for rn in runs:
            rr = [r for r in rs if r["run"] == rn]
            if len(rr) != len(weeks):
                continue
            c = {"both kept": 0, "right only": 0, "wrong only": 0, "dropped": 0}
            for r in rr:
                for v in r["contradictions"].values():
                    c[v] += 1
            pr = {"coverage": sum(r["facts_present"] for r in rr) / sum(r["facts_total"] for r in rr),
                  "gaps": sum(r["gaps_present"] for r in rr) / sum(r["gaps_total"] for r in rr),
                  "extra": sum(r["extra"] for r in rr) / max(1, sum(r["sentences"] for r in rr)),
                  "contra": c, "secs": sum(r["secs"] for r in rr),
                  "leak": sum(r["personal_leaked"] for r in rr) / max(1, sum(r["personal_total"] for r in rr))}
            if system == "pipeline":
                lv = {k: sum(r["levels"][k] for r in rr) for k in ("claim", "topic", "unsupported")}
                tot = max(1, sum(lv.values()))
                pr.update({"claim": lv["claim"] / tot, "topic": lv["topic"] / tot, "unsup": lv["unsupported"] / tot,
                           "cp": st.mean([r["cite_precision"] for r in rr if r["cite_precision"] is not None] or [0]),
                           "cr": st.mean([r["cite_recall"] for r in rr if r["cite_recall"] is not None] or [0]),
                           "det": sum(len(r["contradictions_detected"]) for r in rr) / sum(r["contradictions_total"] for r in rr),
                           "detp": sum(r["conflicts_true"] for r in rr) / max(1, sum(r["conflicts_flagged"] for r in rr)),
                           "flagged": sum(r["conflicts_flagged"] for r in rr)})
            per_run.append(pr)
        return per_run

    B, P = agg("baseline"), agg("pipeline")
    nC = 2 * len(weeks)
    L = [f"# Experiment 1: baseline vs pipeline", "",
         f"{datetime.now():%d %B %Y, %H:%M}. Corpus v2 (v1 + personal remarks), weeks {weeks}, {args.runs} runs per system, "
         f"model {getattr(llm, 'model', '?')}" + (" (FAKE self-test - not real results)" if args.fake else "") + ".",
         f"Total time {time.time()-t_start:.0f}s, API cost ~${cost:.3f} (off-peak prices).", "",
         "Mean over complete runs, (min-max) across runs.", "",
         "| Metric | Baseline (plain API) | Pipeline |", "|---|---|---|",
         f"| Coverage of gold facts | {fmt([r['coverage'] for r in B], True)} | {fmt([r['coverage'] for r in P], True)} |",
         f"| Single-student facts kept (gaps) | {fmt([r['gaps'] for r in B], True)} | {fmt([r['gaps'] for r in P], True)} |",
         f"| Sentences adding content no student wrote | {fmt([r['extra'] for r in B], True)} | {fmt([r['extra'] for r in P], True)} |",
         f"| Personal remarks leaked into class notes | {fmt([r['leak'] for r in B], True)} | {fmt([r['leak'] for r in P], True)} |"]
    for k in ("both kept", "right only", "wrong only", "dropped"):
        L.append(f"| Contradictions: {k} (of {nC}) | {fmt([r['contra'][k] for r in B])} | {fmt([r['contra'][k] for r in P])} |")
    L += [f"| Time per run (all weeks) | {fmt([r['secs'] for r in B])}s | {fmt([r['secs'] for r in P])}s |", "",
          "Pipeline only:", "",
          "| Metric | Value |", "|---|---|",
          f"| Claims verified against their citations | {fmt([r.get('claim') for r in P], True)} |",
          f"| Claims re-attributed to another statement (topic fallback) | {fmt([r.get('topic') for r in P], True)} |",
          f"| Claims withheld as unsupported | {fmt([r.get('unsup') for r in P], True)} |",
          f"| Citation precision | {fmt([r.get('cp') for r in P], True)} |",
          f"| Citation recall (share of a fact's writers cited) | {fmt([r.get('cr') for r in P], True)} |",
          f"| Planted contradictions detected by NLI | {fmt([r.get('det') for r in P], True)} |",
          f"| Flagged disagreements that are planted ones | {fmt([r.get('detp') for r in P], True)} |",
          f"| Disagreements flagged in total | {fmt([r.get('flagged') for r in P])} |", ""]
    fails = [r for r in records if "error" in r]
    if fails:
        L += ["Failed runs:", ""] + [f"- week {r['week']} run {r['run']} {r['system']}: {r['error'][:200]}" for r in fails]
    (out_dir / "RESULTS.md").write_text("\n".join(L) + "\n")
    with open(ROOT / "eval" / "experiments.jsonl", "a") as f:
        f.write(json.dumps({"experiment": "E1", "at": stamp, "fake": args.fake, "weeks": weeks, "runs": args.runs,
                            "model": getattr(llm, "model", "?"), "cost_usd": round(cost, 4),
                            "records": records}, default=str) + "\n")
    print("\n" + "\n".join(L))
    print(f"\nSaved: {out_dir.relative_to(ROOT)}/RESULTS.md")


if __name__ == "__main__":
    main()

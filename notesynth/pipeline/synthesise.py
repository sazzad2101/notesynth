"""
The whole NoteSynth pipeline for one week, as FROZEN on 17 Oct 2026 (after Experiment 5).

Plain English, step by step:
  1. Personal remarks are cut out of every note line (personal.py).
  2. What is left is cut into short statements, each remembering who wrote it (segment.py).
  3. DeepSeek writes the week's class notes, every sentence citing the statement numbers it used.
  4. Every sentence is fact-checked twice:
       - DeepSeek, asked only "do the students' notes say this?" (check_llm.py, thinking LOW) - this DECIDES;
       - the local NLI model (verify.py) - an independent score, stored with the sentence.
  5. Disagreements between students are found (conflict.py: NLI + similarity net, DeepSeek confirms).
  6. Safeguard against silent correction: a sentence that matches one side of a confirmed
     disagreement, and that NLI also supports (>= 0.5), is never withheld - it is shown as a disagreement.
  7. Sentences that fail the check are WITHHELD (kept in the record, not shown to students).
  8. Each shown sentence carries how many students back it (from its citations).

Experiment evidence for each choice: docs/RESEARCH-LOG.md (E1-E5).

run_week() takes ready-made units so the evaluation can pass tagged units; make_units()
builds them from raw note text, exactly as the app will.
"""
from .check_llm import check
from .conflict import find_disagreements
from .personal import clean_line

NLI_SAFEGUARD = 0.5
CHECK_EFFORT = "low"


def make_units(notes: dict, split) -> dict:
    """notes: author -> raw note text. Returns id -> {text, author, line}."""
    units, uid = {}, 1
    for author, text in notes.items():
        for n, raw in enumerate(text.splitlines(), 1):
            kept, _ = clean_line(raw)
            if not kept:
                continue
            for sent in split(kept):
                units[uid] = {"text": sent, "author": author, "line": n}
                uid += 1
    return units


def context_of(units: dict) -> dict:
    """The previous statement by the same author (the line before in their note)."""
    ids, ctx = list(units), {}
    for k, i in enumerate(ids):
        if k and units[ids[k - 1]]["author"] == units[i]["author"]:
            ctx[i] = units[ids[k - 1]]["text"]
    return ctx


def run_week(topic: str, units: dict, llm, probs_fn, sim_fn, max_tokens: int = 16000) -> dict:
    from . import verify as V
    V.probs = probs_fn                       # same model in the app; a stand-in in self-tests
    texts = {i: u["text"] for i, u in units.items()}

    # 3. write, citing statements
    claims = llm.synthesise(topic, texts, max_tokens=max_tokens)

    # 4a. independent NLI score (statement + previous line as context)
    scores = V.score_claims(claims, texts, context_of(units))
    # 4b. DeepSeek check - decides
    verdicts = check([c["text"] for c in claims], units, llm, effort=CHECK_EFFORT)

    # 5. disagreements between students
    ids = list(units)
    S = sim_fn([units[i]["text"] for i in ids])
    disagreements = find_disagreements(units, probs_fn, S, llm)
    in_dis = {d["a"] for d in disagreements} | {d["b"] for d in disagreements}

    out = []
    for c, s, v in zip(claims, scores, verdicts):
        nli = max(s["cited"], s["best"])
        linked = set(c.get("cites", [])) | set(v["ids"]) | ({s["best_id"]} if s["best_id"] else set())
        safeguard = bool(linked & in_dis) and nli >= NLI_SAFEGUARD
        if v["supported"] is True:
            keep, why = True, "checked"
        elif v["supported"] is None:                 # DeepSeek gave no verdict: fall back to NLI
            keep, why = nli >= NLI_SAFEGUARD, "nli-fallback"
        elif safeguard:
            keep, why = True, "disagreement-safeguard"
        else:
            keep, why = False, "not-in-notes"
        support = set(c.get("cites", [])) | set(v["ids"])
        out.append({**c, "nli": round(nli, 3), "nli_best_id": s["best_id"], "check": v["supported"],
                    "check_ids": v["ids"], "kept": keep, "why": why,
                    "in_disagreement": bool(linked & in_dis),
                    "students": sorted({units[i]["author"] for i in support if i in units})})
    return {"claims": out,
            "shown": [c for c in out if c["kept"]],
            "withheld": [c for c in out if not c["kept"]],
            "disagreements": [{"a": d["a"], "b": d["b"], "nli": round(d["nli"], 3)} for d in disagreements]}

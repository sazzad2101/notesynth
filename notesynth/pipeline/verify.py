"""
Cite-then-verify (spec section 4, claim attribution).

Every claim the LLM writes is checked against the statements it cited:
  claim        - the cited statements really do support it
  topic        - the citation was wrong, but SOMETHING in the week supports it
                 (the IR's per-topic fallback; recorded, never hidden)
  unsupported  - nothing any student wrote supports it -> withheld from display

Change after Experiment 1 (15 Oct 2026): student notes lean on the line before
("ReLU fixes THIS a lot..."). Checked alone, such a line supports nothing, so
true claims were withheld. Each statement is now checked together with the
previous line of the same student's note ("context").

score_claims() returns the raw entailment scores so the threshold can be tuned
on a development split; decide() applies a threshold.
"""
from .nli import probs


def _premise(i, units, context):
    pre = (context or {}).get(i)
    return f"{pre} {units[i]}" if pre else units[i]


def score_claims(claims, units, context=None):
    """For each claim: entailment from its cited statements, and the best single
    statement in the whole week (for the fallback)."""
    cited_pairs = [(" ".join(_premise(c, units, context) for c in cl["cites"] if c in units) or "", cl["text"])
                   for cl in claims]
    cited = probs(cited_pairs)
    ids = list(units)
    all_pairs = [(_premise(u, units, context), cl["text"]) for cl in claims for u in ids]
    every = probs(all_pairs) if ids else []
    out = []
    for k, cl in enumerate(claims):
        row = every[k * len(ids):(k + 1) * len(ids)]
        best = max(range(len(ids)), key=lambda j: row[j].get("entailment", 0.0)) if ids else None
        out.append({"cited": cited[k].get("entailment", 0.0) if cl["cites"] else 0.0,
                    "best": row[best].get("entailment", 0.0) if ids else 0.0,
                    "best_id": ids[best] if ids else None})
    return out


def decide(claims, scores, threshold):
    res = []
    for cl, s in zip(claims, scores):
        if cl["cites"] and s["cited"] >= threshold:
            res.append({**cl, "level": "claim", "score": s["cited"]})
        elif s["best"] >= threshold:
            res.append({**cl, "cites": [s["best_id"]], "level": "topic", "score": s["best"]})
        else:
            res.append({**cl, "level": "unsupported", "score": max(s["cited"], s["best"])})
    return res


def verify(claims, units, threshold, context=None):
    return decide(claims, score_claims(claims, units, context), threshold)

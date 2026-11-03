"""
Disagreement detection between DIFFERENT students (R8), in two stages.

Plain English: first a fast, cheap net (the local NLI model) catches anything
that LOOKS like two students contradicting each other. Then each catch is
double-checked by asking the LLM one narrow question: "do these two statements
make incompatible claims about the same thing?" The system still never says
which student is right - only that they cannot both be.

Why two stages (Experiment 1, 15 Oct 2026): NLI alone flagged 44 pairs across
4 weeks and only ~4 were real. It confuses DIFFERENT-subject statements that
sound opposite ("overfit = good on train, bad on unseen" vs "underfit = bad even
on train") with real disagreement, and it compared headings. It also missed
planted mistakes. So stage 1 is made wider (to catch more) and stage 2 removes
the false alarms.

  stage 0  skip heading-like statements ("2. Gradient descent", "wk4 regularisation")
  stage 1  candidates: different students, related topic (embedding similarity),
           NLI contradiction averaged over both directions >= CAND_MIN
  stage 2  LLM confirms "same subject AND incompatible" (thinking off, one call per batch)
"""
import json
import re

CAND_MIN = 0.5      # stage-1 net: deliberately wide
SIM_MIN = 0.5       # only compare statements about related things
SIM_ONLY = 0.65     # added after Experiment 2: pairs THIS similar go to the LLM check even when NLI
                    # sees no contradiction (NLI missed "sigmoid 0..1" vs "-1..1", "ReLU max(0,x)"
                    # vs "0..1", dropout at prediction time). The LLM check removes the false alarms.

_OPS = re.compile(r"[=:>→<]|->|\d")


def is_heading(text: str) -> bool:
    t = text.strip()
    words = t.split()
    if re.match(r"^\(?\d+[.)]\s", t) and len(words) <= 5:
        return True
    if re.search(r"\b(?:week|wk|lecture|lect|notes?)\s*\d*\b", t, re.I) and len(words) <= 6 and not re.search(r"[=→]|->", t):
        return True
    return len(words) <= 3 and not _OPS.search(t)


CONFIRM_PROMPT = """Two students took notes in the same lecture. For each numbered pair below,
answer two questions:
- "same": are both statements about the SAME specific thing (same concept, same property)?
- "incompatible": if same, do they make claims that cannot both be true?
Statements about different things (e.g. overfitting vs underfitting, a large vs a small
learning rate, linear vs logistic regression) are NOT incompatible.
Do not judge which one is correct.

{pairs}

Reply with JSON only:
{{"pairs": [{{"n": 1, "same": true, "incompatible": false}}]}}"""


def candidates(units: dict, probs_fn, sim_matrix, sim_min=SIM_MIN, cand_min=CAND_MIN, sim_only=None) -> list[dict]:
    ids = list(units)
    items = [units[i] for i in ids]
    pairs, meta = [], []
    for x in range(len(items)):
        for y in range(x + 1, len(items)):
            a, b = items[x], items[y]
            if a["author"] == b["author"] or is_heading(a["text"]) or is_heading(b["text"]):
                continue
            if sim_matrix[x][y] < sim_min:
                continue
            pairs += [(a["text"], b["text"]), (b["text"], a["text"])]
            meta.append((ids[x], ids[y], sim_matrix[x][y]))
    if not pairs:
        return []
    p = probs_fn(pairs)
    out = []
    for k, (ia, ib, s) in enumerate(meta):
        c1, c2 = p[2 * k].get("contradiction", 0), p[2 * k + 1].get("contradiction", 0)
        score = (c1 + c2) / 2
        if score >= cand_min or (sim_only is not None and s >= sim_only):
            out.append({"a": ia, "b": ib, "nli": score, "nli_min": min(c1, c2), "similarity": s,
                        "via": "nli" if score >= cand_min else "similarity"})
    return sorted(out, key=lambda c: -c["nli"])


def confirm(cands: list[dict], units: dict, llm, batch=30) -> list[dict]:
    """Stage 2. Returns the candidates the LLM confirms, each with the verdict attached."""
    kept = []
    for start in range(0, len(cands), batch):
        chunk = cands[start:start + batch]
        listing = "\n".join(f'{n}. A: "{units[c["a"]]["text"]}"\n   B: "{units[c["b"]]["text"]}"'
                            for n, c in enumerate(chunk, 1))
        d = llm.json_obj(CONFIRM_PROMPT.format(pairs=listing), max_tokens=4000, effort="none")
        verdict = {r.get("n"): r for r in d.get("pairs", []) if isinstance(r, dict)}
        for n, c in enumerate(chunk, 1):
            v = verdict.get(n, {})
            if v.get("same") and v.get("incompatible"):
                kept.append({**c, "confirmed": True})
    return kept


def find_disagreements(units, probs_fn, sim_matrix, llm=None):
    """The full detector used by the app: stage 1, then stage 2 if an LLM is given."""
    c = candidates(units, probs_fn, sim_matrix, sim_only=SIM_ONLY if llm else None)
    return confirm(c, units, llm) if llm else c


# Experiment-1 behaviour, kept for comparison (ablation): both directions >= 0.8, no heading
# filter, similarity >= 0.45, no confirmation.
def nli_only_e1(units, probs_fn, sim_matrix, threshold=0.8, sim_min=0.45):
    ids = list(units)
    items = [units[i] for i in ids]
    pairs, meta = [], []
    for x in range(len(items)):
        for y in range(x + 1, len(items)):
            a, b = items[x], items[y]
            if a["author"] == b["author"] or sim_matrix[x][y] < sim_min:
                continue
            pairs += [(a["text"], b["text"]), (b["text"], a["text"])]
            meta.append((ids[x], ids[y]))
    if not pairs:
        return []
    p = probs_fn(pairs)
    return [{"a": ia, "b": ib, "nli": min(p[2 * k].get("contradiction", 0), p[2 * k + 1].get("contradiction", 0))}
            for k, (ia, ib) in enumerate(meta)
            if min(p[2 * k].get("contradiction", 0), p[2 * k + 1].get("contradiction", 0)) >= threshold]

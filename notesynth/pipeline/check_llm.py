"""
Second opinion for the fact-checker (added for Experiment 4, 17 Oct 2026).

Plain English: the NLI fact-checker is like a marker who passes any sentence that
is "on the right topic". Experiment 3 showed it lets through true-sounding facts
that no student wrote (e.g. "Weight pruning removes small weights after training"
scored 0.82). So we ask DeepSeek a narrow question: "Do these students' notes
actually say this?" - judged ONLY against the notes, never against what is true
in the real world.

check() sends a whole week's statements once, plus all sentences to check, and
gets back a yes/no per sentence with the statement ids that support it.
A sentence the model skips comes back as None (the caller decides; the app
falls back to the NLI verdict).
"""
import random

CHECK_PROMPT = """You are checking a summary against what students actually wrote in their lecture notes.

STATEMENTS from the students' notes for this week (each student's note is in its own block, in the order they wrote it):
{statements}

SENTENCES from the summary:
{sentences}

For each sentence decide:
- "supported": true  -> the statements say this, or it follows directly from them. Paraphrase is fine; combining two statements is fine.
- "supported": false -> no statement says it, it adds a detail or fact no statement gives, or it contradicts what the students wrote.

Rules:
1. Judge ONLY against the statements above. Do not use your own knowledge. A sentence that is true in the real world but that no student wrote is NOT supported.
2. Students sometimes disagree or make mistakes. A sentence that reports what one student wrote IS supported, even if it is wrong.
3. Give the ids of the statements that support each supported sentence.

Return JSON only, one entry per sentence, in this shape:
{{"results": [{{"n": 1, "supported": true, "ids": [3, 7]}}, {{"n": 2, "supported": false, "ids": []}}]}}"""


def statements_block(units):
    """units: id -> {"text", "author"}. Groups by author so each line's context is visible."""
    out, last = [], object()
    for i, u in units.items():
        if u["author"] != last:
            out.append(f"--- note {len([x for x in out if x.startswith('---')]) + 1} ---")
            last = u["author"]
        out.append(f"[{i}] {u['text']}")
    return "\n".join(out)


def check(texts, units, llm, effort="low", batch=40, seed=0):
    # effort "low", not "none": in E5 thinking none hid 2 real student-mistake sentences (silent correction).
    """texts: list of sentences. Returns a list of {"supported": bool|None, "ids": [...]}.
    Sentences are shuffled before sending so their position gives nothing away."""
    order = list(range(len(texts)))
    random.Random(seed).shuffle(order)
    res = [{"supported": None, "ids": []} for _ in texts]
    block = statements_block(units)
    for b in range(0, len(order), batch):
        chunk = order[b:b + batch]
        sents = "\n".join(f"{n + 1}. {texts[k]}" for n, k in enumerate(chunk))
        d = llm.json_obj(CHECK_PROMPT.format(statements=block, sentences=sents),
                         max_tokens=4000, effort=effort)
        for r in d.get("results", []) if isinstance(d, dict) else []:
            try:
                n = int(r.get("n")) - 1
            except (TypeError, ValueError):
                continue
            if 0 <= n < len(chunk) and isinstance(r.get("supported"), bool):
                ids = [int(x) for x in r.get("ids", []) if str(x).isdigit() and int(x) in units]
                res[chunk[n]] = {"supported": r["supported"], "ids": ids}
    return res


def combine(nli_score, llm_verdict, lo, hi):
    """Hybrid rule. NLI below lo -> withhold; at or above hi -> keep; in between,
    the LLM decides. If the LLM gave no verdict, fall back to NLI at the midpoint.
    lo=0 means the LLM decides everything below hi; hi>1 means every sentence NLI
    keeps must also pass the LLM (the "both must agree" rule)."""
    if nli_score < lo:
        return False
    if nli_score >= hi:
        return True
    if llm_verdict is None:
        return nli_score >= (lo + min(hi, 1.0)) / 2
    return llm_verdict

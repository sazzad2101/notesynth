"""
What every LLM adapter shares: the synthesis prompt, the shape of the answer,
and the check that the model only cited ids that really exist.

Keeping these in one place means a model comparison is fair: every provider
gets exactly the same instructions.
"""

SCHEMA = {
    "type": "object",
    "properties": {
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "section": {"type": "string"},
                    "text": {"type": "string"},
                    "cites": {"type": "array", "items": {"type": "integer"}},
                },
                "required": ["section", "text", "cites"],
            },
        }
    },
    "required": ["claims"],
}

PROMPT = """You are building one master set of class notes on the topic "{topic}"
from statements several students wrote down in the same lecture.

Each statement has a numeric id in square brackets.

{units}

Rules:
- Write the synthesis as a list of short, clear claims grouped under a few section headings.
- EVERY claim must cite the id(s) of the statement(s) it is based on. No exceptions.
- When several statements say the same thing, write it once and cite all of them.
- Use ONLY information present in the statements. Add nothing from your own knowledge.
- When statements CONFLICT, do not choose between them and do not comment on the conflict.
  Write each version as its own separate claim, citing only the statement(s) behind that
  version. (The system detects and labels disagreements itself.)
- Keep every distinct point, including ones only one student wrote down.
- Ignore personal remarks students wrote for themselves: reminders, to-dos, questions to
  themselves, admin (quiz dates, deadlines), page or slide references, and emphasis marks
  such as stars, "!!" or "??". Never include them in the notes.
- Never mention statement numbers, ids or "students" inside the claim text. Write the
  claims as plain notes; the citations go only in "cites".
"""

# Providers without strict schema enforcement (DeepSeek's JSON mode) get the
# required shape spelled out, with an example, as their docs recommend.
JSON_INSTRUCTIONS = """
Reply with JSON only, in exactly this format:
{"claims": [{"section": "Section heading", "text": "One claim.", "cites": [1, 4]}]}
"""


def listing(units: dict[int, str]) -> str:
    return "\n".join(f"[{uid}] {text}" for uid, text in units.items())


def clean_claims(claims: list, units: dict[int, str]) -> list[dict]:
    """The model is told to cite real ids. Never trust that it did."""
    valid = set(units)
    out = []
    for c in claims or []:
        if not isinstance(c, dict) or not str(c.get("text", "")).strip():
            continue
        cites = c.get("cites") or []
        if not isinstance(cites, list):
            cites = [cites]
        clean = []
        for i in cites:
            try:
                i = int(i)
            except (TypeError, ValueError):
                continue
            if i in valid and i not in clean:
                clean.append(i)
        out.append({"section": str(c.get("section", "")).strip(),
                    "text": str(c["text"]).strip(), "cites": clean})
    return out

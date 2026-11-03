"""
Personal remarks -> kept in the student's own notes, never sent to the class synthesis.

Plain English: students write things for themselves - stars, "!!", "??",
"ask Aisyah", "rewatch at 30 min", "[REF: slide 12]", "quiz week 3!". Those are
useful to the writer and noise (or private) to everyone else. This stage runs
BEFORE anything reaches the AI:

  1. whole lines that are only a personal remark are dropped
     (reminders, to-dos, questions to self, admin like quiz/due dates,
      "idk", "lol", page/slide references)
  2. personal fragments inside a content line are cut out, and the content kept
     ("Precision = TP/(TP+FP) ★ exam"  ->  "Precision = TP/(TP+FP)")

It is rule-based on purpose: deterministic, explainable, and testable with unit
tests. The synthesis prompt also tells the AI to ignore personal remarks, as a
second line of defence. Known limit: rules only catch the patterns listed here;
real students will invent new ones (to be checked in user testing).
"""
import re

# ---------------------------------------------------------------- inline fragments
_SYMBOLS = r"[★☆⭐✓✔✗✘❗❓‼⁉♥❤]+"
INLINE = [
    re.compile(r"\[(?:ref|see|src|slide|pg?)\b[^\]]*\]", re.I),                       # [REF: slide 12]
    re.compile(r"\((?:cf\.?|see|ref|refer)\b[^)]*\)", re.I),                         # (cf. textbook p.42) (see recording 14:20)
    re.compile(r"\((?:imp|important|exam|v imp|very important)!*\)", re.I),          # (imp!)
    re.compile(r"\s*<-+\s*(?:ask|check|see|remember|revise|todo)\b.*$", re.I),       # <- ask in tutorial
    re.compile(r"\s*\?{2,}\s*(?:not sure|idk|confused|unsure)?\.?\s*$", re.I),       # ?? not sure
    re.compile(r"\s*(?:not sure|idk)\s*\?*\s*$", re.I),
    re.compile(r"\s*!{2,}"),                                                         # !! !!!
    re.compile(r"\s*\*{2,}\s*$"),                                                    # *** at the end
    re.compile(r"\s*" + _SYMBOLS + r"\s*(?:exam|imp|important)?!*\s*$", re.I),       # ★ exam
    re.compile(_SYMBOLS),
]

# ---------------------------------------------------------------- whole-line remarks
LINE = [
    re.compile(r"^\(?\s*(?:todo|to-do|to do|reminder|note to self|me:)\b", re.I),
    # "ask Dr. Lee", "email the tutor", "ask Aisyah" (a capitalised name - case-sensitive on purpose,
    # so "we ask the model" is not caught)
    re.compile(r"\b(?i:ask|email|message|check with|remind)\s+(?:(?i:dr\.?|prof\.?|sir|miss|madam|the lecturer|lecturer|tutor)\b|[A-Z][a-z]+\b)"),
    re.compile(r"\bask\b.*\b(?:abt|about)\b", re.I),
    re.compile(r"\bask (?:in|during|at|next)\s+(?:class|tutorial|tut|lecture|lab|week)\b", re.I),
    re.compile(r"\b(?:re-?watch|re-?listen|redo|revise|review)\b.*\b(?:lecture|recording|video|this|tut|tutorial|q\d+|part)\b", re.I),
    re.compile(r"\b(?:get|borrow|copy)\b.*\b(?:slides|notes)\b.*\bfrom\b", re.I),
    re.compile(r"\bmissed\b.*\b(?:lecture|class|minutes|part)\b", re.I),
    re.compile(r"\b(?:quiz|midterm|mid-term|final exam|exam question|on the exam|on the quiz|for the exam)\b", re.I),
    re.compile(r"\b(?:due|deadline|submit|submission)\b.*\b(?:wk|week|mon|tue|wed|thu|fri|sat|sun|\d)", re.I),
    re.compile(r"\b(?:idk|i don'?t (?:get|understand|know)|dont (?:get|understand)|confus(?:ed|ing)|lol|lmao|ugh)\b", re.I),
    re.compile(r"^\(?\s*(?:check|see|look at|refer to)\s+(?:the\s+)?(?:slides?|textbook|book|recording|notes|pg|p\.)", re.I),
    re.compile(r"^\(?\s*(?:check|see)\b.*\b(?:p\.|pg|page|slide)\s*\d+", re.I),
    re.compile(r"^\W*$"),                                                            # only symbols
]


def clean_line(text: str) -> tuple[str | None, list[str]]:
    """Returns (content to share or None if the whole line is personal, removed parts)."""
    original = text
    removed = []
    # 1. cut personal fragments out first, so a real fact with "<- ask in tutorial" on the end survives
    for rx in INLINE:
        for m in rx.finditer(text):
            if m.group(0).strip():
                removed.append(m.group(0).strip())
        text = rx.sub("", text)
    text = re.sub(r"\s{2,}", " ", text).strip(" -–—:;,")
    # 2. then decide whether what is left is a personal remark as a whole
    for rx in LINE:
        if rx.search(text):
            return None, [original.strip()]
    if len(re.sub(r"\W", "", text)) < 2:            # nothing meaningful left
        return None, [original.strip()]
    return text, removed


def split_personal(note_text: str) -> tuple[str, list[str]]:
    """Whole note -> (text to share with the class, list of personal remarks removed)."""
    keep, removed = [], []
    for line in note_text.splitlines():
        if not line.strip():
            continue
        kept, rem = clean_line(line)
        removed += rem
        if kept:
            keep.append(kept)
    return "\n".join(keep), removed

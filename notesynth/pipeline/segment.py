"""
Note text -> claim units.

Plain English: student notes are bullets, fragments and arrows, not essays.
This strips the bullet marks and cuts each line into sentences, so every piece
can be traced back to the note it came from. How finely you cut here is how
finely you can later say "this sentence came from these students".
"""
import re

import spacy

_nlp = None
# A list number must be followed by a space: "1. Types" is a bullet, "127.0.0.1" is not.
# (Bug found in the final evaluation, 17 Oct 2026: "127.0.0.1 is loopback" became "0.0.1 is loopback".)
_BULLET = re.compile(r"^\s*([-*•·>]+|\d+[.)](?=\s))\s*")


def _model():
    global _nlp
    if _nlp is None:
        _nlp = spacy.load("en_core_web_sm", disable=["ner", "lemmatizer"])
    return _nlp


def segment(text: str, min_words: int = 3) -> list[str]:
    out = []
    for line in text.splitlines():
        line = _BULLET.sub("", line).strip()
        if not line:
            continue
        for sent in _model()(line).sents:
            s = sent.text.strip()
            if len(s.split()) >= min_words:
                out.append(s)
    return out

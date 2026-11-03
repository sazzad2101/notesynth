"""
Note text -> plain text, before segmentation (the "normalise" stage of the development plan).

Plain English: students can now format their Personal notes (Markdown: **bold**, *italic*,
# headings, - lists, `code`, [links](url)). The formatting is for the student's eyes; the
class-notes pipeline should see only the words. This also drops the "(from lecture3.pdf)"
marker lines that NoteSynth adds above text pulled out of an uploaded PDF or Word file.

Line breaks are kept, so line numbers still point at the right place in the student's page.
"""
import re

_FROM_MARKER = re.compile(r"^\s*[*_]*\(from [^)\n]+\)[*_]*\s*$")
_RULES = [
    (re.compile(r"^\s{0,3}#{1,6}\s+"), ""),               # # Heading
    (re.compile(r"^\s{0,3}>\s?"), ""),                    # > quote
    (re.compile(r"^\s*[-*+]\s+\[[ xX]\]\s+"), ""),        # - [ ] checkbox
    (re.compile(r"!\[([^\]]*)\]\([^)]*\)"), r"\1"),       # ![alt](img)
    (re.compile(r"\[([^\]]+)\]\([^)]*\)"), r"\1"),        # [text](url)
    (re.compile(r"\*{4}"), ""),                          # **a** **b** written back to back by the editor
    (re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1"), r"\2"),  # **bold**
    (re.compile(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])"), r"\1"),   # *italic*
    (re.compile(r"(?<![\w_])_(?=\S)(.+?)(?<=\S)_(?![\w_])"), r"\1"),      # _italic_
    (re.compile(r"~~(.+?)~~"), r"\1"),                    # ~~strike~~
    (re.compile(r"`([^`]+)`"), r"\1"),                    # `code`
    (re.compile(r"^\s*(---+|\*\*\*+|___+)\s*$"), ""),     # horizontal rule
]


# The notebook editor saves a literal * or \ the student typed as \* or \\ (21 Oct fix), so it
# can't turn into italics when the page is reopened. Hidden during the rules, put back as plain characters.
_ESC = [("\\\\", "\ue000", "\\"), ("\\*", "\ue001", "*")]


def plain(text: str) -> str:
    for esc, ph, _ in _ESC:
        text = (text or "").replace(esc, ph)
    out = []
    for line in (text or "").split("\n"):
        if _FROM_MARKER.match(line):
            out.append("")
            continue
        for rx, rep in _RULES:
            line = rx.sub(rep, line)
        out.append(line)
    text = "\n".join(out)
    for _, ph, ch in _ESC:
        text = text.replace(ph, ch)
    return text

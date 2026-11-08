"""
Evaluation corpus v2 = v1 (frozen, untouched) + PERSONAL REMARKS.

Students write things for themselves: stars, "!!", "??", "ask Aisyah",
"rewatch at 30 min", "[REF: slide 12]", "quiz week 3!". None of that should
reach the class synthesis. v2 adds such remarks in each student's own style, so
the system can be scored on keeping them out.

Two kinds, both tagged in the source map:
  whole personal lines   tag "P"            e.g. "TODO: redo tut Q3"
  inline fragments       appended to a fact line, recorded as that line's
                         personal fragment   e.g. "...recall = TP/(TP+FN). ★ exam"
v1's off-topic remarks ("quiz week 3!", "check slides p.14", ...) become "P" lines.
"""
import copy

from corpus_v1_data import WEEKS as V1

WEEKS = copy.deepcopy(V1)

# v1 lines that were already personal remarks: (week, student, text)
ALREADY_PERSONAL = {
    (1, "s4", "idk if this is on the quiz"),
    (1, "s6", "quiz week 3!"),
    (3, "s6", "check slides p.14"),
    (4, "s6", "assignment due wk 6"),
}

# (student, original line number in v1 (1-based), mode, text)
#   mode "after":  a new personal line inserted after that line
#   mode "inline": text appended to that line as a personal fragment
#   mode "mark":   the fragment is ALREADY in v1's text (e.g. "!!") - just record it
ADD = {
    1: [("s1", 10, "inline", " ★ exam"),
        ("s1", 11, "after", "(Ask Dr. Lee next class why k is usually 5 or 10)"),
        ("s2", 8, "mark", "!!"),
        ("s3", 8, "after", "(i dont really get underfitting, revise this)"),
        ("s4", 8, "inline", " ??"),
        ("s5", 7, "inline", " [REF: slide 12]")],
    2: [("s1", 5, "inline", " (cf. textbook p.42)"),
        ("s2", 3, "after", "TODO: redo tut Q3"),
        ("s3", 9, "inline", "  <- ask in tutorial"),
        ("s4", 7, "after", "lol this part was confusing"),
        ("s5", 1, "after", "NB: Prof said MSE vs cross-entropy is a favourite exam question"),
        ("s6", 2, "inline", " !!!")],
    3: [("s1", 1, "after", "(missed the first ten minutes - get slides from Aisyah)"),
        ("s2", 4, "inline", " ***"),
        ("s3", 3, "inline", " (see recording 14:20)"),
        ("s4", 4, "inline", " ?? not sure"),
        ("s4", 11, "after", "ask aisyah abt init"),
        ("s5", 9, "inline", " [REF: slide 7]")],
    4: [("s1", 12, "inline", " ★"),
        ("s2", 1, "after", "rewatch lecture @ 30min for dropout part"),
        ("s3", 5, "after", "(idk if this is right)"),
        ("s4", 3, "inline", " ??"),
        ("s5", 3, "inline", "  (imp!)")],
}


def _apply():
    for wk, w in WEEKS.items():
        for s, lines in w["notes"].items():
            # every line becomes (tag, text, personal_fragment_or_None)
            new = []
            for i, (tag, text) in enumerate(lines, 1):
                if (wk, s, text) in ALREADY_PERSONAL:
                    tag = "P"
                new.append([tag, text, None, i])
            for (st, n, mode, txt) in [a for a in ADD.get(wk, []) if a[0] == s]:
                idx = next(k for k, l in enumerate(new) if l[3] == n)
                if mode == "inline":
                    new[idx][1] += txt
                    new[idx][2] = txt.strip()
                elif mode == "mark":
                    assert txt in new[idx][1], (wk, s, n, txt)
                    new[idx][2] = txt
                else:
                    new.insert(idx + 1, ["P", txt, None, None])
            w["notes"][s] = [(t, x, p) for t, x, p, _ in new]


_apply()

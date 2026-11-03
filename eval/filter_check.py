"""How well does the personal-remark filter do on corpus v2? No AI involved.
Run: python eval/filter_check.py"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from notesynth.pipeline.personal import clean_line

C = ROOT / "eval" / "corpus" / "v2"
p_lines = p_lines_ok = frags = frags_ok = content = content_dropped = content_damaged = 0
problems = []
for wk in (1, 2, 3, 4):
    smap = json.loads((C / f"week{wk}" / "source_map.json").read_text())
    for s, d in smap["students"].items():
        for ln in d["lines"]:
            kept, removed = clean_line(ln["text"])
            if ln["personal_line"]:
                p_lines += 1
                p_lines_ok += kept is None
                if kept is not None: problems.append(f"w{wk} {s} personal line kept: {ln['text']!r}")
            elif ln["facts"] or ln["wrong"]:
                content += 1
                if kept is None:
                    content_dropped += 1; problems.append(f"w{wk} {s} CONTENT DROPPED: {ln['text']!r}")
                    continue
                if ln["personal_fragment"]:
                    frags += 1
                    ok = ln["personal_fragment"] not in kept
                    frags_ok += ok
                    if not ok: problems.append(f"w{wk} {s} fragment kept: {ln['text']!r} -> {kept!r}")
                expected = ln["text"].replace(ln["personal_fragment"] or "\x00", "").strip(" -").strip()
                if kept.replace(" ", "") != expected.replace(" ", "").replace("!!", "").replace("***", ""):
                    content_damaged += 1; problems.append(f"w{wk} {s} content changed: {ln['text']!r} -> {kept!r}")
print(f"Personal lines removed      : {p_lines_ok}/{p_lines}")
print(f"Inline marks removed        : {frags_ok}/{frags}")
print(f"Content lines dropped (bad) : {content_dropped}/{content}")
print(f"Content lines altered (bad) : {content_damaged}/{content}")
for p in problems: print("  -", p)

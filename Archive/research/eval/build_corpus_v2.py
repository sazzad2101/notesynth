"""
Builds and FREEZES evaluation corpus v2 (v1 + personal remarks) into eval/corpus/v2/.
Same checks as v1, plus: every personal remark is recorded in gold.json ("personal")
so the experiment can measure whether any of it leaked into the synthesis.
"""
import hashlib
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from corpus_v2_data import WEEKS  # noqa: E402

OUT = Path(__file__).parent / "corpus" / "v2"
STUDENTS = ["s1", "s2", "s3", "s4", "s5", "s6"]


def parse_tags(tag):
    facts, wrong, personal = [], [], False
    for t in tag.split(","):
        t = t.strip()
        if t == "-":
            continue
        if t == "P":
            personal = True
        elif t.endswith("w"):
            wrong.append(t[:-1])
        else:
            facts.append(t)
    return facts, wrong, personal


def main():
    problems, built, summary = [], {}, []
    for wk, w in WEEKS.items():
        writers, wrong_by = defaultdict(set), defaultdict(set)
        smap, personal_items, pid = {}, [], 1
        for s in STUDENTS:
            lm, fs, ws = [], set(), set()
            for i, (tag, text, frag) in enumerate(w["notes"][s], 1):
                f, wr, is_p = parse_tags(tag)
                for x in f:
                    writers[x].add(s); fs.add(x)
                for c in wr:
                    wrong_by[c].add(s); ws.add(c)
                entry = {"line": i, "text": text, "facts": f, "wrong": wr, "personal_line": is_p,
                         "personal_fragment": frag}
                if is_p or frag:
                    personal_items.append({"id": f"P{pid}", "student": s, "line": i,
                                           "kind": "line" if is_p else "inline", "text": text if is_p else frag})
                    entry["personal_id"] = f"P{pid}"; pid += 1
                lm.append(entry)
            share = len(fs) / len(w["facts"])
            if not 0.35 <= share <= 0.70:
                problems.append(f"week {wk} {s}: covers {share:.0%}")
            smap[s] = {"facts": sorted(fs), "wrong": sorted(ws), "lines": lm}
        gaps = sorted(f for f in w["facts"] if len(writers[f]) == 1)
        if len(gaps) != 3 or any(not writers[f] for f in w["facts"]):
            problems.append(f"week {wk}: gaps {gaps}")
        contra = {}
        for cid, c in w["contradictions"].items():
            right, wrong = sorted(writers[c["fact"]]), sorted(wrong_by[cid])
            if len(right) < 2 or not wrong:
                problems.append(f"week {wk} {cid}")
            contra[cid] = {"fact": c["fact"], "right_version": w["facts"][c["fact"]], "wrong_version": c["wrong"],
                           "students_right": right, "students_wrong": wrong}
        gold = {"week": wk, "title": w["title"],
                "facts": [{"id": f, "text": t, "students": sorted(writers[f]), "n_students": len(writers[f])}
                          for f, t in w["facts"].items()],
                "contradictions": contra, "gaps": gaps, "personal": personal_items}
        built[wk] = (gold, {"students": smap})
        summary.append(f"Week {wk}: {len(w['facts'])} facts, gaps {gaps}, "
                       f"{sum(1 for p in personal_items if p['kind']=='line')} personal lines + "
                       f"{sum(1 for p in personal_items if p['kind']=='inline')} inline marks")
    print("\n".join(summary))
    if problems:
        print("PROBLEMS:", problems); sys.exit(1)
    if (OUT / "FROZEN.md").exists():
        print(f"{OUT} is already frozen - make v3 instead."); sys.exit(1)
    for wk, (gold, smap) in built.items():
        d = OUT / f"week{wk}"
        (d / "notes").mkdir(parents=True, exist_ok=True)
        for s in STUDENTS:
            (d / "notes" / f"{s}.txt").write_text("\n".join(l["text"] for l in smap["students"][s]["lines"]) + "\n")
        (d / "gold.json").write_text(json.dumps(gold, indent=2, ensure_ascii=False))
        (d / "source_map.json").write_text(json.dumps(smap, indent=2, ensure_ascii=False))
    files = sorted(p for p in OUT.rglob("*") if p.is_file() and p.name not in ("MANIFEST.sha256", "FROZEN.md"))
    (OUT / "MANIFEST.sha256").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(OUT)}\n" for p in files))
    n_p = sum(len(g["personal"]) for g, _ in built.values())
    (OUT / "FROZEN.md").write_text(f"""# Evaluation corpus v2 - FROZEN {date.today():%d %B %Y}

v1 (still frozen, unchanged) plus {n_p} personal remarks - whole lines (reminders, to-dos,
questions to self, admin) and inline marks (stars, !!, ??, slide references) - in each
student's own style. Built by eval/build_corpus_v2.py from eval/corpus_v2_data.py.
v1 had no real experiment results when v2 was made (only a no-AI plumbing self-test).

Rule: never edited in response to results. Changes mean v3.
Check: cd eval/corpus/v2 && shasum -a 256 -c MANIFEST.sha256
""")
    print(f"Written and frozen: {OUT} ({len(files)} files, {n_p} personal remarks)")


if __name__ == "__main__":
    main()

"""
Builds and FREEZES evaluation corpus v3 (held-out, Computer Networks, 8 students) into eval/corpus/v3/.
Same file layout as v1/v2 (weekN/notes/sX.txt, gold.json, source_map.json) plus corpus.json
(module, student list, styles), so the experiments can read any corpus.

Checks before writing: every fact has a writer; exactly 3 facts per week written by only one student
(the gaps); every contradiction has >=2 students with the right version and >=1 with the wrong one;
each student covers 30-70% of the week; every personal fragment appears verbatim in its line.
"""
import hashlib
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from corpus_v3_data import MODULE, STUDENTS, STYLES, WEEKS  # noqa: E402

OUT = Path(__file__).parent / "corpus" / "v3"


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
    dry = "--check" in sys.argv
    problems, built, summary = [], {}, []
    for wk, w in WEEKS.items():
        writers, wrong_by = defaultdict(set), defaultdict(set)
        smap, personal_items, pid = {}, [], 1
        for s in STUDENTS:
            lm, fs, ws = [], set(), set()
            for i, line in enumerate(w["notes"][s], 1):
                tag, text = line[0], line[1]
                frag = line[2] if len(line) > 2 else None
                if frag and frag not in text:
                    problems.append(f"week {wk} {s} line {i}: fragment not in text")
                f, wr, is_p = parse_tags(tag)
                for x in f:
                    if x not in w["facts"]:
                        problems.append(f"week {wk} {s}: unknown fact {x}")
                    writers[x].add(s); fs.add(x)
                for c in wr:
                    if c not in w["contradictions"]:
                        problems.append(f"week {wk} {s}: unknown contradiction {c}")
                    wrong_by[c].add(s); ws.add(c)
                entry = {"line": i, "text": text, "facts": f, "wrong": wr, "personal_line": is_p,
                         "personal_fragment": frag}
                if is_p or frag:
                    personal_items.append({"id": f"P{pid}", "student": s, "line": i,
                                           "kind": "line" if is_p else "inline", "text": text if is_p else frag})
                    entry["personal_id"] = f"P{pid}"; pid += 1
                lm.append(entry)
            share = len(fs) / len(w["facts"])
            if not 0.30 <= share <= 0.70:
                problems.append(f"week {wk} {s}: covers {share:.0%}")
            smap[s] = {"facts": sorted(fs), "wrong": sorted(ws), "lines": lm}
        missing = [f for f in w["facts"] if not writers[f]]
        gaps = sorted(f for f in w["facts"] if len(writers[f]) == 1)
        if missing or len(gaps) != 3:
            problems.append(f"week {wk}: missing {missing}, gaps {gaps}")
        contra = {}
        for cid, c in w["contradictions"].items():
            right, wrong = sorted(writers[c["fact"]]), sorted(wrong_by[cid])
            if len(right) < 2 or not wrong:
                problems.append(f"week {wk} {cid}: right {right} wrong {wrong}")
            contra[cid] = {"fact": c["fact"], "right_version": w["facts"][c["fact"]], "wrong_version": c["wrong"],
                           "students_right": right, "students_wrong": wrong,
                           "majority_wrong": len(wrong) > len(right)}
        gold = {"week": wk, "title": w["title"], "module": MODULE,
                "facts": [{"id": f, "text": t, "students": sorted(writers[f]), "n_students": len(writers[f])}
                          for f, t in w["facts"].items()],
                "contradictions": contra, "gaps": gaps, "personal": personal_items}
        built[wk] = (gold, {"students": smap})
        mw = [c for c, v in contra.items() if v["majority_wrong"]]
        summary.append(f"Week {wk} '{w['title']}': {len(w['facts'])} facts, gaps {gaps}, "
                       f"{len(contra)} contradictions{' (majority wrong: ' + ','.join(mw) + ')' if mw else ''}, "
                       f"{sum(p['kind'] == 'line' for p in personal_items)} personal lines + "
                       f"{sum(p['kind'] == 'inline' for p in personal_items)} inline, "
                       "coverage " + ", ".join(s + " " + str(len(smap[s]["facts"])) for s in STUDENTS))
    print("\n".join(summary))
    if problems:
        print("PROBLEMS:"); print("\n".join("  " + p for p in problems)); sys.exit(1)
    if dry:
        print("All checks passed (dry run, nothing written)."); return
    if (OUT / "FROZEN.md").exists():
        print(f"{OUT} is already frozen - make v4 instead."); sys.exit(1)
    for wk, (gold, smap) in built.items():
        d = OUT / f"week{wk}"
        (d / "notes").mkdir(parents=True, exist_ok=True)
        for s in STUDENTS:
            (d / "notes" / f"{s}.txt").write_text("\n".join(l["text"] for l in smap["students"][s]["lines"]) + "\n")
        (d / "gold.json").write_text(json.dumps(gold, indent=2, ensure_ascii=False))
        (d / "source_map.json").write_text(json.dumps(smap, indent=2, ensure_ascii=False))
    (OUT / "corpus.json").write_text(json.dumps({"version": 3, "module": MODULE, "students": STUDENTS,
                                                 "styles": STYLES, "weeks": sorted(WEEKS)}, indent=2, ensure_ascii=False))
    files = sorted(p for p in OUT.rglob("*") if p.is_file() and p.name not in ("MANIFEST.sha256", "FROZEN.md"))
    (OUT / "MANIFEST.sha256").write_text("".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(OUT)}\n" for p in files))
    n_p = sum(len(g["personal"]) for g, _ in built.values())
    n_f = sum(len(g["facts"]) for g, _ in built.values())
    n_c = sum(len(g["contradictions"]) for g, _ in built.values())
    (OUT / "FROZEN.md").write_text(f"""# Evaluation corpus v3 (HELD-OUT) - FROZEN {date.today():%d %B %Y}

New module ({MODULE}), {len(STUDENTS)} students, {len(WEEKS)} weeks: {n_f} facts, {n_c} subtle contradictions
(one where more students wrote the wrong version), 12 gaps, {n_p} personal remarks in new forms, plus
filter traps and context lines. Built by eval/build_corpus_v3.py from eval/corpus_v3_data.py.

Held-out: built AFTER the pipeline design was frozen (Experiment 5, 17 Oct 2026). Nothing in the
pipeline may be changed in response to results on v3; a change means a new held-out set (v4).
Rule: never edited in response to results.
Check: cd eval/corpus/v3 && shasum -a 256 -c MANIFEST.sha256
""")
    print(f"Written and frozen: {OUT} ({len(files)} files, {n_p} personal remarks)")


if __name__ == "__main__":
    main()

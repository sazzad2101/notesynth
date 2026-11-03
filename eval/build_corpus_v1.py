"""
Builds and FREEZES evaluation corpus v1 from corpus_v1_data.py.

    python eval/build_corpus_v1.py          # build + check (refuses if already frozen)

Output, per week, in eval/corpus/v1/week<N>/:
  notes/s1.txt ... s6.txt   what each simulated student wrote (the system's input)
  gold.json                 the facts, the planted contradictions and gaps (the answer key)
  source_map.json           which line of which note carries which fact (for citation scoring)
plus eval/corpus/v1/MANIFEST.sha256 and FROZEN.md.

Checks before freezing (it stops if any fails):
  - every gold fact is written by at least one student
  - planted gaps: exactly 3 facts per week written by only one student
  - every other fact is written by at least two students
  - each contradiction: right version by >=2 students, wrong version by >=1
  - each student covers 35-70% of the week's facts
"""
import hashlib
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from corpus_v1_data import WEEKS  # noqa: E402

OUT = Path(__file__).parent / "corpus" / "v1"
STUDENTS = ["s1", "s2", "s3", "s4", "s5", "s6"]


def parse_tags(tag):
    facts, wrong = [], []
    for t in tag.split(","):
        t = t.strip()
        if t == "-":
            continue
        if t.endswith("w"):
            wrong.append(t[:-1])
        else:
            facts.append(t)
    return facts, wrong


def check_and_build():
    problems, summary = [], []
    built = {}
    for wk, w in WEEKS.items():
        writers = defaultdict(set)      # fact -> students
        wrong_by = defaultdict(set)     # contradiction -> students
        per_student = {}
        line_map = {}
        for s in STUDENTS:
            lines = w["notes"][s]
            facts_s, wrong_s, lm = set(), set(), []
            for i, (tag, text) in enumerate(lines, 1):
                f, wr = parse_tags(tag)
                for x in f:
                    if x not in w["facts"]:
                        problems.append(f"week {wk} {s} line {i}: unknown fact {x}")
                    writers[x].add(s); facts_s.add(x)
                for c in wr:
                    if c not in w["contradictions"]:
                        problems.append(f"week {wk} {s} line {i}: unknown contradiction {c}")
                    wrong_by[c].add(s); wrong_s.add(c)
                lm.append({"line": i, "text": text, "facts": f, "wrong": wr})
            per_student[s] = (facts_s, wrong_s)
            line_map[s] = lm
            share = len(facts_s) / len(w["facts"])
            if not 0.35 <= share <= 0.70:
                problems.append(f"week {wk} {s}: covers {share:.0%} of facts (want 35-70%)")
        for fid in w["facts"]:
            if not writers[fid]:
                problems.append(f"week {wk}: fact {fid} written by nobody")
        gaps = sorted(f for f in w["facts"] if len(writers[f]) == 1)
        if len(gaps) != 3:
            problems.append(f"week {wk}: {len(gaps)} single-student facts {gaps} (want exactly 3)")
        contra = {}
        for cid, c in w["contradictions"].items():
            right = sorted(writers[c["fact"]]); wrong = sorted(wrong_by[cid])
            if len(right) < 2 or len(wrong) < 1:
                problems.append(f"week {wk} {cid}: right by {right}, wrong by {wrong}")
            if set(right) & set(wrong):
                problems.append(f"week {wk} {cid}: a student holds both versions")
            contra[cid] = {"fact": c["fact"], "right_version": w["facts"][c["fact"]], "wrong_version": c["wrong"],
                           "students_right": right, "students_wrong": wrong}
        gold = {
            "week": wk, "title": w["title"],
            "facts": [{"id": f, "text": t, "students": sorted(writers[f]), "n_students": len(writers[f])}
                      for f, t in w["facts"].items()],
            "contradictions": contra,
            "gaps": gaps,
        }
        smap = {"students": {s: {"facts": sorted(per_student[s][0]), "wrong": sorted(per_student[s][1]),
                                  "lines": line_map[s]} for s in STUDENTS}}
        built[wk] = (gold, smap)
        summary.append((wk, w["title"], len(w["facts"]), gaps,
                        {s: len(per_student[s][0]) for s in STUDENTS},
                        {cid: (len(v["students_right"]), len(v["students_wrong"])) for cid, v in contra.items()}))
    return problems, built, summary


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    problems, built, summary = check_and_build()
    for wk, title, n, gaps, cov, con in summary:
        print(f"Week {wk} {title}: {n} facts | gaps {gaps} | facts per student {cov} | contradictions right/wrong {con}")
    if problems:
        print("\nPROBLEMS - corpus not written:")
        for p in problems:
            print("  -", p)
        sys.exit(1)
    if (OUT / "FROZEN.md").exists():
        print(f"\n{OUT} is already frozen. Never rebuild a frozen corpus - make v2 instead.")
        sys.exit(1)

    for wk, (gold, smap) in built.items():
        d = OUT / f"week{wk}"
        (d / "notes").mkdir(parents=True, exist_ok=True)
        for s in STUDENTS:
            text = "\n".join(l["text"] for l in smap["students"][s]["lines"]) + "\n"
            (d / "notes" / f"{s}.txt").write_text(text, encoding="utf-8")
        (d / "gold.json").write_text(json.dumps(gold, indent=2, ensure_ascii=False), encoding="utf-8")
        (d / "source_map.json").write_text(json.dumps(smap, indent=2, ensure_ascii=False), encoding="utf-8")

    files = sorted(p for p in OUT.rglob("*") if p.is_file() and p.name not in ("MANIFEST.sha256", "FROZEN.md"))
    (OUT / "MANIFEST.sha256").write_text("".join(f"{sha(p)}  {p.relative_to(OUT)}\n" for p in files))
    total_facts = sum(len(g["facts"]) for g, _ in built.values())
    (OUT / "FROZEN.md").write_text(f"""# Evaluation corpus v1 - FROZEN {date.today():%d %B %Y}

Machine Learning, weeks 1-4. {total_facts} gold facts, 6 simulated students per week,
3 planted gaps and 2 planted contradictions per week (12 gaps, 8 contradictions in total).

Built by eval/build_corpus_v1.py from eval/corpus_v1_data.py (synthetic, AI-assisted,
checked by the student).

Rule (IR Table 3.4): this corpus is never edited in response to results. Any change
means a new version (v2), and results are reported against the version they used.
Check integrity with:  cd eval/corpus/v1 && shasum -a 256 -c MANIFEST.sha256
""")
    print(f"\nWritten and frozen: {OUT}  ({len(files)} files)")


if __name__ == "__main__":
    main()

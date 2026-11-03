"""
Run the whole pipeline on one topic and show what comes out.

    python scripts/demo.py                # first topic in the database
    python scripts/demo.py --topic 1

  segment  -> claim units, each tied to its note and author
  synthesise -> the LLM (DeepSeek by default) writes the class document, citing unit ids
  verify   -> NLI checks every claim against what it cited
  conflict -> NLI looks for disagreements between different students
  coverage -> how many different students each claim rests on

Every run is appended to eval/runs.jsonl - the experiment log the
methodology (IR 3.1.2.11) says must start at the first run.
"""
import argparse
import json
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import func, select  # noqa: E402

from notesynth import config  # noqa: E402
from notesynth.adapters import get_llm  # noqa: E402
from notesynth.db import (Citation, ClaimUnit, Note, SessionLocal,  # noqa: E402
                          Synthesis, SynthesisClaim, Topic)
from notesynth.pipeline.conflict import contradictions  # noqa: E402
from notesynth.pipeline.segment import segment  # noqa: E402
from notesynth.pipeline.verify import verify  # noqa: E402

LOG = Path(__file__).resolve().parent.parent / "eval" / "runs.jsonl"


def stage(name):
    print(f"  {name:<12}", end="", flush=True)
    return time.time()


def done(t0, extra=""):
    print(f"{time.time() - t0:5.1f}s  {extra}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", type=int)
    args = ap.parse_args()

    with SessionLocal() as s:
        topic = s.get(Topic, args.topic) if args.topic else s.scalar(select(Topic).order_by(Topic.id))
        if not topic:
            sys.exit("No topic found. Run: python scripts/init_db.py")

        notes = s.scalars(select(Note).where(Note.topic_id == topic.id,
                                             Note.status == "contributed")).all()
        print(f"\nTopic: {topic.title}   ({len(notes)} contributed notes)\n")

        # 1 segment (only notes not already segmented)
        t = stage("segment")
        for n in notes:
            if not s.scalar(select(func.count()).select_from(ClaimUnit).where(ClaimUnit.note_id == n.id)):
                for k, txt in enumerate(segment(n.raw_text)):
                    s.add(ClaimUnit(note_id=n.id, seq=k, text=txt))
        s.commit()
        rows = s.execute(select(ClaimUnit, Note.author_id).join(Note)
                         .where(Note.id.in_([n.id for n in notes])).order_by(ClaimUnit.id)).all()
        units = {cu.id: cu.text for cu, _ in rows}
        author_of = {cu.id: a for cu, a in rows}
        n_authors = len({a for a in author_of.values()})
        done(t, f"{len(units)} claim units from {n_authors} students")

        # 2 synthesise
        t = stage("synthesise")
        llm = get_llm()
        claims = llm.synthesise(topic.title, units)
        done(t, f"{len(claims)} claims via {llm.model}")

        # 3 verify
        t = stage("verify")
        checked = verify(claims, units, config.ENTAIL_THRESHOLD)
        done(t)

        # 4 conflict
        t = stage("conflict")
        unit_list = [{"id": u, "text": units[u], "author": author_of[u]} for u in units]
        conflicts = contradictions(unit_list, config.CONTRA_THRESHOLD)
        done(t, f"{len(conflicts)} disagreement(s)")

        # 5 persist a new synthesis version
        version = (s.scalar(select(func.max(Synthesis.version))
                            .where(Synthesis.topic_id == topic.id)) or 0) + 1
        syn = Synthesis(topic_id=topic.id, version=version, model_name=llm.model)
        s.add(syn); s.flush()
        for k, c in enumerate(checked):
            c["contributors"] = len({author_of[u] for u in c["cites"]})
            sc = SynthesisClaim(synthesis_id=syn.id, seq=k, section=c.get("section", ""),
                                text=c["text"], attribution_level=c["level"],
                                entail_score=c["score"], contributors=c["contributors"])
            s.add(sc); s.flush()
            for u in c["cites"]:
                s.add(Citation(synthesis_claim_id=sc.id, claim_unit_id=u))
        s.commit()

    # ---- what a student would see (counts, never names - spec section 1)
    print(f"\n{'=' * 70}\n  {topic.title.upper()}  -  class synthesis v{version}\n{'=' * 70}")
    by_section = defaultdict(list)
    for c in checked:
        by_section[c.get("section") or "Notes"].append(c)

    withheld = []
    for section, items in by_section.items():
        print(f"\n## {section}")
        for c in items:
            if c["level"] == "unsupported":
                withheld.append(c); continue
            n = c["contributors"]
            tag = f"{n} of {n_authors}"
            if n <= 1:
                tag += "  << only one student wrote this"
            if c["level"] == "topic":
                tag += "  (topic-level attribution)"
            print(f"  - {c['text']}\n      [{tag}]")

    if conflicts:
        print("\n## Your class does not agree on this")
        for f in conflicts:
            print(f"  ! \"{f['a']['text']}\"\n    vs \"{f['b']['text']}\"   ({f['score']:.2f})")

    if withheld:
        print("\n## Withheld - not supported by anything a student wrote")
        for c in withheld:
            print(f"  x {c['text']}")

    # ---- the numbers that go in Chapter 4.5
    levels = defaultdict(int)
    for c in checked:
        levels[c["level"]] += 1
    total = len(checked) or 1
    shown = [c for c in checked if c["level"] != "unsupported"]
    thin = sum(1 for c in shown if c["contributors"] <= 1)
    print(f"\n{'-' * 70}")
    print(f"  claims {len(checked)}   claim-level {levels['claim']}   "
          f"topic-level {levels['topic']}   withheld {levels['unsupported']}")
    print(f"  claim-level attribution rate {levels['claim'] / total:.0%}   "
          f"thinly covered {thin}/{len(shown)}   disagreements {len(conflicts)}")

    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("a") as fh:
        fh.write(json.dumps({
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "topic_id": topic.id, "synthesis_version": version, "model": llm.model,
            "nli_model": config.NLI_MODEL, "entail_threshold": config.ENTAIL_THRESHOLD,
            "contra_threshold": config.CONTRA_THRESHOLD, "units": len(units),
            "authors": n_authors, "claims": len(checked), "levels": dict(levels),
            "thin": thin, "disagreements": len(conflicts),
        }) + "\n")
    print(f"  logged to eval/{LOG.name}\n")


if __name__ == "__main__":
    main()

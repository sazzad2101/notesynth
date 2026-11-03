"""
Class overview for the lecturer and the class rep (spec 1.1 "The lecturer dashboard", amended 15 Oct section 3).

AGGREGATES ONLY. Coverage is feedback on the teaching, not on the students:
  shown  - per week: how many students wrote notes (a count and a % of the class), how many points the class
           notes have, how many points only one student wrote down, how many sentences the check withheld,
           and the disagreements (both statements with student counts - the one exception to "no note
           content", agreed 15 Oct); the participation trend over the weeks; the week captured least.
  never  - who wrote what, per-student counts, who hasn't written, any ranking of students.
The system cannot tell which side of a disagreement is right, and the screen says so.
"""
from sqlalchemy import func, select

from ..db import Class, Membership, Note, Question, Synthesis, SynthesisClaim, User, Upload
from . import NotFound
from .classes import is_owner, require_manager, weeks_of
from .notes import shared_text
from .synthesis import disagreement_groups


def _writers(db, week_id, active):
    """How many active students have something shared on this week's page (typed text or shared photo text)."""
    n = 0
    for note in db.scalars(select(Note).where(Note.week_id == week_id, Note.author_id.in_(active or [0]))):
        if note.shared is False:
            continue
        if shared_text(note).strip():
            n += 1
            continue
        photo = db.scalar(select(func.count()).select_from(Upload).where(
            Upload.week_id == week_id, Upload.author_id == note.author_id, Upload.kind == "image",
            Upload.shared.is_(True), Upload.status == "done", Upload.text != ""))
        n += bool(photo)
    return n


def class_stats(db, cls: Class) -> dict:
    """The aggregate figures for one class (no permission check - callers check)."""
    active = list(db.scalars(select(Membership.user_id).where(Membership.class_id == cls.id, Membership.status == "active")))
    size = len(active)
    weeks = []
    for w in weeks_of(db, cls):
        writers = _writers(db, w.id, active)
        done = db.scalar(select(Synthesis).where(Synthesis.week_id == w.id, Synthesis.status == "done")
                         .order_by(Synthesis.version.desc()))
        row = {"week": w.n, "title": w.title, "writers": writers,
               "participation": round(100 * writers / size) if size else 0,
               "points": 0, "only_one": 0, "withheld": 0, "disagreements": [], "updated_at": None}
        if done:
            claims = list(db.scalars(select(SynthesisClaim).where(SynthesisClaim.synthesis_id == done.id)))
            kept = [c for c in claims if c.kept]
            row.update({"points": len(kept), "only_one": sum(1 for c in kept if c.contributors == 1),
                        "withheld": len(claims) - len(kept), "disagreements": disagreement_groups(db, done.id),
                        "updated_at": done.finished_at.isoformat() if done.finished_at else None})
        weeks.append(row)
    started = [r for r in weeks if r["writers"]]
    trend = "not enough weeks yet"
    change = None
    if len(started) >= 2:
        a, b = started[-2]["participation"], started[-1]["participation"]
        trend = "rising" if b > a + 5 else "falling" if b < a - 5 else "steady"
        change = {"points": started[-1]["participation"] - started[0]["participation"], "since_week": started[0]["week"]}
    least = min(started, key=lambda r: (r["participation"], r["week"])) if started else None
    return {"students": size, "trend": trend, "change": change,
            "average_participation": round(sum(r["participation"] for r in started) / len(started)) if started else 0,
            "latest_participation": started[-1]["participation"] if started else 0,
            "weeks_with_notes": len(started), "weeks_total": len(weeks),
            "disagreements": sum(len(r["disagreements"]) for r in weeks),
            "disagreement_weeks": sum(1 for r in weeks if r["disagreements"]),
            "least_captured": {"week": least["week"], "participation": least["participation"]} if least else None,
            "pending": db.scalar(select(func.count()).select_from(Membership).where(Membership.class_id == cls.id,
                                                                                Membership.status == "pending")),
            "weeks": weeks}


def overview(db, actor: User, class_id: int) -> dict:
    cls = db.get(Class, class_id)
    if not cls:
        raise NotFound("No such class.")
    require_manager(actor, cls)
    out = class_stats(db, cls)
    from .questions import disagreement_answers, disagreement_key
    answered = disagreement_answers(db, cls)
    for r in out["weeks"]:                  # 3 Nov: each disagreement's id and the lecturer's answers to it
        r["disagreement_info"] = [{"key": (k := disagreement_key(r["week"], g)), "answers": answered.get(k, [])}
                                  for g in r["disagreements"]]
    if is_owner(actor, cls):
        from .topics import counts
        out["open_questions"] = db.scalar(select(func.count()).select_from(Question).where(
            Question.class_id == cls.id, Question.status == "open"))
        out["topics"] = counts(db, cls)["topics"]
    return out

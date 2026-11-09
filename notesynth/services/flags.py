"""
Flag-and-review for unusable contributions (spec 22 Sep section 7 "Unusable or joke contribution"; interface v5
class rep screen "Flagged").

  Any student in the class can flag a point in the Synthesised notes as unusable: a wrong page, a joke or spam,
  or something not from this class. The flag is stored against each statement the point was built from.
  The CLASS REP reviews flags (grouped per statement: "flagged by 2 students as wrong page"):
    Remove - the statement is taken out of the class pool and the week is rebuilt without it. It stays on the
             author's own page (their notes are theirs); their My notes says a line was removed.
    Keep   - the flags are closed.
  Privacy: nobody - not the rep, not the lecturer - is told who wrote the statement or who flagged it.
  The lecturer only sees how many flags are waiting (lecturers never read notes).
  Flagging is not for points students think are WRONG: that is a disagreement, which the class notes show.
  9 Nov: drawings in the class notes can be flagged too (services/figures.py); they are listed here with the rest,
  and Remove takes the drawing out of the class notes at once (no rebuild needed).
"""
import json
from collections import Counter

from sqlalchemy import select

from ..db import Citation, ClaimUnit, Class, Flag, Membership, Note, Synthesis, SynthesisClaim, User, Week, now
from . import Invalid, NotAllowed, NotFound
from .classes import is_owner, is_rep

REASONS = {"wrong_page": "wrong page", "joke": "joke or spam", "other_class": "not from this class",
           "unreadable": "can't be read"}


def flag(db, user: User, claim_id: int, reason: str) -> dict:
    c = db.get(SynthesisClaim, claim_id)
    if not c or not c.kept:
        raise NotFound("That point isn't in the class notes any more.")
    s = db.get(Synthesis, c.synthesis_id)
    w = db.get(Week, s.week_id)
    m = db.scalar(select(Membership).where(Membership.class_id == w.class_id, Membership.user_id == user.id))
    if not (m and m.status == "active"):
        raise NotAllowed("Only students in this class can flag its notes.")
    if reason not in REASONS:
        raise Invalid("Choose why this point can't be used.")
    units = list(db.scalars(select(ClaimUnit).join(Citation, Citation.unit_id == ClaimUnit.id)
                            .where(Citation.claim_id == c.id)))
    added = 0
    for u in units:
        dup = db.scalar(select(Flag).where(Flag.note_id == u.note_id, Flag.text == u.text, Flag.flagged_by == user.id,
                                           Flag.status == "open"))
        if dup:
            continue
        db.add(Flag(class_id=w.class_id, week_id=w.id, note_id=u.note_id, text=u.text, reason=reason,
                    flagged_by=user.id))
        added += 1
    db.commit()
    return {"flagged": added, "already": len(units) - added}


def _reviewer(db, actor, class_id):
    cls = db.get(Class, class_id)
    if not cls:
        raise NotFound("No such class.")
    if not is_rep(actor, cls):
        raise NotAllowed("The class rep reviews flagged notes.")
    return cls


def _groups(db, cls):
    groups = {}
    for f in db.scalars(select(Flag).where(Flag.class_id == cls.id, Flag.status == "open").order_by(Flag.id)):
        groups.setdefault((f.week_id, f.note_id, f.text), []).append(f)
    return groups


def review_list(db, actor: User, class_id: int) -> list[dict]:
    """Open flags, one row per statement. No author, no flagger - only the statement and the counts."""
    cls = _reviewer(db, actor, class_id)
    out = []
    from .figures import REASONS as FIG_REASONS, figure_of_flag
    from ..db import Figure
    for (week_id, _note, text), fs in _groups(db, cls).items():
        w = db.get(Week, week_id)
        reasons = Counter(REASONS.get(f.reason) or FIG_REASONS.get(f.reason, f.reason) for f in fs)
        row = {"key": fs[0].id, "week": w.n, "week_title": w.title, "text": text,
               "students": len({f.flagged_by for f in fs}),
               "reasons": [r for r, _ in reasons.most_common()], "since": fs[0].created_at.isoformat()}
        fid = figure_of_flag(text)                     # 9 Nov: a flagged drawing - the rep sees the picture
        if fid is not None:
            fig = db.get(Figure, fid)
            row["figure_id"], row["text"] = fid, (fig.caption if fig else "") or "A drawing"
        out.append(row)
    return sorted(out, key=lambda r: (-r["students"], r["week"]))


def decide(db, actor: User, class_id: int, key: int, remove: bool) -> int | None:
    """Remove (returns the week id to rebuild) or Keep (returns None)."""
    cls = _reviewer(db, actor, class_id)
    first = db.get(Flag, key)
    if not first or first.class_id != cls.id or first.status != "open":
        raise NotFound("That flag has already been dealt with.")
    fs = _groups(db, cls).get((first.week_id, first.note_id, first.text), [])
    for f in fs:
        f.status, f.decided_by, f.decided_at = ("removed" if remove else "kept"), actor.id, now()
    week_id = None
    from .figures import figure_of_flag, remove_after_flags
    fid = figure_of_flag(first.text)
    if remove and fid is not None:                     # 9 Nov: a drawing - it just leaves the class notes
        remove_after_flags(db, fid)
    elif remove:
        n = db.get(Note, first.note_id)
        if n:
            mod = json.loads(n.moderated or "[]")
            if first.text not in mod:
                mod.append(first.text)
            n.moderated = json.dumps(mod)
            n.updated_at = now()                 # makes the week out of date, so it is rebuilt
        week_id = first.week_id
    db.commit()
    return week_id


def open_count(db, class_id: int) -> int:
    """How many statements are waiting for review (a number only - safe for the lecturer and the rep's list)."""
    return len(set(db.execute(select(Flag.note_id, Flag.text).where(Flag.class_id == class_id,
                                                                      Flag.status == "open")).all()))


def lecturer_count(db, actor: User, class_id: int) -> int:
    cls = db.get(Class, class_id)
    if not cls or not is_owner(actor, cls):
        raise NotAllowed("Only the class's lecturer can see this.")
    return open_count(db, class_id)

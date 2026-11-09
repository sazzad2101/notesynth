"""
A student's own notebook page for a week.

Rules (spec amendment 15 Oct, sections 2-3; 17 Oct):
  - only the AUTHOR can read their note - never the lecturer, never classmates
  - writing needs an active membership; after removal the student can still READ their
    own notes (they stay in Personal) but not add to the class
  - notes are shared with the class by default; "Don't share" ranges are kept out of the pool
"""
import json

from sqlalchemy import select

from ..db import Class, Membership, Note, User, Week, now
from . import Invalid, NotAllowed, NotFound


def _week_and_class(db, week_id):
    w = db.get(Week, week_id)
    if not w:
        raise NotFound("No such week.")
    return w, db.get(Class, w.class_id)


def _membership(db, user, cls):
    return db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user.id))


def get_note(db, user: User, week_id: int) -> dict:
    w, cls = _week_and_class(db, week_id)
    m = _membership(db, user, cls)
    if not m or m.status not in ("active", "removed"):
        raise NotAllowed("Only the student who wrote a note can read it.")
    n = db.scalar(select(Note).where(Note.week_id == w.id, Note.author_id == user.id))
    from .uploads import adopt_loose_photos
    if n and adopt_loose_photos(db, n):          # 6 Nov: older photos move into the page (at the end)
        db.commit()
    return {"week_id": w.id, "week": w.n, "title": w.title, "text": n.raw_text if n else "",
            "id": n.id if n else None, "shared": bool(n.shared) if n else True,
            "excluded": json.loads(n.excluded) if n else [], "updated_at": n.updated_at.isoformat() if n else None,
            "can_edit": m.status == "active" and cls.status == "active"}


def save_note(db, user: User, week_id: int, text: str, excluded: list | None = None) -> dict:
    w, cls = _week_and_class(db, week_id)
    m = _membership(db, user, cls)
    if not m or m.status != "active":
        raise NotAllowed("You can only write in classes you're an active member of.")
    if cls.status != "active":
        raise NotAllowed("This class has ended; its notes are read-only.")
    if len(text) > 100_000:
        raise Invalid("That note is too long (100,000 characters at most).")
    ex = []
    for r in excluded or []:
        if not (isinstance(r, (list, tuple)) and len(r) == 2 and all(isinstance(x, int) for x in r)
                and 0 <= r[0] < r[1] <= len(text)):
            raise Invalid("A 'Don't share' range doesn't fit the text.")
        ex.append([r[0], r[1]])
    n = db.scalar(select(Note).where(Note.week_id == w.id, Note.author_id == user.id))
    if not n:
        n = Note(week_id=w.id, author_id=user.id)
        db.add(n)
    old = n.raw_text or ""
    n.raw_text, n.excluded, n.updated_at = text, json.dumps(sorted(ex)), now()
    from .uploads import forget_removed_photos
    forget_removed_photos(db, user, n, old)      # 6 Nov: a photo taken out of the page is removed
    db.commit()
    return get_note(db, user, week_id)


def shared_text(note: Note) -> str:
    """The note as the class pool sees it: 'Don't share' ranges blanked out (line breaks kept,
    so line numbers still point at the right place in the student's own page). A page the student
    stopped sharing (My notes > Stop sharing) gives nothing."""
    if note.shared is False:
        return ""
    t = list(note.raw_text)
    for a, b in json.loads(note.excluded or "[]"):
        for i in range(a, min(b, len(t))):
            if t[i] != "\n":
                t[i] = " "
    return "".join(t)


# ------------------------------------------------------------------ My notes (interface v5)
def my_notes(db, user: User) -> list[dict]:
    """Everything this student has written, across all their classes, newest first."""
    from ..db import Upload
    out = []
    for n in db.scalars(select(Note).where(Note.author_id == user.id).order_by(Note.updated_at.desc())):
        w, cls = _week_and_class(db, n.week_id)
        m = _membership(db, user, cls)
        if not m or m.status not in ("active", "removed"):
            continue
        ups = list(db.scalars(select(Upload).where(Upload.week_id == n.week_id, Upload.author_id == user.id)))
        photos = sum(1 for u in ups if u.kind == "image")
        if not n.raw_text.strip() and not ups:
            continue
        source = ", ".join(x for x in ["typed" if n.raw_text.strip() else "",
                                        f"{photos} photo{'s' if photos != 1 else ''}" if photos else "",
                                        ", ".join(u.filename for u in ups if u.kind != "image")] if x)
        ex = json.loads(n.excluded or "[]")
        status = "not_shared" if n.shared is False else ("partly" if ex else "shared")
        out.append({"id": n.id, "week_id": w.id, "week": w.n, "week_title": w.title, "class_id": cls.id,
                    "class_code": cls.code, "class_name": cls.name, "source": source or "empty",
                    "updated_at": n.updated_at.isoformat(), "status": status, "private_parts": len(ex), "removed_by_rep": len(json.loads(n.moderated or "[]")),
                    "preview": " ".join(_strip_photos(n.raw_text).split())[:160],
                    "can_edit": m.status == "active" and cls.status == "active"})
    return out


def _strip_photos(text):
    from .uploads import strip_photo_lines
    return strip_photo_lines(text)


def _own_note(db, user, note_id):
    n = db.get(Note, note_id)
    if not n or n.author_id != user.id:
        raise NotFound("No such note.")
    return n


def set_shared(db, user: User, note_id: int, shared: bool) -> dict:
    """Stop sharing / Share again: the whole page leaves (or rejoins) the class notes at the next rebuild."""
    n = _own_note(db, user, note_id)
    w, cls = _week_and_class(db, n.week_id)
    m = _membership(db, user, cls)
    if not m or m.status != "active" or cls.status != "active":
        raise NotAllowed("This class is read-only now.")
    n.shared, n.updated_at = bool(shared), now()
    db.commit()
    return {"id": n.id, "shared": n.shared, "week_id": w.id}


def delete_note(db, user: User, note_id: int) -> int:
    """Erase the note and its files now, remove every older class-notes version that used it, and return
    the week id so the caller can rebuild that week straight away (interface v5, My notes > Delete)."""
    from pathlib import Path

    from ..db import Citation, ClaimUnit, Disagreement, Synthesis, SynthesisClaim, Upload
    n = _own_note(db, user, note_id)
    week_id = n.week_id
    used = set(db.scalars(select(ClaimUnit.synthesis_id).where(ClaimUnit.note_id == n.id)))
    from ..db import SynthesisFigure
    from .figures import forget_upload
    for sid in used:                                   # children first (SQLite may not cascade)
        db.query(SynthesisFigure).filter(SynthesisFigure.synthesis_id == sid).delete(synchronize_session=False)
        claim_ids = list(db.scalars(select(SynthesisClaim.id).where(SynthesisClaim.synthesis_id == sid)))
        if claim_ids:
            db.query(Citation).filter(Citation.claim_id.in_(claim_ids)).delete(synchronize_session=False)
        db.query(Disagreement).filter(Disagreement.synthesis_id == sid).delete(synchronize_session=False)
        db.query(SynthesisClaim).filter(SynthesisClaim.synthesis_id == sid).delete(synchronize_session=False)
        db.query(ClaimUnit).filter(ClaimUnit.synthesis_id == sid).delete(synchronize_session=False)
        db.query(Synthesis).filter(Synthesis.id == sid).delete(synchronize_session=False)
    for u in db.scalars(select(Upload).where(Upload.week_id == week_id, Upload.author_id == user.id)):
        try:
            Path(u.path).unlink(missing_ok=True)
        except OSError:
            pass
        forget_upload(db, u.id)                        # 9 Nov: figures found in it
        db.delete(u)
    db.delete(n)
    db.commit()
    return week_id

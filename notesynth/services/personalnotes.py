"""
Personal notes (19 Oct): a private notes app that belongs to the student, not to any class.

Anything goes here - a shopping list, a to-do list, an idea. Many separate notes, each with its own title.
It works without joining a class. Nothing in this table is ever read by the class notes, study aids, Ask,
search, the lecturer dashboard or anyone except the owner: those features only read `notes` (class week
pages). Each request checks that the note belongs to the person asking.
"""
from sqlalchemy import select

from ..db import PersonalNote, User, now
from . import Invalid, NotFound

MAX_TITLE = 200
MAX_BODY = 100_000
MAX_NOTES = 500


def _mine(db, user: User, note_id: int) -> PersonalNote:
    n = db.get(PersonalNote, note_id)
    if not n or n.user_id != user.id:          # someone else's note looks exactly like a missing one
        raise NotFound("No such note.")
    return n


def _row(n: PersonalNote, full=False) -> dict:
    from ..pipeline.normalise import plain
    first = next((ln.lstrip("- ").strip() for ln in plain(n.body or "").splitlines() if ln.strip()), "")
    d = {"id": n.id, "title": n.title or "Untitled", "pinned": n.pinned, "preview": first[:120],
         "created_at": n.created_at.isoformat() if n.created_at else None,
         "updated_at": n.updated_at.isoformat() if n.updated_at else None}
    if full:
        d["body"] = n.body or ""
    return d


def list_notes(db, user: User, q: str = "") -> list[dict]:
    rows = list(db.scalars(select(PersonalNote).where(PersonalNote.user_id == user.id)))
    q = (q or "").strip().lower()
    if q:
        from ..pipeline.normalise import plain
        rows = [n for n in rows if q in (n.title or "").lower() or q in plain(n.body or "").lower()]
    rows.sort(key=lambda n: (not n.pinned, -(n.updated_at.timestamp() if n.updated_at else 0)))
    return [_row(n) for n in rows]


def get_note(db, user: User, note_id: int) -> dict:
    return _row(_mine(db, user, note_id), full=True)


def create_note(db, user: User, title: str = "", body: str = "") -> dict:
    if db.query(PersonalNote).filter(PersonalNote.user_id == user.id).count() >= MAX_NOTES:
        raise Invalid(f"You can keep up to {MAX_NOTES} personal notes. Delete some old ones first.")
    n = PersonalNote(user_id=user.id, title=(title or "").strip()[:MAX_TITLE], body="")
    db.add(n)
    db.flush()
    _set_body(n, body)
    db.commit()
    return _row(n, full=True)


def _set_body(n, body):
    if body is not None:
        if len(body) > MAX_BODY:
            raise Invalid("This note is too long. Split it into two notes.")
        n.body = body


def update_note(db, user: User, note_id: int, title: str | None = None, body: str | None = None,
                pinned: bool | None = None) -> dict:
    n = _mine(db, user, note_id)
    if title is not None:
        n.title = title.strip()[:MAX_TITLE]
    _set_body(n, body)
    if pinned is not None:
        n.pinned = bool(pinned)
    n.updated_at = now()
    db.commit()
    return _row(n, full=True)


def delete_note(db, user: User, note_id: int) -> None:
    db.delete(_mine(db, user, note_id))
    db.commit()

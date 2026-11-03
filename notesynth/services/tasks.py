"""
Classwork (supervisor request; spec amendment 15 Oct, section 6).

The lecturer picks a week, writes that week's instructions (optional) and posts tasks: an
assignment, a class task or a question, with details and an optional due date. Post only - no
submissions; students hand work in through the university's usual system (avoids rebuilding an LMS).

Students see the current week's instructions and tasks first, earlier weeks folded, and a
"N new" count of tasks posted since they last opened the Tasks tab.
"""
from datetime import date

from sqlalchemy import select

from ..db import Class, Membership, Task, TaskSeen, User, Week, WeekInstruction, now
from . import Invalid, NotAllowed, NotFound

KINDS = {"assignment": "Assignment", "class_task": "Class task", "question": "Question"}


def _owner_week(db, actor: User, week_id: int):
    w = db.get(Week, week_id)
    if not w:
        raise NotFound("No such week.")
    cls = db.get(Class, w.class_id)
    if actor.id != cls.owner_id:
        raise NotAllowed("Only the class's lecturer can post classwork.")
    return w, cls


def _naive(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def set_instructions(db, actor: User, week_id: int, text: str) -> dict:
    w, _ = _owner_week(db, actor, week_id)
    if len(text) > 20_000:
        raise Invalid("Those instructions are too long.")
    wi = db.get(WeekInstruction, w.id) or WeekInstruction(week_id=w.id, updated_by=actor.id)
    wi.text, wi.updated_by, wi.updated_at = text.strip(), actor.id, now()
    db.merge(wi); db.commit()
    return {"week_id": w.id, "text": wi.text}


def post(db, actor: User, week_id: int, kind: str, title: str, details: str = "", due_on: date | None = None) -> dict:
    w, cls = _owner_week(db, actor, week_id)
    if kind not in KINDS:
        raise Invalid("Choose assignment, class task or question.")
    if not title.strip():
        raise Invalid("Give the task a title.")
    t = Task(class_id=cls.id, week_id=w.id, kind=kind, title=title.strip()[:200], details=details.strip()[:20_000],
             due_on=due_on, created_by=actor.id)
    db.add(t); db.commit()
    return public(t, w)


def remove(db, actor: User, task_id: int) -> None:
    t = db.get(Task, task_id)
    if not t:
        raise NotFound("No such task.")
    _owner_week(db, actor, t.week_id)
    db.delete(t); db.commit()


def public(t: Task, w: Week) -> dict:
    return {"id": t.id, "week_id": t.week_id, "week": w.n, "kind": t.kind, "kind_label": KINDS[t.kind],
            "title": t.title, "details": t.details, "due_on": t.due_on.isoformat() if t.due_on else None,
            "created_at": t.created_at.isoformat()}


def view(db, user: User, class_id: int) -> dict:
    """Weeks with instructions and tasks. Lecturer: everything. Student (active or removed): the same,
    plus how many tasks are new since they last opened the Tasks tab."""
    cls = db.get(Class, class_id)
    if not cls:
        raise NotFound("No such class.")
    m = db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user.id))
    if user.id != cls.owner_id and not (m and m.status == "active"):
        raise NotAllowed("Only the class's lecturer and students can see its classwork.")
    weeks = list(db.scalars(select(Week).where(Week.class_id == cls.id).order_by(Week.n)))
    seen = db.get(TaskSeen, (user.id, cls.id))
    out, new = [], 0
    for w in weeks:
        wi = db.get(WeekInstruction, w.id)
        tasks = list(db.scalars(select(Task).where(Task.week_id == w.id).order_by(Task.created_at)))
        rows = []
        for t in tasks:
            d = public(t, w)
            d["new"] = user.id != cls.owner_id and (seen is None or _naive(t.created_at) > _naive(seen.seen_at))
            new += d["new"]
            rows.append(d)
        out.append({"week_id": w.id, "week": w.n, "title": w.title, "instructions": wi.text if wi else "", "tasks": rows})
    return {"weeks": out, "new": new}


def mark_seen(db, user: User, class_id: int) -> None:
    ts = db.get(TaskSeen, (user.id, class_id)) or TaskSeen(user_id=user.id, class_id=class_id)
    ts.seen_at = now()
    db.merge(ts); db.commit()

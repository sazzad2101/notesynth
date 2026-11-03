"""
QoL - quality of learning (21 Oct).

The lecturer lists a few sub-topics for each week ("Subnet masks", "Counting usable hosts" ...). Inside the class,
students mark each one "Got it" or "Still have issues". Marks are anonymous - the lecturer only ever sees counts -
and a student can change their mark at any time.

Weeks don't all open at once (a student could otherwise mark a topic before it was taught):
  - schedule: the lecturer sets when week 1 opens (date + time, local time); week n opens 7 x (n-1) days later;
  - by hand: "Open now" opens one week straight away (and "Hide again" undoes it).
A week is open if either says so. Weeks with no sub-topics never show.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from .. import config
from ..db import Class, Membership, QolMark, QolTopic, User, Week, now
from . import Invalid, NotAllowed, NotFound
from .classes import is_owner, membership, weeks_of

MAX_TOPICS = 15
MAX_LEN = 300


def _naive(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def _utc_naive_now():
    return _naive(now())


def _class(db, class_id):
    cls = db.get(Class, class_id)
    if not cls:
        raise NotFound("No such class.")
    return cls


def _owner(actor, cls):
    if not is_owner(actor, cls):
        raise NotAllowed("Only the class's lecturer can set up QoL.")


def _week(db, week_id):
    w = db.get(Week, week_id)
    if not w:
        raise NotFound("No such week.")
    return w, _class(db, w.class_id)


def scheduled_open(cls, w):
    """When the schedule opens this week (UTC, naive), or None."""
    if not cls.qol_first_open or getattr(cls, "unit_kind", "week") == "topic":     # topics: opened by hand (4 Nov)
        return None
    return _naive(cls.qol_first_open) + timedelta(days=7 * (w.n - 1))


def is_open(cls, w) -> bool:
    t = _utc_naive_now()
    if w.qol_opened_at and _naive(w.qol_opened_at) <= t:
        return True
    s = scheduled_open(cls, w)
    return bool(s and s <= t)


def _local(dt_utc_naive):
    if not dt_utc_naive:
        return None
    return dt_utc_naive.replace(tzinfo=ZoneInfo("UTC")).astimezone(ZoneInfo(config.TIMEZONE)).replace(tzinfo=None).isoformat()


# ------------------------------------------------------------------ lecturer: set up
def add_topic(db, actor, week_id: int, text: str) -> dict:
    w, cls = _week(db, week_id)
    _owner(actor, cls)
    text = (text or "").strip()
    if not text:
        raise Invalid("Write the sub-topic first.")
    if len(text) > MAX_LEN:
        raise Invalid(f"Keep a sub-topic under {MAX_LEN} characters.")
    n = db.scalar(select(func.count()).select_from(QolTopic).where(QolTopic.week_id == w.id))
    if n >= MAX_TOPICS:
        raise Invalid(f"Up to {MAX_TOPICS} sub-topics per week.")
    t = QolTopic(week_id=w.id, text=text, seq=n)
    db.add(t)
    db.commit()
    return {"id": t.id, "text": t.text}


def _topic(db, topic_id):
    t = db.get(QolTopic, topic_id)
    if not t:
        raise NotFound("No such sub-topic.")
    w, cls = _week(db, t.week_id)
    return t, w, cls


def edit_topic(db, actor, topic_id: int, text: str) -> dict:
    t, w, cls = _topic(db, topic_id)
    _owner(actor, cls)
    text = (text or "").strip()
    if not text or len(text) > MAX_LEN:
        raise Invalid(f"A sub-topic needs 1 to {MAX_LEN} characters.")
    t.text = text
    db.commit()
    return {"id": t.id, "text": t.text}


def delete_topic(db, actor, topic_id: int) -> None:
    t, w, cls = _topic(db, topic_id)
    _owner(actor, cls)
    db.query(QolMark).filter(QolMark.topic_id == t.id).delete(synchronize_session=False)
    db.delete(t)
    db.commit()


def set_schedule(db, actor, class_id: int, local_when: str | None) -> dict:
    """local_when: 'YYYY-MM-DDTHH:MM' in config.TIMEZONE for week 1, or None/'' to turn the schedule off."""
    cls = _class(db, class_id)
    _owner(actor, cls)
    if not local_when:
        cls.qol_first_open = None
    else:
        try:
            dt = datetime.fromisoformat(local_when)
        except ValueError:
            raise Invalid("Give a date and time like 2026-10-20T10:00.")
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=ZoneInfo(config.TIMEZONE))
        cls.qol_first_open = dt.astimezone(ZoneInfo("UTC"))
    db.commit()
    return {"first_open": _local(_naive(cls.qol_first_open)) if cls.qol_first_open else None}


def open_now(db, actor, week_id: int, opened: bool = True) -> dict:
    w, cls = _week(db, week_id)
    _owner(actor, cls)
    w.qol_opened_at = now() if opened else None
    db.commit()
    return {"week_id": w.id, "open": is_open(cls, w)}


# ------------------------------------------------------------------ students
def _active_student(db, user, cls):
    m = membership(db, user, cls)
    if not (m and m.status == "active"):
        raise NotAllowed("Only students in this class can use QoL.")


def _topics(db, w):
    return list(db.scalars(select(QolTopic).where(QolTopic.week_id == w.id).order_by(QolTopic.seq, QolTopic.id)))


def student_view(db, user: User, class_id: int) -> dict:
    cls = _class(db, class_id)
    _active_student(db, user, cls)
    weeks, upcoming = [], None
    for w in weeks_of(db, cls):
        ts = _topics(db, w)
        if not ts:
            continue
        if not is_open(cls, w):
            s = scheduled_open(cls, w)
            if s and (upcoming is None or s < upcoming[1]):
                upcoming = (w.n, s)
            continue
        mine = dict(db.execute(select(QolMark.topic_id, QolMark.choice).where(
            QolMark.user_id == user.id, QolMark.topic_id.in_([t.id for t in ts]))).all())
        weeks.append({"week": w.n, "title": w.title, "week_id": w.id,
                      "topics": [{"id": t.id, "text": t.text, "mine": mine.get(t.id)} for t in ts]})
    weeks.sort(key=lambda x: -x["week"])
    return {"weeks": weeks,
            "next": {"week": upcoming[0], "opens_at": _local(upcoming[1])} if upcoming else None}


def mark(db, user: User, topic_id: int, choice: str | None) -> dict:
    t, w, cls = _topic(db, topic_id)
    _active_student(db, user, cls)
    if not is_open(cls, w):
        raise NotAllowed("This week isn't open for QoL yet.")
    row = db.get(QolMark, (t.id, user.id))
    if choice in (None, "", "clear"):
        if row:
            db.delete(row)
    elif choice in ("got", "issue"):
        if row:
            row.choice, row.updated_at = choice, now()
        else:
            db.add(QolMark(topic_id=t.id, user_id=user.id, choice=choice))
    else:
        raise Invalid("Choose Got it or Still have issues.")
    db.commit()
    return {"topic_id": t.id, "mine": None if choice in (None, "", "clear") else choice}


# ------------------------------------------------------------------ lecturer: results (counts only)
def lecturer_view(db, actor: User, class_id: int) -> dict:
    cls = _class(db, class_id)
    _owner(actor, cls)
    size = db.scalar(select(func.count()).select_from(Membership).where(Membership.class_id == cls.id,
                                                                     Membership.status == "active"))
    weeks = []
    for w in weeks_of(db, cls):
        ts = _topics(db, w)
        counts = {}
        if ts:
            for tid, choice, n in db.execute(select(QolMark.topic_id, QolMark.choice, func.count())
                                             .where(QolMark.topic_id.in_([t.id for t in ts]))
                                             .group_by(QolMark.topic_id, QolMark.choice)).all():
                counts.setdefault(tid, {})[choice] = n
        so = scheduled_open(cls, w)
        weeks.append({"week": w.n, "title": w.title, "week_id": w.id, "open": is_open(cls, w),
                      "opened_by_hand": bool(w.qol_opened_at), "scheduled_open": _local(so),
                      "topics": [{"id": t.id, "text": t.text, "got": counts.get(t.id, {}).get("got", 0),
                                  "issue": counts.get(t.id, {}).get("issue", 0)} for t in ts]})
    return {"class_id": cls.id, "students": size, "timezone": config.TIMEZONE,
            "first_open": _local(_naive(cls.qol_first_open)) if cls.qol_first_open else None, "weeks": weeks}

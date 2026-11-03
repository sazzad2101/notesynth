"""
Figures for the class cards on the home screens (interface v5).

  student  - My classes: weeks so far, % of the class taking part, your notes, new tasks, answers to you
  lecturer - Class dashboard: students, taking part, disagreements, outsiders
             Student questions: waiting for you, topics flagged, asked this week
All aggregate; nothing here names a student or shows note content.
"""
from datetime import timedelta

from sqlalchemy import func, select

from ..db import Class, Note, Question, QuestionReply, User, now
from . import NotAllowed
from .classes import my_classes
from .dashboard import class_stats


def _naive(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def student_cards(db, user: User) -> list[dict]:
    from . import tasks as T
    out = []
    for c in my_classes(db, user):
        card = dict(c)
        if c["your_role"] in ("active", "rep") and not c["archived"]:
            cls = db.get(Class, c["id"])
            st = class_stats(db, cls)
            week_ids = [w["id"] for w in c["weeks"]]
            mine = db.scalar(select(func.count()).select_from(Note).where(Note.author_id == user.id,
                                                                         Note.week_id.in_(week_ids or [0]),
                                                                         Note.raw_text != ""))
            since = _naive(now() - timedelta(days=14))
            answers = 0
            for q in db.scalars(select(Question).where(Question.class_id == cls.id, Question.asker_id == user.id,
                                                       Question.status == "answered")):
                last = db.scalar(select(func.max(QuestionReply.created_at)).where(QuestionReply.question_id == q.id))
                answers += bool(last and _naive(last) >= since)
            card.update({"weeks_so_far": st["weeks_with_notes"], "taking_part": st["average_participation"],
                         "your_notes": mine, "new_tasks": T.view(db, user, cls.id)["new"], "answers": answers,
                         "pending": st["pending"]})
            if c["your_role"] == "rep":
                from .flags import open_count
                card["flagged"] = open_count(db, cls.id)
        out.append(card)
    return out


def lecturer_cards(db, user: User) -> list[dict]:
    if user.role != "lecturer":
        raise NotAllowed("Only lecturers have class dashboards.")
    from .topics import counts
    out = []
    for c in my_classes(db, user):
        cls = db.get(Class, c["id"])
        st = class_stats(db, cls)
        tc = counts(db, cls)
        out.append({**c, "archived": cls.status == "ended", "students": st["students"],
                    "taking_part": st["average_participation"], "disagreements": st["disagreements"],
                    "pending": st["pending"],
                    "waiting_questions": db.scalar(select(func.count()).select_from(Question).where(
                        Question.class_id == cls.id, Question.status == "open")),
                    "topics": tc["topics"], "asked_week": tc["asked_week"],
                    "week_now": max([w["week"] for w in st["weeks"] if w["writers"]], default=0)})
    return out

"""
Restricting a student who keeps asking inappropriate questions (19 Oct).

The system knows who asked a question; the lecturer never does. So the lecturer restricts "whoever asked this",
and the system applies it to that account - the lecturer still never learns who it was.
  - 1, 2 or 3 weeks: no anonymous questions and no live questions in this class until then.
  - this live session only: no more live questions until the session ends (live questions only).
Only the class's lecturer can restrict or lift (not class reps - they are classmates). The restricted student
is told until when. The question that caused it is hidden too. The lecturer's list of restrictions shows the
question and the end date, never the student, and two restrictions are never linked to the same person.
The older automatic pause (3 reported questions, services/questions.py) stays as a backstop.
"""
from datetime import timedelta

from sqlalchemy import select

from ..db import Class, LiveQuestion, LiveSession, Question, QuestionRestriction, User, now
from . import Invalid, NotAllowed, NotFound

WEEK_CHOICES = (1, 2, 3)


def _naive(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def _owner_class(db, actor: User, class_id: int) -> Class:
    cls = db.get(Class, class_id)
    if not cls:
        raise NotFound("No such class.")
    if actor.id != cls.owner_id:
        raise NotAllowed("Only the class's lecturer can restrict questions.")
    return cls


def active(db, user: User, class_id: int, live_session_id: int | None = None):
    """The restriction that stops this student asking in this class right now, or None.
    Session restrictions only count for live questions in that same session."""
    t = _naive(now())
    for r in db.scalars(select(QuestionRestriction).where(QuestionRestriction.class_id == class_id,
                                                          QuestionRestriction.user_id == user.id,
                                                          QuestionRestriction.lifted_at.is_(None))):
        if r.kind == "weeks" and r.until and _naive(r.until) > t:
            return r
        if r.kind == "session" and live_session_id is not None and r.live_session_id == live_session_id:
            return r
    return None


def message(r) -> str:
    if r is None:
        return ""
    if r.kind == "session":
        return "Your lecturer has paused your live questions for the rest of this session."
    return f"Your lecturer has paused your questions in this class until {_naive(r.until).strftime('%-d %B')}."


def _add(db, actor, cls, user_id, kind, until=None, session_id=None, because=""):
    r = QuestionRestriction(class_id=cls.id, user_id=user_id, kind=kind, until=until, live_session_id=session_id,
                            because=(because or "")[:300], created_by=actor.id)
    db.add(r)
    return r


def from_question(db, actor: User, question_id: int, weeks: int) -> dict:
    """Restrict whoever asked this anonymous question, for 1-3 weeks. The question is hidden too."""
    if weeks not in WEEK_CHOICES:
        raise Invalid("Choose 1, 2 or 3 weeks.")
    q = db.get(Question, question_id)
    if not q:
        raise NotFound("No such question.")
    cls = _owner_class(db, actor, q.class_id)
    if q.kind != "student":
        raise Invalid("This is your own answer to a disagreement, not a student's question.")
    r = _add(db, actor, cls, q.asker_id, "weeks", until=now() + timedelta(weeks=weeks), because=q.shown_text)
    q.status = "hidden"
    db.commit()
    return {"id": r.id, "kind": r.kind, "until": r.until.isoformat()}


def from_live(db, actor: User, live_question_id: int, scope: str) -> dict:
    """Restrict whoever asked this live question: scope "session" or "1" / "2" / "3" (weeks)."""
    lq = db.get(LiveQuestion, live_question_id)
    if not lq:
        raise NotFound("No such question.")
    s = db.get(LiveSession, lq.session_id)
    cls = _owner_class(db, actor, s.class_id)
    if str(scope) == "session":
        r = _add(db, actor, cls, lq.asker_id, "session", session_id=s.id, because=lq.text)
    elif str(scope).isdigit() and int(scope) in WEEK_CHOICES:
        r = _add(db, actor, cls, lq.asker_id, "weeks", until=now() + timedelta(weeks=int(scope)), because=lq.text)
    else:
        raise Invalid("Choose this session, or 1, 2 or 3 weeks.")
    lq.hidden = True
    db.commit()
    return {"id": r.id, "kind": r.kind, "until": r.until.isoformat() if r.until else None}


def lecturer_list(db, actor: User, class_id: int) -> list[dict]:
    """Restrictions still running - the question and the end, never the student."""
    cls = _owner_class(db, actor, class_id)
    t = _naive(now())
    out = []
    for r in db.scalars(select(QuestionRestriction).where(QuestionRestriction.class_id == cls.id,
                                                          QuestionRestriction.lifted_at.is_(None))
                        .order_by(QuestionRestriction.created_at.desc())):
        if r.kind == "weeks" and _naive(r.until) <= t:
            continue
        if r.kind == "session":
            s = db.get(LiveSession, r.live_session_id)
            if not s or s.ended_at is not None:
                continue
        from .moderation import has_bad_words
        out.append({"id": r.id, "kind": r.kind, "until": r.until.isoformat() if r.until else None,
                    "because": r.because, "flagged": has_bad_words(r.because), "at": r.created_at.isoformat()})
    return out


def lift(db, actor: User, restriction_id: int) -> None:
    r = db.get(QuestionRestriction, restriction_id)
    if not r:
        raise NotFound("No such restriction.")
    _owner_class(db, actor, r.class_id)
    r.lifted_at = now()
    db.commit()

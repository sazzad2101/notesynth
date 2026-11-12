"""
Live questions (19 Oct): students send questions while the lecturer teaches the physical class.

  - The lecturer or a class rep turns a session on and off. It also ends by itself after AUTO_END_HOURS.
  - Anonymous: nobody sees who asked. The asker link exists only while the session runs (so a lecturer can
    restrict "whoever asked this", services/restrictions.py) and is deleted with the questions.
  - "Me too": a student can +1 a question once (not their own). Questions are listed by votes, then time.
  - 11 Nov: the lecturer can TYPE an answer to a question, during the lecture or afterwards; students see it at
    once. Ticking "Mark as important" highlights it as an important note (not every typed answer is one).
    ("Answered in class" still marks one answered out loud.)
  - 11 Nov: when a session ends its questions are SAVED (LiveSavedQuestion) - the words, the Me-too count, answered
    in class or not, Got it / Still unsure counts and the typed answer - and stay with the class (Past sessions,
    the class's Live Q&A tab, downloads). Never who asked: votes and the asker link are deleted as before.
    Hidden questions and ones that may be inappropriate are not saved. Pulse checks keep their two counts.
  - 11 Nov: starting a session asks for the week or topic the lecture is about - or "no week or topic", and then
    only the date says when it was.
  - One question per student every RATE_SECONDS. Rewording (to hide writing style) is optional here.
"""
import secrets
from datetime import timedelta

from sqlalchemy import func, select

from ..db import (Class, LiveAnswerMark, LivePulse, LivePulseVote, LiveQuestion, LiveSavedQuestion, LiveSession, LiveVote,
                  Membership, User, Week, now)
from . import Invalid, NotAllowed, NotFound
from .classes import is_owner, is_rep, membership

AUTO_END_HOURS = 3
RATE_SECONDS = 30
MAX_LEN = 500


def _naive(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def _class(db, class_id) -> Class:
    cls = db.get(Class, class_id)
    if not cls:
        raise NotFound("No such class.")
    return cls


def _role(db, user, cls):
    if is_owner(user, cls):
        return "lecturer"
    m = membership(db, user, cls)
    if not (m and m.status == "active"):
        raise NotAllowed("Only this class's lecturer and students can use its live questions.")
    return "rep" if m.is_rep else "student"


def _finish(db, s: LiveSession) -> None:
    """End a session: SAVE its questions (anonymous) and the counts; delete the votes and who asked."""
    qs = list(db.scalars(select(LiveQuestion).where(LiveQuestion.session_id == s.id)))
    ids = [q.id for q in qs] or [0]
    s.n_questions = len(qs)
    s.n_askers = len({q.asker_id for q in qs})
    s.n_votes = db.scalar(select(func.count()).select_from(LiveVote).where(LiveVote.question_id.in_(ids))) or 0
    votes, marks = _votes(db, ids), _marks(db, ids)
    for q in qs:
        if q.hidden or q.flagged:                    # hidden / may be inappropriate: not kept
            continue
        db.add(LiveSavedQuestion(session_id=s.id, text=q.text, me_too=votes.get(q.id, 0),
                                 answered_in_class=q.answered_at is not None,
                                 got=marks.get(q.id, {}).get("got", 0), issue=marks.get(q.id, {}).get("issue", 0),
                                 answer_text=q.answer_text or "", important=bool(q.important and q.answer_text),
                                 answered_at=q.answered_at, asked_at=q.created_at))
    for p in db.scalars(select(LivePulse).where(LivePulse.session_id == s.id)):
        c = _pulse_counts(db, p)
        p.n_got, p.n_lost = c["got"], c["lost"]
        p.closed_at = p.closed_at or now()
    db.query(LiveVote).filter(LiveVote.question_id.in_(ids)).delete(synchronize_session=False)
    db.query(LiveAnswerMark).filter(LiveAnswerMark.question_id.in_(ids)).delete(synchronize_session=False)
    pids = list(db.scalars(select(LivePulse.id).where(LivePulse.session_id == s.id))) or [0]
    db.query(LivePulseVote).filter(LivePulseVote.pulse_id.in_(pids)).delete(synchronize_session=False)
    db.query(LiveQuestion).filter(LiveQuestion.session_id == s.id).delete(synchronize_session=False)
    s.ended_at = now()
    db.commit()


def current(db, cls: Class):
    """The class's running session, or None. A session past its automatic end is ended here."""
    s = db.scalar(select(LiveSession).where(LiveSession.class_id == cls.id, LiveSession.ended_at.is_(None))
                  .order_by(LiveSession.started_at.desc()))
    if s and _naive(s.ends_at) <= _naive(now()):
        _finish(db, s)
        return None
    return s


def NOTIFY(class_id, starter_id):
    """Send "live questions started" notifications in the background (tests swap this)."""
    from . import push
    push.notify_live_started_later(class_id, starter_id)


def start(db, actor: User, class_id: int, week_id: int | None = None, no_week: bool = False) -> dict:
    """week_id: the week or topic this lecture is about. no_week=True: none - only the date says when it was."""
    cls = _class(db, class_id)
    if _role(db, actor, cls) not in ("lecturer", "rep"):
        raise NotAllowed("Only the lecturer or a class rep can start live questions.")
    if cls.status != "active":
        raise NotAllowed("This class has ended.")
    s = current(db, cls)
    if not s:
        if week_id is not None:
            w = db.get(Week, int(week_id))
            if not w or w.class_id != cls.id:
                raise Invalid("Pick one of this class's weeks or topics.")
        elif not no_week:
            raise Invalid("Pick the week or topic this lecture is about, or tick \"No week or topic\".")
        s = LiveSession(class_id=cls.id, started_by=actor.id, ends_at=now() + timedelta(hours=AUTO_END_HOURS),
                        screen_token=secrets.token_urlsafe(24), week_id=int(week_id) if week_id is not None else None)
        db.add(s)
        db.commit()
        NOTIFY(cls.id, actor.id)                 # 29 Oct: tell the class (notifications on their devices)
    return {"session_id": s.id, "ends_at": s.ends_at.isoformat()}


def end(db, actor: User, class_id: int) -> dict:
    cls = _class(db, class_id)
    if _role(db, actor, cls) not in ("lecturer", "rep"):
        raise NotAllowed("Only the lecturer or a class rep can end live questions.")
    s = current(db, cls)
    if not s:
        return {"ended": False}
    _finish(db, s)
    return {"ended": True, "questions": s.n_questions, "students": s.n_askers, "me_too": s.n_votes}


def ask(db, user: User, class_id: int, text: str, reword_it: bool = False) -> dict:
    from . import questions, restrictions
    cls = _class(db, class_id)
    if _role(db, user, cls) == "lecturer":
        raise NotAllowed("Lecturers don't send live questions.")
    s = current(db, cls)
    if not s:
        raise Invalid("Live questions aren't on in this class right now.")
    r = restrictions.active(db, user, cls.id, live_session_id=s.id)
    if r:
        raise NotAllowed(restrictions.message(r))
    text = (text or "").strip()
    if not text:
        raise Invalid("Write your question first.")
    if len(text) > MAX_LEN:
        raise Invalid(f"Keep live questions under {MAX_LEN} characters.")
    last = db.scalar(select(LiveQuestion.created_at).where(LiveQuestion.session_id == s.id,
                                                           LiveQuestion.asker_id == user.id)
                     .order_by(LiveQuestion.created_at.desc()))
    if last is not None:
        wait = RATE_SECONDS - (_naive(now()) - _naive(last)).total_seconds()
        if wait > 0:
            raise Invalid(f"One question every {RATE_SECONDS} seconds - try again in {int(wait) + 1} s.")
    from .moderation import flag_live_question
    shown = questions.reword(text)[:MAX_LEN] if reword_it else text
    q = LiveQuestion(session_id=s.id, asker_id=user.id, text=shown, flagged=flag_live_question(shown))
    db.add(q)
    db.commit()
    return {"id": q.id, "text": q.text, "flagged": q.flagged}


def _question(db, question_id, any_state=False):
    q = db.get(LiveQuestion, question_id)
    if not q or (q.hidden and not any_state):
        raise NotFound("That question is gone.")
    s = db.get(LiveSession, q.session_id)
    if s.ended_at is not None:
        raise NotFound("That session has ended.")
    return q, s, _class(db, s.class_id)


def vote(db, user: User, question_id: int) -> dict:
    """'Me too' - press again to take it back. Not on your own question."""
    q, s, cls = _question(db, question_id)
    if _role(db, user, cls) == "lecturer":
        raise NotAllowed("Only students can say 'me too'.")
    if q.asker_id == user.id:
        raise Invalid("That's your own question.")
    v = db.get(LiveVote, (q.id, user.id))
    if v:
        db.delete(v)
    else:
        db.add(LiveVote(question_id=q.id, user_id=user.id))
    db.commit()
    return {"voted": v is None, "votes": _votes(db, [q.id]).get(q.id, 0)}


def hide(db, actor: User, question_id: int, hidden: bool = True) -> dict:
    """Hide a live question (hidden=False puts it back - 21 Oct)."""
    q, s, cls = _question(db, question_id, any_state=not hidden)
    if not is_owner(actor, cls):
        raise NotAllowed("Only the lecturer can hide a live question.")
    q.hidden = bool(hidden)
    db.commit()
    return {"hidden": q.hidden}


def _votes(db, ids):
    return dict(db.execute(select(LiveVote.question_id, func.count()).where(LiveVote.question_id.in_(ids or [0]))
                           .group_by(LiveVote.question_id)).all())


def _marks(db, ids):
    out = {}
    for qid, choice, n in db.execute(select(LiveAnswerMark.question_id, LiveAnswerMark.choice, func.count())
                                     .where(LiveAnswerMark.question_id.in_(ids or [0]))
                                     .group_by(LiveAnswerMark.question_id, LiveAnswerMark.choice)).all():
        out.setdefault(qid, {})[choice] = n
    return out


def _rows(db, s, user=None):
    qs = list(db.scalars(select(LiveQuestion).where(LiveQuestion.session_id == s.id, LiveQuestion.hidden.is_(False))))
    votes = _votes(db, [q.id for q in qs])
    marks = _marks(db, [q.id for q in qs])
    my_marks = dict(db.execute(select(LiveAnswerMark.question_id, LiveAnswerMark.choice).where(
        LiveAnswerMark.user_id == user.id, LiveAnswerMark.question_id.in_([q.id for q in qs] or [0]))).all()) \
        if user else {}
    mine_votes = set(db.scalars(select(LiveVote.question_id).where(LiveVote.user_id == user.id,
                                                                   LiveVote.question_id.in_([q.id for q in qs] or [0])))) \
        if user else set()
    rows = [{"id": q.id, "text": q.text, "votes": votes.get(q.id, 0), "at": q.created_at.isoformat(),
             "flagged": bool(q.flagged), "answered": q.answered_at is not None, "answer": q.answer_text or "",
             "important": bool(q.important and q.answer_text),
             **({"mine": q.asker_id == user.id, "voted": q.id in mine_votes, "my_mark": my_marks.get(q.id)}
                if user else {"got": marks.get(q.id, {}).get("got", 0), "issue": marks.get(q.id, {}).get("issue", 0)})}
            for q in qs]
    rows.sort(key=lambda r: (r["answered"] or bool(r["answer"]), -r["votes"], r["at"]))   # answered ones move down
    return rows


# ------------------------------------------------------------------ answered -> "got it" / "still unsure"
def answered(db, actor: User, question_id: int, done: bool = True) -> dict:
    """The lecturer marks a question answered (said out loud in class). Students can then say if they got it."""
    q, s, cls = _question(db, question_id)
    if not is_owner(actor, cls):
        raise NotAllowed("Only the lecturer can mark a question answered.")
    q.answered_at = now() if done else None
    if not done:
        db.query(LiveAnswerMark).filter(LiveAnswerMark.question_id == q.id).delete(synchronize_session=False)
    db.commit()
    return {"answered": q.answered_at is not None}


def answer_mark(db, user: User, question_id: int, choice: str | None) -> dict:
    q, s, cls = _question(db, question_id)
    if _role(db, user, cls) == "lecturer":
        raise NotAllowed("Only students can say whether they got the answer.")
    if q.answered_at is None and not q.answer_text:
        raise Invalid("The lecturer hasn't answered this one yet.")
    row = db.get(LiveAnswerMark, (q.id, user.id))
    if choice in (None, "", "clear"):
        if row:
            db.delete(row)
    elif choice in ("got", "issue"):
        if row:
            row.choice = choice
        else:
            db.add(LiveAnswerMark(question_id=q.id, user_id=user.id, choice=choice))
    else:
        raise Invalid("Choose Got it or Still unsure.")
    db.commit()
    return {"my_mark": None if choice in (None, "", "clear") else choice}


# ------------------------------------------------------------------ typed answers (11 Nov)
MAX_ANSWER = 4000


def type_answer(db, actor: User, question_id: int, text: str, important: bool = False) -> dict:
    """The lecturer types an answer to a question of the running session (empty text takes it away).
    important: "Mark as important" - shown highlighted as an important note."""
    q, s, cls = _question(db, question_id)
    if not is_owner(actor, cls):
        raise NotAllowed("Only the lecturer can answer live questions.")
    q.answer_text = (text or "").strip()[:MAX_ANSWER]
    q.important = bool(important and q.answer_text)
    db.commit()
    return {"answer": q.answer_text, "important": q.important}


def _saved(db, saved_id):
    sq = db.get(LiveSavedQuestion, saved_id)
    if not sq:
        raise NotFound("That question is gone.")
    s = db.get(LiveSession, sq.session_id)
    return sq, s, _class(db, s.class_id)


def type_saved_answer(db, actor: User, saved_id: int, text: str, important: bool = False) -> dict:
    """Add, change or take away the typed answer of a question from an earlier session."""
    sq, s, cls = _saved(db, saved_id)
    if not is_owner(actor, cls):
        raise NotAllowed("Only the lecturer can answer live questions.")
    sq.answer_text = (text or "").strip()[:MAX_ANSWER]
    sq.important = bool(important and sq.answer_text)
    sq.answered_at = sq.answered_at or (now() if sq.answer_text else None)
    db.commit()
    return {"answer": sq.answer_text, "important": sq.important}


def delete_saved(db, actor: User, saved_id: int) -> dict:
    sq, s, cls = _saved(db, saved_id)
    if not is_owner(actor, cls):
        raise NotAllowed("Only the lecturer can delete saved live questions.")
    db.delete(sq)
    db.commit()
    return {"deleted": saved_id}


def _week_label(db, cls, week_id):
    if not week_id:
        return None
    w = db.get(Week, week_id)
    if not w:
        return None
    word = "Topic" if (cls.unit_kind or "week") == "topic" else "Week"
    return {"week_id": w.id, "n": w.n, "label": f"{word} {w.n}" + (f" - {w.title}" if w.title else "")}


def past_sessions(db, user: User, class_id: int, week_ids: list[int] | None = None, all_weeks: bool = True) -> list[dict]:
    """Every ended session of the class, newest first, with its saved questions (anonymous) and pulse checks.
    For the lecturer, class reps and students of the class - also after the class has ended (read-only).
    week_ids (downloads): only the sessions about those weeks/topics; sessions with no week or topic are kept
    only when all_weeks is True."""
    cls = _class(db, class_id)
    if not is_owner(user, cls):
        m = membership(db, user, cls)
        if not m or m.status != "active":
            raise NotAllowed("Only this class's lecturer and students can see its live questions.")
    out = []
    for s in db.scalars(select(LiveSession).where(LiveSession.class_id == cls.id, LiveSession.ended_at.is_not(None))
                        .order_by(LiveSession.started_at.desc())):
        if week_ids is not None and not ((s.week_id in week_ids) or (s.week_id is None and all_weeks)):
            continue
        qs = list(db.scalars(select(LiveSavedQuestion).where(LiveSavedQuestion.session_id == s.id)))
        qs.sort(key=lambda q: (-q.me_too, q.asked_at))
        pulses = [{"prompt": p.prompt, "got": p.n_got, "lost": p.n_lost} for p in db.scalars(
            select(LivePulse).where(LivePulse.session_id == s.id).order_by(LivePulse.opened_at))]
        out.append({"id": s.id, "started_at": s.started_at.isoformat(), "week": _week_label(db, cls, s.week_id),
                    "questions": [{"id": q.id, "text": q.text, "me_too": q.me_too, "answered_in_class": q.answered_in_class,
                                   "got": q.got, "issue": q.issue, "answer": q.answer_text or "",
                                   "important": bool(q.important and q.answer_text)} for q in qs],
                    "pulses": pulses, "n_questions": len(qs), "n_typed": sum(1 for q in qs if q.answer_text),
                    "n_important": sum(1 for q in qs if q.important and q.answer_text),
                    "n_in_class": sum(1 for q in qs if q.answered_in_class)})
    return out


# ------------------------------------------------------------------ pulse check ("Got it? / Lost?")
def _open_pulse(db, s):
    return db.scalar(select(LivePulse).where(LivePulse.session_id == s.id, LivePulse.closed_at.is_(None))
                     .order_by(LivePulse.opened_at.desc()))


def _pulse_counts(db, p):
    c = dict(db.execute(select(LivePulseVote.choice, func.count()).where(LivePulseVote.pulse_id == p.id)
                        .group_by(LivePulseVote.choice)).all())
    return {"got": c.get("got", 0), "lost": c.get("lost", 0)}


def pulse_open(db, actor: User, class_id: int, prompt: str = "") -> dict:
    cls = _class(db, class_id)
    if not is_owner(actor, cls):
        raise NotAllowed("Only the lecturer can run a pulse check.")
    s = current(db, cls)
    if not s:
        raise Invalid("Start live questions first.")
    old = _open_pulse(db, s)
    if old:
        old.closed_at = now()
    p = LivePulse(session_id=s.id, prompt=(prompt or "").strip()[:200] or "Did you get that?")
    db.add(p)
    db.commit()
    return {"pulse_id": p.id, "prompt": p.prompt}


def pulse_close(db, actor: User, class_id: int) -> dict:
    cls = _class(db, class_id)
    if not is_owner(actor, cls):
        raise NotAllowed("Only the lecturer can close a pulse check.")
    s = current(db, cls)
    p = _open_pulse(db, s) if s else None
    if not p:
        return {"closed": False}
    p.closed_at = now()
    db.commit()
    return {"closed": True, **_pulse_counts(db, p)}


def pulse_vote(db, user: User, class_id: int, choice: str) -> dict:
    cls = _class(db, class_id)
    if _role(db, user, cls) == "lecturer":
        raise NotAllowed("Only students answer a pulse check.")
    s = current(db, cls)
    p = _open_pulse(db, s) if s else None
    if not p:
        raise Invalid("There's no pulse check open right now.")
    if choice not in ("got", "lost"):
        raise Invalid("Choose Got it or Lost.")
    row = db.get(LivePulseVote, (p.id, user.id))
    if row:
        row.choice = choice                     # they can change their mind while it's open
    else:
        db.add(LivePulseVote(pulse_id=p.id, user_id=user.id, choice=choice))
    db.commit()
    return {"mine": choice}


def _pulses(db, s, user=None):
    """The open pulse (with counts for the lecturer, the student's own answer otherwise) and earlier results."""
    cur, past = None, []
    for p in db.scalars(select(LivePulse).where(LivePulse.session_id == s.id).order_by(LivePulse.opened_at.desc())):
        d = {"id": p.id, "prompt": p.prompt, "at": p.opened_at.isoformat(), **_pulse_counts(db, p)}
        if user is not None:
            mine = db.get(LivePulseVote, (p.id, user.id))
            d = {"id": p.id, "prompt": p.prompt, "at": d["at"], "mine": mine.choice if mine else None}
        if p.closed_at is None and cur is None:
            cur = d
        elif user is None:
            past.append(d)
    return cur, past


def view(db, user: User, class_id: int) -> dict:
    """The live page for one class. Students see 'mine' / 'voted' flags (their own only); the lecturer sees no
    identity at all."""
    from . import restrictions
    cls = _class(db, class_id)
    role = _role(db, user, cls)
    s = current(db, cls)
    out = {"class_id": cls.id, "code": cls.code, "name": cls.name, "role": role, "live": bool(s),
           "can_manage": role in ("lecturer", "rep"), "rate_seconds": RATE_SECONDS, "max_len": MAX_LEN}
    if s:
        cur, past_p = _pulses(db, s, None if role == "lecturer" else user)
        out.update({"session_id": s.id, "started_at": s.started_at.isoformat(), "ends_at": s.ends_at.isoformat(),
                    "week": _week_label(db, cls, s.week_id),
                    "questions": _rows(db, s, None if role == "lecturer" else user), "pulse": cur})
        if role == "lecturer":
            out["past_pulses"] = past_p
            out["hidden"] = [{"id": q.id, "text": q.text, "flagged": bool(q.flagged)} for q in db.scalars(
                select(LiveQuestion).where(LiveQuestion.session_id == s.id, LiveQuestion.hidden.is_(True))
                .order_by(LiveQuestion.created_at))]
        if role == "lecturer":
            out["screen_token"] = s.screen_token
        else:
            r = restrictions.active(db, user, cls.id, live_session_id=s.id)
            out["restricted"] = restrictions.message(r) if r else ""
    if out["can_manage"] and not s:            # 11 Nov: the start box asks which week or topic
        word = "Topic" if (cls.unit_kind or "week") == "topic" else "Week"
        out["unit"] = word
        out["weeks"] = [{"id": w.id, "label": f"{word} {w.n}" + (f" - {w.title}" if w.title else "")}
                        for w in db.scalars(select(Week).where(Week.class_id == cls.id).order_by(Week.n))]
    if role == "lecturer":
        past = db.scalars(select(LiveSession).where(LiveSession.class_id == cls.id, LiveSession.ended_at.is_not(None))
                          .order_by(LiveSession.started_at.desc()).limit(10))
        out["past"] = [{"started_at": p.started_at.isoformat(), "questions": p.n_questions, "students": p.n_askers,
                        "me_too": p.n_votes} for p in past]
    return out


def my_live(db, user: User) -> list[dict]:
    """Classes this person can use live questions in, with whether a session is on now (sidebar and list)."""
    if user.role == "lecturer":
        classes = list(db.scalars(select(Class).where(Class.owner_id == user.id, Class.status == "active")))
    else:
        ids = list(db.scalars(select(Membership.class_id).where(Membership.user_id == user.id,
                                                                Membership.status == "active")))
        classes = list(db.scalars(select(Class).where(Class.id.in_(ids or [0]), Class.status == "active")))
    out = []
    for c in classes:
        s = current(db, c)
        out.append({"class_id": c.id, "code": c.code, "name": c.name, "live": bool(s),
                    "can_manage": is_owner(user, c) or is_rep(user, c),
                    "questions": db.scalar(select(func.count()).select_from(LiveQuestion).where(
                        LiveQuestion.session_id == s.id, LiveQuestion.hidden.is_(False))) if s else 0})
    out.sort(key=lambda r: (not r["live"], r["code"]))
    return out


def screen(db, token: str) -> dict:
    """The projector page's data: the questions and their 'me too' counts - nothing else."""
    s = db.scalar(select(LiveSession).where(LiveSession.screen_token == token))
    if not s:
        raise NotFound("This live session doesn't exist.")
    cls = _class(db, s.class_id)
    if s.ended_at is None and _naive(s.ends_at) <= _naive(now()):
        _finish(db, s)
    if s.ended_at is not None:
        return {"live": False, "code": cls.code, "name": cls.name, "questions": []}
    rows = _rows(db, s)
    cur, _ = _pulses(db, s)
    for r in rows:                     # the projector never shows a hidden question's words
        if r["flagged"]:
            r["text"] = ""
    return {"live": True, "code": cls.code, "name": cls.name, "questions": rows, "pulse": cur}


# ------------------------------------------------------------------ deleting live questions (22 Oct)
def _erase(db, q):
    for model in (LiveVote, LiveAnswerMark):
        db.query(model).filter(model.question_id == q.id).delete(synchronize_session=False)
    db.delete(q)


def delete(db, actor: User, question_id: int) -> dict:
    """The asker deletes their own live question, or the lecturer deletes anyone's (hidden ones too)."""
    q, s, cls = _question(db, question_id, any_state=True)
    if is_owner(actor, cls):
        pass
    elif q.asker_id == actor.id and not q.hidden:
        pass
    else:
        raise NotFound("That question is gone.")
    _erase(db, q)
    db.commit()
    return {"deleted": [question_id]}


def delete_many(db, actor: User, class_id: int, ids: list[int] | None = None, everything: bool = False) -> dict:
    """The lecturer deletes the selected questions of the running session, or all of them."""
    cls = _class(db, class_id)
    if not is_owner(actor, cls):
        raise NotAllowed("Only the lecturer can delete students' live questions.")
    s = current(db, cls)
    if not s:
        raise Invalid("Live questions are off in this class.")
    q = select(LiveQuestion).where(LiveQuestion.session_id == s.id)
    if not everything:
        if not ids:
            raise Invalid("Select the questions to delete first.")
        q = q.where(LiveQuestion.id.in_([int(i) for i in ids]))
    gone = []
    for row in list(db.scalars(q)):
        gone.append(row.id)
        _erase(db, row)
    db.commit()
    return {"deleted": gone}

"""
Anonymous questions to the lecturer (Sazzad's idea; spec amendment 15 Oct, section 7).

  - The lecturer NEVER sees who asked. The system keeps the link (asker_id) only so replies reach
    the right student and abuse can be handled. No API response to a lecturer contains it.
  - "Reword my question" is on by default: DeepSeek rewrites the question in plain neutral English so
    the lecturer can't recognise a student from their writing style. The student previews the
    reworded text and can edit it before sending; their original stays visible only to them.
  - The lecturer answers either the one student (private) or the whole class. Whole-class answers
    appear to every student under "Answered for the whole class".
  - The lecturer can report a question: it is hidden. After REPORT_LIMIT reported questions an account's
    anonymous questions are paused (the class rep and other students are never told who).
  - The lecturer can also restrict whoever asked a question for 1-3 weeks (services/restrictions.py).
"""
from sqlalchemy import func, select

from ..db import Class, Membership, Question, QuestionReply, User, now
from . import Invalid, NotAllowed, NotFound

REPORT_LIMIT = 3
MAX_LEN = 1500
LLM = None          # tests put a stand-in here

REWORD_PROMPT = """A student is sending this question to their lecturer anonymously.
Rewrite it so the lecturer cannot recognise the student from their writing style:
plain, neutral, grammatical English; keep the full meaning and every technical detail;
remove names, greetings, slang, emoji and anything that identifies the student or their friends.
Do not answer the question and do not add anything.

Question:
{text}

Reply with JSON only: {{"question": "the rewritten question"}}"""


def _llm():
    global LLM
    if LLM is None:
        from ..adapters import get_llm
        LLM = get_llm()
    return LLM


def _class(db, class_id):
    cls = db.get(Class, class_id)
    if not cls:
        raise NotFound("No such class.")
    return cls


def _active_student(db, user, cls):
    m = db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user.id))
    if not (m and m.status == "active"):
        raise NotAllowed("Only students in this class can ask its lecturer.")


def paused(db, user: User) -> bool:
    n = db.scalar(select(func.count()).select_from(Question).where(Question.asker_id == user.id,
                                                                   Question.status == "hidden"))
    return n >= REPORT_LIMIT


def reword(text: str) -> str:
    d = _llm().json_obj(REWORD_PROMPT.format(text=text.strip()), max_tokens=1500, effort="none")
    q = (d.get("question") or "").strip() if isinstance(d, dict) else ""
    if not q:
        raise Invalid("Couldn't reword the question right now. Try again, or send it as written.")
    return q[:MAX_LEN]


def preview(db, user: User, class_id: int, text: str) -> dict:
    cls = _class(db, class_id)
    _active_student(db, user, cls)
    _check_text(text)
    return {"original": text.strip(), "reworded": reword(text)}


def _check_text(text):
    if not text or not text.strip():
        raise Invalid("Write your question first.")
    if len(text) > MAX_LEN:
        raise Invalid(f"Keep the question under {MAX_LEN} characters.")


def ask(db, user: User, class_id: int, text: str, reword_it: bool = True, shown_text: str | None = None) -> dict:
    cls = _class(db, class_id)
    _active_student(db, user, cls)
    _check_text(text)
    if paused(db, user):
        raise NotAllowed("Your anonymous questions are paused because several were reported. "
                         "You can still talk to your lecturer directly.")
    from . import restrictions
    r = restrictions.active(db, user, cls.id)
    if r:
        raise NotAllowed(restrictions.message(r))
    if reword_it:
        shown = (shown_text or "").strip() or reword(text)
        _check_text(shown)
    else:
        shown = text.strip()
    from .moderation import flag_class_question
    q = Question(class_id=cls.id, asker_id=user.id, original_text=text.strip(), shown_text=shown, reworded=reword_it,
                 flagged=flag_class_question(shown))
    db.add(q); db.commit()
    return {"id": q.id, "shown_text": q.shown_text, "status": q.status, "flagged": q.flagged}


def _flagged(q) -> bool:
    """Stored flag, or the word list (so questions sent before 20 Oct are covered too)."""
    from .moderation import has_bad_words
    return bool(q.flagged) or has_bad_words(q.shown_text)


def _replies(db, q, scopes):
    return [{"text": r.text, "scope": r.scope, "at": r.created_at.isoformat()}
            for r in db.scalars(select(QuestionReply).where(QuestionReply.question_id == q.id,
                                                            QuestionReply.scope.in_(scopes))
                                .order_by(QuestionReply.created_at))]


def student_view(db, user: User, class_id: int) -> dict:
    cls = _class(db, class_id)
    _active_student(db, user, cls)
    mine = [{"id": q.id, "original": q.original_text, "shown_text": q.shown_text, "reworded": q.reworded,
             "flagged": _flagged(q),
             "status": "answered" if q.status == "answered" else ("removed" if q.status == "hidden" else "waiting"),
             "at": q.created_at.isoformat(), "replies": _replies(db, q, ("private", "class"))}
            for q in db.scalars(select(Question).where(Question.class_id == cls.id, Question.asker_id == user.id)
                                .order_by(Question.created_at.desc()))]
    everyone = []
    for q in db.scalars(select(Question).where(Question.class_id == cls.id, Question.status != "hidden")
                        .order_by(Question.created_at.desc())):
        rs = _replies(db, q, ("class",))
        if rs:
            everyone.append({"id": q.id, "question": q.shown_text, "answers": rs, "at": q.created_at.isoformat(),
                             "flagged": _flagged(q)})
    from . import restrictions
    r = restrictions.active(db, user, cls.id)
    return {"mine": mine, "class_answers": everyone, "paused": paused(db, user),
            "restricted": restrictions.message(r) if r else ""}


def lecturer_view(db, actor: User, class_id: int) -> dict:
    """The lecturer's inbox. Contains NO identity of any kind - not even an anonymous per-student id,
    which would let the lecturer link one student's questions together."""
    cls = _class(db, class_id)
    if actor.id != cls.owner_id:
        raise NotAllowed("Only the class's lecturer can read its anonymous questions.")
    rows = [{"id": q.id, "question": q.shown_text, "status": q.status, "at": q.created_at.isoformat(),
             "flagged": _flagged(q), "replies": _replies(db, q, ("private", "class"))}
            for q in db.scalars(select(Question).where(Question.class_id == cls.id, Question.kind == "student")
                                .order_by(Question.created_at.desc()))]
    return {"open": [r for r in rows if r["status"] == "open"], "answered": [r for r in rows if r["status"] == "answered"],
            "hidden": [r for r in rows if r["status"] == "hidden"]}


def _owned_question(db, actor, question_id):
    q = db.get(Question, question_id)
    if not q:
        raise NotFound("No such question.")
    if actor.id != _class(db, q.class_id).owner_id:
        raise NotAllowed("Only the class's lecturer can do this.")
    return q


def reply(db, actor: User, question_id: int, text: str, scope: str) -> dict:
    q = _owned_question(db, actor, question_id)
    if scope not in ("private", "class"):
        raise Invalid("Answer the student only, or the whole class.")
    if not text.strip():
        raise Invalid("Write an answer first.")
    db.add(QuestionReply(question_id=q.id, by_id=actor.id, text=text.strip()[:10_000], scope=scope))
    q.status = "answered"
    db.commit()
    return {"id": q.id, "status": q.status}


def report(db, actor: User, question_id: int) -> dict:
    q = _owned_question(db, actor, question_id)
    if q.kind != "student":
        raise Invalid("This is your own answer to a disagreement, not a student's question.")
    q.status = "hidden"
    db.commit()
    return {"id": q.id, "status": "hidden"}


def unhide(db, actor: User, question_id: int) -> dict:
    """Undo Report (21 Oct): the question comes back, and it no longer counts towards the automatic pause."""
    q = _owned_question(db, actor, question_id)
    if q.status == "hidden":
        has_reply = db.scalar(select(func.count()).select_from(QuestionReply).where(QuestionReply.question_id == q.id))
        q.status = "answered" if has_reply else "open"
        db.commit()
    return {"id": q.id, "status": q.status}


# ------------------------------------------------------------------ deleting questions (22 Oct)
def _erase(db, q):
    db.query(QuestionReply).filter(QuestionReply.question_id == q.id).delete(synchronize_session=False)
    db.delete(q)


def delete(db, actor: User, question_id: int) -> dict:
    """The asker deletes their own question (e.g. sent by accident), or the class's lecturer deletes anyone's.
    Gone for good, with its answers. A question the lecturer already removed (reported) can't be deleted by its
    asker - it still counts towards the automatic pause; the lecturer can delete it."""
    q = db.get(Question, question_id)
    if not q:
        raise NotFound("No such question.")
    cls = _class(db, q.class_id)
    if actor.id == cls.owner_id:
        pass
    elif actor.id == q.asker_id:
        if q.status == "hidden":
            raise NotAllowed("Your lecturer already removed this question.")
    else:
        raise NotFound("No such question.")             # someone else's question looks like a missing one
    _erase(db, q)
    db.commit()
    return {"deleted": [question_id]}


def delete_many(db, actor: User, class_id: int, ids: list[int] | None = None, everything: bool = False) -> dict:
    """The lecturer deletes the selected questions of a class, or all of them."""
    cls = _class(db, class_id)
    if actor.id != cls.owner_id:
        raise NotAllowed("Only the class's lecturer can delete students' questions.")
    q = select(Question).where(Question.class_id == cls.id)
    if not everything:
        if not ids:
            raise Invalid("Select the questions to delete first.")
        q = q.where(Question.id.in_([int(i) for i in ids]))
    gone = []
    for row in list(db.scalars(q)):
        gone.append(row.id)
        _erase(db, row)
    db.commit()
    return {"deleted": gone}


# ------------------------------------------------------------------ answering a disagreement (3 Nov)
def disagreement_key(week_n: int, group: list[dict]) -> str:
    """A stable id for one disagreement: its week and its two versions (the same disagreement in a rebuilt week
    keeps the same id)."""
    import hashlib
    import json
    texts = sorted(v["text"].strip() for v in group)
    return f"w{week_n}-" + hashlib.sha1(json.dumps(texts).encode()).hexdigest()[:16]


def disagreement_text(week_n: int, week_title: str, group: list[dict]) -> str:
    """What students see as the 'question': the point their notes disagree on - no names, no counts."""
    label = f"Week {week_n}" + (f" ({week_title})" if week_title else "")
    return (f"{label}: classmates' notes disagree on this point - "
            + " / ".join(f"\u201c{v['text'].strip()}\u201d" for v in group))


def answer_disagreement(db, actor: User, class_id: int, week_n: int, key: str, text: str) -> dict:
    """The class's lecturer answers a disagreement for the whole class. It appears to every student under
    'Answered for the whole class' in their Questions tab, with nobody shown as having asked."""
    from .classes import weeks_of
    from .synthesis import disagreement_groups
    from ..db import Synthesis
    cls = _class(db, class_id)
    if actor.id != cls.owner_id:
        raise NotAllowed("Only the class's lecturer can answer for the whole class.")
    if not (text or "").strip():
        raise Invalid("Write an answer first.")
    week = next((w for w in weeks_of(db, cls) if w.n == week_n), None)
    if week is None:
        raise NotFound("No such week.")
    done = db.scalar(select(Synthesis).where(Synthesis.week_id == week.id, Synthesis.status == "done")
                     .order_by(Synthesis.version.desc()))
    group = next((g for g in (disagreement_groups(db, done.id) if done else [])
                  if disagreement_key(week_n, g) == key), None)
    if group is None:
        raise NotFound("That disagreement is no longer in the class notes (they may have been rebuilt).")
    q = db.scalar(select(Question).where(Question.class_id == cls.id, Question.kind == "disagreement",
                                         Question.ref == key))
    if q is None:
        shown = disagreement_text(week_n, week.title or "", group)
        q = Question(class_id=cls.id, asker_id=actor.id, original_text=shown, shown_text=shown, reworded=False,
                     flagged=False, status="answered", kind="disagreement", ref=key)
        db.add(q); db.flush()
    db.add(QuestionReply(question_id=q.id, by_id=actor.id, text=text.strip()[:10_000], scope="class"))
    db.commit()
    return {"id": q.id, "status": "answered", "key": key}


def disagreement_answers(db, cls) -> dict:
    """key -> the lecturer's whole-class answers to that disagreement (oldest first)."""
    out = {}
    for q in db.scalars(select(Question).where(Question.class_id == cls.id, Question.kind == "disagreement")):
        out[q.ref] = [r["text"] for r in _replies(db, q, ("class",))]
    return out

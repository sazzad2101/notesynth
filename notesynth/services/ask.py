"""
Ask: a study assistant that answers ONLY from the class's checked notes (spec amendment 15 Oct, section 8).

How one question is answered:
  1. Retrieve - the kept (checked) sentences of every week's latest class notes are compared with the
     question (MiniLM similarity, the same model the disagreement detector uses); the closest TOP_K go on.
  2. Answer   - DeepSeek writes a short answer from those sentences only, citing them by number,
     or says the notes don't cover the question.
  3. Check    - every answer sentence goes through the same DeepSeek check as the class notes
     (check_llm.check, thinking "low"). Sentences the notes don't support are dropped. If nothing
     survives, the student is told the notes don't cover it - never shown an unchecked answer.
  4. Disagree - if the answer rests on a class-notes sentence that is part of a disagreement, both
     versions are shown with how many students wrote each. The assistant never picks one.
Not covered, or a disagreement: the student is offered "Ask your lecturer anonymously".

Every question is logged (ask_log) for the lecturer's topic briefing (services/topics.py). Only the
student who asked can read their questions and answers.
"""
import json
import logging
from datetime import timedelta

from sqlalchemy import func, select

from ..db import AskChat, AskLog, Citation, Class, Membership, Synthesis, SynthesisClaim, User, Week, now
from ..pipeline.check_llm import check
from . import Invalid, NotAllowed, NotFound

TOP_K = 10
MIN_SIM = 0.2           # below this a class-notes sentence is not about the question at all
DAILY_LIMIT = 40        # questions per student per class per 24 hours (keeps API cost bounded)
MAX_LEN = 500
HISTORY = 10
ENGINES = None          # (llm, sim); tests put stand-ins here. Default: the synthesis engines.

ANSWER_PROMPT = """You answer a student's question using ONLY their class's checked lecture notes below.

NOTES ([id] text, grouped by week):
{notes}

{earlier}QUESTION from a student:
{question}

Rules:
1. Use only the notes. Do not use your own knowledge, even if you know the answer. If the notes don't answer the question, set "covered" to false and give no answer.
2. Keep it short: 1 to 5 sentences in plain English. Give the ids of the notes each sentence comes from.
3. If notes give different versions of the same fact (classmates disagree), say so and give both versions. Don't pick one and don't say which is right.
4. A partial answer is fine: answer the part the notes cover and set "covered" to true.
5. If there is an EARLIER CONVERSATION, use it ONLY to understand what the question refers to (e.g. "it", "why?").
   The answer must still come only from the notes above, never from the earlier answers or your own knowledge.

Reply with JSON only:
{{"covered": true, "answer": [{{"text": "one sentence", "ids": [3, 7]}}]}}"""


def _engines():
    if ENGINES is not None:
        return ENGINES
    from . import synthesis
    llm, _split, _probs, sim = synthesis.engines()
    return llm, sim


def _student(db, user: User, class_id: int) -> Class:
    cls = db.get(Class, class_id)
    if not cls:
        raise NotFound("No such class.")
    m = db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user.id))
    if not (m and m.status == "active"):
        raise NotAllowed("Only students in this class can ask about its notes.")
    return cls


def _checked_sentences(db, cls):
    """[(claim, week)] - the kept sentences of each week's latest finished class notes."""
    out = []
    for w in db.scalars(select(Week).where(Week.class_id == cls.id).order_by(Week.n)):
        done = db.scalar(select(Synthesis).where(Synthesis.week_id == w.id, Synthesis.status == "done")
                         .order_by(Synthesis.version.desc()))
        if not done:
            continue
        for c in db.scalars(select(SynthesisClaim).where(SynthesisClaim.synthesis_id == done.id,
                                                         SynthesisClaim.kept.is_(True)).order_by(SynthesisClaim.seq)):
            out.append((c, w))
    return out


def versions(db, claim: SynthesisClaim) -> list[list[dict]]:
    """The disagreement(s) a class-notes sentence belongs to (see synthesis.disagreement_groups)."""
    from .synthesis import disagreement_groups
    mine = set(db.scalars(select(Citation.unit_id).where(Citation.claim_id == claim.id)))
    return disagreement_groups(db, claim.synthesis_id, start=mine)


def _notes_block(units):
    out, last = [], None
    for i, u in units.items():
        if u["author"] != last:
            out.append(f"--- Week {u['author']} ---"); last = u["author"]
        out.append(f"[{i}] {u['text']}")
    return "\n".join(out)


WEEK_K = 30            # a question naming a week sees up to this many of that week's sentences
CONTEXT_TURNS = 3       # NoteGenie: how many earlier questions of the chat help read a follow-up


def _earlier_block(turns):
    if not turns:
        return ""
    lines = ["EARLIER CONVERSATION (for context only):"]
    for t in turns:
        lines.append(f"Student: {t['question']}")
        said = " ".join(s["text"] for s in t.get("answer") or []) or "(the notes didn't cover it)"
        lines.append(f"NoteGenie: {said}")
    return "\n".join(lines) + "\n\n"


def answer(db, cls, question: str, earlier: list | None = None) -> dict:
    """Retrieve, answer, check. Returns {"covered", "answer": [{"text", "weeks"}], "weeks", "disagreements"}.
    earlier: the chat's previous turns ({"question", "answer"}), so a follow-up like "why?" can be understood."""
    res = {"covered": False, "answer": [], "weeks": [], "disagreements": []}
    pool = _checked_sentences(db, cls)
    if not pool:
        res["no_notes"] = True
        return res
    llm, sim = _engines()
    probe = " ".join([t["question"] for t in (earlier or [])[-1:]] + [question])    # a follow-up searches with its lead-in
    row = sim([probe] + [c.text for c, _ in pool])[0][1:]
    top = [i for i in sorted(range(len(pool)), key=lambda i: -row[i])[:TOP_K] if row[i] >= MIN_SIM]
    # "what did we learn in week 2?" has no topic words to match on: bring in that week's notes directly (22 Oct)
    import re as _re
    asked = {int(n) for n in _re.findall(r"(?i)\b(?:week|topic|lecture)\s*(\d{1,2})\b", probe)}   # topic N: 4 Nov
    if asked:
        wk = [i for i in sorted(range(len(pool)), key=lambda i: -row[i]) if pool[i][1].n in asked][:WEEK_K]
        top = list(dict.fromkeys(wk + top))
    if not top:
        return res
    top.sort(key=lambda i: (pool[i][1].n, pool[i][0].seq))            # read in week order
    units = {n: {"text": pool[i][0].text, "author": pool[i][1].n} for n, i in enumerate(top, 1)}
    claim_of = {n: pool[i][0] for n, i in enumerate(top, 1)}
    d = llm.json_obj(ANSWER_PROMPT.format(notes=_notes_block(units), question=question,
                                          earlier=_earlier_block(earlier or [])), max_tokens=1500, effort="none")
    if not (isinstance(d, dict) and d.get("covered")):
        return res
    sents = []
    for s in d.get("answer") or []:
        if isinstance(s, dict) and str(s.get("text", "")).strip():
            ids = [int(x) for x in s.get("ids", []) if str(x).isdigit() and int(x) in units]
            sents.append({"text": str(s["text"]).strip(), "ids": ids})
    if not sents:
        return res
    verdicts = check([s["text"] for s in sents], units, llm, effort="low")
    used = set()
    for s, v in zip(sents, verdicts):
        if v["supported"] is True:                                    # unchecked (None) is not shown either
            ids = sorted(set(s["ids"]) | set(v["ids"]))
            used |= set(ids)
            res["answer"].append({"text": s["text"], "weeks": sorted({units[i]["author"] for i in ids})})
    if not res["answer"]:
        return res
    res["covered"] = True
    res["weeks"] = sorted({w for s in res["answer"] for w in s["weeks"]})
    shown = set()
    for i in sorted(used):
        c = claim_of[i]
        if not c.in_disagreement:
            continue
        for g in versions(db, c):
            key = tuple(v["text"] for v in g)
            if key not in shown:
                shown.add(key)
                res["disagreements"].append({"week": units[i]["author"], "versions": g})
    return res


def ask(db, user: User, class_id: int, question: str, chat_id: int | None = None) -> dict:
    cls = _student(db, user, class_id)
    chat = _chat(db, user, chat_id) if chat_id else None
    if chat and chat.class_id != cls.id:
        raise Invalid("That chat is about another class. Start a new chat.")
    q = (question or "").strip()
    if not q:
        raise Invalid("Type a question first.")
    if len(q) > MAX_LEN:
        raise Invalid(f"Keep the question under {MAX_LEN} characters.")
    since = now() - timedelta(hours=24)
    n = db.scalar(select(func.count()).select_from(AskLog).where(AskLog.user_id == user.id, AskLog.class_id == cls.id,
                                                                 AskLog.created_at >= since))
    if n >= DAILY_LIMIT:
        raise Invalid("You've asked a lot of questions today. The assistant will be back tomorrow.")
    earlier = [{"question": r.question, "answer": json.loads(r.answer or "{}").get("answer", [])}
               for r in db.scalars(select(AskLog).where(AskLog.chat_id == chat.id).order_by(AskLog.id.desc())
                                   .limit(CONTEXT_TURNS))][::-1] if chat else []
    try:
        res = answer(db, cls, q, earlier)
    except (Invalid, NotAllowed, NotFound):
        raise
    except Exception:
        logging.getLogger("notesynth.ask").exception("Ask failed")
        raise Invalid("The assistant couldn't answer just now. Try again in a moment.")
    if chat is None:
        chat = AskChat(user_id=user.id, class_id=cls.id, title=_title(q))
        db.add(chat); db.flush()
    log = AskLog(class_id=cls.id, user_id=user.id, question=q, answer=json.dumps(res), covered=res["covered"],
                 weeks=json.dumps(res["weeks"]), chat_id=chat.id,
                 disagreement_weeks=json.dumps(sorted({x["week"] for x in res["disagreements"]})))
    chat.updated_at = now()
    db.add(log); db.commit()
    return {"id": log.id, "question": q, "at": log.created_at.isoformat(), "chat_id": chat.id, **res}


def history(db, user: User, class_id: int) -> list[dict]:
    """The student's own recent questions and answers (nobody else can call this for them)."""
    cls = _student(db, user, class_id)
    rows = db.scalars(select(AskLog).where(AskLog.class_id == cls.id, AskLog.user_id == user.id)
                      .order_by(AskLog.id.desc()).limit(HISTORY))
    return [{"id": r.id, "question": r.question, "at": r.created_at.isoformat(), **json.loads(r.answer or "{}")}
            for r in rows]


# ------------------------------------------------------------------ NoteGenie chats (22 Oct)
TITLE_LEN = 48


def _title(q):
    q = " ".join(q.split())
    return q if len(q) <= TITLE_LEN else q[:TITLE_LEN].rsplit(" ", 1)[0] + "…"


def _chat(db, user, chat_id) -> AskChat:
    c = db.get(AskChat, chat_id)
    if not c or c.user_id != user.id:                      # someone else's chat looks exactly like a missing one
        raise NotFound("No such chat.")
    return c


def _adopt_old(db, user):
    """Questions asked before chats existed go into one "Earlier questions" chat per class."""
    old = list(db.scalars(select(AskLog).where(AskLog.user_id == user.id, AskLog.chat_id.is_(None)).order_by(AskLog.id)))
    if not old:
        return
    by_class = {}
    for r in old:
        by_class.setdefault(r.class_id, []).append(r)
    for cid, rows in by_class.items():
        chat = AskChat(user_id=user.id, class_id=cid, title="Earlier questions", created_at=rows[0].created_at,
                       updated_at=rows[-1].created_at)
        db.add(chat); db.flush()
        for r in rows:
            r.chat_id = chat.id
    db.commit()


def _ts(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def chats(db, user: User, limit: int | None = None) -> list[dict]:
    """The student's NoteGenie chats, most recent first (only classes they are still active in)."""
    _adopt_old(db, user)
    active = set(db.scalars(select(Membership.class_id).where(Membership.user_id == user.id,
                                                              Membership.status == "active")))
    rows = [c for c in db.scalars(select(AskChat).where(AskChat.user_id == user.id)) if c.class_id in active]
    rows.sort(key=lambda c: _ts(c.updated_at), reverse=True)
    out = []
    for c in rows[:limit] if limit else rows:
        cls = db.get(Class, c.class_id)
        n = db.scalar(select(func.count()).select_from(AskLog).where(AskLog.chat_id == c.id)) or 0
        out.append({"id": c.id, "title": c.title, "class_id": c.class_id, "class_code": cls.code if cls else "",
                    "class_name": cls.name if cls else "", "questions": n, "updated_at": c.updated_at.isoformat()})
    return out


def chat_view(db, user: User, chat_id: int) -> dict:
    c = _chat(db, user, chat_id)
    cls = _student(db, user, c.class_id)
    turns = [{"id": r.id, "question": r.question, "at": r.created_at.isoformat(), **json.loads(r.answer or "{}")}
             for r in db.scalars(select(AskLog).where(AskLog.chat_id == c.id).order_by(AskLog.id))]
    return {"id": c.id, "title": c.title, "class_id": cls.id, "class_code": cls.code, "class_name": cls.name,
            "turns": turns}


def rename(db, user: User, chat_id: int, title: str) -> dict:
    c = _chat(db, user, chat_id)
    t = " ".join((title or "").split())
    if not t:
        raise Invalid("Give the chat a name.")
    c.title = t[:120]
    db.commit()
    return {"id": c.id, "title": c.title}


def delete_chat(db, user: User, chat_id: int) -> None:
    """Deletes the chat and its questions and answers for good (they also leave the lecturer's topic counts)."""
    c = _chat(db, user, chat_id)
    db.query(AskLog).filter(AskLog.chat_id == c.id).delete(synchronize_session=False)
    db.delete(c)
    db.commit()

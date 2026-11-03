"""
Lecturer > Student questions > "Topics needing attention" (spec amendment 15 Oct, section 9).

The questions students put to the Ask assistant are grouped by topic (one DeepSeek call), and each
topic gets a short briefing: how many questions, from how many different students, the trend, whether
the class notes disagree on it, and two or three example questions REWORDED by the model.

Privacy:
  - A topic is shown only when at least FLOOR (3) different students asked about it.
  - The lecturer never sees an individual question as typed, who asked, or any chat. Examples that come
    back word for word the same as a student's question are dropped.
  - Wording reports what students asked; it never says students "didn't understand" (spec 1.1).

"Mark as retaught" takes a topic off the list; those questions are not grouped again.
The briefing is cached (topic_briefings) and rebuilt when the lecturer asks for an update.
"""
import json
import re
from datetime import timedelta

from sqlalchemy import select

from ..db import AskLog, Class, TopicBriefing, User, now
from . import Invalid, NotAllowed, NotFound

FLOOR = 3
MAX_QUESTIONS = 300
LLM = None              # tests put a stand-in here; default: the synthesis LLM

GROUP_PROMPT = """Students in the class "{class_name}" asked a study assistant these questions.

QUESTIONS:
{questions}

Group the questions by the topic they ask about. A topic is one specific concept (e.g. "TCP three-way handshake",
not "networking"). Every question goes in exactly one topic; a question unlike the others gets a topic of its own.

For every topic write:
- "label": the topic in 2 to 6 words.
- "summary": one sentence on what students asked about, starting "Students asked". Report what they asked;
  never say or suggest that students were confused, struggling or didn't understand.
- "examples": 2 or 3 example questions for this topic in plain, neutral wording. Merge similar questions,
  never copy a question word for word, and leave out names and anything personal.
- "ids": the numbers of the questions in this topic.

Reply with JSON only:
{{"topics": [{{"label": "...", "summary": "Students asked ...", "examples": ["...", "..."], "ids": [1, 4]}}]}}"""


def _llm():
    if LLM is not None:
        return LLM
    from . import synthesis
    return synthesis.engines()[0]


def _owned(db, actor: User, class_id: int) -> Class:
    cls = db.get(Class, class_id)
    if not cls:
        raise NotFound("No such class.")
    if actor.id != cls.owner_id:
        raise NotAllowed("Only the class's lecturer can see its topic briefing.")
    return cls


def _open_questions(db, cls):
    rows = list(db.scalars(select(AskLog).where(AskLog.class_id == cls.id, AskLog.retaught_at.is_(None))
                           .order_by(AskLog.id.desc()).limit(MAX_QUESTIONS)))
    return rows[::-1]


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def build(db, actor: User, class_id: int) -> dict:
    """Group the open questions into topics and store the briefing (one LLM call, or none if too few)."""
    cls = _owned(db, actor, class_id)
    qs = _open_questions(db, cls)
    topics, hidden = [], 0
    if len({q.user_id for q in qs}) >= FLOOR:
        listed = "\n".join(f"{n}. {q.question}" for n, q in enumerate(qs, 1))
        try:
            d = _llm().json_obj(GROUP_PROMPT.format(class_name=cls.name, questions=listed), max_tokens=4000, effort="low")
        except Exception:
            raise Invalid("Couldn't build the briefing just now. Try again in a moment.")
        taken, hidden = set(), 0
        originals = {_norm(q.question) for q in qs}
        for k, t in enumerate(d.get("topics", []) if isinstance(d, dict) else []):
            if not isinstance(t, dict):
                continue
            idx = [int(x) - 1 for x in t.get("ids", []) if str(x).isdigit() and 0 < int(x) <= len(qs)]
            idx = [i for i in dict.fromkeys(idx) if i not in taken]          # each question in one topic only
            taken |= set(idx)
            rows = [qs[i] for i in idx]
            if len({r.user_id for r in rows}) < FLOOR:                        # privacy floor
                hidden += 1 if rows else 0
                continue
            examples = [str(e).strip() for e in (t.get("examples") or []) if str(e).strip()]
            examples = [e for e in examples if _norm(e) not in originals][:3]
            topics.append({"key": f"t{k + 1}", "label": str(t.get("label") or "Untitled topic").strip()[:80],
                           "summary": str(t.get("summary") or "").strip()[:400], "examples": examples,
                           "ids": [r.id for r in rows]})
    b = db.get(TopicBriefing, cls.id) or TopicBriefing(class_id=cls.id)
    b.built_at, b.upto_id = now(), max((q.id for q in qs), default=0)
    b.topics = json.dumps({"topics": topics, "hidden": hidden})
    db.merge(b); db.commit()
    return view(db, actor, class_id, auto=False)


def _load(b):
    """Stored briefing: {"topics": [...], "hidden": n} (older rows were a bare list)."""
    d = json.loads(b.topics) if b else []
    return (d, 0) if isinstance(d, list) else (d.get("topics", []), d.get("hidden", 0))


def counts(db, cls) -> dict:
    """For class cards: topics in the cached briefing (never builds one), and questions asked this week."""
    b = db.get(TopicBriefing, cls.id)
    topics, _ = _load(b)
    live = 0
    for t in topics:
        users = {r.user_id for r in db.scalars(select(AskLog).where(AskLog.id.in_(t["ids"]), AskLog.retaught_at.is_(None)))}
        live += len(users) >= FLOOR
    since = now() - timedelta(days=7)
    asked = sum(1 for r in db.scalars(select(AskLog).where(AskLog.class_id == cls.id)) if _naive(r.created_at) >= _naive(since))
    return {"topics": live, "asked_week": asked}


def _trend(rows, t_now):
    week = timedelta(days=7)
    recent = sum(1 for r in rows if _naive(r.created_at) >= t_now - week)
    earlier = sum(1 for r in rows if t_now - 2 * week <= _naive(r.created_at) < t_now - week)
    if recent and not earlier:
        return "new this week" if all(_naive(r.created_at) >= t_now - week for r in rows) else "back this week"
    if recent > earlier:
        return "rising"
    if recent < earlier:
        return "falling"
    return "steady" if recent else "quiet this week"


def _naive(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def view(db, actor: User, class_id: int, auto: bool = True) -> dict:
    """The briefing as the lecturer sees it: counts, trend, notes-disagree flag, reworded examples.
    No question ids, no student ids, no question as a student typed it."""
    cls = _owned(db, actor, class_id)
    b = db.get(TopicBriefing, cls.id)
    open_qs = _open_questions(db, cls)
    if b is None and auto and len({q.user_id for q in open_qs}) >= FLOOR:
        return build(db, actor, class_id)
    stored, hidden = _load(b)
    out = {"floor": FLOOR, "built_at": b.built_at.isoformat() if b else None, "topics": [], "hidden": hidden,
           "new_since": sum(1 for q in open_qs if q.id > (b.upto_id if b else 0)),
           "asked_total": len(open_qs)}
    if not b:
        return out
    t_now = _naive(now())
    week = timedelta(days=7)
    for t in stored:
        rows = list(db.scalars(select(AskLog).where(AskLog.id.in_(t["ids"]), AskLog.retaught_at.is_(None))))
        if len({r.user_id for r in rows}) < FLOOR:
            continue
        out["topics"].append({
            "key": t["key"], "label": t["label"], "summary": t["summary"], "examples": t["examples"],
            "questions": len(rows), "students": len({r.user_id for r in rows}),
            "not_covered": sum(1 for r in rows if not r.covered),
            "trend": _trend(rows, t_now),
            "this_week": sum(1 for r in rows if _naive(r.created_at) >= t_now - week),
            "last_week": sum(1 for r in rows if t_now - 2 * week <= _naive(r.created_at) < t_now - week),
            "weeks": sorted({w for r in rows for w in json.loads(r.weeks or "[]")}),
            "disagreement_weeks": sorted({w for r in rows for w in json.loads(r.disagreement_weeks or "[]")}),
        })
    out["topics"].sort(key=lambda t: (-t["students"], -t["questions"]))
    return out


def retaught(db, actor: User, class_id: int, key: str) -> dict:
    cls = _owned(db, actor, class_id)
    b = db.get(TopicBriefing, cls.id)
    topics, hidden = _load(b)
    t = next((x for x in topics if x["key"] == key), None)
    if not t:
        raise NotFound("That topic is no longer in the briefing.")
    for r in db.scalars(select(AskLog).where(AskLog.id.in_(t["ids"]), AskLog.class_id == cls.id)):
        r.retaught_at = now()
    b.topics = json.dumps({"topics": [x for x in topics if x["key"] != key], "hidden": hidden})
    db.commit()
    return {"ok": True}

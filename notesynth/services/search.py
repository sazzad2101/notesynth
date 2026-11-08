"""
Search (R12, interface v5): one box across the class notes of your classes and your own notes.

  class notes - the KEPT sentences of each week's latest class notes (what everyone in the class can read)
  my notes    - your own pages (all of it, private lines included - only you see this) and your photos' text
  questions   - (21 Oct) your own anonymous questions and their answers, and the questions your lecturer answered
                for the whole class. Other students' questions that weren't answered for the class stay private,
                and a question hidden as possibly inappropriate is only found by the student who asked it.
Matching is plain keywords: every word you type must appear (any order, case ignored, word starts match,
so "gradient" finds "gradients"). Lecturers can't search: they never read notes.
"""
import re

from sqlalchemy import select

from ..db import Class, Membership, Note, Question, QuestionReply, Synthesis, SynthesisClaim, Upload, User, Week
from . import Invalid, NotAllowed

LIMIT = 60


def _terms(q):
    return [t for t in re.findall(r"[\w'-]+", (q or "").lower()) if len(t) >= 2][:8]


def _hit(text, terms):
    low = text.lower()
    score = 0
    for t in terms:
        found = len(re.findall(r"(?<!\w)" + re.escape(t), low))
        if not found:
            return 0
        score += found
    return score


def search(db, user: User, q: str, class_id: int | None = None, scope: str = "all") -> dict:
    if user.role == "lecturer":
        raise NotAllowed("Lecturers don't read notes, so there is nothing to search.")
    terms = _terms(q)
    if not terms:
        raise Invalid("Type at least one word to search for.")
    if scope not in ("all", "class", "mine", "questions"):
        raise Invalid("Search the class notes, your notes, questions, or everything.")
    ms = list(db.scalars(select(Membership).where(Membership.user_id == user.id,
                                                  Membership.status.in_(("active", "removed")))))
    classes = {m.class_id: (db.get(Class, m.class_id), m.status) for m in ms}
    if class_id is not None:
        classes = {k: v for k, v in classes.items() if k == class_id}
    out = []
    for cid, (cls, status) in classes.items():
        for w in db.scalars(select(Week).where(Week.class_id == cid).order_by(Week.n)):
            where = {"class_id": cid, "class_code": cls.code, "class_name": cls.name, "week_id": w.id, "week": w.n,
                     "week_title": w.title}
            if scope in ("all", "class") and status == "active":
                done = db.scalar(select(Synthesis).where(Synthesis.week_id == w.id, Synthesis.status == "done")
                                 .order_by(Synthesis.version.desc()))
                if done:
                    for c in db.scalars(select(SynthesisClaim).where(SynthesisClaim.synthesis_id == done.id,
                                                                     SynthesisClaim.kept.is_(True))):
                        s = _hit(c.text, terms)
                        if s:
                            out.append({**where, "kind": "class", "title": c.section or w.title, "text": c.text,
                                        "score": s})
            if scope in ("all", "mine"):
                n = db.scalar(select(Note).where(Note.week_id == w.id, Note.author_id == user.id))
                from .uploads import strip_photo_lines
                page = strip_photo_lines(n.raw_text) if n else ""
                texts = [(page, n.updated_at)] if page.strip() else []
                texts += [(u.text, u.created_at) for u in db.scalars(select(Upload).where(
                    Upload.week_id == w.id, Upload.author_id == user.id, Upload.text != ""))]
                for t, at in texts:
                    # one result per page: the page must contain every word; the snippet is its best lines
                    s = _hit(t, terms)
                    if not s:
                        continue
                    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
                    best = sorted(((sum(1 for x in terms if re.search(r"(?<!\w)" + re.escape(x), ln.lower())), i)
                                   for i, ln in enumerate(lines)), reverse=True)
                    keep = sorted(i for n_hit, i in best[:3] if n_hit)
                    snippet = " … ".join(lines[i] for i in keep)
                    if len(snippet) > 320:
                        snippet = snippet[:317].rsplit(" ", 1)[0] + " …"
                    out.append({**where, "kind": "mine", "title": w.title, "text": snippet, "at": at.isoformat(),
                                "score": s})
        if scope in ("all", "questions") and status == "active":
            out += _questions(db, user, cls, terms)
    out.sort(key=lambda r: (-r["score"], r["class_code"], r["week"] or 0))
    return {"terms": terms, "count": len(out), "classes": len({r["class_id"] for r in out}), "results": out[:LIMIT]}


def _questions(db, user, cls, terms):
    from .questions import _flagged
    out = []
    for q in db.scalars(select(Question).where(Question.class_id == cls.id).order_by(Question.created_at.desc())):
        own = q.asker_id == user.id
        scopes = ("private", "class") if own else ("class",)
        replies = [r.text for r in db.scalars(select(QuestionReply).where(QuestionReply.question_id == q.id,
                                                                         QuestionReply.scope.in_(scopes))
                                              .order_by(QuestionReply.created_at))]
        if not own and (q.status == "hidden" or not replies or _flagged(q)):
            continue                                   # someone else's question: only class answers, never hidden ones
        asked = q.original_text if own else q.shown_text
        s = _hit(asked + "\n" + "\n".join(replies), terms)
        if not s:
            continue
        answer = " … ".join(replies)
        if len(answer) > 320:
            answer = answer[:317].rsplit(" ", 1)[0] + " …"
        out.append({"class_id": cls.id, "class_code": cls.code, "class_name": cls.name, "week_id": None, "week": None,
                    "week_title": "", "kind": "question", "mine": own, "title": asked[:300], "text": answer,
                    "at": q.created_at.isoformat(), "score": s})
    return out

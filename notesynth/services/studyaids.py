"""
Study aids (R13, interface v5): Key points, Flashcards and Summary, for one week or all weeks of a class.

They are made FROM the already-checked class notes and ONLY from them - nothing from outside, however few
students wrote notes (22 Oct 2026: a class of one student gets study aids from that student's notes alone).
  Key points - DeepSeek reads every checked sentence of the class notes, picks what matters most for
               revision and merges repeats into short points, citing the sentences each point comes from.
               Every point is then checked against those sentences (the same DeepSeek check as the class
               notes) and dropped if they don't support it. (The API still returns how many students wrote each
               point; the screen doesn't show counts - Sazzad's 19 Oct decision for Study aids.)
               Points the class disagrees on are not merged: they are listed as they are, with both versions.
               If DeepSeek can't be reached, the checked sentences are shown as they are (no model needed).
  Flashcards - DeepSeek turns the checked sentences into question / answer cards; every answer is checked.
  Summary    - DeepSeek writes a short summary from the checked sentences; each sentence is checked.
Before 22 Oct, all three used only points at least 2 students wrote (consensus), so a class of one or two
students with different notes got almost nothing. Agreement is no longer required.
All three are cached against the exact sentences they came from, so they are paid for once per version of
the class notes. (Ask, the fourth tab, lives in services/ask.py.)
"""
import hashlib
import json

from sqlalchemy import select

from ..db import Class, Membership, StudyAid, Synthesis, SynthesisClaim, User, Week
from ..pipeline.check_llm import check
from . import Invalid, NotAllowed, NotFound

MAX_CARDS = 15
MAX_POINTS_PER_WEEK = 10
LLM = None          # tests put a stand-in here; default: the synthesis LLM

POINTS_PROMPT = """These are the checked lecture notes of one class (each line: [id] (Week n, k students) sentence).
Some weeks may come from just one student's notes - that is fine.

{points}

Pick the KEY POINTS a student needs for revision, for each week:
- Use ONLY what these sentences say. No outside knowledge, no explanations, no examples they don't contain.
- Merge sentences that say the same thing into one point; keep each point to one short sentence.
- Skip trivial or repeated detail. At most {max_points} points per week, most important first.
- How many students wrote a sentence is a hint, not a rule: a point one student wrote can still be key.
- "ids": the ids of the sentences each point comes from.

Reply with JSON only: {{"weeks": [{{"week": 1, "points": [{{"text": "...", "ids": [1, 2]}}]}}]}}"""

CARDS_PROMPT = """These are the main points from a class's checked lecture notes (each line: [id] (Week n) point).

{points}

Make revision flashcards from them: one card per point worth testing (skip trivial ones), at most {max_cards}.
- "q": a short, clear question that can be answered from that point alone.
- "a": the answer in one or two sentences, using ONLY what the point says. No outside knowledge, no extra detail.
- "id": the id of the point the card comes from.
Points marked [classmates disagree] state one side of a disagreement: don't make cards from them.

Reply with JSON only: {{"cards": [{{"id": 3, "q": "...", "a": "..."}}]}}"""

SUMMARY_PROMPT = """These are the main points from a class's checked lecture notes (each line: [id] (Week n) point).

{points}

Write a short revision summary using ONLY these points: for each week, 2 to 4 plain sentences in a natural order.
Do not add anything the points don't say. Where points are marked [classmates disagree], say that classmates'
notes differ on it, without saying which version is right. Give the ids of the points each sentence uses.

Reply with JSON only: {{"weeks": [{{"week": 1, "sentences": [{{"text": "...", "ids": [1, 2]}}]}}]}}"""


def _llm():
    if LLM is not None:
        return LLM
    from . import synthesis
    return synthesis.engines()[0]


def _student_class(db, user, class_id):
    cls = db.get(Class, class_id)
    if not cls:
        raise NotFound("No such class.")
    m = db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user.id))
    if not (m and m.status == "active"):
        raise NotAllowed("Only students in this class can use its study aids.")
    return cls


def class_points(db, cls, week: int | None = None) -> tuple[list, list]:
    """Every checked (kept) sentence of each week's latest class notes, in order: (points, weeks)."""
    points = []
    weeks = list(db.scalars(select(Week).where(Week.class_id == cls.id).order_by(Week.n)))
    for w in weeks:
        if week is not None and w.n != week:
            continue
        done = db.scalar(select(Synthesis).where(Synthesis.week_id == w.id, Synthesis.status == "done")
                         .order_by(Synthesis.version.desc()))
        if not done:
            continue
        for c in db.scalars(select(SynthesisClaim).where(SynthesisClaim.synthesis_id == done.id,
                                                         SynthesisClaim.kept.is_(True)).order_by(SynthesisClaim.seq)):
            points.append({"text": c.text, "students": c.contributors, "week": w.n, "week_title": w.title,
                           "disagreement": bool(c.in_disagreement), "section": c.section,
                           "class_students": done.n_contributors or 0})
    for i, p in enumerate(points, 1):
        p["id"] = i
    return points, weeks


def key_points(db, user: User, class_id: int, week: int | None = None) -> dict:
    cls = _student_class(db, user, class_id)
    source, weeks = class_points(db, cls, week)
    base = {"class_id": cls.id, "week": week, "weeks": [{"n": w.n, "title": w.title} for w in weeks]}
    if not source:
        return {**base, "points": [], "disputed": []}
    agreed = [p for p in source if not p["disagreement"]]
    disputed = [{k: p[k] for k in ("text", "students", "week", "week_title")} for p in source if p["disagreement"]]
    writers = {p["week"]: p["class_students"] for p in source}

    def make():
        if not agreed:
            return {"points": [], "model": False}
        llm = _llm()
        d = llm.json_obj(POINTS_PROMPT.format(points=_block_counts(agreed), max_points=MAX_POINTS_PER_WEEK),
                         max_tokens=4000, effort="none")
        by_id = {p["id"]: p for p in agreed}
        picked = []
        for wk in (d.get("weeks") or [] if isinstance(d, dict) else []):
            for x in (wk.get("points") or [] if isinstance(wk, dict) else []):
                t = str(x.get("text") or "").strip() if isinstance(x, dict) else ""
                ids = [int(i) for i in (x.get("ids") or []) if str(i).isdigit() and int(i) in by_id] if t else []
                if t and ids:
                    picked.append({"text": t, "ids": ids, "week": by_id[ids[0]]["week"]})
        if not picked:
            raise ValueError("no key points in the reply")
        verdicts = check([p["text"] for p in picked], _units(agreed), llm, effort="low")
        out = []
        for p, v in zip(picked, verdicts):
            if v["supported"] is True:
                src = [by_id[i] for i in p["ids"]]
                out.append({"text": p["text"], "week": p["week"], "students": max(s["students"] for s in src)})
        return {"points": out, "model": True, "dropped": sum(1 for v in verdicts if v["supported"] is not True)}

    try:
        made = _cached(db, cls, "points", source, make)
    except Invalid:                      # DeepSeek unreachable or unusable reply: the checked sentences as they are
        made = {"points": [{"text": p["text"], "week": p["week"], "students": p["students"]} for p in agreed],
                "model": False}
    titles = {p["week"]: p["week_title"] for p in source}
    pts = sorted(made["points"], key=lambda p: p["week"])          # stable: keeps the model's order within a week
    for i, p in enumerate(pts, 1):
        p.update(id=i, week_title=titles.get(p["week"], ""), disagreement=False,
                 show_count=writers.get(p["week"], 0) > 1)
    for p in disputed:
        p["show_count"] = True
    return {**base, "points": pts, "disputed": disputed, "condensed": made.get("model", False)}


def _block_counts(points):
    return "\n".join(f"[{p['id']}] (Week {p['week']}, {p['students']} student{'s' if p['students'] != 1 else ''}) "
                     f"{p['text']}" for p in points)


def _block(points):
    return "\n".join(f"[{p['id']}] (Week {p['week']}) {p['text']}" + (" [classmates disagree]" if p["disagreement"] else "")
                     for p in points)


def _cached(db, cls, kind, points, make):
    sig = hashlib.sha256(json.dumps([kind] + [[p["id"], p["text"], p["students"], p["disagreement"]]
                                              for p in points]).encode()).hexdigest()
    row = db.scalar(select(StudyAid).where(StudyAid.class_id == cls.id, StudyAid.kind == kind, StudyAid.signature == sig))
    if row:
        return json.loads(row.content)
    try:
        content = make()
    except Exception:
        raise Invalid("Couldn't make this just now. Try again in a moment.")
    db.add(StudyAid(class_id=cls.id, kind=kind, signature=sig, content=json.dumps(content)))
    db.commit()
    return content


def _units(points):
    return {p["id"]: {"text": p["text"], "author": p["week"]} for p in points}


def flashcards(db, user: User, class_id: int, week: int | None = None) -> dict:
    cls = _student_class(db, user, class_id)
    points, _ = class_points(db, cls, week)
    if not points:
        return {"cards": [], "no_points": True}

    def make():
        llm = _llm()
        d = llm.json_obj(CARDS_PROMPT.format(points=_block(points), max_cards=MAX_CARDS), max_tokens=3000, effort="none")
        by_id = {p["id"]: p for p in points}
        cards = []
        for c in (d.get("cards") or [] if isinstance(d, dict) else []):
            try:
                pid = int(c.get("id"))
            except (TypeError, ValueError):
                continue
            q, a = str(c.get("q") or "").strip(), str(c.get("a") or "").strip()
            if pid in by_id and q and a and not by_id[pid]["disagreement"]:
                cards.append({"q": q, "a": a, "id": pid, "week": by_id[pid]["week"], "students": by_id[pid]["students"],
                              "show_count": by_id[pid]["class_students"] > 1})
        cards = cards[:MAX_CARDS]
        verdicts = check([c["a"] for c in cards], _units(points), llm, effort="low") if cards else []
        return {"cards": [c for c, v in zip(cards, verdicts) if v["supported"] is True],
                "dropped": sum(1 for v in verdicts if v["supported"] is not True)}
    return _cached(db, cls, "cards", points, make)


def summary(db, user: User, class_id: int, week: int | None = None) -> dict:
    cls = _student_class(db, user, class_id)
    points, _ = class_points(db, cls, week)
    if not points:
        return {"weeks": [], "no_points": True}

    def make():
        llm = _llm()
        d = llm.json_obj(SUMMARY_PROMPT.format(points=_block(points)), max_tokens=3000, effort="none")
        sents = []
        for wk in (d.get("weeks") or [] if isinstance(d, dict) else []):
            for s in wk.get("sentences") or []:
                t = str(s.get("text") or "").strip() if isinstance(s, dict) else ""
                if t:
                    sents.append({"week": wk.get("week"), "text": t})
        verdicts = check([s["text"] for s in sents], _units(points), llm, effort="low") if sents else []
        out = {}
        for s, v in zip(sents, verdicts):
            if v["supported"] is True:
                out.setdefault(s["week"], []).append(s["text"])
        titles = {p["week"]: p["week_title"] for p in points}
        return {"weeks": [{"week": k, "title": titles.get(k, ""), "text": " ".join(v)}
                          for k, v in sorted(out.items(), key=lambda kv: (kv[0] is None, kv[0] or 0))],
                "dropped": sum(1 for v in verdicts if v["supported"] is not True)}
    return _cached(db, cls, "summary", points, make)

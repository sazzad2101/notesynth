"""
Download Centre (11 Nov 2026): one page in the sidebar; everything people can download is made here.

Students and class reps: pick classes, then what to include - My notes, Class notes, Live Q&A, Ask - and all
weeks/topics or chosen ones, and a format (PDF, Word, Markdown). ONE file comes back, class by class and week by
week. Their own "Don't share" lines appear only in their own notes, marked [private]. Photos and drawings are in it.
Lecturers: a class report - taking part, disagreements and the answers given, QoL, topics needing attention, live
sessions with their questions and typed answers, tasks - and the numbers as a spreadsheet (CSV). Class-wide figures
only: never a student's notes, name or per-student number (the same rule as the class dashboard).

Who may download what follows the screens exactly:
  - My notes: your own pages, in any class you are or were in (also after being removed - they're yours).
  - Class notes, Live Q&A, Ask: only classes you're an active member of (as on the class page).
  - The report: only the lecturer who owns the class.
The content goes through services/docrender.py, which makes the three formats from the same blocks.
"""
import csv
import io
import json
import re
from pathlib import Path

from sqlalchemy import select

from ..db import (Class, Figure, Membership, Note, Question, QuestionReply, Synthesis, SynthesisClaim, Task, Upload,
                  User, Week, WeekInstruction, now)
from . import Invalid, NotAllowed, NotFound
from . import docrender as R

FORMATS = {"pdf": ("PDF", "application/pdf", "pdf"),
           "docx": ("Word", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "docx"),
           "md": ("Markdown", "text/markdown", "md")}
PARTS = ("mine", "class", "live", "ask")
REPORT_PARTS = ("participation", "disagreements", "qol", "topics", "live", "tasks")
MAX_CLASSES = 12
IMG_SIDE = 1400


def _unit(cls) -> str:
    return "Topic" if (cls.unit_kind or "week") == "topic" else "Week"


def _wlabel(cls, w) -> str:
    return f"{_unit(cls)} {w.n}" + (f" - {w.title}" if w.title else "")


def _safe(name: str, keep: int = 70) -> str:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(name or "")).strip(" .")
    return re.sub(r"\s+", " ", name)[:keep] or "NoteSynth"


def _jpeg(path) -> bytes | None:
    """A picture made small enough for a document (long side IMG_SIDE px), as JPEG. None if it can't be read."""
    try:
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        im.thumbnail((IMG_SIDE, IMG_SIDE))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82)
        return buf.getvalue()
    except Exception:
        return None


def _membership(db, user, cls):
    return db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user.id))


# ------------------------------------------------------------------ what the page offers
def options(db, user: User) -> dict:
    """The classes (with their weeks/topics) this person can download from, and what they can include."""
    if user.role == "admin":
        return {"role": "admin", "classes": []}
    if user.role == "lecturer":
        rows = list(db.scalars(select(Class).where(Class.owner_id == user.id).order_by(Class.code)))
        return {"role": "lecturer", "formats": {k: v[0] for k, v in FORMATS.items()}, "parts": list(REPORT_PARTS),
                "classes": [_class_opt(db, c, "lecturer") for c in rows]}
    out = []
    for m in db.scalars(select(Membership).where(Membership.user_id == user.id,
                                                Membership.status.in_(("active", "removed")))):
        c = db.get(Class, m.class_id)
        if c:
            out.append(_class_opt(db, c, m.status))
    out.sort(key=lambda r: r["code"])
    return {"role": "student", "formats": {k: v[0] for k, v in FORMATS.items()}, "parts": list(PARTS), "classes": out}


def _class_opt(db, c, status):
    weeks = list(db.scalars(select(Week).where(Week.class_id == c.id).order_by(Week.n)))
    return {"id": c.id, "code": c.code, "name": c.name, "unit": _unit(c), "status": status,
            "ended": c.status != "active", "weeks": [{"n": w.n, "label": _wlabel(c, w)} for w in weeks]}


# ------------------------------------------------------------------ students: notes
def _note_blocks(db, user, cls, w) -> list:
    """My page for one week: text (with my private parts marked), photos where they sit and the text read from them."""
    from .dataexport import _private_marked
    from .uploads import PHOTO_LINE
    n = db.scalar(select(Note).where(Note.week_id == w.id, Note.author_id == user.id))
    if not n or not (n.raw_text or "").strip():
        return [("meta", "No notes on this page.")]
    photos = {u.id: u for u in db.scalars(select(Upload).where(Upload.week_id == w.id, Upload.author_id == user.id))}
    out, in_private = [], False
    for line in _private_marked(n).split("\n"):
        m = PHOTO_LINE.fullmatch(line.strip())
        if m:
            u = photos.get(int(m.group(1)))
            data = _jpeg(u.path) if u and u.kind == "image" else None
            if data:
                out.append(("img", data, "A photo on my page"))
                if (u.text or "").strip():
                    out.append(("meta", "Text read from this photo: " + " · ".join(
                        x.strip() for x in u.text.splitlines() if x.strip())))
            continue
        t = line.strip()
        if not t:
            continue
        # "Don't share" parts are wrapped in [private] ... [/private] and can run over several lines
        segs, pos, priv = [], 0, in_private
        for mk in re.finditer(r"\s?\[/?private\]\s?", t):
            if mk.start() > pos:
                segs.append((priv, t[pos:mk.start()]))
            priv = "/" not in mk.group(0)
            pos = mk.end()
        if pos < len(t):
            segs.append((priv, t[pos:]))
        in_private = priv
        segs = [(pv, x) for pv, x in segs if x.strip()]
        if not segs:
            continue
        if all(pv for pv, _ in segs):
            out.append(("private", " ".join(x.strip() for _, x in segs)))
            continue
        clean = "".join(f" *[private: {x.strip()}]* " if pv else x for pv, x in segs).strip()
        h = re.match(r"#{1,6}\s+(.*)", clean)
        li = re.match(r"[-*+•]\s+(.*)", clean)
        if h:
            out.append(("p", f"**{h.group(1)}**"))
        elif li:
            out.append(("li", li.group(1)))
        else:
            out.append(("p", clean))
    return out or [("meta", "No notes on this page.")]


def _class_note_blocks(db, user, cls, w) -> list:
    """The week's class notes as this student sees them: no names, counts only, drawings after their point."""
    from .figures import view as figure_view
    from .synthesis import disagreement_groups
    s = db.scalar(select(Synthesis).where(Synthesis.week_id == w.id, Synthesis.status == "done")
                  .order_by(Synthesis.version.desc()))
    if not s:
        return [("meta", "No class notes yet.")]
    figs, others = figure_view(db, user, s)
    out = [("meta", f"Combined from {s.n_contributors} classmates' notes · version {s.version}")]
    sec = None

    def fig_blocks(g):
        f = db.get(Figure, g["id"])
        data = _jpeg(f.path) if f else None
        if not data:
            return []
        extra = f" (drawn by {g['drawn_by']} students)" if g.get("drawn_by", 1) > 1 else ""
        return [("img", data, f"{g['caption']}{extra}")]
    for c in db.scalars(select(SynthesisClaim).where(SynthesisClaim.synthesis_id == s.id, SynthesisClaim.kept.is_(True))
                        .order_by(SynthesisClaim.seq)):
        if c.section and c.section != sec:
            sec = c.section
            out.append(("p", f"**{sec}**"))
        mark = " *(classmates disagree here)*" if c.in_disagreement else (" *(one student)*" if c.contributors == 1 else "")
        out.append(("li", f"{c.text}{mark}"))
        for g in figs.get(c.id, []):
            out += fig_blocks(g)
    for g in others:
        out += fig_blocks(g)
    for grp in disagreement_groups(db, s.id):
        out.append(("dis", [(v["text"], v["students"]) for v in grp]))
    return out


def _session_blocks(sess, show_week=False) -> list:
    from datetime import datetime
    when = datetime.fromisoformat(sess["started_at"]).strftime("%A %-d %B %Y · %H:%M")
    head = when + (f" · {sess['week']['label']}" if show_week and sess.get("week") else "")
    bits = [f"{sess['n_questions']} question{'s' if sess['n_questions'] != 1 else ''}"]
    if sess["n_in_class"]:
        bits.append(f"{sess['n_in_class']} answered in class")
    if sess["n_typed"]:
        bits.append(f"{sess['n_typed']} typed answer{'s' if sess['n_typed'] != 1 else ''}"
                    + (f" ({sess['n_important']} important)" if sess.get("n_important") else ""))
    for p in sess["pulses"]:
        bits.append(f"pulse check \"{p['prompt']}\": {p['got']} got it, {p['lost']} lost")
    out = [("p", f"**{head}**"), ("meta", " · ".join(bits))]
    for q in sess["questions"]:
        tail = " - *answered in class*" if q["answered_in_class"] else ("" if q["answer"] else " - *not answered*")
        if q["got"] or q["issue"]:
            tail += f" ({q['got']} got it, {q['issue']} still unsure)"
        out.append(("p", f"**Q ({q['me_too']} me too):** {q['text']}{tail}"))
        if q["answer"]:
            out.append(("answer", q["answer"], q.get("important", False)))
    return out


def _ask_blocks(db, user, cls) -> list:
    from .questions import student_view
    v = student_view(db, user, cls.id)
    out = []
    if v["mine"]:
        out.append(("p", "**My questions to the lecturer** (sent anonymously)"))
        for q in reversed(v["mine"]):
            status = {"answered": "answered", "removed": "removed", "waiting": "waiting for an answer"}[q["status"]]
            out.append(("p", f"**Q:** {q['shown_text'] or q['original']} - *{status}*"))
            for r in q["replies"]:
                out.append(("answer", r["text"]))
    if v["class_answers"]:
        out.append(("p", "**Answered for the whole class**"))
        for q in reversed(v["class_answers"]):
            if q.get("flagged"):
                continue
            out.append(("p", f"**Q:** {q['question']}"))
            for r in q["answers"]:
                out.append(("answer", r["text"]))
    return out or [("meta", "No questions yet.")]


def notes_file(db, user: User, class_ids: list[int], parts: list[str], weeks: list[int] | None,
               fmt: str) -> tuple[bytes, str, str]:
    """-> (file bytes, file name, media type). weeks: week/topic numbers, or None for all of them."""
    if user.role not in ("student",):
        raise NotAllowed("Lecturers download a class report instead.")
    parts = [p for p in PARTS if p in (parts or [])]
    if not parts:
        raise Invalid("Choose what to include.")
    if fmt not in FORMATS:
        raise Invalid("Choose PDF, Word or Markdown.")
    if not class_ids:
        raise Invalid("Choose at least one class.")
    if len(class_ids) > MAX_CLASSES:
        raise Invalid(f"Choose at most {MAX_CLASSES} classes at a time.")
    from .live import past_sessions
    blocks, names = [], []
    for cid in class_ids:
        cls = db.get(Class, int(cid))
        m = _membership(db, user, cls) if cls else None
        if not cls or not m or m.status not in ("active", "removed"):
            raise NotFound("No such class.")
        active = m.status == "active"
        names.append(cls.name)
        blocks.append(("h1", f"{cls.name} ({cls.code})"))
        if not active:
            blocks.append(("meta", "You're no longer in this class, so only your own notes are included."))
        all_weeks = list(db.scalars(select(Week).where(Week.class_id == cls.id).order_by(Week.n)))
        chosen = [w for w in all_weeks if weeks is None or w.n in weeks]
        sessions = past_sessions(db, user, cls.id, week_ids=[w.id for w in chosen], all_weeks=weeks is None) \
            if "live" in parts and active else []
        for w in chosen:
            wb = []
            if "mine" in parts:
                wb += [("h3", "My notes")] + _note_blocks(db, user, cls, w)
            if "class" in parts and active:
                wb += [("h3", "Class notes")] + _class_note_blocks(db, user, cls, w)
            here = [s for s in sessions if s["week"] and s["week"]["week_id"] == w.id]
            if here:
                wb.append(("h3", "Live Q&A"))
                for s in here:
                    wb += _session_blocks(s)
            blocks += [("h2", _wlabel(cls, w))] + wb
        loose = [s for s in sessions if not s["week"]]
        if loose:
            blocks.append(("h2", "Live Q&A - sessions with no week or topic"))
            for s in loose:
                blocks += _session_blocks(s)
        if "ask" in parts and active:
            blocks += [("h2", "Ask")] + _ask_blocks(db, user, cls)
    what = {"mine": "my notes", "class": "class notes", "live": "Live Q&A", "ask": "Ask"}
    span = "all weeks" if weeks is None else _span(weeks)
    title_names = names[0] if len(names) == 1 else f"{len(names)} classes"
    sub = (f"{user.display_name} · {', '.join(names)} · {', '.join(what[p] for p in parts)} · {span} · "
           f"downloaded {now().strftime('%-d %B %Y')}")
    blocks.insert(0, ("title", "My NoteSynth notes", sub))
    base = _safe(f"NoteSynth notes - {title_names} - {span}")
    return _render(blocks, fmt, base, f"NoteSynth · {title_names}")


def _span(ns: list[int]) -> str:
    ns = sorted(set(int(n) for n in ns))
    if not ns:
        return "no weeks"
    if ns == list(range(ns[0], ns[-1] + 1)):
        return f"weeks {ns[0]}-{ns[-1]}" if len(ns) > 1 else f"week {ns[0]}"
    return "weeks " + ", ".join(map(str, ns))


def _render(blocks, fmt, base, footer):
    if fmt == "pdf":
        return R.pdf(blocks, footer), f"{base}.pdf", FORMATS["pdf"][1]
    if fmt == "docx":
        return R.word(blocks), f"{base}.docx", FORMATS["docx"][1]
    data, name = R.markdown(blocks, base)
    return data, name, ("application/zip" if name.endswith(".zip") else "text/markdown; charset=utf-8")


# ------------------------------------------------------------------ lecturers: the class report
def _owned(db, user, class_id) -> Class:
    cls = db.get(Class, int(class_id))
    if not cls:
        raise NotFound("No such class.")
    if user.role != "lecturer" or cls.owner_id != user.id:
        raise NotAllowed("Only the class's lecturer can download its report.")
    return cls


def report_file(db, user: User, class_id: int, parts: list[str], weeks: list[int] | None,
                fmt: str) -> tuple[bytes, str, str]:
    from .dashboard import overview
    from .live import past_sessions
    from .qol import lecturer_view as qol_view
    from .topics import view as topics_view
    cls = _owned(db, user, class_id)
    parts = [p for p in REPORT_PARTS if p in (parts or [])]
    if not parts:
        raise Invalid("Choose what to include.")
    if fmt not in FORMATS:
        raise Invalid("Choose PDF, Word or Markdown.")
    ov = overview(db, user, cls.id)
    rows = [r for r in ov["weeks"] if weeks is None or r["week"] in weeks]
    unit = _unit(cls)
    span = "all weeks" if weeks is None else _span(weeks)
    b = [("title", f"Class report - {cls.name}",
          f"{cls.code} · {user.display_name} · {ov['students']} students · {span} · made {now().strftime('%-d %B %Y')}"),
         ("meta", "Class-wide figures only. No student's notes, names or per-student numbers are in this report.")]
    if "participation" in parts:
        b += [("h1", "Taking part"),
              ("p", f"On average **{ov['average_participation']}%** of students wrote notes each {unit.lower()}; "
                    f"latest **{ov['latest_participation']}%** ({ov['trend']})."
                    + (f" Captured least: **{unit} {ov['least_captured']['week']}** "
                       f"({ov['least_captured']['participation']}%)." if ov.get("least_captured") else "")),
              ("table", [unit, "Title", "Wrote notes", "Taking part", "Points in class notes", "Only one student",
                         "Withheld by the check", "Disagreements"],
               [(r["week"], r["title"] or "", r["writers"], f"{r['participation']}%", r["points"], r["only_one"],
                 r["withheld"], len(r["disagreements"])) for r in rows])]
        check = [r for r in rows if r["writers"] and (r["participation"] < 70 or r["only_one"] >= 5)]
        if check:
            b.append(("h2", f"{unit}s worth checking"))
            for r in check:
                b.append(("li", f"**{unit} {r['week']}** - {r['writers']} of {ov['students']} students wrote notes; "
                                f"{r['only_one']} points came from one student only."))
    if "disagreements" in parts:
        b.append(("h1", "Where the class disagrees"))
        any_dis = False
        for r in rows:
            if not r["disagreements"]:
                continue
            any_dis = True
            b.append(("h3", f"{unit} {r['week']}" + (f" - {r['title']}" if r["title"] else "")))
            for g, info in zip(r["disagreements"], r.get("disagreement_info", [])):
                b.append(("dis", [(v["text"], v["students"]) for v in g]))
                if info["answers"]:
                    for a in info["answers"]:
                        b.append(("answer", a["text"] if isinstance(a, dict) else str(a)))
                else:
                    b.append(("meta", "Not answered yet."))
        if not any_dis:
            b.append(("meta", "No disagreements in the class notes."))
    if "qol" in parts:
        q = qol_view(db, user, cls.id)
        trows = [(wk["week"], t["text"], t["got"], t["issue"]) for wk in q["weeks"] if weeks is None or wk["week"] in weeks
                 for t in wk["topics"]]
        b.append(("h1", "QoL check-ins"))
        b.append(("table", [unit, "Sub-topic", "Got it", "Still have issues"], trows) if trows
                 else ("meta", "No QoL sub-topics yet."))
    if "topics" in parts:
        t = topics_view(db, user, cls.id, auto=False)
        b.append(("h1", "Topics needing attention"))
        if t["topics"]:
            for x in t["topics"]:
                ex = f" Example: *{x['examples'][0]}*" if x.get("examples") else ""
                b.append(("li", f"**{x['label']}** - {x['students']} students, {x['questions']} questions "
                                f"({x['trend']}).{ex}"))
        else:
            b.append(("meta", f"No topics yet (a topic appears once at least {t['floor']} students ask about it)."))
    if "live" in parts:
        sessions = past_sessions(db, user, cls.id, week_ids=[w.id for w in db.scalars(
            select(Week).where(Week.class_id == cls.id)) if weeks is None or w.n in weeks], all_weeks=weeks is None)
        b.append(("h1", "Live sessions"))
        if not sessions:
            b.append(("meta", "No saved live sessions."))
        for s in sessions:
            b += _session_blocks(s, show_week=True)
    if "tasks" in parts:
        b.append(("h1", "Tasks and instructions"))
        n0 = len(b)
        for w in db.scalars(select(Week).where(Week.class_id == cls.id).order_by(Week.n)):
            if weeks is not None and w.n not in weeks:
                continue
            wi = db.get(WeekInstruction, w.id)
            ts = list(db.scalars(select(Task).where(Task.week_id == w.id).order_by(Task.id)))
            if not ((wi and wi.text) or ts):
                continue
            b.append(("h3", _wlabel(cls, w)))
            if wi and wi.text:
                b.append(("p", f"**Instructions:** {wi.text}"))
            for t in ts:
                due = f", due {t.due_on.strftime('%-d %b %Y')}" if t.due_on else ""
                b.append(("li", f"**{t.title}** ({t.kind.replace('_', ' ')}{due})" + (f": {t.details}" if t.details else "")))
        if len(b) == n0:
            b.append(("meta", "Nothing posted."))
    base = _safe(f"Class report - {cls.name} - {now().strftime('%-d %b %Y')}")
    return _render(b, fmt, base, f"NoteSynth · class report · {cls.name}")


def report_csv(db, user: User, class_id: int) -> tuple[bytes, str, str]:
    """The numbers, one row per week/topic (opens in Excel or Numbers)."""
    from .dashboard import overview
    cls = _owned(db, user, class_id)
    ov = overview(db, user, cls.id)
    unit = _unit(cls)
    buf = io.StringIO()
    wr = csv.writer(buf)
    wr.writerow([unit, "Title", "Students who wrote notes", "Class size", "Taking part (%)", "Points in class notes",
                 "Points only one student wrote", "Withheld by the check", "Disagreements"])
    for r in ov["weeks"]:
        wr.writerow([r["week"], r["title"] or "", r["writers"], ov["students"], r["participation"], r["points"],
                     r["only_one"], r["withheld"], len(r["disagreements"])])
    return ("﻿" + buf.getvalue()).encode("utf-8"), _safe(f"Class report - {cls.name} - numbers") + ".csv", \
        "text/csv; charset=utf-8"

"""
Download my data (10 Nov 2026) - Profile & security -> Download my data.

A copy of everything in the account, as one ZIP. For safety it is NEVER downloaded from the app itself (Sazzad's
rule): pressing "Request my data" only starts it; the app then shows the status ("Preparing..." / "Download link sent
to your email"). The link goes to the account's email address, so someone who has only stolen a sign-in can't take
the data. The link works for 7 days and for 3 downloads; then the ZIP is deleted.
The link opens a small page with a Download button - email security scanners (Microsoft Safe Links at many
universities) open links in emails to check them, and must not use up a download.

What's in it (all readable without NoteSynth):
  Open me.html          everything in one page, with pictures - opens in any browser
  My notes/             one Markdown file per class and week; photos where they sit, with the text read from them;
                        lines kept private ("Don't share") are marked [private]
  Photos/               the photos, as uploaded            My files/   PDFs and Word files, as uploaded
  Personal notes/       the Personal notes app             NoteGenie chats/, My questions/ (with the answers)
  Class notes/          the combined class notes of each class, as the student sees them (no names), with drawings
  Teaching/             lecturers: tasks, weekly instructions, QoL topics and the answers they gave (never students' notes)
  Account/              profile, settings, signed-in devices and sign-in history (JSON)
"""
import hashlib
import html
import io
import json
import re
import secrets
import sys
import threading
import uuid
import zipfile
from datetime import timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select

from .. import config
from ..db import (AskChat, AskLog, Class, DataExport, Figure, Institution, Membership, Note, PersonalNote, QolTopic,
                  Question, QuestionReply, SessionLocal, Synthesis, SynthesisClaim, Task, Upload, User, UserPrefs, Week,
                  WeekInstruction, now)
from . import Invalid, NotFound

VALID = timedelta(days=7)
MAX_DOWNLOADS = 3
PER_DAY = 3
UPLOAD_DIR = config.UPLOAD_DIR
IN_BACKGROUND = True        # tests build it straight away


def _hash(token: str) -> str:
    return hashlib.sha256(f"export:{token}".encode()).hexdigest()


def _naive(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def _iso(dt):
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat() if dt else None


# ------------------------------------------------------------------ asking and status
def _latest(db, user):
    return db.scalar(select(DataExport).where(DataExport.user_id == user.id).order_by(DataExport.id.desc()))


def _expire(db, e):
    if e and e.status == "sent" and (_naive(e.expires_at) <= _naive(now()) or e.downloads >= MAX_DOWNLOADS):
        _drop_file(e)
        e.status = "expired"
        db.commit()


def status(db, user: User) -> dict:
    e = _latest(db, user)
    _expire(db, e)
    if not e:
        return {"status": "none"}
    return {"status": e.status, "requested_at": _iso(e.created_at), "sent_at": _iso(e.sent_at),
            "expires_at": _iso(e.expires_at), "downloads": e.downloads, "max_downloads": MAX_DOWNLOADS,
            "size": e.size, "email": user.email,
            "error": "Something went wrong while preparing it. Please ask again." if e.status == "failed" else ""}


def request(db, user: User, ctx: dict | None = None) -> dict:
    """Start preparing a new copy. A link sent earlier stops working (only the newest copy is kept)."""
    since = now() - timedelta(days=1)
    if db.scalar(select(func.count()).select_from(DataExport).where(DataExport.user_id == user.id,
                                                                      DataExport.created_at >= since)) >= PER_DAY:
        raise Invalid("You've asked for your data a few times today already. Please try again tomorrow.")
    cur = _latest(db, user)
    if cur and cur.status == "processing" and _naive(cur.created_at) > _naive(now()) - timedelta(minutes=30):
        return status(db, user)
    for old in db.scalars(select(DataExport).where(DataExport.user_id == user.id, DataExport.status.in_(("sent", "processing")))):
        _drop_file(old)
        old.status = "expired"
    e = DataExport(user_id=user.id, status="processing")
    db.add(e)
    db.commit()
    if IN_BACKGROUND:
        threading.Thread(target=_build_job, args=(e.id, ctx), daemon=True).start()
    else:
        _build_job(e.id, ctx)
        db.expire_all()                                    # it was built in its own session
    return status(db, user)


def _build_job(export_id: int, ctx=None):
    s = SessionLocal()
    try:
        e = s.get(DataExport, export_id)
        u = s.get(User, e.user_id) if e else None
        if not e or not u:
            return
        try:
            data = build_zip(s, u)
            folder = UPLOAD_DIR / "exports"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{uuid.uuid4().hex}.zip"
            path.write_bytes(data)
            token = secrets.token_urlsafe(32)
            e.path, e.size, e.token_hash = str(path), len(data), _hash(token)
            e.status, e.sent_at, e.expires_at = "sent", now(), now() + VALID
            s.commit()
            _email(u, token, e, ctx)
        except Exception as ex:
            s.rollback()
            e = s.get(DataExport, export_id)
            e.status, e.error = "failed", f"{type(ex).__name__}: {ex}"[:1000]
            s.commit()
            print(f"NoteSynth: data export {export_id} failed: {e.error}", file=sys.stderr)
    finally:
        s.close()


def _email(u: User, token: str, e: DataExport, ctx):
    from .accountmail import _deliver
    from .requestinfo import utc_stamp
    link = f"{config.PUBLIC_API_URL}/export/{token}"
    exp = e.expires_at if e.expires_at.tzinfo else e.expires_at.replace(tzinfo=timezone.utc)
    _deliver(u.email, "Your NoteSynth data is ready to download",
             f"Hi {u.display_name},\n\nThe copy of your NoteSynth data you asked for is ready ({_mb(e.size)}). It has "
             "your notes, photos and files, personal notes, NoteGenie chats, questions, your classes' notes and your "
             f"account details.\n\nThe link works until {utc_stamp(exp)} and for {MAX_DOWNLOADS} downloads. Keep it to "
             "yourself - anyone with the link can download your data.\n\nIf you didn't ask for this, don't open the "
             "link: sign in, check Profile & security -> Devices, and change your password.",
             button="Open my download", link=link, ctx=ctx)


def _mb(n):
    return f"{n / (1024 * 1024):.1f} MB" if n >= 100 * 1024 else f"{max(1, n // 1024)} KB"


# ------------------------------------------------------------------ the emailed link
def by_token(db, token: str) -> DataExport:
    e = db.scalar(select(DataExport).where(DataExport.token_hash == _hash(token or ""))) if token else None
    if not e:
        raise NotFound("This download link isn't valid. Ask for your data again in Profile & security.")
    _expire(db, e)
    return e


def link_info(db, token: str) -> dict:
    e = by_token(db, token)
    return {"ok": e.status == "sent", "size": _mb(e.size), "downloads_left": max(0, MAX_DOWNLOADS - e.downloads),
            "expires_at": _iso(e.expires_at), "status": e.status}


def take(db, token: str) -> tuple[bytes, str]:
    """One download: the ZIP and its file name. Counted; the third one is the last."""
    e = by_token(db, token)
    if e.status != "sent":
        raise Invalid("This link has been used 3 times or is more than 7 days old. Ask for your data again in "
                      "Profile & security.")
    data = Path(e.path).read_bytes()
    e.downloads += 1
    db.commit()
    _expire(db, e)
    stamp = (e.sent_at or now()).strftime("%Y-%m-%d")
    return data, f"NoteSynth data {stamp}.zip"


def _drop_file(e):
    if e.path:
        try:
            Path(e.path).unlink(missing_ok=True)
        except OSError:
            pass
        e.path = ""


def cleanup(db) -> int:
    """Expired links: their ZIPs are deleted (run with the other regular checks)."""
    n = 0
    for e in list(db.scalars(select(DataExport).where(DataExport.status == "sent"))):
        before = e.status
        _expire(db, e)
        n += e.status != before
    for e in list(db.scalars(select(DataExport).where(DataExport.status == "processing",
                                                      DataExport.created_at < now() - timedelta(hours=2)))):
        e.status, e.error = "failed", "Stopped (the server restarted while preparing it)."
        n += 1
    db.commit()
    return n


def forget_user(db, user_id: int):
    """Account deleted: its copies go too."""
    for e in db.scalars(select(DataExport).where(DataExport.user_id == user_id)):
        _drop_file(e)


# ------------------------------------------------------------------ building the ZIP
def _safe(name: str, keep: int = 80) -> str:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(name or "")).strip(" .")
    return re.sub(r"\s+", " ", name)[:keep] or "untitled"


def _class_folder(cls: Class) -> str:
    return _safe(f"{cls.code} {cls.name}")


def _unit(cls, w) -> str:
    word = "Topic" if (cls.unit_kind or "week") == "topic" else "Week"
    return f"{word} {w.n}" + (f" - {w.title}" if w.title else "")


def _private_marked(note: Note) -> str:
    """The page with its 'Don't share' parts marked [private] ... [/private]."""
    t = note.raw_text or ""
    ranges = sorted(json.loads(note.excluded or "[]"))
    out, pos = [], 0
    for a, b in ranges:
        a, b = max(a, pos), min(b, len(t))
        if a >= b:
            continue
        out += [t[pos:a], "[private] ", t[a:b], " [/private]"]
        pos = b
    out.append(t[pos:])
    return "".join(out)


class _Book:
    """Collects the files for the ZIP and the same content for 'Open me.html'."""

    def __init__(self):
        self.files, self.html = {}, []

    def add(self, path, data):
        if isinstance(data, str):
            data = data.encode("utf-8")
        base, n = path, 2
        while path in self.files:
            stem, dot, ext = base.rpartition(".")
            path = f"{stem} ({n}).{ext}" if dot else f"{base} ({n})"
            n += 1
        self.files[path] = data
        return path

    def section(self, title, body_html, level=2):
        self.html.append(f"<h{level}>{html.escape(title)}</h{level}>{body_html}")


def _md_html(md: str) -> str:
    """Just enough Markdown for notes: headings, lists, bold, italic, images (relative to the ZIP's top)."""
    out, in_list = [], False
    for line in (md or "").split("\n"):
        img = re.fullmatch(r"!\[(.*?)\]\((.*?)\)", line.strip())
        if img:
            src = re.sub(r"^(\.\./)+", "", img.group(2))
            out.append(f"<p><img src=\"{html.escape(src, quote=True)}\" alt=\"{html.escape(img.group(1), quote=True)}\"></p>")
            continue
        t = html.escape(line)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        t = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<i>\1</i>", t)
        t = t.replace("[private]", "<span class='pv'>").replace("[/private]", "</span>")
        m = re.match(r"(#{1,6})\s+(.*)", t)
        li = re.match(r"\s*[-*+]\s+(.*)", t)
        if li and not m:
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{li.group(1)}</li>")
            continue
        if in_list:
            out.append("</ul>"); in_list = False
        if m:
            lv = min(6, len(m.group(1)) + 2)
            out.append(f"<h{lv}>{m.group(2)}</h{lv}>")
        elif t.strip():
            out.append(f"<p>{t}</p>")
    if in_list:
        out.append("</ul>")
    return "".join(out)


def build_zip(db, user: User) -> bytes:
    from .uploads import PHOTO_LINE
    bk = _Book()
    inst = db.get(Institution, user.institution_id)

    # ---- my notebook pages, with photos where they sit
    notes = list(db.scalars(select(Note).where(Note.author_id == user.id)))
    by_class = {}
    for n in notes:
        w = db.get(Week, n.week_id)
        c = db.get(Class, w.class_id) if w else None
        if c:
            by_class.setdefault(c.id, (c, []))[1].append((w, n))
    note_html, seen_files = [], set()
    for cid, (c, rows) in sorted(by_class.items(), key=lambda x: x[1][0].name):
        part = []
        for w, n in sorted(rows, key=lambda r: r[0].n):
            text = _private_marked(n)
            photos = {u.id: u for u in db.scalars(select(Upload).where(Upload.week_id == w.id,
                                                                       Upload.author_id == user.id))}

            def photo(m):
                u = photos.get(int(m.group(1)))
                if not u:
                    return ""
                try:
                    data = Path(u.path).read_bytes()
                except OSError:
                    return "(a photo that is no longer on the server)"
                ext = Path(u.path).suffix.lower() or ".jpg"
                name = bk.add(f"Photos/{_class_folder(c)} - {_safe(_unit(c, w), 40)} - photo {u.id}{ext}", data)
                read = (u.text or "").strip()
                return f"![photo]({'../../' + name})" + (f"\n*Text read from this photo:*\n{read}" if read else "")
            md = PHOTO_LINE.sub(photo, text)
            fn = bk.add(f"My notes/{_class_folder(c)}/{_safe(_unit(c, w))}.md", f"# {c.name} - {_unit(c, w)}\n\n{md}\n")
            part.append(f"<h3>{html.escape(_unit(c, w))}</h3>{_md_html(md)}")
            for u in photos.values():                    # PDFs and Word files, as uploaded (once per file)
                if u.kind in ("pdf", "docx") and u.path not in seen_files:
                    seen_files.add(u.path)
                    try:
                        bk.add(f"My files/{_class_folder(c)}/{_safe(Path(u.filename).stem)}.{u.kind}",
                               Path(u.path).read_bytes())
                    except OSError:
                        pass
        note_html.append(f"<h2 class='cls'>{html.escape(c.code + ' ' + c.name)}</h2>" + "".join(part))
    bk.section("My notes", "".join(note_html) or "<p class='none'>No notebook pages.</p>", 1)

    # ---- Personal notes app
    pn = list(db.scalars(select(PersonalNote).where(PersonalNote.user_id == user.id).order_by(PersonalNote.created_at)))
    parts = []
    for p in pn:
        bk.add(f"Personal notes/{_safe(p.title or 'Untitled')}.md", f"# {p.title or 'Untitled'}\n\n{p.body or ''}\n")
        parts.append(f"<h3>{html.escape(p.title or 'Untitled')}</h3>{_md_html(p.body or '')}")
    bk.section("Personal notes", "".join(parts) or "<p class='none'>None.</p>", 1)

    # ---- NoteGenie chats
    parts = []
    chats = {c.id: c for c in db.scalars(select(AskChat).where(AskChat.user_id == user.id))}
    logs = list(db.scalars(select(AskLog).where(AskLog.user_id == user.id).order_by(AskLog.created_at)))
    groups = {}
    for lg in logs:
        groups.setdefault(lg.chat_id, []).append(lg)
    for chat_id, rows in groups.items():
        ch = chats.get(chat_id)
        c = db.get(Class, rows[0].class_id)
        title = (ch.title if ch else "") or rows[0].question[:60]
        md = "".join(f"**You:** {r.question}\n\n**NoteGenie:** {r.answer}\n\n" for r in rows)
        bk.add(f"NoteGenie chats/{_safe(c.code if c else 'Class')} - {_safe(title, 60)}.md", f"# {title}\n\n{md}")
        parts.append(f"<h3>{html.escape(title)}</h3>{_md_html(md)}")
    bk.section("NoteGenie chats", "".join(parts) or "<p class='none'>None.</p>", 1)

    # ---- my anonymous questions, with the answers
    parts = []
    qs = list(db.scalars(select(Question).where(Question.asker_id == user.id, Question.kind == "student")
                         .order_by(Question.created_at)))
    for cid in sorted({q.class_id for q in qs}):
        c = db.get(Class, cid)
        md = ""
        for q in [q for q in qs if q.class_id == cid]:
            md += f"## {q.created_at.strftime('%-d %B %Y')}\n**You asked:** {q.original_text}\n\n"
            if q.reworded and q.shown_text and q.shown_text != q.original_text:
                md += f"**Sent as:** {q.shown_text}\n\n"
            for r in db.scalars(select(QuestionReply).where(QuestionReply.question_id == q.id)
                                .order_by(QuestionReply.created_at)):
                md += f"**Answer:** {r.text}\n\n"
        bk.add(f"My questions/{_class_folder(c)}.md", f"# Questions to the lecturer - {c.name}\n\n{md}")
        parts.append(f"<h3>{html.escape(c.name)}</h3>{_md_html(md)}")
    bk.section("My questions", "".join(parts) or "<p class='none'>None.</p>", 1)

    # ---- the class notes of my classes, as I see them
    parts = []
    for m in db.scalars(select(Membership).where(Membership.user_id == user.id, Membership.status == "active")):
        c = db.get(Class, m.class_id)
        cparts = []
        for w in db.scalars(select(Week).where(Week.class_id == c.id).order_by(Week.n)):
            s = db.scalar(select(Synthesis).where(Synthesis.week_id == w.id, Synthesis.status == "done")
                          .order_by(Synthesis.version.desc()))
            if not s:
                continue
            from .figures import view as fig_view
            figs, others = fig_view(db, user, s)
            md, sec = "", None
            for cl in db.scalars(select(SynthesisClaim).where(SynthesisClaim.synthesis_id == s.id,
                                                              SynthesisClaim.kept.is_(True)).order_by(SynthesisClaim.seq)):
                if cl.section and cl.section != sec:
                    sec = cl.section
                    md += f"\n## {sec}\n"
                marks = (" *(classmates disagree here)*" if cl.in_disagreement else "") + \
                        (" *(one student)*" if cl.contributors == 1 else "")
                md += f"- {cl.text}{marks}\n"
                for g in figs.get(cl.id, []):
                    md += _fig_md(db, bk, c, w, g)
            for g in others:
                md += _fig_md(db, bk, c, w, g)
            if md.strip():
                bk.add(f"Class notes/{_class_folder(c)}/{_safe(_unit(c, w))}.md",
                       f"# {c.name} - {_unit(c, w)} (class notes, version {s.version})\n{md}")
                cparts.append(f"<h3>{html.escape(_unit(c, w))}</h3>{_md_html(md)}")
        if cparts:
            parts.append(f"<h2 class='cls'>{html.escape(c.code + ' ' + c.name)}</h2>" + "".join(cparts))
    bk.section("Class notes", "<p class='note'>The combined notes of your classes, as you see them in NoteSynth "
               "(no names).</p>" + ("".join(parts) or "<p class='none'>None yet.</p>"), 1)

    # ---- lecturers: what they put into their classes
    if user.role == "lecturer":
        parts = []
        for c in db.scalars(select(Class).where(Class.owner_id == user.id)):
            md = ""
            for w in db.scalars(select(Week).where(Week.class_id == c.id).order_by(Week.n)):
                wi = db.get(WeekInstruction, w.id)
                tasks = list(db.scalars(select(Task).where(Task.week_id == w.id)))
                topics = list(db.scalars(select(QolTopic).where(QolTopic.week_id == w.id).order_by(QolTopic.seq)))
                if not (wi and wi.text) and not tasks and not topics:
                    continue
                md += f"\n## {_unit(c, w)}\n"
                if wi and wi.text:
                    md += f"**Instructions:** {wi.text}\n\n"
                for t in tasks:
                    md += f"- **{t.title}** ({t.kind}" + (f", due {t.due_on}" if t.due_on else "") + f"): {t.details}\n"
                if topics:
                    md += "\nQoL topics: " + "; ".join(t.text for t in topics) + "\n"
            ans = list(db.scalars(select(QuestionReply).join(Question, Question.id == QuestionReply.question_id)
                                  .where(QuestionReply.by_id == user.id, Question.class_id == c.id)))
            if ans:
                md += "\n## Answers you gave\n"
                for r in ans:
                    q = db.get(Question, r.question_id)
                    md += f"- **Q:** {q.shown_text or ''}\n  **A:** {r.text}\n"
            if md.strip():
                bk.add(f"Teaching/{_class_folder(c)}.md", f"# {c.code} {c.name}\n{md}")
                parts.append(f"<h2 class='cls'>{html.escape(c.code + ' ' + c.name)}</h2>{_md_html(md)}")
        bk.section("Teaching", "".join(parts) or "<p class='none'>None.</p>", 1)

    # ---- account
    from .sessions import failures, listing
    pref = db.get(UserPrefs, user.id)
    profile = {"name": user.display_name, "email": user.email, "university": inst.name if inst else None,
               "role": user.role, "lecturer_status": user.lecturer_status, "account_created": _iso(user.created_at),
               "email_confirmed": bool(user.email_verified), "use_my_drawings_in_class_notes": bool(user.share_figures),
               "settings": {"app_font": pref.app_font, "note_font": pref.note_font, "theme_colour": pref.accent,
                            "dark_mode": pref.dark} if pref else "default",
               "classes": [{"code": db.get(Class, m.class_id).code, "name": db.get(Class, m.class_id).name,
                            "status": m.status, "class_rep": bool(m.is_rep)}
                           for m in db.scalars(select(Membership).where(Membership.user_id == user.id))]}
    bk.add("Account/profile.json", json.dumps(profile, indent=2, ensure_ascii=False))
    bk.add("Account/devices and sign-ins.json", json.dumps(listing(db, user), indent=2, ensure_ascii=False))
    bk.add("Account/failed sign-in attempts.json", json.dumps(failures(db, user), indent=2, ensure_ascii=False))
    if user.avatar:
        try:
            bk.add("Account/profile picture.jpg", Path(user.avatar).read_bytes())
        except OSError:
            pass
    bk.section("Account", f"<p>{html.escape(user.display_name)} · {html.escape(user.email)} · "
               f"{html.escape(inst.name if inst else '')}</p><p class='note'>Profile, settings, devices and sign-in "
               "history are in the Account folder.</p>", 1)

    # ---- Open me.html, and the ZIP
    page = (f"<!doctype html><html><head><meta charset='utf-8'><title>NoteSynth data - {html.escape(user.display_name)}"
            "</title><style>body{font:16px/1.6 -apple-system,Segoe UI,Roboto,sans-serif;max-width:860px;margin:32px "
            "auto;padding:0 18px;color:#1f2328}h1{border-bottom:1px solid #ddd;padding-bottom:6px;margin-top:40px}"
            "h2.cls{color:#2f6690}p{margin:.35em 0}ul{margin:.3em 0}h3{margin:1.2em 0 .3em}img{max-width:100%;border:1px solid #ddd;border-radius:8px}.pv{background:#eee;"
            "border-bottom:1px dashed #888}.none,.note{color:#777}</style></head><body>"
            f"<p class='note'>Your NoteSynth data, {now().strftime('%-d %B %Y')}. Every part is also in the folders "
            "next to this file.</p>" + "".join(bk.html) + "</body></html>")
    bk.add("Open me.html", page)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for path, data in bk.files.items():
            z.writestr(path, data)
    return buf.getvalue()


def _fig_md(db, bk, c, w, g) -> str:
    f = db.get(Figure, g["id"])
    try:
        data = Path(f.path).read_bytes()
    except (OSError, AttributeError):
        return ""
    name = bk.add(f"Class notes/{_class_folder(c)}/drawings/{_safe(_unit(c, w), 40)} - drawing {f.id}.jpg", data)
    extra = f" (drawn by {g['drawn_by']} students)" if g.get("drawn_by", 1) > 1 else ""
    return f"\n![{g['caption']}]({'../../' + name})\n*{g['caption']}{extra}*\n"

"""
Sorting a long file into weeks or topics (4 Nov 2026).

A PDF or Word file with SORT_FROM (6) pages or more isn't read straight away. The student first sees small
previews of its pages and says which pages belong to which week (or topic) - e.g. pages 1-5 -> Week 1, pages 6-10 ->
Week 2. Pages left out are skipped. NoteSynth suggests ranges where a page clearly says "Lecture 3", "Week 3" or
"Topic 3" in typed text; the student checks them before anything is read.

Then only the chosen pages are read, in the background, READ_WORKERS at a time, with progress. Each range becomes
its own upload on that week's page (its text added at the end under "(from file.pdf, pages 6-10)"), so one piece
can be removed without touching the others. The class notes of those weeks are rebuilt as usual (they're out of
date from that moment).

Limits: files up to 100 MB and MAX_PAGES pages; at most MAX_READ pages read per sort (about 2 cents).
Word files have no fixed pages: their "pages" are the page breaks Word saved, else headings, else ~35 lines.
Only the student who added the file can see or sort it.
"""
import json
import re
import threading
import uuid
from pathlib import Path

from sqlalchemy import select

from ..config import UPLOAD_DIR
from ..db import Class, FileImport, Membership, Note, Upload, User, Week, now
from . import Invalid, NotAllowed, NotFound

MAX_PAGES = 200
MAX_READ = 60
THUMB_DPI = 40
MARK = re.compile(r"(?i)\b(?:week|wk|lecture|lect|lec|topic|chapter|unit|session|class)\s*[:#.\-]?\s*(\d{1,2})\b")


def run_in_background(import_id: int) -> None:
    threading.Thread(target=run, args=(import_id,), daemon=True).start()


RUN = run_in_background          # tests swap this for a direct call


# ------------------------------------------------------------------ helpers
def _class_member(db, user: User, class_id: int) -> Class:
    cls = db.get(Class, class_id)
    m = db.scalar(select(Membership).where(Membership.class_id == class_id, Membership.user_id == user.id))
    if not cls or not m or m.status != "active":
        raise NotAllowed("Only students in this class can add notes to it.")
    if cls.status != "active":
        raise NotAllowed("This class has ended; its notes are read-only.")
    return cls


def _mine(db, user: User, import_id: int) -> FileImport:
    f = db.get(FileImport, import_id)
    if not f or f.author_id != user.id:
        raise NotFound("No such file.")
    return f


def _weeks(db, cls) -> list[Week]:
    return list(db.scalars(select(Week).where(Week.class_id == cls.id).order_by(Week.n)))


def _page_texts(f: FileImport) -> list[str]:
    """Typed text of each page (for suggestions and Word previews). Nothing is read with the handwriting reader."""
    from .uploads import docx_pages
    data = Path(f.path).read_bytes()
    if f.kind == "pdf":
        import pymupdf
        doc = pymupdf.open(stream=data, filetype="pdf")
        return [p.get_text().strip() for p in doc]
    return ["\n".join(b[1] for b in blocks if b[0] == "text") for blocks in docx_pages(data)]


def suggest(texts: list[str], weeks: list[Week]) -> list[dict]:
    """Ranges from pages whose typed text clearly starts a week/lecture/topic: 'Lecture 3' -> Week (or Topic) 3.
    A marker counts only near the top of a page (its first 300 characters), where titles are."""
    by_n = {w.n: w for w in weeks}
    starts = []
    for i, t in enumerate(texts, 1):
        m = MARK.search(t[:300])
        if m and int(m.group(1)) in by_n:
            n = int(m.group(1))
            if not starts or starts[-1][1] != n:
                starts.append((i, n))
    out = []
    for k, (page, n) in enumerate(starts):
        end = (starts[k + 1][0] - 1) if k + 1 < len(starts) else len(texts)
        out.append({"from": page, "to": end, "week_id": by_n[n].id, "n": n})
    return out


def public(db, f: FileImport, user: User, with_suggestions=False) -> dict:
    cls = db.get(Class, f.class_id)
    weeks = _weeks(db, cls)
    has_notes = {n.week_id for n in db.scalars(select(Note).where(Note.author_id == user.id,
                                                                  Note.week_id.in_([w.id for w in weeks])))
                 if (n.raw_text or "").strip()}
    d = {"id": f.id, "class_id": f.class_id, "from_week_id": f.from_week_id, "kind": f.kind, "filename": f.filename,
         "pages": f.pages, "status": f.status, "done": f.done, "total": f.total, "only_mine": f.only_mine,
         "plan": json.loads(f.plan or "[]"), "error": f.error, "unit": cls.unit_kind or "week",
         "max_read": MAX_READ, "weeks": [{"id": w.id, "n": w.n, "title": w.title, "has_notes": w.id in has_notes}
                                         for w in weeks]}
    if with_suggestions:
        texts = _page_texts(f)
        d["suggestions"] = suggest(texts, weeks)
        if f.kind == "docx":                             # Word: show the start of each "page" instead of a picture
            d["previews"] = [re.sub(r"\s+", " ", t)[:160] for t in texts]
    return d


# ------------------------------------------------------------------ actions
def start(db, user: User, week: Week, filename: str, data: bytes, kind: str, pages: int) -> dict:
    """Keep the file and wait for the student to sort it (called by uploads.add for long files)."""
    cls = _class_member(db, user, week.class_id)
    if pages > MAX_PAGES:
        raise Invalid(f"That file has {pages} pages. Add files of up to {MAX_PAGES} pages - split it first.")
    folder = UPLOAD_DIR / str(user.id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{Path(filename).suffix.lower()}"
    path.write_bytes(data)
    f = FileImport(class_id=cls.id, author_id=user.id, from_week_id=week.id, kind=kind, filename=filename[:255],
                   path=str(path), size=len(data), pages=pages)
    db.add(f); db.commit()
    return public(db, f, user)


def get(db, user: User, import_id: int) -> dict:
    f = _mine(db, user, import_id)
    return public(db, f, user, with_suggestions=f.status == "sorting")


def thumb(db, user: User, import_id: int, page: int) -> bytes:
    """A small picture of one page (cached), so the student can see what's on it."""
    f = _mine(db, user, import_id)
    if f.kind != "pdf":
        raise NotFound("Word files have no page pictures.")
    if not 1 <= page <= f.pages:
        raise NotFound("No such page.")
    cache = UPLOAD_DIR / str(user.id) / "thumbs" / f"{f.id}-{page}.png"
    if cache.exists():
        return cache.read_bytes()
    import pymupdf
    doc = pymupdf.open(f.path)
    png = doc[page - 1].get_pixmap(dpi=THUMB_DPI).tobytes("png")
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(png)
    return png


def check_plan(db, f: FileImport, ranges: list[dict]) -> list[dict]:
    """Clean ranges: inside the file, not overlapping, each to a week of this class; at most MAX_READ pages."""
    cls = db.get(Class, f.class_id)
    weeks = {w.id: w for w in _weeks(db, cls)}
    clean, used = [], set()
    for r in ranges or []:
        try:
            a, b, wid = int(r["from"]), int(r["to"]), int(r["week_id"])
        except (KeyError, TypeError, ValueError):
            raise Invalid("Each range needs a first page, a last page and a week.")
        if a > b:
            a, b = b, a
        if a < 1 or b > f.pages:
            raise Invalid(f"Pages go from 1 to {f.pages}.")
        if wid not in weeks:
            raise Invalid("Choose a week of this class.")
        pages = set(range(a, b + 1))
        if pages & used:
            raise Invalid(f"Page {min(pages & used)} is in two ranges.")
        used |= pages
        clean.append({"from": a, "to": b, "week_id": wid, "n": weeks[wid].n})
    if not clean:
        raise Invalid("Choose at least one range of pages.")
    if len(used) > MAX_READ:
        raise Invalid(f"That's {len(used)} pages. Read up to {MAX_READ} pages at a time - sort the rest in a second go.")
    return sorted(clean, key=lambda r: r["from"])


def read(db, user: User, import_id: int, ranges: list[dict], only_mine: bool = False) -> dict:
    f = _mine(db, user, import_id)
    _class_member(db, user, f.class_id)
    if f.status != "sorting":
        raise Invalid("This file has already been read.")
    plan = check_plan(db, f, ranges)
    f.plan, f.only_mine = json.dumps(plan), bool(only_mine)
    f.status, f.done, f.total = "reading", 0, sum(r["to"] - r["from"] + 1 for r in plan)
    db.commit()
    RUN(f.id)
    return public(db, f, user)


def cancel(db, user: User, import_id: int) -> dict:
    f = _mine(db, user, import_id)
    if f.status == "reading":
        raise Invalid("It's being read right now - wait for it to finish.")
    if f.status == "sorting":
        _forget_file(db, f)
        f.status = "cancelled"
        db.commit()
    return {"id": f.id, "status": f.status}


def _forget_file(db, f):
    used = db.scalar(select(Upload.id).where(Upload.path == f.path))
    if not used:
        try:
            Path(f.path).unlink(missing_ok=True)
        except OSError:
            pass
    for t in (UPLOAD_DIR / str(f.author_id) / "thumbs").glob(f"{f.id}-*.png"):
        t.unlink(missing_ok=True)


def active(db, user: User, class_id: int) -> list[dict]:
    """The student's files in this class that are waiting to be sorted or being read (a banner on the class page)."""
    rows = db.scalars(select(FileImport).where(FileImport.class_id == class_id, FileImport.author_id == user.id,
                                               FileImport.status.in_(("sorting", "reading")))
                      .order_by(FileImport.created_at.desc()))
    return [{"id": f.id, "filename": f.filename, "status": f.status, "done": f.done, "total": f.total,
             "pages": f.pages} for f in rows]


# ------------------------------------------------------------------ the reading itself (background)
def run(import_id: int) -> None:
    from .. import db as D
    from . import uploads as UP
    s = D.SessionLocal()
    try:
        f = s.get(FileImport, import_id)
        if not f or f.status != "reading":
            return
        plan = json.loads(f.plan)
        user = s.get(User, f.author_id)
        data = Path(f.path).read_bytes()
        reader = UP.ocr()
        base = 0

        def progress(n):
            f.done = base + n
            s.commit()
        cur = {}                                    # the reader for the current range (it also finds figures)
        if f.kind == "docx":
            pages = UP.docx_pages(data)
            read_pic = UP.limit_pictures(lambda b: cur["c"].read(b), MAX_READ)  # 5 Nov: at most MAX_READ pictures in all
        from . import figures as FIG
        for r in plan:
            numbers = list(range(r["from"], r["to"] + 1))
            catcher = cur["c"] = FIG.Catcher(reader, FIG.subject_of(s, s.get(Week, r["week_id"])))  # 9 Nov: figures
            if f.kind == "pdf":
                texts = UP.read_pdf_pages(data, numbers, catcher, f.only_mine, progress=progress)
            else:
                texts = {}
                for k, n in enumerate(numbers):
                    texts[n] = UP._docx_page_text(pages[n - 1], read_image=read_pic)
                    progress(k + 1)
            text = "\n\n".join(texts[n] for n in numbers if texts.get(n, "").strip()).strip()
            label = f"{f.filename} · page{'s' if r['to'] > r['from'] else ''} " + (
                f"{r['from']}–{r['to']}" if r["to"] > r["from"] else f"{r['from']}")
            up = Upload(week_id=r["week_id"], author_id=user.id, kind=f.kind, filename=label[:255], path=f.path,
                        size=f.size, text=text, status="done")
            s.add(up)
            s.flush()
            FIG.save(s, up, catcher.found)
            if text:
                UP.append_to_note(s, user, r["week_id"], label, text)
            base += len(numbers)
            f.done = base
            s.commit()
        f.status, f.finished_at = "done", now()
        s.commit()
        for t in (UPLOAD_DIR / str(f.author_id) / "thumbs").glob(f"{f.id}-*.png"):
            t.unlink(missing_ok=True)
    except Exception as e:      # recorded and shown; never crashes the server
        s.rollback()
        f = s.get(FileImport, import_id)
        if f:
            f.status, f.error, f.finished_at = "failed", f"{type(e).__name__}: {e}"[:1000], now()
            s.commit()
    finally:
        s.close()

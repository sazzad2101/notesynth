"""
Photos, PDFs and Word files added to a student's notebook page (spec amendment 15 Oct, section 5).

  photo  -> kept and shown as it is in the notes; DeepSeek reads the handwriting (spike 8 settings).
            The text is one click away ("Text in this photo"), can be corrected, and - unless the
            student unticks it - is used in the class notes like the rest of their page.
  PDF    -> the text goes straight into the page under a small "(from lecture3.pdf)" line, editable.
            Every page is looked at (4 Nov): typed pages give their text; pages with handwriting - a scan, a
            tablet notebook, or slides someone wrote on - are read like photos, typed and handwritten parts
            together in reading order. "Only what I wrote" leaves printed slide text out.
  Word   -> same as PDF. A .docx is a zip of XML, read with the standard library (no extra install); pictures
            in it (photos of handwriting, pasted tablet pages) are read too, in place.
  Long files (more than SORT_FROM pages) are first sorted into weeks/topics (services/imports.py).
  9 Nov: while a photo or a page is read, its drawn figures are found too (services/figures.py) - in parallel, so it
  takes no longer - and can appear in the class notes.

Only the author can see, read or change their uploads. Files are stored under UPLOAD_DIR with a
random name; the original filename is kept for display only.
"""
import io
import re
import uuid
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from sqlalchemy import func, select

from ..config import UPLOAD_DIR
from ..db import Class, Membership, Note, Upload, User, Week, now
from . import Invalid, NotAllowed, NotFound

MAX_BYTES = 15 * 1024 * 1024              # photos
MAX_DOC_BYTES = 100 * 1024 * 1024         # PDFs and Word files (tablet notebooks are big) - 4 Nov
MAX_OCR_PAGES = 10
SORT_FROM = 6                             # a PDF / Word file with this many pages or more is sorted first
INK_PATHS = 25                            # drawn strokes on a page -> it has handwriting (tablet ink)
IMAGE_SHARE = 0.12                        # a picture covering this share of a page (a scan, a pasted photo)
READ_WORKERS = 5                          # pages read at the same time
KINDS = {".jpg": "image", ".jpeg": "image", ".png": "image", ".webp": "image", ".pdf": "pdf", ".docx": "docx"}
OCR = None          # an object with .read(image_bytes) -> str; tests put a stand-in here


def ocr():
    global OCR
    if OCR is None:
        from ..adapters.ocr_deepseek import DeepSeekOCR
        OCR = DeepSeekOCR()
    return OCR


# ------------------------------------------------------------------ reading files
_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_V = "urn:schemas-microsoft-com:vml"


def docx_pages(data: bytes) -> list[list[tuple]]:
    """A .docx as pages of blocks: ("text", line) and ("image", bytes), in reading order. Pages come from the page
    breaks Word saved (lastRenderedPageBreak / page breaks); a file without them is split at headings, else every
    ~35 lines - so a long Word file can be sorted into weeks like a PDF."""
    ns = {"w": _W}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        root = ET.fromstring(z.read("word/document.xml"))
        rels = {}
        try:
            for r in ET.fromstring(z.read("word/_rels/document.xml.rels")):
                rels[r.get("Id")] = r.get("Target", "")
        except KeyError:
            pass
        media = {}
        for rid, target in rels.items():
            name = "word/" + target.lstrip("/").removeprefix("word/")
            if name in z.namelist() and re.search(r"\.(png|jpe?g|gif|bmp|tiff?|webp)$", name, re.I):
                media[rid] = z.read(name)
    pages, cur, breaks = [], [], 0
    for p in root.iter(f"{{{_W}}}p"):
        for el in p.iter():
            if el.tag == f"{{{_W}}}lastRenderedPageBreak" or (el.tag == f"{{{_W}}}br" and el.get(f"{{{_W}}}type") == "page"):
                if cur:
                    pages.append(cur); cur = []
                breaks += 1
        for el in p.iter():                                     # pictures in this paragraph
            rid = (el.get(f"{{{_R}}}embed") if el.tag == f"{{{_A}}}blip" else
                   el.get(f"{{{_R}}}id") if el.tag == f"{{{_V}}}imagedata" else None)
            if rid and rid in media:
                cur.append(("image", media[rid]))
        text = "".join(t.text or "" for t in p.iter(f"{{{_W}}}t")).strip()
        if not text:
            continue
        style = p.find("w:pPr/w:pStyle", ns)
        sval = style.get(f"{{{_W}}}val", "") if style is not None else ""
        m = re.match(r"(?i)heading\s*(\d)", sval)
        if m or sval.lower() == "title":
            level = int(m.group(1)) if m else 1
            cur.append(("text", "#" * min(level + 1, 6) + " " + text, level))
        elif p.find("w:pPr/w:numPr", ns) is not None:
            cur.append(("text", "- " + text))
        else:
            cur.append(("text", text))
    if cur:
        pages.append(cur)
    if len(pages) <= 1 and pages:                               # no saved page breaks: headings, else every 35 lines
        blocks, pages, cur = pages[0], [], []
        heads = sum(1 for b in blocks if b[0] == "text" and len(b) > 2 and b[2] <= 2)
        for b in blocks:
            if cur and ((heads >= 2 and b[0] == "text" and len(b) > 2 and b[2] <= 2) or (heads < 2 and len(cur) >= 35)):
                pages.append(cur); cur = []
            cur.append(b)
        if cur:
            pages.append(cur)
    return pages or [[]]


def _docx_page_text(blocks, read_image=None) -> str:
    out = []
    for b in blocks:
        if b[0] == "text":
            out.append(b[1])
        elif read_image and _worth_reading(b[1]):
            t = read_image(b[1]).strip()
            if t:
                out.append(t)
    return "\n".join(out)


def _worth_reading(img: bytes) -> bool:
    """Skip icons and tiny pictures; read photos of pages and pasted tablet notes."""
    try:
        from PIL import Image
        w, h = Image.open(io.BytesIO(img)).size
        return w * h >= 200 * 120
    except Exception:
        return False


MAX_DOCX_PICTURES = 20     # 5 Nov: pictures read per Word file - a file stuffed with hundreds can't run up AI costs


def limit_pictures(read_image, most=MAX_DOCX_PICTURES):
    """read_image, but only for the first `most` pictures (the rest are skipped)."""
    if read_image is None:
        return None
    left = [most]

    def read(b):
        if left[0] <= 0:
            return ""
        left[0] -= 1
        return read_image(b)
    return read


def docx_text(data: bytes, read_image=None) -> str:
    """The whole .docx: headings as '#', list items as '-', pictures read in place when read_image is given."""
    read_image = limit_pictures(read_image)
    return "\n".join(t for t in (_docx_page_text(p, read_image) for p in docx_pages(data)) if t)


def page_kind(page) -> str:
    """'typed' (incl. blank), 'handwriting' (no real text: a scan or a tablet page) or 'mixed' (typed text AND handwriting,
    e.g. slides someone wrote on, or a tablet page with typed boxes)."""
    typed = page.get_text().strip()
    ink = 0
    try:
        ink = len(page.get_drawings())
    except Exception:
        pass
    area = abs(page.rect) or 1
    pics = 0.0
    try:
        for im in page.get_image_info():
            x0, y0, x1, y1 = im["bbox"]
            pics += max(0, x1 - x0) * max(0, y1 - y0)
    except Exception:
        pass
    if len(typed) < 20:
        return "handwriting" if (ink or pics) else "typed"      # nothing drawn and no picture: a blank page
    if ink >= INK_PATHS or pics / area >= IMAGE_SHARE:
        return "mixed"
    return "typed"


def read_pdf_page(page, ocr_obj, only_mine=False, png=None) -> str:
    """The text of one PDF page, whatever it holds."""
    kind = page_kind(page)
    typed = page.get_text().strip()
    if kind == "typed":
        return "" if only_mine else typed
    png = png or page.get_pixmap(dpi=170).tobytes("png")
    rp = getattr(ocr_obj, "read_page", None)
    if kind == "mixed" and rp:
        return rp(png, typed=typed, only_handwriting=only_mine).strip()
    if kind == "mixed" and not only_mine:                       # a reader without read_page (tests): typed + read
        return (typed + "\n" + ocr_obj.read(png).strip()).strip()
    return ocr_obj.read(png).strip()


def pdf_page_count(data: bytes) -> int:
    import pymupdf
    return pymupdf.open(stream=data, filetype="pdf").page_count


def read_pdf_pages(data: bytes, numbers, ocr_obj, only_mine=False, progress=None) -> dict:
    """{page number (1-based): text} for the chosen pages; pages needing the reader are read READ_WORKERS at a time.
    progress(n_done) is called as pages finish."""
    import pymupdf
    from concurrent.futures import ThreadPoolExecutor
    doc = pymupdf.open(stream=data, filetype="pdf")
    out, jobs = {}, []
    for n in numbers:
        page = doc[n - 1]
        kind = page_kind(page)
        if kind == "typed":
            out[n] = "" if only_mine else page.get_text().strip()
        else:                                                    # render here: pymupdf isn't thread-safe
            jobs.append((n, kind, page.get_text().strip(), page.get_pixmap(dpi=170).tobytes("png")))
    done = len(out)
    if progress:
        progress(done)

    def one(job):
        n, kind, typed, png = job
        rp = getattr(ocr_obj, "read_page", None)
        try:
            if kind == "mixed" and rp:
                return n, rp(png, typed=typed, only_handwriting=only_mine).strip()
            if kind == "mixed" and not only_mine:
                return n, (typed + "\n" + ocr_obj.read(png).strip()).strip()
            return n, ocr_obj.read(png).strip()
        except Exception as e:
            return n, f"[page {n} couldn't be read: {type(e).__name__}]"
    with ThreadPoolExecutor(max_workers=READ_WORKERS) as ex:
        for n, t in ex.map(one, jobs):
            out[n] = t
            done += 1
            if progress:
                progress(done)
    return out


def pdf_text(data: bytes, read_image=None, only_mine=False) -> tuple[str, int]:
    """Text of every page (a short file). Returns (text, pages read with the handwriting reader)."""
    import pymupdf
    doc = pymupdf.open(stream=data, filetype="pdf")
    obj = read_image if hasattr(read_image, "read") else (type("R", (), {"read": staticmethod(read_image)})()
                                                         if read_image else None)
    parts, ocr_pages = [], 0
    for page in doc:
        kind = page_kind(page)
        if kind == "typed" or obj is None or ocr_pages >= MAX_OCR_PAGES:
            t = "" if (only_mine and kind == "typed") else page.get_text().strip()
        else:
            t = read_pdf_page(page, obj, only_mine)
            ocr_pages += 1
        if t:
            parts.append(t)
    return "\n\n".join(parts), ocr_pages


# ------------------------------------------------------------------ helpers
def _week_for(db, user: User, week_id: int, write: bool):
    w = db.get(Week, week_id)
    if not w:
        raise NotFound("No such week.")
    cls = db.get(Class, w.class_id)
    m = db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user.id))
    if not m or m.status not in (("active",) if write else ("active", "removed")):
        raise NotAllowed("Only the student who owns this notebook page can do this.")
    if write and cls.status != "active":
        raise NotAllowed("This class has ended; its notes are read-only.")
    return w


def _note(db, user, week_id) -> Note:
    n = db.scalar(select(Note).where(Note.week_id == week_id, Note.author_id == user.id))
    if not n:
        n = Note(week_id=week_id, author_id=user.id, raw_text="")
        db.add(n); db.flush()
    return n


# ------------------------------------------------------------------ photos inside the page (6 Nov)
# A photo sits in the student's page as its own line, [[photo:<id>]], exactly where it was put. The editor shows
# the picture there (hover / press-and-hold shows the text read from it); the class notes use that text at that
# point. Removing the photo from the page removes the photo.
PHOTO_LINE = re.compile(r"^\[\[photo:(\d+)\]\]$", re.M)


def photo_marker(upload_id: int) -> str:
    return f"[[photo:{upload_id}]]"


def photo_ids(text: str) -> list[int]:
    return [int(x) for x in PHOTO_LINE.findall(text or "")]


def strip_photo_lines(text: str) -> str:
    """The page without its photo lines (for previews and search, which show words, not pictures)."""
    return re.sub(r"\n{3,}", "\n\n", PHOTO_LINE.sub("", text or ""))


def _cut_from_note(note: Note, start: int, end: int):
    """Delete note.raw_text[start:end] and move the 'Don't share' ranges after it."""
    import json as _json
    n = end - start
    ex = []
    for a, b in _json.loads(note.excluded or "[]"):
        if b <= start:
            ex.append([a, b])
        elif a >= end:
            ex.append([a - n, b - n])
        else:                                            # overlaps the cut: keep what's left of it
            a2, b2 = min(a, start), max(start, b - n)
            if b2 > a2:
                ex.append([a2, b2])
    note.raw_text = note.raw_text[:start] + note.raw_text[end:]
    note.excluded = _json.dumps(ex)


def _drop_photo_line(note: Note, upload_id: int):
    t, mk = note.raw_text or "", photo_marker(upload_id)
    for m in re.finditer(re.escape(mk), t):
        a, b = m.start(), m.end()
        if (a == 0 or t[a - 1] == "\n") and (b == len(t) or t[b] == "\n"):
            if b < len(t):
                b += 1                                   # the line break after it
            elif a > 0:
                a -= 1                                   # it was the last line: the break before it
            _cut_from_note(note, a, b)
            return


def place_photo(note: Note, upload_id: int):
    """A new photo goes at the end of the page, on its own line (the editor can then move it to the cursor)."""
    body = (note.raw_text or "").rstrip()
    note.raw_text = (body + "\n" if body else "") + photo_marker(upload_id)


def adopt_loose_photos(db, note: Note) -> bool:
    """Photos added before 6 Nov sat under the page: put each one into the page (at the end). True if changed."""
    if not note or not note.id:
        return False
    have = set(photo_ids(note.raw_text))
    loose = [u for u in db.scalars(select(Upload).where(Upload.week_id == note.week_id, Upload.author_id == note.author_id,
                                                        Upload.kind == "image").order_by(Upload.created_at))
             if u.id not in have]
    for u in loose:
        place_photo(note, u.id)
    return bool(loose)


def forget_removed_photos(db, user, note: Note, old_text: str):
    """After a save: photos whose line was in the page before and isn't any more were removed by the student."""
    gone = set(photo_ids(old_text)) - set(photo_ids(note.raw_text))
    for uid in gone:
        u = db.get(Upload, uid)
        if u and u.author_id == user.id and u.kind == "image" and u.week_id == note.week_id:
            try:
                Path(u.path).unlink(missing_ok=True)
            except OSError:
                pass
            from .figures import forget_upload
            forget_upload(db, u.id)                      # its figures go too
            db.delete(u)


def photo_texts(db, note: Note) -> dict:
    """id -> text, for this page's photos that are shared and were read (the class notes use them)."""
    ids = photo_ids(note.raw_text)
    if not ids:
        return {}
    return {u.id: u.text for u in db.scalars(select(Upload).where(Upload.id.in_(ids), Upload.author_id == note.author_id,
                                                                  Upload.week_id == note.week_id, Upload.kind == "image",
                                                                  Upload.shared.is_(True), Upload.status == "done"))}


def _mine(db, user, upload_id) -> Upload:
    u = db.get(Upload, upload_id)
    if not u or u.author_id != user.id:
        raise NotFound("No such file.")
    return u


def public(u: Upload) -> dict:
    return {"id": u.id, "kind": u.kind, "filename": u.filename, "size": u.size, "text": u.text,
            "shared": u.shared, "status": u.status, "error": u.error, "created_at": u.created_at.isoformat()}


# ------------------------------------------------------------------ actions
def add(db, user: User, week_id: int, filename: str, data: bytes, only_mine: bool = False) -> dict:
    """Add a file to a notebook page. A long PDF / Word file isn't read yet: it comes back as
    {"needs_sort": True, "import": ...} to be sorted into weeks or topics first (services/imports.py)."""
    w = _week_for(db, user, week_id, write=True)
    ext = Path(filename or "").suffix.lower()
    if ext not in KINDS:
        raise Invalid("Add a photo (JPG, PNG, WEBP), a PDF or a Word file (.docx).")
    if not data:
        raise Invalid("That file is empty.")
    kind = KINDS[ext]
    limit = MAX_BYTES if kind == "image" else MAX_DOC_BYTES
    if len(data) > limit:
        raise Invalid(f"That file is larger than {limit // (1024 * 1024)} MB.")
    if kind in ("pdf", "docx"):
        try:
            pages = pdf_page_count(data) if kind == "pdf" else len(docx_pages(data))
        except Exception:
            raise Invalid("That file couldn't be opened. Is it a real PDF / Word file?")
        if pages >= SORT_FROM:
            from . import imports
            return {"needs_sort": True, "import": imports.start(db, user, w, Path(filename).name, data, kind, pages)}
    folder = UPLOAD_DIR / str(user.id)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{uuid.uuid4().hex}{ext}"
    path.write_bytes(data)
    up = Upload(week_id=week_id, author_id=user.id, kind=kind, filename=Path(filename).name[:255],
                path=str(path), size=len(data))
    from . import figures as FIG
    reader = None
    try:
        if kind == "image":
            from PIL import Image
            Image.open(io.BytesIO(data)).verify()          # refuse files that only pretend to be images
        reader = FIG.Catcher(ocr(), FIG.subject_of(db, w))  # 9 Nov: figures are looked for while it's read
        if kind == "image":
            up.text = reader.read(data).strip()
        elif kind == "pdf":
            up.text, _ = pdf_text(data, read_image=reader, only_mine=only_mine)
        else:
            up.text = docx_text(data, read_image=lambda b: reader.read(b))
        up.status = "done"
    except Exception as e:                                  # kept, shown as "couldn't read"
        up.status, up.error = "failed", f"{type(e).__name__}: {e}"[:500]
    if kind in ("pdf", "docx") and up.text:
        append_to_note(db, user, week_id, up.filename, up.text)
    else:
        _note(db, user, week_id).updated_at = now()         # the class notes are now out of date
    db.add(up); db.flush()
    if reader is not None and up.status == "done":
        FIG.save(db, up, reader.found)
    if kind == "image":                                     # 6 Nov: the photo goes into the page itself
        place_photo(_note(db, user, week_id), up.id)
    db.commit()
    return public(up)


def _block(label, text):
    return f"*(from {label})*\n{text}\n"


def append_to_note(db, user, week_id, label, text):
    """Put a file's text at the end of the student's page, under a small '(from ...)' line."""
    note = _note(db, user, week_id)
    sep = "\n\n" if note.raw_text.strip() else ""
    note.raw_text = f"{note.raw_text.rstrip()}{sep}{_block(label, text)}"
    note.updated_at = now()                                 # the class notes are now out of date


def list_for(db, user: User, week_id: int) -> list[dict]:
    _week_for(db, user, week_id, write=False)
    return [public(u) for u in db.scalars(select(Upload).where(Upload.week_id == week_id, Upload.author_id == user.id)
                                          .order_by(Upload.created_at))]


def file_bytes(db, user: User, upload_id: int) -> tuple[bytes, str]:
    u = _mine(db, user, upload_id)
    return Path(u.path).read_bytes(), u.filename


def update(db, user: User, upload_id: int, text: str | None = None, shared: bool | None = None) -> dict:
    u = _mine(db, user, upload_id)
    _week_for(db, user, u.week_id, write=True)
    if text is not None:
        if len(text) > 100_000:
            raise Invalid("That text is too long.")
        u.text = text
    if shared is not None:
        u.shared = bool(shared)
    _note(db, user, u.week_id).updated_at = now()
    db.commit()
    return public(u)


def remove(db, user: User, upload_id: int) -> None:
    """Remove a file. Its text leaves the page too, if the student hasn't changed it there (4 Nov). A file shared
    by several pieces of a sorted import is deleted from disk only with the last piece."""
    u = _mine(db, user, upload_id)
    _week_for(db, user, u.week_id, write=True)
    others = db.scalar(select(func.count()).select_from(Upload).where(Upload.path == u.path, Upload.id != u.id))
    if not others:
        try:
            Path(u.path).unlink(missing_ok=True)
        except OSError:
            pass
    note = _note(db, user, u.week_id)
    if u.kind == "image":
        _drop_photo_line(note, u.id)
    if u.kind in ("pdf", "docx") and u.text:
        blk = _block(u.filename, u.text)
        if blk in note.raw_text:
            note.raw_text = note.raw_text.replace(blk, "", 1).rstrip() + ("\n" if note.raw_text.strip() else "")
            note.raw_text = re.sub(r"\n{3,}", "\n\n", note.raw_text)
    note.updated_at = now()
    from .figures import forget_upload
    forget_upload(db, u.id)                                 # 9 Nov: its figures go too
    db.delete(u); db.commit()


def shared_photo_text(db, week_id: int, author_id: int) -> str:
    """Text of this author's shared photos that are NOT in the page (older ones not moved in yet). Photos in the page
    are read where they sit (synthesis.gather_units)."""
    note = db.scalar(select(Note).where(Note.week_id == week_id, Note.author_id == author_id))
    inside = set(photo_ids(note.raw_text)) if note else set()
    ups = db.scalars(select(Upload).where(Upload.week_id == week_id, Upload.author_id == author_id,
                                          Upload.kind == "image", Upload.shared.is_(True), Upload.status == "done"))
    return "\n".join(u.text for u in ups if u.text.strip() and u.id not in inside)

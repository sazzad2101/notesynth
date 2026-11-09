"""
Figures in the class notes (9 Nov 2026).

A drawn figure in a student's notes - an anatomy diagram, a floor plan, a geometric sketch - is found by the AI,
cut out, and shown in the class notes next to the point it belongs to. Nobody picks figures by hand.

How (each choice was measured in the figure test, docs/RESEARCH-LOG.md, 9 Nov):
  1. Finding. When a photo or a PDF/Word page is read, a SEPARATE DeepSeek call looks only for drawings, at the same
     time as the reading call (so no extra wait). It boxes every drawing and says whether it carries course content
     (keep) or is a doodle, decoration or scribble (dropped). Drawings under 0.5% of the page are inline symbols and
     stay in the text.
  2. Cutting out. The AI's box is grown to the edges of the ink around it ("box + snap", never shrunk), so a crop
     doesn't slice through a drawing. Two pictures are kept: the cut-out, and the cut-out with a little around it.
  3. Placing. When the class notes are built, each figure goes after the point it matches best (caption and labels
     compared with the points; a point built from the same photo gets a bonus). A figure that matches no point goes
     with the other drawings at the end.
  4. Duplicates. Figures of the same thing (very similar caption, overlapping labels) are shown once, where the best
     of them matched, "drawn by 3 students", with the other versions one click away.

Privacy: classmates only ever see the cut-out and a little around it - never the rest of anyone's page. A drawing is
used only if its page and photo are shared, and the author can switch off one drawing ("Don't use my drawing") or all
of them (Settings). A classmate can flag a figure (badly cut out, not about this class); the class rep decides.

  NOTESYNTH_FIGURES=off   in .env switches finding figures off (figures already found stay).
"""
import io
import json
import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sqlalchemy import select

from ..config import UPLOAD_DIR
from ..db import (Class, Figure, Flag, Membership, Note, Synthesis, SynthesisFigure, Upload, User, Week)
from . import Invalid, NotAllowed, NotFound

ENABLED = os.getenv("NOTESYNTH_FIGURES", "on").lower() not in ("0", "off", "false", "no")
DETECTOR = None             # an object with .find(image_bytes, subject) -> [figure dicts]; tests put a stand-in here
MIN_AREA = 0.005            # smaller drawings are inline symbols (figure test: crystal symbols inside the text)
MAX_PER_PAGE = 6
SNAP_REACH = 0.04           # snapping may grow a box by at most 4% of the page on each side
WIDE_MARGIN = 0.10          # "a little around it": 10% of the page on each side
CROP_SIDE, WIDE_SIDE = 1400, 1600
MAX_FIGURES_PER_WEEK = 60
MAX_BACKFILL = 10           # older photos checked per build
PLACE_MIN = 0.35            # below this a figure matches no point and goes with the other drawings
PHOTO_BONUS = 0.25          # a point built from the same photo
SAME_FIGURE = 0.85          # caption similarity for "the same figure, drawn by several students" - cautious: a
                            # missed merge shows two drawings; a wrong one would tuck a different drawing away
REASONS = {"bad_crop": "badly cut out", "not_relevant": "not about this class", "joke": "joke or spam",
           "unreadable": "can't be made out"}
_detector_lock = threading.Lock()


def detector():
    global DETECTOR
    with _detector_lock:
        if DETECTOR is None:
            from ..adapters.figures_deepseek import DeepSeekFigures
            DETECTOR = DeepSeekFigures()
    return DETECTOR


def marker(fid: int) -> str:
    """How a figure flag is stored in the flags table (whose rows otherwise hold a statement)."""
    return f"[[figure:{fid}]]"


def figure_of_flag(text: str) -> int | None:
    t = text or ""
    if t.startswith("[[figure:") and t.endswith("]]"):
        try:
            return int(t[9:-2])
        except ValueError:
            return None
    return None


# ------------------------------------------------------------------ finding and cutting out
def _open(data: bytes):
    from PIL import Image, ImageOps
    return ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")


def to_fractions(box, w: int, h: int) -> list[float] | None:
    """The model's [x0,y0,x1,y1] -> fractions 0-1 (thousandths expected; fractions or pixels are handled too)."""
    try:
        x0, y0, x1, y1 = [float(v) for v in list(box)[:4]]
    except (TypeError, ValueError):
        return None
    if max(x0, y0, x1, y1) <= 1.0:
        sx = sy = 1.0
    elif max(x0, x1) > 1000 or max(y0, y1) > 1000:          # pixels of the picture the model was sent (<= 2048)
        k = min(1.0, 2048 / max(w, h))
        sx, sy = w * k, h * k
    else:
        sx = sy = 1000.0
    f = [min(1.0, max(0.0, v)) for v in (x0 / sx, y0 / sy, x1 / sx, y1 / sy)]
    f = [min(f[0], f[2]), min(f[1], f[3]), max(f[0], f[2]), max(f[1], f[3])]
    if f[2] - f[0] < 0.01 or f[3] - f[1] < 0.01:
        return None
    return f


def area(b) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _overlap(a, b) -> float:
    i = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    u = area(a) + area(b) - i
    return i / u if u else 0.0


def snap(img, f: list[float]) -> list[float]:
    """The box nudged to the ink around it: the ink blobs with at least 60% of their ink inside the AI's box, boxed
    (a page frame around a drawing never is). Stays within SNAP_REACH of the AI's box. Without OpenCV: unchanged."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return f
    w, h = img.size
    g = np.array(img.convert("L"))
    block = max(15, (min(w, h) // 30) | 1)
    ink = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, block, 12)
    k = max(3, min(w, h) // 120)
    ink = cv2.dilate(ink, np.ones((k, k), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    bx0, by0, bx1, by1 = f[0] * w, f[1] * h, f[2] * w, f[3] * h
    inside = np.bincount(labels[int(by0):int(by1) + 1, int(bx0):int(bx1) + 1].ravel(), minlength=n)
    keep = [stats[i] for i in range(1, n)
            if stats[i][4] >= (w * h) * 0.00005 and inside[i] >= 0.6 * stats[i][4]]
    if not keep:
        return f
    ux0, uy0 = min(s[0] for s in keep), min(s[1] for s in keep)
    ux1, uy1 = max(s[0] + s[2] for s in keep), max(s[1] + s[3] for s in keep)
    mx, my = SNAP_REACH * w, SNAP_REACH * h
    ux0, uy0, ux1, uy1 = max(ux0, bx0 - mx), max(uy0, by0 - my), min(ux1, bx1 + mx), min(uy1, by1 + my)
    pad = 0.01
    return [max(0.0, ux0 / w - pad), max(0.0, uy0 / h - pad), min(1.0, ux1 / w + pad), min(1.0, uy1 / h + pad)]


def grow(img, f: list[float]) -> list[float]:
    """'box + snap': the AI's box grown to the snapped one - never shrunk (best in the figure test)."""
    s = snap(img, f)
    return [round(float(v), 4) for v in (min(f[0], s[0]), min(f[1], s[1]), max(f[2], s[2]), max(f[3], s[3]))]


def _jpeg(img, box, side, quality) -> tuple[bytes, int, int]:
    w, h = img.size
    c = img.crop((int(box[0] * w), int(box[1] * h), max(int(box[0] * w) + 1, int(box[2] * w)),
                  max(int(box[1] * h) + 1, int(box[3] * h))))
    c.thumbnail((side, side))
    out = io.BytesIO()
    c.save(out, "JPEG", quality=quality)
    return out.getvalue(), c.size[0], c.size[1]


def _truthy(v) -> bool:
    return v is True or str(v).strip().lower() in ("true", "yes", "1")


def detect(image_bytes: bytes, subject: str = "") -> list[dict]:
    """The figures worth keeping on one page or photo, cut out. Never raises: any problem means no figures."""
    if not ENABLED:
        return []
    try:
        raw = detector().find(image_bytes, subject) or []
        img = _open(image_bytes)
    except Exception:
        return []
    w, h = img.size
    out = []
    for f in raw:
        try:
            if not isinstance(f, dict) or not _truthy(f.get("keep")):
                continue
            box = to_fractions(f.get("box"), w, h)
            if not box or area(box) < MIN_AREA:
                continue
            box = grow(img, box)
            if any(_overlap(box, o["box"]) > 0.6 for o in out):          # the same drawing reported twice
                continue
            jpeg, cw, ch = _jpeg(img, box, CROP_SIDE, 85)
            m = WIDE_MARGIN
            wide, _, _ = _jpeg(img, [max(0, box[0] - m), max(0, box[1] - m), min(1, box[2] + m), min(1, box[3] + m)],
                               WIDE_SIDE, 80)
            labels = f.get("labels") if isinstance(f.get("labels"), list) else []
            out.append({"box": box, "kind": str(f.get("kind") or "")[:100], "caption": str(f.get("caption") or "")[:500],
                        "labels": [str(x)[:80] for x in labels][:40], "jpeg": jpeg, "wide": wide, "w": cw, "h": ch})
        except Exception:
            continue
        if len(out) >= MAX_PER_PAGE:
            break
    return out


class Catcher:
    """Wraps the page reader: every picture it reads is also looked at for figures, at the same time (two calls in
    parallel), so finding figures adds no waiting. The figures pile up in .found until save()."""

    def __init__(self, reader, subject: str = ""):
        self.reader, self.subject, self.found = reader, subject, []
        self._lock, self._n = threading.Lock(), 0
        if hasattr(reader, "read_page"):                 # only offer read_page if the real reader has it
            self.read_page = self._read_page

    def _both(self, data, read):
        if not ENABLED:
            return read()
        with self._lock:
            self._n += 1
            n = self._n
        with ThreadPoolExecutor(max_workers=1) as ex:
            fut = ex.submit(detect, data, self.subject)
            text = read()
            figs = fut.result()
        with self._lock:
            self.found += [{**f, "seq": n * 100 + k} for k, f in enumerate(figs)]
        return text

    def read(self, data, *a, **k):
        return self._both(data, lambda: self.reader.read(data, *a, **k))

    def _read_page(self, png, *a, **k):
        return self._both(png, lambda: self.reader.read_page(png, *a, **k))


def subject_of(db, week: Week) -> str:
    cls = db.get(Class, week.class_id)
    return (cls.name if cls else "") + (f" - {week.title}" if week.title else "")


def save(db, up: Upload, found: list[dict]) -> int:
    """Store the figures found in one file (the upload must have its id). Returns how many."""
    up.figures_checked = True
    if not found:
        return 0
    folder = UPLOAD_DIR / str(up.author_id) / "figures"
    folder.mkdir(parents=True, exist_ok=True)
    for k, f in enumerate(sorted(found, key=lambda x: x.get("seq", 0))):
        name = uuid.uuid4().hex
        p, pw = folder / f"{name}.jpg", folder / f"{name}-wide.jpg"
        p.write_bytes(f["jpeg"])
        pw.write_bytes(f["wide"])
        db.add(Figure(upload_id=up.id, week_id=up.week_id, author_id=up.author_id, path=str(p), wide_path=str(pw),
                      width=f["w"], height=f["h"], box=json.dumps(f["box"]), kind=f["kind"], caption=f["caption"],
                      labels=json.dumps(f["labels"]), seq=k))
    return len(found)


def _unlink(*paths):
    for p in paths:
        if p:
            try:
                Path(p).unlink(missing_ok=True)
            except OSError:
                pass


def forget_upload(db, upload_id: int):
    """The file is being removed: its figures (and their pictures) go with it."""
    for f in db.scalars(select(Figure).where(Figure.upload_id == upload_id)):
        db.query(SynthesisFigure).filter(SynthesisFigure.figure_id == f.id).delete(synchronize_session=False)
        _unlink(f.path, f.wide_path)
        db.delete(f)


def backfill(db, week: Week) -> int:
    """Photos added before figures existed (or while finding them was off) are looked at now, a few per build."""
    if not ENABLED:
        return 0
    cls = db.get(Class, week.class_id)
    active = set(db.scalars(select(Membership.user_id).where(Membership.class_id == cls.id, Membership.status == "active")))
    ups = [u for u in db.scalars(select(Upload).where(Upload.week_id == week.id, Upload.kind == "image",
                                                      Upload.figures_checked.is_(False), Upload.status == "done",
                                                      Upload.shared.is_(True)).order_by(Upload.created_at))
           if u.author_id in active and getattr(db.get(User, u.author_id), "share_figures", True)][:MAX_BACKFILL]
    if not ups:
        return 0
    subject = subject_of(db, week)

    def one(u):
        try:
            return detect(Path(u.path).read_bytes(), subject)
        except OSError:
            return []
    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(one, ups))
    n = sum(save(db, u, found) for u, found in zip(ups, results))
    db.commit()
    return n


# ------------------------------------------------------------------ which figures may be used
def eligible(db, week_id: int) -> list[Figure]:
    """Figures that may appear in this week's class notes right now: the author is an active member who shares
    drawings, the page and the photo/file are shared, and nobody switched the figure off or removed it."""
    w = db.get(Week, week_id)
    if not w:
        return []
    active = set(db.scalars(select(Membership.user_id).where(Membership.class_id == w.class_id,
                                                             Membership.status == "active")))
    out, users, notes, ups = [], {}, {}, {}
    for f in db.scalars(select(Figure).where(Figure.week_id == week_id, Figure.hidden.is_(False),
                                             Figure.removed.is_(False)).order_by(Figure.created_at, Figure.seq)):
        if f.author_id not in active:
            continue
        if f.author_id not in users:
            users[f.author_id] = db.get(User, f.author_id)
            notes[f.author_id] = db.scalar(select(Note).where(Note.week_id == week_id, Note.author_id == f.author_id))
        u, n = users[f.author_id], notes[f.author_id]
        if not (u and u.share_figures) or (n is not None and n.shared is False):
            continue
        if f.upload_id not in ups:
            ups[f.upload_id] = db.get(Upload, f.upload_id)
        up = ups[f.upload_id]
        if not up or not up.shared:
            continue
        out.append(f)
    return out


def _text(f: Figure) -> str:
    labels = json.loads(f.labels or "[]")
    return (f.caption or f.kind or "a drawing") + (". Labels: " + ", ".join(labels) if labels else "")


def _label_overlap(a: Figure, b: Figure) -> float:
    la = {w.lower() for x in json.loads(a.labels or "[]") for w in str(x).split()}
    lb = {w.lower() for x in json.loads(b.labels or "[]") for w in str(x).split()}
    if not la or not lb:
        return 1.0
    return len(la & lb) / len(la | lb)


# ------------------------------------------------------------------ placing them in a build
def place(db, s: Synthesis, claims: list, claim_photos: dict, sim) -> int:
    """After a build: put this week's figures after the points they match. claims: the kept SynthesisClaim rows;
    claim_photos: claim id -> ids of the photos its statements came from; sim: texts -> similarity matrix."""
    figs = eligible(db, s.week_id)[-MAX_FIGURES_PER_WEEK:]
    if not figs:
        return 0
    ftexts = [_text(f) for f in figs]
    ctexts = [c.text for c in claims]
    M = sim(ctexts + ftexts)
    nc = len(ctexts)
    where, score = [], []
    for i, f in enumerate(figs):
        best, best_s = None, 0.0
        for j, c in enumerate(claims):
            v = float(M[nc + i][j]) + (PHOTO_BONUS if f.upload_id in claim_photos.get(c.id, ()) else 0.0)
            if v > best_s:
                best, best_s = c, v
        if best_s < PLACE_MIN:
            best = None
        where.append(best.id if best else None)
        score.append(best_s)
    parent = list(range(len(figs)))                       # same figure drawn by several students -> one group

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(figs)):
        for j in range(i + 1, len(figs)):
            if float(M[nc + i][nc + j]) >= SAME_FIGURE and _label_overlap(figs[i], figs[j]) >= 0.5:
                parent[root(j)] = root(i)
    groups = {}
    for i in range(len(figs)):
        groups.setdefault(root(i), []).append(i)
    seq_of = {c.id: c.seq for c in claims}
    rows = []
    for members in groups.values():
        lead = max(members, key=lambda i: (len(json.loads(figs[i].labels or "[]")), figs[i].width * figs[i].height))
        at = where[max(members, key=lambda i: score[i])]         # the group goes where its best match is
        for i in members:
            rows.append(SynthesisFigure(synthesis_id=s.id, figure_id=figs[i].id, claim_id=at,
                                        group_id=figs[lead].id, seq=0 if i == lead else 1, score=round(score[i], 3)))
    rows.sort(key=lambda r: (seq_of.get(r.claim_id, 10 ** 6), r.group_id, r.seq))
    for k, r in enumerate(rows):
        r.seq = k
        db.add(r)
    return len(rows)


def view(db, user: User, s: Synthesis) -> tuple[dict, list]:
    """What one student sees: {claim id: [groups]} and the groups placed at the end. A group:
    {"id": figure shown, "caption", "drawn_by", "versions": [{"id", "caption", "mine", "hidden"}], "mine"}.
    Checked live, so switching a drawing off (or a rep removing it) shows at once, without a rebuild. The author
    still sees their own switched-off drawing (marked), so they can switch it back on."""
    rows = list(db.scalars(select(SynthesisFigure).where(SynthesisFigure.synthesis_id == s.id)
                           .order_by(SynthesisFigure.seq)))
    if not rows:
        return {}, []
    ok = {f.id for f in eligible(db, s.week_id)}
    figs = {f.id: f for f in db.scalars(select(Figure).where(Figure.id.in_([r.figure_id for r in rows])))}
    groups, order = {}, []
    for r in rows:
        f = figs.get(r.figure_id)
        if not f:
            continue
        mine = f.author_id == user.id
        if f.id not in ok and not (mine and f.hidden and not f.removed):
            continue
        key = (r.claim_id, r.group_id)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append({"id": f.id, "caption": f.caption or f.kind or "A drawing", "mine": mine,
                            "hidden": bool(f.hidden), "author": f.author_id, "w": f.width, "h": f.height})
    by_claim, others = {}, []
    for key in order:
        vs = groups[key]
        shown = next((v for v in vs if not v["hidden"]), vs[0])
        g = {"id": shown["id"], "caption": shown["caption"], "w": shown["w"], "h": shown["h"],
             "drawn_by": len({v["author"] for v in vs if not v["hidden"]}) or 1,
             "mine": shown["mine"], "hidden": shown["hidden"],
             "versions": [{k: v[k] for k in ("id", "caption", "mine", "hidden")} for v in vs]}
        (by_claim.setdefault(key[0], []) if key[0] is not None else others).append(g)
    return by_claim, others


# ------------------------------------------------------------------ pictures, switching off, flags
def _member(db, user, week_id) -> Class:
    w = db.get(Week, week_id)
    cls = db.get(Class, w.class_id) if w else None
    m = cls and db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user.id))
    if not (m and m.status == "active"):
        raise NotFound("No such drawing.")
    return cls


def picture(db, user: User, fid: int, wide: bool = False) -> bytes:
    """The cut-out (or the cut-out with a little around it). Only for the author, or a classmate while it may be
    used in the class notes, or a class rep while it is flagged. Lecturers never see class notes, so never these."""
    f = db.get(Figure, fid)
    if not f:
        raise NotFound("No such drawing.")
    if f.author_id != user.id:
        cls = _member(db, user, f.week_id)
        usable = not f.removed and f.id in {x.id for x in eligible(db, f.week_id)}
        if not usable:
            from .classes import is_rep
            flagged = db.scalar(select(Flag.id).where(Flag.class_id == cls.id, Flag.text == marker(f.id),
                                                      Flag.status == "open"))
            if not (flagged and is_rep(user, cls)):
                raise NotFound("No such drawing.")
    try:
        return Path(f.wide_path if wide and f.wide_path else f.path).read_bytes()
    except OSError:
        raise NotFound("That drawing's picture is missing.")


def set_hidden(db, user: User, fid: int, hidden: bool) -> dict:
    """The author's "Don't use my drawing" / "Use it again". Takes effect at once (no rebuild needed)."""
    f = db.get(Figure, fid)
    if not f or f.author_id != user.id:
        raise NotFound("No such drawing.")
    f.hidden = bool(hidden)
    db.commit()
    return {"id": f.id, "hidden": f.hidden}


def sharing(user: User) -> dict:
    return {"share": bool(user.share_figures)}


def set_sharing(db, user: User, share: bool) -> dict:
    """Settings: use my drawings in the class notes (on by default)."""
    user.share_figures = bool(share)
    db.commit()
    return sharing(user)


def flag(db, user: User, fid: int, reason: str) -> dict:
    """A classmate flags a figure (badly cut out, not about this class...). The class rep sees it with the other
    flagged notes; nobody is told who drew it or who flagged it."""
    f = db.get(Figure, fid)
    if not f:
        raise NotFound("No such drawing.")
    cls = _member(db, user, f.week_id)
    if f.author_id == user.id:
        raise Invalid("That's your own drawing - switch it off instead.")
    if f.removed or f.id not in {x.id for x in eligible(db, f.week_id)}:
        raise NotFound("That drawing isn't in the class notes any more.")
    if reason not in REASONS:
        raise Invalid("Choose why this drawing can't be used.")
    note = db.scalar(select(Note).where(Note.week_id == f.week_id, Note.author_id == f.author_id))
    if not note:
        note = Note(week_id=f.week_id, author_id=f.author_id, raw_text="")
        db.add(note); db.flush()
    if db.scalar(select(Flag.id).where(Flag.text == marker(f.id), Flag.flagged_by == user.id, Flag.status == "open")):
        return {"flagged": 0, "already": 1}
    db.add(Flag(class_id=cls.id, week_id=f.week_id, note_id=note.id, text=marker(f.id), reason=reason,
                flagged_by=user.id))
    db.commit()
    return {"flagged": 1, "already": 0}


def remove_after_flags(db, fid: int):
    """The class rep chose Remove: the figure leaves the class notes (the author keeps it on their own page)."""
    f = db.get(Figure, fid)
    if f:
        f.removed = True

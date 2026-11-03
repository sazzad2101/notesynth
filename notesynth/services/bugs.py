"""
Bug reports (22 Oct 2026): a small bug button at the bottom-right of every screen. The report carries the
screen the user was on (its address and the same in words), their browser, an optional screenshot and what
they typed. Only the system administrator can read them (Admin > Bug reports), and marks each one
New -> Seen -> Fixed. No limit on how many a user sends (testing phase - Sazzad's call).
Never captures what is ON the page (notes, questions): only where the user was.
"""
import io
import uuid
from pathlib import Path

from sqlalchemy import func, select

from ..config import UPLOAD_DIR
from ..db import BugReport, User, now
from . import Invalid, NotAllowed, NotFound

MAX_TEXT = 5000
MAX_SHOT = 10 * 1024 * 1024
STATUSES = ("new", "seen", "fixed")
SHOT_TYPES = {".png", ".jpg", ".jpeg", ".webp"}


def _admin(actor: User):
    if actor.role != "admin":
        raise NotAllowed("Only the system administrator can read bug reports.")


def create(db, user: User, text: str, page: str = "", where: str = "", browser: str = "",
           shot: bytes | None = None, shot_name: str = "") -> dict:
    text = (text or "").strip()
    if not text:
        raise Invalid("Write what went wrong first.")
    if len(text) > MAX_TEXT:
        raise Invalid("That's too long - keep it under 5,000 characters.")
    path = ""
    if shot:
        ext = Path(shot_name or "").suffix.lower()
        if ext not in SHOT_TYPES:
            raise Invalid("A screenshot must be a PNG, JPG or WEBP image.")
        if len(shot) > MAX_SHOT:
            raise Invalid("That screenshot is larger than 10 MB.")
        from PIL import Image
        try:
            Image.open(io.BytesIO(shot)).verify()
        except Exception:
            raise Invalid("That file isn't a readable image.")
        folder = UPLOAD_DIR / "bugs"
        folder.mkdir(parents=True, exist_ok=True)
        p = folder / f"{uuid.uuid4().hex}{ext}"
        p.write_bytes(shot)
        path = str(p)
    r = BugReport(user_id=user.id, role=user.role, page=(page or "")[:500], where=(where or "")[:500], text=text,
                  browser=(browser or "")[:500], screenshot=path)
    db.add(r); db.commit()
    return {"id": r.id, "status": r.status}


def _row(db, r: BugReport) -> dict:
    u = db.get(User, r.user_id)
    return {"id": r.id, "status": r.status, "text": r.text, "where": r.where, "page": r.page, "browser": r.browser,
            "role": r.role, "name": u.display_name if u else "(deleted account)", "email": u.email if u else "",
            "has_screenshot": bool(r.screenshot), "at": r.created_at.isoformat(), "updated_at": r.updated_at.isoformat()}


def admin_list(db, actor: User) -> dict:
    _admin(actor)
    rows = [_row(db, r) for r in db.scalars(select(BugReport).order_by(BugReport.created_at.desc()))]
    return {"reports": rows, "counts": {s: sum(1 for r in rows if r["status"] == s) for s in STATUSES}}


def new_count(db, actor: User) -> int:
    _admin(actor)
    return db.scalar(select(func.count()).select_from(BugReport).where(BugReport.status == "new")) or 0


def set_status(db, actor: User, report_id: int, status: str) -> dict:
    _admin(actor)
    if status not in STATUSES:
        raise Invalid("Status is new, seen or fixed.")
    r = db.get(BugReport, report_id)
    if not r:
        raise NotFound("No such report.")
    r.status, r.updated_at = status, now()
    db.commit()
    return _row(db, r)


def delete(db, actor: User, report_id: int) -> None:
    _admin(actor)
    r = db.get(BugReport, report_id)
    if not r:
        raise NotFound("No such report.")
    if r.screenshot:
        try:
            Path(r.screenshot).unlink(missing_ok=True)
        except OSError:
            pass
    db.delete(r); db.commit()


def screenshot(db, actor: User, report_id: int) -> tuple[bytes, str]:
    _admin(actor)
    r = db.get(BugReport, report_id)
    if not r or not r.screenshot:
        raise NotFound("No screenshot.")
    return Path(r.screenshot).read_bytes(), Path(r.screenshot).name

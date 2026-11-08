"""
Manual email verification (6 Nov 2026). Some university mail systems filter out NoteSynth's emails, so the code
never arrives. On the code page, "I haven't received my code" sends it again; after two of those (three codes in
all), "Request manual verification" appears: the student types their student ID number and uploads a photo of their
student ID card, and the administrator approves the account by hand (Admin -> Email verification).

Rules
  - Only for an account whose email isn't confirmed, and only after 3 codes were sent (sign-up + 2 resends).
  - One request waits at a time (sending again replaces it); at most 3 requests a day.
  - The photo is checked, turned the right way up, shrunk, saved as JPEG without EXIF (like staff ID photos), seen
    only by the administrator, and deleted once the request is approved. A declined request keeps it, so the
    administrator can reconsider; the student can send a new request.
  - Approving confirms the account exactly like the emailed code: the student can then sign in.
"""
import io
import re
import uuid
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select

from ..config import UPLOAD_DIR
from ..db import EmailToken, Institution, ManualVerification, User, now
from . import Invalid, NotAllowed, NotFound

CODES_BEFORE_MANUAL = 3          # the sign-up code + 2 x "I haven't received my code"
PER_DAY = 3
MAX_BYTES = 8 * 1024 * 1024
MAX_SIDE = 1600


def codes_sent(db, user: User) -> int:
    return db.scalar(select(func.count()).select_from(EmailToken).where(
        EmailToken.user_id == user.id, EmailToken.purpose == "code")) or 0


def latest(db, user: User):
    return db.scalar(select(ManualVerification).where(ManualVerification.user_id == user.id)
                     .order_by(ManualVerification.id.desc()))


def status(db, user: User) -> dict:
    """What the code page shows: can the button appear yet, and any request already sent."""
    r = latest(db, user)
    return {"manual_available": (not user.email_verified) and codes_sent(db, user) >= CODES_BEFORE_MANUAL,
            "manual_status": r.status if r else None, "manual_note": (r.note if r else "") or "",
            "codes_sent": codes_sent(db, user)}


def _prepare(data: bytes) -> bytes:
    from PIL import Image, ImageOps
    if not data:
        raise Invalid("Add a photo of your student ID card.")
    if len(data) > MAX_BYTES:
        raise Invalid("Use a photo smaller than 8 MB.")
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    except Exception:
        raise Invalid("That file doesn't look like a picture. Use a JPG, PNG or WEBP photo of your student ID card.")
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=85)
    return out.getvalue()


def _forget_photo(r: ManualVerification):
    if r.image_path:
        try:
            Path(r.image_path).unlink(missing_ok=True)
        except OSError:
            pass
        r.image_path = ""


def request(db, user: User, student_number: str, photo: bytes) -> dict:
    if user.email_verified:
        raise Invalid("Your email is already confirmed - you can sign in.")
    if codes_sent(db, user) < CODES_BEFORE_MANUAL:
        raise NotAllowed("Press \"I haven't received my code\" first - we'll try sending it again.")
    num = re.sub(r"\s+", "", student_number or "").upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9/\-.]{2,39}", num):
        raise Invalid("Type your student ID number as it is on your card (letters and numbers, e.g. TP012345).")
    day = now() - timedelta(days=1)
    if db.scalar(select(func.count()).select_from(ManualVerification).where(
            ManualVerification.user_id == user.id, ManualVerification.created_at >= day)) >= PER_DAY:
        raise Invalid("You've sent a few requests today. The administrator will check them - try again tomorrow.")
    jpeg = _prepare(photo)
    folder = UPLOAD_DIR / "student_ids"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{user.id}-{uuid.uuid4().hex[:12]}.jpg"
    path.write_bytes(jpeg)
    for old in db.scalars(select(ManualVerification).where(ManualVerification.user_id == user.id,
                                                           ManualVerification.status == "pending")):
        _forget_photo(old)                         # a new request replaces the waiting one
        db.delete(old)
    db.add(ManualVerification(user_id=user.id, student_number=num, image_path=str(path)))
    db.commit()
    return {"sent": True, "manual_status": "pending"}


# ------------------------------------------------------------------ the administrator
def _admin(actor: User):
    if actor.role != "admin":
        raise NotAllowed("Only the administrator checks manual verification requests.")


def admin_list(db, actor: User) -> dict:
    _admin(actor)
    out = {"pending": [], "approved": [], "declined": []}
    for r in db.scalars(select(ManualVerification).order_by(ManualVerification.created_at.desc())):
        u = db.get(User, r.user_id)
        if not u:
            continue
        inst = db.get(Institution, u.institution_id) if u.institution_id else None
        by = db.get(User, r.decided_by) if r.decided_by else None
        out.setdefault(r.status, []).append({
            "id": r.id, "name": u.display_name, "email": u.email, "university": inst.name if inst else "",
            "student_number": r.student_number, "requested_at": r.created_at.isoformat(), "has_photo": bool(r.image_path),
            "note": r.note or "", "decided_at": r.decided_at.isoformat() if r.decided_at else None,
            "decided_by": by.display_name if by else None, "email_verified": bool(u.email_verified)})
    return out


def pending_count(db, actor: User) -> int:
    _admin(actor)
    return db.scalar(select(func.count()).select_from(ManualVerification).where(
        ManualVerification.status == "pending")) or 0


def photo(db, actor: User, request_id: int) -> bytes:
    _admin(actor)
    r = db.get(ManualVerification, request_id)
    if not r or not r.image_path or not Path(r.image_path).exists():
        raise NotFound("No photo for this request (it's deleted once a request is approved).")
    return Path(r.image_path).read_bytes()


def decide(db, actor: User, request_id: int, approve: bool, note: str = "") -> dict:
    _admin(actor)
    r = db.get(ManualVerification, request_id)
    if not r:
        raise NotFound("No such request.")
    u = db.get(User, r.user_id)
    r.status, r.note = ("approved" if approve else "declined"), (note or "").strip()[:300]
    r.decided_at, r.decided_by = now(), actor.id
    if approve:
        u.email_verified = True
        _forget_photo(r)                           # no longer needed
        for t in db.scalars(select(EmailToken).where(EmailToken.user_id == u.id, EmailToken.purpose == "code",
                                                     EmailToken.used_at.is_(None))):
            t.used_at = now()
    db.commit()
    try:                                           # best effort - their mail may be the thing that's filtering us
        from .mailer import send
        if approve:
            send(u.email, "Your NoteSynth account is confirmed",
                 f"Hi {u.display_name},\n\nThe NoteSynth administrator checked your student ID and confirmed your "
                 "account. You can sign in now with your email and password.")
        else:
            send(u.email, "About your NoteSynth verification request",
                 f"Hi {u.display_name},\n\nThe NoteSynth administrator couldn't confirm your account from the student ID "
                 "you sent." + (f" Reason: {r.note}" if r.note else "") + " You can sign in and send a new request.")
    except Exception:
        pass
    return {"status": r.status}


def reconsider(db, actor: User, request_id: int) -> dict:
    _admin(actor)
    r = db.get(ManualVerification, request_id)
    if not r or r.status != "declined":
        raise NotFound("No such declined request.")
    r.status, r.decided_at, r.decided_by = "pending", None, None
    db.commit()
    return {"status": "pending"}

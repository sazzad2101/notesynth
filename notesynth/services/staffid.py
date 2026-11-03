"""
Staff ID card photo for lecturer requests (2 Nov 2026) - required when asking for lecturer access.

Who sees it: only the people who can decide the request - the administrator, and verified lecturers at the same
university. The requester can replace it while waiting. It is deleted as soon as the request is approved (it's no
longer needed); a declined request keeps it, so the administrator can reconsider.

The picture is checked (a real image), turned the right way up, shrunk to at most 1600 px and saved as JPEG under
UPLOAD_DIR/staff_ids. The re-encode drops EXIF data (camera, location). Never shown to students.
"""
import io

from ..config import UPLOAD_DIR
from ..db import User
from . import Invalid, NotAllowed, NotFound

MAX_BYTES = 8 * 1024 * 1024
MAX_SIDE = 1600


def prepare(data: bytes) -> bytes:
    """Check the upload and turn it into the JPEG that will be stored (before the account is created)."""
    from PIL import Image, ImageOps
    if not data:
        raise Invalid("Add a photo of your staff ID card - it's needed to check your request.")
    if len(data) > MAX_BYTES:
        raise Invalid("Use a staff ID photo smaller than 8 MB.")
    try:
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im).convert("RGB")
    except Exception:
        raise Invalid("The staff ID file doesn't look like a picture. Use a JPG, PNG or WEBP photo.")
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=85)
    return out.getvalue()


def store(db, user: User, jpeg: bytes) -> None:
    folder = UPLOAD_DIR / "staff_ids"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{user.id}.jpg"
    path.write_bytes(jpeg)
    user.staff_id_image = str(path)
    db.commit()


def replace(db, user: User, data: bytes) -> dict:
    """The requester adds or changes the photo while the request is waiting (or after a decline)."""
    if user.role != "lecturer" or user.lecturer_status == "approved":
        raise NotAllowed("Only a lecturer request that hasn't been approved needs a staff ID photo.")
    store(db, user, prepare(data))
    return {"has_staff_id": True}


def can_view(actor: User, lec: User) -> bool:
    if actor.role == "admin":
        return True
    return (actor.role == "lecturer" and actor.lecturer_status == "approved" and actor.id != lec.id
            and actor.institution_id == lec.institution_id)


def read(db, actor: User, lecturer_id: int) -> bytes:
    from pathlib import Path
    lec = db.get(User, lecturer_id)
    if not lec or lec.role != "lecturer":
        raise NotFound("No such lecturer request.")
    if not can_view(actor, lec):
        raise NotAllowed("Only the administrator or a verified colleague can see this.")
    p = Path(lec.staff_id_image or "")
    if not lec.staff_id_image or not p.exists():
        raise NotFound("No staff ID photo.")
    return p.read_bytes()


def forget(db, user: User) -> None:
    """Delete the photo (after approval)."""
    from pathlib import Path
    if user.staff_id_image:
        try:
            Path(user.staff_id_image).unlink(missing_ok=True)
        except OSError:
            pass
        user.staff_id_image = ""
        db.commit()

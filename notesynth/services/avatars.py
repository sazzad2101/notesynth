"""
Profile pictures. The picture is checked (a real image), cropped to a centred square, resized to 256 x 256 and
saved as JPEG under UPLOAD_DIR/avatars - whatever was uploaded (even a 12 MB phone photo) becomes ~20 KB.
EXIF data (camera, location) is dropped by the re-encode. Shown to the user in their own sidebar and profile.
"""
import io
from pathlib import Path

from ..config import UPLOAD_DIR
from ..db import User
from . import Invalid, NotFound

MAX_BYTES = 8 * 1024 * 1024
SIZE = 256


def save(db, user: User, data: bytes) -> dict:
    from PIL import Image, ImageOps
    if not data:
        raise Invalid("That file is empty.")
    if len(data) > MAX_BYTES:
        raise Invalid("Use a picture smaller than 8 MB.")
    try:
        im = Image.open(io.BytesIO(data))
        im = ImageOps.exif_transpose(im).convert("RGB")      # phone photos: the right way up
    except Exception:
        raise Invalid("That doesn't look like a picture. Use a JPG, PNG or WEBP.")
    im = ImageOps.fit(im, (SIZE, SIZE), Image.LANCZOS)
    folder = UPLOAD_DIR / "avatars"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{user.id}.jpg"
    im.save(path, "JPEG", quality=86)
    user.avatar, user.avatar_v = str(path), (user.avatar_v or 0) + 1
    db.commit()
    return {"has_avatar": True, "avatar_v": user.avatar_v}


def remove(db, user: User) -> dict:
    if user.avatar:
        try:
            Path(user.avatar).unlink(missing_ok=True)
        except OSError:
            pass
    user.avatar, user.avatar_v = "", (user.avatar_v or 0) + 1
    db.commit()
    return {"has_avatar": False, "avatar_v": user.avatar_v}


def read(user: User) -> bytes:
    if not user.avatar or not Path(user.avatar).exists():
        raise NotFound("No profile picture.")
    return Path(user.avatar).read_bytes()

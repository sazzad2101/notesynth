"""
Two-step verification with an authenticator app (Google Authenticator, Microsoft
Authenticator, 1Password, ...), plus recovery codes and short single-use codes.

Plain English: when 2FA is on, signing in needs the password AND the 6-digit code the
phone app shows. The code changes every 30 seconds and is computed from a secret shared
once (by scanning a QR code) - the standard TOTP method, RFC 6238. If the phone is lost,
one of 8 one-time recovery codes works instead.

Implemented directly from RFC 6238 / RFC 4226 (checked against the RFC's own test values
in tests/test_security.py). The secret is stored encrypted (Fernet, key derived from
JWT_SECRET); recovery and one-time codes are stored only as hashes.
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from datetime import timedelta
from urllib.parse import quote

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select

from ..config import JWT_SECRET
from ..db import OneTimeCode, RecoveryCode, TotpSecret, User, now
from . import Invalid, NotAllowed

PERIOD, DIGITS, ISSUER = 30, 6, "NoteSynth"


# ------------------------------------------------------------------ RFC 4226 / 6238
def hotp(secret_b32: str, counter: int, digits: int = DIGITS, algo=hashlib.sha1) -> str:
    key = base64.b32decode(secret_b32.upper() + "=" * (-len(secret_b32) % 8))
    mac = hmac.new(key, struct.pack(">Q", counter), algo).digest()
    off = mac[-1] & 0x0F
    code = (struct.unpack(">I", mac[off:off + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


def totp(secret_b32: str, at: float | None = None, digits: int = DIGITS, algo=hashlib.sha1) -> str:
    return hotp(secret_b32, int((time.time() if at is None else at) // PERIOD), digits, algo)


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def otpauth_uri(secret_b32: str, email: str) -> str:
    label = quote(f"{ISSUER}:{email}")
    return f"otpauth://totp/{label}?secret={secret_b32}&issuer={ISSUER}&digits={DIGITS}&period={PERIOD}"


# ------------------------------------------------------------------ storage helpers
def _fernet() -> Fernet:
    key = hashlib.sha256((JWT_SECRET + "|totp").encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def _hash(code: str) -> str:
    return hashlib.sha256(("notesynth|" + code.strip().upper().replace("-", "").replace(" ", "")).encode()).hexdigest()


def _clean(code: str) -> str:
    return (code or "").strip().replace(" ", "").replace("-", "")


# ------------------------------------------------------------------ 2FA lifecycle
def status(db, user: User) -> dict:
    t = db.get(TotpSecret, user.id)
    left = db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id, RecoveryCode.used_at.is_(None)).count()
    return {"totp_enabled": bool(t and t.enabled), "recovery_codes_left": left if (t and t.enabled) else 0}


def start(db, user: User) -> dict:
    """Make a new secret (not active until confirmed with a code from the app)."""
    t = db.get(TotpSecret, user.id)
    if t and t.enabled:
        raise Invalid("Two-step verification is already on. Turn it off first to set up a new phone.")
    secret = new_secret()
    if t is None:
        t = TotpSecret(user_id=user.id, secret_enc="")
        db.add(t)
    t.secret_enc, t.enabled, t.last_step = _fernet().encrypt(secret.encode()).decode(), False, 0
    db.commit()
    return {"secret": secret, "uri": otpauth_uri(secret, user.email)}


def _secret(t: TotpSecret) -> str:
    try:
        return _fernet().decrypt(t.secret_enc.encode()).decode()
    except InvalidToken:
        raise NotAllowed("Two-step verification can't be read (the server key changed). Ask the admin to reset it.")


def _check_totp(db, t: TotpSecret, code: str) -> bool:
    """Accept the current 30-second code or the one either side (clock drift); never the same one twice."""
    code = _clean(code)
    if not (code.isdigit() and len(code) == DIGITS):
        return False
    secret, step = _secret(t), int(time.time() // PERIOD)
    for s in (step - 1, step, step + 1):
        if s > t.last_step and hmac.compare_digest(hotp(secret, s), code):
            t.last_step = s
            db.commit()
            return True
    return False


def confirm(db, user: User, code: str) -> list[str]:
    """Turn 2FA on once the app shows a matching code. Returns the 8 recovery codes (shown once)."""
    t = db.get(TotpSecret, user.id)
    if not t:
        raise Invalid("Start the set-up first.")
    if t.enabled:
        raise Invalid("Two-step verification is already on.")
    if not _check_totp(db, t, code):
        raise Invalid("That code doesn't match. Check the time on your phone and try the newest code.")
    t.enabled, t.enabled_at = True, now()
    db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).delete()
    codes = []
    for _ in range(8):
        c = secrets.token_hex(5).upper()
        codes.append(f"{c[:5]}-{c[5:]}")
        db.add(RecoveryCode(user_id=user.id, code_hash=_hash(c)))
    db.commit()
    return codes


def verify(db, user: User, code: str) -> bool:
    """Second step at sign-in: a code from the app, or an unused recovery code (used up)."""
    t = db.get(TotpSecret, user.id)
    if not (t and t.enabled):
        return True
    if _check_totp(db, t, code):
        return True
    h = _hash(code or "")
    rc = db.scalar(select(RecoveryCode).where(RecoveryCode.user_id == user.id, RecoveryCode.code_hash == h,
                                              RecoveryCode.used_at.is_(None)))
    if rc:
        rc.used_at = now()
        db.commit()
        return True
    return False


def disable(db, user: User, code: str) -> None:
    if not status(db, user)["totp_enabled"]:
        raise Invalid("Two-step verification is already off.")
    if not verify(db, user, code):
        raise NotAllowed("That code doesn't match.")
    db.query(TotpSecret).filter(TotpSecret.user_id == user.id).delete()
    db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).delete()
    db.commit()


def is_enabled(db, user: User) -> bool:
    t = db.get(TotpSecret, user.id)
    return bool(t and t.enabled)


# ------------------------------------------------------------------ single-use codes
def issue_code(db, user: User, purpose: str, minutes: int = 5) -> str:
    code = secrets.token_urlsafe(24)
    db.add(OneTimeCode(code_hash=_hash(code), user_id=user.id, purpose=purpose,
                       expires_at=now() + timedelta(minutes=minutes)))
    db.commit()
    return code


def redeem_code(db, code: str, purpose: str, consume: bool = True) -> User:
    oc = db.get(OneTimeCode, _hash(code or ""))
    if not oc or oc.used or oc.purpose != purpose:
        raise NotAllowed("This link has expired or was already used. Start again from NoteSynth.")
    exp = oc.expires_at if oc.expires_at.tzinfo else oc.expires_at.replace(tzinfo=now().tzinfo)
    if exp < now():
        raise NotAllowed("This link has expired. Start again from NoteSynth.")
    if consume:
        oc.used = True
        db.commit()
    return db.get(User, oc.user_id)

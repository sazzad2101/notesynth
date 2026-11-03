"""
Email links for accounts: confirm your email address, and forgot password.

  Confirm  - sent at sign-up (link valid 3 days). Following it marks the address confirmed. With
             REQUIRE_EMAIL_VERIFICATION on (the deployed site), an unconfirmed account can't sign in yet and can ask
             for the link again. Locally it is off, so the demo works without an email server.
  Reset    - "Forgot password?" sends a link (valid 1 hour, works once). The reply is the same whether or not the
             address has an account, so nobody can use it to find out who is on NoteSynth. Setting a new password
             signs the account out everywhere (older sign-ins stop working).
Only a SHA-256 hash of each token is stored. At most 3 emails of each kind per account per hour.
"""
import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import func, select

from .. import config
from ..db import EmailToken, User, now
from . import Invalid, NotAllowed
from .mailer import send

HOURS = {"verify": 72, "reset": 1}
PER_HOUR = 3


def _hash(tok):
    return hashlib.sha256(tok.encode()).hexdigest()


def _naive(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def _issue(db, user: User, purpose: str) -> str | None:
    since = now() - timedelta(hours=1)
    recent = db.scalar(select(func.count()).select_from(EmailToken).where(
        EmailToken.user_id == user.id, EmailToken.purpose == purpose, EmailToken.created_at >= since))
    if recent >= PER_HOUR:
        return None
    tok = secrets.token_urlsafe(32)
    db.add(EmailToken(user_id=user.id, purpose=purpose, token_hash=_hash(tok),
                      expires_at=now() + timedelta(hours=HOURS[purpose])))
    db.commit()
    return tok


def _link(param, tok):
    return f"{config.UI_URL.rstrip('/')}/?{param}={tok}"


def _result(link):
    """What the API returns. The link itself only while testing locally without an email server."""
    out = {"sent": True}
    if config.DEV_SHOW_EMAIL_LINKS and link:
        out["dev_link"] = link
    return out


# ---------------------------------------------------------------- confirm the email address
def send_verification(db, user: User) -> dict:
    if user.email_verified:
        return {"sent": False, "already": True}
    tok = _issue(db, user, "verify")
    if not tok:
        raise Invalid("We've sent a few links already. Check your inbox (and spam), or try again in an hour.")
    link = _link("verify", tok)
    send(user.email, "Confirm your email for NoteSynth",
         f"Hi {user.display_name},\n\nPlease confirm this is your email address. The link works for 3 days.",
         "Confirm my email", link)
    return _result(link)


def resend_verification(db, email: str) -> dict:
    u = db.scalar(select(User).where(User.email == (email or "").strip().lower()))
    if u and not u.email_verified:
        try:
            r = send_verification(db, u)
            return {"sent": True, **({"dev_link": r["dev_link"]} if "dev_link" in r else {})}
        except Invalid:
            pass
    return {"sent": True}                                   # same answer either way


def _use(db, tok: str, purpose: str) -> EmailToken:
    row = db.scalar(select(EmailToken).where(EmailToken.token_hash == _hash(tok or ""), EmailToken.purpose == purpose))
    if not row or row.used_at is not None or _naive(row.expires_at) < _naive(now()):
        raise Invalid("This link has expired or was already used. Ask for a new one.")
    return row


def verify(db, tok: str) -> User:
    row = _use(db, tok, "verify")
    u = db.get(User, row.user_id)
    u.email_verified = True
    row.used_at = now()
    db.commit()
    return u


# ---------------------------------------------------------------- forgot password
def request_reset(db, email: str) -> dict:
    u = db.scalar(select(User).where(User.email == (email or "").strip().lower()))
    link = None
    if u:
        tok = _issue(db, u, "reset")
        if tok:
            link = _link("reset", tok)
            send(u.email, "Reset your NoteSynth password",
                 f"Hi {u.display_name},\n\nSomeone (hopefully you) asked to reset your NoteSynth password. The link "
                 "works for 1 hour, once. If you didn't ask, ignore this email - your password stays the same.",
                 "Choose a new password", link)
    return _result(link)                                     # the same reply whether or not the account exists


def check_reset(db, tok: str) -> dict:
    row = _use(db, tok, "reset")
    u = db.get(User, row.user_id)
    return {"email": u.email}


def reset_password(db, tok: str, new_password: str) -> User:
    from .auth import hash_password
    if len(new_password or "") < 8:
        raise Invalid("Use a password of at least 8 characters.")
    row = _use(db, tok, "reset")
    u = db.get(User, row.user_id)
    u.password_hash = hash_password(new_password)
    u.password_changed_at = now()
    u.email_verified = True                                  # they just proved they can read this inbox
    for other in db.scalars(select(EmailToken).where(EmailToken.user_id == u.id, EmailToken.purpose == "reset",
                                                     EmailToken.used_at.is_(None))):
        other.used_at = now()
    db.commit()
    return u


def change_password(db, user: User, current: str, new_password: str) -> None:
    from .auth import check_password, hash_password
    if not check_password(current or "", user.password_hash):
        raise NotAllowed("Your current password isn't right.")
    if len(new_password or "") < 8:
        raise Invalid("Use a password of at least 8 characters.")
    user.password_hash = hash_password(new_password)
    user.password_changed_at = now()
    db.commit()

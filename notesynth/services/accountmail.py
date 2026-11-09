"""
Account emails: confirm your email address (a 6-digit code, 6 Nov), and forgot password (a link).

  Code     - 6 Nov 2026: with REQUIRE_EMAIL_VERIFICATION on (the real server), sign-up stops at "Enter the code we
             emailed you". The code has 6 digits, works for 15 minutes, once; 5 wrong tries cancel it (ask for a new
             one). Signing in to an unconfirmed account sends a fresh code and opens the same page.
  Confirm  - (the older link, kept so links already sent still work) valid 3 days. Following it marks the address confirmed. With
             REQUIRE_EMAIL_VERIFICATION on (the deployed site), an unconfirmed account can't sign in yet and can ask
             for the link again. Locally it is off, so the demo works without an email server.
  Reset    - "Forgot password?" sends a link (valid 1 hour, works once). The reply is the same whether or not the
             address has an account, so nobody can use it to find out who is on NoteSynth. Setting a new password
             signs the account out everywhere (older sign-ins stop working).
Only a SHA-256 hash of each token is stored. At most 3 emails of each kind per account per hour.
"""
import hashlib
import secrets
import sys
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from .. import config
from ..db import EmailToken, User, now
from . import Invalid, NotAllowed
from .mailer import send

HOURS = {"verify": 72, "reset": 1}
PER_HOUR = 3
CODE_MINUTES = 15
CODES_PER_HOUR = 5
CODE_TRIES = 5          # wrong tries before the code stops working


def origin(ip: str = "", user_agent: str = "") -> dict:
    """6 Nov: who asked for this email - the API passes it in; the time is taken now, at the request."""
    return {"ip": ip or "", "ua": user_agent or "", "when": datetime.now(timezone.utc)}


def _deliver(to, subject, body, button="", link="", code="", ctx=None):
    """Send, with "Where this request came from" (time in UTC, IP, device, approximate location and map) when ctx
    is given. On the real server (SMTP) it's sent in the background, so looking up the location and drawing the map
    never slows the page down; otherwise (outbox, tests) right away."""
    def job():
        info = None
        if ctx is not None:
            from .requestinfo import describe
            info = describe(ctx.get("ip", ""), ctx.get("ua", ""), ctx.get("when"))
        try:
            send(to, subject, body, button, link, code=code, origin=info)
        except Exception as e:                        # background: nobody to tell but the server log
            print(f"NoteSynth: email to {to} failed: {type(e).__name__}: {e}", file=sys.stderr)
            if not background:
                raise
    background = config.MAIL_MODE == "smtp"
    if background:
        threading.Thread(target=job, daemon=True).start()
    else:
        job()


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


# ---------------------------------------------------------------- confirm the email address with a code (6 Nov)
def _code_key(user_id: int, code: str) -> str:
    """First 48 characters of the stored value: a keyed hash of (account, code). The last 16 are random, so the
    same code sent twice never clashes in the database."""
    return hashlib.sha256(f"{user_id}:{code}:{config.JWT_SECRET}".encode()).hexdigest()[:48]


def _open_codes(db, user: User):
    return list(db.scalars(select(EmailToken).where(EmailToken.user_id == user.id, EmailToken.purpose == "code",
                                                    EmailToken.used_at.is_(None))))


def has_live_code(db, user: User) -> bool:
    return any(_naive(r.expires_at) > _naive(now()) for r in _open_codes(db, user))


def send_code(db, user: User, ctx: dict | None = None) -> dict:
    """Email a new 6-digit code (older unused codes stop working). ctx: origin() of the request."""
    if user.email_verified:
        return {"sent": False, "already": True}
    since = now() - timedelta(hours=1)
    recent = db.scalar(select(func.count()).select_from(EmailToken).where(
        EmailToken.user_id == user.id, EmailToken.purpose == "code", EmailToken.created_at >= since))
    if recent >= CODES_PER_HOUR:
        raise Invalid("We've sent a few codes already. Check your inbox (and spam), or try again in an hour.")
    for r in _open_codes(db, user):
        r.used_at = now()
    code = f"{secrets.randbelow(10 ** 6):06d}"
    db.add(EmailToken(user_id=user.id, purpose="code", token_hash=_code_key(user.id, code) + secrets.token_hex(8),
                      expires_at=now() + timedelta(minutes=CODE_MINUTES)))
    db.commit()
    _deliver(user.email, f"{code} is your NoteSynth code",
             f"Hi {user.display_name},\n\nYour NoteSynth confirmation code is {code}.\n\nType it on the sign-up page "
             f"to finish creating your account. It works for {CODE_MINUTES} minutes, once. If you didn't sign up for "
             "NoteSynth, you can ignore this email.", code=code, ctx=ctx)
    out = {"sent": True}
    if config.DEV_SHOW_EMAIL_LINKS:              # testing on this computer without an email server
        out["dev_code"] = code
    return out


def resend_code(db, email: str, ctx: dict | None = None) -> dict:
    """The same answer whether or not the address has an unconfirmed account."""
    u = db.scalar(select(User).where(User.email == (email or "").strip().lower()))
    if u and not u.email_verified:
        try:
            r = send_code(db, u, ctx)
            return {"sent": True, **({"dev_code": r["dev_code"]} if "dev_code" in r else {})}
        except Invalid as e:
            if "few codes" in str(e):
                raise
    return {"sent": True}


def verify_code(db, email: str, code: str) -> User:
    from . import limits as LIM
    email = (email or "").strip().lower()
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    LIM.check("code-email", email, "Too many wrong codes.")
    u = db.scalar(select(User).where(User.email == email))
    if u and u.email_verified:
        return u
    rows = [r for r in (_open_codes(db, u) if u else []) if _naive(r.expires_at) > _naive(now())]
    hit = next((r for r in rows if len(code) == 6 and r.token_hash.startswith(_code_key(u.id, code))), None)
    if not hit:
        LIM.note("code-email", email)
        try:
            LIM.check("code-email", email)
        except LIM.TooMany:                      # 5 wrong tries: this code is finished (a new code starts afresh)
            for r in rows:
                r.used_at = now()
            db.commit()
            LIM.forget("code-email", email)
            raise Invalid("Too many wrong tries - that code no longer works. Press \"Send a new code\".")
        if not rows:
            raise Invalid("That code has expired. Press \"Send a new code\".")
        raise Invalid("That code isn't right. Check the newest email from NoteSynth.")
    hit.used_at = now()
    u.email_verified = True
    db.commit()
    LIM.forget("code-email", email)
    return u


# ---------------------------------------------------------------- forgot password
def request_reset(db, email: str, ctx: dict | None = None) -> dict:
    u = db.scalar(select(User).where(User.email == (email or "").strip().lower()))
    link = None
    if u:
        tok = _issue(db, u, "reset")
        if tok:
            link = _link("reset", tok)
            _deliver(u.email, "Reset your NoteSynth password",
                     f"Hi {u.display_name},\n\nSomeone (hopefully you) asked to reset your NoteSynth password. The "
                     "link works for 1 hour, once. If you didn't ask, ignore this email - your password stays the same.",
                     "Choose a new password", link, ctx=ctx)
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
    from .sessions import end_all
    end_all(db, u, "Password reset by email")      # 10 Nov: every device is signed out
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

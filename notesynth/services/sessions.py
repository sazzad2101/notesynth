"""
Devices and sign-in history (10 Nov 2026) - Profile & security -> Devices.

Every sign-in is recorded as a session: which device (browser, system, Phone / Tablet / Computer), the IP address
and its approximate place, the device's own time zone, when it signed in and when it was last active. The sign-in
token carries the session's random id (sid), so ending a session signs that device out on its very next request.
  - Signed in:        the devices signed in now; "Sign out" on any other device, or "Sign out all other devices".
  - Failed attempts:  sign-ins to this account that didn't get through, and where they stopped: wrong password,
                      the "I'm not a robot" check, wrong two-step code, stopped at two-step verification (right
                      password, no code), wrong email code, passkey not accepted, blocked after too many tries.
A sign-in from a device this account hasn't used before (a browser without its NoteSynth device cookie) gets an
email with the time (UTC), IP, device, approximate place and a map - not for the very first sign-in.

Sign out ends the session on the server. Changing the password ends every other session; a password reset by email
ends all of them. Ended sessions are listed for 30 days; everything is deleted after 90 days.
"""
import hashlib
import secrets
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from ..db import LoginFailure, LoginSession, SessionLocal, User, now
from . import NotFound

TOKEN_DAYS = 7
SEEN_EVERY = timedelta(minutes=2)          # "last active" is written at most this often (not on every click)
MERGE = timedelta(minutes=10)              # the same failure again from the same device: one row, counted
SHOW_DAYS, KEEP_DAYS = 30, 90
STAGES = {
    "password": "Wrong password",
    "robot": "Stopped at the \"I'm not a robot\" check",
    "blocked": "Blocked - too many wrong passwords",
    "2fa_wrong": "Wrong two-step code",
    "2fa_blocked": "Blocked - too many wrong two-step codes",
    "2fa_stopped": "Stopped at two-step verification (right password, no code entered)",
    "email_wrong": "Wrong email confirmation code",
    "email_stopped": "Stopped at email confirmation (right password, code not entered)",
    "passkey": "Passkey not accepted",
}
PENDING_FOR = {"2fa_stopped": timedelta(minutes=5),         # the two-step ticket lasts 5 minutes
               "email_stopped": timedelta(minutes=30)}
METHODS = {"password": "Password", "2fa": "Password + two-step code", "passkey": "Passkey",
           "email_code": "Email code", "email_link": "Email link", "signup": "New account"}
PLACE = None                               # ip -> place text; tests put a stand-in here (None: requestinfo.place_of)
NEW_DEVICE_MAIL = None                     # (user, ctx) -> None; tests put a stand-in here


def context(ip: str = "", ua: str = "", tz: str = "", device_key: str = "") -> dict:
    """Who is signing in: the request's IP, browser, the device's time zone and its device cookie."""
    return {"ip": (ip or "")[:64], "ua": (ua or "")[:500], "tz": (tz or "")[:64],
            "key": hashlib.sha256(device_key.encode()).hexdigest()[:40] if device_key else "",
            "when": datetime.now(timezone.utc)}


def _describe(ctx: dict) -> dict:
    from .requestinfo import device_from_ua, device_type
    return {"ip": ctx.get("ip", ""), "user_agent": ctx.get("ua", ""), "device": device_from_ua(ctx.get("ua", ""))[:120],
            "device_type": device_type(ctx.get("ua", "")), "time_zone": _valid_tz(ctx.get("tz", ""))}


def _valid_tz(tz: str) -> str:
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(tz)
        return tz
    except Exception:
        return ""


def _naive(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def _fill_place(model, row_id: int, ip: str):
    """Look the IP's place up in the background, so signing in never waits for it."""
    def job():
        try:
            if PLACE is not None:
                place = PLACE(ip)
            else:
                from .requestinfo import place_of
                place = place_of(ip)
            if not place:
                return
            s = SessionLocal()
            try:
                row = s.get(model, row_id)
                if row is not None:
                    row.place = place[:200]
                    s.commit()
            finally:
                s.close()
        except Exception:
            pass
    if PLACE is not None:              # tests: at once
        job()
    else:
        threading.Thread(target=job, daemon=True).start()


# ------------------------------------------------------------------ signing in and out
def start(db, user: User, ctx: dict | None = None, method: str = "password") -> str:
    """Record a new signed-in device and return its sign-in token."""
    from .auth import make_token
    ctx = ctx or context()
    first = not db.scalar(select(func.count()).select_from(LoginSession).where(LoginSession.user_id == user.id))
    known = bool(ctx.get("key")) and bool(db.scalar(select(LoginSession.id).where(
        LoginSession.user_id == user.id, LoginSession.device_key == ctx["key"]).limit(1)))
    t = now()
    s = LoginSession(user_id=user.id, sid=secrets.token_hex(16), device_key=ctx.get("key", ""), method=method,
                     ip_last=ctx.get("ip", ""), created_at=t, last_seen_at=t, expires_at=t + timedelta(days=TOKEN_DAYS),
                     **_describe(ctx))
    db.add(s)
    db.commit()
    _fill_place(LoginSession, s.id, s.ip)
    if not first and not known and method != "signup":
        new_device_email(user, ctx)
    return make_token(user, s.sid)


def renew(db, user: User, sid: str) -> str:
    """A fresh token for the same session (after a password change on this device)."""
    from .auth import make_token
    return make_token(user, sid)


def check(db, user: User, sid: str, ip: str = "") -> LoginSession:
    """The session behind a token: refused if it was ended. Notes 'last active' (now and then)."""
    from . import NotAllowed
    s = db.scalar(select(LoginSession).where(LoginSession.sid == (sid or ""), LoginSession.user_id == user.id)) \
        if sid else None
    if s is None or s.ended_at is not None or _naive(s.expires_at) < _naive(now()):
        raise NotAllowed("Please sign in again.")
    t = now()
    if _naive(t) - _naive(s.last_seen_at) >= SEEN_EVERY or (ip and ip != s.ip_last and not ip.startswith("127.")):
        s.last_seen_at = t
        if ip and not ip.startswith("127.") and ip != "::1":
            s.ip_last = ip[:64]
        db.commit()
    return s


def _end(s: LoginSession, reason: str):
    if s.ended_at is None:
        s.ended_at, s.end_reason = now(), reason[:80]


def end_current(db, user: User, sid: str):
    s = db.scalar(select(LoginSession).where(LoginSession.sid == sid, LoginSession.user_id == user.id))
    if s:
        _end(s, "Signed out")
        db.commit()


def end_one(db, user: User, session_id: int, current_sid: str = "") -> dict:
    s = db.get(LoginSession, session_id)
    if not s or s.user_id != user.id or s.ended_at is not None:
        raise NotFound("That device isn't signed in any more.")
    _end(s, "Signed out" if s.sid == current_sid else "Signed out from another device")
    db.commit()
    return {"ended": True, "current": s.sid == current_sid}


def end_others(db, user: User, keep_sid: str, reason: str = "Signed out from another device") -> int:
    n = 0
    for s in db.scalars(select(LoginSession).where(LoginSession.user_id == user.id, LoginSession.ended_at.is_(None),
                                                   LoginSession.sid != (keep_sid or ""))):
        _end(s, reason)
        n += 1
    db.commit()
    return n


def end_all(db, user: User, reason: str) -> int:
    return end_others(db, user, "", reason)


# ------------------------------------------------------------------ failed attempts
def failed(db, user: User | None, stage: str, ctx: dict | None = None):
    """Record a sign-in to this account that didn't get through. Nothing is recorded for an address with no
    account (nobody could see it)."""
    if user is None or stage not in STAGES:
        return
    ctx = ctx or context()
    d = _describe(ctx)
    t = now()
    last = db.scalar(select(LoginFailure).where(LoginFailure.user_id == user.id, LoginFailure.stage == stage,
                                                LoginFailure.pending.is_(False), LoginFailure.ip == d["ip"],
                                                LoginFailure.user_agent == d["user_agent"])
                     .order_by(LoginFailure.last_at.desc()).limit(1))
    if last is not None and _naive(t) - _naive(last.last_at) <= MERGE:
        last.count += 1
        last.last_at = t
        db.commit()
        return
    row = LoginFailure(user_id=user.id, stage=stage, created_at=t, last_at=t, **d)
    db.add(row)
    db.commit()
    _fill_place(LoginFailure, row.id, row.ip)


def waiting(db, user: User, stage: str, ctx: dict | None = None) -> int:
    """A sign-in that got past the password and now waits at a later step (two-step code, email code). It shows as
    'stopped at ...' if that step isn't finished before it expires. Returns the row id."""
    d = _describe(ctx or context())
    t = now()
    row = LoginFailure(user_id=user.id, stage=stage, pending=True, created_at=t, last_at=t, **d)
    db.add(row)
    db.commit()
    _fill_place(LoginFailure, row.id, row.ip)
    return row.id


def passed(db, user: User, stage: str, row_id: int | None = None):
    """The later step was finished: that waiting sign-in wasn't a failure after all."""
    q = db.query(LoginFailure).filter(LoginFailure.user_id == user.id, LoginFailure.stage == stage,
                                      LoginFailure.pending.is_(True))
    if row_id:
        q = q.filter(LoginFailure.id == row_id)
    q.delete(synchronize_session=False)
    db.commit()


# ------------------------------------------------------------------ what the account owner sees
def _iso(dt):
    if dt is None:
        return None
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).isoformat()


def _tz_text(tz: str, when) -> str:
    if not tz:
        return ""
    try:
        from zoneinfo import ZoneInfo
        off = (when if when.tzinfo else when.replace(tzinfo=timezone.utc)).astimezone(ZoneInfo(tz)).utcoffset()
        mins = int(off.total_seconds() // 60)
        sign = "+" if mins >= 0 else "-"
        h, m = divmod(abs(mins), 60)
        return f"{tz} (UTC{sign}{h}" + (f":{m:02d}" if m else "") + ")"
    except Exception:
        return tz


def _cleanup(db, user: User):
    cut = now() - timedelta(days=KEEP_DAYS)
    db.query(LoginSession).filter(LoginSession.user_id == user.id, LoginSession.ended_at.is_not(None),
                                  LoginSession.ended_at < cut).delete(synchronize_session=False)
    db.query(LoginSession).filter(LoginSession.user_id == user.id, LoginSession.expires_at < cut) \
        .delete(synchronize_session=False)
    db.query(LoginFailure).filter(LoginFailure.user_id == user.id, LoginFailure.last_at < cut) \
        .delete(synchronize_session=False)
    db.commit()


def listing(db, user: User, current_sid: str = "") -> dict:
    """{"active": [...], "ended": [...]} - the devices signed in now (this one first) and those that ended in the
    last 30 days."""
    _cleanup(db, user)
    t = _naive(now())
    since = t - timedelta(days=SHOW_DAYS)
    active, ended = [], []
    for s in db.scalars(select(LoginSession).where(LoginSession.user_id == user.id)
                        .order_by(LoginSession.last_seen_at.desc())):
        expired = _naive(s.expires_at) < t
        row = {"id": s.id, "current": s.sid == current_sid and not s.ended_at and not expired,
               "device": s.device or "Unknown device", "device_type": s.device_type or "Unknown",
               "ip": s.ip_last or s.ip, "first_ip": s.ip, "place": s.place,
               "time_zone": _tz_text(s.time_zone, s.last_seen_at), "method": METHODS.get(s.method, s.method),
               "signed_in": _iso(s.created_at), "last_active": _iso(s.last_seen_at)}
        if s.ended_at is None and not expired:
            active.append(row)
        else:
            end = s.ended_at or s.expires_at
            if _naive(end) >= since:
                ended.append({**row, "ended": _iso(end), "how": s.end_reason or "Expired (7 days)"})
    active.sort(key=lambda r: not r["current"])
    ended.sort(key=lambda r: r["ended"], reverse=True)
    return {"active": active, "ended": ended[:50]}


def failures(db, user: User) -> list[dict]:
    """Failed sign-ins of the last 30 days, newest first. A sign-in still waiting at a later step isn't shown until
    that step has expired (then it's 'stopped at ...')."""
    _cleanup(db, user)
    t = _naive(now())
    out = []
    for f in db.scalars(select(LoginFailure).where(LoginFailure.user_id == user.id,
                                                   LoginFailure.last_at >= now() - timedelta(days=SHOW_DAYS))
                        .order_by(LoginFailure.last_at.desc()).limit(200)):
        if f.pending and t - _naive(f.created_at) < PENDING_FOR.get(f.stage, timedelta(0)):
            continue                                     # still in progress
        out.append({"id": f.id, "what": STAGES.get(f.stage, f.stage), "stage": f.stage, "count": f.count,
                    "ip": f.ip, "place": f.place, "device": f.device or "Unknown device",
                    "device_type": f.device_type or "Unknown", "time_zone": _tz_text(f.time_zone, f.created_at),
                    "first": _iso(f.created_at), "last": _iso(f.last_at)})
    return out


# ------------------------------------------------------------------ "new sign-in" email
def new_device_email(user: User, ctx: dict):
    from . import limits as LIM
    if NEW_DEVICE_MAIL is not None:
        NEW_DEVICE_MAIL(user, ctx)
        return
    try:
        LIM.take("newdevice-user", user.id)              # at most a few a day, so it can't flood an inbox
    except LIM.TooMany:
        return
    from .accountmail import _deliver, origin
    o = origin(ctx.get("ip", ""), ctx.get("ua", ""))
    try:
        _deliver(user.email, "New sign-in to your NoteSynth account",
                 f"Hi {user.display_name},\n\nYour NoteSynth account was just signed in on a device it hasn't been "
                 "used on before. The details are below.\n\nIf this was you, you don't need to do anything.\n\n"
                 "If it wasn't you: sign in, open Profile & security -> Devices, press Sign out next to that device, "
                 "and then change your password.", ctx=o)
    except Exception:
        pass                                              # an email problem never stops a sign-in

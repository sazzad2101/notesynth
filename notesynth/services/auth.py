"""Sign-up, sign-in and login tokens.

Universities are recognised by email domain: a student at APU signs up with an
@mail.apu.edu.my address and is placed in APU automatically. A domain NoteSynth
doesn't know yet is looked up in the world list of universities (services/worldunis.py,
30 Oct) and that university is added; a domain in neither is refused and goes to the
admin's review queue - that is the tenancy boundary.
Lecturer accounts start as "pending" until approved.
"""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from sqlalchemy import func, select

from ..config import JWT_SECRET
from ..db import Institution, User, now
from . import Invalid, NotAllowed, NotFound

TOKEN_DAYS = 7


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def check_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def institution_for_email(db, email: str):
    """Longest registered domain that the address ends with (mail.apu.edu.my matches apu.edu.my).
    A university can have several domains (apu.edu.my and apiit.edu.my)."""
    domain = email.rsplit("@", 1)[-1].lower()
    best, best_len = None, -1
    for inst in db.scalars(select(Institution)):
        for d in inst.domains():
            if (domain == d or domain.endswith("." + d)) and len(d) > best_len:
                best, best_len = inst, len(d)
    return best


def domain_owner(db, domain: str, except_id: int | None = None):
    """The university that already has exactly this domain (main or extra), if any."""
    domain = domain.lower()
    for inst in db.scalars(select(Institution)):
        if inst.id != except_id and domain in inst.domains():
            return inst
    return None


def institution_for_signup(db, email: str):
    """The university a new account belongs to: a registered one, or else one from the world list, which is added
    now (with all its domains) - automatic grouping, 30 Oct. None if the domain is in neither."""
    inst = institution_for_email(db, email)
    if inst is not None:
        return inst
    from . import worldunis
    hit = worldunis.find(email)
    if hit is None:
        return None
    others = [d for d in hit["domains"] if d != hit["domain"] and not domain_owner(db, d)]
    # the same university may already be on NoteSynth under another of its domains (APU has apu.edu.my and
    # apiit.edu.my) or under the same name: then this domain is added to it, not a second copy of it
    owners = {o.id: o for o in (domain_owner(db, d) for d in hit["domains"]) if o is not None}
    same = (next(iter(owners.values())) if len(owners) == 1 else
            db.scalar(select(Institution).where(func.lower(Institution.name) == hit["name"].lower())))
    if same is not None:
        same.extra_domains = " ".join(dict.fromkeys(same.domains()[1:] + [hit["domain"]] + others))
        inst = same
    else:
        inst = Institution(name=hit["name"][:200], email_domain=hit["domain"], extra_domains=" ".join(others),
                           country=(hit["country"] or "")[:100], source="world")
        db.add(inst)
    from ..db import DomainRequest
    for r in db.scalars(select(DomainRequest).where(DomainRequest.status == "pending")):
        if any(r.domain == d or r.domain.endswith("." + d) for d in [hit["domain"]] + others):
            r.status = "added"
    db.commit()
    return inst


def _note_unknown_domain(db, email):
    """Remember a sign-up attempt from an unregistered domain, for the admin's Universities review queue."""
    from ..db import DomainRequest
    domain = email.rsplit("@", 1)[-1].lower()[:253]
    r = db.get(DomainRequest, domain) or DomainRequest(domain=domain, attempts=0)
    r.attempts, r.last_at = (r.attempts or 0) + 1, now()
    db.merge(r); db.commit()


def signup(db, email: str, name: str, password: str, role: str = "student",
           department: str = "", profile_url: str = "", teaches: str = "") -> User:
    email = email.strip().lower()
    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        raise Invalid("That doesn't look like an email address.")
    if len(password) < 8:
        raise Invalid("Use a password of at least 8 characters.")
    if not name.strip():
        raise Invalid("Please give your name.")
    if role not in ("student", "lecturer"):
        raise Invalid("Role must be student or lecturer.")
    inst = institution_for_signup(db, email)
    if inst is None:
        _note_unknown_domain(db, email)
        raise NotAllowed("Use your university email. This university isn't on NoteSynth yet - "
                         "we've noted the request, and the administrator will review it.")
    if db.scalar(select(User).where(User.email == email)):
        raise Invalid("An account with this email already exists - sign in instead.")
    u = User(email=email, display_name=name.strip(), password_hash=hash_password(password), role=role,
             institution_id=inst.id, lecturer_status="pending" if role == "lecturer" else "none",
             department=(department or "").strip()[:200], profile_url=(profile_url or "").strip()[:300],
             teaches=(teaches or "").strip()[:300])
    u.email_verified = False                   # until the link in the confirmation email is followed
    db.add(u); db.commit()
    return u


def login(db, email: str, password: str, allow_unverified: bool = False) -> User:
    """allow_unverified (6 Nov): the API itself sends an unconfirmed account to the "enter your code" page."""
    from ..config import REQUIRE_EMAIL_VERIFICATION
    u = db.scalar(select(User).where(User.email == email.strip().lower()))
    if not u or not check_password(password, u.password_hash):
        raise NotAllowed("Wrong email or password.")
    if REQUIRE_EMAIL_VERIFICATION and not u.email_verified and not allow_unverified:
        raise NotAllowed("Confirm your email first: open the link we sent you. (You can ask for a new link.)")
    return u


def make_token(user: User, sid: str = "") -> str:
    """A sign-in token for one recorded session (sid, services/sessions.py). Use sign_in() to start a session; a
    token without a valid sid is refused (10 Nov)."""
    exp = datetime.now(timezone.utc) + timedelta(days=TOKEN_DAYS)
    return jwt.encode({"sub": str(user.id), "typ": "access", "exp": exp, "iat": datetime.now(timezone.utc).timestamp(),
                       "sid": sid}, JWT_SECRET, algorithm="HS256")


def sign_in(db, user: User, ctx: dict | None = None, method: str = "password") -> str:
    """10 Nov: record this device as signed in (Profile & security -> Devices) and return its token."""
    from .sessions import start
    return start(db, user, ctx, method)


def make_mfa_ticket(user: User, attempt: int | None = None) -> str:
    """After a correct password when 2FA is on: proves step 1 only, valid 5 minutes, NOT a login. attempt (10 Nov):
    the waiting sign-in row, so a finished two-step removes it from Failed attempts."""
    exp = datetime.now(timezone.utc) + timedelta(minutes=5)
    return jwt.encode({"sub": str(user.id), "typ": "mfa", "exp": exp, "att": attempt}, JWT_SECRET, algorithm="HS256")


def user_from_mfa_ticket(db, ticket: str) -> User:
    try:
        d = jwt.decode(ticket, JWT_SECRET, algorithms=["HS256"])
        if d.get("typ") != "mfa":
            raise ValueError
        uid = int(d["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise NotAllowed("That took too long - please sign in again.")
    u = db.get(User, uid)
    if not u:
        raise NotFound("Account not found.")
    u._att = d.get("att")
    return u


def make_verify_ticket(user: User) -> str:
    """6 Nov: given with "enter the code we emailed you" (after sign-up, or a correct password). Proves who is on that
    page, for the manual-verification request only - NOT a login. Valid 2 hours."""
    exp = datetime.now(timezone.utc) + timedelta(hours=2)
    return jwt.encode({"sub": str(user.id), "typ": "verify", "exp": exp}, JWT_SECRET, algorithm="HS256")


def user_from_verify_ticket(db, ticket: str) -> User:
    try:
        d = jwt.decode(ticket or "", JWT_SECRET, algorithms=["HS256"])
        if d.get("typ") != "verify":
            raise ValueError
        uid = int(d["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise NotAllowed("That page was open too long - please sign in again.")
    u = db.get(User, uid)
    if not u:
        raise NotFound("Account not found.")
    return u


def user_from_token(db, token: str, ip: str = "") -> User:
    try:
        d = jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        if d.get("typ") != "access":          # an MFA ticket is not a login
            raise ValueError
        uid = int(d["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise NotAllowed("Please sign in again.")
    u = db.get(User, uid)
    if not u:
        raise NotFound("Account not found.")
    changed = u.password_changed_at
    if changed is not None:                    # a password change or reset signs the account out everywhere
        ts = (changed if changed.tzinfo else changed.replace(tzinfo=timezone.utc)).timestamp()
        if float(d.get("iat") or 0) < ts - 0.001:
            raise NotAllowed("Please sign in again.")
    from .sessions import check                # 10 Nov: the device must still be signed in (not signed out remotely)
    check(db, u, d.get("sid") or "", ip)
    u._sid = d.get("sid") or ""
    return u


def approve_lecturer(db, actor: User, lecturer_id: int, approve: bool = True, reason: str = "") -> User:
    """The admin approves anyone; an approved lecturer approves colleagues at the same university."""
    lec = db.get(User, lecturer_id)
    if not lec or lec.role != "lecturer":
        raise NotFound("No such lecturer request.")
    ok = actor.role == "admin" or (actor.role == "lecturer" and actor.lecturer_status == "approved"
                                   and actor.institution_id == lec.institution_id)
    if not ok:
        raise NotAllowed("Only the admin or a verified colleague can approve lecturers.")
    lec.lecturer_status = "approved" if approve else "declined"
    lec.decided_by, lec.decided_at = actor.id, now()
    lec.decline_reason = "" if approve else (reason or "").strip()[:300]
    db.commit()
    if approve:                      # the staff ID photo was only needed to decide (2 Nov)
        from . import staffid
        staffid.forget(db, lec)
    return lec


def public_user(u: User, db=None) -> dict:
    inst = db.get(Institution, u.institution_id) if db else None
    return {"id": u.id, "email": u.email, "name": u.display_name, "role": u.role,
            "lecturer_status": u.lecturer_status, "institution": inst.name if inst else None,
            "email_verified": bool(u.email_verified), "has_avatar": bool(u.avatar),
            "has_staff_id": bool(getattr(u, "staff_id_image", "")), "avatar_v": u.avatar_v or 0,
            "deletion_at": _deletion_at(db, u)}


def _deletion_at(db, u):
    """10 Nov: when the account is set to be deleted (the red banner), or None."""
    if db is None:
        return None
    from ..db import AccountDeletion
    r = db.get(AccountDeletion, u.id)
    return r.delete_at.isoformat() if r else None

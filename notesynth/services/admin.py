"""
Administration (spec 22 Sep section 1 "System administrator"; amendment 15 Oct section 4).

  Universities      - the list of universities and their email domains. Sign-up and the "from another
                      university" flag both work from this list (mail.apu.edu.my matches apu.edu.my).
  Lecturer requests - Pending / Approved / Declined. The admin decides any request; an approved lecturer
                      decides requests from colleagues at the SAME university (from their own home screen).
  Usage             - counts and the total model spend, for running costs and the report.
The admin exists for moderation and support, not as a product role: no admin screen shows notes,
class notes or who wrote what.
"""
import re

from sqlalchemy import func, select

from ..db import AskLog, Class, DomainRequest, Institution, Membership, Note, Synthesis, User
from . import Invalid, NotAllowed, NotFound
from .auth import approve_lecturer

DOMAIN = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$")


def require_admin(actor: User):
    if actor.role != "admin":
        raise NotAllowed("Only the administrator can do this.")


def universities(db, actor: User) -> list[dict]:
    require_admin(actor)
    out = []
    for i in db.scalars(select(Institution).order_by(Institution.name)):
        count = lambda role: db.scalar(select(func.count()).select_from(User).where(User.institution_id == i.id,
                                                                                   User.role == role))
        out.append({"id": i.id, "name": i.name, "email_domain": i.email_domain, "domains": i.domains(),
                    "extra_domains": i.domains()[1:], "country": i.country or "", "source": i.source or "admin",
                    "students": count("student"), "lecturers": count("lecturer"),
                    "classes": db.scalar(select(func.count()).select_from(Class).where(Class.institution_id == i.id))})
    return out


def _clean(name, domain):
    name, domain = (name or "").strip(), (domain or "").strip().lower().lstrip("@")
    if not name:
        raise Invalid("Give the university's name.")
    if not DOMAIN.match(domain):
        raise Invalid("Give the email domain only, e.g. apu.edu.my")
    return name[:200], domain


def _clean_extra(extra, main) -> list[str]:
    """More domains: a list, or text separated by commas / spaces / new lines."""
    if isinstance(extra, str):
        extra = re.split(r"[\s,;]+", extra)
    out = []
    for d in extra or []:
        d = (d or "").strip().lower().lstrip("@")
        if not d or d == main or d in out:
            continue
        if not DOMAIN.match(d):
            raise Invalid(f"'{d}' isn't an email domain (e.g. apiit.edu.my).")
        out.append(d)
    return out


def _check_free(db, domains, except_id=None):
    from .auth import domain_owner
    for d in domains:
        other = domain_owner(db, d, except_id)
        if other:
            raise Invalid(f"{d} already belongs to {other.name}." if except_id else "That email domain is already registered.")


def _mark_covered(db, domains):
    for r in db.scalars(select(DomainRequest).where(DomainRequest.status == "pending")):
        if any(r.domain == d or r.domain.endswith("." + d) for d in domains):      # the queue entry is now covered
            r.status = "added"


def _row(i):
    return {"id": i.id, "name": i.name, "email_domain": i.email_domain, "domains": i.domains(),
            "extra_domains": i.domains()[1:], "country": i.country or "", "source": i.source or "admin"}


def add_university(db, actor: User, name: str, email_domain: str, extra_domains=None) -> dict:
    require_admin(actor)
    name, domain = _clean(name, email_domain)
    extra = _clean_extra(extra_domains, domain)
    _check_free(db, [domain] + extra)
    i = Institution(name=name, email_domain=domain, extra_domains=" ".join(extra), source="admin")
    db.add(i)
    _mark_covered(db, [domain] + extra)
    db.commit()
    return _row(i)


def update_university(db, actor: User, inst_id: int, name: str, email_domain: str, extra_domains=None) -> dict:
    """Rename, change the main domain, and (if given) replace the other domains."""
    require_admin(actor)
    i = db.get(Institution, inst_id)
    if not i:
        raise NotFound("No such university.")
    name, domain = _clean(name, email_domain)
    extra = _clean_extra(i.domains()[1:] if extra_domains is None else extra_domains, domain)
    _check_free(db, [domain] + extra, except_id=i.id)
    i.name, i.email_domain, i.extra_domains = name, domain, " ".join(extra)
    _mark_covered(db, [domain] + extra)
    db.commit()
    return _row(i)


def world_list(db, actor: User) -> dict:
    """Where the world list of universities came from, and its date (Universities page)."""
    require_admin(actor)
    from . import worldunis
    return worldunis.snapshot()


def domain_requests(db, actor: User) -> list[dict]:
    """Sign-ups from domains that aren't registered yet (Universities > Needs review)."""
    require_admin(actor)
    return [{"domain": r.domain, "attempts": r.attempts, "first_at": r.first_at.isoformat(),
             "last_at": r.last_at.isoformat()}
            for r in db.scalars(select(DomainRequest).where(DomainRequest.status == "pending")
                                .order_by(DomainRequest.last_at.desc()))]


def reject_domain(db, actor: User, domain: str) -> dict:
    require_admin(actor)
    r = db.get(DomainRequest, domain)
    if not r:
        raise NotFound("No such request.")
    r.status = "rejected"
    db.commit()
    return {"domain": domain, "status": "rejected"}


def lecturer_requests(db, actor: User) -> dict:
    """Admin: every university. Approved lecturer: colleagues at their own university (never themselves)."""
    if actor.role == "admin":
        q = select(User).where(User.role == "lecturer")
    elif actor.role == "lecturer" and actor.lecturer_status == "approved":
        q = select(User).where(User.role == "lecturer", User.institution_id == actor.institution_id, User.id != actor.id)
    else:
        raise NotAllowed("Only the administrator or a verified lecturer can see lecturer requests.")
    names = {i.id: i.name for i in db.scalars(select(Institution))}
    verified = {}
    for u in db.scalars(select(User).where(User.role == "lecturer", User.lecturer_status == "approved")):
        verified[u.institution_id] = verified.get(u.institution_id, 0) + 1
    out = {"pending": [], "approved": [], "declined": []}
    for u in db.scalars(q.order_by(User.created_at.desc())):
        decider = db.get(User, u.decided_by) if u.decided_by else None
        out[u.lecturer_status if u.lecturer_status in out else "pending"].append(
            {"id": u.id, "name": u.display_name, "email": u.email, "university": names.get(u.institution_id, "?"),
             "department": u.department or "", "profile_url": u.profile_url or "", "teaches": u.teaches or "",
             "requested_at": u.created_at.isoformat(), "has_staff_id": bool(u.staff_id_image),
             "decided_at": u.decided_at.isoformat() if u.decided_at else None,
             "decided_by": ("Administrator" if decider and decider.role == "admin" else
                            decider.display_name if decider else ""),
             "reason": u.decline_reason or "",
             "colleagues_can_approve": verified.get(u.institution_id, 0) - (1 if u.lecturer_status == "approved" else 0)})
    return out


def decide_lecturer(db, actor: User, lecturer_id: int, approve: bool, reason: str = "") -> dict:
    target = db.get(User, lecturer_id)
    if actor.role != "admin" and target is not None and target.lecturer_status != "pending":
        raise NotAllowed("Only the administrator can change a decision that has already been made.")
    lec = approve_lecturer(db, actor, lecturer_id, approve, reason)
    return {"id": lec.id, "lecturer_status": lec.lecturer_status}


def reopen_lecturer(db, actor: User, lecturer_id: int) -> dict:
    """Reconsider: a declined (or withdrawn) request goes back to Waiting, to be decided again. Admin only."""
    require_admin(actor)
    u = db.get(User, lecturer_id)
    if not u or u.role != "lecturer" or u.lecturer_status != "declined":
        raise NotFound("No declined request to reconsider.")
    u.lecturer_status, u.decided_by, u.decided_at, u.decline_reason = "pending", None, None, ""
    db.commit()
    return {"id": u.id, "lecturer_status": u.lecturer_status}


def usage(db, actor: User) -> dict:
    require_admin(actor)
    n = lambda q: db.scalar(select(func.count()).select_from(q))
    return {"students": db.scalar(select(func.count()).select_from(User).where(User.role == "student")),
            "lecturers": db.scalar(select(func.count()).select_from(User).where(User.role == "lecturer",
                                                                                User.lecturer_status == "approved")),
            "classes": n(Class), "memberships": db.scalar(select(func.count()).select_from(Membership).where(
                Membership.status == "active")),
            "notes": db.scalar(select(func.count()).select_from(Note).where(Note.raw_text != "")),
            "builds": db.scalar(select(func.count()).select_from(Synthesis).where(Synthesis.status == "done")),
            "failed_builds": db.scalar(select(func.count()).select_from(Synthesis).where(Synthesis.status == "failed")),
            "ask_questions": n(AskLog),
            "build_spend_usd": round(db.scalar(select(func.coalesce(func.sum(Synthesis.cost_usd), 0.0))) or 0.0, 4)}

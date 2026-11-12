"""
Classes, weeks, joining, and class integrity.

Joining (spec 15 Oct section 4, amendment 17 Oct):
  - a student enters the join code -> a membership request (pending)
  - same university: the lecturer or class rep approves it
  - another university: refused unless the class allows other universities; if allowed,
    the request is flagged as "other university" and still needs approval
  - someone on the class's block list cannot ask again
Removal (lecturer only): access ends, their contributions leave the class notes (the weeks
they wrote in are rebuilt), their own notes stay theirs, optionally blocked from rejoining.
"""
import secrets
from datetime import timedelta

from sqlalchemy import select

from ..db import Class, ClassBlock, Institution, Membership, Note, Synthesis, User, Week, now
from . import Invalid, NotAllowed, NotFound

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"     # no 0/O or 1/I - read off a projector


def new_join_code(db) -> str:
    while True:
        c = "".join(secrets.choice(_ALPHABET) for _ in range(2)) + "-" + "".join(secrets.choice(_ALPHABET) for _ in range(4))
        if not db.scalar(select(Class).where(Class.join_code == c)):
            return c


def get_class(db, class_id: int) -> Class:
    c = db.get(Class, class_id)
    if not c:
        raise NotFound("No such class.")
    return c


def membership(db, user: User, cls: Class):
    return db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user.id))


def is_owner(user: User, cls: Class) -> bool:
    return user.id == cls.owner_id


MAX_REPS = 3      # a class can have up to 3 class reps (19 Oct: someone is always around if a rep is away)


def is_rep(user: User, cls: Class) -> bool:
    from sqlalchemy.orm import object_session
    db = object_session(cls)
    return bool(db.scalar(select(Membership.id).where(Membership.class_id == cls.id, Membership.user_id == user.id,
                                                      Membership.status == "active", Membership.is_rep.is_(True))))


def rep_ids(db, cls: Class) -> list[int]:
    return list(db.scalars(select(Membership.user_id).where(Membership.class_id == cls.id, Membership.status == "active",
                                                            Membership.is_rep.is_(True))))


def is_active_member(db, user: User, cls: Class) -> bool:
    m = membership(db, user, cls)
    return bool(m and m.status == "active")


def require_owner(user, cls):
    if not is_owner(user, cls):
        raise NotAllowed("Only the class's lecturer can do this.")


def require_manager(user, cls):
    if not (is_owner(user, cls) or is_rep(user, cls)):
        raise NotAllowed("Only the lecturer or a class rep can do this.")


# ------------------------------------------------------------------ create
UNITS = ("week", "topic")


def unit_word(cls, plural=False) -> str:
    w = "Topic" if getattr(cls, "unit_kind", "week") == "topic" else "Week"
    return w + ("s" if plural else "")


def create_class(db, lecturer: User, code: str, name: str, term: str = "", n_weeks: int = 14,
                 allow_other_universities: bool = False, code_days: int = 14, unit: str = "week") -> Class:
    if lecturer.role != "lecturer" or lecturer.lecturer_status != "approved":
        raise NotAllowed("Only verified lecturers can create classes.")
    if not code.strip() or not name.strip():
        raise Invalid("Give the class a code and a name.")
    if unit not in UNITS:
        raise Invalid("Organise the class by weeks or by topics.")
    if not 1 <= n_weeks <= 30:
        raise Invalid(f"{'Topics' if unit == 'topic' else 'Weeks'} must be between 1 and 30.")
    c = Class(institution_id=lecturer.institution_id, owner_id=lecturer.id, code=code.strip(), name=name.strip(),
              term=term.strip(), join_code=new_join_code(db), join_code_expires=now() + timedelta(days=code_days),
              allow_other_universities=bool(allow_other_universities), unit_kind=unit)
    db.add(c); db.flush()
    for n in range(1, n_weeks + 1):
        db.add(Week(class_id=c.id, n=n, title=""))
    db.commit()
    return c


def new_code(db, actor: User, cls: Class, code_days: int = 14) -> Class:
    require_manager(actor, cls)
    cls.join_code = new_join_code(db)
    cls.join_code_expires = now() + timedelta(days=code_days)
    db.commit()
    return cls


def set_week_title(db, actor: User, week_id: int, title: str) -> Week:
    w = db.get(Week, week_id)
    if not w:
        raise NotFound("No such week.")
    require_manager(actor, get_class(db, w.class_id))
    w.title = title.strip()[:200]
    db.commit()
    return w


def add_week(db, actor: User, cls: Class, title: str = "") -> Week:
    require_manager(actor, cls)
    last = db.scalar(select(Week.n).where(Week.class_id == cls.id).order_by(Week.n.desc()))
    w = Week(class_id=cls.id, n=(last or 0) + 1, title=title.strip())
    db.add(w); db.commit()
    return w


def weeks_of(db, cls: Class) -> list[Week]:
    return list(db.scalars(select(Week).where(Week.class_id == cls.id).order_by(Week.n)))


# ------------------------------------------------------------------ join / decide
def request_join(db, user: User, join_code: str) -> Membership:
    cls = db.scalar(select(Class).where(Class.join_code == join_code.strip().upper()))
    if not cls:
        raise NotFound("That join code doesn't match any class. Check it with your lecturer.")
    if cls.status != "active":
        raise NotAllowed("This class has ended.")
    exp = cls.join_code_expires
    if exp is not None and (exp if exp.tzinfo else exp.replace(tzinfo=now().tzinfo)) < now():
        raise NotAllowed("This join code has expired. Ask your lecturer for a new one.")
    if user.role != "student":
        raise NotAllowed("Only students join classes with a code.")
    if db.get(ClassBlock, (cls.id, user.id)):
        raise NotAllowed("You can't join this class. Contact the lecturer if you think this is a mistake.")
    outsider = user.institution_id != cls.institution_id
    if outsider and not cls.allow_other_universities:
        home = db.get(Institution, cls.institution_id)
        raise NotAllowed(f"This class only accepts students from {home.name}.")
    m = membership(db, user, cls)
    if m and m.status in ("active", "pending"):
        return m
    if m:                                    # declined or removed earlier (and not blocked): ask again
        m.status, m.requested_at, m.decided_by, m.decided_at = "pending", now(), None, None
        m.outsider, m.home_institution_id = outsider, user.institution_id
    else:
        m = Membership(class_id=cls.id, user_id=user.id, status="pending", outsider=outsider,
                       home_institution_id=user.institution_id)
        db.add(m)
    db.commit()
    return m


def decide(db, actor: User, cls: Class, user_id: int, approve: bool) -> Membership:
    require_manager(actor, cls)
    m = db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user_id))
    if not m or m.status != "pending":
        raise NotFound("No pending request from this student.")
    if approve and m.outsider and not cls.allow_other_universities:
        raise NotAllowed("This class no longer accepts students from other universities.")
    m.status = "active" if approve else "declined"
    m.decided_by, m.decided_at = actor.id, now()
    db.commit()
    return m


def set_unit(db, actor: User, cls: Class, unit: str) -> dict:
    """Weeks or topics (4 Nov): the lecturer or a class rep. Only labels change - no notes move."""
    require_manager(actor, cls)
    if unit not in UNITS:
        raise Invalid("Organise the class by weeks or by topics.")
    cls.unit_kind = unit
    db.commit()
    return {"id": cls.id, "unit": unit}


def set_allow_other_universities(db, actor: User, cls: Class, allow: bool) -> int:
    """Switching it off refuses NEW outsider requests (pending ones are declined).
    People already in the class stay until the lecturer removes them. Returns how many were declined."""
    require_owner(actor, cls)
    cls.allow_other_universities = bool(allow)
    declined = 0
    if not allow:
        for m in db.scalars(select(Membership).where(Membership.class_id == cls.id, Membership.status == "pending",
                                                     Membership.outsider.is_(True))):
            m.status, m.decided_by, m.decided_at = "declined", actor.id, now()
            declined += 1
    db.commit()
    return declined


def set_rep_status(db, actor: User, cls: Class, user_id: int, rep: bool = True) -> list[int]:
    """Lecturer only: make a member a class rep (up to MAX_REPS), or stop them being one. Returns the reps."""
    require_owner(actor, cls)
    m = db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user_id))
    if not m or m.status != "active":
        raise Invalid("A class rep must be an active member of the class.")
    if rep and not m.is_rep and len(rep_ids(db, cls)) >= MAX_REPS:
        raise Invalid(f"A class can have up to {MAX_REPS} class reps. Remove one first.")
    m.is_rep = bool(rep)
    db.commit()
    return rep_ids(db, cls)


def set_rep(db, actor: User, cls: Class, user_id: int | None) -> Class:
    """Older single-rep call (kept for scripts and tests): adds `user_id` as a rep; None removes every rep."""
    require_owner(actor, cls)
    if user_id is None:
        for m in db.scalars(select(Membership).where(Membership.class_id == cls.id, Membership.is_rep.is_(True))):
            m.is_rep = False
        db.commit()
    else:
        set_rep_status(db, actor, cls, user_id, True)
    return cls


def remove_member(db, actor: User, cls: Class, user_id: int, block: bool = False) -> list[int]:
    """Lecturer only. Returns the ids of the weeks whose class notes must be rebuilt
    (weeks where this student wrote something and class notes already exist)."""
    require_owner(actor, cls)
    m = db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user_id))
    if not m or m.status not in ("active", "pending"):
        raise NotFound("This student isn't in the class.")
    m.status, m.removed_by, m.removed_at = "removed", actor.id, now()
    m.is_rep = False
    if block and not db.get(ClassBlock, (cls.id, user_id)):
        db.add(ClassBlock(class_id=cls.id, user_id=user_id, blocked_by=actor.id))
    rebuild = []
    for w in weeks_of(db, cls):
        wrote = db.scalar(select(Note).where(Note.week_id == w.id, Note.author_id == user_id, Note.raw_text != ""))
        built = db.scalar(select(Synthesis).where(Synthesis.week_id == w.id, Synthesis.status == "done"))
        if wrote and built:
            rebuild.append(w.id)
    db.commit()
    return rebuild


def unblock(db, actor: User, cls: Class, user_id: int) -> None:
    require_owner(actor, cls)
    b = db.get(ClassBlock, (cls.id, user_id))
    if b:
        db.delete(b); db.commit()


def set_archived(db, user: User, cls: Class, archived: bool) -> Membership:
    m = membership(db, user, cls)
    if not m:
        raise NotFound("You're not in this class.")
    m.archived = bool(archived)
    db.commit()
    return m


def end_class(db, actor: User, cls: Class) -> Class:
    require_owner(actor, cls)
    cls.status, cls.ended_at = "ended", now()
    db.commit()
    return cls


# ------------------------------------------------------------------ handing a class to another lecturer (10 Nov)
def offer_transfer(db, actor: User, cls: Class, email: str) -> dict:
    """The lecturer offers the class to a colleague: an approved lecturer at the class's university. Nothing moves
    until the colleague accepts; the lecturer can take the offer back until then."""
    require_owner(actor, cls)
    if cls.status != "active":
        raise Invalid("An ended class can't be handed over.")
    to = db.scalar(select(User).where(User.email == (email or "").strip().lower()))
    if not to or to.role != "lecturer" or to.lecturer_status != "approved" or to.institution_id != cls.institution_id:
        raise Invalid("That isn't an approved lecturer at this class's university on NoteSynth. Check the email "
                      "address - they need a lecturer account here first.")
    if to.id == actor.id:
        raise Invalid("That's you.")
    cls.transfer_to, cls.transfer_at = to.id, now()
    db.commit()
    return {"offered_to": to.email, "name": to.display_name}


def cancel_transfer(db, actor: User, cls: Class) -> None:
    require_owner(actor, cls)
    cls.transfer_to, cls.transfer_at = None, None
    db.commit()


def transfer_offers(db, user: User) -> list[dict]:
    """Classes other lecturers are offering to this lecturer."""
    out = []
    for c in db.scalars(select(Class).where(Class.transfer_to == user.id, Class.status == "active")):
        frm = db.get(User, c.owner_id)
        students = db.query(Membership).filter(Membership.class_id == c.id, Membership.status == "active").count()
        out.append({"class_id": c.id, "code": c.code, "name": c.name, "term": c.term, "students": students,
                    "from": frm.display_name if frm else "", "from_email": frm.email if frm else "",
                    "since": c.transfer_at.isoformat() if c.transfer_at else None})
    return out


def answer_transfer(db, user: User, class_id: int, accept: bool) -> dict:
    """Accept: the class (with everything in it) is now this lecturer's; the old lecturer no longer has it."""
    c = db.get(Class, class_id)
    if not c or c.transfer_to != user.id or c.status != "active":
        raise NotFound("That offer isn't open any more.")
    if accept:
        if user.role != "lecturer" or user.lecturer_status != "approved":
            raise NotAllowed("Only approved lecturers can take a class.")
        c.owner_id = user.id
    c.transfer_to, c.transfer_at = None, None
    db.commit()
    return {"accepted": bool(accept), "class_id": c.id}


# ------------------------------------------------------------------ views
def _inst_name(db, iid):
    i = db.get(Institution, iid)
    return i.name if i else "?"


def members_view(db, actor: User, cls: Class) -> dict:
    """Lecturer / rep view: who is in the class (membership metadata only - never note content)."""
    require_manager(actor, cls)
    weeks = {w.id: w.n for w in weeks_of(db, cls)}
    rows = list(db.scalars(select(Membership).where(Membership.class_id == cls.id)))
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_([m.user_id for m in rows] or [0])))}

    def contributed(uid):
        ns = db.scalars(select(Note).where(Note.author_id == uid, Note.week_id.in_(list(weeks) or [0]), Note.raw_text != ""))
        return sorted(weeks[n.week_id] for n in ns)

    def row(m):
        u = users[m.user_id]
        d = {"user_id": u.id, "name": u.display_name, "email": u.email, "status": m.status,
             "university": _inst_name(db, m.home_institution_id), "outsider": m.outsider,
             "requested_at": m.requested_at.isoformat() if m.requested_at else None,
             "decided_at": m.decided_at.isoformat() if m.decided_at else None,
             "decided_by": (users.get(m.decided_by) or db.get(User, m.decided_by)).display_name if m.decided_by else None,
             "is_rep": bool(m.is_rep and m.status == "active")}
        if m.status == "active" and m.outsider and is_owner(actor, cls):
            # 17 Oct amendment: the lecturer sees which weeks an OUTSIDER contributed to (it informs removal).
            # Never for home students and never for the class rep - no per-student contribution data otherwise.
            d["weeks_contributed"] = contributed(u.id)
        if m.status == "removed":
            d["removed_at"] = m.removed_at.isoformat() if m.removed_at else None
            d["blocked"] = bool(db.get(ClassBlock, (cls.id, u.id)))
        return d

    active = [row(m) for m in rows if m.status == "active"]
    return {"class_id": cls.id, "home_university": _inst_name(db, cls.institution_id),
            "allow_other_universities": cls.allow_other_universities,
            "counts": {"home": sum(1 for r in active if not r["outsider"]),
                       "other_universities": sum(1 for r in active if r["outsider"]),
                       "pending": sum(1 for m in rows if m.status == "pending")},
            "active": sorted(active, key=lambda r: (not r["outsider"], r["name"])),
            "outsiders": [r for r in active if r["outsider"]],
            "pending": sorted([row(m) for m in rows if m.status == "pending"], key=lambda r: r["requested_at"] or ""),
            "removed": [row(m) for m in rows if m.status == "removed"],
            "join_code": cls.join_code,
            "join_code_expires": cls.join_code_expires.isoformat() if cls.join_code_expires else None,
            "reps": [r["user_id"] for r in active if r["is_rep"]], "max_reps": MAX_REPS}


def class_summary(db, user: User, cls: Class) -> dict:
    """What any member (or the lecturer) sees about the class itself."""
    m = membership(db, user, cls)
    role = "lecturer" if is_owner(user, cls) else "rep" if is_rep(user, cls) else (m.status if m else None)
    if role is None or role in ("declined",):
        raise NotFound("No such class.")
    d = {"id": cls.id, "code": cls.code, "name": cls.name, "term": cls.term, "status": cls.status,
         "university": _inst_name(db, cls.institution_id), "your_role": role, "unit": cls.unit_kind or "week",
         "weeks": [{"id": w.id, "n": w.n, "title": w.title} for w in weeks_of(db, cls)]}
    if role == "lecturer" and cls.transfer_to:          # 10 Nov: offered to a colleague, not accepted yet
        to = db.get(User, cls.transfer_to)
        d["transfer_to"] = {"email": to.email, "name": to.display_name} if to else None
    if role in ("lecturer", "rep"):
        d.update({"join_code": cls.join_code, "allow_other_universities": cls.allow_other_universities,
                  "outsiders": db.query(Membership).filter(Membership.class_id == cls.id, Membership.status == "active",
                                                           Membership.outsider.is_(True)).count()})
    if m and m.status == "removed":
        d["removed_at"] = m.removed_at.isoformat() if m.removed_at else None
    return d


def my_classes(db, user: User) -> list[dict]:
    out = []
    if user.role == "lecturer":
        for c in db.scalars(select(Class).where(Class.owner_id == user.id).order_by(Class.created_at.desc())):
            out.append({**class_summary(db, user, c), "archived": False})
        return out
    for m in db.scalars(select(Membership).where(Membership.user_id == user.id, Membership.status != "declined")):
        c = db.get(Class, m.class_id)
        d = class_summary(db, user, c)
        d["archived"] = m.archived or m.status == "removed" or c.status == "ended"
        out.append(d)
    return out

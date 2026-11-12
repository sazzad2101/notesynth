"""
Deleting an account for good (10 Nov 2026) - Profile & security -> Delete my account.

  1. "Send me a code": a 6-digit code is emailed (works 15 minutes, once; 5 wrong tries cancel it).
  2. The code is typed and confirmed: from that moment there are 7 days. The account keeps working, with a red
     banner on every page ("Your account will be deleted on ..." + Cancel deletion). Cancelling stops it.
  3. A day before, a reminder email says how to cancel.
  4. After 7 days the account and everything that belongs to it is erased (erase() below), and an email confirms it.
     The account's notes leave the class notes and those weeks are rebuilt without them.
  If the server was off when the reminder was due, the account is deleted no sooner than 24 hours after the
  reminder actually went out - nobody loses an account without the warning.

What is erased: the account, its sign-ins and security settings, notebook pages (and every older version of the
class notes built from them), photos, files, drawings, personal notes, NoteGenie chats, questions asked (with their
answers), live questions and votes, QoL answers, flags, class memberships, profile picture, staff ID photo, manual
verification request, bug reports and the files behind them.
What stays: a lecturer's classes. Before deleting, a lecturer can hand each class to a colleague (Manage classes ->
Transfer). Classes not handed over end on the deletion day and stay read-only for the students for the usual year,
under "Former lecturer"; the lecturer's tasks, instructions and answers in them stay for the students.
The only administrator can't delete their account.
"""
import hashlib
import secrets
import shutil
import sys
import threading
import time
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, or_, select

from .. import config
from ..db import (AccountDeletion, AskChat, AskLog, BugReport, Class, ClassBlock, EmailToken, FileImport, Flag,
                  Institution, LiveAnswerMark, LivePulseVote, LiveQuestion, LiveSession, LiveVote, ManualVerification,
                  Membership, Note, PersonalNote, PushSubscription, QolMark, Question, QuestionReply,
                  QuestionRestriction, SessionLocal, StudyAid, Task, TaskSeen, TopicBriefing, Upload, User,
                  WeekInstruction, now)
from . import Invalid, NotAllowed, NotFound

WAIT = timedelta(days=7)
REMIND_BEFORE = timedelta(days=1)
CODE_MINUTES, CODE_TRIES, CODES_PER_HOUR = 15, 5, 3
FORMER = "former-lecturer-{iid}@deleted.notesynth.invalid"
UPLOAD_DIR = config.UPLOAD_DIR
REBUILD = None           # week_id -> None: rebuild that week's class notes (the API sets it; tests too)


def _naive(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def _key(user_id: int, code: str) -> str:
    return hashlib.sha256(f"delete:{user_id}:{code}:{config.JWT_SECRET}".encode()).hexdigest()[:48]


def _open_codes(db, user):
    return list(db.scalars(select(EmailToken).where(EmailToken.user_id == user.id, EmailToken.purpose == "delete",
                                                    EmailToken.used_at.is_(None))))


def _guard(db, user: User):
    """The only administrator can't go (nobody would be left to run NoteSynth)."""
    if user.role == "admin" and not db.scalar(select(func.count()).select_from(User).where(
            User.role == "admin", User.id != user.id)):
        raise NotAllowed("You're the only administrator. Make someone else an administrator first.")


# ------------------------------------------------------------------ asking, confirming, cancelling
def status(db, user: User) -> dict:
    r = db.get(AccountDeletion, user.id)
    out = {"scheduled": bool(r), "delete_at": r.delete_at.isoformat() if r else None,
           "requested_at": r.requested_at.isoformat() if r else None}
    if user.role == "lecturer":
        own = list(db.scalars(select(Class).where(Class.owner_id == user.id, Class.status == "active")))
        out["classes"] = [{"id": c.id, "code": c.code, "name": c.name, "offered_to": _offered(db, c)} for c in own]
    out["only_admin"] = False
    try:
        _guard(db, user)
    except NotAllowed:
        out["only_admin"] = True
    return out


def _offered(db, c):
    if not c.transfer_to:
        return None
    u = db.get(User, c.transfer_to)
    return u.email if u else None


def send_code(db, user: User, ctx: dict | None = None) -> dict:
    """Step 1: email a one-time code to the account's address."""
    from .accountmail import _deliver
    _guard(db, user)
    if db.get(AccountDeletion, user.id):
        raise Invalid("Your account is already set to be deleted.")
    since = now() - timedelta(hours=1)
    if db.scalar(select(func.count()).select_from(EmailToken).where(
            EmailToken.user_id == user.id, EmailToken.purpose == "delete", EmailToken.created_at >= since)) >= CODES_PER_HOUR:
        raise Invalid("We've sent a few codes already. Check your inbox (and spam), or try again in an hour.")
    for r in _open_codes(db, user):
        r.used_at = now()
    code = f"{secrets.randbelow(10 ** 6):06d}"
    db.add(EmailToken(user_id=user.id, purpose="delete", token_hash=_key(user.id, code) + secrets.token_hex(8),
                      expires_at=now() + timedelta(minutes=CODE_MINUTES)))
    db.commit()
    _deliver(user.email, f"{code} is your code to delete your NoteSynth account",
             f"Hi {user.display_name},\n\nSomeone (hopefully you) asked to delete your NoteSynth account. Your code is "
             f"{code}. It works for {CODE_MINUTES} minutes, once.\n\nAfter you confirm with this code, your account is "
             "deleted in 7 days - you can cancel any time before then in Profile & security.\n\nIf this wasn't you, "
             "don't share this code, and change your password.", code=code, ctx=ctx)
    out = {"sent": True}
    if config.DEV_SHOW_EMAIL_LINKS:
        out["dev_code"] = code
    return out


def confirm(db, user: User, code: str) -> dict:
    """Step 2: the right code starts the 7 days."""
    _guard(db, user)
    if db.get(AccountDeletion, user.id):
        return status(db, user)
    code = "".join(ch for ch in (code or "") if ch.isdigit())
    rows = [r for r in _open_codes(db, user) if _naive(r.expires_at) > _naive(now())]
    hit = next((r for r in rows if len(code) == 6 and r.token_hash.startswith(_key(user.id, code))), None)
    if not hit:
        from . import limits as LIM
        LIM.note("delete-code", user.id)
        if LIM.count("delete-code", user.id) >= CODE_TRIES:
            for r in rows:
                r.used_at = now()
            db.commit()
            LIM.forget("delete-code", user.id)
            raise Invalid("Too many wrong tries - that code no longer works. Ask for a new one.")
        if not rows:
            raise Invalid("That code has expired. Ask for a new one.")
        raise Invalid("That code isn't right. Check the newest email from NoteSynth.")
    hit.used_at = now()
    t = now()
    db.add(AccountDeletion(user_id=user.id, requested_at=t, delete_at=t + WAIT))
    db.commit()
    return status(db, user)


def cancel(db, user: User) -> dict:
    r = db.get(AccountDeletion, user.id)
    if r:
        db.delete(r)
        db.commit()
    return status(db, user)


# ------------------------------------------------------------------ the daily work: reminders and deletions
def run_due(db, at=None) -> dict:
    """Send the reminders that are due and delete the accounts whose 7 days are over. Safe to call often."""
    from .accountmail import _deliver
    t = _naive(at or now())
    done = {"reminded": 0, "deleted": 0}
    for r in list(db.scalars(select(AccountDeletion))):
        u = db.get(User, r.user_id)
        if u is None:
            db.delete(r); db.commit()
            continue
        due = _naive(r.delete_at)
        if r.reminded_at is None and t >= due - REMIND_BEFORE:
            if t >= due:                                  # the server was off: still a full day's warning
                r.delete_at = (at or now()) + REMIND_BEFORE
            _deliver(u.email, "Your NoteSynth account will be deleted tomorrow",
                     f"Hi {u.display_name},\n\nThis is a reminder: your NoteSynth account ({u.email}) will be deleted "
                     f"for good on {_utc(r.delete_at)}. Everything in it - your notes, photos, files, questions and "
                     "chats - will be erased and can't be brought back.\n\nChanged your mind? Sign in to NoteSynth and "
                     "press Cancel deletion (on the red banner at the top of every page, or in Profile & security -> "
                     "Delete my account).\n\nIf you meant it, you don't need to do anything.")
            r.reminded_at = at or now()
            db.commit()
            done["reminded"] += 1
            continue
        if r.reminded_at is not None and t >= _naive(r.delete_at):
            email, name = u.email, u.display_name
            erase(db, u)
            try:
                _deliver(email, "Your NoteSynth account has been deleted",
                         f"Hi {name},\n\nAs you asked 7 days ago, your NoteSynth account ({email}) and everything in "
                         "it has now been deleted for good.\n\nYou can sign up again any time with the same email "
                         "address - it will be a new, empty account.\n\nThank you for using NoteSynth.")
            except Exception:
                pass
            done["deleted"] += 1
    return done


def _utc(dt) -> str:
    from datetime import timezone
    from .requestinfo import utc_stamp
    return utc_stamp(dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc))


# ------------------------------------------------------------------ erasing
def former_lecturer(db, iid: int) -> User:
    """The stand-in owner of classes whose lecturer deleted their account: it can't sign in and owns nothing else."""
    email = FORMER.format(iid=iid)
    u = db.scalar(select(User).where(User.email == email))
    if u is None:
        u = User(institution_id=iid, email=email, display_name="Former lecturer", password_hash="!", role="lecturer",
                 lecturer_status="none", email_verified=True, share_figures=False)
        db.add(u); db.flush()
    return u


def _unlink(*paths):
    for p in paths:
        if p:
            try:
                Path(p).unlink(missing_ok=True)
            except OSError:
                pass


def erase(db, user: User) -> list[int]:
    """Erase the account and everything that belongs to it. Returns the weeks whose class notes are rebuilt."""
    from . import notes as N
    from .figures import forget_upload
    uid = user.id
    weeks = set()
    classes = set(db.scalars(select(Membership.class_id).where(Membership.user_id == uid)))
    # notebook pages: removes the page, its photos/files/drawings, and every older class-notes version built from it
    for n in list(db.scalars(select(Note).where(Note.author_id == uid))):
        weeks.add(N.delete_note(db, user, n.id))
    for up in list(db.scalars(select(Upload).where(Upload.author_id == uid))):       # any left without a page
        forget_upload(db, up.id)
        _unlink(up.path)
        db.delete(up)
    for f in list(db.scalars(select(FileImport).where(FileImport.author_id == uid))):
        _unlink(f.path)
        db.delete(f)
    # what they wrote or did elsewhere
    db.query(PersonalNote).filter(PersonalNote.user_id == uid).delete(synchronize_session=False)
    db.query(AskLog).filter(AskLog.user_id == uid).delete(synchronize_session=False)
    db.query(AskChat).filter(AskChat.user_id == uid).delete(synchronize_session=False)
    qids = list(db.scalars(select(Question.id).where(Question.asker_id == uid, Question.kind == "student")))
    if qids:
        db.query(QuestionReply).filter(QuestionReply.question_id.in_(qids)).delete(synchronize_session=False)
        db.query(Question).filter(Question.id.in_(qids)).delete(synchronize_session=False)
    db.query(QuestionRestriction).filter(QuestionRestriction.user_id == uid).delete(synchronize_session=False)
    lq = list(db.scalars(select(LiveQuestion.id).where(LiveQuestion.asker_id == uid)))
    if lq:
        db.query(LiveVote).filter(LiveVote.question_id.in_(lq)).delete(synchronize_session=False)
        db.query(LiveAnswerMark).filter(LiveAnswerMark.question_id.in_(lq)).delete(synchronize_session=False)
        db.query(LiveQuestion).filter(LiveQuestion.id.in_(lq)).delete(synchronize_session=False)
    for model in (LiveVote, LiveAnswerMark, LivePulseVote, QolMark, TaskSeen, PushSubscription):
        db.query(model).filter(model.user_id == uid).delete(synchronize_session=False)
    db.query(Flag).filter(Flag.flagged_by == uid).delete(synchronize_session=False)
    db.query(ClassBlock).filter(ClassBlock.user_id == uid).delete(synchronize_session=False)
    db.query(Membership).filter(Membership.user_id == uid).delete(synchronize_session=False)
    for b in list(db.scalars(select(BugReport).where(BugReport.user_id == uid))):
        _unlink(b.screenshot)
        db.delete(b)
    for m in list(db.scalars(select(ManualVerification).where(ManualVerification.user_id == uid))):
        _unlink(m.image_path)
        db.delete(m)
    _unlink(user.avatar, user.staff_id_image)
    from .dataexport import forget_user
    forget_user(db, uid)                          # copies of their data waiting to be downloaded
    # cached things built from the class's content, so nothing of theirs lingers in them
    if classes:
        db.query(StudyAid).filter(StudyAid.class_id.in_(classes)).delete(synchronize_session=False)
        db.query(TopicBriefing).filter(TopicBriefing.class_id.in_(classes)).delete(synchronize_session=False)
    # a lecturer's classes: handed over already, or they end and stay for the students under "Former lecturer"
    owned = list(db.scalars(select(Class).where(Class.owner_id == uid)))
    stand_in = former_lecturer(db, owned[0].institution_id if owned else user.institution_id) \
        if (owned or _acted(db, uid)) else None
    for c in owned:
        c.owner_id, c.transfer_to, c.transfer_at = stand_in.id, None, None
        if c.status == "active":
            c.status, c.ended_at = "ended", now()
    db.query(Class).filter(Class.transfer_to == uid).update({"transfer_to": None, "transfer_at": None},
                                                            synchronize_session=False)
    db.query(Class).filter(Class.rep_id == uid).update({"rep_id": None}, synchronize_session=False)
    if stand_in is not None:                     # things they did for a class stay for the class, under the stand-in
        sid = stand_in.id
        db.query(Task).filter(Task.created_by == uid).update({"created_by": sid}, synchronize_session=False)
        db.query(WeekInstruction).filter(WeekInstruction.updated_by == uid).update({"updated_by": sid},
                                                                                   synchronize_session=False)
        db.query(QuestionReply).filter(QuestionReply.by_id == uid).update({"by_id": sid}, synchronize_session=False)
        db.query(Question).filter(Question.asker_id == uid).update({"asker_id": sid}, synchronize_session=False)
        db.query(ClassBlock).filter(ClassBlock.blocked_by == uid).update({"blocked_by": sid}, synchronize_session=False)
        db.query(QuestionRestriction).filter(QuestionRestriction.created_by == uid).update(
            {"created_by": sid}, synchronize_session=False)
        db.query(LiveSession).filter(LiveSession.started_by == uid).update({"started_by": sid},
                                                                           synchronize_session=False)
    for col in (Membership.decided_by, Membership.removed_by):
        db.query(Membership).filter(col == uid).update({col.key: None}, synchronize_session=False)
    db.query(Flag).filter(Flag.decided_by == uid).update({"decided_by": None}, synchronize_session=False)
    db.query(User).filter(User.decided_by == uid).update({"decided_by": None}, synchronize_session=False)
    db.delete(user)                               # sign-ins, passkeys, 2FA, codes, prefs, this request: cascade
    db.commit()
    try:
        shutil.rmtree(UPLOAD_DIR / str(uid), ignore_errors=True)       # anything left in their own folder
    except OSError:
        pass
    for w in weeks:
        if REBUILD and w:
            try:
                REBUILD(w)
            except Exception:
                pass
    return sorted(w for w in weeks if w)


def _acted(db, uid) -> bool:
    """Did they do anything that stays with a class (tasks, answers, restrictions...)?"""
    return any(db.scalar(select(func.count()).select_from(m).where(col == uid)) for m, col in (
        (Task, Task.created_by), (WeekInstruction, WeekInstruction.updated_by), (QuestionReply, QuestionReply.by_id),
        (Question, Question.asker_id), (ClassBlock, ClassBlock.blocked_by),
        (QuestionRestriction, QuestionRestriction.created_by), (LiveSession, LiveSession.started_by)))


# ------------------------------------------------------------------ running it in the background
_started = False


def start_background(every_minutes: int = 30):
    """Check for due reminders and deletions now and then, in the API process (and once at start)."""
    global _started
    if _started:
        return
    _started = True

    def loop():
        while True:
            s = SessionLocal()
            try:
                run_due(s)
                from .dataexport import cleanup
                cleanup(s)                         # 10 Nov: expired data-download links lose their ZIPs
            except Exception as e:
                print(f"NoteSynth: account deletion check failed: {type(e).__name__}: {e}", file=sys.stderr)
                s.rollback()
            finally:
                s.close()
            time.sleep(every_minutes * 60)
    threading.Thread(target=loop, daemon=True).start()

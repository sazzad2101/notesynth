"""
NoteSynth API (FastAPI). Thin on purpose: every rule lives in services/, this file only
turns HTTP requests into service calls and service errors into HTTP status codes.

Run:  .venv/bin/uvicorn notesynth.api.main:app --port 8000
Docs: http://127.0.0.1:8000/docs  (every endpoint, try-it-out included) - only when NOTESYNTH_API_DOCS=1 (5 Nov:
      hidden by default, so the share link doesn't hand strangers a map of every endpoint)
"""
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from .. import db as D
from ..config import PUBLIC_API_URL, REQUIRE_EMAIL_VERIFICATION, UI_URL
from ..services import (Invalid, NotAllowed, NotFound, downloads as DL, accountmail as AM, accountdeletion as AD, dataexport as DE, figures as FIG, sessions as SS, admin as ADM, avatars as AV, staffid as SID, imports as IM, ask as A, bugs as BUG, push as PUSH, flags as FL, home as H, search as SR,
                        studyaids as SA, limits as LIM, manualverify as MV, captcha as CAP, auth, classes as C, notes as N, prefs as PF,
                        questions as Q, dashboard as DB, personalnotes as PN, restrictions as RS, live as LV, qol as QL, security as SEC, synthesis as S, tasks as T, topics as TP, uploads as UP)
from . import pages

RUN_BUILD = S.build_in_background      # tests swap this for a synchronous build


def _rebuild_week(week_id):
    """Rebuild one week's class notes (after a deleted account's notes left them)."""
    db = D.SessionLocal()
    try:
        s = S.queue(db, week_id, "account deleted")
        if s.status == "queued":
            RUN_BUILD(s.id)
    finally:
        db.close()


AD.REBUILD = _rebuild_week


@asynccontextmanager
async def lifespan(app):
    if D.SessionLocal.kw.get("bind") is None:
        D.init_engine()
    if os.getenv("NOTESYNTH_DELETIONS", "on").lower() not in ("0", "off", "false", "no"):
        AD.start_background()                  # 10 Nov: deletion reminders and deletions, checked every 30 minutes
    yield


_DOCS = os.getenv("NOTESYNTH_API_DOCS") == "1"
app = FastAPI(title="NoteSynth API", version="0.1", lifespan=lifespan,
              docs_url="/docs" if _DOCS else None, redoc_url=None, openapi_url="/openapi.json" if _DOCS else None)


@app.exception_handler(CAP.CaptchaNeeded)
async def _captcha(_, e): return JSONResponse({"detail": str(e), "captcha_required": True}, status_code=400)


@app.exception_handler(LIM.TooMany)
async def _429(_, e): return JSONResponse({"detail": str(e)}, status_code=429)


@app.exception_handler(NotAllowed)
async def _403(_, e): return JSONResponse({"detail": str(e)}, status_code=403)


@app.exception_handler(NotFound)
async def _404(_, e): return JSONResponse({"detail": str(e)}, status_code=404)


@app.exception_handler(Invalid)
async def _400(_, e): return JSONResponse({"detail": str(e)}, status_code=400)


def get_db():
    s = D.SessionLocal()
    try:
        yield s
    finally:
        s.close()


def source(request: Request) -> str:
    """Where a request comes from, for the limits on sign-in tries (5 Nov). Through the share link Cloudflare tells us
    (CF-Connecting-IP, which a visitor can't fake); from this computer it's the NoteSynth interface, which passes on
    the visitor's address. The API itself only listens on this computer."""
    cf = request.headers.get("cf-connecting-ip")
    if cf:
        return cf
    host = request.client.host if request.client else "?"
    if host in ("127.0.0.1", "::1", "localhost", "testclient"):      # the interface, or the web server in front
        return request.headers.get("x-ns-client-ip") or request.headers.get("x-real-ip") or host
    return host


def client_ua(request: Request) -> str:
    """The visitor's browser (User-Agent), for the "where this came from" part of account emails. From this computer
    it's the NoteSynth interface asking, which passes on the visitor's browser."""
    host = request.client.host if request.client else "?"
    if host in ("127.0.0.1", "::1", "localhost", "testclient") and request.headers.get("x-ns-client-ua"):
        return request.headers["x-ns-client-ua"][:500]
    return (request.headers.get("user-agent") or "")[:500]


def ctx_of(request: Request) -> dict:
    return AM.origin(source(request), client_ua(request))


def sctx(request: Request, tz: str = "") -> dict:
    """10 Nov: who is signing in, for Profile & security -> Devices: IP, browser, the device's own time zone and its
    device cookie (the last two are passed on by the interface)."""
    h = request.headers
    local = (request.client.host if request.client else "?") in ("127.0.0.1", "::1", "localhost", "testclient")
    return SS.context(source(request), client_ua(request), tz or (h.get("x-ns-client-tz", "") if local else ""),
                      h.get("x-ns-device", "") if local else "")


def me(request: Request, authorization: str = Header(default=""), db=Depends(get_db)):
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Please sign in.")
    return auth.user_from_token(db, authorization.split(" ", 1)[1], source(request))


# ------------------------------------------------------------------ bodies
class SignupIn(BaseModel):
    email: str
    name: str
    password: str
    role: str = "student"
    department: str = ""
    profile_url: str = ""
    teaches: str = ""
    captcha: str = ""                    # 6 Nov: the "I'm not a robot" token (when the check is on)


class EmailIn(BaseModel):
    email: str
    captcha: str = ""


class TokenIn(BaseModel):
    token: str


class CodeCheckIn(BaseModel):
    email: str
    code: str


class ResetIn(BaseModel):
    token: str
    password: str


class PasswordIn(BaseModel):
    current: str
    new: str


class LoginIn(BaseModel):
    email: str
    password: str
    captcha: str = ""


class ClassIn(BaseModel):
    code: str
    name: str
    term: str = ""
    weeks: int = Field(14, ge=1, le=30)
    allow_other_universities: bool = False
    unit: str = "week"                      # 4 Nov: "week" or "topic"


class JoinIn(BaseModel):
    join_code: str


class DecideIn(BaseModel):
    approve: bool


class RemoveIn(BaseModel):
    block: bool = False


class AllowIn(BaseModel):
    allow_other_universities: bool


class RepIn(BaseModel):
    user_id: int | None


class WeekTitleIn(BaseModel):
    title: str


class NoteIn(BaseModel):
    text: str
    excluded: list[list[int]] = []


class ArchiveIn(BaseModel):
    archived: bool


class UploadPatchIn(BaseModel):
    text: str | None = None
    shared: bool | None = None


class InstructionsIn(BaseModel):
    text: str


class TaskIn(BaseModel):
    week_id: int
    kind: str
    title: str
    details: str = ""
    due_on: str | None = None          # YYYY-MM-DD


class QuestionTextIn(BaseModel):
    text: str


class AskIn(BaseModel):
    text: str
    reword: bool = True
    shown_text: str | None = None


class UniversityIn(BaseModel):
    name: str
    email_domain: str
    extra_domains: list[str] | str | None = None      # more domains of the same university (30 Oct)


class FlagIn(BaseModel):
    reason: str


class FlagDecisionIn(BaseModel):
    remove: bool


class DecisionIn(BaseModel):
    approve: bool
    reason: str = ""


class ShareIn(BaseModel):
    shared: bool


class AssistantIn(BaseModel):
    question: str
    chat_id: int | None = None          # NoteGenie: continue this chat (None = start a new one)


class ChatTitleIn(BaseModel):
    title: str


class ReplyIn(BaseModel):
    text: str
    scope: str = "private"


class PrefsIn(BaseModel):
    app_font: str | None = None
    note_font: str | None = None
    accent: str | None = None
    dark: bool | None = None
    bg_light: str | None = None           # 10 Nov: background behind the glass (light / dark mode)
    bg_dark: str | None = None


class PageStyleIn(BaseModel):
    style: str


class TwoFactorIn(BaseModel):
    ticket: str
    code: str


class CodeIn(BaseModel):
    code: str


class OtpIn(BaseModel):
    code: str


class PasskeyOptionsIn(BaseModel):
    code: str = ""


class PasskeyVerifyIn(BaseModel):
    challenge_id: int
    credential: dict
    code: str = ""
    name: str = ""
    tz: str = ""                 # 10 Nov: the device's time zone (failed passkey sign-ins show it)


# ------------------------------------------------------------------ auth
@app.get("/health")
def health():
    # 6 Nov: the interface asks here whether sign-up needs an email code (so both sides always agree)
    return {"ok": True, "email_codes": REQUIRE_EMAIL_VERIFICATION, "captcha": CAP.public_settings()}


@app.post("/auth/signup")
def signup(b: SignupIn, request: Request, db=Depends(get_db)):
    CAP.require(b.captcha, source(request), "to create your account")
    LIM.take("signup-from", source(request), "Lots of new accounts have just been made from here.")
    if b.role == "lecturer":             # 2 Nov: lecturer requests need a staff ID photo - /auth/signup/lecturer
        raise Invalid("Lecturer access needs a photo of your staff ID card: use Request lecturer access.")
    u = auth.signup(db, b.email, b.name, b.password, b.role, b.department, b.profile_url, b.teaches)
    return _signed_up(db, u, ctx_of(request), request)


@app.post("/auth/signup/lecturer")
async def signup_lecturer(email: str = Form(...), name: str = Form(...), password: str = Form(...),
                          department: str = Form(""), profile_url: str = Form(""), teaches: str = Form(""),
                          staff_id: UploadFile | None = File(None), captcha: str = Form(""), request: Request = None,
                          db=Depends(get_db)):
    """Request lecturer access: the form fields plus a photo of the staff ID card (required, 2 Nov)."""
    CAP.require(captcha, source(request), "to send your request")
    LIM.take("signup-from", source(request), "Lots of new accounts have just been made from here.")
    jpeg = SID.prepare(await staff_id.read() if staff_id else b"")       # checked before the account exists
    u = auth.signup(db, email, name, password, "lecturer", department, profile_url, teaches)
    SID.store(db, u, jpeg)
    return _signed_up(db, u, ctx_of(request), request)


def _signed_up(db, u, ctx=None, request=None):
    """6 Nov: on the real server (REQUIRE_EMAIL_VERIFICATION) sign-up stops at "enter the 6-digit code we emailed
    you" - no sign-in until it's typed. Without it (testing, sharing from the Mac) the account opens straight away
    and no email is sent."""
    if not REQUIRE_EMAIL_VERIFICATION:
        return {"token": auth.sign_in(db, u, sctx(request) if request else None, "signup"), "user": auth.public_user(u, db)}
    return {"verify_required": True, "email": u.email, "ticket": auth.make_verify_ticket(u), **_send_code_safely(db, u, ctx)}


def _send_code_safely(db, u, ctx=None):
    try:
        return AM.send_code(db, u, ctx)
    except Invalid as e:
        return {"sent": False, "error": str(e)}
    except Exception:                    # the email server failed; "Send a new code" can retry
        return {"sent": False, "error": "We couldn't send the email just now. Press \"Send a new code\"."}


def _account(db, email):
    """The account an email belongs to, if any - failed sign-ins are recorded only where there's an account."""
    from sqlalchemy import select
    from ..db import User
    return db.scalar(select(User).where(User.email == (email or "").strip().lower()))


@app.post("/auth/login")
def login(b: LoginIn, request: Request, db=Depends(get_db)):
    where, email = source(request), (b.email or "").strip().lower()
    msg = "Too many wrong passwords."
    try:
        LIM.check("login-email", email, msg)
        LIM.check("login-from", where, msg)
    except LIM.TooMany:
        SS.failed(db, _account(db, email), "blocked", sctx(request))      # 10 Nov: shown under Failed attempts
        raise
    if (LIM.count("login-email", email) >= CAP.LOGIN_AFTER_WRONG or      # 6 Nov: after a few wrong passwords,
            LIM.count("login-from", where) >= CAP.LOGIN_AFTER_FROM):    # the "I'm not a robot" check first
        try:
            CAP.require(b.captcha, where, "to sign in")
        except CAP.CaptchaNeeded:
            if b.captcha:                          # a check was sent and failed (an empty one is just the first ask)
                SS.failed(db, _account(db, email), "robot", sctx(request))
            raise
    try:
        u = auth.login(db, b.email, b.password, allow_unverified=True)
    except (NotAllowed, NotFound, Invalid):
        LIM.note("login-email", email)
        LIM.note("login-from", where)
        SS.failed(db, _account(db, email), "password", sctx(request))
        raise
    LIM.forget("login-email", email)
    if REQUIRE_EMAIL_VERIFICATION and not u.email_verified:     # 6 Nov: right password, email not confirmed yet
        mail = {"sent": False} if AM.has_live_code(db, u) else _send_code_safely(db, u, ctx_of(request))
        SS.waiting(db, u, "email_stopped", sctx(request))
        return {"verify_required": True, "email": u.email, "ticket": auth.make_verify_ticket(u), **mail}
    if SEC.is_enabled(db, u):                       # step 2 needed: no login token yet
        att = SS.waiting(db, u, "2fa_stopped", sctx(request))    # "stopped at two-step" unless the code follows
        return {"mfa_required": True, "ticket": auth.make_mfa_ticket(u, att)}
    return {"token": auth.sign_in(db, u, sctx(request), "password"), "user": auth.public_user(u, db)}


@app.post("/auth/login/2fa")
def login_2fa(b: TwoFactorIn, request: Request, db=Depends(get_db)):
    u = auth.user_from_mfa_ticket(db, b.ticket)
    try:
        LIM.check("2fa-user", u.id, "Too many wrong codes.")
    except LIM.TooMany:
        SS.failed(db, u, "2fa_blocked", sctx(request))
        raise
    if not SEC.verify(db, u, b.code):
        LIM.note("2fa-user", u.id)
        SS.failed(db, u, "2fa_wrong", sctx(request))
        raise NotAllowed("That code doesn't match. Use the newest code in your authenticator app, or a recovery code.")
    SS.passed(db, u, "2fa_stopped", getattr(u, "_att", None))
    return {"token": auth.sign_in(db, u, sctx(request), "2fa"), "user": auth.public_user(u, db)}


@app.post("/auth/exchange")
def exchange(b: CodeIn, request: Request, db=Depends(get_db)):
    """The interface swaps the one-time code from a passkey sign-in for a login token."""
    u = SEC.redeem_code(db, b.code, "login")
    return {"token": auth.sign_in(db, u, sctx(request), "passkey"), "user": auth.public_user(u, db)}


@app.post("/auth/logout")
def logout(u=Depends(me), db=Depends(get_db)):
    """10 Nov: Sign out ends this device's session on the server too (the token stops working at once)."""
    SS.end_current(db, u, getattr(u, "_sid", ""))
    return {"signed_out": True}


@app.get("/me/sessions")
def my_sessions(u=Depends(me), db=Depends(get_db)):
    """Profile & security -> Devices -> Signed in."""
    return SS.listing(db, u, getattr(u, "_sid", ""))


@app.delete("/me/sessions/{session_id}")
def end_session(session_id: int, u=Depends(me), db=Depends(get_db)):
    """Sign a device out (it's thrown back to the sign-in page on its next click)."""
    return SS.end_one(db, u, session_id, getattr(u, "_sid", ""))


@app.post("/me/sessions/end-others")
def end_other_sessions(u=Depends(me), db=Depends(get_db)):
    return {"ended": SS.end_others(db, u, getattr(u, "_sid", ""))}


# ------------------------------------------------------------------ deleting the account (10 Nov)
class DeletionCodeIn(BaseModel):
    code: str


class TransferIn(BaseModel):
    email: str


class TransferAnswerIn(BaseModel):
    accept: bool


@app.get("/me/deletion")
def deletion_status(u=Depends(me), db=Depends(get_db)):
    return AD.status(db, u)


@app.post("/me/deletion/code")
def deletion_code(request: Request, u=Depends(me), db=Depends(get_db)):
    """Step 1: email a one-time code."""
    return AD.send_code(db, u, ctx_of(request))


@app.post("/me/deletion")
def deletion_confirm(b: DeletionCodeIn, u=Depends(me), db=Depends(get_db)):
    """Step 2: the code starts the 7 days."""
    return AD.confirm(db, u, b.code)


@app.delete("/me/deletion")
def deletion_cancel(u=Depends(me), db=Depends(get_db)):
    return AD.cancel(db, u)


@app.post("/classes/{class_id}/transfer")
def transfer_offer(class_id: int, b: TransferIn, u=Depends(me), db=Depends(get_db)):
    """Offer the class to another lecturer (they accept or decline)."""
    return C.offer_transfer(db, u, C.get_class(db, class_id), b.email)


@app.delete("/classes/{class_id}/transfer")
def transfer_cancel(class_id: int, u=Depends(me), db=Depends(get_db)):
    C.cancel_transfer(db, u, C.get_class(db, class_id))
    return {"cancelled": True}


@app.get("/me/transfer-offers")
def transfer_offers(u=Depends(me), db=Depends(get_db)):
    return C.transfer_offers(db, u)


@app.post("/transfer-offers/{class_id}")
def transfer_answer(class_id: int, b: TransferAnswerIn, u=Depends(me), db=Depends(get_db)):
    return C.answer_transfer(db, u, class_id, b.accept)


# ------------------------------------------------------------------ download my data (10 Nov)
@app.get("/me/data-export")
def data_export_status(u=Depends(me), db=Depends(get_db)):
    """Only the status: the download itself is only possible through the link emailed to the account."""
    return DE.status(db, u)


@app.post("/me/data-export")
def data_export_request(request: Request, u=Depends(me), db=Depends(get_db)):
    return DE.request(db, u, ctx_of(request))


@app.get("/export/{token}", response_class=HTMLResponse)
def data_export_page(token: str, db=Depends(get_db)):
    """The page the emailed link opens. Opening it doesn't count (email scanners open links); the button does."""
    try:
        info = DE.link_info(db, token)
    except NotFound as e:
        return HTMLResponse(pages.export_page(None, str(e), UI_URL), status_code=404)
    return pages.export_page(info, "", UI_URL)


@app.post("/export/{token}")
def data_export_download(token: str, request: Request, db=Depends(get_db)):
    LIM.take("mail-from", source(request), "Lots of downloads have just been tried from here.")
    try:
        data, name = DE.take(db, token)
    except (NotFound, Invalid) as e:
        return HTMLResponse(pages.export_page(None, str(e), UI_URL), status_code=410)
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})


@app.get("/me/login-failures")
def my_login_failures(u=Depends(me), db=Depends(get_db)):
    """Profile & security -> Devices -> Failed attempts."""
    return SS.failures(db, u)


# ------------------------------------------------------------------ email links: confirm address, reset password
@app.post("/auth/verify")
def verify_email(b: TokenIn, request: Request, db=Depends(get_db)):
    u = AM.verify(db, b.token)
    if SEC.is_enabled(db, u):            # two-step accounts still sign in with their code
        return {"verified": True}
    return {"verified": True, "token": auth.sign_in(db, u, sctx(request), "email_link"), "user": auth.public_user(u, db)}


@app.post("/auth/verify-code")
def verify_code(b: CodeCheckIn, request: Request, db=Depends(get_db)):
    """6 Nov: the 6-digit code from the sign-up email. Right code -> signed in."""
    LIM.take("login-from", source(request), "Too many tries.")
    try:
        u = AM.verify_code(db, b.email, b.code)
    except (Invalid, NotAllowed, LIM.TooMany):
        acct = _account(db, b.email)
        SS.failed(db, acct if acct and not acct.email_verified else None, "email_wrong", sctx(request))
        raise
    SS.passed(db, u, "email_stopped")
    if SEC.is_enabled(db, u):
        att = SS.waiting(db, u, "2fa_stopped", sctx(request))
        return {"verified": True, "mfa_required": True, "ticket": auth.make_mfa_ticket(u, att)}
    return {"verified": True, "token": auth.sign_in(db, u, sctx(request), "email_code"), "user": auth.public_user(u, db)}


class TicketIn(BaseModel):
    ticket: str


class ManualDecisionIn(BaseModel):
    approve: bool
    note: str = ""


@app.post("/auth/verification-status")
def verification_status(b: TicketIn, db=Depends(get_db)):
    """6 Nov: for the code page - may "Request manual verification" show yet, and was one sent already."""
    return MV.status(db, auth.user_from_verify_ticket(db, b.ticket))


@app.post("/auth/manual-verification")
async def manual_verification(ticket: str = Form(...), student_number: str = Form(""),
                              photo: UploadFile | None = File(None), db=Depends(get_db)):
    """6 Nov: the code never arrived - the student sends their student ID number and a photo of the card."""
    u = auth.user_from_verify_ticket(db, ticket)
    return MV.request(db, u, student_number, await photo.read() if photo else b"")


@app.get("/admin/manual-verifications")
def manual_list(u=Depends(me), db=Depends(get_db)):
    return MV.admin_list(db, u)


@app.get("/admin/manual-verifications/count")
def manual_count(u=Depends(me), db=Depends(get_db)):
    return {"pending": MV.pending_count(db, u)}


@app.get("/admin/manual-verifications/{request_id}/photo")
def manual_photo(request_id: int, u=Depends(me), db=Depends(get_db)):
    return Response(MV.photo(db, u, request_id), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.post("/admin/manual-verifications/{request_id}")
def manual_decide(request_id: int, b: ManualDecisionIn, u=Depends(me), db=Depends(get_db)):
    return MV.decide(db, u, request_id, b.approve, b.note)


@app.post("/admin/manual-verifications/{request_id}/reconsider")
def manual_reconsider(request_id: int, u=Depends(me), db=Depends(get_db)):
    return MV.reconsider(db, u, request_id)


@app.post("/auth/resend-code")
def resend_code(b: EmailIn, request: Request, db=Depends(get_db)):
    _mail_limit(b.email, request)
    return AM.resend_code(db, b.email, ctx_of(request))


@app.post("/auth/resend-verification")
def resend_verification(b: EmailIn, request: Request, db=Depends(get_db)):
    """The older link email (kept for links already sent). New screens use /auth/resend-code."""
    _mail_limit(b.email, request)
    return AM.resend_verification(db, b.email)


@app.post("/me/verification")
def my_verification(request: Request, u=Depends(me), db=Depends(get_db)):
    LIM.take("mail-email", u.email, "We've just sent you a few emails.")
    return AM.send_code(db, u, ctx_of(request))              # 6 Nov: a code, typed into the banner (was a link)


@app.post("/auth/forgot")
def forgot_password(b: EmailIn, request: Request, db=Depends(get_db)):
    CAP.require(b.captcha, source(request), "to send the reset link")
    _mail_limit(b.email, request)
    return AM.request_reset(db, b.email, ctx_of(request))


def _mail_limit(email, request):
    """'Send me a link' emails: a few per address per hour, so nobody can flood someone's inbox through NoteSynth."""
    LIM.take("mail-from", source(request), "Lots of emails have just been asked for from here.")
    LIM.take("mail-email", (email or "").strip().lower(), "We've just sent a few emails to that address.")


@app.get("/auth/reset/{token}")
def reset_check(token: str, db=Depends(get_db)):
    return AM.check_reset(db, token)


@app.post("/auth/reset")
def reset_password(b: ResetIn, db=Depends(get_db)):
    AM.reset_password(db, b.token, b.password)
    return {"ok": True}


@app.post("/me/password")
def change_password(b: PasswordIn, u=Depends(me), db=Depends(get_db)):
    AM.change_password(db, u, b.current, b.new)
    SS.end_others(db, u, getattr(u, "_sid", ""), "Password changed on another device")   # 10 Nov
    return {"token": SS.renew(db, u, getattr(u, "_sid", "")), "user": auth.public_user(u, db)}   # this one stays


# ------------------------------------------------------------------ profile picture
@app.put("/me/avatar")
async def avatar_put(file: UploadFile = File(...), u=Depends(me), db=Depends(get_db)):
    return AV.save(db, u, await file.read())


@app.delete("/me/avatar")
def avatar_delete(u=Depends(me), db=Depends(get_db)):
    return AV.remove(db, u)


@app.get("/me/avatar")
def avatar_get(u=Depends(me)):
    return Response(AV.read(u), media_type="image/jpeg")


@app.get("/auth/university")
def university_for(email: str, db=Depends(get_db)):
    """Sign-up helper: which university an email belongs to - registered, or from the world list (or none)."""
    if "@" not in email:
        return {"university": None}
    inst = auth.institution_for_email(db, email)
    if inst:
        return {"university": inst.name}
    from ..services import worldunis
    hit = worldunis.find(email)
    return {"university": hit["name"] if hit else None}


@app.get("/me")
def whoami(u=Depends(me), db=Depends(get_db)):
    return auth.public_user(u, db)


# ------------------------------------------------------------------ classes
@app.get("/classes")
def list_classes(u=Depends(me), db=Depends(get_db)):
    return C.my_classes(db, u)


@app.post("/classes")
def create_class(b: ClassIn, u=Depends(me), db=Depends(get_db)):
    c = C.create_class(db, u, b.code, b.name, b.term, b.weeks, b.allow_other_universities, unit=b.unit)
    return C.class_summary(db, u, c)


@app.post("/classes/join")
def join_class(b: JoinIn, u=Depends(me), db=Depends(get_db)):
    m = C.request_join(db, u, b.join_code)
    return {"class_id": m.class_id, "status": m.status, "outsider": m.outsider}


@app.get("/classes/{class_id}")
def get_class(class_id: int, u=Depends(me), db=Depends(get_db)):
    return C.class_summary(db, u, C.get_class(db, class_id))


@app.get("/classes/{class_id}/members")
def members(class_id: int, u=Depends(me), db=Depends(get_db)):
    cls = C.get_class(db, class_id)
    return {**C.members_view(db, u, cls), "flags_open": FL.open_count(db, cls.id)}   # a count only


@app.post("/classes/{class_id}/members/{user_id}/decide")
def decide(class_id: int, user_id: int, b: DecideIn, u=Depends(me), db=Depends(get_db)):
    m = C.decide(db, u, C.get_class(db, class_id), user_id, b.approve)
    return {"status": m.status}


@app.post("/classes/{class_id}/members/{user_id}/remove")
def remove(class_id: int, user_id: int, b: RemoveIn, u=Depends(me), db=Depends(get_db)):
    weeks = C.remove_member(db, u, C.get_class(db, class_id), user_id, b.block)
    for wid in weeks:
        RUN_BUILD(S.queue(db, wid, "member removed").id)
    return {"removed": True, "blocked": b.block, "weeks_rebuilding": weeks}


@app.post("/classes/{class_id}/members/{user_id}/unblock")
def unblock(class_id: int, user_id: int, u=Depends(me), db=Depends(get_db)):
    C.unblock(db, u, C.get_class(db, class_id), user_id)
    return {"unblocked": True}


class UnitIn(BaseModel):
    unit: str


@app.post("/classes/{class_id}/settings/unit")
def class_unit(class_id: int, b: UnitIn, u=Depends(me), db=Depends(get_db)):
    """4 Nov: organise the class by weeks or by topics (lecturer or class rep)."""
    return C.set_unit(db, u, C.get_class(db, class_id), b.unit)


@app.post("/classes/{class_id}/settings/allow-other-universities")
def allow_other(class_id: int, b: AllowIn, u=Depends(me), db=Depends(get_db)):
    n = C.set_allow_other_universities(db, u, C.get_class(db, class_id), b.allow_other_universities)
    return {"allow_other_universities": b.allow_other_universities, "pending_declined": n}


@app.post("/classes/{class_id}/rep")
def set_rep(class_id: int, b: RepIn, u=Depends(me), db=Depends(get_db)):
    """Older single-rep call: adds a rep (None removes all). New screens use /reps."""
    c = C.get_class(db, class_id)
    C.set_rep(db, u, c, b.user_id)
    return {"reps": C.rep_ids(db, c)}


@app.post("/classes/{class_id}/reps/{user_id}")
def add_rep(class_id: int, user_id: int, u=Depends(me), db=Depends(get_db)):
    return {"reps": C.set_rep_status(db, u, C.get_class(db, class_id), user_id, True)}


@app.delete("/classes/{class_id}/reps/{user_id}")
def remove_rep(class_id: int, user_id: int, u=Depends(me), db=Depends(get_db)):
    return {"reps": C.set_rep_status(db, u, C.get_class(db, class_id), user_id, False)}


@app.post("/classes/{class_id}/join-code")
def new_code(class_id: int, u=Depends(me), db=Depends(get_db)):
    c = C.new_code(db, u, C.get_class(db, class_id))
    return {"join_code": c.join_code, "expires": c.join_code_expires.isoformat()}


@app.post("/classes/{class_id}/archive")
def archive(class_id: int, b: ArchiveIn, u=Depends(me), db=Depends(get_db)):
    C.set_archived(db, u, C.get_class(db, class_id), b.archived)
    return {"archived": b.archived}


@app.post("/classes/{class_id}/end")
def end(class_id: int, u=Depends(me), db=Depends(get_db)):
    C.end_class(db, u, C.get_class(db, class_id))
    return {"status": "ended"}


@app.post("/classes/{class_id}/weeks")
def add_week(class_id: int, b: WeekTitleIn, u=Depends(me), db=Depends(get_db)):
    w = C.add_week(db, u, C.get_class(db, class_id), b.title)
    return {"id": w.id, "n": w.n, "title": w.title}


@app.patch("/weeks/{week_id}")
def rename_week(week_id: int, b: WeekTitleIn, u=Depends(me), db=Depends(get_db)):
    w = C.set_week_title(db, u, week_id, b.title)
    return {"id": w.id, "n": w.n, "title": w.title}


# ------------------------------------------------------------------ notes and class notes
@app.get("/weeks/{week_id}/note")
def read_note(week_id: int, u=Depends(me), db=Depends(get_db)):
    return N.get_note(db, u, week_id)


@app.put("/weeks/{week_id}/note")
def write_note(week_id: int, b: NoteIn, u=Depends(me), db=Depends(get_db)):
    return N.save_note(db, u, week_id, b.text, b.excluded)


@app.get("/weeks/{week_id}/synthesis")
def read_synthesis(week_id: int, u=Depends(me), db=Depends(get_db)):
    """Opening a week brings it up to date automatically if anyone's notes changed since the last build."""
    view = S.week_view(db, u, week_id)              # checks access first
    if S.auto_refresh(db, week_id, RUN_BUILD):
        view = S.week_view(db, u, week_id)
    return view


@app.post("/weeks/{week_id}/synthesis")
def rebuild(week_id: int, u=Depends(me), db=Depends(get_db)):
    """The Update button: rebuild if anything changed (or the last attempt failed); otherwise say it's current."""
    S.can_request(db, u, week_id)
    from ..db import Synthesis
    last = db.query(Synthesis).filter(Synthesis.week_id == week_id).order_by(Synthesis.version.desc()).first()
    if not (S.is_stale(db, week_id) or (last and last.status == "failed")):
        if last and last.status in ("queued", "running"):
            return {"version": last.version, "status": last.status}
        if last:
            return {"version": last.version, "status": "up-to-date"}
    s = S.queue(db, week_id, "requested")
    if s.status == "queued":
        RUN_BUILD(s.id)
    return {"version": s.version, "status": s.status}


@app.post("/me/refresh")
def refresh_mine(u=Depends(me), db=Depends(get_db)):
    """Called once at sign-in: brings every out-of-date week in the student's classes up to date."""
    return {"started": S.refresh_my_classes(db, u, RUN_BUILD) if u.role == "student" else 0}


# ------------------------------------------------------------------ uploads (photos, PDF, Word)
@app.post("/weeks/{week_id}/uploads")
async def upload(week_id: int, file: UploadFile = File(...), only_mine: bool = Form(False), u=Depends(me),
                 db=Depends(get_db)):
    """A photo / PDF / Word file for this page. A long PDF or Word file comes back as {"needs_sort": True, ...}:
    sort it into weeks first (4 Nov). only_mine: slides someone wrote on - keep only the handwriting."""
    data = await file.read()
    LIM.ai(u, _pages_to_read(file.filename or "", data))
    return UP.add(db, u, week_id, file.filename or "", data, only_mine=only_mine)


def _pages_to_read(filename, data) -> int:
    """AI steps an upload needs: a photo is one; a short PDF / Word file one per page; a long one is only counted
    when its pages are read (after sorting)."""
    name = filename.lower()
    try:
        if name.endswith(".pdf"):
            n = UP.pdf_page_count(data)
        elif name.endswith(".docx"):
            n = len(UP.docx_pages(data))
        else:
            return 1
    except Exception:
        return 1
    return 1 if n >= UP.SORT_FROM else max(1, n)


def _pages_in(ranges) -> int:
    n = 0
    for r in ranges or []:
        try:
            n += max(0, int(r.get("to", 0)) - int(r.get("from", 0)) + 1)
        except (TypeError, ValueError, AttributeError):
            pass
    return max(1, min(n, IM.MAX_READ))


# ------------------------------------------------------------------ sorting a long file into weeks (4 Nov)
class ImportReadIn(BaseModel):
    ranges: list[dict]
    only_mine: bool = False


@app.get("/imports/{import_id}")
def import_get(import_id: int, u=Depends(me), db=Depends(get_db)):
    return IM.get(db, u, import_id)


@app.get("/imports/{import_id}/pages/{page}")
def import_thumb(import_id: int, page: int, u=Depends(me), db=Depends(get_db)):
    return Response(IM.thumb(db, u, import_id, page), media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@app.post("/imports/{import_id}/read")
def import_read(import_id: int, b: ImportReadIn, u=Depends(me), db=Depends(get_db)):
    LIM.ai(u, _pages_in(b.ranges))
    return IM.read(db, u, import_id, b.ranges, b.only_mine)


@app.post("/imports/{import_id}/cancel")
def import_cancel(import_id: int, u=Depends(me), db=Depends(get_db)):
    return IM.cancel(db, u, import_id)


@app.get("/classes/{class_id}/imports")
def imports_active(class_id: int, u=Depends(me), db=Depends(get_db)):
    return IM.active(db, u, class_id)


@app.get("/weeks/{week_id}/uploads")
def uploads_list(week_id: int, u=Depends(me), db=Depends(get_db)):
    return UP.list_for(db, u, week_id)


@app.get("/uploads/{upload_id}/file")
def upload_file(upload_id: int, u=Depends(me), db=Depends(get_db)):
    data, name = UP.file_bytes(db, u, upload_id)
    import mimetypes
    return Response(data, media_type=mimetypes.guess_type(name)[0] or "application/octet-stream")


@app.patch("/uploads/{upload_id}")
def upload_patch(upload_id: int, b: UploadPatchIn, u=Depends(me), db=Depends(get_db)):
    return UP.update(db, u, upload_id, b.text, b.shared)


@app.delete("/uploads/{upload_id}")
def upload_delete(upload_id: int, u=Depends(me), db=Depends(get_db)):
    UP.remove(db, u, upload_id)
    return {"removed": True}


# ------------------------------------------------------------------ classwork
@app.get("/classes/{class_id}/tasks")
def tasks_view(class_id: int, u=Depends(me), db=Depends(get_db)):
    return T.view(db, u, class_id)


@app.post("/classes/{class_id}/tasks/seen")
def tasks_seen(class_id: int, u=Depends(me), db=Depends(get_db)):
    T.mark_seen(db, u, class_id)
    return {"ok": True}


@app.post("/classes/{class_id}/tasks")
def tasks_post(class_id: int, b: TaskIn, u=Depends(me), db=Depends(get_db)):
    from datetime import date as _date
    try:
        due = _date.fromisoformat(b.due_on) if b.due_on else None
    except ValueError:
        raise Invalid("The due date must look like 2026-10-30.")
    from ..db import Week
    w = db.get(Week, b.week_id)
    if not w or w.class_id != class_id:
        raise NotFound("No such week in this class.")
    return T.post(db, u, b.week_id, b.kind, b.title, b.details, due)


@app.delete("/tasks/{task_id}")
def tasks_delete(task_id: int, u=Depends(me), db=Depends(get_db)):
    T.remove(db, u, task_id)
    return {"removed": True}


@app.put("/weeks/{week_id}/instructions")
def week_instructions(week_id: int, b: InstructionsIn, u=Depends(me), db=Depends(get_db)):
    return T.set_instructions(db, u, week_id, b.text)


# ------------------------------------------------------------------ anonymous questions
@app.post("/classes/{class_id}/questions/preview")
def question_preview(class_id: int, b: QuestionTextIn, u=Depends(me), db=Depends(get_db)):
    LIM.ai(u)
    return Q.preview(db, u, class_id, b.text)


@app.post("/classes/{class_id}/questions")
def question_ask(class_id: int, b: AskIn, u=Depends(me), db=Depends(get_db)):
    LIM.ai(u)                             # the question is checked (and maybe reworded) by the AI
    return Q.ask(db, u, class_id, b.text, b.reword, b.shown_text)


@app.get("/classes/{class_id}/questions")
def questions_view(class_id: int, u=Depends(me), db=Depends(get_db)):
    cls = C.get_class(db, class_id)
    return Q.lecturer_view(db, u, class_id) if u.id == cls.owner_id else Q.student_view(db, u, class_id)


@app.post("/questions/{question_id}/reply")
def question_reply(question_id: int, b: ReplyIn, u=Depends(me), db=Depends(get_db)):
    return Q.reply(db, u, question_id, b.text, b.scope)


class RestrictIn(BaseModel):
    weeks: int | None = None
    scope: str | None = None


@app.post("/questions/{question_id}/restrict")
def restrict_question(question_id: int, b: RestrictIn, u=Depends(me), db=Depends(get_db)):
    return RS.from_question(db, u, question_id, b.weeks or 0)


@app.get("/classes/{class_id}/restrictions")
def restrictions_view(class_id: int, u=Depends(me), db=Depends(get_db)):
    return RS.lecturer_list(db, u, class_id)


@app.post("/restrictions/{restriction_id}/lift")
def restriction_lift(restriction_id: int, u=Depends(me), db=Depends(get_db)):
    RS.lift(db, u, restriction_id)
    return {"lifted": True}


@app.post("/questions/{question_id}/report")
def question_report(question_id: int, u=Depends(me), db=Depends(get_db)):
    return Q.report(db, u, question_id)


class DeleteManyIn(BaseModel):
    ids: list[int] = []
    all: bool = False


@app.delete("/questions/{question_id}")
def question_delete(question_id: int, u=Depends(me), db=Depends(get_db)):
    return Q.delete(db, u, question_id)


@app.post("/classes/{class_id}/questions/delete")
def questions_delete_many(class_id: int, b: DeleteManyIn, u=Depends(me), db=Depends(get_db)):
    return Q.delete_many(db, u, class_id, b.ids, b.all)


@app.delete("/live/questions/{question_id}")
def live_question_delete(question_id: int, u=Depends(me), db=Depends(get_db)):
    return LV.delete(db, u, question_id)


@app.post("/classes/{class_id}/live/questions/delete")
def live_questions_delete_many(class_id: int, b: DeleteManyIn, u=Depends(me), db=Depends(get_db)):
    return LV.delete_many(db, u, class_id, b.ids, b.all)


@app.post("/questions/{question_id}/unhide")
def question_unhide(question_id: int, u=Depends(me), db=Depends(get_db)):
    return Q.unhide(db, u, question_id)


# ------------------------------------------------------------------ push notifications (29 Oct)
class PushIn(BaseModel):
    subscription: dict
    origin: str = ""
    browser: str = ""


class PushOffIn(BaseModel):
    endpoint: str


@app.get("/push/key")
def push_key():
    return {"key": PUSH.public_key()}


@app.post("/me/push")
def push_on(b: PushIn, u=Depends(me), db=Depends(get_db)):
    return PUSH.subscribe(db, u, b.subscription, b.origin, b.browser)


@app.post("/me/push/off")
def push_off(b: PushOffIn, u=Depends(me), db=Depends(get_db)):
    return PUSH.unsubscribe(db, u, b.endpoint)


@app.get("/me/push")
def push_devices(u=Depends(me), db=Depends(get_db)):
    return {"devices": PUSH.devices(db, u)}


# ------------------------------------------------------------------ bug reports (22 Oct)
@app.post("/bugs")
async def bug_report(text: str = Form(...), page: str = Form(""), where: str = Form(""), browser: str = Form(""),
                     file: UploadFile | None = File(None), u=Depends(me), db=Depends(get_db)):
    shot = await file.read(BUG.MAX_SHOT + 1) if file is not None else None
    return BUG.create(db, u, text, page, where, browser, shot or None, (file.filename if file else "") or "")


@app.get("/admin/bugs")
def bugs_list(u=Depends(me), db=Depends(get_db)):
    return BUG.admin_list(db, u)


@app.get("/admin/bugs/new-count")
def bugs_new(u=Depends(me), db=Depends(get_db)):
    return {"new": BUG.new_count(db, u)}


class BugStatusIn(BaseModel):
    status: str


@app.post("/admin/bugs/{report_id}/status")
def bugs_status(report_id: int, b: BugStatusIn, u=Depends(me), db=Depends(get_db)):
    return BUG.set_status(db, u, report_id, b.status)


@app.delete("/admin/bugs/{report_id}")
def bugs_delete(report_id: int, u=Depends(me), db=Depends(get_db)):
    BUG.delete(db, u, report_id)
    return {"deleted": report_id}


@app.get("/admin/bugs/{report_id}/screenshot")
def bugs_shot(report_id: int, u=Depends(me), db=Depends(get_db)):
    data, name = BUG.screenshot(db, u, report_id)
    kind = "png" if name.endswith(".png") else "webp" if name.endswith(".webp") else "jpeg"
    return Response(data, media_type=f"image/{kind}")


# ------------------------------------------------------------------ administration
@app.get("/admin/universities")
def admin_universities(u=Depends(me), db=Depends(get_db)):
    return ADM.universities(db, u)


@app.post("/admin/universities")
def admin_add_university(b: UniversityIn, u=Depends(me), db=Depends(get_db)):
    return ADM.add_university(db, u, b.name, b.email_domain, b.extra_domains)


@app.patch("/admin/universities/{inst_id}")
def admin_update_university(inst_id: int, b: UniversityIn, u=Depends(me), db=Depends(get_db)):
    return ADM.update_university(db, u, inst_id, b.name, b.email_domain, b.extra_domains)


@app.get("/admin/usage")
def admin_usage(u=Depends(me), db=Depends(get_db)):
    return ADM.usage(db, u)


@app.get("/lecturer-requests")
def lecturer_requests(u=Depends(me), db=Depends(get_db)):
    return ADM.lecturer_requests(db, u)


@app.get("/lecturer-requests/{lecturer_id}/staff-id")
def lecturer_staff_id(lecturer_id: int, u=Depends(me), db=Depends(get_db)):
    return Response(SID.read(db, u, lecturer_id), media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.put("/me/staff-id")
async def staff_id_put(file: UploadFile = File(...), u=Depends(me), db=Depends(get_db)):
    return SID.replace(db, u, await file.read())


@app.post("/lecturer-requests/{lecturer_id}/reopen")
def lecturer_reopen(lecturer_id: int, u=Depends(me), db=Depends(get_db)):
    return ADM.reopen_lecturer(db, u, lecturer_id)


@app.post("/lecturer-requests/{lecturer_id}")
def lecturer_decide(lecturer_id: int, b: DecisionIn, u=Depends(me), db=Depends(get_db)):
    return ADM.decide_lecturer(db, u, lecturer_id, b.approve, b.reason)


@app.get("/admin/world-list")
def admin_world_list(u=Depends(me), db=Depends(get_db)):
    return ADM.world_list(db, u)


@app.get("/admin/domain-requests")
def admin_domain_requests(u=Depends(me), db=Depends(get_db)):
    return ADM.domain_requests(db, u)


@app.post("/admin/domain-requests/{domain}/reject")
def admin_reject_domain(domain: str, u=Depends(me), db=Depends(get_db)):
    return ADM.reject_domain(db, u, domain)


# ------------------------------------------------------------------ home screens, My notes, Search, Study aids
@app.get("/me/home")
def my_home(u=Depends(me), db=Depends(get_db)):
    return H.student_cards(db, u)


@app.get("/teach/classes")
def teach_classes(u=Depends(me), db=Depends(get_db)):
    return H.lecturer_cards(db, u)


# ------------------------------------------------------------------ Personal notes (private notes app)
class PersonalNoteIn(BaseModel):
    title: str | None = None
    body: str | None = None
    pinned: bool | None = None


@app.get("/me/personal-notes")
def personal_notes(q: str = "", u=Depends(me), db=Depends(get_db)):
    return PN.list_notes(db, u, q)


@app.post("/me/personal-notes")
def personal_note_new(b: PersonalNoteIn, u=Depends(me), db=Depends(get_db)):
    return PN.create_note(db, u, b.title or "", b.body or "")


@app.get("/me/personal-notes/{note_id}")
def personal_note(note_id: int, u=Depends(me), db=Depends(get_db)):
    return PN.get_note(db, u, note_id)


@app.put("/me/personal-notes/{note_id}")
def personal_note_save(note_id: int, b: PersonalNoteIn, u=Depends(me), db=Depends(get_db)):
    return PN.update_note(db, u, note_id, b.title, b.body, b.pinned)


@app.delete("/me/personal-notes/{note_id}")
def personal_note_delete(note_id: int, u=Depends(me), db=Depends(get_db)):
    PN.delete_note(db, u, note_id)
    return {"deleted": True}


@app.get("/me/notes")
def my_notes(u=Depends(me), db=Depends(get_db)):
    return N.my_notes(db, u)


@app.post("/notes/{note_id}/share")
def note_share(note_id: int, b: ShareIn, u=Depends(me), db=Depends(get_db)):
    r = N.set_shared(db, u, note_id, b.shared)
    s = S.queue(db, r["week_id"], "sharing changed")
    if s.status == "queued":
        RUN_BUILD(s.id)
    return r


@app.delete("/notes/{note_id}")
def note_delete(note_id: int, u=Depends(me), db=Depends(get_db)):
    week_id = N.delete_note(db, u, note_id)
    s = S.queue(db, week_id, "note deleted")
    if s.status == "queued":
        RUN_BUILD(s.id)
    return {"deleted": note_id, "week_id": week_id}


@app.get("/search")
def search(q: str, class_id: int | None = None, scope: str = "all", u=Depends(me), db=Depends(get_db)):
    return SR.search(db, u, q, class_id, scope)


@app.get("/classes/{class_id}/study/points")
def study_points(class_id: int, week: int | None = None, u=Depends(me), db=Depends(get_db)):
    return SA.key_points(db, u, class_id, week)


@app.post("/classes/{class_id}/study/cards")
def study_cards(class_id: int, week: int | None = None, u=Depends(me), db=Depends(get_db)):
    LIM.ai(u)
    return SA.flashcards(db, u, class_id, week)


@app.post("/classes/{class_id}/study/summary")
def study_summary(class_id: int, week: int | None = None, u=Depends(me), db=Depends(get_db)):
    LIM.ai(u)
    return SA.summary(db, u, class_id, week)


# ------------------------------------------------------------------ class overview (aggregates only)
class DisagreementAnswerIn(BaseModel):
    week: int
    key: str
    text: str


@app.post("/classes/{class_id}/disagreements/answer")
def answer_disagreement(class_id: int, b: DisagreementAnswerIn, u=Depends(me), db=Depends(get_db)):
    """3 Nov: the class's lecturer answers a disagreement in the class notes for the whole class."""
    return Q.answer_disagreement(db, u, class_id, b.week, b.key, b.text)


@app.get("/classes/{class_id}/overview")
def class_overview(class_id: int, u=Depends(me), db=Depends(get_db)):
    return DB.overview(db, u, class_id)


# ------------------------------------------------------------------ Ask assistant and topic briefing
@app.post("/classes/{class_id}/ask")
def assistant_ask(class_id: int, b: AssistantIn, u=Depends(me), db=Depends(get_db)):
    LIM.ai(u)
    return A.ask(db, u, class_id, b.question, b.chat_id)


@app.get("/classes/{class_id}/ask")
def assistant_history(class_id: int, u=Depends(me), db=Depends(get_db)):
    return A.history(db, u, class_id)


@app.get("/me/chats")
def chats_list(limit: int | None = None, u=Depends(me), db=Depends(get_db)):
    return A.chats(db, u, limit)


@app.get("/chats/{chat_id}")
def chat_read(chat_id: int, u=Depends(me), db=Depends(get_db)):
    return A.chat_view(db, u, chat_id)


@app.patch("/chats/{chat_id}")
def chat_rename(chat_id: int, b: ChatTitleIn, u=Depends(me), db=Depends(get_db)):
    return A.rename(db, u, chat_id, b.title)


@app.delete("/chats/{chat_id}")
def chat_delete(chat_id: int, u=Depends(me), db=Depends(get_db)):
    A.delete_chat(db, u, chat_id)
    return {"deleted": chat_id}


@app.get("/classes/{class_id}/topics")
def topics_view(class_id: int, u=Depends(me), db=Depends(get_db)):
    return TP.view(db, u, class_id)


@app.post("/classes/{class_id}/topics/refresh")
def topics_refresh(class_id: int, u=Depends(me), db=Depends(get_db)):
    LIM.ai(u)
    return TP.build(db, u, class_id)


@app.post("/classes/{class_id}/topics/{key}/retaught")
def topics_retaught(class_id: int, key: str, u=Depends(me), db=Depends(get_db)):
    return TP.retaught(db, u, class_id, key)


# ------------------------------------------------------------------ personal look
@app.get("/me/prefs")
def my_prefs(u=Depends(me), db=Depends(get_db)):
    return PF.get_prefs(db, u)


@app.put("/me/prefs")
def set_my_prefs(b: PrefsIn, u=Depends(me), db=Depends(get_db)):
    return PF.set_prefs(db, u, b.app_font, b.note_font, b.accent, b.dark, b.bg_light, b.bg_dark)


@app.delete("/me/prefs")
def reset_my_prefs(u=Depends(me), db=Depends(get_db)):
    return PF.reset_prefs(db, u)


@app.get("/classes/{class_id}/page-style")
def my_page_style(class_id: int, u=Depends(me), db=Depends(get_db)):
    return {"style": PF.get_page_style(db, u, class_id)}


@app.put("/classes/{class_id}/page-style")
def set_my_page_style(class_id: int, b: PageStyleIn, u=Depends(me), db=Depends(get_db)):
    return {"style": PF.set_page_style(db, u, class_id, b.style)}


# ------------------------------------------------------------------ profile & security
@app.get("/me/security")
def my_security(u=Depends(me), db=Depends(get_db)):
    from ..services import passkeys as PK
    return {**SEC.status(db, u), "passkeys": PK.list_for(db, u)}


@app.post("/me/2fa/start")
def twofa_start(u=Depends(me), db=Depends(get_db)):
    return SEC.start(db, u)


@app.post("/me/2fa/confirm")
def twofa_confirm(b: OtpIn, u=Depends(me), db=Depends(get_db)):
    return {"enabled": True, "recovery_codes": SEC.confirm(db, u, b.code)}


@app.post("/me/2fa/disable")
def twofa_disable(b: OtpIn, u=Depends(me), db=Depends(get_db)):
    SEC.disable(db, u, b.code)
    return {"enabled": False}


@app.post("/me/passkeys/link")
def passkey_link(u=Depends(me), db=Depends(get_db)):
    code = SEC.issue_code(db, u, "passkey_register", minutes=10)
    return {"url": f"{PUBLIC_API_URL}/passkey/register?code={code}"}


@app.delete("/me/passkeys/{passkey_id}")
def passkey_delete(passkey_id: int, u=Depends(me), db=Depends(get_db)):
    from ..services import passkeys as PK
    PK.remove(db, u, passkey_id)
    return {"removed": True}


# ------------------------------------------------------------------ QoL (quality of learning)
class QolTopicIn(BaseModel):
    text: str


class QolMarkIn(BaseModel):
    choice: str | None = None


class QolScheduleIn(BaseModel):
    first_open: str | None = None        # "YYYY-MM-DDTHH:MM", local time; empty = no schedule


class QolOpenIn(BaseModel):
    open: bool = True


@app.get("/classes/{class_id}/qol")
def qol_student(class_id: int, u=Depends(me), db=Depends(get_db)):
    return QL.student_view(db, u, class_id)


@app.get("/classes/{class_id}/qol/results")
def qol_results(class_id: int, u=Depends(me), db=Depends(get_db)):
    return QL.lecturer_view(db, u, class_id)


@app.put("/classes/{class_id}/qol/schedule")
def qol_schedule(class_id: int, b: QolScheduleIn, u=Depends(me), db=Depends(get_db)):
    return QL.set_schedule(db, u, class_id, b.first_open)


@app.post("/weeks/{week_id}/qol/topics")
def qol_add(week_id: int, b: QolTopicIn, u=Depends(me), db=Depends(get_db)):
    return QL.add_topic(db, u, week_id, b.text)


@app.post("/weeks/{week_id}/qol/open")
def qol_open(week_id: int, b: QolOpenIn, u=Depends(me), db=Depends(get_db)):
    return QL.open_now(db, u, week_id, b.open)


@app.patch("/qol/topics/{topic_id}")
def qol_edit(topic_id: int, b: QolTopicIn, u=Depends(me), db=Depends(get_db)):
    return QL.edit_topic(db, u, topic_id, b.text)


@app.delete("/qol/topics/{topic_id}")
def qol_delete(topic_id: int, u=Depends(me), db=Depends(get_db)):
    QL.delete_topic(db, u, topic_id)
    return {"deleted": True}


@app.post("/qol/topics/{topic_id}/mark")
def qol_mark(topic_id: int, b: QolMarkIn, u=Depends(me), db=Depends(get_db)):
    return QL.mark(db, u, topic_id, b.choice)


# ------------------------------------------------------------------ Live questions
class LiveAskIn(BaseModel):
    text: str
    reword: bool = False


@app.get("/me/live")
def my_live(u=Depends(me), db=Depends(get_db)):
    return LV.my_live(db, u)


@app.get("/classes/{class_id}/live")
def live_view(class_id: int, u=Depends(me), db=Depends(get_db)):
    return LV.view(db, u, class_id)


# ------------------------------------------------------------------ Download Centre (11 Nov)
class NotesDownloadIn(BaseModel):
    class_ids: list[int] = Field(default_factory=list, max_length=20)
    parts: list[str] = Field(default_factory=list, max_length=6)
    weeks: list[int] | None = Field(None, max_length=60)      # None = all weeks / topics
    format: str = "pdf"


class ReportDownloadIn(BaseModel):
    class_id: int
    parts: list[str] = Field(default_factory=list, max_length=8)
    weeks: list[int] | None = Field(None, max_length=60)
    format: str = "pdf"


def _file(data, name, media):
    from urllib.parse import quote
    return Response(data, media_type=media, headers={
        "Content-Disposition": f"attachment; filename=\"{name.encode('ascii', 'replace').decode()}\"; "
                               f"filename*=UTF-8''{quote(name)}",
        "X-NS-Filename": quote(name), "Cache-Control": "no-store"})


@app.get("/downloads/options")
def downloads_options(u=Depends(me), db=Depends(get_db)):
    return DL.options(db, u)


@app.post("/downloads/notes")
def downloads_notes(b: NotesDownloadIn, u=Depends(me), db=Depends(get_db)):
    return _file(*DL.notes_file(db, u, b.class_ids, b.parts, b.weeks, b.format))


@app.post("/downloads/report")
def downloads_report(b: ReportDownloadIn, u=Depends(me), db=Depends(get_db)):
    return _file(*DL.report_file(db, u, b.class_id, b.parts, b.weeks, b.format))


@app.get("/downloads/report/{class_id}/csv")
def downloads_report_csv(class_id: int, u=Depends(me), db=Depends(get_db)):
    return _file(*DL.report_csv(db, u, class_id))


class LiveStartIn(BaseModel):
    week_id: int | None = None          # 11 Nov: the week or topic this lecture is about
    no_week: bool = False               # ... or none: only the date says when it was


@app.post("/classes/{class_id}/live/start")
def live_start(class_id: int, b: LiveStartIn | None = None, u=Depends(me), db=Depends(get_db)):
    b = b or LiveStartIn()
    return LV.start(db, u, class_id, week_id=b.week_id, no_week=b.no_week)


class TypedAnswerIn(BaseModel):
    text: str = Field("", max_length=4000)
    important: bool = False             # "Mark as important"


@app.put("/live/questions/{question_id}/answer")
def live_type_answer(question_id: int, b: TypedAnswerIn, u=Depends(me), db=Depends(get_db)):
    return LV.type_answer(db, u, question_id, b.text, b.important)


@app.get("/classes/{class_id}/live/past")
def live_past(class_id: int, u=Depends(me), db=Depends(get_db)):
    return LV.past_sessions(db, u, class_id)


@app.put("/live/saved/{saved_id}/answer")
def live_saved_answer(saved_id: int, b: TypedAnswerIn, u=Depends(me), db=Depends(get_db)):
    return LV.type_saved_answer(db, u, saved_id, b.text, b.important)


@app.delete("/live/saved/{saved_id}")
def live_saved_delete(saved_id: int, u=Depends(me), db=Depends(get_db)):
    return LV.delete_saved(db, u, saved_id)


@app.post("/classes/{class_id}/live/end")
def live_end(class_id: int, u=Depends(me), db=Depends(get_db)):
    return LV.end(db, u, class_id)


@app.post("/classes/{class_id}/live/questions")
def live_ask(class_id: int, b: LiveAskIn, u=Depends(me), db=Depends(get_db)):
    LIM.ai(u)
    return LV.ask(db, u, class_id, b.text, b.reword)


@app.post("/live/questions/{question_id}/vote")
def live_vote(question_id: int, u=Depends(me), db=Depends(get_db)):
    return LV.vote(db, u, question_id)


@app.post("/live/questions/{question_id}/hide")
def live_hide(question_id: int, u=Depends(me), db=Depends(get_db)):
    return LV.hide(db, u, question_id)


@app.post("/live/questions/{question_id}/unhide")
def live_unhide(question_id: int, u=Depends(me), db=Depends(get_db)):
    return LV.hide(db, u, question_id, hidden=False)


@app.post("/live/questions/{question_id}/restrict")
def live_restrict(question_id: int, b: RestrictIn, u=Depends(me), db=Depends(get_db)):
    return RS.from_live(db, u, question_id, b.scope or str(b.weeks or ""))


class AnsweredIn(BaseModel):
    answered: bool = True


class ChoiceIn(BaseModel):
    choice: str | None = None


class PulseIn(BaseModel):
    prompt: str = ""


@app.post("/live/questions/{question_id}/answered")
def live_answered(question_id: int, b: AnsweredIn, u=Depends(me), db=Depends(get_db)):
    return LV.answered(db, u, question_id, b.answered)


@app.post("/live/questions/{question_id}/understood")
def live_understood(question_id: int, b: ChoiceIn, u=Depends(me), db=Depends(get_db)):
    return LV.answer_mark(db, u, question_id, b.choice)


@app.post("/classes/{class_id}/live/pulse")
def live_pulse_open(class_id: int, b: PulseIn, u=Depends(me), db=Depends(get_db)):
    return LV.pulse_open(db, u, class_id, b.prompt)


@app.post("/classes/{class_id}/live/pulse/close")
def live_pulse_close(class_id: int, u=Depends(me), db=Depends(get_db)):
    return LV.pulse_close(db, u, class_id)


@app.post("/classes/{class_id}/live/pulse/vote")
def live_pulse_vote(class_id: int, b: ChoiceIn, u=Depends(me), db=Depends(get_db)):
    return LV.pulse_vote(db, u, class_id, b.choice or "")


@app.get("/live-screen/{token}", response_class=HTMLResponse)
def live_screen(token: str):
    return pages.live_screen_page(token)


@app.get("/live-screen/{token}/data")
def live_screen_data(token: str, db=Depends(get_db)):
    return LV.screen(db, token)


# ------------------------------------------------------------------ passkey pages (top-level, no login token)
@app.get("/passkey/register", response_class=HTMLResponse)
def passkey_register_page(code: str = ""):
    return pages.passkey_register_page(code, UI_URL)


@app.post("/passkey/register/options")
def passkey_register_options(b: PasskeyOptionsIn, db=Depends(get_db)):
    from ..services import passkeys as PK
    u = SEC.redeem_code(db, b.code, "passkey_register", consume=False)
    return PK.registration_options(db, u)


@app.post("/passkey/register/verify")
def passkey_register_verify(b: PasskeyVerifyIn, db=Depends(get_db)):
    from ..services import passkeys as PK
    u = SEC.redeem_code(db, b.code, "passkey_register", consume=False)
    p = PK.register(db, u, b.challenge_id, b.credential, b.name)
    SEC.redeem_code(db, b.code, "passkey_register")          # used up only once it worked
    return {"added": True, "name": p.name}


@app.get("/passkey/login", response_class=HTMLResponse)
def passkey_login_page():
    return pages.passkey_login_page(UI_URL)


@app.post("/passkey/login/options")
def passkey_login_options(db=Depends(get_db)):
    from ..services import passkeys as PK
    return PK.authentication_options(db)


@app.post("/passkey/login/verify")
def passkey_login_verify(b: PasskeyVerifyIn, request: Request, db=Depends(get_db)):
    from ..services import passkeys as PK
    try:
        u = PK.authenticate(db, b.challenge_id, b.credential)
    except (NotAllowed, Invalid):
        from sqlalchemy import select
        from ..db import Passkey, User
        p = db.scalar(select(Passkey).where(Passkey.credential_id == str((b.credential or {}).get("id", ""))))
        if p:                                    # a registered passkey that didn't check out: shown to its owner
            SS.failed(db, db.get(User, p.user_id), "passkey", sctx(request, b.tz))
        raise
    code = SEC.issue_code(db, u, "login", minutes=2)
    return {"redirect": f"{UI_URL}/?login={code}"}


# ------------------------------------------------------------------ classroom projector
@app.get("/present/{join_code}", response_class=HTMLResponse)
def present(join_code: str, db=Depends(get_db)):
    """The join code across the whole screen. Public on purpose: it is shown on a projector anyway."""
    from sqlalchemy import select
    from ..db import Class
    c = db.scalar(select(Class).where(Class.join_code == join_code.upper()))
    if not c or c.status != "active":
        raise NotFound("No such join code.")
    return pages.present_page(c.join_code, f"{c.name} · {c.code}", UI_URL)


# ------------------------------------------------------------------ flag-and-review (class rep)
@app.post("/claims/{claim_id}/flag")
def flag_point(claim_id: int, b: FlagIn, u=Depends(me), db=Depends(get_db)):
    return FL.flag(db, u, claim_id, b.reason)


@app.get("/classes/{class_id}/flags")
def flags_review(class_id: int, u=Depends(me), db=Depends(get_db)):
    return FL.review_list(db, u, class_id)


@app.post("/classes/{class_id}/flags/{key}")
def flags_decide(class_id: int, key: int, b: FlagDecisionIn, u=Depends(me), db=Depends(get_db)):
    week_id = FL.decide(db, u, class_id, key, b.remove)
    if week_id:
        s = S.queue(db, week_id, "flagged statement removed")
        if s.status == "queued":
            RUN_BUILD(s.id)
    return {"removed": bool(week_id) or b.remove, "rebuilding_week": week_id}


# ------------------------------------------------------------------ figures in the class notes (9 Nov)
class FigurePatchIn(BaseModel):
    hidden: bool


class FigureSharingIn(BaseModel):
    share: bool


@app.get("/figures/{figure_id}/image")
def figure_image(figure_id: int, wide: bool = False, u=Depends(me), db=Depends(get_db)):
    """The cut-out drawing (wide=1: with a little around it). Never the rest of anyone's page."""
    return Response(FIG.picture(db, u, figure_id, wide), media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=3600"})


@app.post("/figures/{figure_id}/flag")
def figure_flag(figure_id: int, b: FlagIn, u=Depends(me), db=Depends(get_db)):
    return FIG.flag(db, u, figure_id, b.reason)


@app.patch("/figures/{figure_id}")
def figure_patch(figure_id: int, b: FigurePatchIn, u=Depends(me), db=Depends(get_db)):
    """The author's "Don't use my drawing" / "Use it again"."""
    return FIG.set_hidden(db, u, figure_id, b.hidden)


@app.get("/me/figure-sharing")
def figure_sharing(u=Depends(me)):
    return FIG.sharing(u)


@app.put("/me/figure-sharing")
def figure_sharing_set(b: FigureSharingIn, u=Depends(me), db=Depends(get_db)):
    return FIG.set_sharing(db, u, b.share)

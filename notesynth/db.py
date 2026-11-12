"""
Database schema v2 (17 Oct 2026) - replaces the module/topic schema of v1.

Follows the spec amendments of 15 Oct (classes organised by WEEK, notes shared by
default with per-sentence opt-out, lecturers never read notes) and 17 Oct (class
integrity: students from other universities, removal, block list).

Plain English, one line per table:
  institutions      universities, recognised by email domain (apu.edu.my, ...)
  users             students, lecturers and admins; each belongs to one university
  classes           a lecturer's class (one cohort), with its join code and settings
  weeks             Week 1..N of a class - the unit everything is organised by
  memberships       who is in which class: pending / active / declined / removed
  class_blocks      people a lecturer has stopped from rejoining a class
  notes             one student's notebook page for one week (typed text for now)
  syntheses         one build of a week's class notes (versioned, never overwritten)
  claim_units       the statements the build used, each tied to its note and author
  synthesis_claims  each sentence of the class notes, with its check results
  citations         which statements each sentence rests on
  disagreements     pairs of statements by different students that cannot both be true
  totp_secrets, recovery_codes, passkeys, auth_challenges, one_time_codes
                    account security: authenticator-app 2FA and passkeys (18 Oct)
  user_prefs, class_prefs  each user's look: fonts, theme colour, notebook page style per class
  uploads           photos / PDFs / Word files added to a notebook page, with their text
  week_instructions, tasks, task_seen   the lecturer's classwork (post only)
  questions, question_replies           anonymous questions to the lecturer
  ask_log, topic_briefings              the Ask assistant's questions, and the lecturer's topic briefing
  flags                                 statements classmates flagged as unusable, for the class rep to review
  email_tokens                          links sent by email (confirm address, reset password), hashed
  domain_requests, study_aids           unknown sign-up domains for the admin; cached flashcards / summaries

Rules the schema itself enforces are CHECK constraints; rules about who may see what
live in services/ (e.g. lecturers never read notes).
"""
from datetime import date, datetime, timezone

from sqlalchemy import (Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Integer,
                        String, Text, UniqueConstraint, create_engine, event)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from .config import DATABASE_URL


def now():
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Institution(Base):
    __tablename__ = "institutions"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    email_domain: Mapped[str] = mapped_column(String(200), unique=True)      # the main domain
    # more domains of the same university, space-separated (apiit.edu.my next to apu.edu.my) - 30 Oct
    extra_domains: Mapped[str] = mapped_column(Text, default="")
    country: Mapped[str] = mapped_column(String(100), default="")
    source: Mapped[str] = mapped_column(String(20), default="admin")         # admin / world (added at sign-up)

    def domains(self) -> list[str]:
        return [self.email_domain.lower()] + [d for d in (self.extra_domains or "").lower().split() if d]


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    institution_id: Mapped[int] = mapped_column(ForeignKey("institutions.id"), index=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    display_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20), default="student")
    # lecturers must be approved (by the admin, or a verified colleague at the same university)
    lecturer_status: Mapped[str] = mapped_column(String(20), default="none")
    # "Request lecturer access" (interface v5): what the reviewer needs, and who decided
    department: Mapped[str] = mapped_column(String(200), default="")
    profile_url: Mapped[str] = mapped_column(String(300), default="")
    teaches: Mapped[str] = mapped_column(String(300), default="")
    decided_by: Mapped[int | None] = mapped_column(Integer, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decline_reason: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=True)    # sign-up sets False until confirmed
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    avatar: Mapped[str] = mapped_column(String(300), default="")           # path of the profile picture, if any
    staff_id_image: Mapped[str] = mapped_column(String(300), default="")   # lecturer request proof (2 Nov)
    avatar_v: Mapped[int] = mapped_column(Integer, default=0)              # bumps on change (browser caching)
    share_figures: Mapped[bool] = mapped_column(Boolean, default=True)     # 9 Nov: my drawings may go in class notes
    __table_args__ = (
        CheckConstraint("role IN ('student','lecturer','admin')", name="ck_user_role"),
        CheckConstraint("lecturer_status IN ('none','pending','approved','declined')", name="ck_lect_status"),
    )


class Class(Base):
    __tablename__ = "classes"
    id: Mapped[int] = mapped_column(primary_key=True)
    institution_id: Mapped[int] = mapped_column(ForeignKey("institutions.id"), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))            # the lecturer
    rep_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)   # unused since 19 Oct (Membership.is_rep)
    code: Mapped[str] = mapped_column(String(50))                            # e.g. CT087-3-3
    name: Mapped[str] = mapped_column(String(200))
    term: Mapped[str] = mapped_column(String(100), default="")
    join_code: Mapped[str] = mapped_column(String(20), unique=True)
    join_code_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Class integrity (17 Oct): off = only the class's own university can join
    allow_other_universities: Mapped[bool] = mapped_column(Boolean, default=False)
    # QoL (21 Oct): when week 1's check-in opens (UTC); week n opens 7*(n-1) days later. None = no schedule.
    qol_first_open: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 4 Nov: "week" (Week 1, Week 2 ...) or "topic" (Topic 1 ... - a topic can run over several weeks). Only the
    # labels change; the units underneath (table weeks) are the same, so switching never moves any notes.
    unit_kind: Mapped[str] = mapped_column(String(10), default="week")
    status: Mapped[str] = mapped_column(String(20), default="active")
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 10 Nov: the lecturer offered this class to a colleague (who accepts or declines)
    transfer_to: Mapped[int | None] = mapped_column(Integer, nullable=True)
    transfer_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("status IN ('active','ended')", name="ck_class_status"),)


class Week(Base):
    __tablename__ = "weeks"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), index=True)
    n: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200), default="")
    qol_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)   # opened by hand
    __table_args__ = (UniqueConstraint("class_id", "n"),)


class Membership(Base):
    __tablename__ = "memberships"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    # stored when they ask to join, so "from another university" never has to be recomputed
    home_institution_id: Mapped[int] = mapped_column(ForeignKey("institutions.id"))
    outsider: Mapped[bool] = mapped_column(Boolean, default=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    removed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    archived: Mapped[bool] = mapped_column(Boolean, default=False)   # student hid it from their own list
    # class rep (19 Oct): a class can have up to MAX_REPS reps, appointed by the lecturer
    is_rep: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (
        UniqueConstraint("class_id", "user_id"),
        CheckConstraint("status IN ('pending','active','declined','removed')", name="ck_member_status"),
    )


class ClassBlock(Base):
    __tablename__ = "class_blocks"
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    blocked_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    blocked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Note(Base):
    """One student's notebook page for one week. Notes are owned by the USER, not the
    membership - so removing someone from a class never deletes their notes."""
    __tablename__ = "notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    raw_text: Mapped[str] = mapped_column(Text, default="")
    # "Don't share": JSON list of [start, end] character ranges kept out of the class pool
    excluded: Mapped[str] = mapped_column(Text, default="[]")
    # My notes > "Stop sharing": the whole page is left out of the class notes (until "Share again")
    shared: Mapped[bool] = mapped_column(Boolean, default=True)
    # statements the class rep removed after classmates flagged them (kept on the author's own page)
    moderated: Mapped[str] = mapped_column(Text, default="[]")
    source_type: Mapped[str] = mapped_column(String(10), default="typed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint("week_id", "author_id"),
        CheckConstraint("source_type IN ('typed','image','pdf','docx','mixed')", name="ck_note_source"),
    )


class Synthesis(Base):
    __tablename__ = "syntheses"
    id: Mapped[int] = mapped_column(primary_key=True)
    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="queued")
    reason: Mapped[str] = mapped_column(String(200), default="")      # e.g. "requested", "member removed"
    error: Mapped[str] = mapped_column(Text, default="")
    model_name: Mapped[str] = mapped_column(String(100), default="")
    n_contributors: Mapped[int] = mapped_column(Integer, default=0)
    n_units: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (
        UniqueConstraint("week_id", "version"),
        CheckConstraint("status IN ('queued','running','done','failed')", name="ck_synth_status"),
    )


class ClaimUnit(Base):
    __tablename__ = "claim_units"
    id: Mapped[int] = mapped_column(primary_key=True)
    synthesis_id: Mapped[int] = mapped_column(ForeignKey("syntheses.id", ondelete="CASCADE"), index=True)
    uid: Mapped[int] = mapped_column(Integer)              # the number the LLM saw and cited
    note_id: Mapped[int] = mapped_column(ForeignKey("notes.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    line: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


class SynthesisClaim(Base):
    __tablename__ = "synthesis_claims"
    id: Mapped[int] = mapped_column(primary_key=True)
    synthesis_id: Mapped[int] = mapped_column(ForeignKey("syntheses.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(200), default="")
    text: Mapped[str] = mapped_column(Text)
    # Stored, not computed: withheld sentences stay on record (the IR promises fallback is logged, not concealed)
    kept: Mapped[bool] = mapped_column(Boolean)
    why: Mapped[str] = mapped_column(String(40))           # checked / not-in-notes / disagreement-safeguard / nli-fallback
    nli: Mapped[float] = mapped_column(Float)
    check: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    contributors: Mapped[int] = mapped_column(Integer, default=0)
    in_disagreement: Mapped[bool] = mapped_column(Boolean, default=False)


class Citation(Base):
    __tablename__ = "citations"
    claim_id: Mapped[int] = mapped_column(ForeignKey("synthesis_claims.id", ondelete="CASCADE"), primary_key=True)
    unit_id: Mapped[int] = mapped_column(ForeignKey("claim_units.id", ondelete="CASCADE"), primary_key=True)


class Disagreement(Base):
    __tablename__ = "disagreements"
    id: Mapped[int] = mapped_column(primary_key=True)
    synthesis_id: Mapped[int] = mapped_column(ForeignKey("syntheses.id", ondelete="CASCADE"), index=True)
    unit_a: Mapped[int] = mapped_column(ForeignKey("claim_units.id", ondelete="CASCADE"))
    unit_b: Mapped[int] = mapped_column(ForeignKey("claim_units.id", ondelete="CASCADE"))
    nli: Mapped[float] = mapped_column(Float)


# ------------------------------------------------------------------ account security (18 Oct 2026)
class TotpSecret(Base):
    """Two-step verification with an authenticator app (RFC 6238). The secret is stored encrypted."""
    __tablename__ = "totp_secrets"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    secret_enc: Mapped[str] = mapped_column(String(300))
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_step: Mapped[int] = mapped_column(Integer, default=0)       # stops a code being used twice
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RecoveryCode(Base):
    """One-time backup codes for when the phone is lost. Only hashes are stored."""
    __tablename__ = "recovery_codes"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str] = mapped_column(String(100))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Passkey(Base):
    """A WebAuthn passkey (Touch ID, phone, security key). Only the PUBLIC key is stored."""
    __tablename__ = "passkeys"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    credential_id: Mapped[str] = mapped_column(String(600), unique=True)     # base64url
    public_key: Mapped[str] = mapped_column(Text)                             # base64url COSE key
    sign_count: Mapped[int] = mapped_column(Integer, default=0)
    name: Mapped[str] = mapped_column(String(100), default="Passkey")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AuthChallenge(Base):
    """A one-time WebAuthn challenge (5 minutes)."""
    __tablename__ = "auth_challenges"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    purpose: Mapped[str] = mapped_column(String(20))                          # register / login
    challenge: Mapped[str] = mapped_column(String(200))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class OneTimeCode(Base):
    """Short-lived single-use codes: opening the passkey page, handing a passkey sign-in back
    to the interface. Only hashes are stored."""
    __tablename__ = "one_time_codes"
    code_hash: Mapped[str] = mapped_column(String(100), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    purpose: Mapped[str] = mapped_column(String(30))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used: Mapped[bool] = mapped_column(Boolean, default=False)


# ------------------------------------------------------------------ personal look (18 Oct 2026)
class UserPrefs(Base):
    """A user's own Settings: app font, notes font, theme colour (keys from notesynth/design.py)."""
    __tablename__ = "user_prefs"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    app_font: Mapped[str] = mapped_column(String(40))
    note_font: Mapped[str] = mapped_column(String(40))
    accent: Mapped[str] = mapped_column(String(40))
    dark: Mapped[bool] = mapped_column(Boolean, default=False)      # NoteSynth's own pure-black dark mode
    bg_light: Mapped[str] = mapped_column(String(40), default="mist")   # 10 Nov: background behind the glass
    bg_dark: Mapped[str] = mapped_column(String(40), default="glow")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ClassPrefs(Base):
    """A student's notebook page style for ONE class (plain, ruled, squared, ...). Only they see it."""
    __tablename__ = "class_prefs"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), primary_key=True)
    page_style: Mapped[str] = mapped_column(String(30), default="plain")


# ------------------------------------------------------------------ uploads, classwork, questions (18 Oct 2026)
class Upload(Base):
    """A photo, PDF or Word file a student added to their notebook page. Files live on disk
    (UPLOAD_DIR); the database keeps the path and the text read from it."""
    __tablename__ = "uploads"
    id: Mapped[int] = mapped_column(primary_key=True)
    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))                  # image / pdf / docx
    filename: Mapped[str] = mapped_column(String(255))
    path: Mapped[str] = mapped_column(String(500))
    size: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text, default="")           # OCR or extracted text (editable)
    shared: Mapped[bool] = mapped_column(Boolean, default=True)    # photo text used in the class notes
    status: Mapped[str] = mapped_column(String(20), default="done")
    error: Mapped[str] = mapped_column(Text, default="")
    figures_checked: Mapped[bool] = mapped_column(Boolean, default=False)   # 9 Nov: looked at for drawn figures
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("kind IN ('image','pdf','docx')", name="ck_upload_kind"),)


class DataExport(Base):
    """A copy of everything in an account, as a ZIP (10 Nov 2026). It's never downloaded from the app itself: the
    link goes to the account's email (a stolen sign-in alone can't take the data), works for 7 days and 3 downloads."""
    __tablename__ = "data_exports"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="processing")     # processing / sent / failed / expired
    token_hash: Mapped[str] = mapped_column(String(64), default="", index=True)
    path: Mapped[str] = mapped_column(String(500), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    downloads: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AccountDeletion(Base):
    """A confirmed request to delete an account for good (10 Nov 2026). The account keeps working for 7 days and
    the owner can cancel; a reminder goes out a day before; then everything is erased (services/accountdeletion.py)."""
    __tablename__ = "account_deletions"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    delete_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LoginSession(Base):
    """One signed-in browser or device (10 Nov 2026). Every sign-in token carries this row's random sid; a request
    with a token whose session was ended (signed out, or signed out from another device) is refused. Shown in
    Profile & security -> Devices."""
    __tablename__ = "login_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    sid: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    device_key: Mapped[str] = mapped_column(String(64), default="")      # hash of the browser's device cookie
    method: Mapped[str] = mapped_column(String(40), default="password")  # password / two-step / passkey / email code
    ip: Mapped[str] = mapped_column(String(64), default="")              # at sign-in
    ip_last: Mapped[str] = mapped_column(String(64), default="")         # most recent
    user_agent: Mapped[str] = mapped_column(String(500), default="")
    device: Mapped[str] = mapped_column(String(120), default="")         # "Chrome 141 on macOS"
    device_type: Mapped[str] = mapped_column(String(20), default="")     # Phone / Tablet / Computer
    time_zone: Mapped[str] = mapped_column(String(64), default="")       # the device's own setting, e.g. Asia/Kuala_Lumpur
    place: Mapped[str] = mapped_column(String(200), default="")          # approximate, from the IP address
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_reason: Mapped[str] = mapped_column(String(80), default="")


class LoginFailure(Base):
    """A sign-in to this account that didn't get through (10 Nov 2026): wrong password, wrong two-step code, stopped
    at two-step verification, and so on. Repeats of the same thing from the same device within 10 minutes are one row
    with a count. 'pending' rows are sign-ins waiting at a later step; they count as stopped once that step expires."""
    __tablename__ = "login_failures"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    stage: Mapped[str] = mapped_column(String(30))
    count: Mapped[int] = mapped_column(Integer, default=1)
    pending: Mapped[bool] = mapped_column(Boolean, default=False)
    ip: Mapped[str] = mapped_column(String(64), default="")
    user_agent: Mapped[str] = mapped_column(String(500), default="")
    device: Mapped[str] = mapped_column(String(120), default="")
    device_type: Mapped[str] = mapped_column(String(20), default="")
    time_zone: Mapped[str] = mapped_column(String(64), default="")
    place: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Figure(Base):
    """A drawn figure found in a student's photo or PDF/Word page (9 Nov 2026): an anatomy diagram, a floor plan,
    a geometric sketch. Found by the AI (services/figures.py), cut out, and shown in the class notes next to the point
    it belongs to. Only the cut-out (and a little around it) is ever shown to classmates - never the rest of the page."""
    __tablename__ = "figures"
    id: Mapped[int] = mapped_column(primary_key=True)
    upload_id: Mapped[int] = mapped_column(ForeignKey("uploads.id", ondelete="CASCADE"), index=True)
    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    path: Mapped[str] = mapped_column(String(500))                  # the cut-out (JPEG)
    wide_path: Mapped[str] = mapped_column(String(500), default="")  # the cut-out with a little around it
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    box: Mapped[str] = mapped_column(String(200), default="[]")      # [left, top, right, bottom], 0-1 of the page
    kind: Mapped[str] = mapped_column(String(100), default="")
    caption: Mapped[str] = mapped_column(String(500), default="")
    labels: Mapped[str] = mapped_column(Text, default="[]")         # JSON list of the words written on it
    seq: Mapped[int] = mapped_column(Integer, default=0)            # order within the file
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)    # the author chose "don't use my drawing"
    removed: Mapped[bool] = mapped_column(Boolean, default=False)   # the class rep removed it after flags
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SynthesisFigure(Base):
    """Where a figure goes in one build of the class notes: after a point (claim_id) or, if it matches no point,
    with the other drawings at the end. Figures showing the same thing share a group (shown once, "drawn by N")."""
    __tablename__ = "synthesis_figures"
    id: Mapped[int] = mapped_column(primary_key=True)
    synthesis_id: Mapped[int] = mapped_column(ForeignKey("syntheses.id", ondelete="CASCADE"), index=True)
    figure_id: Mapped[int] = mapped_column(ForeignKey("figures.id", ondelete="CASCADE"), index=True)
    claim_id: Mapped[int | None] = mapped_column(ForeignKey("synthesis_claims.id", ondelete="CASCADE"), nullable=True)
    group_id: Mapped[int] = mapped_column(Integer)                  # the figure id shown first for the group
    seq: Mapped[int] = mapped_column(Integer, default=0)
    score: Mapped[float] = mapped_column(Float, default=0.0)        # how well it matched its point (record only)


class FileImport(Base):
    """A long PDF / Word file a student is sorting into weeks or topics before it's read (4 Nov). The file lives on
    disk until it's read (then each week's piece is an Upload pointing at the same file) or cancelled."""
    __tablename__ = "file_imports"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    from_week_id: Mapped[int | None] = mapped_column(ForeignKey("weeks.id"), nullable=True)   # where it was added
    kind: Mapped[str] = mapped_column(String(10))                  # pdf / docx
    filename: Mapped[str] = mapped_column(String(255))
    path: Mapped[str] = mapped_column(String(500))
    size: Mapped[int] = mapped_column(Integer)
    pages: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="sorting")   # sorting / reading / done / failed / cancelled
    plan: Mapped[str] = mapped_column(Text, default="[]")         # [{"from", "to", "week_id"}]
    only_mine: Mapped[bool] = mapped_column(Boolean, default=False)
    done: Mapped[int] = mapped_column(Integer, default=0)          # pages read so far
    total: Mapped[int] = mapped_column(Integer, default=0)         # pages to read
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class WeekInstruction(Base):
    """The lecturer's instructions for one week (shown at the top of the students' Tasks tab)."""
    __tablename__ = "week_instructions"
    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id"), primary_key=True)
    text: Mapped[str] = mapped_column(Text, default="")
    updated_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Task(Base):
    """Classwork posted by the lecturer. Post only: students hand work in through the usual system."""
    __tablename__ = "tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), index=True)
    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    details: Mapped[str] = mapped_column(Text, default="")
    due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("kind IN ('assignment','class_task','question')", name="ck_task_kind"),)


class TaskSeen(Base):
    """When a student last opened the Tasks tab of a class (for the 'N new' badge)."""
    __tablename__ = "task_seen"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), primary_key=True)
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Question(Base):
    """An anonymous question to the lecturer. The lecturer NEVER sees asker_id; it exists only so
    replies reach the right student and abuse can be handled."""
    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), index=True)
    asker_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    original_text: Mapped[str] = mapped_column(Text)               # only the asker sees this
    shown_text: Mapped[str] = mapped_column(Text)                  # what the lecturer sees
    reworded: Mapped[bool] = mapped_column(Boolean, default=True)
    # may be inappropriate (services/moderation.py): shown hidden behind a warning until someone chooses to see it
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    # 3 Nov: "disagreement" = the lecturer's own whole-class answer to a disagreement in the class notes (no student
    # asked it; asker_id is the lecturer). ref identifies the disagreement (week + its two versions).
    kind: Mapped[str] = mapped_column(String(20), default="student")
    ref: Mapped[str] = mapped_column(String(80), default="")
    __table_args__ = (CheckConstraint("status IN ('open','answered','hidden')", name="ck_question_status"),)


class QuestionRestriction(Base):
    """The lecturer stopped the (to them unknown) asker of a question from asking more, in one class.
    kind "weeks": until `until` (regular and live questions). kind "session": for one live session only."""
    __tablename__ = "question_restrictions"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)       # never shown to the lecturer
    kind: Mapped[str] = mapped_column(String(10))
    until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    live_session_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    because: Mapped[str] = mapped_column(Text, default="")                          # the question it was for
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    lifted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (CheckConstraint("kind IN ('weeks','session')", name="ck_restriction_kind"),)


class LiveSession(Base):
    """Live Questions during a lecture. 11 Nov: when it ends, its questions are SAVED (LiveSavedQuestion: the words,
    the Me-too count, answered in class, the lecturer's typed answer) - never who asked; votes and the asker link
    are deleted as before. Hidden questions are not saved."""
    __tablename__ = "live_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), index=True)
    started_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))              # automatic end
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    screen_token: Mapped[str] = mapped_column(String(64), unique=True)               # projector page
    n_questions: Mapped[int] = mapped_column(Integer, default=0)
    n_askers: Mapped[int] = mapped_column(Integer, default=0)
    n_votes: Mapped[int] = mapped_column(Integer, default=0)
    # 11 Nov: the week or topic the lecture was about (picked when starting); None = only the date says when
    week_id: Mapped[int | None] = mapped_column(ForeignKey("weeks.id"), nullable=True)


class LiveQuestion(Base):
    __tablename__ = "live_questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("live_sessions.id"), index=True)
    asker_id: Mapped[int] = mapped_column(ForeignKey("users.id"))                    # deleted with the question
    text: Mapped[str] = mapped_column(Text)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)       # may be inappropriate: shown hidden
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)   # lecturer marked
    answer_text: Mapped[str] = mapped_column(Text, default="")          # 11 Nov: the lecturer's typed answer
    important: Mapped[bool] = mapped_column(Boolean, default=False)     # ... ticked "Mark as important"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class LiveSavedQuestion(Base):
    """11 Nov: a live question kept after its session ended - anonymous (no asker), with its Me-too count, whether
    it was answered in class, students' Got it / Still unsure counts, and the lecturer's typed answer (an important
    note: the lecturer can add or edit it after the lecture too)."""
    __tablename__ = "live_saved_questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("live_sessions.id"), index=True)
    text: Mapped[str] = mapped_column(Text)
    me_too: Mapped[int] = mapped_column(Integer, default=0)
    answered_in_class: Mapped[bool] = mapped_column(Boolean, default=False)
    got: Mapped[int] = mapped_column(Integer, default=0)
    issue: Mapped[int] = mapped_column(Integer, default=0)
    answer_text: Mapped[str] = mapped_column(Text, default="")
    important: Mapped[bool] = mapped_column(Boolean, default=False)     # the lecturer ticked "Mark as important"
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class LiveVote(Base):
    """'Me too' on a live question (one per student per question)."""
    __tablename__ = "live_votes"
    question_id: Mapped[int] = mapped_column(ForeignKey("live_questions.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)


class LiveAnswerMark(Base):
    """After the lecturer marks a live question answered: 'got it' or 'still unsure' (anonymous, changeable)."""
    __tablename__ = "live_answer_marks"
    question_id: Mapped[int] = mapped_column(ForeignKey("live_questions.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    choice: Mapped[str] = mapped_column(String(10))
    __table_args__ = (CheckConstraint("choice IN ('got','issue')", name="ck_live_answer_choice"),)


class LivePulse(Base):
    """A quick 'Got it? / Lost?' the lecturer asks during a live session."""
    __tablename__ = "live_pulses"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("live_sessions.id"), index=True)
    prompt: Mapped[str] = mapped_column(String(200), default="")
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    n_got: Mapped[int] = mapped_column(Integer, default=0)      # 11 Nov: kept when the session ends (votes deleted)
    n_lost: Mapped[int] = mapped_column(Integer, default=0)


class LivePulseVote(Base):
    __tablename__ = "live_pulse_votes"
    pulse_id: Mapped[int] = mapped_column(ForeignKey("live_pulses.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    choice: Mapped[str] = mapped_column(String(10))
    __table_args__ = (CheckConstraint("choice IN ('got','lost')", name="ck_pulse_choice"),)


class QolTopic(Base):
    """QoL (quality of learning, 21 Oct): a sub-topic the lecturer lists for a week."""
    __tablename__ = "qol_topics"
    id: Mapped[int] = mapped_column(primary_key=True)
    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id"), index=True)
    text: Mapped[str] = mapped_column(String(300))
    seq: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class QolMark(Base):
    """A student's anonymous 'got it' / 'still have issues' on a sub-topic. They can change it any time."""
    __tablename__ = "qol_marks"
    topic_id: Mapped[int] = mapped_column(ForeignKey("qol_topics.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    choice: Mapped[str] = mapped_column(String(10))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("choice IN ('got','issue')", name="ck_qol_choice"),)


class PersonalNote(Base):
    """Personal notes (19 Oct): a private notes app outside any class - shopping lists, to-dos, anything.
    Never read by the class notes, study aids, Ask, search, the dashboard or anyone but its owner."""
    __tablename__ = "personal_notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(Text, default="")
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class QuestionReply(Base):
    __tablename__ = "question_replies"
    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(String(10))                 # private (the asker) / class (everyone)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("scope IN ('private','class')", name="ck_reply_scope"),)


class AskLog(Base):
    """A question put to the Ask assistant. Only the student who asked ever sees it or its answer.
    The lecturer sees topics built from many of these - never one question, never who asked."""
    __tablename__ = "ask_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text, default="{}")            # JSON, shown back to the student only
    covered: Mapped[bool] = mapped_column(Boolean, default=False)
    weeks: Mapped[str] = mapped_column(String(200), default="[]")      # JSON week numbers the answer came from
    disagreement_weeks: Mapped[str] = mapped_column(String(200), default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    retaught_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    chat_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)    # NoteGenie chat (22 Oct)


class AskChat(Base):
    """A NoteGenie conversation (22 Oct 2026): a student's questions about ONE class, in order. Only that student
    ever sees it. Its title is the first question, shortened (the student can rename it)."""
    __tablename__ = "ask_chats"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), index=True)
    title: Mapped[str] = mapped_column(String(120), default="New chat")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class PushSubscription(Base):
    """One browser/device that agreed to get NoteSynth notifications (29 Oct 2026: live questions started).
    endpoint + keys come from the browser's push service; they identify the device, not the person."""
    __tablename__ = "push_subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    endpoint: Mapped[str] = mapped_column(String(1000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    origin: Mapped[str] = mapped_column(String(300), default="")       # the NoteSynth address the device used
    browser: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class EmailToken(Base):
    """A link sent by email: confirm the address, or reset the password. Only a hash of the token is kept."""
    __tablename__ = "email_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(10))                  # verify | reset
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ManualVerification(Base):
    """6 Nov: "I haven't received my code" twice -> the student asks the administrator to confirm the account by
    hand, with their student ID number and a photo of their student ID card (deleted once approved)."""
    __tablename__ = "manual_verifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    student_number: Mapped[str] = mapped_column(String(40))
    image_path: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(10), default="pending")          # pending | approved | declined
    note: Mapped[str] = mapped_column(String(300), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class Flag(Base):
    """A classmate flagged one statement behind a point in the class notes as unusable (wrong page, joke...).
    note_id lets the system remove it; it is NEVER shown to anyone - the class rep sees only the statement."""
    __tablename__ = "flags"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id"), index=True)
    week_id: Mapped[int] = mapped_column(ForeignKey("weeks.id"), index=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("notes.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(String(20))
    flagged_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(10), default="open")
    decided_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("status IN ('open','removed','kept')", name="ck_flag_status"),)


class DomainRequest(Base):
    """Sign-ups from an email domain that isn't a registered university - the admin's review queue."""
    __tablename__ = "domain_requests"
    domain: Mapped[str] = mapped_column(String(253), primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    first_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    status: Mapped[str] = mapped_column(String(20), default="pending")       # pending / added / rejected


class StudyAid(Base):
    """Cached flashcards / summary for one class and week range, tied to the class notes they came from."""
    __tablename__ = "study_aids"
    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    signature: Mapped[str] = mapped_column(String(64), index=True)      # hash of the points used
    content: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class BugReport(Base):
    """A bug a signed-in user reported with the bug button (22 Oct 2026). Only the system administrator reads
    these. `page` is the screen's address (?p=...&c=...); `where` is the same in words."""
    __tablename__ = "bug_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role: Mapped[str] = mapped_column(String(20), default="")
    page: Mapped[str] = mapped_column(String(500), default="")
    where: Mapped[str] = mapped_column(String(500), default="")
    text: Mapped[str] = mapped_column(Text)
    browser: Mapped[str] = mapped_column(String(500), default="")
    screenshot: Mapped[str] = mapped_column(String(500), default="")           # file path, or "" for none
    status: Mapped[str] = mapped_column(String(10), default="new")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (CheckConstraint("status IN ('new','seen','fixed')", name="ck_bug_status"),)


class TopicBriefing(Base):
    """The lecturer's latest 'topics needing attention' briefing for a class (cached: building it costs an LLM call)."""
    __tablename__ = "topic_briefings"
    class_id: Mapped[int] = mapped_column(ForeignKey("classes.id", ondelete="CASCADE"), primary_key=True)
    built_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    upto_id: Mapped[int] = mapped_column(Integer, default=0)            # newest ask_log id included
    topics: Mapped[str] = mapped_column(Text, default="[]")             # JSON; question ids stay server-side


# ------------------------------------------------------------------ engine
_engine = None
SessionLocal = sessionmaker(expire_on_commit=False)


def init_engine(url: str | None = None):
    """Connect (and create the tables if they are missing). Tests pass their own URL."""
    global _engine
    url = url or DATABASE_URL
    if url.startswith("sqlite:///"):
        from pathlib import Path
        p = url.removeprefix("sqlite:///")
        if p and p != ":memory:":
            Path(p).parent.mkdir(parents=True, exist_ok=True)
    kw = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {}
    if url in ("sqlite://", "sqlite:///:memory:"):
        from sqlalchemy.pool import StaticPool
        kw["poolclass"] = StaticPool
    _engine = create_engine(url, **kw)
    if url.startswith("sqlite"):
        @event.listens_for(_engine, "connect")
        def _fk_on(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(_engine)
    _add_missing_columns(_engine)
    SessionLocal.configure(bind=_engine)
    return _engine


# Columns added after a table first shipped. create_all() makes new TABLES but never alters existing
# ones, so these are added in place at start-up (existing rows keep their data, new column gets the default).
_LATE_COLUMNS = [("live_questions", "answer_text", "TEXT NOT NULL DEFAULT ''"),      # 11 Nov: saved live Q&A
                 ("live_sessions", "week_id", "INTEGER"),
                 ("live_questions", "important", "BOOLEAN NOT NULL DEFAULT FALSE"),
                 ("live_saved_questions", "important", "BOOLEAN NOT NULL DEFAULT FALSE"),
                 ("live_pulses", "n_got", "INTEGER NOT NULL DEFAULT 0"),
                 ("live_pulses", "n_lost", "INTEGER NOT NULL DEFAULT 0"),
                 ("user_prefs", "dark", "BOOLEAN NOT NULL DEFAULT FALSE"),
                 ("user_prefs", "bg_light", "VARCHAR(40) NOT NULL DEFAULT 'mist'"),
                 ("user_prefs", "bg_dark", "VARCHAR(40) NOT NULL DEFAULT 'glow'"),
                 ("notes", "shared", "BOOLEAN NOT NULL DEFAULT TRUE"),
                 ("users", "department", "VARCHAR(200) NOT NULL DEFAULT ''"),
                 ("users", "profile_url", "VARCHAR(300) NOT NULL DEFAULT ''"),
                 ("users", "teaches", "VARCHAR(300) NOT NULL DEFAULT ''"),
                 ("users", "decided_by", "INTEGER"),
                 ("users", "decided_at", "TIMESTAMP"),
                 ("users", "decline_reason", "VARCHAR(300) NOT NULL DEFAULT ''"),
                 ("notes", "moderated", "TEXT NOT NULL DEFAULT '[]'"),
                 # accounts that existed before email confirmation was added count as confirmed
                 ("users", "email_verified", "BOOLEAN NOT NULL DEFAULT TRUE"),
                 ("users", "password_changed_at", "TIMESTAMP"),
                 ("users", "avatar", "VARCHAR(300) NOT NULL DEFAULT ''"),
                 ("users", "avatar_v", "INTEGER NOT NULL DEFAULT 0"),
                 ("memberships", "is_rep", "BOOLEAN NOT NULL DEFAULT FALSE"),
                 ("questions", "flagged", "BOOLEAN NOT NULL DEFAULT FALSE"),
                 ("live_questions", "flagged", "BOOLEAN NOT NULL DEFAULT FALSE"),
                 ("live_questions", "answered_at", "TIMESTAMP"),
                 ("classes", "qol_first_open", "TIMESTAMP"),
                 ("weeks", "qol_opened_at", "TIMESTAMP"),
                 ("ask_log", "chat_id", "INTEGER"),          # NoteGenie chats (22 Oct); older questions are adopted lazily
                 # universities from the world list (30 Oct)
                 ("institutions", "extra_domains", "TEXT NOT NULL DEFAULT ''"),
                 ("institutions", "country", "VARCHAR(100) NOT NULL DEFAULT ''"),
                 ("institutions", "source", "VARCHAR(20) NOT NULL DEFAULT 'admin'"),
                 ("users", "staff_id_image", "VARCHAR(300) NOT NULL DEFAULT ''"),     # lecturer requests (2 Nov)
                 ("questions", "kind", "VARCHAR(20) NOT NULL DEFAULT 'student'"),       # 3 Nov: disagreement answers
                 ("questions", "ref", "VARCHAR(80) NOT NULL DEFAULT ''"),
                 ("classes", "unit_kind", "VARCHAR(10) NOT NULL DEFAULT 'week'"),          # 4 Nov: week or topic
                 # 9 Nov: figures in the class notes. Photos added before are checked for figures at the next build.
                 ("uploads", "figures_checked", "BOOLEAN NOT NULL DEFAULT FALSE"),
                 ("users", "share_figures", "BOOLEAN NOT NULL DEFAULT TRUE"),
                 # 10 Nov: handing a class over to another lecturer
                 ("classes", "transfer_to", "INTEGER"),
                 ("classes", "transfer_at", "TIMESTAMP")]

# one-off data moves that go with a late column (run once, right after the column is added)
_ON_ADD = {("memberships", "is_rep"):      # the single class rep (classes.rep_id) becomes a rep membership
           "UPDATE memberships SET is_rep = TRUE WHERE EXISTS (SELECT 1 FROM classes c WHERE c.id = memberships.class_id"
           " AND c.rep_id = memberships.user_id)"}


def _add_missing_columns(engine):
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, col, ddl in _LATE_COLUMNS:
            if table in insp.get_table_names() and col not in {c["name"] for c in insp.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}"))
                if (table, col) in _ON_ADD:
                    conn.execute(text(_ON_ADD[(table, col)]))


def reset_all():
    Base.metadata.drop_all(_engine)
    Base.metadata.create_all(_engine)

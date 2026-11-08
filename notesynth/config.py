"""All settings come from .env, so nothing secret lives in code."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

# Local default: one SQLite file, nothing to install. The web deployment sets
# DATABASE_URL to PostgreSQL in .env - the code is the same for both.
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{ROOT / 'data' / 'notesynth.db'}")
# Signs login tokens. Must be a long random string in any real deployment.
# The key that signs sign-in tokens (and locks the two-step sign-in secrets). START-NOTESYNTH puts a random one in .env.
# 5 Nov: without it, a random key is made once and kept in data/jwt_secret.key - never a fixed, publicly known one,
# which would let anyone make their own sign-in token.
JWT_SECRET = os.getenv("JWT_SECRET") or ""
if not JWT_SECRET:
    import secrets as _secrets
    _key = ROOT / "data" / "jwt_secret.key"
    try:
        JWT_SECRET = _key.read_text().strip()
    except OSError:
        pass
    if len(JWT_SECRET) < 32:
        JWT_SECRET = _secrets.token_urlsafe(48)
        try:
            _key.parent.mkdir(parents=True, exist_ok=True)
            _key.write_text(JWT_SECRET)
            _key.chmod(0o600)
        except OSError:
            pass
# Uploaded photos / PDFs / Word files (the database stores only paths). Not served publicly.
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR") or (ROOT / "data" / "uploads"))
if not UPLOAD_DIR.is_absolute():
    UPLOAD_DIR = ROOT / UPLOAD_DIR
# Where the Streamlit interface finds the API.
API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")
# Addresses as the BROWSER sees them (passkey pages, the full-screen join code, links back).
PUBLIC_API_URL = os.getenv("PUBLIC_API_URL", "http://localhost:8000")
UI_URL = os.getenv("UI_URL", "http://localhost:8501")
# Passkeys (WebAuthn) are tied to a domain: "localhost" on this Mac, the real domain when deployed.
PASSKEY_RP_ID = os.getenv("PASSKEY_RP_ID", "localhost")
PASSKEY_ORIGINS = [o.strip() for o in os.getenv("PASSKEY_ORIGINS", "http://localhost:8000").split(",") if o.strip()]
# Which LLM writes the synthesis: deepseek (default) or gemini. See adapters/__init__.py
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "deepseek")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-flash")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
NLI_MODEL = os.getenv("NLI_MODEL", "MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli")
# Push notifications (live questions started): the server's VAPID key pair, made once and kept in data/.
VAPID_FILE = Path(os.getenv("VAPID_FILE") or (ROOT / "data" / "vapid_private.pem"))
VAPID_CONTACT = os.getenv("VAPID_CONTACT", "mailto:admin@notesynth.local")

# A synthesis claim counts as supported when the NLI model gives entailment
# at least this probability. Tune against the frozen corpus, never by eye.
ENTAIL_THRESHOLD = float(os.getenv("ENTAIL_THRESHOLD", "0.5"))
# Two notes are flagged as disagreeing when contradiction clears this in BOTH
# directions. High on purpose: a false "your class disagrees" costs trust.
CONTRA_THRESHOLD = float(os.getenv("CONTRA_THRESHOLD", "0.8"))

# ---------------------------------------------------------------- email (account confirmation, password reset)
# MAIL_MODE: "outbox" = no email server yet; each email is saved as a file in data/outbox (open it to follow the
#            link). "smtp" = send for real (set the SMTP_* lines below when deploying). "off" = don't send.
MAIL_MODE = os.getenv("MAIL_MODE", "outbox")
MAIL_OUTBOX = Path(os.getenv("MAIL_OUTBOX") or (ROOT / "data" / "outbox"))
MAIL_FROM = os.getenv("MAIL_FROM", "NoteSynth <no-reply@localhost>")
SMTP_HOST = os.getenv("SMTP_HOST", "")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_SECURITY = os.getenv("SMTP_SECURITY", "starttls")        # starttls (port 587) | ssl (port 465) | none
# When true, a new account can't sign in until its email address is confirmed (turn on when email is set up).
REQUIRE_EMAIL_VERIFICATION = os.getenv("REQUIRE_EMAIL_VERIFICATION", "false").lower() in ("1", "true", "yes")
# 6 Nov: "I'm not a robot" check on sign-up, lecturer requests, Forgot password, and on login after a few wrong
# passwords. Off unless all three are set (the Mac and SHARE leave it off). Providers (services/captcha.py):
#   turnstile - Cloudflare Turnstile, free: dash.cloudflare.com -> Turnstile -> Add widget, copy its two keys here.
#   yandex    - Yandex SmartCaptcha: Yandex Cloud console -> SmartCaptcha -> create a captcha, copy its two keys.
CAPTCHA_PROVIDER = os.getenv("CAPTCHA_PROVIDER", "off").strip().lower()          # turnstile | yandex | off
CAPTCHA_SITE_KEY = os.getenv("CAPTCHA_SITE_KEY", "").strip()
CAPTCHA_SECRET_KEY = os.getenv("CAPTCHA_SECRET_KEY", "").strip()
# Local testing only: the app also SHOWS the link from an email (because there is no inbox). Never set this on a
# server anyone else can reach - anyone could then reset anyone's password.
DEV_SHOW_EMAIL_LINKS = os.getenv("NOTESYNTH_DEV_EMAIL_LINKS", "").lower() in ("1", "true", "yes")

# Times people type in (QoL opening time) are in this time zone; everything is stored in UTC.
TIMEZONE = os.getenv("NOTESYNTH_TIMEZONE", "Asia/Kuala_Lumpur")

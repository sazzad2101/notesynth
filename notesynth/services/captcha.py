"""
"I'm not a robot" check (6 Nov 2026). Two interchangeable providers, chosen in .env:

    CAPTCHA_PROVIDER=turnstile   Cloudflare Turnstile (free, no billing account)   services/captcha_turnstile.py
    CAPTCHA_PROVIDER=yandex      Yandex SmartCaptcha (needs an active Yandex Cloud billing account)
                                                                                services/captcha_yandex.py
    CAPTCHA_PROVIDER=off         no check (the default; the Mac and SHARE)
    CAPTCHA_SITE_KEY / CAPTCHA_SECRET_KEY   the two keys of whichever provider is chosen

Switching provider = change those three lines on the server and restart. Each provider is one file here plus one
widget file (ui/components/captcha/<provider>.js); removing one = delete its two files and its PROVIDERS line.

  Always on:   sign-up, lecturer access requests, Forgot password (they create accounts or send emails).
  Login:       only after 3 wrong passwords for that account, or 10 failed logins from one internet address, in
               15 minutes - so people who type their password right never see it.

The widget gives a one-time token; the API checks it with the provider using the secret key. If the provider can't
be reached, the check fails ("try again") rather than letting everyone through.
"""
from .. import config
from . import Invalid
from . import captcha_turnstile, captcha_yandex

PROVIDERS = {
    captcha_turnstile.NAME: captcha_turnstile,
    captcha_yandex.NAME: captcha_yandex,
}

LOGIN_AFTER_WRONG = 3          # wrong passwords for one account before login asks for the check
LOGIN_AFTER_FROM = 10          # failed logins from one internet address before it asks


class CaptchaNeeded(Invalid):
    """The request needs the check (HTTP 400 with captcha_required)."""


def provider():
    return PROVIDERS.get(config.CAPTCHA_PROVIDER)


def enabled() -> bool:
    return provider() is not None and bool(config.CAPTCHA_SITE_KEY and config.CAPTCHA_SECRET_KEY)


def public_settings() -> dict:
    """For the interface (via /health): which widget to show. Never the secret."""
    return {"provider": provider().NAME, "site_key": config.CAPTCHA_SITE_KEY} if enabled() else {"provider": "off"}


def _check_with_provider(token: str, ip: str) -> bool:
    return provider().verify(config.CAPTCHA_SECRET_KEY, token, ip)


CHECK = _check_with_provider    # tests put a stand-in here


def require(token: str, ip: str = "", why: str = "") -> None:
    """Raise unless the check is off or the token is good."""
    if not enabled():
        return
    if not (token or "").strip():
        raise CaptchaNeeded("Please complete the \"I'm not a robot\" check" + (f" {why}" if why else "") + ".")
    try:
        ok = CHECK(token.strip()[:4096], ip)
    except Exception:
        raise CaptchaNeeded("We couldn't run the \"I'm not a robot\" check just now. Please try again.")
    if not ok:
        raise CaptchaNeeded("The \"I'm not a robot\" check didn't pass or has expired. Please try it again.")

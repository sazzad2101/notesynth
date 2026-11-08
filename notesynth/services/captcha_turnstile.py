"""Cloudflare Turnstile - one of the "I'm not a robot" providers (services/captcha.py). Free, no billing account,
works on any domain. Widget: ui/components/captcha/turnstile.js."""
import uuid

import httpx

NAME = "turnstile"
VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def verify(secret: str, token: str, ip: str) -> bool:
    """True if Cloudflare says the token is good. Raises if Cloudflare can't be reached."""
    data = {"secret": secret, "response": token, "idempotency_key": str(uuid.uuid4())}
    if ip:
        data["remoteip"] = ip
    last = None
    for _ in range(2):                                     # one retry on a network hiccup
        try:
            r = httpx.post(VERIFY_URL, data=data, timeout=httpx.Timeout(10.0, connect=5.0))
            return bool(r.json().get("success"))
        except Exception as e:
            last = e
    raise RuntimeError(f"Turnstile unreachable: {type(last).__name__}")

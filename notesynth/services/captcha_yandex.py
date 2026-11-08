"""Yandex SmartCaptcha - one of the "I'm not a robot" providers (services/captcha.py). Widget:
ui/components/captcha/yandex.js.

Know this: Yandex only really checks while the Yandex Cloud billing account is active (or on trial). Otherwise it
goes into "restricted mode" and answers "ok" for everyone - the box still shows, but it blocks nobody. If the Yandex
account or trial ends, switch CAPTCHA_PROVIDER back to turnstile.

To remove Yandex completely: delete this file and ui/components/captcha/yandex.js, and the "yandex" line in
services/captcha.py PROVIDERS (and its tests in tests/test_captcha.py)."""
import httpx

NAME = "yandex"
VERIFY_URL = "https://smartcaptcha.cloud.yandex.ru/validate"


def verify(secret: str, token: str, ip: str) -> bool:
    """True if Yandex says the token is good ("status": "ok"). Raises if Yandex can't be reached."""
    data = {"secret": secret, "token": token}
    if ip:
        data["ip"] = ip
    last = None
    for _ in range(2):
        try:
            r = httpx.post(VERIFY_URL, data=data, timeout=httpx.Timeout(10.0, connect=5.0))
            if r.status_code != 200:
                raise RuntimeError(f"HTTP {r.status_code}")
            return r.json().get("status") == "ok"
        except Exception as e:
            last = e
    raise RuntimeError(f"SmartCaptcha unreachable: {type(last).__name__}")

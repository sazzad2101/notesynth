"""'I'm not a robot' check (6 Nov 2026, Cloudflare Turnstile): off unless configured; always on sign-up, lecturer
requests and Forgot password; on login only after a few wrong passwords. No real Cloudflare calls."""
import pytest
from fastapi.testclient import TestClient

from notesynth import config
from notesynth.api import main as API
from notesynth.db import Institution
from notesynth.services import captcha as CAP
from signup_helper import staff_id_png

ACC = {"email": "s@mail.apu.edu.my", "name": "S", "password": "password123"}


@pytest.fixture
def c(db):
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    return TestClient(API.app)


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setattr(config, "CAPTCHA_PROVIDER", "turnstile")
    monkeypatch.setattr(config, "CAPTCHA_SITE_KEY", "site-123")
    monkeypatch.setattr(config, "CAPTCHA_SECRET_KEY", "secret-456")
    seen = []

    def check(token, ip):
        seen.append((token, ip))
        return token == "good"
    monkeypatch.setattr(CAP, "CHECK", check)
    return seen


def test_off_unless_configured(c):
    assert c.get("/health").json()["captcha"] == {"provider": "off"}
    assert c.post("/auth/signup", json=ACC).status_code == 200


def test_health_shows_the_site_key_never_the_secret(c, on):
    h = c.get("/health").json()
    assert h["captcha"] == {"provider": "turnstile", "site_key": "site-123"} and "secret-456" not in str(h)


def test_sign_up_needs_a_passed_check(c, on):
    r = c.post("/auth/signup", json=ACC)
    assert r.status_code == 400 and r.json()["captcha_required"] is True
    r = c.post("/auth/signup", json={**ACC, "captcha": "bad"})
    assert r.status_code == 400 and "didn't pass" in r.json()["detail"]
    assert c.post("/auth/signup", json={**ACC, "captcha": "good"}, headers={"X-NS-Client-IP": "8.8.8.8"}).status_code == 200
    assert on[-1] == ("good", "8.8.8.8")                      # the visitor's IP goes with the check


def test_lecturer_request_and_forgot_password_need_it(c, on):
    data = {"email": "l@apu.edu.my", "name": "L", "password": "password123"}
    files = {"staff_id": ("id.png", staff_id_png(), "image/png")}
    assert c.post("/auth/signup/lecturer", data=data, files=files).status_code == 400
    assert c.post("/auth/signup/lecturer", data={**data, "captcha": "good"}, files=files).status_code == 200
    assert c.post("/auth/forgot", json={"email": "l@apu.edu.my"}).json()["captcha_required"] is True
    assert c.post("/auth/forgot", json={"email": "l@apu.edu.my", "captcha": "good"}).status_code == 200


def test_login_asks_only_after_three_wrong_passwords(c, on):
    c.post("/auth/signup", json={**ACC, "captcha": "good"})
    assert c.post("/auth/login", json={"email": ACC["email"], "password": "password123"}).status_code == 200
    for _ in range(3):
        assert c.post("/auth/login", json={"email": ACC["email"], "password": "wrong"}).status_code == 403
    r = c.post("/auth/login", json={"email": ACC["email"], "password": "password123"})
    assert r.status_code == 400 and r.json()["captcha_required"] is True        # even the right password
    r = c.post("/auth/login", json={"email": ACC["email"], "password": "password123", "captcha": "good"})
    assert r.status_code == 200 and r.json()["token"]
    # a right password clears the count: next time, no check
    assert c.post("/auth/login", json={"email": ACC["email"], "password": "password123"}).status_code == 200


def test_cloudflare_down_means_try_again_not_let_everyone_in(c, on, monkeypatch):
    def down(token, ip):
        raise RuntimeError("unreachable")
    monkeypatch.setattr(CAP, "CHECK", down)
    r = c.post("/auth/signup", json={**ACC, "captcha": "good"})
    assert r.status_code == 400 and "try again" in r.json()["detail"]


class _R:
    def __init__(self, body, code=200):
        self.body, self.status_code = body, code

    def json(self):
        return self.body


def test_turnstile_request(monkeypatch):
    from notesynth.services import captcha_turnstile as T
    sent = {}

    def post(url, data=None, timeout=None):
        sent.update(url=url, data=data)
        return _R({"success": True})
    monkeypatch.setattr(T.httpx, "post", post)
    assert T.verify("secret-456", "tok", "1.2.3.4") is True
    assert sent["url"] == "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    assert sent["data"]["secret"] == "secret-456" and sent["data"]["response"] == "tok" and sent["data"]["remoteip"] == "1.2.3.4"


# ------------------------------------------------------------------ Yandex SmartCaptcha (the second provider)
@pytest.fixture
def yandex(monkeypatch):
    monkeypatch.setattr(config, "CAPTCHA_PROVIDER", "yandex")
    monkeypatch.setattr(config, "CAPTCHA_SITE_KEY", "ysite")
    monkeypatch.setattr(config, "CAPTCHA_SECRET_KEY", "ysecret")
    from notesynth.services import captcha_yandex as Y
    sent = []

    def post(url, data=None, timeout=None):
        sent.append((url, data))
        return _R({"status": "ok" if data["token"] == "good" else "failed", "message": ""})
    monkeypatch.setattr(Y.httpx, "post", post)
    return sent


def test_yandex_is_switched_on_by_the_same_settings(c, yandex):
    assert c.get("/health").json()["captcha"] == {"provider": "yandex", "site_key": "ysite"}
    assert c.post("/auth/signup", json=ACC).json()["captcha_required"] is True
    r = c.post("/auth/signup", json={**ACC, "captcha": "bad"})
    assert r.status_code == 400 and "didn't pass" in r.json()["detail"]
    assert c.post("/auth/signup", json={**ACC, "captcha": "good"}, headers={"X-NS-Client-IP": "8.8.8.8"}).status_code == 200
    url, data = yandex[-1]
    assert url == "https://smartcaptcha.cloud.yandex.ru/validate"
    assert data == {"secret": "ysecret", "token": "good", "ip": "8.8.8.8"}


def test_yandex_down_means_try_again(c, yandex, monkeypatch):
    from notesynth.services import captcha_yandex as Y
    monkeypatch.setattr(Y.httpx, "post", lambda *a, **k: _R({}, 503))
    r = c.post("/auth/signup", json={**ACC, "captcha": "good"})
    assert r.status_code == 400 and "try again" in r.json()["detail"]


def test_unknown_provider_means_off(c, monkeypatch):
    monkeypatch.setattr(config, "CAPTCHA_PROVIDER", "somethingelse")
    monkeypatch.setattr(config, "CAPTCHA_SITE_KEY", "x")
    monkeypatch.setattr(config, "CAPTCHA_SECRET_KEY", "y")
    assert c.get("/health").json()["captcha"] == {"provider": "off"}
    assert c.post("/auth/signup", json=ACC).status_code == 200


def test_every_provider_has_a_widget_file():
    from pathlib import Path
    from notesynth.services import captcha as CAP
    folder = Path(CAP.__file__).parent.parent / "ui" / "components" / "captcha"
    for name, mod in CAP.PROVIDERS.items():
        assert (folder / f"{name}.js").exists() and mod.NAME == name and callable(mod.verify)

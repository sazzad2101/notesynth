"""Devices and sign-in history (10 Nov 2026): every sign-in is a recorded session; another device can be signed out
remotely; failed sign-ins are recorded with where they stopped; a new device gets an email."""
import time
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from notesynth.api import main as API
from notesynth.db import Institution, LoginFailure, LoginSession, User
from notesynth.services import auth, limits as LIM, security as SEC, sessions as SS, synthesis as S
from signup_helper import post_signup

PHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile/15E148 Safari/604.1"
MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/141.0.0.0 Safari/537.36"
TABLET = "Mozilla/5.0 (Linux; Android 14; SM-X710) AppleWebKit/537.36 Chrome/141.0.0.0 Safari/537.36"
EMAIL, PW = "a@mail.apu.edu.my", "password123"


def dev(ua=MAC, ip="203.0.113.7", tz="Asia/Kuala_Lumpur", key="a" * 32):
    """The headers the NoteSynth interface passes on for a visitor."""
    return {"X-NS-Client-IP": ip, "X-NS-Client-UA": ua, "X-NS-Client-TZ": tz, "X-NS-Device": key}


@pytest.fixture
def c(db):
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    API.RUN_BUILD = S.build
    c = TestClient(API.app)
    post_signup(c, {"email": EMAIL, "name": "A", "password": PW})
    return c


def login(c, ua=MAC, ip="203.0.113.7", tz="Asia/Kuala_Lumpur", key="a" * 32, pw=PW):
    return c.post("/auth/login", json={"email": EMAIL, "password": pw}, headers=dev(ua, ip, tz, key))


def h(tok, **kw):
    return {"Authorization": f"Bearer {tok}", **dev(**kw)}


def test_device_types():
    from notesynth.services.requestinfo import device_type
    assert device_type(PHONE) == "Phone" and device_type(MAC) == "Computer" and device_type(TABLET) == "Tablet"
    assert device_type("python-httpx/0.27") == "Program" and device_type("") == "Unknown"


def test_each_sign_in_is_a_device_with_its_details(c):
    mac = login(c).json()["token"]
    phone = login(c, PHONE, "198.51.100.9", "Europe/London", "b" * 32).json()["token"]
    d = c.get("/me/sessions", headers=h(mac)).json()
    assert len(d["active"]) == 3                               # sign-up itself was the first
    me, = [r for r in d["active"] if r["current"]]
    assert d["active"][0]["current"] and me["device_type"] == "Computer" and "Chrome" in me["device"]
    assert me["ip"] == "203.0.113.7" and me["time_zone"].startswith("Asia/Kuala_Lumpur (UTC+8")
    p = next(r for r in d["active"] if r["device_type"] == "Phone")
    assert p["ip"] == "198.51.100.9" and p["time_zone"].startswith("Europe/London (UTC")
    assert c.get("/me", headers=h(phone)).status_code == 200


def test_signing_another_device_out_works_at_once(c, db):
    mac = login(c).json()["token"]
    phone = login(c, PHONE, key="b" * 32).json()["token"]
    pid = next(r["id"] for r in c.get("/me/sessions", headers=h(mac)).json()["active"] if r["device_type"] == "Phone")
    assert c.delete(f"/me/sessions/{pid}", headers=h(mac)).json()["ended"] is True
    assert c.get("/me", headers=h(phone)).status_code == 403              # thrown out on its next request
    assert c.get("/me", headers=h(mac)).status_code == 200
    ended = c.get("/me/sessions", headers=h(mac)).json()["ended"]
    assert any(r["how"] == "Signed out from another device" and r["device_type"] == "Phone" for r in ended)
    assert c.delete(f"/me/sessions/{pid}", headers=h(mac)).status_code == 404


def test_nobody_else_can_end_or_see_my_devices(c, db):
    mine = login(c).json()["token"]
    post_signup(c, {"email": "b@mail.apu.edu.my", "name": "B", "password": PW})
    other = c.post("/auth/login", json={"email": "b@mail.apu.edu.my", "password": PW}).json()["token"]
    sid = c.get("/me/sessions", headers=h(mine)).json()["active"][0]["id"]
    assert c.delete(f"/me/sessions/{sid}", headers=h(other)).status_code == 404
    assert all(r["id"] != sid for r in c.get("/me/sessions", headers=h(other)).json()["active"])
    assert c.get("/me/sessions").status_code == 401


def test_sign_out_all_others_and_sign_out_here(c):
    a = login(c).json()["token"]
    b = login(c, PHONE, key="b" * 32).json()["token"]
    t = login(c, TABLET, key="c" * 32).json()["token"]
    assert c.post("/me/sessions/end-others", headers=h(a)).json()["ended"] == 3       # incl. the sign-up session
    assert c.get("/me", headers=h(b)).status_code == 403 and c.get("/me", headers=h(t)).status_code == 403
    assert c.post("/auth/logout", headers=h(a)).json()["signed_out"] is True
    assert c.get("/me", headers=h(a)).status_code == 403                               # Sign out really ends it


def test_old_tokens_without_a_session_must_sign_in_again(c, db):
    u = db.query(User).filter(User.email == EMAIL).one()
    assert c.get("/me", headers=h(auth.make_token(u))).status_code == 403


def test_password_change_keeps_this_device_and_ends_the_others(c):
    a = login(c).json()["token"]
    b = login(c, PHONE, key="b" * 32).json()["token"]
    r = c.post("/me/password", json={"current": PW, "new": "newpassword1"}, headers=h(a)).json()
    assert c.get("/me", headers=h(r["token"])).status_code == 200
    assert c.get("/me", headers=h(b)).status_code == 403
    d = c.get("/me/sessions", headers=h(r["token"])).json()
    assert len(d["active"]) == 1 and d["active"][0]["current"]
    assert any(x["how"] == "Password changed on another device" for x in d["ended"])


def test_failed_attempts_show_where_they_stopped(c, db, monkeypatch):
    tok = login(c).json()["token"]
    login(c, PHONE, "198.51.100.9", "Europe/London", pw="wrong-one")
    login(c, PHONE, "198.51.100.9", "Europe/London", pw="wrong-two")                   # same device: counted
    login(c, MAC, "192.0.2.1", "America/New_York", pw="wrong-three")
    f = c.get("/me/login-failures", headers=h(tok)).json()
    assert [(x["what"], x["count"]) for x in f] == [("Wrong password", 1), ("Wrong password", 2)]
    ph = f[1]
    assert ph["device_type"] == "Phone" and ph["ip"] == "198.51.100.9" and ph["time_zone"].startswith("Europe/London")
    # an address with no account records nothing (there's nobody to show it to)
    c.post("/auth/login", json={"email": "nobody@mail.apu.edu.my", "password": "x" * 8})
    assert db.query(LoginFailure).count() == 2


def test_two_step_wrong_code_and_stopped_at_two_step(c, db, monkeypatch):
    tok = login(c).json()["token"]
    secret = c.post("/me/2fa/start", headers=h(tok)).json()["secret"]
    c.post("/me/2fa/confirm", json={"code": SEC.totp(secret)}, headers=h(tok))
    r = login(c, PHONE, key="b" * 32).json()
    assert r["mfa_required"]
    c.post("/auth/login/2fa", json={"ticket": r["ticket"], "code": "000000"}, headers=dev(PHONE, key="b" * 32))
    f = c.get("/me/login-failures", headers=h(tok)).json()
    assert [x["what"] for x in f] == ["Wrong two-step code"]                 # the waiting sign-in isn't shown yet
    for row in db.query(LoginFailure).filter(LoginFailure.pending.is_(True)):
        row.created_at = row.created_at - timedelta(minutes=6)             # ...the 5-minute ticket has run out
    db.commit()
    f = c.get("/me/login-failures", headers=h(tok)).json()
    assert "Stopped at two-step verification (right password, no code entered)" in [x["what"] for x in f]
    # a finished two-step sign-in leaves nothing behind
    r = login(c, TABLET, key="c" * 32).json()
    nxt = SEC.totp(secret, at=time.time() + 30)
    ok = c.post("/auth/login/2fa", json={"ticket": r["ticket"], "code": nxt}, headers=dev(TABLET, key="c" * 32)).json()
    assert ok["token"]
    assert db.query(LoginFailure).filter(LoginFailure.pending.is_(True)).count() == 1         # only the old one
    me = [x for x in c.get("/me/sessions", headers=h(ok["token"])).json()["active"] if x["current"]][0]
    assert me["method"] == "Password + two-step code" and me["device_type"] == "Tablet"


def test_blocked_and_robot_check_are_recorded(c, db, monkeypatch):
    tok = login(c).json()["token"]
    for _ in range(8):
        login(c, pw="wrong")
    assert login(c).status_code == 429
    whats = {x["what"] for x in c.get("/me/login-failures", headers=h(tok)).json()}
    assert {"Wrong password", "Blocked - too many wrong passwords"} <= whats
    LIM.reset()
    from notesynth import config
    from notesynth.services import captcha as CAP
    monkeypatch.setattr(config, "CAPTCHA_PROVIDER", "turnstile")
    monkeypatch.setattr(config, "CAPTCHA_SITE_KEY", "site")
    monkeypatch.setattr(config, "CAPTCHA_SECRET_KEY", "secret")
    monkeypatch.setattr(CAP, "LOGIN_AFTER_WRONG", 0)
    monkeypatch.setattr(CAP, "CHECK", lambda t, ip: False)
    assert c.post("/auth/login", json={"email": EMAIL, "password": PW}, headers=dev()).status_code == 400  # just asks
    n = len(c.get("/me/login-failures", headers=h(tok)).json())
    r = c.post("/auth/login", json={"email": EMAIL, "password": PW, "captcha": "bad-token"}, headers=dev())
    assert r.status_code == 400                                 # the check was done and didn't pass
    f = c.get("/me/login-failures", headers=h(tok)).json()
    assert len(f) == n + 1 and f[0]["what"] == "Stopped at the \"I'm not a robot\" check"


def test_wrong_email_code_is_recorded_for_the_unconfirmed_account(db, monkeypatch):
    from notesynth import config
    monkeypatch.setattr(API, "REQUIRE_EMAIL_VERIFICATION", True)
    monkeypatch.setattr(config, "REQUIRE_EMAIL_VERIFICATION", True)
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    c = TestClient(API.app)
    post_signup(c, {"email": EMAIL, "name": "A", "password": PW})
    c.post("/auth/verify-code", json={"email": EMAIL, "code": "000000"}, headers=dev(PHONE))
    u = db.query(User).filter(User.email == EMAIL).one()
    rows = db.query(LoginFailure).filter(LoginFailure.user_id == u.id).all()
    assert [r.stage for r in rows] == ["email_wrong"] and rows[0].device_type == "Phone"


def test_new_device_email_only_for_a_device_not_seen_before(c, monkeypatch):
    sent = []
    monkeypatch.setattr(SS, "NEW_DEVICE_MAIL", lambda user, ctx: sent.append(ctx))
    login(c, key="a" * 32)                         # the sign-up had no device id: this one is new
    assert len(sent) == 1 and sent[0]["ip"] == "203.0.113.7"
    login(c, key="a" * 32)                         # the same browser again: no email
    assert len(sent) == 1
    login(c, PHONE, "198.51.100.9", key="b" * 32)   # a new device
    assert len(sent) == 2


def test_the_first_ever_sign_in_sends_no_email(db, monkeypatch):
    sent = []
    monkeypatch.setattr(SS, "NEW_DEVICE_MAIL", lambda user, ctx: sent.append(ctx))
    u = auth.signup(db, "x@apu.edu.my", "X", PW)
    auth.sign_in(db, u, SS.context("203.0.113.1", MAC, "Asia/Kuala_Lumpur", "k" * 32))
    assert sent == []


def test_new_device_email_has_the_details(c, monkeypatch, tmp_path):
    from notesynth.services import mailer
    from notesynth import config
    monkeypatch.setattr(SS, "NEW_DEVICE_MAIL", None)
    monkeypatch.setattr(config, "MAIL_MODE", "outbox")
    monkeypatch.setattr(config, "MAIL_OUTBOX", tmp_path / "outbox")
    mailer.SENT.clear()
    login(c, PHONE, "198.51.100.9", key="z" * 32)
    to, subject, text = mailer.SENT[-1]
    assert to == EMAIL and subject == "New sign-in to your NoteSynth account"
    assert "198.51.100.9" in text and "iPhone" in text and "UTC" in text and "Devices" in text


def test_places_are_filled_in(c, db, monkeypatch):
    monkeypatch.setattr(SS, "PLACE", lambda ip: "Kuala Lumpur, Malaysia" if ip == "203.0.113.7" else "")
    tok = login(c).json()["token"]
    assert c.get("/me/sessions", headers=h(tok)).json()["active"][0]["place"] == "Kuala Lumpur, Malaysia"


def test_old_history_is_deleted_after_90_days(c, db):
    tok = login(c).json()["token"]
    login(c, pw="wrong")
    old = db.query(LoginFailure).one()
    old.last_at = old.created_at = old.last_at - timedelta(days=91)
    db.commit()
    c.get("/me/login-failures", headers=h(tok))
    assert db.query(LoginFailure).count() == 0


def test_a_registered_passkey_that_fails_is_recorded(db):
    from test_security import SoftAuthenticator, add_passkey
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    c = TestClient(API.app)
    tok = post_signup(c, {"email": EMAIL, "name": "A", "password": PW}).json()["token"]
    dev_ = SoftAuthenticator()
    assert add_passkey(c, h(tok), dev_)[1].status_code == 200
    o = c.post("/passkey/login/options").json()
    cred = dev_.get(o["options"])
    cred["response"]["signature"] = cred["response"]["signature"][:-4] + "AAAA"          # tampered
    r = c.post("/passkey/login/verify", json={"challenge_id": o["challenge_id"], "credential": cred,
                                               "tz": "Asia/Tokyo"}, headers={"User-Agent": PHONE})
    assert r.status_code == 403
    f = c.get("/me/login-failures", headers=h(tok)).json()
    assert f[0]["what"] == "Passkey not accepted" and f[0]["device_type"] == "Phone" and f[0]["time_zone"].startswith("Asia/Tokyo")
    # a passkey sign-in that works is listed as one
    o = c.post("/passkey/login/options").json()
    v = c.post("/passkey/login/verify", json={"challenge_id": o["challenge_id"], "credential": dev_.get(o["options"])})
    t2 = c.post("/auth/exchange", json={"code": v.json()["redirect"].split("login=")[1]}, headers=dev(PHONE)).json()["token"]
    me = [x for x in c.get("/me/sessions", headers=h(t2)).json()["active"] if x["current"]][0]
    assert me["method"] == "Passkey"

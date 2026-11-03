"""Security check (5 Nov 2026): limits on password guessing, sign-up and email spam, and the daily AI allowance;
the API's endpoint list is hidden; text people type can't become a link on someone else's screen."""
import pytest

from notesynth.services import limits as LIM
from notesynth.services import synthesis as S
from notesynth.ui.common import esc
from signup_helper import post_signup


@pytest.fixture
def c(db):
    from fastapi.testclient import TestClient
    from notesynth.api import main as API
    from notesynth.db import Institution
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    return TestClient(API.app)


def _signup(c, email, name="Someone"):
    r = post_signup(c, {"email": email, "name": name, "password": "password123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_password_guessing_is_stopped_after_a_few_tries(c):
    _signup(c, "victim@mail.apu.edu.my")
    for _ in range(8):
        assert c.post("/auth/login", json={"email": "victim@mail.apu.edu.my", "password": "guess"}).status_code == 403
    r = c.post("/auth/login", json={"email": "victim@mail.apu.edu.my", "password": "guess"})
    assert r.status_code == 429 and "wait" in r.json()["detail"]
    # even the right password waits now (the guesser can't tell when they've found it)
    assert c.post("/auth/login", json={"email": "victim@mail.apu.edu.my", "password": "password123"}).status_code == 429
    # other accounts are not affected
    _signup(c, "other@mail.apu.edu.my")
    assert c.post("/auth/login", json={"email": "other@mail.apu.edu.my", "password": "password123"}).status_code == 200


def test_a_right_password_clears_earlier_mistakes(c):
    _signup(c, "typo@mail.apu.edu.my")
    for _ in range(5):
        c.post("/auth/login", json={"email": "typo@mail.apu.edu.my", "password": "oops"})
    assert c.post("/auth/login", json={"email": "typo@mail.apu.edu.my", "password": "password123"}).status_code == 200
    for _ in range(5):
        c.post("/auth/login", json={"email": "typo@mail.apu.edu.my", "password": "oops"})
    assert c.post("/auth/login", json={"email": "typo@mail.apu.edu.my", "password": "password123"}).status_code == 200


def test_guessing_many_accounts_from_one_place_is_stopped(c):
    h = {"X-NS-Client-IP": "203.0.113.9"}
    for i in range(LIM.RULES["login-from"][0]):
        c.post("/auth/login", json={"email": f"nobody{i}@mail.apu.edu.my", "password": "x"}, headers=h)
    assert c.post("/auth/login", json={"email": "nobody99@mail.apu.edu.my", "password": "x"}, headers=h).status_code == 429
    # someone else, somewhere else, is fine
    assert c.post("/auth/login", json={"email": "nobody99@mail.apu.edu.my", "password": "x"},
                  headers={"X-NS-Client-IP": "198.51.100.7"}).status_code == 403


def test_reset_emails_to_one_address_are_limited(c):
    _signup(c, "inbox@mail.apu.edu.my")
    codes = [c.post("/auth/forgot", json={"email": "inbox@mail.apu.edu.my"}).status_code for _ in range(4)]
    assert codes[:3] == [200, 200, 200] and codes[3] == 429


def test_signups_from_one_place_are_limited(c, monkeypatch):
    monkeypatch.setitem(LIM.RULES, "signup-from", (20, 3600))
    h = {"X-NS-Client-IP": "203.0.113.50"}
    for i in range(20):
        r = c.post("/auth/signup", json={"email": f"bot{i}@mail.apu.edu.my", "name": "Bot", "password": "password123"},
                   headers=h)
        assert r.status_code == 200, r.text
    r = c.post("/auth/signup", json={"email": "bot99@mail.apu.edu.my", "name": "Bot", "password": "password123"}, headers=h)
    assert r.status_code == 429


def test_cloudflare_address_beats_a_made_up_one(c, monkeypatch):
    """Through the share link Cloudflare says who is calling; a visitor's own X-NS-Client-IP is ignored there."""
    monkeypatch.setitem(LIM.RULES, "signup-from", (20, 3600))
    for i in range(20):
        c.post("/auth/signup", json={"email": f"cf{i}@mail.apu.edu.my", "name": "Bot", "password": "password123"},
               headers={"CF-Connecting-IP": "192.0.2.1", "X-NS-Client-IP": f"10.0.0.{i}"})
    r = c.post("/auth/signup", json={"email": "cf99@mail.apu.edu.my", "name": "Bot", "password": "password123"},
               headers={"CF-Connecting-IP": "192.0.2.1", "X-NS-Client-IP": "10.9.9.9"})
    assert r.status_code == 429


def test_daily_ai_allowance_per_account(c, monkeypatch):
    monkeypatch.setattr(LIM, "AI_PER_USER_DAY", 3)
    h = _signup(c, "busy@mail.apu.edu.my")
    codes = [c.post("/classes/999/study/cards", headers=h).status_code for _ in range(4)]
    assert codes[:3] == [404, 404, 404]          # counted (the class doesn't exist, but the AI step was asked for)
    assert codes[3] == 429
    assert "tomorrow" in c.post("/classes/999/ask", json={"question": "hi"}, headers=h).json()["detail"]
    other = _signup(c, "calm@mail.apu.edu.my")
    assert c.post("/classes/999/study/cards", headers=other).status_code == 404


def test_daily_ai_allowance_for_everyone(c, monkeypatch):
    monkeypatch.setattr(LIM, "AI_PER_DAY", 2)
    a, b = _signup(c, "one@mail.apu.edu.my"), _signup(c, "two@mail.apu.edu.my")
    c.post("/classes/999/study/cards", headers=a)
    c.post("/classes/999/study/cards", headers=b)
    r = c.post("/classes/999/study/cards", headers=a)
    assert r.status_code == 429 and "for today" in r.json()["detail"]


def test_endpoint_list_is_hidden(c):
    assert c.get("/docs").status_code == 404
    assert c.get("/openapi.json").status_code == 404


def test_typed_links_and_pictures_stay_plain_text():
    out = esc('[Verify your account](https://evil.example) ![x](https://track.example/p.png) <b>hi</b>')
    assert "[" not in out and "]" not in out and "<b>" not in out
    assert "&#91;Verify your account&#93;" in out


def test_word_file_pictures_are_capped():
    from notesynth.services import uploads as UP
    seen = []
    read = UP.limit_pictures(lambda b: seen.append(b) or "text", 3)
    assert [read(b"x") for _ in range(5)] == ["text", "text", "text", "", ""]
    assert len(seen) == 3


def test_class_note_rebuilds_are_capped(db, monkeypatch):
    from notesynth import db as D
    monkeypatch.setattr(S, "MAX_BUILDS_PER_HOUR", 2)
    from notesynth.services import auth
    db.add(D.Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    lec = auth.signup(db, "l@apu.edu.my", "L", "password123", "lecturer")
    lec.lecturer_status = "approved"; db.commit()
    from notesynth.services import classes as C
    cls = C.create_class(db, lec, "CAP1", "Cap", "T", 1)
    wk = C.weeks_of(db, cls)[0].id
    s1 = S.queue(db, wk); s1.status = "done"; db.commit()
    s2 = S.queue(db, wk); s2.status = "done"; db.commit()
    s3 = S.queue(db, wk)
    assert s3.id == s2.id and s3.status == "done"       # no third build this hour

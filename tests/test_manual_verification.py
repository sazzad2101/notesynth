"""Manual email verification (6 Nov 2026): the code never arrives -> after "I haven't received my code" twice the
student sends their student ID number and a photo; only the administrator sees it and approves the account."""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from notesynth import config
from notesynth.api import main as API
from notesynth.db import Institution, ManualVerification, User
from notesynth.services import auth, mailer
from signup_helper import staff_id_png

EM = "lost@mail.apu.edu.my"


@pytest.fixture
def c(db, monkeypatch):
    monkeypatch.setattr(API, "REQUIRE_EMAIL_VERIFICATION", True)
    monkeypatch.setattr(config, "REQUIRE_EMAIL_VERIFICATION", True)
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    return TestClient(API.app)


@pytest.fixture
def admin(db, c):
    u = auth.signup(db, "admin@apu.edu.my", "Admin", "password123")
    u.role, u.email_verified = "admin", True
    db.commit()
    return {"Authorization": f"Bearer {auth.sign_in(db, u)}"}


def start(c):
    r = c.post("/auth/signup", json={"email": EM, "name": "Lost Student", "password": "password123"}).json()
    assert r["verify_required"] and r["ticket"]
    return r["ticket"]


def status(c, ticket):
    return c.post("/auth/verification-status", json={"ticket": ticket}).json()


def send(c, ticket, num="TP012345", photo=None):
    return c.post("/auth/manual-verification", data={"ticket": ticket, "student_number": num},
                  files={"photo": ("id.png", photo if photo is not None else staff_id_png(), "image/png")})


def resend_twice(c):
    for _ in range(2):
        c.post("/auth/resend-code", json={"email": EM})


def test_the_manual_option_appears_only_after_two_resends(c):
    t = start(c)
    assert status(c, t)["manual_available"] is False
    assert send(c, t).status_code == 403                     # too early
    c.post("/auth/resend-code", json={"email": EM})
    assert status(c, t)["manual_available"] is False
    c.post("/auth/resend-code", json={"email": EM})
    s = status(c, t)
    assert s["manual_available"] is True and s["codes_sent"] == 3 and s["manual_status"] is None


def test_request_approve_then_sign_in(c, db, admin):
    t = start(c)
    resend_twice(c)
    assert send(c, t, "tp 012345").json()["manual_status"] == "pending"
    assert status(c, t)["manual_status"] == "pending"
    v = c.get("/admin/manual-verifications", headers=admin).json()
    row = v["pending"][0]
    assert row["email"] == EM and row["student_number"] == "TP012345" and row["university"] == "Asia Pacific University"
    assert c.get("/admin/manual-verifications/count", headers=admin).json() == {"pending": 1}
    pic = c.get(f"/admin/manual-verifications/{row['id']}/photo", headers=admin)
    assert pic.status_code == 200 and pic.content[:2] == b"\xff\xd8"           # a JPEG, re-encoded
    path = Path(db.query(ManualVerification).one().image_path)
    assert path.exists()
    # still can't sign in before approval
    assert c.post("/auth/login", json={"email": EM, "password": "password123"}).json().get("verify_required")
    assert c.post(f"/admin/manual-verifications/{row['id']}", json={"approve": True}, headers=admin).json()["status"] == "approved"
    assert not path.exists()                                                     # photo deleted once approved
    assert db.query(User).filter(User.email == EM).one().email_verified is True
    assert "is confirmed" in mailer.SENT[-1][1]
    assert c.post("/auth/login", json={"email": EM, "password": "password123"}).json()["token"]


def test_decline_shows_the_reason_and_a_new_request_can_follow(c, admin):
    t = start(c)
    resend_twice(c)
    send(c, t)
    rid = c.get("/admin/manual-verifications", headers=admin).json()["pending"][0]["id"]
    c.post(f"/admin/manual-verifications/{rid}", json={"approve": False, "note": "Photo is blurry"}, headers=admin)
    s = status(c, t)
    assert s["manual_status"] == "declined" and s["manual_note"] == "Photo is blurry"
    assert c.post("/auth/login", json={"email": EM, "password": "password123"}).json().get("verify_required")
    assert send(c, t).json()["manual_status"] == "pending"
    v = c.get("/admin/manual-verifications", headers=admin).json()
    assert len(v["pending"]) == 1 and len(v["declined"]) == 1
    c.post(f"/admin/manual-verifications/{rid}/reconsider", headers=admin)
    assert len(c.get("/admin/manual-verifications", headers=admin).json()["pending"]) == 2


def test_a_new_request_replaces_the_waiting_one(c, db, admin):
    t = start(c)
    resend_twice(c)
    send(c, t, "TP000001")
    first = Path(db.query(ManualVerification).one().image_path)
    send(c, t, "TP000002")
    rows = db.query(ManualVerification).all()
    assert len(rows) == 1 and rows[0].student_number == "TP000002" and not first.exists()


def test_only_the_admin_sees_requests_and_photos(c, db, admin):
    t = start(c)
    resend_twice(c)
    send(c, t)
    rid = db.query(ManualVerification).one().id
    other = c.post("/auth/signup", json={"email": "nosy@mail.apu.edu.my", "name": "N", "password": "password123"})
    u = db.query(User).filter(User.email == "nosy@mail.apu.edu.my").one()
    u.email_verified = True; db.commit()
    h = {"Authorization": f"Bearer {auth.sign_in(db, u)}"}
    assert c.get("/admin/manual-verifications", headers=h).status_code == 403
    assert c.get(f"/admin/manual-verifications/{rid}/photo", headers=h).status_code == 403
    assert c.post(f"/admin/manual-verifications/{rid}", json={"approve": True}, headers=h).status_code == 403
    assert c.get(f"/admin/manual-verifications/{rid}/photo").status_code == 401
    assert other.status_code == 200


def test_bad_tickets_numbers_and_photos_are_refused(c):
    t = start(c)
    resend_twice(c)
    assert send(c, "not-a-ticket").status_code == 403
    mfa_like = auth.make_token(type("U", (), {"id": 1})())                    # a login token is not a verify ticket
    assert c.post("/auth/verification-status", json={"ticket": mfa_like}).status_code == 403
    assert send(c, t, "x").status_code == 400
    assert send(c, t, photo=b"not a picture").status_code == 400
    r = c.post("/auth/manual-verification", data={"ticket": t, "student_number": "TP012345"})
    assert r.status_code == 400 and "photo" in r.text


def test_confirmed_accounts_dont_need_it(c, db):
    t = start(c)
    code = re.search(r"\b(\d{6})\b", mailer.SENT[-1][1]).group(1)
    c.post("/auth/verify-code", json={"email": EM, "code": code})
    assert status(c, t)["manual_available"] is False
    resend_twice(c)
    assert send(c, t).status_code == 400

"""Admin screens: universities, lecturer requests (admin + verified colleagues), usage."""
import pytest
from fastapi.testclient import TestClient

from notesynth.api import main as API
from notesynth.db import Institution, User
from signup_helper import post_signup


@pytest.fixture
def w(db):
    db.add_all([Institution(name="Asia Pacific University", email_domain="apu.edu.my"),
                Institution(name="Universiti Malaya", email_domain="um.edu.my")]); db.commit()
    c = TestClient(API.app)

    def signup(email, role="student"):
        r = post_signup(c, {"email": email, "name": email.split("@")[0], "password": "password123", "role": role})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}
    admin = signup("admin@apu.edu.my")
    db.query(User).filter(User.email == "admin@apu.edu.my").update({"role": "admin"})
    lec = signup("lec@apu.edu.my", "lecturer")
    db.query(User).filter(User.email == "lec@apu.edu.my").update({"lecturer_status": "approved"}); db.commit()
    new = signup("new@apu.edu.my", "lecturer")
    um = signup("um@um.edu.my", "lecturer")
    st = signup("s@mail.apu.edu.my")
    ids = {u.email: u.id for u in db.query(User).all()}
    return {"c": c, "admin": admin, "lec": lec, "new": new, "um": um, "st": st, "ids": ids}


def test_admin_adds_and_edits_universities(w):
    c, a = w["c"], w["admin"]
    assert c.post("/admin/universities", json={"name": "Sunway University", "email_domain": "@Sunway.edu.my"},
                  headers=a).status_code == 200
    assert c.post("/admin/universities", json={"name": "Dup", "email_domain": "sunway.edu.my"}, headers=a).status_code == 400
    assert c.post("/admin/universities", json={"name": "Bad", "email_domain": "not a domain"}, headers=a).status_code == 400
    rows = c.get("/admin/universities", headers=a).json()
    sun = next(r for r in rows if r["email_domain"] == "sunway.edu.my")
    assert post_signup(c, {"email": "x@imail.sunway.edu.my", "name": "X", "password": "password123"}).status_code == 200
    assert c.patch(f"/admin/universities/{sun['id']}", json={"name": "Sunway Uni", "email_domain": "um.edu.my"},
                   headers=a).status_code == 400             # domain taken by another university
    assert c.patch(f"/admin/universities/{sun['id']}", json={"name": "Sunway Uni", "email_domain": "sunway.edu.my"},
                   headers=a).json()["name"] == "Sunway Uni"
    for h in (w["lec"], w["st"]):
        assert c.get("/admin/universities", headers=h).status_code == 403
        assert c.get("/admin/usage", headers=h).status_code == 403


def test_admin_sees_every_request_colleague_only_same_university(w):
    c, ids = w["c"], w["ids"]
    v = c.get("/lecturer-requests", headers=w["admin"]).json()
    assert {r["email"] for r in v["pending"]} == {"new@apu.edu.my", "um@um.edu.my"}
    v = c.get("/lecturer-requests", headers=w["lec"]).json()
    assert {r["email"] for r in v["pending"]} == {"new@apu.edu.my"}         # not UM, not themselves
    assert c.post(f"/lecturer-requests/{ids['um@um.edu.my']}", json={"approve": True}, headers=w["lec"]).status_code == 403
    assert c.post(f"/lecturer-requests/{ids['new@apu.edu.my']}", json={"approve": True}, headers=w["lec"]).status_code == 200
    # a colleague can't reverse a decision once made; the admin can
    assert c.post(f"/lecturer-requests/{ids['new@apu.edu.my']}", json={"approve": False}, headers=w["lec"]).status_code == 403
    assert c.post(f"/lecturer-requests/{ids['new@apu.edu.my']}", json={"approve": False}, headers=w["admin"]).status_code == 200
    for h in (w["st"], w["um"]):                                              # students and unapproved lecturers
        assert c.get("/lecturer-requests", headers=h).status_code == 403


def test_usage_counts(w):
    v = w["c"].get("/admin/usage", headers=w["admin"]).json()
    assert v["students"] == 1 and v["lecturers"] == 1 and v["classes"] == 0 and v["build_spend_usd"] == 0


def test_make_admin_script(db, monkeypatch, tmp_path):
    import importlib.util
    from pathlib import Path
    from notesynth import db as D
    spec = importlib.util.spec_from_file_location("make_admin", Path(__file__).parent.parent / "scripts" / "make_admin.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    monkeypatch.setattr(D, "init_engine", lambda *a, **k: None)              # keep using the test database
    assert m.main(["x", "boss@newuni.edu.my", "Boss", "password123"]) == 1  # unknown university
    assert m.main(["x", "boss@newuni.edu.my", "Boss", "password123", "New University"]) == 0
    s = D.SessionLocal()
    assert s.query(User).filter(User.email == "boss@newuni.edu.my").one().role == "admin"


def test_reconsider_puts_a_declined_request_back_to_waiting(w):
    c, ids = w["c"], w["ids"]
    c.post(f"/lecturer-requests/{ids['new@apu.edu.my']}", json={"approve": False, "reason": "no profile"}, headers=w["admin"])
    assert c.post(f"/lecturer-requests/{ids['new@apu.edu.my']}/reopen", headers=w["lec"]).status_code == 403
    assert c.post(f"/lecturer-requests/{ids['new@apu.edu.my']}/reopen", headers=w["admin"]).status_code == 200
    v = c.get("/lecturer-requests", headers=w["admin"]).json()
    assert "new@apu.edu.my" in {r["email"] for r in v["pending"]}

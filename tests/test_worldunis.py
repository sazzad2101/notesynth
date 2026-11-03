"""Automatic grouping by the world list of universities (30 Oct): sign up with a university email -> that university."""
from fastapi.testclient import TestClient

from notesynth.api import main as API
from notesynth.db import DomainRequest, Institution, User
from notesynth.services import NotAllowed, auth, worldunis


def _apu(db):
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()


def test_lookup_matches_domain_and_subdomains():
    assert worldunis.find("rahim@du.ac.bd")["name"] == "University of Dhaka"
    assert worldunis.find("rahim@cse.du.ac.bd")["domain"] == "du.ac.bd"          # a department's sub-domain
    assert set(worldunis.find("x@apu.edu.my")["domains"]) >= {"apu.edu.my", "apiit.edu.my"}
    assert worldunis.find("x@gmail.com") is None
    assert worldunis.find("x@ac.bd") is None                                         # a shared suffix, not a university
    assert worldunis.find("x@khio.no") is None                                       # listed for two universities: ambiguous
    snap = worldunis.snapshot()
    assert snap["count"] > 9000 and snap["licence"] == "MIT" and snap["fetched"]


def test_new_student_from_dhaka_is_put_in_university_of_dhaka(db):
    _apu(db)
    u = auth.signup(db, "rahim@du.ac.bd", "Rahim", "password123")
    du = db.get(Institution, u.institution_id)
    assert (du.name, du.country, du.source, du.email_domain) == ("University of Dhaka", "Bangladesh", "world", "du.ac.bd")
    v = auth.signup(db, "karim@cse.du.ac.bd", "Karim", "password123")                # second student: same group
    assert v.institution_id == du.id
    assert db.query(Institution).filter(Institution.name == "University of Dhaka").count() == 1
    assert not v.email_verified                                                      # still has to confirm the email


def test_registered_university_is_used_and_its_other_domain_joins_it(db):
    _apu(db)
    apu = db.query(Institution).one()
    assert auth.signup(db, "a@mail.apu.edu.my", "A", "password123").institution_id == apu.id
    b = auth.signup(db, "b@apiit.edu.my", "B", "password123")       # APU's older domain, in the world list
    assert b.institution_id == apu.id
    db.refresh(apu)
    assert "apiit.edu.my" in apu.domains() and db.query(Institution).count() == 1
    assert auth.institution_for_email(db, "c@mail.apiit.edu.my").id == apu.id


def test_unknown_domain_still_goes_to_review(db):
    _apu(db)
    try:
        auth.signup(db, "x@lakeside-college.my", "X", "password123")
        assert False, "should be refused"
    except NotAllowed:
        pass
    assert db.get(DomainRequest, "lakeside-college.my").status == "pending"
    assert db.query(Institution).count() == 1


def test_world_list_can_be_switched_off(db, monkeypatch):
    _apu(db)
    monkeypatch.setattr(worldunis, "ENABLED", False)
    try:
        auth.signup(db, "rahim@du.ac.bd", "Rahim", "password123")
        assert False, "should be refused"
    except NotAllowed:
        pass


def test_signup_chip_and_admin_page(db):
    _apu(db)
    c = TestClient(API.app)
    assert c.get("/auth/university", params={"email": "rahim@du.ac.bd"}).json() == {"university": "University of Dhaka"}
    assert db.query(Institution).count() == 1                      # the sign-up hint alone adds nothing
    r = c.post("/auth/signup", json={"email": "admin@apu.edu.my", "name": "Admin", "password": "password123"})
    db.query(User).filter(User.email == "admin@apu.edu.my").update({"role": "admin"}); db.commit()
    a = {"Authorization": f"Bearer {r.json()['token']}"}
    assert c.post("/auth/signup", json={"email": "rahim@du.ac.bd", "name": "Rahim", "password": "password123"}).status_code == 200
    rows = {x["name"]: x for x in c.get("/admin/universities", headers=a).json()}
    du = rows["University of Dhaka"]
    assert (du["source"], du["country"], du["students"]) == ("world", "Bangladesh", 1)
    assert rows["Asia Pacific University"]["source"] == "admin"
    assert c.get("/admin/world-list", headers=a).json()["count"] > 9000
    # the admin renames it and adds a domain; a domain another university has is refused
    ok = c.patch(f"/admin/universities/{du['id']}", headers=a,
                 json={"name": "Dhaka University", "email_domain": "du.ac.bd", "extra_domains": "du-alumni.ac.bd, @DU.edu.bd"})
    assert ok.status_code == 200 and ok.json()["domains"] == ["du.ac.bd", "du-alumni.ac.bd", "du.edu.bd"]
    assert c.patch(f"/admin/universities/{du['id']}", headers=a,
                   json={"name": "Dhaka University", "email_domain": "du.ac.bd", "extra_domains": ["apu.edu.my"]}).status_code == 400
    assert c.patch(f"/admin/universities/{du['id']}", headers=a,      # leaving extra_domains out keeps them
                   json={"name": "Dhaka Uni", "email_domain": "du.ac.bd"}).json()["extra_domains"] == ["du-alumni.ac.bd", "du.edu.bd"]
    assert c.post("/admin/universities", headers=a,
                  json={"name": "Copy", "email_domain": "lakeside.my", "extra_domains": ["du.edu.bd"]}).status_code == 400
    assert auth.institution_for_email(db, "z@du.edu.bd").name == "Dhaka Uni"

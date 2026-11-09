"""Lecturer requests need a staff ID photo (2 Nov); only the people who decide can see it; deleted on approval."""
from pathlib import Path

from fastapi.testclient import TestClient
from signup_helper import post_signup, staff_id_png

from notesynth.api import main as API
from notesynth.db import Institution, User

PW = "password123"


def _setup(db):
    db.add_all([Institution(name="Asia Pacific University", email_domain="apu.edu.my"),
                Institution(name="Universiti Malaya", email_domain="um.edu.my")]); db.commit()
    c = TestClient(API.app)
    h = lambda r: {"Authorization": f"Bearer {r.json()['token']}"}
    admin = h(post_signup(c, {"email": "admin@apu.edu.my", "name": "Admin", "password": PW}))
    db.query(User).filter(User.email == "admin@apu.edu.my").update({"role": "admin"})
    vet = h(post_signup(c, {"email": "vet@apu.edu.my", "name": "Vet", "password": PW, "role": "lecturer"}))
    db.query(User).filter(User.email == "vet@apu.edu.my").update({"lecturer_status": "approved"}); db.commit()
    return c, h, admin, vet


def test_lecturer_request_needs_a_staff_id_photo(db):
    c, h, admin, vet = _setup(db)
    form = {"email": "new@apu.edu.my", "name": "Dr New", "password": PW}
    r = c.post("/auth/signup", json={**form, "role": "lecturer"})                 # the old way is refused
    assert r.status_code == 400 and "staff ID" in r.text
    assert c.post("/auth/signup/lecturer", data=form).status_code == 400          # no photo
    bad = c.post("/auth/signup/lecturer", data=form, files={"staff_id": ("id.png", b"not a picture", "image/png")})
    assert bad.status_code == 400 and "picture" in bad.text
    assert db.query(User).filter(User.email == "new@apu.edu.my").count() == 0     # nothing half-created
    ok = c.post("/auth/signup/lecturer", data=form, files={"staff_id": ("id.png", staff_id_png(), "image/png")})
    assert ok.status_code == 200 and ok.json()["user"]["has_staff_id"]
    assert ok.json()["user"]["lecturer_status"] == "pending"


def test_only_deciders_see_it_and_it_is_deleted_on_approval(db):
    c, h, admin, vet = _setup(db)
    new = h(post_signup(c, {"email": "new@apu.edu.my", "name": "Dr New", "password": PW, "role": "lecturer"}))
    um = h(post_signup(c, {"email": "um@um.edu.my", "name": "Dr UM", "password": PW, "role": "lecturer"}))
    db.query(User).filter(User.email == "um@um.edu.my").update({"lecturer_status": "approved"}); db.commit()
    stu = h(post_signup(c, {"email": "s@mail.apu.edu.my", "name": "S", "password": PW}))
    nid = db.query(User).filter(User.email == "new@apu.edu.my").one().id
    url = f"/lecturer-requests/{nid}/staff-id"
    reqs = c.get("/lecturer-requests", headers=admin).json()["pending"]
    assert next(r for r in reqs if r["id"] == nid)["has_staff_id"]
    assert c.get(url, headers=admin).headers["content-type"] == "image/jpeg"     # admin
    assert c.get(url, headers=vet).status_code == 200                             # verified colleague, same university
    for who in (um, stu, new):                                                    # other university, student, self
        assert c.get(url, headers=who).status_code == 403
    path = Path(db.get(User, nid).staff_id_image)
    assert path.exists()
    assert c.post(f"/lecturer-requests/{nid}", json={"approve": True}, headers=vet).status_code == 200
    db.expire_all()
    assert db.get(User, nid).staff_id_image == "" and not path.exists()           # deleted once approved
    assert c.get(url, headers=admin).status_code == 404


def test_waiting_request_can_add_or_change_the_photo(db):
    c, h, admin, vet = _setup(db)
    from notesynth.services import auth
    old = auth.signup(db, "old@apu.edu.my", "Dr Old", PW, "lecturer")             # asked before photos were required
    tok = {"Authorization": f"Bearer {auth.sign_in(db, old)}"}
    assert c.get("/me", headers=tok).json()["has_staff_id"] is False
    r = c.put("/me/staff-id", headers=tok, files={"file": ("id.png", staff_id_png(), "image/png")})
    assert r.status_code == 200 and c.get("/me", headers=tok).json()["has_staff_id"] is True
    assert c.put("/me/staff-id", headers=vet, files={"file": ("id.png", staff_id_png(), "image/png")}).status_code == 403

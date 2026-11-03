"""End-to-end through HTTP: sign up, create a class, join, write, build, remove."""
import pytest
from fastapi.testclient import TestClient

from notesynth.api import main as API
from notesynth.db import Institution
from notesynth.services import synthesis as S
from signup_helper import post_signup


@pytest.fixture
def client(db):
    db.add_all([Institution(name="Asia Pacific University", email_domain="apu.edu.my"),
                Institution(name="Universiti Malaya", email_domain="um.edu.my")]); db.commit()
    API.RUN_BUILD = S.build
    return TestClient(API.app)


def signup(c, email, name, role="student"):
    r = post_signup(c, {"email": email, "name": name, "password": "password123", "role": role})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_full_thin_slice(client, db):
    c = client
    lec = signup(c, "lec@apu.edu.my", "Dr. L", "lecturer")
    assert c.post("/classes", json={"code": "C1", "name": "Networks", "weeks": 2}, headers=lec).status_code == 403
    from notesynth.db import User
    db.query(User).filter(User.email == "lec@apu.edu.my").update({"lecturer_status": "approved"}); db.commit()
    cls = c.post("/classes", json={"code": "C1", "name": "Networks", "weeks": 2, "allow_other_universities": True},
                 headers=lec).json()
    a, b, o = signup(c, "a@mail.apu.edu.my", "A"), signup(c, "b@mail.apu.edu.my", "B"), signup(c, "o@siswa.um.edu.my", "O")
    for h in (a, b, o):
        assert c.post("/classes/join", json={"join_code": cls["join_code"]}, headers=h).json()["status"] == "pending"
    mem = c.get(f"/classes/{cls['id']}/members", headers=lec).json()
    assert mem["counts"]["pending"] == 3 and sum(p["outsider"] for p in mem["pending"]) == 1
    for p in mem["pending"]:
        assert c.post(f"/classes/{cls['id']}/members/{p['user_id']}/decide", json={"approve": True}, headers=lec).status_code == 200
    wk = c.get(f"/classes/{cls['id']}", headers=a).json()["weeks"][0]["id"]
    c.put(f"/weeks/{wk}/note", json={"text": "A MAC address is 48 bits long."}, headers=a)
    c.put(f"/weeks/{wk}/note", json={"text": "MAC addresses are 48 bits long."}, headers=b)
    c.put(f"/weeks/{wk}/note", json={"text": "A MAC address is 32 bits long."}, headers=o)
    assert c.get(f"/weeks/{wk}/note", headers=lec).status_code == 403          # lecturer never reads notes
    assert c.post(f"/weeks/{wk}/synthesis", headers=a).json()["status"] in ("queued", "done")
    view = c.get(f"/weeks/{wk}/synthesis", headers=b).json()
    assert view["version"] == 1 and view["contributors"] == 3
    assert c.get(f"/weeks/{wk}/synthesis", headers=lec).status_code == 403
    out_id = [m for m in c.get(f"/classes/{cls['id']}/members", headers=lec).json()["outsiders"]][0]["user_id"]
    r = c.post(f"/classes/{cls['id']}/members/{out_id}/remove", json={"block": True}, headers=lec).json()
    assert r["weeks_rebuilding"] == [wk]
    view = c.get(f"/weeks/{wk}/synthesis", headers=b).json()
    assert view["version"] == 2 and view["contributors"] == 2
    assert "32" not in str(view["sections"])          # (not str(view): a timestamp can contain "32")
    assert c.get(f"/weeks/{wk}/note", headers=o).json()["text"] == "A MAC address is 32 bits long."
    assert c.post("/classes/join", json={"join_code": cls["join_code"]}, headers=o).status_code == 403


def test_needs_sign_in(client):
    assert client.get("/classes").status_code == 401
    assert client.get("/classes", headers={"Authorization": "Bearer nonsense"}).status_code == 403

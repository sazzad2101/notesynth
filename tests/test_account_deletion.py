"""Deleting an account for good (10 Nov 2026): a one-time code, then 7 days to change your mind, a reminder a day
before, then everything is erased and a last email confirms it. A lecturer's classes are handed to a colleague or
end and stay for the students."""
import io
import re
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from notesynth import db as D
from notesynth.db import AccountDeletion, Class, Figure, Note, Task, Upload, User, now
from notesynth.services import accountdeletion as AD, figures as FIG, mailer
from signup_helper import post_signup
from test_build2 import world  # noqa: F401


@pytest.fixture(autouse=True)
def _files_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(AD, "UPLOAD_DIR", tmp_path / "uploads")
    mailer.SENT.clear()


def code_for(email):
    sub = [s for to, s, _ in mailer.SENT if to == email and "delete your NoteSynth account" in s][-1]
    return re.match(r"(\d{6})", sub).group(1)


def schedule(c, h, email):
    assert c.post("/me/deletion/code", headers=h).json()["sent"] is True
    r = c.post("/me/deletion", json={"code": code_for(email)}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def refs_to(db, uid):
    """Every row anywhere that still points at this user."""
    left = []
    for t in D.Base.metadata.sorted_tables:
        for col in t.columns:
            if any(fk.column.table.name == "users" for fk in col.foreign_keys) or (t.name, col.name) == ("users", "decided_by"):
                n = db.execute(select(t.c.id if "id" in t.c else col).where(col == uid)).first() if t.name != "users" \
                    else db.execute(select(t.c.id).where(col == uid)).first()
                if n:
                    left.append(f"{t.name}.{col.name}")
    if db.get(User, uid):
        left.append("users")
    return left


# ------------------------------------------------------------------ asking
def test_code_then_seven_days_then_cancel(world, db):
    c, a = world["c"], world["a"]
    assert c.get("/me/deletion", headers=a).json()["scheduled"] is False
    assert c.post("/me/deletion", json={"code": "123456"}, headers=a).status_code == 400        # no code sent yet
    st = schedule(c, a, "a@mail.apu.edu.my")
    assert st["scheduled"] is True
    when = D.SessionLocal().get(AccountDeletion, c.get("/me", headers=a).json()["id"]).delete_at
    assert abs((when.replace(tzinfo=None) - now().replace(tzinfo=None)) - timedelta(days=7)) < timedelta(minutes=1)
    assert c.get("/me", headers=a).json()["deletion_at"]                    # the red banner shows on every page
    assert c.get("/weeks/{}/note".format(world["wk"]), headers=a).status_code == 200   # the account still works
    assert c.post("/me/deletion/code", headers=a).status_code == 400        # already set
    assert c.delete("/me/deletion", headers=a).json()["scheduled"] is False
    assert c.get("/me", headers=a).json()["deletion_at"] is None


def test_wrong_codes_and_old_codes(world, db):
    c, a = world["c"], world["a"]
    c.post("/me/deletion/code", headers=a)
    first = code_for("a@mail.apu.edu.my")
    c.post("/me/deletion/code", headers=a)                                     # a new code: the old one stops working
    second = code_for("a@mail.apu.edu.my")
    tries = 0
    if first != second:
        assert c.post("/me/deletion", json={"code": first}, headers=a).status_code == 400
        tries = 1
    for _ in range(4 - tries):
        c.post("/me/deletion", json={"code": "000000" if second != "000000" else "111111"}, headers=a)
    r = c.post("/me/deletion", json={"code": "000000" if second != "000000" else "111111"}, headers=a)
    assert "no longer works" in r.json()["detail"]
    assert c.post("/me/deletion", json={"code": second}, headers=a).status_code == 400      # cancelled after 5 wrong
    assert c.post("/me/deletion", json={"code": second}, headers=world["b"]).status_code == 400  # not b's code


def test_only_the_last_admin_is_kept(db, world):
    c = world["c"]
    u = db.query(User).filter(User.email == "a@mail.apu.edu.my").one()
    u.role = "admin"; db.commit()
    r = c.post("/me/deletion/code", headers=world["a"])
    assert r.status_code == 403 and "only administrator" in r.json()["detail"]
    v = db.query(User).filter(User.email == "b@mail.apu.edu.my").one()
    v.role = "admin"; db.commit()
    assert c.post("/me/deletion/code", headers=world["a"]).status_code == 200


# ------------------------------------------------------------------ the reminder and the deletion
def test_reminder_a_day_before_then_deleted_with_a_last_email(world, db):
    c, a = world["c"], world["a"]
    schedule(c, a, "a@mail.apu.edu.my")
    uid = c.get("/me", headers=a).json()["id"]
    r = db.get(AccountDeletion, uid)
    due = r.delete_at.replace(tzinfo=None)
    assert AD.run_due(db, at=due - timedelta(days=3)) == {"reminded": 0, "deleted": 0}
    assert AD.run_due(db, at=due - timedelta(hours=23)) == {"reminded": 1, "deleted": 0}
    to, subject, text = mailer.SENT[-1]
    assert to == "a@mail.apu.edu.my" and subject == "Your NoteSynth account will be deleted tomorrow"
    assert "Cancel deletion" in text and "UTC" in text
    assert AD.run_due(db, at=due - timedelta(hours=1)) == {"reminded": 0, "deleted": 0}      # no second reminder
    assert AD.run_due(db, at=due + timedelta(minutes=1)) == {"reminded": 0, "deleted": 1}
    db.expire_all()
    assert db.get(User, uid) is None
    to, subject, text = mailer.SENT[-1]
    assert to == "a@mail.apu.edu.my" and subject == "Your NoteSynth account has been deleted"
    assert c.get("/me", headers=a).status_code in (401, 403, 404)             # the old sign-in is gone too


def test_server_off_still_gives_a_days_warning(world, db):
    c, a = world["c"], world["a"]
    schedule(c, a, "a@mail.apu.edu.my")
    uid = c.get("/me", headers=a).json()["id"]
    due = db.get(AccountDeletion, uid).delete_at.replace(tzinfo=None)
    late = due + timedelta(days=2)                                            # the server was off all week
    assert AD.run_due(db, at=late) == {"reminded": 1, "deleted": 0}
    assert AD.run_due(db, at=late + timedelta(hours=12)) == {"reminded": 0, "deleted": 0}
    assert AD.run_due(db, at=late + timedelta(hours=24, minutes=1)) == {"reminded": 0, "deleted": 1}


def test_cancelled_in_time_means_nothing_happens(world, db):
    c, a = world["c"], world["a"]
    schedule(c, a, "a@mail.apu.edu.my")
    uid = c.get("/me", headers=a).json()["id"]
    due = db.get(AccountDeletion, uid).delete_at.replace(tzinfo=None)
    AD.run_due(db, at=due - timedelta(hours=20))
    c.delete("/me/deletion", headers=a)
    assert AD.run_due(db, at=due + timedelta(days=1)) == {"reminded": 0, "deleted": 0}
    assert db.get(User, uid) is not None


# ------------------------------------------------------------------ what's erased
def _png():
    from PIL import Image
    buf = io.BytesIO(); Image.new("RGB", (400, 300), "white").save(buf, "PNG"); return buf.getvalue()


class _Finder:
    def find(self, data, subject=""):
        return [{"box": [100, 100, 900, 900], "keep": True, "caption": "A diagram", "labels": ["x"]}]


def test_everything_of_theirs_is_erased_and_the_class_notes_rebuilt(world, db, monkeypatch):
    c, a, b, lec, wk, cid = world["c"], world["a"], world["b"], world["lec"], world["wk"], world["cls"]["id"]
    monkeypatch.setattr(FIG, "DETECTOR", _Finder())
    up = c.post(f"/weeks/{wk}/uploads", files={"file": ("p.png", _png(), "image/png")}, headers=a).json()
    c.put(f"/weeks/{wk}/note", json={"text": f"Zebra routing is unique to A.\n[[photo:{up['id']}]]"}, headers=a)
    c.put(f"/weeks/{wk}/note", json={"text": "TCP uses a three-way handshake."}, headers=b)
    c.post(f"/weeks/{wk}/synthesis", headers=b)
    texts = [p["text"] for s in c.get(f"/weeks/{wk}/synthesis", headers=b).json()["sections"] for p in s["points"]]
    assert any("Zebra" in t for t in texts)
    # lots of other things that belong to A
    c.post("/me/personal-notes", json={"title": "Mine", "body": "private"}, headers=a)
    c.post(f"/classes/{cid}/questions", json={"text": "Why is the sky blue in networking?", "reword": False}, headers=a)
    c.put("/me/avatar", files={"file": ("a.png", _png(), "image/png")}, headers=a)
    c.post("/bugs", data={"text": "a bug", "page": "x", "where": "y", "browser": "z"}, headers=a)
    pid = next(p["id"] for s in c.get(f"/weeks/{wk}/synthesis", headers=b).json()["sections"] for p in s["points"]
               if "handshake" in p["text"])
    c.post(f"/claims/{pid}/flag", json={"reason": "joke"}, headers=a)
    u = db.query(User).filter(User.email == "a@mail.apu.edu.my").one()
    uid, files = u.id, [db.query(Upload).one().path] + [f.path for f in db.query(Figure)]
    assert all(Path(p).exists() for p in files) and db.query(Figure).count() == 1

    AD.erase(db, u)
    db.expire_all()
    assert refs_to(db, uid) == []                                 # nothing anywhere points at them any more
    assert not any(Path(p).exists() for p in files)
    assert db.query(Note).filter(Note.author_id == uid).count() == 0
    texts = [p["text"] for s in c.get(f"/weeks/{wk}/synthesis", headers=b).json()["sections"] for p in s["points"]]
    assert texts and not any("Zebra" in t for t in texts)        # rebuilt without them
    assert any("handshake" in t for t in texts)
    # the same email can sign up again: a new, empty account
    r = post_signup(c, {"email": "a@mail.apu.edu.my", "name": "A again", "password": "password123"})
    assert r.status_code == 200 and r.json()["user"]["id"] != uid


# ------------------------------------------------------------------ a lecturer's classes
def _second_lecturer(c, db, email="lec2@apu.edu.my"):
    h = {"Authorization": f"Bearer {post_signup(c, {'email': email, 'name': 'Dr Two', 'password': 'password123', 'role': 'lecturer'}).json()['token']}"}
    db.query(User).filter(User.email == email).update({"lecturer_status": "approved"}); db.commit()
    return h


def test_hand_a_class_to_a_colleague(world, db):
    c, lec, cid = world["c"], world["lec"], world["cls"]["id"]
    lec2 = _second_lecturer(c, db)
    assert c.post(f"/classes/{cid}/transfer", json={"email": "a@mail.apu.edu.my"}, headers=lec).status_code == 400  # a student
    assert c.post(f"/classes/{cid}/transfer", json={"email": "nobody@apu.edu.my"}, headers=lec).status_code == 400
    assert c.post(f"/classes/{cid}/transfer", json={"email": "lec2@apu.edu.my"}, headers=world["a"]).status_code == 403
    r = c.post(f"/classes/{cid}/transfer", json={"email": "lec2@apu.edu.my"}, headers=lec).json()
    assert r["offered_to"] == "lec2@apu.edu.my"
    assert c.get(f"/classes/{cid}", headers=lec).json()["transfer_to"]["email"] == "lec2@apu.edu.my"
    offers = c.get("/me/transfer-offers", headers=lec2).json()
    assert [o["class_id"] for o in offers] == [cid] and offers[0]["students"] == 2
    assert c.post(f"/transfer-offers/{cid}", json={"accept": True}, headers=world["a"]).status_code == 404
    assert c.post(f"/transfer-offers/{cid}", json={"accept": True}, headers=lec2).json()["accepted"] is True
    assert db.get(Class, cid).owner_id != c.get("/me", headers=lec).json()["id"]
    assert [x["id"] for x in c.get("/classes", headers=lec2).json()] == [cid]
    assert c.get(f"/classes/{cid}", headers=lec).status_code == 404       # the old lecturer no longer has it


def test_decline_and_take_back(world, db):
    c, lec, cid = world["c"], world["lec"], world["cls"]["id"]
    lec2 = _second_lecturer(c, db)
    c.post(f"/classes/{cid}/transfer", json={"email": "lec2@apu.edu.my"}, headers=lec)
    assert c.post(f"/transfer-offers/{cid}", json={"accept": False}, headers=lec2).json()["accepted"] is False
    assert c.get("/me/transfer-offers", headers=lec2).json() == []
    c.post(f"/classes/{cid}/transfer", json={"email": "lec2@apu.edu.my"}, headers=lec)
    c.delete(f"/classes/{cid}/transfer", headers=lec)
    assert c.get("/me/transfer-offers", headers=lec2).json() == []


def test_a_deleted_lecturers_class_ends_and_stays_for_students(world, db):
    c, lec, a, cid, wk = world["c"], world["lec"], world["a"], world["cls"]["id"], world["wk"]
    c.post(f"/classes/{cid}/tasks", json={"week_id": wk, "kind": "assignment", "title": "Read chapter 3",
                                          "details": "", "due_on": None}, headers=lec)
    st = c.get("/me/deletion", headers=lec).json()
    assert [x["id"] for x in st["classes"]] == [cid]                       # the page lists what will happen to them
    u = db.query(User).filter(User.email == "lec@apu.edu.my").one()
    uid = u.id
    AD.erase(db, u)
    db.expire_all()
    cls = db.get(Class, cid)
    assert cls.status == "ended" and db.get(User, cls.owner_id).display_name == "Former lecturer"
    assert refs_to(db, uid) == []
    v = c.get(f"/classes/{cid}", headers=a).json()
    assert v["status"] == "ended"                                         # read-only for the students, still there
    assert db.query(Task).filter(Task.class_id == cid).count() == 1
    former = db.get(User, cls.owner_id)
    assert c.post("/auth/login", json={"email": former.email, "password": "!"}).status_code in (400, 403)

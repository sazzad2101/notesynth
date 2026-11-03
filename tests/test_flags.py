"""Flag-and-review: students flag an unusable point, the class rep removes or keeps it."""
import json

from notesynth.db import User
from test_screens import view_text, w  # noqa: F401  (the shared class fixture)


def point_id(w, text, who=0):
    v = w["c"].get(f"/weeks/{w['w1']}/synthesis", headers=w["st"][who]).json()
    return next(p["id"] for s in v["sections"] for p in s["points"] if text in p["text"])


def make_rep(w, who):
    c, cid, lec = w["c"], w["cls"]["id"], w["lec"]
    uid = c.get("/me", headers=w["st"][who]).json()["id"]
    assert c.post(f"/classes/{cid}/rep", json={"user_id": uid}, headers=lec).status_code == 200


def test_flag_review_remove_rebuilds_without_it(w, db):
    c, cid = w["c"], w["cls"]["id"]
    make_rep(w, 2)
    pid = point_id(w, "UDP gradients")
    assert c.post(f"/claims/{pid}/flag", json={"reason": "joke"}, headers=w["st"][1]).json()["flagged"] == 1
    assert c.post(f"/claims/{pid}/flag", json={"reason": "joke"}, headers=w["st"][1]).json()["flagged"] == 0  # once
    c.post(f"/claims/{pid}/flag", json={"reason": "wrong_page"}, headers=w["st"][0])
    rows = c.get(f"/classes/{cid}/flags", headers=w["st"][2]).json()
    assert len(rows) == 1 and rows[0]["students"] == 2 and "UDP gradients" in rows[0]["text"]
    assert set(rows[0]["reasons"]) == {"joke or spam", "wrong page"}
    raw = json.dumps(rows)
    for u in db.query(User).all():                       # neither the author nor the flaggers are named
        assert u.email not in raw and u.display_name not in raw
    assert "note_id" not in raw and "flagged_by" not in raw
    assert c.get("/me/home", headers=w["st"][2]).json()[0]["flagged"] == 1
    r = c.post(f"/classes/{cid}/flags/{rows[0]['key']}", json={"remove": True}, headers=w["st"][2]).json()
    assert r["removed"] and r["rebuilding_week"] == w["w1"]
    assert "UDP gradients" not in view_text(w)
    assert "TCP uses a three-way handshake" in view_text(w)          # the rest of that page is still used
    # the author keeps the line on their own page, and My notes says one line was removed
    assert "UDP gradients" in c.get(f"/weeks/{w['w1']}/note", headers=w["st"][0]).json()["text"]
    assert c.get("/me/notes", headers=w["st"][0]).json()[0]["removed_by_rep"] == 1
    assert c.get(f"/classes/{cid}/flags", headers=w["st"][2]).json() == []


def test_keep_closes_the_flags(w):
    c, cid = w["c"], w["cls"]["id"]
    make_rep(w, 2)
    pid = point_id(w, "UDP gradients")
    c.post(f"/claims/{pid}/flag", json={"reason": "other_class"}, headers=w["st"][1])
    key = c.get(f"/classes/{cid}/flags", headers=w["st"][2]).json()[0]["key"]
    assert c.post(f"/classes/{cid}/flags/{key}", json={"remove": False}, headers=w["st"][2]).json()["removed"] is False
    assert c.get(f"/classes/{cid}/flags", headers=w["st"][2]).json() == []
    assert "UDP gradients" in view_text(w)


def test_only_the_rep_reviews_and_the_lecturer_sees_a_count(w):
    c, cid = w["c"], w["cls"]["id"]
    make_rep(w, 2)
    pid = point_id(w, "UDP gradients")
    c.post(f"/claims/{pid}/flag", json={"reason": "joke"}, headers=w["st"][1])
    assert c.get(f"/classes/{cid}/flags", headers=w["st"][1]).status_code == 403
    assert c.get(f"/classes/{cid}/flags", headers=w["lec"]).status_code == 403
    assert c.get(f"/classes/{cid}/members", headers=w["lec"]).json()["flags_open"] == 1


def test_outsiders_cannot_flag_and_reasons_are_checked(w):
    c = w["c"]
    pid = point_id(w, "UDP gradients")
    stranger = w["signup"]("x@mail.apu.edu.my")
    assert c.post(f"/claims/{pid}/flag", json={"reason": "joke"}, headers=stranger).status_code == 403
    assert c.post(f"/claims/{pid}/flag", json={"reason": "wrong"}, headers=w["st"][1]).status_code == 400
    assert c.post(f"/claims/{pid}/flag", json={"reason": "joke"}, headers=w["lec"]).status_code == 403

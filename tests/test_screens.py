"""Backend for the interface-v5 screens: My notes, Search, Study aids, home cards, admin review queues."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from conftest import fake_sim
from test_ask import FakeAskLLM
from notesynth.api import main as API
from notesynth.db import Institution, Synthesis, User
from notesynth.services import ask as A, studyaids as SA, synthesis as S, topics as TP
from signup_helper import post_signup


class MergeLLM(FakeAskLLM):
    """Like FakeLLM, but sentences that several students wrote word for word become ONE sentence citing all
    of them - so key points (>= 2 students) exist. Study-aid prompts get one invented answer each, which the
    check must drop."""
    def synthesise(self, topic, units, max_tokens=0):
        by_text = {}
        for i, t in units.items():
            by_text.setdefault(t, []).append(i)
        return [{"section": "Notes", "text": t, "cites": ids} for t, ids in by_text.items()]

    def json_obj(self, prompt, **k):
        if "Pick the KEY POINTS" in prompt:            # every sentence becomes a point, plus one invented point
            kp = re.findall(r"^\[(\d+)\] \(Week (\d+), \d+ students?\) (.*)$", prompt, re.M)
            self.usage_log.append({"prompt_tokens": 1000, "completion_tokens": 100})
            weeks = {}
            for i, wk, t in kp:
                weeks.setdefault(int(wk), []).append({"text": t, "ids": [int(i)]})
            first = next(iter(weeks))
            weeks[first].append({"text": "Packets are delivered by owls.", "ids": [int(kp[0][0])]})
            return {"weeks": [{"week": wk, "points": ps} for wk, ps in weeks.items()]}
        pts = re.findall(r"^\[(\d+)\] \(Week (\d+)\) (.*?)( \[classmates disagree\])?$", prompt, re.M)
        if "Make revision flashcards" in prompt:
            cards = [{"id": int(i), "q": f"What about point {i}?", "a": t} for i, w, t, d in pts]
            return {"cards": cards + [{"id": int(pts[0][0]), "q": "Made up?", "a": "Routers are made of cheese."}]}
        if "Write a short revision summary" in prompt:
            return {"weeks": [{"week": int(pts[0][1]), "sentences": [{"text": t, "ids": [int(i)]} for i, w, t, d in pts]
                               + [{"text": "The moon routes all packets.", "ids": [1]}]}]}
        return super().json_obj(prompt, **k)


@pytest.fixture
def w(db):
    db.add_all([Institution(name="Asia Pacific University", email_domain="apu.edu.my")]); db.commit()
    API.RUN_BUILD = S.build
    llm = MergeLLM()
    S.ENGINES = (llm, S.ENGINES[1], S.ENGINES[2], fake_sim)
    A.ENGINES, SA.LLM, TP.LLM = (llm, fake_sim), llm, None
    c = TestClient(API.app)

    def signup(email, role="student", **extra):
        r = post_signup(c, {"email": email, "name": email.split("@")[0], "password": "password123",
                                         "role": role, **extra})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}
    lec = signup("lec@apu.edu.my", "lecturer")
    db.query(User).filter(User.email == "lec@apu.edu.my").update({"lecturer_status": "approved"}); db.commit()
    cls = c.post("/classes", json={"code": "C1", "name": "Networks", "weeks": 3}, headers=lec).json()
    st = [signup(f"s{i}@mail.apu.edu.my") for i in range(3)]
    for h in st:
        c.post("/classes/join", json={"join_code": cls["join_code"]}, headers=h)
    for p in c.get(f"/classes/{cls['id']}/members", headers=lec).json()["pending"]:
        c.post(f"/classes/{cls['id']}/members/{p['user_id']}/decide", json={"approve": True}, headers=lec)
    w1 = cls["weeks"][0]["id"]
    shared = "TCP uses a three-way handshake to open a connection."
    t0 = shared + "\nUDP gradients are irrelevant here.\nMy secret thought about routers."
    a = t0.index("My secret")
    c.put(f"/weeks/{w1}/note", json={"text": t0, "excluded": [[a, len(t0)]]}, headers=st[0])   # last line: Don't share
    c.put(f"/weeks/{w1}/note", json={"text": shared + "\nDNS translates names into addresses."}, headers=st[1])
    c.put(f"/weeks/{w1}/note", json={"text": "DNS translates names into addresses."}, headers=st[2])
    assert c.post(f"/weeks/{w1}/synthesis", headers=st[0]).status_code == 200
    yield {"c": c, "lec": lec, "st": st, "cls": cls, "w1": w1, "signup": signup}
    A.ENGINES, SA.LLM = None, None


def view_text(w, who=0):
    v = w["c"].get(f"/weeks/{w['w1']}/synthesis", headers=w["st"][who]).json()
    return " ".join(p["text"] for s in v["sections"] for p in s["points"])


# ------------------------------------------------------------------ My notes
def test_my_notes_lists_shares_and_stops_sharing(w):
    c, s0 = w["c"], w["st"][0]
    notes = c.get("/me/notes", headers=s0).json()
    assert len(notes) == 1 and notes[0]["status"] == "partly" and notes[0]["class_code"] == "C1"
    assert "UDP gradients" in view_text(w) and "secret thought" not in view_text(w)
    assert c.post(f"/notes/{notes[0]['id']}/share", json={"shared": False}, headers=s0).status_code == 200
    assert c.get("/me/notes", headers=s0).json()[0]["status"] == "not_shared"
    assert "UDP gradients" not in view_text(w)                        # rebuilt without the page
    c.post(f"/notes/{notes[0]['id']}/share", json={"shared": True}, headers=s0)
    assert "UDP gradients" in view_text(w)
    # someone else can't touch it
    assert c.post(f"/notes/{notes[0]['id']}/share", json={"shared": False}, headers=w["st"][1]).status_code == 404


def test_delete_erases_note_and_old_versions_that_used_it(w, db):
    c, s0 = w["c"], w["st"][0]
    nid = c.get("/me/notes", headers=s0).json()[0]["id"]
    before = db.query(Synthesis).filter(Synthesis.week_id == w["w1"]).count()
    assert before >= 1
    assert c.delete(f"/notes/{nid}", headers=s0).status_code == 200
    assert c.get("/me/notes", headers=s0).json() == []
    assert "UDP gradients" not in view_text(w, 1)
    db.expire_all()
    # the versions that used the note are gone; only the rebuild remains
    assert db.query(Synthesis).filter(Synthesis.week_id == w["w1"]).count() == 1


# ------------------------------------------------------------------ Search
def test_search_finds_class_notes_and_own_notes_only(w):
    c = w["c"]
    r = c.get("/search", params={"q": "handshake"}, headers=w["st"][2]).json()
    kinds = {x["kind"] for x in r["results"]}
    assert kinds == {"class"}                                          # s2 never wrote about handshakes
    r = c.get("/search", params={"q": "secret routers"}, headers=w["st"][0]).json()
    assert [x["kind"] for x in r["results"]] == ["mine"]               # private-ish line: only the author finds it
    assert c.get("/search", params={"q": "secret routers"}, headers=w["st"][1]).json()["count"] == 0
    r = c.get("/search", params={"q": "handshake", "scope": "mine"}, headers=w["st"][0]).json()
    assert {x["kind"] for x in r["results"]} == {"mine"}
    assert c.get("/search", params={"q": "gradient"}, headers=w["st"][0]).json()["count"] >= 1   # word starts match
    assert c.get("/search", params={"q": "handshake"}, headers=w["lec"]).status_code == 403
    assert c.get("/search", params={"q": "a"}, headers=w["st"][0]).status_code == 400


# ------------------------------------------------------------------ Study aids
def test_key_points_use_all_checked_notes_and_show_counts(w):
    """22 Oct: key points come from EVERY checked sentence (not only ones 2+ students wrote), are checked, and
    say how many students wrote them."""
    kp = w["c"].get(f"/classes/{w['cls']['id']}/study/points", headers=w["st"][0]).json()
    by_text = {p["text"]: p for p in kp["points"]}
    assert by_text["TCP uses a three-way handshake to open a connection."]["students"] == 2
    assert by_text["UDP gradients are irrelevant here."]["students"] == 1         # one student's point is kept
    assert "Packets are delivered by owls." not in by_text                        # invented: dropped by the check
    assert "My secret thought about routers." not in by_text                      # Don't share stays out
    assert kp["condensed"] is True and all(p["show_count"] for p in kp["points"])  # 3 writers -> counts shown
    calls = len(SA.LLM.usage_log)
    w["c"].get(f"/classes/{w['cls']['id']}/study/points", headers=w["st"][1])     # same notes -> cached
    assert len(SA.LLM.usage_log) == calls
    assert w["c"].get(f"/classes/{w['cls']['id']}/study/points", headers=w["lec"]).status_code == 403


def test_key_points_fall_back_to_the_checked_notes_when_the_model_fails(w):
    class Broken:
        usage_log = []

        def json_obj(self, *a, **k):
            raise RuntimeError("API down")
    SA.LLM = Broken()
    kp = w["c"].get(f"/classes/{w['cls']['id']}/study/points", headers=w["st"][0]).json()
    assert kp["condensed"] is False and "DNS translates names into addresses." in [p["text"] for p in kp["points"]]


def test_one_student_class_with_only_a_photo(w, db):
    """22 Oct: a class of ONE student who only uploaded a photo gets class notes automatically, and key points,
    flashcards and a summary from that photo's text alone (no count labels: there's nobody to compare with)."""
    from notesynth.services import uploads as UP
    import io
    from PIL import Image
    c, lec, signup = w["c"], w["lec"], w["signup"]
    cls = c.post("/classes", json={"code": "SOLO", "name": "Solo class", "weeks": 2}, headers=lec).json()
    me = signup("solo@mail.apu.edu.my")
    c.post("/classes/join", json={"join_code": cls["join_code"]}, headers=me)
    for p in c.get(f"/classes/{cls['id']}/members", headers=lec).json()["pending"]:
        c.post(f"/classes/{cls['id']}/members/{p['user_id']}/decide", json={"approve": True}, headers=lec)

    class FakeOCR:
        def read(self, data):
            return "Subnetting splits a network into smaller networks.\nA /26 network has 64 addresses."
    old, UP.OCR = UP.OCR, FakeOCR()
    try:
        buf = io.BytesIO(); Image.new("RGB", (60, 40), "white").save(buf, "PNG")
        wk = cls["weeks"][0]["id"]
        r = c.post(f"/weeks/{wk}/uploads", files={"file": ("page.png", buf.getvalue(), "image/png")}, headers=me)
        assert r.status_code == 200 and r.json()["status"] == "done"
    finally:
        UP.OCR = old
    v = c.get(f"/weeks/{wk}/synthesis", headers=me).json()                 # opening the week builds it by itself
    texts = [p["text"] for s in v["sections"] for p in s["points"]]
    assert "A /26 network has 64 addresses." in texts
    kp = c.get(f"/classes/{cls['id']}/study/points", headers=me).json()
    assert [p["text"] for p in kp["points"]] == ["Subnetting splits a network into smaller networks.",
                                                 "A /26 network has 64 addresses."]
    assert not any(p["show_count"] for p in kp["points"])                  # one writer: no "1 student" labels
    fc = c.post(f"/classes/{cls['id']}/study/cards", headers=me).json()
    assert fc["cards"] and not any(x["show_count"] for x in fc["cards"])
    sm = c.post(f"/classes/{cls['id']}/study/summary", headers=me).json()
    assert "64 addresses" in " ".join(x["text"] for x in sm["weeks"])


def test_flashcards_and_summary_are_checked_and_cached(w):
    c, cid, s0 = w["c"], w["cls"]["id"], w["st"][0]
    fc = c.post(f"/classes/{cid}/study/cards", headers=s0).json()
    answers = [x["a"] for x in fc["cards"]]
    assert answers and "Routers are made of cheese." not in answers and fc["dropped"] == 1
    sm = c.post(f"/classes/{cid}/study/summary", headers=s0).json()
    text = " ".join(x["text"] for x in sm["weeks"])
    assert "handshake" in text and "moon" not in text.lower()
    calls = len(SA.LLM.usage_log)
    c.post(f"/classes/{cid}/study/cards", headers=w["st"][1])           # same points -> cached, no new calls
    assert len(SA.LLM.usage_log) == calls


# ------------------------------------------------------------------ home cards
def test_student_and_lecturer_cards(w):
    c = w["c"]
    card = c.get("/me/home", headers=w["st"][0]).json()[0]
    assert card["weeks_so_far"] == 1 and card["taking_part"] == 100 and card["your_notes"] == 1
    lc = c.get("/teach/classes", headers=w["lec"]).json()[0]
    assert lc["students"] == 3 and lc["taking_part"] == 100 and lc["waiting_questions"] == 0
    raw = json.dumps(lc)
    assert "s0@" not in raw and "handshake" not in raw
    assert c.get("/teach/classes", headers=w["st"][0]).status_code == 403


# ------------------------------------------------------------------ admin queues
def test_unknown_domain_goes_to_review_and_is_cleared_when_added(w, db):
    c = w["c"]
    for _ in range(2):
        assert post_signup(c, {"email": "x@siswa.lakeside-college.my", "name": "X", "password": "password123"}).status_code == 403
    w["signup"]("admin@apu.edu.my")
    db.query(User).filter(User.email == "admin@apu.edu.my").update({"role": "admin"}); db.commit()
    adm = {"Authorization": c.post("/auth/login", json={"email": "admin@apu.edu.my", "password": "password123"}).json()["token"]}
    adm = {"Authorization": f"Bearer {adm['Authorization']}"}
    q = c.get("/admin/domain-requests", headers=adm).json()
    assert q == [{**q[0], "domain": "siswa.lakeside-college.my", "attempts": 2}]      # not in the world list either
    c.post("/admin/universities", json={"name": "Lakeside College", "email_domain": "lakeside-college.my"}, headers=adm)
    assert c.get("/admin/domain-requests", headers=adm).json() == []
    assert c.get("/admin/domain-requests", headers=w["lec"]).status_code == 403


def test_lecturer_request_details_and_approval_chain(w, db):
    c = w["c"]
    w["signup"]("new@apu.edu.my", "lecturer", department="School of Computing",
                profile_url="apu.edu.my/staff/new", teaches="CT087")
    v = c.get("/lecturer-requests", headers=w["lec"]).json()
    r = v["pending"][0]
    assert (r["department"], r["profile_url"], r["teaches"]) == ("School of Computing", "apu.edu.my/staff/new", "CT087")
    assert r["colleagues_can_approve"] == 1
    c.post(f"/lecturer-requests/{r['id']}", json={"approve": True}, headers=w["lec"])
    a = c.get("/lecturer-requests", headers=w["lec"]).json()["approved"][0]
    assert a["decided_by"] == "lec" and a["decided_at"]

"""Uploads (photo / PDF / Word), classwork and anonymous questions - through the API."""
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from notesynth.api import main as API
from notesynth.db import Institution, User
from notesynth.services import questions as Q, synthesis as S, uploads as UP
from signup_helper import post_signup


class FakeOCR:
    def read(self, data):
        return "Handwritten: TCP uses a three-way handshake."


class FakeRewordLLM:
    def json_obj(self, prompt, **k):
        return {"question": "Could you explain why the three-way handshake is needed?"}


@pytest.fixture
def world(db, tmp_path, monkeypatch):
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    API.RUN_BUILD = S.build
    monkeypatch.setattr(UP, "UPLOAD_DIR", tmp_path / "uploads")
    UP.OCR, Q.LLM = FakeOCR(), FakeRewordLLM()
    c = TestClient(API.app)

    def signup(email, role="student"):
        r = post_signup(c, {"email": email, "name": email.split("@")[0], "password": "password123", "role": role})
        return {"Authorization": f"Bearer {r.json()['token']}"}
    lec = signup("lec@apu.edu.my", "lecturer")
    db.query(User).filter(User.email == "lec@apu.edu.my").update({"lecturer_status": "approved"}); db.commit()
    cls = c.post("/classes", json={"code": "C1", "name": "Networks", "weeks": 3}, headers=lec).json()
    a, b = signup("a@mail.apu.edu.my"), signup("b@mail.apu.edu.my")
    for h in (a, b):
        c.post("/classes/join", json={"join_code": cls["join_code"]}, headers=h)
    for p in c.get(f"/classes/{cls['id']}/members", headers=lec).json()["pending"]:
        c.post(f"/classes/{cls['id']}/members/{p['user_id']}/decide", json={"approve": True}, headers=lec)
    yield {"c": c, "lec": lec, "a": a, "b": b, "cls": cls, "wk": cls["weeks"][0]["id"]}
    UP.OCR, Q.LLM = None, None


def png_bytes():
    from PIL import Image
    buf = io.BytesIO(); Image.new("RGB", (40, 30), "white").save(buf, "PNG"); return buf.getvalue()


def docx_bytes():
    doc = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
           '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Transport layer</w:t></w:r></w:p>'
           '<w:p><w:r><w:t>UDP is connectionless.</w:t></w:r></w:p>'
           '<w:p><w:pPr><w:numPr/></w:pPr><w:r><w:t>DNS uses UDP port 53</w:t></w:r></w:p></w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", doc)
    return buf.getvalue()


def pdf_bytes(text=True):
    import pymupdf
    d = pymupdf.open(); pg = d.new_page()
    if text:
        pg.insert_text((72, 72), "HTTPS is HTTP over TLS, which encrypts the traffic.")
    else:
        pg.insert_image(pymupdf.Rect(72, 72, 200, 160), stream=png_bytes())
    return d.tobytes()


# ---------------------------------------------------------------- uploads
def test_photo_is_read_and_text_is_editable(world):
    c, a, b, wk = world["c"], world["a"], world["b"], world["wk"]
    r = c.post(f"/weeks/{wk}/uploads", files={"file": ("page1.jpg", png_bytes(), "image/jpeg")}, headers=a)
    assert r.status_code == 200, r.text
    up = r.json()
    assert up["kind"] == "image" and "three-way handshake" in up["text"] and up["status"] == "done"
    assert c.get(f"/uploads/{up['id']}/file", headers=a).content[:4] == b"\x89PNG"
    assert c.get(f"/uploads/{up['id']}/file", headers=b).status_code == 404       # nobody else
    assert c.get(f"/uploads/{up['id']}/file", headers=world["lec"]).status_code == 404
    fixed = c.patch(f"/uploads/{up['id']}", json={"text": "TCP uses a three-way handshake (SYN, SYN-ACK, ACK)."}, headers=a)
    assert "SYN-ACK" in fixed.json()["text"]
    assert len(c.get(f"/weeks/{wk}/uploads", headers=a).json()) == 1


def test_pdf_and_word_text_go_into_the_page(world):
    c, a, wk = world["c"], world["a"], world["wk"]
    c.put(f"/weeks/{wk}/note", json={"text": "My own line."}, headers=a)
    assert c.post(f"/weeks/{wk}/uploads", files={"file": ("lecture.pdf", pdf_bytes(), "application/pdf")}, headers=a).status_code == 200
    assert c.post(f"/weeks/{wk}/uploads", files={"file": ("summary.docx", docx_bytes(), "application/octet-stream")}, headers=a).status_code == 200
    text = c.get(f"/weeks/{wk}/note", headers=a).json()["text"]
    assert text.startswith("My own line.") and "*(from lecture.pdf)*" in text and "HTTPS is HTTP over TLS" in text
    assert "*(from summary.docx)*" in text and "## Transport layer" in text and "- DNS uses UDP port 53" in text


def test_scanned_pdf_is_read_with_ocr(world):
    c, a, wk = world["c"], world["a"], world["wk"]
    r = c.post(f"/weeks/{wk}/uploads", files={"file": ("scan.pdf", pdf_bytes(text=False), "application/pdf")}, headers=a)
    assert "three-way handshake" in r.json()["text"]


def test_bad_files_are_refused(world):
    c, a, wk = world["c"], world["a"], world["wk"]
    assert c.post(f"/weeks/{wk}/uploads", files={"file": ("virus.exe", b"MZ", "application/octet-stream")}, headers=a).status_code == 400
    r = c.post(f"/weeks/{wk}/uploads", files={"file": ("fake.png", b"not an image", "image/png")}, headers=a)
    assert r.json()["status"] == "failed"                                   # kept, marked as unreadable
    assert c.post(f"/weeks/{wk}/uploads", files={"file": ("x.png", png_bytes(), "image/png")}, headers=world["lec"]).status_code == 403


def test_photo_text_and_formatted_notes_reach_the_class_notes(world, db):
    c, a, b, wk = world["c"], world["a"], world["b"], world["wk"]
    c.put(f"/weeks/{wk}/note", json={"text": "# Week 1\n**UDP** is *connectionless*."}, headers=b)
    up = c.post(f"/weeks/{wk}/uploads", files={"file": ("p.jpg", png_bytes(), "image/jpeg")}, headers=a).json()
    from notesynth.db import Class, Week
    w = db.get(Week, wk); cls = db.get(Class, w.class_id)
    units, _ = S.gather_units(db, w, cls, lambda t: [t.strip()] if t.strip() else [])
    texts = [u["text"] for u in units.values()]
    assert "UDP is connectionless." in texts and "Week 1" in texts            # formatting stripped
    assert any("three-way handshake" in t for t in texts)                      # photo text included
    c.patch(f"/uploads/{up['id']}", json={"shared": False}, headers=a)
    units, _ = S.gather_units(db, w, cls, lambda t: [t.strip()] if t.strip() else [])
    assert not any("three-way handshake" in u["text"] for u in units.values())  # unticked: kept private


# ---------------------------------------------------------------- classwork
def test_classwork_post_view_new_badge(world):
    c, lec, a, cls, wk = world["c"], world["lec"], world["a"], world["cls"], world["wk"]
    assert c.put(f"/weeks/{wk}/instructions", json={"text": "Read chapter 3 before Thursday."}, headers=lec).status_code == 200
    t = c.post(f"/classes/{cls['id']}/tasks", json={"week_id": wk, "kind": "assignment", "title": "Subnetting worksheet",
                                                     "details": "Questions 1-6", "due_on": "2026-10-30"}, headers=lec)
    assert t.status_code == 200 and t.json()["kind_label"] == "Assignment"
    v = c.get(f"/classes/{cls['id']}/tasks", headers=a).json()
    assert v["new"] == 1 and v["weeks"][0]["instructions"].startswith("Read chapter 3")
    c.post(f"/classes/{cls['id']}/tasks/seen", headers=a)
    assert c.get(f"/classes/{cls['id']}/tasks", headers=a).json()["new"] == 0
    assert c.post(f"/classes/{cls['id']}/tasks", json={"week_id": wk, "kind": "question", "title": "x"}, headers=a).status_code == 403
    assert c.post(f"/classes/{cls['id']}/tasks", json={"week_id": wk, "kind": "essay", "title": "x"}, headers=lec).status_code == 400
    assert c.post(f"/classes/{cls['id']}/tasks", json={"week_id": wk, "kind": "question", "title": "x", "due_on": "soon"},
                  headers=lec).status_code == 400
    assert c.delete(f"/tasks/{t.json()['id']}", headers=lec).status_code == 200


# ---------------------------------------------------------------- anonymous questions
def test_question_is_reworded_and_lecturer_never_sees_who(world, db):
    c, lec, a, b, cls = world["c"], world["lec"], world["a"], world["b"], world["cls"]
    pv = c.post(f"/classes/{cls['id']}/questions/preview", json={"text": "yo prof why 3 way handshake lah 😅"}, headers=a).json()
    assert pv["reworded"].startswith("Could you explain")
    q = c.post(f"/classes/{cls['id']}/questions", json={"text": pv["original"], "reword": True, "shown_text": pv["reworded"]},
               headers=a).json()
    inbox = c.get(f"/classes/{cls['id']}/questions", headers=lec).json()
    dump = json.dumps(inbox)
    assert inbox["open"][0]["question"].startswith("Could you explain")
    assert "lah" not in dump and "a@mail" not in dump and "asker" not in dump and '"a"' not in dump
    mine = c.get(f"/classes/{cls['id']}/questions", headers=a).json()["mine"][0]
    assert mine["original"].startswith("yo prof") and mine["status"] == "waiting"


def test_private_and_whole_class_answers(world):
    c, lec, a, b, cls = world["c"], world["lec"], world["a"], world["b"], world["cls"]
    q1 = c.post(f"/classes/{cls['id']}/questions", json={"text": "Q one", "reword": False}, headers=a).json()
    q2 = c.post(f"/classes/{cls['id']}/questions", json={"text": "Q two", "reword": False}, headers=a).json()
    c.post(f"/questions/{q1['id']}/reply", json={"text": "Just for you", "scope": "private"}, headers=lec)
    c.post(f"/questions/{q2['id']}/reply", json={"text": "For everyone", "scope": "class"}, headers=lec)
    va, vb = c.get(f"/classes/{cls['id']}/questions", headers=a).json(), c.get(f"/classes/{cls['id']}/questions", headers=b).json()
    assert {r["text"] for m in va["mine"] for r in m["replies"]} == {"Just for you", "For everyone"}
    assert vb["mine"] == [] and [x["answers"][0]["text"] for x in vb["class_answers"]] == ["For everyone"]
    assert "Just for you" not in json.dumps(vb)
    assert c.post(f"/questions/{q1['id']}/reply", json={"text": "x", "scope": "private"}, headers=b).status_code == 403


def test_reports_hide_and_then_pause(world):
    c, lec, a, cls = world["c"], world["lec"], world["a"], world["cls"]
    for i in range(Q.REPORT_LIMIT):
        q = c.post(f"/classes/{cls['id']}/questions", json={"text": f"rude {i}", "reword": False}, headers=a).json()
        c.post(f"/questions/{q['id']}/report", headers=lec)
    assert c.get(f"/classes/{cls['id']}/questions", headers=lec).json()["open"] == []
    r = c.post(f"/classes/{cls['id']}/questions", json={"text": "again", "reword": False}, headers=a)
    assert r.status_code == 403 and "paused" in r.json()["detail"]
    assert c.get(f"/classes/{cls['id']}/questions", headers=a).json()["paused"] is True


def test_class_rep_cannot_read_the_inbox(world):
    c, lec, a, b, cls = world["c"], world["lec"], world["a"], world["b"], world["cls"]
    uid = [m for m in c.get(f"/classes/{cls['id']}/members", headers=lec).json()["active"] if m["email"].startswith("b@")][0]["user_id"]
    c.post(f"/classes/{cls['id']}/rep", json={"user_id": uid}, headers=lec)
    c.post(f"/classes/{cls['id']}/questions", json={"text": "secret", "reword": False}, headers=a)
    v = c.get(f"/classes/{cls['id']}/questions", headers=b).json()
    assert "open" not in v and "secret" not in json.dumps(v)                   # the rep gets the student view

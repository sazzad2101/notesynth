"""11 Nov: the Download Centre - one file in PDF, Word or Markdown; students get their own notes (private parts
marked), the class notes, Live Q&A and Ask; lecturers get a class report with figures only, never students' notes."""
import io
import zipfile

import pymupdf
import docx

from notesynth.db import User
from test_screens import w  # noqa: F401  (the shared class fixture)


def pdf_text(data):
    return " ".join(p.get_text() for p in pymupdf.open("pdf", data)).replace("\n", " ")


def word_text(data):
    return " ".join(p.text for p in docx.Document(io.BytesIO(data)).paragraphs)


def body(cid, fmt="pdf", parts=("mine", "class", "live", "ask"), weeks=None):
    return {"class_ids": [cid], "parts": list(parts), "weeks": weeks, "format": fmt}


def test_student_options_and_one_file_in_three_formats(w, db):
    c, cid, s0 = w["c"], w["cls"]["id"], w["st"][0]
    o = c.get("/downloads/options", headers=s0).json()
    assert o["role"] == "student" and o["classes"][0]["id"] == cid and o["classes"][0]["weeks"][0]["label"].startswith("Week 1")
    assert set(o["formats"]) == {"pdf", "docx", "md"} and o["parts"] == ["mine", "class", "live", "ask"]
    # a live session about week 1 with a typed answer, and an Ask answer for the whole class
    lec = w["lec"]
    c.post(f"/classes/{cid}/live/start", json={"week_id": w["w1"]}, headers=lec)
    q = c.post(f"/classes/{cid}/live/questions", json={"text": "Why three messages?"}, headers=w["st"][1]).json()
    c.put(f"/live/questions/{q['id']}/answer", json={"text": "Both sides must know both directions work.",
                                                    "important": True}, headers=lec)
    c.post(f"/classes/{cid}/live/end", headers=lec)
    aq = c.post(f"/classes/{cid}/questions", json={"text": "Is DNS on port 53?", "reword": False}, headers=s0).json()
    c.post(f"/questions/{aq['id']}/reply", json={"text": "Yes, port 53.", "scope": "class"}, headers=lec)

    r = c.post("/downloads/notes", json=body(cid, "pdf"), headers=s0)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert "attachment" in r.headers["content-disposition"] and ".pdf" in r.headers["content-disposition"]
    t = pdf_text(r.content)
    assert "three-way handshake" in t                                  # my notes and the class notes
    assert "[private]" in t and "My secret thought about routers" in t  # MY private line, marked
    assert "Both sides must know both directions work." in t           # Live Q&A typed answer
    assert "Lecturer's answer (important)" in t                         # marked important by the lecturer
    assert "Yes, port 53." in t and "Lecturer's answer: Yes, port 53." in t   # an ordinary answer: no star
    assert "Yes, port 53." in t                                        # Ask
    w_ = c.post("/downloads/notes", json=body(cid, "docx"), headers=s0)
    assert w_.status_code == 200 and "My secret thought" in word_text(w_.content)
    m = c.post("/downloads/notes", json=body(cid, "md", parts=("mine", "class")), headers=s0)
    md = m.content.decode() if not m.content.startswith(b"PK") else \
        zipfile.ZipFile(io.BytesIO(m.content)).read([n for n in zipfile.ZipFile(io.BytesIO(m.content)).namelist()
                                                      if n.endswith(".md")][0]).decode()
    assert "# My NoteSynth notes" in md and "## Week 1" in md and "Both sides" not in md   # live not ticked


def test_never_someone_elses_private_text_or_names(w, db):
    c, cid, s1 = w["c"], w["cls"]["id"], w["st"][1]
    t = pdf_text(c.post("/downloads/notes", json=body(cid), headers=s1).content)
    assert "My secret thought" not in t                                # s0's "Don't share" line
    for u in db.query(User).all():
        if u.email != "s1@mail.apu.edu.my":
            assert u.email not in t
    # only my weeks: week 2 only -> nothing of week 1
    t2 = pdf_text(c.post("/downloads/notes", json=body(cid, weeks=[2]), headers=s1).content)
    assert "Week 2" in t2 and "DNS translates" not in t2


def test_who_may_download_what(w):
    c, cid, lec, s0 = w["c"], w["cls"]["id"], w["lec"], w["st"][0]
    out = w["signup"]("outsider@mail.apu.edu.my")
    assert c.post("/downloads/notes", json=body(cid), headers=out).status_code == 404
    assert c.post("/downloads/notes", json=body(cid), headers=lec).status_code == 403   # lecturers: the report
    assert c.post("/downloads/notes", json=body(cid, fmt="exe"), headers=s0).status_code == 400
    assert c.post("/downloads/notes", json=body(cid, parts=()), headers=s0).status_code == 400
    rb = {"class_id": cid, "parts": ["participation"], "format": "pdf"}
    assert c.post("/downloads/report", json=rb, headers=s0).status_code == 403
    assert c.get(f"/downloads/report/{cid}/csv", headers=s0).status_code == 403
    other = w["signup"]("lec2@apu.edu.my", "lecturer")
    assert c.post("/downloads/report", json=rb, headers=other).status_code == 403


def test_lecturer_report_and_numbers_have_no_student_data(w, db):
    c, cid, lec = w["c"], w["cls"]["id"], w["lec"]
    o = c.get("/downloads/options", headers=lec).json()
    assert o["role"] == "lecturer" and o["classes"][0]["id"] == cid and "live" in o["parts"]
    rb = {"class_id": cid, "parts": o["parts"], "format": "pdf"}
    r = c.post("/downloads/report", json=rb, headers=lec)
    assert r.status_code == 200
    t = pdf_text(r.content)
    assert "Taking part" in t and "QoL" in t and "Live sessions" in t
    assert "My secret thought" not in t and "routers" not in t           # never a student's own notes
    for u in db.query(User).all():
        if u.role == "student":
            assert u.email not in t
    for fmt in ("docx", "md"):
        assert c.post("/downloads/report", json={**rb, "format": fmt}, headers=lec).status_code == 200
    csvr = c.get(f"/downloads/report/{cid}/csv", headers=lec)
    lines = csvr.content.decode("utf-8-sig").strip().splitlines()
    assert lines[0].startswith("Week,Title,Students who wrote notes") and len(lines) == 1 + 3

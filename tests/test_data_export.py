"""Download my data (10 Nov 2026): the app only shows the status; the ZIP is downloaded only through the link emailed
to the account (7 days, 3 downloads). Opening the link doesn't count - the Download button does."""
import io
import re
import zipfile
from datetime import timedelta
from pathlib import Path

import pytest

from notesynth.db import DataExport, User
from notesynth.services import accountdeletion as AD, dataexport as DE, figures as FIG, mailer
from test_build2 import world  # noqa: F401


@pytest.fixture(autouse=True)
def _setup(tmp_path, monkeypatch):
    monkeypatch.setattr(DE, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(DE, "IN_BACKGROUND", False)
    monkeypatch.setattr(AD, "UPLOAD_DIR", tmp_path / "uploads")
    mailer.SENT.clear()


def link_for(email):
    body = [t for to, s, t in mailer.SENT if to == email and s == "Your NoteSynth data is ready to download"][-1]
    return re.search(r"/export/([A-Za-z0-9_\-]+)", body).group(1)


def _png():
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (500, 400), "white"); d = ImageDraw.Draw(im); d.rectangle([100, 100, 400, 300], outline="black", width=5)
    buf = io.BytesIO(); im.save(buf, "PNG"); return buf.getvalue()


class _Finder:
    def find(self, data, subject=""):
        return [{"box": [150, 200, 850, 800], "keep": True, "caption": "Handshake diagram", "labels": ["SYN"]}]


def test_the_zip_only_comes_by_email_link(world, db, monkeypatch):
    c, a, b, wk, cid = world["c"], world["a"], world["b"], world["wk"], world["cls"]["id"]
    monkeypatch.setattr(FIG, "DETECTOR", _Finder())
    up = c.post(f"/weeks/{wk}/uploads", files={"file": ("p.png", _png(), "image/png")}, headers=a).json()
    text = f"# Week 1\nTCP uses a three-way handshake.\nMy secret reminder\n[[photo:{up['id']}]]"
    start = text.index("My secret")
    c.put(f"/weeks/{wk}/note", json={"text": text, "excluded": [[start, start + len("My secret reminder")]]}, headers=a)
    c.put(f"/weeks/{wk}/note", json={"text": "UDP is connectionless."}, headers=b)
    c.post(f"/weeks/{wk}/synthesis", headers=b)
    c.post("/me/personal-notes", json={"title": "Shopping", "body": "- milk"}, headers=a)
    c.post(f"/classes/{cid}/questions", json={"text": "Why three messages?", "reword": False}, headers=a)

    assert c.get("/me/data-export", headers=a).json()["status"] == "none"
    st = c.post("/me/data-export", headers=a).json()
    assert st["status"] == "sent" and st["downloads"] == 0                  # the app shows the status only
    assert not any(k in st for k in ("token", "link", "path"))
    tok = link_for("a@mail.apu.edu.my")
    page = c.get(f"/export/{tok}")
    assert page.status_code == 200 and "Download my data" in page.text and "3 downloads left" in page.text
    assert c.get(f"/export/{tok}").status_code == 200                       # opening it twice uses nothing
    r = c.post(f"/export/{tok}")
    assert r.headers["content-type"] == "application/zip" and "attachment" in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    assert "Open me.html" in names and "Account/profile.json" in names
    note = next(n for n in names if n.startswith("My notes/") and n.endswith(".md"))
    md = z.read(note).decode()
    assert "three-way handshake" in md and "[private] My secret reminder [/private]" in md
    assert "![photo](../../Photos/" in md and any(n.startswith("Photos/") for n in names)
    assert any(n.startswith("Personal notes/Shopping") for n in names)
    assert any(n.startswith("My questions/") for n in names)
    cn = [n for n in names if n.startswith("Class notes/") and n.endswith(".md")]
    assert cn and "UDP is connectionless" in z.read(cn[0]).decode()          # the class notes, as they see them
    assert any("/drawings/" in n for n in names)
    html = z.read("Open me.html").decode()
    assert "<img src=\"Photos/" in html and "My secret reminder" in html
    assert c.get("/me/data-export", headers=a).json()["downloads"] == 1


def test_three_downloads_then_the_link_is_dead(world, db):
    c, a = world["c"], world["a"]
    c.post("/me/data-export", headers=a)
    tok = link_for("a@mail.apu.edu.my")
    for _ in range(3):
        assert c.post(f"/export/{tok}").status_code == 200
    assert c.post(f"/export/{tok}").status_code == 410
    assert "doesn't work any more" in c.get(f"/export/{tok}").text
    e = db.query(DataExport).one()
    db.refresh(e)
    assert e.status == "expired" and e.path == ""                            # the ZIP is gone from the server
    assert c.get("/me/data-export", headers=a).json()["status"] == "expired"


def test_after_seven_days_the_link_stops(world, db):
    c, a = world["c"], world["a"]
    c.post("/me/data-export", headers=a)
    tok = link_for("a@mail.apu.edu.my")
    e = db.query(DataExport).one()
    path = e.path
    e.expires_at = e.expires_at - timedelta(days=8); db.commit()
    assert DE.cleanup(db) == 1 and not Path(path).exists()
    assert c.post(f"/export/{tok}").status_code == 410


def test_a_new_request_replaces_the_old_link_and_others_cant_use_mine(world, db):
    c, a, b = world["c"], world["a"], world["b"]
    c.post("/me/data-export", headers=a)
    old = link_for("a@mail.apu.edu.my")
    c.post("/me/data-export", headers=a)
    new = link_for("a@mail.apu.edu.my")
    assert old != new and c.post(f"/export/{old}").status_code == 410 and c.post(f"/export/{new}").status_code == 200
    assert c.get("/export/not-a-real-token").status_code == 404
    assert c.get("/me/data-export", headers=b).json()["status"] == "none"
    c.post("/me/data-export", headers=a)
    assert c.post("/me/data-export", headers=a).status_code == 400            # 3 a day


def test_the_email_has_the_link_and_where_it_was_asked_from(world, db, monkeypatch):
    from notesynth import config
    c, a = world["c"], world["a"]
    c.post("/me/data-export", headers={**a, "X-NS-Client-IP": "203.0.113.5"})
    to, subject, text = [m for m in mailer.SENT if m[1] == "Your NoteSynth data is ready to download"][-1]
    assert to == "a@mail.apu.edu.my" and f"{config.PUBLIC_API_URL}/export/" in text
    assert "3 downloads" in text and "203.0.113.5" in text


def test_deleting_the_account_deletes_its_copies(world, db):
    c, a = world["c"], world["a"]
    c.post("/me/data-export", headers=a)
    tok = link_for("a@mail.apu.edu.my")
    path = db.query(DataExport).one().path
    AD.erase(db, db.query(User).filter(User.email == "a@mail.apu.edu.my").one())
    assert not Path(path).exists() and c.get(f"/export/{tok}").status_code == 404


def test_a_lecturer_gets_their_teaching_material_not_students_notes(world, db):
    c, lec, a, wk, cid = world["c"], world["lec"], world["a"], world["wk"], world["cls"]["id"]
    c.put(f"/weeks/{wk}/note", json={"text": "Student secret note."}, headers=a)
    c.post(f"/classes/{cid}/tasks", json={"week_id": wk, "kind": "assignment", "title": "Read chapter 3",
                                          "details": "Pages 10-20", "due_on": None}, headers=lec)
    c.post("/me/data-export", headers=lec)
    z = zipfile.ZipFile(io.BytesIO(c.post(f"/export/{link_for('lec@apu.edu.my')}").content))
    names = z.namelist()
    teach = [n for n in names if n.startswith("Teaching/")]
    assert teach and "Read chapter 3" in z.read(teach[0]).decode()
    assert not any("Student secret note" in z.read(n).decode("utf-8", "ignore") for n in names if not n.endswith(".jpg"))

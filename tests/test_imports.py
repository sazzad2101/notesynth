"""4 Nov: handwriting mixed with typed text; long files sorted into weeks/topics; week- or topic-based classes."""
import io
import zipfile
from pathlib import Path

import pymupdf
import pytest

from notesynth.db import Note, Upload
from notesynth.services import imports as IM, qol, uploads as UP
from test_build2 import png_bytes, world  # noqa: F401  (a class with a lecturer and two students; fake reader)


class Reader:
    """Stand-in for the handwriting reader: says what it was asked to do."""
    def __init__(self):
        self.calls = []

    def read(self, data, prompt=None, allow_empty=False):
        self.calls.append("read")
        return "HANDWRITING"

    def read_page(self, data, typed="", only_handwriting=False):
        self.calls.append(("page", bool(typed), only_handwriting))
        return "ONLY INK" if only_handwriting else f"{typed} + INK"


def ink(page, strokes=40):
    for i in range(strokes):                      # tablet handwriting is stored as many small drawn strokes
        page.draw_line((80 + i * 3, 400), (90 + i * 3, 420 + (i % 5)))


def pdf(pages):
    """pages: list of (typed text or "", strokes, picture?)"""
    d = pymupdf.open()
    for text, strokes, pic in pages:
        p = d.new_page()
        if text:
            p.insert_text((72, 72), text)
        if strokes:
            ink(p, strokes)
        if pic:
            p.insert_image(pymupdf.Rect(72, 100, 500, 600), stream=png_bytes())
    return d.tobytes()


TYPED = "Transport layer: TCP and UDP carry data between applications."


# ------------------------------------------------------------------ 1. mixed pages
def test_every_kind_of_page_is_recognised():
    d = pymupdf.open(stream=pdf([(TYPED, 0, False), ("", 40, False), (TYPED, 40, False), ("", 0, False),
                                 ("", 0, True), (TYPED, 3, False)]), filetype="pdf")
    assert [UP.page_kind(p) for p in d] == ["typed", "handwriting", "mixed", "typed", "handwriting", "typed"]


def test_handwriting_on_typed_pages_is_read_with_the_typed_text():
    r = Reader()
    text, n = UP.pdf_text(pdf([(TYPED, 0, False), (TYPED, 40, False), ("", 40, False)]), read_image=r)
    assert n == 2 and sorted(map(str, r.calls)) == sorted(map(str, ["read", ("page", True, False)]))
    assert TYPED in text and f"{TYPED} + INK" in text and "HANDWRITING" in text


def test_slides_option_keeps_only_what_the_student_wrote():
    r = Reader()
    text, _ = UP.pdf_text(pdf([(TYPED, 0, False), (TYPED, 40, False)]), read_image=r, only_mine=True)
    assert text == "ONLY INK"                     # the printed-only slide gives nothing; the written-on one only ink


def _docx(paragraphs_xml, with_image=True):
    rels = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId5" Type="image" Target="media/image1.png"/></Relationships>')
    doc = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
           'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
           'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:body>'
           + paragraphs_xml + '</w:body></w:document>')
    from PIL import Image
    big = io.BytesIO(); Image.new("RGB", (800, 600), "white").save(big, "PNG")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", doc)
        z.writestr("word/_rels/document.xml.rels", rels)
        if with_image:
            z.writestr("word/media/image1.png", big.getvalue())
    return buf.getvalue()


P = '<w:p><w:r><w:t>{}</w:t></w:r></w:p>'
BREAK = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'
PIC = '<w:p><w:r><w:drawing><a:blip r:embed="rId5"/></w:drawing></w:r></w:p>'


def test_word_pictures_are_read_in_place_and_pages_follow_page_breaks():
    data = _docx(P.format("Lecture 1 intro") + PIC + P.format("after the picture") + BREAK + P.format("Lecture 2"))
    pages = UP.docx_pages(data)
    assert len(pages) == 2
    text = UP.docx_text(data, read_image=lambda b: "HANDWRITTEN PICTURE")
    assert text.index("Lecture 1 intro") < text.index("HANDWRITTEN PICTURE") < text.index("after the picture")


# ------------------------------------------------------------------ 3. long files: sort into weeks
def long_pdf():
    pages = [("Lecture 1: Network models", 0, False)] + [("", 40, False)] * 5 \
        + [("Lecture 2: The transport layer", 0, False)] + [(TYPED, 40, False)] * 5
    return pdf(pages)


@pytest.fixture
def sorter(world, monkeypatch, tmp_path):
    monkeypatch.setattr(IM, "UPLOAD_DIR", tmp_path / "uploads")
    monkeypatch.setattr(IM, "RUN", IM.run)            # read straight away, not in the background
    UP.OCR = Reader()
    return world


def test_long_pdf_is_sorted_into_weeks_then_read(sorter, db):
    c, a, cls = sorter["c"], sorter["a"], sorter["cls"]
    w1, w2 = cls["weeks"][0]["id"], cls["weeks"][1]["id"]
    c.put(f"/weeks/{w2}/note", json={"text": "My own week 2 line."}, headers=a)
    r = c.post(f"/weeks/{w1}/uploads", files={"file": ("networks.pdf", long_pdf(), "application/pdf")}, headers=a).json()
    assert r["needs_sort"] and r["import"]["pages"] == 12
    iid = r["import"]["id"]
    v = c.get(f"/imports/{iid}", headers=a).json()
    assert [(s["from"], s["to"], s["n"]) for s in v["suggestions"]] == [(1, 6, 1), (7, 12, 2)]   # from "Lecture N"
    assert next(w for w in v["weeks"] if w["id"] == w2)["has_notes"]                               # warn before adding
    assert c.get(f"/imports/{iid}/pages/3", headers=a).headers["content-type"] == "image/png"
    assert c.get(f"/imports/{iid}", headers=sorter["b"]).status_code == 404                       # someone else's file
    bad = [{"from": 1, "to": 6, "week_id": w1}, {"from": 6, "to": 8, "week_id": w2}]
    assert c.post(f"/imports/{iid}/read", json={"ranges": bad}, headers=a).status_code == 400   # page 6 twice
    ranges = [{"from": 2, "to": 6, "week_id": w1}, {"from": 7, "to": 12, "week_id": w2}]       # page 1 skipped
    done = c.post(f"/imports/{iid}/read", json={"ranges": ranges}, headers=a).json()
    v = c.get(f"/imports/{iid}", headers=a).json()
    assert v["status"] == "done" and v["done"] == v["total"] == 11, (done, v)
    ups = db.query(Upload).filter(Upload.filename.like("networks.pdf%")).all()
    assert sorted(u.filename for u in ups) == ["networks.pdf · pages 2–6", "networks.pdf · pages 7–12"]
    db.expire_all()
    n1 = c.get(f"/weeks/{w1}/note", headers=a).json()["text"]
    n2 = c.get(f"/weeks/{w2}/note", headers=a).json()["text"]
    assert "*(from networks.pdf · pages 2–6)*" in n1 and "HANDWRITING" in n1 and "Network models" not in n1
    assert n2.startswith("My own week 2 line.") and "*(from networks.pdf · pages 7–12)*" in n2 and "+ INK" in n2
    # removing week 2's piece takes its text off week 2's page; week 1 keeps its piece and the file stays
    u2 = next(u for u in ups if u.filename.endswith("7–12"))
    path = Path(u2.path)
    assert c.delete(f"/uploads/{u2.id}", headers=a).status_code == 200
    db.expire_all()
    assert c.get(f"/weeks/{w2}/note", headers=a).json()["text"].strip() == "My own week 2 line."
    assert path.exists()


def test_reading_limit_and_cancel(sorter, db, monkeypatch):
    c, a, cls = sorter["c"], sorter["a"], sorter["cls"]
    w1 = cls["weeks"][0]["id"]
    iid = c.post(f"/weeks/{w1}/uploads", files={"file": ("n.pdf", long_pdf(), "application/pdf")}, headers=a).json()["import"]["id"]
    monkeypatch.setattr(IM, "MAX_READ", 5)
    r = c.post(f"/imports/{iid}/read", json={"ranges": [{"from": 1, "to": 12, "week_id": w1}]}, headers=a)
    assert r.status_code == 400 and "up to 5 pages" in r.text
    assert c.get(f"/classes/{cls['id']}/imports", headers=a).json()[0]["status"] == "sorting"
    assert c.post(f"/imports/{iid}/cancel", headers=a).json()["status"] == "cancelled"
    assert c.get(f"/classes/{cls['id']}/imports", headers=a).json() == []


def test_short_files_go_straight_in(sorter):
    c, a, w1 = sorter["c"], sorter["a"], sorter["cls"]["weeks"][0]["id"]
    r = c.post(f"/weeks/{w1}/uploads", files={"file": ("s.pdf", pdf([(TYPED, 40, False)] * 3), "application/pdf")},
               headers=a).json()
    assert "needs_sort" not in r and "+ INK" in r["text"]
    r = c.post(f"/weeks/{w1}/uploads", data={"only_mine": "true"},
               files={"file": ("slides.pdf", pdf([(TYPED, 40, False), (TYPED, 0, False)]), "application/pdf")},
               headers=a).json()
    assert r["text"] == "ONLY INK"


def test_suggestions_only_use_markers_at_the_top_of_a_page():
    class W:
        def __init__(self, n):
            self.n, self.id = n, 100 + n
    weeks = [W(1), W(2), W(3)]
    texts = ["Week 1 overview", "x", "Lecture 3 - routing", "y " * 200 + "see week 2 again", "Topic 9 (no such)"]
    assert IM.suggest(texts, weeks) == [{"from": 1, "to": 2, "week_id": 101, "n": 1},
                                       {"from": 3, "to": 5, "week_id": 103, "n": 3}]


# ------------------------------------------------------------------ 2. weeks or topics
def test_class_can_be_organised_by_topic(world, db):
    c, lec, a, cls = world["c"], world["lec"], world["a"], world["cls"]
    t = c.post("/classes", json={"code": "T1", "name": "Law", "weeks": 4, "unit": "topic"}, headers=lec).json()
    assert c.get(f"/classes/{t['id']}", headers=lec).json()["unit"] == "topic"
    assert c.post("/classes", json={"code": "T2", "name": "X", "weeks": 2, "unit": "month"}, headers=lec).status_code == 400
    assert c.get(f"/classes/{cls['id']}", headers=a).json()["unit"] == "week"
    assert c.post(f"/classes/{cls['id']}/settings/unit", json={"unit": "topic"}, headers=a).status_code == 403
    assert c.post(f"/classes/{cls['id']}/settings/unit", json={"unit": "topic"}, headers=lec).status_code == 200
    assert c.get(f"/classes/{cls['id']}", headers=a).json()["unit"] == "topic"
    # topics aren't tied to dates: the QoL schedule doesn't open them by itself
    from datetime import datetime, timezone
    from notesynth.db import Class, Week
    k = db.get(Class, cls["id"]); db.refresh(k)
    k.qol_first_open = datetime(2026, 1, 1, tzinfo=timezone.utc); db.commit()
    assert qol.scheduled_open(k, db.query(Week).filter(Week.class_id == k.id).first()) is None

"""Figures in the class notes (9 Nov 2026): drawings in students' photos are found, cut out, and shown after the
point they belong to; doodles and tiny symbols are left out; the same drawing by several students is shown once;
the author can switch a drawing off; classmates can flag one; only the cut-out is ever shown to others."""
import io
import json
from pathlib import Path

import pytest

from notesynth.db import Figure, Note, SynthesisFigure, Upload, User
from notesynth.services import figures as FIG, notes as N, uploads as UP
from test_build2 import world  # noqa: F401


def page_png(w=600, h=400):
    """A 'photo of notes': a few text-like lines and a boxed drawing in the lower half."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), "white")
    d = ImageDraw.Draw(im)
    for y in (30, 55, 80):
        d.line([(30, y), (560, y)], fill="black", width=3)
    d.rectangle([150, 180, 450, 360], outline="black", width=4)
    d.line([(150, 180), (450, 360)], fill="black", width=3)
    d.ellipse([20, 330, 40, 350], outline="black", width=2)                # a small doodle
    buf = io.BytesIO(); im.save(buf, "PNG"); return buf.getvalue()


class Finder:
    """The figure finder stand-in: one real diagram (keep), one doodle (drop), one tiny symbol (drop)."""
    def __init__(self, caption="Diagram of the TCP three-way handshake", labels=("SYN", "SYN-ACK", "ACK")):
        self.caption, self.labels, self.calls = caption, list(labels), 0

    def find(self, image_bytes, subject=""):
        self.calls += 1
        return [{"box": [250, 450, 750, 900], "kind": "labelled diagram", "keep": True, "caption": self.caption,
                 "labels": self.labels},
                {"box": [30, 820, 70, 880], "kind": "doodle", "keep": False, "caption": "a doodle", "labels": []},
                {"box": [500, 50, 530, 80], "kind": "symbol", "keep": True, "caption": "a tiny symbol", "labels": []}]


@pytest.fixture
def finder(monkeypatch):
    f = Finder()
    monkeypatch.setattr(FIG, "DETECTOR", f)
    return f


def add_photo(c, wk, h, text=None):
    r = c.post(f"/weeks/{wk}/uploads", files={"file": ("page.png", page_png(), "image/png")}, headers=h).json()
    if text is not None:
        c.put(f"/weeks/{wk}/note", json={"text": text.replace("PHOTO", f"[[photo:{r['id']}]]")}, headers=h)
    return r["id"]


def view(c, wk, h):
    return c.get(f"/weeks/{wk}/synthesis", headers=h).json()


def figures_in(v):
    return [(p["text"], g) for s in v["sections"] for p in s["points"] for g in p["figures"]]


# ------------------------------------------------------------------ finding and cutting out
def test_only_real_figures_are_kept_and_cut_out(finder):
    found = FIG.detect(page_png(), "Networks")
    assert len(found) == 1                                          # the doodle and the tiny symbol are left out
    f = found[0]
    assert f["caption"] == "Diagram of the TCP three-way handshake" and f["labels"] == ["SYN", "SYN-ACK", "ACK"]
    b = f["box"]
    assert b[0] <= 0.25 and b[1] <= 0.45 and b[2] >= 0.75 and b[3] >= 0.9    # box + snap never shrinks the box
    from PIL import Image
    crop, wide = Image.open(io.BytesIO(f["jpeg"])), Image.open(io.BytesIO(f["wide"]))
    assert crop.size == (f["w"], f["h"]) and wide.size[0] > crop.size[0]      # "a little around it" is bigger


def test_boxes_in_thousandths_pixels_or_fractions():
    assert FIG.to_fractions([100, 200, 600, 900], 1000, 500) == [0.1, 0.2, 0.6, 0.9]
    assert FIG.to_fractions([0.1, 0.2, 0.6, 0.9], 1000, 500) == [0.1, 0.2, 0.6, 0.9]
    assert FIG.to_fractions([200, 100, 1200, 400], 2000, 1000) == [0.1, 0.1, 0.6, 0.4]
    assert FIG.to_fractions("nonsense", 10, 10) is None and FIG.to_fractions([5, 5, 6, 6], 1000, 1000) is None


def test_a_finder_failure_means_no_figures(monkeypatch):
    class Broken:
        def find(self, *a):
            raise RuntimeError("DeepSeek down")
    monkeypatch.setattr(FIG, "DETECTOR", Broken())
    assert FIG.detect(page_png()) == []
    monkeypatch.setattr(FIG, "ENABLED", False)
    monkeypatch.setattr(FIG, "DETECTOR", Finder())
    assert FIG.detect(page_png()) == []


def test_the_catcher_reads_and_finds_at_the_same_time(finder):
    class Reader:
        def read(self, data):
            return "words"
    c = FIG.Catcher(Reader(), "Networks")
    assert c.read(page_png()) == "words" and len(c.found) == 1
    assert not hasattr(c, "read_page")                             # only when the real reader has it

    class PageReader(Reader):
        def read_page(self, png, typed="", only_handwriting=False):
            return typed + " + ink"
    c2 = FIG.Catcher(PageReader())
    assert c2.read_page(page_png(), typed="typed") == "typed + ink" and len(c2.found) == 1


# ------------------------------------------------------------------ in the class notes
def test_a_photo_figure_appears_after_its_point(world, finder, db):
    c, a, b, wk = world["c"], world["a"], world["b"], world["wk"]
    pid = add_photo(c, wk, a, "UDP is connectionless and fast.\nPHOTO")
    up = db.get(Upload, pid)
    assert up.figures_checked and db.query(Figure).filter(Figure.upload_id == pid).count() == 1
    c.post(f"/weeks/{wk}/synthesis", headers=b)
    v = view(c, wk, b)
    figs = figures_in(v)
    assert len(figs) == 1
    point, g = figs[0]
    assert "three-way handshake" in point                         # next to the point from the same photo
    assert g["caption"] == "Diagram of the TCP three-way handshake" and g["drawn_by"] == 1 and not g["mine"]
    assert c.get(f"/figures/{g['id']}/image", headers=b).headers["content-type"] == "image/jpeg"
    assert c.get(f"/figures/{g['id']}/image?wide=1", headers=b).status_code == 200
    assert view(c, wk, a)["sections"][0]["points"]                 # the author sees it as theirs
    assert [x for _, x in figures_in(view(c, wk, a))][0]["mine"] is True


def test_lecturers_and_outsiders_never_get_the_picture(world, finder, db):
    c, a, b, wk = world["c"], world["a"], world["b"], world["wk"]
    add_photo(c, wk, a, "PHOTO")
    fid = db.query(Figure).one().id
    assert c.get(f"/figures/{fid}/image", headers=world["lec"]).status_code == 404
    from signup_helper import post_signup
    r = post_signup(c, {"email": "x@mail.apu.edu.my", "name": "x", "password": "password123"})
    assert c.get(f"/figures/{fid}/image", headers={"Authorization": f"Bearer {r.json()['token']}"}).status_code == 404
    assert c.get(f"/figures/{fid}/image").status_code == 401


def test_switching_a_drawing_off_works_at_once(world, finder, db):
    c, a, b, wk = world["c"], world["a"], world["b"], world["wk"]
    add_photo(c, wk, a, "PHOTO")
    c.post(f"/weeks/{wk}/synthesis", headers=b)
    fid = db.query(Figure).one().id
    assert c.patch(f"/figures/{fid}", json={"hidden": True}, headers=b).status_code == 404     # not b's drawing
    assert c.patch(f"/figures/{fid}", json={"hidden": True}, headers=a).json()["hidden"] is True
    assert figures_in(view(c, wk, b)) == []                       # gone for classmates, no rebuild needed
    assert c.get(f"/figures/{fid}/image", headers=b).status_code == 404
    mine = figures_in(view(c, wk, a))
    assert len(mine) == 1 and mine[0][1]["hidden"] is True        # the author still sees it, to switch it back
    c.patch(f"/figures/{fid}", json={"hidden": False}, headers=a)
    assert len(figures_in(view(c, wk, b))) == 1


def test_sharing_settings_are_respected(world, finder, db):
    c, a, b, wk = world["c"], world["a"], world["b"], world["wk"]
    pid = add_photo(c, wk, a, "PHOTO")
    c.post(f"/weeks/{wk}/synthesis", headers=b)
    assert len(figures_in(view(c, wk, b))) == 1
    assert c.get("/me/figure-sharing", headers=a).json() == {"share": True}
    assert c.put("/me/figure-sharing", json={"share": False}, headers=a).json() == {"share": False}
    assert figures_in(view(c, wk, b)) == []
    c.put("/me/figure-sharing", json={"share": True}, headers=a)
    c.patch(f"/uploads/{pid}", json={"shared": False}, headers=a)     # the photo itself isn't shared
    assert figures_in(view(c, wk, b)) == []
    c.patch(f"/uploads/{pid}", json={"shared": True}, headers=a)
    note = db.query(Note).filter(Note.week_id == wk).one()
    note.shared = False; db.commit()                                  # the whole page isn't shared
    assert figures_in(view(c, wk, b)) == []


def test_the_same_drawing_by_two_students_is_shown_once(world, finder, db):
    c, a, b, wk = world["c"], world["a"], world["b"], world["wk"]
    add_photo(c, wk, a, "PHOTO")
    add_photo(c, wk, b, "PHOTO")
    c.post(f"/weeks/{wk}/synthesis", headers=a)
    figs = figures_in(view(c, wk, a))
    assert len(figs) == 1
    g = figs[0][1]
    assert g["drawn_by"] == 2 and len(g["versions"]) == 2
    assert sorted(v["mine"] for v in g["versions"]) == [False, True]


def test_different_drawings_are_not_merged(world, monkeypatch, db):
    c, a, b, wk = world["c"], world["a"], world["b"], world["wk"]
    monkeypatch.setattr(FIG, "DETECTOR", Finder())
    add_photo(c, wk, a, "PHOTO")
    monkeypatch.setattr(FIG, "DETECTOR", Finder("Floor plan of a two-room house", ["kitchen", "bedroom"]))
    add_photo(c, wk, b, "PHOTO")
    c.post(f"/weeks/{wk}/synthesis", headers=a)
    figs = figures_in(view(c, wk, a)) + [(None, g) for g in view(c, wk, a)["other_figures"]]
    assert len(figs) == 2 and all(g["drawn_by"] == 1 for _, g in figs)


def test_a_flagged_drawing_goes_to_the_rep(world, finder, db):
    c, a, b, wk, lec, cid = world["c"], world["a"], world["b"], world["wk"], world["lec"], world["cls"]["id"]
    add_photo(c, wk, a, "PHOTO")
    c.post(f"/weeks/{wk}/synthesis", headers=b)
    fid = db.query(Figure).one().id
    assert c.post(f"/figures/{fid}/flag", json={"reason": "bad_crop"}, headers=a).status_code == 400   # own drawing
    assert c.post(f"/figures/{fid}/flag", json={"reason": "nonsense"}, headers=b).status_code == 400
    assert c.post(f"/figures/{fid}/flag", json={"reason": "bad_crop"}, headers=b).json()["flagged"] == 1
    assert c.post(f"/figures/{fid}/flag", json={"reason": "bad_crop"}, headers=b).json()["already"] == 1
    assert c.post(f"/figures/{fid}/flag", json={"reason": "bad_crop"}, headers=lec).status_code == 404  # not a member
    uid = c.get("/me", headers=b).json()["id"]
    c.post(f"/classes/{cid}/rep", json={"user_id": uid}, headers=lec)
    rows = c.get(f"/classes/{cid}/flags", headers=b).json()
    assert len(rows) == 1 and rows[0]["figure_id"] == fid and rows[0]["reasons"] == ["badly cut out"]
    assert rows[0]["text"] == "Diagram of the TCP three-way handshake"          # the caption, never who drew it
    r = c.post(f"/classes/{cid}/flags/{rows[0]['key']}", json={"remove": True}, headers=b).json()
    assert r["removed"] is True and r["rebuilding_week"] is None                  # no rebuild needed
    assert figures_in(view(c, wk, b)) == [] and db.get(Figure, fid).removed
    assert figures_in(view(c, wk, a)) == []                                       # removed: not even "hidden"


def test_removing_the_photo_removes_its_figures(world, finder, db):
    c, a, wk = world["c"], world["a"], world["wk"]
    pid = add_photo(c, wk, a, "PHOTO")
    f = db.query(Figure).one()
    paths = [f.path, f.wide_path]
    assert all(Path(p).exists() for p in paths)
    c.put(f"/weeks/{wk}/note", json={"text": "No photo now."}, headers=a)        # taken out of the page
    db.expire_all()
    assert db.get(Upload, pid) is None and db.query(Figure).count() == 0
    assert not any(Path(p).exists() for p in paths)


def test_deleting_the_page_removes_figures_and_their_places(world, finder, db):
    c, a, b, wk = world["c"], world["a"], world["b"], world["wk"]
    add_photo(c, wk, a, "Some words here.\nPHOTO")
    c.post(f"/weeks/{wk}/synthesis", headers=b)
    assert db.query(SynthesisFigure).count() == 1
    note = db.query(Note).filter(Note.week_id == wk).one()
    N.delete_note(db, db.get(User, note.author_id), note.id)
    assert db.query(Figure).count() == 0 and db.query(SynthesisFigure).count() == 0


def test_older_photos_are_checked_at_the_next_build(world, monkeypatch, db):
    c, a, b, wk = world["c"], world["a"], world["b"], world["wk"]
    add_photo(c, wk, a, "PHOTO")                     # the conftest stand-in finds nothing...
    up = db.query(Upload).one()
    up.figures_checked = False; db.commit()          # ...pretend it was added before figures existed
    f = Finder()
    monkeypatch.setattr(FIG, "DETECTOR", f)
    c.post(f"/weeks/{wk}/synthesis", headers=b)
    db.expire_all()
    assert f.calls == 1 and db.get(Upload, up.id).figures_checked
    assert len(figures_in(view(c, wk, b))) == 1


def test_figures_in_a_scanned_pdf_page(world, finder, db):
    import pymupdf
    c, a, wk = world["c"], world["a"], world["wk"]
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_image(page.rect, stream=page_png())                  # a scan: a picture, no typed text
    r = c.post(f"/weeks/{wk}/uploads", files={"file": ("scan.pdf", doc.tobytes(), "application/pdf")}, headers=a).json()
    assert r["status"] == "done"
    figs = db.query(Figure).filter(Figure.upload_id == r["id"]).all()
    assert len(figs) == 1 and json.loads(figs[0].labels) == ["SYN", "SYN-ACK", "ACK"]


def test_a_build_with_figures_never_fails_because_of_them(world, finder, db, monkeypatch):
    c, a, b, wk = world["c"], world["a"], world["b"], world["wk"]
    add_photo(c, wk, a, "Words.\nPHOTO")

    def boom(*a, **k):
        raise RuntimeError("placing broke")
    monkeypatch.setattr(FIG, "place", boom)
    c.post(f"/weeks/{wk}/synthesis", headers=b)
    v = view(c, wk, b)
    assert v["sections"] and figures_in(v) == [] and not v["last_failed"]

"""Photos inside the page (6 Nov 2026): a photo is its own line in the page, [[photo:<id>]]; the class notes use
the text read from it right where it sits; removing it from the page removes the photo."""
import json

from notesynth.db import Note, Upload, User
from notesynth.services import synthesis as S, uploads as UP
from notesynth.services.synthesis import gather_units
from test_build2 import png_bytes, world  # noqa: F401


def put_photo(c, wk, h):
    r = c.post(f"/weeks/{wk}/uploads", files={"file": ("p.png", png_bytes(), "image/png")}, headers=h).json()
    return r["id"]


def units_of(db, wk):
    from notesynth.db import Class, Week
    w = db.get(Week, wk)
    units, _ = gather_units(db, w, db.get(Class, w.class_id), lambda t: [x for x in t.split("\n") if x.strip()])
    return [u["text"] for u in units.values()]


def test_a_new_photo_goes_into_the_page(world):
    c, a, wk = world["c"], world["a"], world["wk"]
    c.put(f"/weeks/{wk}/note", json={"text": "My first line."}, headers=a)
    pid = put_photo(c, wk, a)
    assert c.get(f"/weeks/{wk}/note", headers=a).json()["text"] == f"My first line.\n[[photo:{pid}]]"


def test_class_notes_use_the_photo_text_where_it_sits(world, db):
    c, a, wk = world["c"], world["a"], world["wk"]
    pid = put_photo(c, wk, a)
    c.put(f"/weeks/{wk}/note", json={"text": f"Before the photo.\n[[photo:{pid}]]\nAfter the photo."}, headers=a)
    texts = units_of(db, wk)
    assert texts == ["Before the photo.", "Handwritten: TCP uses a three-way handshake.", "After the photo."]
    assert not any("[[photo" in t for t in texts)
    # a corrected text is what the class notes use
    c.patch(f"/uploads/{pid}", json={"text": "Corrected handshake."}, headers=a)
    assert units_of(db, wk)[1] == "Corrected handshake."


def test_dont_share_on_the_photo_line_keeps_it_out(world, db):
    c, a, wk = world["c"], world["a"], world["wk"]
    pid = put_photo(c, wk, a)
    text = f"Shared line.\n[[photo:{pid}]]"
    start = text.index("[[")
    c.put(f"/weeks/{wk}/note", json={"text": text, "excluded": [[start, len(text)]]}, headers=a)
    assert units_of(db, wk) == ["Shared line."]


def test_taking_the_photo_out_of_the_page_removes_it(world, db, tmp_path):
    c, a, wk = world["c"], world["a"], world["wk"]
    pid = put_photo(c, wk, a)
    path = db.get(Upload, pid).path
    c.put(f"/weeks/{wk}/note", json={"text": "Only words now."}, headers=a)
    assert db.get(Upload, pid) is None
    from pathlib import Path
    assert not Path(path).exists()
    assert units_of(db, wk) == ["Only words now."]


def test_removing_a_photo_drops_its_line_and_keeps_private_ranges_in_place(world, db):
    c, a, wk = world["c"], world["a"], world["wk"]
    pid = put_photo(c, wk, a)
    text = f"Top.\n[[photo:{pid}]]\nSecret bit."
    s = text.index("Secret")
    c.put(f"/weeks/{wk}/note", json={"text": text, "excluded": [[s, s + 6]]}, headers=a)
    assert c.delete(f"/uploads/{pid}", headers=a).status_code == 200
    n = c.get(f"/weeks/{wk}/note", headers=a).json()
    assert n["text"] == "Top.\nSecret bit."
    a0, b0 = n["excluded"][0]
    assert n["text"][a0:b0] == "Secret"


def test_older_photos_move_into_the_page(world, db):
    c, a, wk = world["c"], world["a"], world["wk"]
    c.put(f"/weeks/{wk}/note", json={"text": "Typed notes."}, headers=a)
    uid = db.query(User).filter(User.email == "a@mail.apu.edu.my").one().id
    old = Upload(week_id=wk, author_id=uid, kind="image", filename="old.png", path="/nowhere.png", size=1,
                 text="Old photo text.", status="done")
    db.add(old); db.commit()
    n = c.get(f"/weeks/{wk}/note", headers=a).json()
    assert n["text"] == f"Typed notes.\n[[photo:{old.id}]]"
    assert units_of(db, wk) == ["Typed notes.", "Old photo text."]


def test_search_and_previews_show_words_not_photo_codes(world):
    c, a, wk = world["c"], world["a"], world["wk"]
    c.put(f"/weeks/{wk}/note", json={"text": "Routing tables."}, headers=a)
    put_photo(c, wk, a)
    hits = c.get("/search", params={"q": "photo"}, headers=a).json()
    assert not any("[[photo" in json.dumps(h) for h in (hits if isinstance(hits, list) else hits.get("results", [])))
    mine = c.get("/me/notes", headers=a).json()
    assert all("[[photo" not in m["preview"] for m in mine)


def test_someone_elses_photo_line_is_ignored(world, db):
    c, a, b, wk = world["c"], world["a"], world["b"], world["wk"]
    pid = put_photo(c, wk, a)
    c.put(f"/weeks/{wk}/note", json={"text": f"B's page.\n[[photo:{pid}]]"}, headers=b)     # B pastes A's photo code
    bid = db.query(User).filter(User.email == "b@mail.apu.edu.my").one().id
    nb = db.query(Note).filter(Note.week_id == wk, Note.author_id == bid).one()
    assert UP.photo_texts(db, nb) == {}
    assert db.get(Upload, pid) is not None                     # and B's save can't delete A's photo
    c.put(f"/weeks/{wk}/note", json={"text": "B's page."}, headers=b)
    assert db.get(Upload, pid) is not None

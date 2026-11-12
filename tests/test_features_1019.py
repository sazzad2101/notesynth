"""19 Oct: Personal notes, multiple class reps, restrictions on askers, Live questions with "me too"."""
import json
from datetime import timedelta

from notesynth.db import LiveQuestion, LiveSession, LiveVote, QuestionRestriction, User
from notesynth.services import live as LV, questions as Q
from test_screens import w  # noqa: F401  (the shared class fixture)


def uid(w, h):
    return w["c"].get("/me", headers=h).json()["id"]


def join(w, email):
    h = w["signup"](email)
    w["c"].post("/classes/join", json={"join_code": w["cls"]["join_code"]}, headers=h)
    w["c"].post(f"/classes/{w['cls']['id']}/members/{uid(w, h)}/decide", json={"approve": True}, headers=w["lec"])
    return h


# ------------------------------------------------------------------ Personal notes
def test_personal_notes_are_private_and_separate(w, db):
    c, s0, s1 = w["c"], w["st"][0], w["st"][1]
    loner = w["signup"]("loner@mail.apu.edu.my")                       # not in any class: can still take notes
    n = c.post("/me/personal-notes", json={"title": "Shopping"}, headers=loner).json()
    c.put(f"/me/personal-notes/{n['id']}", json={"body": "- milk\n- **eggs**"}, headers=loner)
    got = c.get(f"/me/personal-notes/{n['id']}", headers=loner).json()
    assert got["title"] == "Shopping" and "eggs" in got["body"]
    second = c.post("/me/personal-notes", json={"title": "To-do"}, headers=loner).json()
    c.put(f"/me/personal-notes/{second['id']}", json={"pinned": True}, headers=loner)
    rows = c.get("/me/personal-notes", headers=loner).json()
    assert [r["title"] for r in rows] == ["To-do", "Shopping"]           # pinned first
    assert [r["title"] for r in c.get("/me/personal-notes", params={"q": "milk"}, headers=loner).json()] == ["Shopping"]
    # nobody else can read, change or delete it - it looks like it doesn't exist
    for verb in ("get", "put", "delete"):
        r = getattr(c, verb)(f"/me/personal-notes/{n['id']}", headers=s1, **({"json": {"body": "x"}} if verb == "put" else {}))
        assert r.status_code == 404
    # a class student's personal note never reaches the class notes, search or study aids
    m = c.post("/me/personal-notes", json={"title": "Secret"}, headers=s0).json()
    c.put(f"/me/personal-notes/{m['id']}", json={"body": "Zebrafish quantum sandwich routing"}, headers=s0)
    c.post(f"/weeks/{w['w1']}/synthesis", headers=s0)
    syn = json.dumps(c.get(f"/weeks/{w['w1']}/synthesis", headers=s1).json())
    assert "Zebrafish" not in syn
    for scope in ("all", "class", "mine"):
        res = c.get("/search", params={"q": "Zebrafish", "scope": scope}, headers=s0)
        assert "Zebrafish" not in res.text
    assert "Zebrafish" not in c.get(f"/classes/{w['cls']['id']}/study/points", headers=s0).text
    assert c.delete(f"/me/personal-notes/{n['id']}", headers=loner).status_code == 200
    assert c.get(f"/me/personal-notes/{n['id']}", headers=loner).status_code == 404


def test_week_note_carries_id_and_shared_for_the_page_menu(w):
    v = w["c"].get(f"/weeks/{w['w1']}/note", headers=w["st"][0]).json()
    assert v["id"] and v["shared"] is True


# ------------------------------------------------------------------ several class reps
def test_up_to_three_reps_with_shared_powers(w):
    c, cid, lec = w["c"], w["cls"]["id"], w["lec"]
    extra = join(w, "s3@mail.apu.edu.my")
    ids = [uid(w, h) for h in w["st"]] + [uid(w, extra)]
    for i in ids[:3]:
        assert c.post(f"/classes/{cid}/reps/{i}", headers=lec).status_code == 200
    r = c.post(f"/classes/{cid}/reps/{ids[3]}", headers=lec)
    assert r.status_code == 400 and "up to 3" in r.text
    mem = c.get(f"/classes/{cid}/members", headers=lec).json()
    assert sorted(mem["reps"]) == sorted(ids[:3]) and mem["max_reps"] == 3
    for h in w["st"]:                                        # every rep can manage the class
        assert c.get(f"/classes/{cid}/members", headers=h).status_code == 200
    assert c.get(f"/classes/{cid}/members", headers=extra).status_code == 403
    assert c.post(f"/classes/{cid}/reps/{ids[3]}", headers=w["st"][0]).status_code == 403   # only the lecturer appoints
    assert c.delete(f"/classes/{cid}/reps/{ids[0]}", headers=lec).json()["reps"] == ids[1:3]
    assert c.get(f"/classes/{cid}/members", headers=w["st"][0]).status_code == 403
    assert c.post(f"/classes/{cid}/reps/{ids[3]}", headers=lec).status_code == 200      # room again


def test_old_single_rep_column_moves_into_memberships(tmp_path):
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import Session
    from notesynth import db as D
    url = f"sqlite:///{tmp_path}/old.db"
    D.init_engine(url)
    eng = create_engine(url)
    with Session(eng) as s:                                     # a class whose rep was stored the old way
        inst = D.Institution(name="U", email_domain="u.edu"); s.add(inst); s.flush()
        a = D.User(email="a@u.edu", display_name="A", password_hash="x", institution_id=inst.id)
        b = D.User(email="b@u.edu", display_name="B", password_hash="x", institution_id=inst.id)
        s.add_all([a, b]); s.flush()
        cls = D.Class(institution_id=inst.id, owner_id=a.id, rep_id=b.id, code="C", name="C", join_code="AB-CDEF")
        s.add(cls); s.flush()
        s.add(D.Membership(class_id=cls.id, user_id=b.id, status="active", home_institution_id=inst.id))
        s.commit()
    with eng.begin() as conn:                                   # ... in a database from before is_rep existed
        conn.execute(text("ALTER TABLE memberships DROP COLUMN is_rep"))
    D.init_engine(url)                                          # start-up adds the column and moves the rep
    with create_engine(url).connect() as conn:
        assert conn.execute(text("SELECT is_rep FROM memberships")).scalar() == 1


# ------------------------------------------------------------------ restrictions
def test_restrict_anonymous_asker_for_weeks_without_revealing_them(w, db):
    c, cid, lec, s0 = w["c"], w["cls"]["id"], w["lec"], w["st"][0]
    q = c.post(f"/classes/{cid}/questions", json={"text": "rude question", "reword": False}, headers=s0).json()
    assert c.post(f"/questions/{q['id']}/restrict", json={"weeks": 2}, headers=w["st"][1]).status_code == 403
    assert c.post(f"/questions/{q['id']}/restrict", json={"weeks": 5}, headers=lec).status_code == 400
    assert c.post(f"/questions/{q['id']}/restrict", json={"weeks": 2}, headers=lec).status_code == 200
    r = c.post(f"/classes/{cid}/questions", json={"text": "another", "reword": False}, headers=s0)
    assert r.status_code == 403 and "until" in r.json()["detail"]
    assert c.get(f"/classes/{cid}/questions", headers=s0).json()["restricted"]
    assert c.post(f"/classes/{cid}/questions", json={"text": "fine", "reword": False}, headers=w["st"][1]).status_code == 200
    lst = c.get(f"/classes/{cid}/restrictions", headers=lec).json()
    assert len(lst) == 1 and lst[0]["because"] == "rude question"
    raw = json.dumps(lst) + json.dumps(c.get(f"/classes/{cid}/questions", headers=lec).json())
    for u in db.query(User).all():
        assert u.email not in raw and u.display_name not in raw
    inbox = c.get(f"/classes/{cid}/questions", headers=lec).json()
    assert "user_id" not in raw and "rude question" not in json.dumps([inbox["open"], inbox["answered"]])
    assert [q["question"] for q in inbox["hidden"]] == ["rude question"]      # 21 Oct: listed under "Hidden by you"
    assert c.post(f"/restrictions/{lst[0]['id']}/lift", headers=w["st"][1]).status_code == 403
    assert c.post(f"/restrictions/{lst[0]['id']}/lift", headers=lec).status_code == 200
    assert c.post(f"/classes/{cid}/questions", json={"text": "ok now", "reword": False}, headers=s0).status_code == 200
    # an expired restriction no longer counts
    q2 = c.post(f"/classes/{cid}/questions", json={"text": "again", "reword": False}, headers=s0).json()
    c.post(f"/questions/{q2['id']}/restrict", json={"weeks": 1}, headers=lec)
    r = db.query(QuestionRestriction).filter(QuestionRestriction.lifted_at.is_(None)).one()
    r.until = r.until - timedelta(weeks=2); db.commit()
    assert c.post(f"/classes/{cid}/questions", json={"text": "back", "reword": False}, headers=s0).status_code == 200


# ------------------------------------------------------------------ Live questions
def test_live_session_votes_and_deletion(w, db):
    c, cid, lec, (s0, s1, s2) = w["c"], w["cls"]["id"], w["lec"], w["st"]
    assert c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=s0).status_code == 403        # plain student
    c.post(f"/classes/{cid}/reps/{uid(w, s2)}", headers=lec)
    assert c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=s2).status_code == 200        # a class rep can
    assert c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=lec).status_code == 200       # same session, not a second
    assert db.query(LiveSession).count() == 1
    assert [r["live"] for r in c.get("/me/live", headers=s0).json()] == [True]
    q1 = c.post(f"/classes/{cid}/live/questions", json={"text": "What is a socket?"}, headers=s0).json()
    r = c.post(f"/classes/{cid}/live/questions", json={"text": "Too fast"}, headers=s0)
    assert r.status_code == 400 and "seconds" in r.text                                # one every 30 s
    q2 = c.post(f"/classes/{cid}/live/questions", json={"text": "Why UDP for games?"}, headers=s1).json()
    assert c.post(f"/classes/{cid}/live/questions", json={"text": "x"}, headers=lec).status_code == 403
    assert c.post(f"/live/questions/{q1['id']}/vote", headers=s0).status_code == 400   # not your own
    assert c.post(f"/live/questions/{q2['id']}/vote", headers=s0).json() == {"voted": True, "votes": 1}
    c.post(f"/live/questions/{q2['id']}/vote", headers=s2)
    assert c.post(f"/live/questions/{q2['id']}/vote", headers=s2).json()["voted"] is False   # taken back
    c.post(f"/live/questions/{q2['id']}/vote", headers=s2)
    sv = c.get(f"/classes/{cid}/live", headers=s0).json()
    assert [q["text"] for q in sv["questions"]] == ["Why UDP for games?", "What is a socket?"]   # most "me too" first
    assert sv["questions"][1]["mine"] and sv["questions"][0]["voted"]
    lv = c.get(f"/classes/{cid}/live", headers=lec).json()
    raw = json.dumps(lv)
    assert "mine" not in raw and "asker" not in raw and lv["screen_token"]
    for u in db.query(User).all():
        assert u.email not in raw and f'"{u.display_name}"' not in raw
    scr = c.get(f"/live-screen/{lv['screen_token']}/data").json()
    assert scr["live"] and [q["votes"] for q in scr["questions"]] == [2, 0]
    assert c.get(f"/live-screen/{lv['screen_token']}").status_code == 200
    assert c.post(f"/live/questions/{q1['id']}/hide", headers=s2).status_code == 403  # reps can't hide
    assert c.post(f"/live/questions/{q1['id']}/hide", headers=lec).status_code == 200
    assert len(c.get(f"/classes/{cid}/live", headers=s1).json()["questions"]) == 1
    end = c.post(f"/classes/{cid}/live/end", headers=s2).json()
    assert end == {"ended": True, "questions": 2, "students": 2, "me_too": 2}
    assert db.query(LiveQuestion).count() == 0 and db.query(LiveVote).count() == 0   # deleted, counts kept
    assert c.get(f"/classes/{cid}/live", headers=lec).json()["past"][0]["questions"] == 2
    assert c.get(f"/live-screen/{lv['screen_token']}/data").json()["live"] is False
    assert c.post(f"/classes/{cid}/live/questions", json={"text": "late"}, headers=s1).status_code == 400


def test_live_restrictions_session_and_weeks(w, db):
    c, cid, lec, (s0, s1, _) = w["c"], w["cls"]["id"], w["lec"], w["st"]
    c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=lec)
    q = c.post(f"/classes/{cid}/live/questions", json={"text": "spam spam"}, headers=s0).json()
    assert c.post(f"/live/questions/{q['id']}/restrict", json={"scope": "session"}, headers=s1).status_code == 403
    assert c.post(f"/live/questions/{q['id']}/restrict", json={"scope": "session"}, headers=lec).status_code == 200
    for lq in db.query(LiveQuestion).all():
        lq.created_at = lq.created_at - timedelta(minutes=5)
    db.commit()
    r = c.post(f"/classes/{cid}/live/questions", json={"text": "more spam"}, headers=s0)
    assert r.status_code == 403 and "rest of this session" in r.json()["detail"]
    assert c.get(f"/classes/{cid}/live", headers=s0).json()["restricted"]
    # a session restriction doesn't stop regular anonymous questions
    assert c.post(f"/classes/{cid}/questions", json={"text": "normal q", "reword": False}, headers=s0).status_code == 200
    assert c.get(f"/classes/{cid}/live", headers=s0).json()["questions"] == []        # the spam is hidden
    c.post(f"/classes/{cid}/live/end", headers=lec)
    c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=lec)                                  # a new session: allowed again
    q2 = c.post(f"/classes/{cid}/live/questions", json={"text": "honest question"}, headers=s0).json()
    assert q2["id"]
    c.post(f"/live/questions/{q2['id']}/restrict", json={"scope": "3"}, headers=lec)
    assert c.post(f"/classes/{cid}/questions", json={"text": "blocked", "reword": False}, headers=s0).status_code == 403


def test_live_auto_ends_and_optional_reword(w, db):
    c, cid, lec, s0 = w["c"], w["cls"]["id"], w["lec"], w["st"][0]

    class Rw:
        def json_obj(self, prompt, **k):
            return {"question": "Could you explain sockets again?"}
    old, Q.LLM = Q.LLM, Rw()
    try:
        c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=lec)
        r = c.post(f"/classes/{cid}/live/questions", json={"text": "uh sockets?? lol", "reword": True}, headers=s0).json()
        assert r["text"] == "Could you explain sockets again?"
    finally:
        Q.LLM = old
    s = db.query(LiveSession).one()
    s.ends_at = s.started_at - timedelta(minutes=1); db.commit()
    v = c.get(f"/classes/{cid}/live", headers=s0).json()
    assert v["live"] is False and db.query(LiveQuestion).count() == 0
    assert LV.AUTO_END_HOURS == 3

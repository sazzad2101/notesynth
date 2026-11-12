"""11 Nov: live sessions are saved (anonymous), the lecturer can type answers, and a session is started for a week
or topic (or none: the date)."""
import json

from notesynth.db import LiveQuestion, LiveSavedQuestion, LiveVote, User
from test_screens import w  # noqa: F401  (the shared class fixture)


def uid(w, h):
    return w["c"].get("/me", headers=h).json()["id"]


def test_start_asks_for_a_week_or_none(w):
    c, cid, lec = w["c"], w["cls"]["id"], w["lec"]
    r = c.post(f"/classes/{cid}/live/start", headers=lec)
    assert r.status_code == 400 and "week or topic" in r.text
    v = c.get(f"/classes/{cid}/live", headers=lec).json()
    assert v["weeks"] and v["weeks"][0]["label"].startswith("Week 1")
    assert c.post(f"/classes/{cid}/live/start", json={"week_id": 999999}, headers=lec).status_code == 400
    assert c.post(f"/classes/{cid}/live/start", json={"week_id": w["w1"]}, headers=lec).status_code == 200
    assert c.get(f"/classes/{cid}/live", headers=w["st"][0]).json()["week"]["label"].startswith("Week 1")


def test_session_is_saved_with_answers_and_never_who_asked(w, db):
    c, cid, lec, (s0, s1, s2) = w["c"], w["cls"]["id"], w["lec"], w["st"]
    c.post(f"/classes/{cid}/live/start", json={"week_id": w["w1"]}, headers=lec)
    q1 = c.post(f"/classes/{cid}/live/questions", json={"text": "Why three messages in the handshake?"}, headers=s0).json()
    q2 = c.post(f"/classes/{cid}/live/questions", json={"text": "Is UDP faster?"}, headers=s1).json()
    q3 = c.post(f"/classes/{cid}/live/questions", json={"text": "What is a port?"}, headers=s2).json()
    q4 = c.post(f"/classes/{cid}/live/questions", json={"text": "off-topic thing"}, headers=w["st"][0] if False else s2)
    c.post(f"/live/questions/{q1['id']}/vote", headers=s1)
    c.post(f"/live/questions/{q1['id']}/vote", headers=s2)
    # typed answer: lecturer only; students see it at once
    assert c.put(f"/live/questions/{q1['id']}/answer", json={"text": "So BOTH sides know both directions work."},
                 headers=s0).status_code == 403
    r = c.put(f"/live/questions/{q1['id']}/answer", json={"text": "So BOTH sides know both directions work.",
                                                          "important": True}, headers=lec).json()
    assert r["answer"].startswith("So BOTH") and r["important"] is True
    sv = c.get(f"/classes/{cid}/live", headers=s1).json()
    assert any(q["answer"].startswith("So BOTH") for q in sv["questions"])
    assert c.post(f"/live/questions/{q1['id']}/understood", json={"choice": "got"}, headers=s1).status_code == 200
    # answered out loud
    c.post(f"/live/questions/{q2['id']}/answered", json={"answered": True}, headers=lec)
    c.post(f"/live/questions/{q2['id']}/understood", json={"choice": "issue"}, headers=s0)
    # a hidden question is not kept
    c.post(f"/live/questions/{q3['id']}/hide", headers=lec)
    c.post(f"/classes/{cid}/live/end", headers=lec)
    assert db.query(LiveQuestion).count() == 0 and db.query(LiveVote).count() == 0
    saved = db.query(LiveSavedQuestion).all()
    assert sorted(s.text for s in saved) == ["Is UDP faster?", "Why three messages in the handshake?"]
    # everyone in the class sees the saved session; nothing says who asked
    for h in (s0, s2, lec):
        past = c.get(f"/classes/{cid}/live/past", headers=h).json()
        assert len(past) == 1 and past[0]["week"]["label"].startswith("Week 1")
        qs = {q["text"]: q for q in past[0]["questions"]}
        assert qs["Why three messages in the handshake?"]["me_too"] == 2
        assert qs["Why three messages in the handshake?"]["answer"].startswith("So BOTH")
        assert qs["Why three messages in the handshake?"]["important"] is True
        assert qs["Why three messages in the handshake?"]["got"] == 1
        assert qs["Is UDP faster?"]["answered_in_class"] and qs["Is UDP faster?"]["issue"] == 1
        raw = json.dumps(past)
        for u in db.query(User).all():
            assert u.email not in raw and f'"{u.display_name}"' not in raw
        assert "asker" not in raw
    # the lecturer adds a typed answer afterwards; only the lecturer can
    sid = {q["text"]: q["id"] for q in c.get(f"/classes/{cid}/live/past", headers=lec).json()[0]["questions"]}
    assert c.put(f"/live/saved/{sid['Is UDP faster?']}/answer", json={"text": "Not always - it skips resending."},
                 headers=s0).status_code == 403
    c.put(f"/live/saved/{sid['Is UDP faster?']}/answer", json={"text": "Not always - it skips resending."}, headers=lec)
    past = c.get(f"/classes/{cid}/live/past", headers=s1).json()
    assert past[0]["n_typed"] == 2 and past[0]["n_important"] == 1           # not every typed answer is important
    assert {q["text"]: q["important"] for q in past[0]["questions"]}["Is UDP faster?"] is False
    # someone outside the class sees nothing
    out = w["signup"]("outsider@mail.apu.edu.my")
    assert c.get(f"/classes/{cid}/live/past", headers=out).status_code == 403
    assert c.delete(f"/live/saved/{sid['Is UDP faster?']}", headers=s0).status_code == 403
    assert c.delete(f"/live/saved/{sid['Is UDP faster?']}", headers=lec).status_code == 200
    assert len(c.get(f"/classes/{cid}/live/past", headers=s1).json()[0]["questions"]) == 1


def test_pulse_counts_survive_the_end(w, db):
    c, cid, lec, (s0, s1, _) = w["c"], w["cls"]["id"], w["lec"], w["st"]
    c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=lec)
    c.post(f"/classes/{cid}/live/pulse", json={"prompt": "Got the handshake?"}, headers=lec)
    c.post(f"/classes/{cid}/live/pulse/vote", json={"choice": "got"}, headers=s0)
    c.post(f"/classes/{cid}/live/pulse/vote", json={"choice": "lost"}, headers=s1)
    c.post(f"/classes/{cid}/live/end", headers=lec)
    past = c.get(f"/classes/{cid}/live/past", headers=s0).json()
    assert past[0]["week"] is None and past[0]["pulses"] == [{"prompt": "Got the handshake?", "got": 1, "lost": 1}]

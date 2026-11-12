"""21 Oct: QoL (quality of learning) check-ins, and Live questions' pulse check + 'answered' marks."""
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from notesynth import config
from notesynth.db import LiveAnswerMark, LivePulse, LivePulseVote, User
from test_screens import w  # noqa: F401  (the shared class fixture)


def weeks(w):
    return [x["id"] for x in w["cls"]["weeks"]]


def test_qol_topics_open_by_hand_and_marks_are_anonymous(w, db):
    c, cid, lec, (s0, s1, s2) = w["c"], w["cls"]["id"], w["lec"], w["st"]
    w1, w2 = weeks(w)[:2]
    assert c.post(f"/weeks/{w1}/qol/topics", json={"text": "Subnet masks"}, headers=s0).status_code == 403
    t1 = c.post(f"/weeks/{w1}/qol/topics", json={"text": "Subnet masks"}, headers=lec).json()
    t2 = c.post(f"/weeks/{w1}/qol/topics", json={"text": "Counting usable hosts"}, headers=lec).json()
    c.post(f"/weeks/{w2}/qol/topics", json={"text": "TCP handshake"}, headers=lec)
    assert c.get(f"/classes/{cid}/qol", headers=s0).json()["weeks"] == []        # nothing open yet
    r = c.post(f"/qol/topics/{t1['id']}/mark", json={"choice": "got"}, headers=s0)
    assert r.status_code == 403                                                   # can't mark before it opens
    c.post(f"/weeks/{w1}/qol/open", json={"open": True}, headers=lec)
    v = c.get(f"/classes/{cid}/qol", headers=s0).json()
    assert [x["week"] for x in v["weeks"]] == [1]                                 # week 2 still closed
    c.post(f"/qol/topics/{t1['id']}/mark", json={"choice": "got"}, headers=s0)
    c.post(f"/qol/topics/{t1['id']}/mark", json={"choice": "issue"}, headers=s1)
    c.post(f"/qol/topics/{t2['id']}/mark", json={"choice": "issue"}, headers=s0)
    c.post(f"/qol/topics/{t2['id']}/mark", json={"choice": "got"}, headers=s0)     # changed their mind
    c.post(f"/qol/topics/{t1['id']}/mark", json={"choice": None}, headers=s1)     # took it back
    mine = {t["id"]: t["mine"] for t in c.get(f"/classes/{cid}/qol", headers=s0).json()["weeks"][0]["topics"]}
    assert mine == {t1["id"]: "got", t2["id"]: "got"}
    res = c.get(f"/classes/{cid}/qol/results", headers=lec).json()
    wk1 = res["weeks"][0]
    assert [(t["got"], t["issue"]) for t in wk1["topics"]] == [(1, 0), (1, 0)] and res["students"] == 3
    raw = json.dumps(res)
    for u in db.query(User).all():
        assert u.email not in raw and f'"{u.display_name}"' not in raw
    assert "user_id" not in raw
    assert c.get(f"/classes/{cid}/qol/results", headers=s0).status_code == 403     # students don't see results
    c.patch(f"/qol/topics/{t2['id']}", json={"text": "Usable hosts per prefix"}, headers=lec)
    c.delete(f"/qol/topics/{t1['id']}", headers=lec)
    assert [t["text"] for t in c.get(f"/classes/{cid}/qol", headers=s0).json()["weeks"][0]["topics"]] == \
        ["Usable hosts per prefix"]
    c.post(f"/weeks/{w1}/qol/open", json={"open": False}, headers=lec)           # Hide again
    assert c.get(f"/classes/{cid}/qol", headers=s2).json()["weeks"] == []


def test_qol_weekly_schedule(w):
    c, cid, lec, s0 = w["c"], w["cls"]["id"], w["lec"], w["st"][0]
    w1, w2, w3 = weeks(w)[:3]
    for wid in (w1, w2, w3):
        c.post(f"/weeks/{wid}/qol/topics", json={"text": f"topic {wid}"}, headers=lec)
    tz = ZoneInfo(config.TIMEZONE)
    start = (datetime.now(tz) - timedelta(days=8)).replace(second=0, microsecond=0)     # week 1 and 2 have opened
    r = c.put(f"/classes/{cid}/qol/schedule", json={"first_open": start.strftime("%Y-%m-%dT%H:%M")}, headers=lec)
    assert r.json()["first_open"].startswith(start.strftime("%Y-%m-%dT%H:%M"))
    v = c.get(f"/classes/{cid}/qol", headers=s0).json()
    assert [x["week"] for x in v["weeks"]] == [2, 1] and v["next"]["week"] == 3      # newest first, week 3 next
    assert v["next"]["opens_at"].startswith((start + timedelta(days=14)).strftime("%Y-%m-%dT%H:%M"))
    assert c.put(f"/classes/{cid}/qol/schedule", json={"first_open": "next tuesday"}, headers=lec).status_code == 400
    c.put(f"/classes/{cid}/qol/schedule", json={"first_open": None}, headers=lec)
    assert c.get(f"/classes/{cid}/qol", headers=s0).json()["weeks"] == []


def test_live_pulse_and_answered_marks(w, db):
    c, cid, lec, (s0, s1, s2) = w["c"], w["cls"]["id"], w["lec"], w["st"]
    c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=lec)
    assert c.post(f"/classes/{cid}/live/pulse/vote", json={"choice": "got"}, headers=s0).status_code == 400
    assert c.post(f"/classes/{cid}/live/pulse", json={}, headers=s0).status_code == 403
    p = c.post(f"/classes/{cid}/live/pulse", json={}, headers=lec).json()
    assert p["prompt"] == "Did you get that?"
    c.post(f"/classes/{cid}/live/pulse/vote", json={"choice": "got"}, headers=s0)
    c.post(f"/classes/{cid}/live/pulse/vote", json={"choice": "lost"}, headers=s1)
    c.post(f"/classes/{cid}/live/pulse/vote", json={"choice": "got"}, headers=s1)       # changed
    c.post(f"/classes/{cid}/live/pulse/vote", json={"choice": "lost"}, headers=s2)
    lv = c.get(f"/classes/{cid}/live", headers=lec).json()
    assert (lv["pulse"]["got"], lv["pulse"]["lost"]) == (2, 1)
    sv = c.get(f"/classes/{cid}/live", headers=s1).json()
    assert sv["pulse"]["mine"] == "got" and set(sv["pulse"]) == {"id", "prompt", "at", "mine"}   # no counts for students
    tok = lv["screen_token"]
    assert c.get(f"/live-screen/{tok}/data").json()["pulse"]["got"] == 2
    assert c.post(f"/classes/{cid}/live/pulse/close", headers=lec).json() == {"closed": True, "got": 2, "lost": 1}
    assert c.get(f"/classes/{cid}/live", headers=lec).json()["past_pulses"][0]["lost"] == 1
    assert c.get(f"/classes/{cid}/live", headers=s0).json()["pulse"] is None
    # answered -> got it / still unsure
    q = c.post(f"/classes/{cid}/live/questions", json={"text": "Why three messages?"}, headers=s0).json()
    assert c.post(f"/live/questions/{q['id']}/understood", json={"choice": "got"}, headers=s1).status_code == 400
    assert c.post(f"/live/questions/{q['id']}/answered", json={"answered": True}, headers=s1).status_code == 403
    c.post(f"/live/questions/{q['id']}/answered", json={"answered": True}, headers=lec)
    c.post(f"/live/questions/{q['id']}/understood", json={"choice": "got"}, headers=s1)
    c.post(f"/live/questions/{q['id']}/understood", json={"choice": "issue"}, headers=s2)
    c.post(f"/live/questions/{q['id']}/understood", json={"choice": "issue"}, headers=s0)
    c.post(f"/live/questions/{q['id']}/understood", json={"choice": "got"}, headers=s0)  # asker changes too
    row = c.get(f"/classes/{cid}/live", headers=lec).json()["questions"][0]
    assert row["answered"] and (row["got"], row["issue"]) == (2, 1)
    assert c.get(f"/classes/{cid}/live", headers=s2).json()["questions"][0]["my_mark"] == "issue"
    assert c.post(f"/live/questions/{q['id']}/understood", json={"choice": "x"}, headers=lec).status_code == 403
    c.post(f"/classes/{cid}/live/end", headers=lec)
    assert db.query(LivePulseVote).count() == 0                         # 11 Nov: the pulse keeps its 2 counts only
    assert all(p.closed_at for p in db.query(LivePulse).all())
    assert db.query(LiveAnswerMark).count() == 0


# ------------------------------------------------------------------ 21 Oct fixes
def test_unhide_reported_and_live_questions(w):
    c, cid, lec, (s0, s1, s2) = w["c"], w["cls"]["id"], w["lec"], w["st"]
    q = c.post(f"/classes/{cid}/questions", json={"text": "What is a subnet?", "reword": False}, headers=s0).json()
    c.post(f"/questions/{q['id']}/report", headers=lec)
    inbox = c.get(f"/classes/{cid}/questions", headers=lec).json()
    assert [x["id"] for x in inbox["hidden"]] == [q["id"]] and not inbox["open"]
    assert c.post(f"/questions/{q['id']}/unhide", headers=s0).status_code == 403
    assert c.post(f"/questions/{q['id']}/unhide", headers=lec).json()["status"] == "open"
    assert [x["id"] for x in c.get(f"/classes/{cid}/questions", headers=lec).json()["open"]] == [q["id"]]
    c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=lec)
    lq = c.post(f"/classes/{cid}/live/questions", json={"text": "Why three messages?"}, headers=s1).json()
    c.post(f"/live/questions/{lq['id']}/hide", headers=lec)
    v = c.get(f"/classes/{cid}/live", headers=lec).json()
    assert not v["questions"] and [x["id"] for x in v["hidden"]] == [lq["id"]]
    assert "hidden" not in c.get(f"/classes/{cid}/live", headers=s1).json()          # students never get the list
    c.post(f"/live/questions/{lq['id']}/unhide", headers=lec)
    v = c.get(f"/classes/{cid}/live", headers=lec).json()
    assert [x["id"] for x in v["questions"]] == [lq["id"]] and v["hidden"] == []


def test_search_finds_own_questions_and_class_answers_only(w):
    c, cid, lec, (s0, s1, s2) = w["c"], w["cls"]["id"], w["lec"], w["st"]
    mine = c.post(f"/classes/{cid}/questions", json={"text": "How does subnetting work?", "reword": False}, headers=s0).json()
    other = c.post(f"/classes/{cid}/questions", json={"text": "Is subnetting on the exam?", "reword": False}, headers=s1).json()
    priv = c.post(f"/classes/{cid}/questions", json={"text": "Subnetting is confusing me", "reword": False}, headers=s2).json()
    c.post(f"/questions/{other['id']}/reply", json={"text": "Yes, question 3.", "scope": "class"}, headers=lec)
    c.post(f"/questions/{priv['id']}/reply", json={"text": "Come to my office.", "scope": "private"}, headers=lec)
    r = c.get("/search", params={"q": "subnetting", "scope": "questions"}, headers=s0).json()
    got = {(x["title"], x["mine"]) for x in r["results"]}
    assert got == {("How does subnetting work?", True), ("Is subnetting on the exam?", False)}
    assert all(x["kind"] == "question" for x in r["results"])
    r = c.get("/search", params={"q": "exam question"}, headers=s0).json()             # words in the answer count
    assert [x["text"] for x in r["results"] if x["kind"] == "question"] == ["Yes, question 3."]
    assert "office" not in json.dumps(c.get("/search", params={"q": "subnetting"}, headers=s0).json())


def test_editor_escapes_are_plain_text_for_the_pipeline():
    from notesynth.pipeline.normalise import plain
    assert plain(r"a\*b\*c and 2\*3, C:\\x") == r"a*b*c and 2*3, C:\x"
    assert plain("**bold ****words**** here** end") == "bold words here end"
    assert plain("x *italic* y") == "x italic y"


def test_dark_accents_keep_their_hue():
    import colorsys
    from notesynth import design as DS
    for k, (_, light, dark, _) in DS.ACCENTS.items():
        if k == "graphite":
            continue
        h1 = colorsys.rgb_to_hls(*[int(light[i:i + 2], 16) / 255 for i in (1, 3, 5)])[0]
        h2 = colorsys.rgb_to_hls(*[int(dark[i:i + 2], 16) / 255 for i in (1, 3, 5)])[0]
        assert abs(h1 - h2) < 0.02, k


def test_delete_own_and_lecturer_deletes_any_question(w):
    c, cid, lec, (s0, s1, s2) = w["c"], w["cls"]["id"], w["lec"], w["st"]
    ask = lambda h, t: c.post(f"/classes/{cid}/questions", json={"text": t, "reword": False}, headers=h).json()  # noqa: E731
    mine, other, rude, extra = ask(s0, "Oops sent by mistake"), ask(s1, "What is a subnet?"), ask(s2, "rude one"), ask(s1, "x?")
    c.post(f"/questions/{other['id']}/reply", json={"text": "A smaller network.", "scope": "class"}, headers=lec)
    assert c.delete(f"/questions/{other['id']}", headers=s0).status_code == 404        # not yours
    assert c.delete(f"/questions/{mine['id']}", headers=s0).json() == {"deleted": [mine["id"]]}
    assert c.get(f"/classes/{cid}/questions", headers=s0).json()["mine"] == []
    c.post(f"/questions/{rude['id']}/report", headers=lec)                              # hidden by the lecturer
    assert c.delete(f"/questions/{rude['id']}", headers=s2).status_code == 403         # can't dodge the report
    assert c.post(f"/classes/{cid}/questions/delete", json={"ids": [rude["id"]]}, headers=s1).status_code == 403
    r = c.post(f"/classes/{cid}/questions/delete", json={"ids": [rude["id"], other["id"]]}, headers=lec).json()
    assert sorted(r["deleted"]) == sorted([rude["id"], other["id"]])
    inbox = c.get(f"/classes/{cid}/questions", headers=lec).json()
    assert [q["id"] for q in inbox["open"]] == [extra["id"]] and not inbox["answered"] and not inbox["hidden"]
    assert c.get(f"/classes/{cid}/questions", headers=s0).json()["class_answers"] == []   # its answer went too
    assert c.post(f"/classes/{cid}/questions/delete", json={}, headers=lec).status_code == 400
    assert c.post(f"/classes/{cid}/questions/delete", json={"all": True}, headers=lec).json()["deleted"] == [extra["id"]]


def test_delete_live_questions(w, db):
    from notesynth.db import LiveVote
    c, cid, lec, (s0, s1, s2) = w["c"], w["cls"]["id"], w["lec"], w["st"]
    c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=lec)
    a = c.post(f"/classes/{cid}/live/questions", json={"text": "Mine, by mistake"}, headers=s0).json()
    b = c.post(f"/classes/{cid}/live/questions", json={"text": "Why three messages?"}, headers=s1).json()
    d = c.post(f"/classes/{cid}/live/questions", json={"text": "Something rude"}, headers=s2).json()
    c.post(f"/live/questions/{b['id']}/vote", headers=s0)
    assert c.delete(f"/live/questions/{b['id']}", headers=s0).status_code == 404
    assert c.delete(f"/live/questions/{a['id']}", headers=s0).status_code == 200
    assert c.delete(f"/live/questions/{d['id']}", headers=lec).status_code == 200
    assert [q["id"] for q in c.get(f"/classes/{cid}/live", headers=lec).json()["questions"]] == [b["id"]]
    assert c.post(f"/classes/{cid}/live/questions/delete", json={"all": True}, headers=s1).status_code == 403
    assert c.post(f"/classes/{cid}/live/questions/delete", json={"all": True}, headers=lec).json()["deleted"] == [b["id"]]
    assert db.query(LiveVote).count() == 0

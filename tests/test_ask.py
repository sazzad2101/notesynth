"""The Ask assistant (answers only from checked class notes) and the lecturer's topic briefing - through the API."""
import json
import re

import pytest
from fastapi.testclient import TestClient

from conftest import FakeLLM, fake_sim
from notesynth.api import main as API
from notesynth.db import Institution, User
from notesynth.services import ask as A, synthesis as S, topics as TP
from signup_helper import post_signup

STOP = {"the", "a", "an", "is", "are", "how", "what", "does", "do", "of", "to", "in", "and", "long", "work", "why", "with", "for", "is"}


def words(s):
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP}


class FakeAskLLM(FakeLLM):
    """Answers with every note line sharing a word with the question - plus one invented sentence,
    which the check must remove. The check itself is FakeLLM's (string similarity)."""
    def json_obj(self, prompt, **k):
        if "QUESTION from a student" in prompt:
            q = prompt.split("QUESTION from a student:")[1].split("Rules:")[0]
            notes = re.findall(r"^\[(\d+)\] (.*)$", prompt.split("QUESTION from")[0], re.M)
            hits = [(int(i), t) for i, t in notes if words(t) & words(q)]
            if not hits:
                return {"covered": False, "answer": []}
            return {"covered": True, "answer": [{"text": t, "ids": [i]} for i, t in hits]
                    + [{"text": "TCP was invented on the Moon in 1802.", "ids": [hits[0][0]]}]}
        return super().json_obj(prompt, **k)


class FakeTopicLLM:
    def __init__(self):
        self.calls = 0

    def json_obj(self, prompt, **k):
        self.calls += 1
        qs = re.findall(r"^(\d+)\. (.*)$", prompt.split("QUESTIONS:")[1].split("Group the questions")[0], re.M)
        hs = [int(n) for n, t in qs if "handshake" in t.lower()]
        rest = [int(n) for n, t in qs if "handshake" not in t.lower()]
        first = next(t for n, t in qs if "handshake" in t.lower()) if hs else ""
        topics = [{"label": "TCP three-way handshake", "summary": "Students asked why TCP opens with three messages.",
                   "examples": ["Why does opening a TCP connection take three messages?", first], "ids": hs}] if hs else []
        topics += [{"label": f"Other {n}", "summary": "Students asked something else.", "examples": ["x?"], "ids": [n]}
                   for n in rest]
        return {"topics": topics}


@pytest.fixture
def world(db):
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    API.RUN_BUILD = S.build
    llm = FakeAskLLM()
    S.ENGINES = (llm, S.ENGINES[1], S.ENGINES[2], fake_sim)
    A.ENGINES, TP.LLM = (llm, fake_sim), FakeTopicLLM()
    c = TestClient(API.app)

    def signup(email, role="student"):
        r = post_signup(c, {"email": email, "name": email.split("@")[0], "password": "password123", "role": role})
        return {"Authorization": f"Bearer {r.json()['token']}"}
    lec = signup("lec@apu.edu.my", "lecturer")
    db.query(User).filter(User.email == "lec@apu.edu.my").update({"lecturer_status": "approved"}); db.commit()
    cls = c.post("/classes", json={"code": "C1", "name": "Networks", "weeks": 3}, headers=lec).json()
    st = [signup(f"s{i}@mail.apu.edu.my") for i in range(4)]
    for h in st:
        c.post("/classes/join", json={"join_code": cls["join_code"]}, headers=h)
    for p in c.get(f"/classes/{cls['id']}/members", headers=lec).json()["pending"]:
        c.post(f"/classes/{cls['id']}/members/{p['user_id']}/decide", json={"approve": True}, headers=lec)
    w1, w2 = cls["weeks"][0]["id"], cls["weeks"][1]["id"]
    notes = ["TCP opens a connection with a three-way handshake: SYN, SYN-ACK, ACK.\nIPv4 addresses are 32 bits long.",
             "UDP is connectionless and has no handshake.\nIPv4 addresses are 32 bits long.",
             "IPv4 addresses are 32 bits long.",
             "IPv4 addresses are 48 bits long."]
    for h, t in zip(st, notes):
        assert c.put(f"/weeks/{w1}/note", json={"text": t}, headers=h).status_code == 200
    c.put(f"/weeks/{w2}/note", json={"text": "DNS translates domain names into IP addresses."}, headers=st[0])
    for w in (w1, w2):
        assert c.post(f"/weeks/{w}/synthesis", headers=st[0]).status_code == 200
    yield {"c": c, "lec": lec, "st": st, "cls": cls}
    A.ENGINES, TP.LLM = None, None


def ask(world, who, q):
    return world["c"].post(f"/classes/{world['cls']['id']}/ask", json={"question": q}, headers=world["st"][who])


def test_answer_comes_only_from_checked_notes_and_names_the_weeks(world):
    r = ask(world, 0, "How does the TCP handshake work?")
    assert r.status_code == 200, r.text
    a = r.json()
    texts = " ".join(s["text"] for s in a["answer"])
    assert a["covered"] and "SYN-ACK" in texts
    assert "Moon" not in texts                       # the invented sentence failed the check
    assert a["weeks"] == [1]
    d = ask(world, 0, "What does DNS do with domain names?").json()
    assert d["covered"] and d["weeks"] == [2], d["answer"]


def test_not_covered_says_so(world):
    a = ask(world, 1, "Explain BGP route selection").json()
    assert a["covered"] is False and a["answer"] == []


def test_disagreement_shows_both_versions_with_counts(world):
    a = ask(world, 2, "How many bits is an IPv4 address?").json()
    assert a["covered"]
    assert len(a["disagreements"]) == 1
    vs = a["disagreements"][0]["versions"]
    assert [v["students"] for v in vs] == [3, 1]
    assert "32" in vs[0]["text"] and "48" in vs[1]["text"]


def test_only_students_ask_and_only_the_asker_sees_the_history(world):
    c, cid = world["c"], world["cls"]["id"]
    ask(world, 0, "How does the TCP handshake work?")
    assert c.post(f"/classes/{cid}/ask", json={"question": "hi there"}, headers=world["lec"]).status_code == 403
    assert c.get(f"/classes/{cid}/ask", headers=world["lec"]).status_code == 403
    assert len(c.get(f"/classes/{cid}/ask", headers=world["st"][0]).json()) == 1
    assert c.get(f"/classes/{cid}/ask", headers=world["st"][1]).json() == []


def test_daily_limit(world, monkeypatch):
    monkeypatch.setattr(A, "DAILY_LIMIT", 2)
    assert ask(world, 3, "How does the TCP handshake work?").status_code == 200
    assert ask(world, 3, "What is UDP?").status_code == 200
    assert ask(world, 3, "What is DNS?").status_code == 400


def test_topic_needs_three_students_and_shows_no_identities(world, db):
    c, cid, lec = world["c"], world["cls"]["id"], world["lec"]
    ask(world, 0, "How does the TCP handshake work?")
    ask(world, 0, "Why is the handshake three steps?")
    ask(world, 1, "what is the handshake for in tcp??")
    v = c.get(f"/classes/{cid}/topics", headers=lec).json()
    assert v["topics"] == []                         # only 2 different students so far: below the floor
    ask(world, 2, "TCP handshake order of messages?")
    v = c.post(f"/classes/{cid}/topics/refresh", headers=lec).json()
    assert len(v["topics"]) == 1
    t = v["topics"][0]
    assert t["label"] == "TCP three-way handshake" and t["questions"] == 4 and t["students"] == 3
    assert t["trend"] == "new this week" and t["weeks"] == [1]
    # the example copied word for word from a student's question was dropped
    assert t["examples"] == ["Why does opening a TCP connection take three messages?"]
    raw = json.dumps(v)
    for u in db.query(User).all():
        assert u.email not in raw and u.display_name not in raw
    assert "How does the TCP handshake work?" not in raw and "ids" not in t


def test_disagreement_is_flagged_on_the_topic(world):
    for i in range(3):
        ask(world, i, f"IPv4 address handshake length question {i}")
    t = world["c"].post(f"/classes/{world['cls']['id']}/topics/refresh", headers=world["lec"]).json()["topics"][0]
    assert t["disagreement_weeks"] == [1]


def test_mark_as_retaught_removes_the_topic_for_good(world):
    c, cid, lec = world["c"], world["cls"]["id"], world["lec"]
    for i in range(3):
        ask(world, i, f"How does the TCP handshake work, part {i}?")
    t = c.post(f"/classes/{cid}/topics/refresh", headers=lec).json()["topics"][0]
    assert c.post(f"/classes/{cid}/topics/{t['key']}/retaught", headers=lec).status_code == 200
    assert c.get(f"/classes/{cid}/topics", headers=lec).json()["topics"] == []
    assert c.post(f"/classes/{cid}/topics/refresh", headers=lec).json()["topics"] == []


def test_students_cannot_see_the_briefing(world):
    c, cid = world["c"], world["cls"]["id"]
    assert c.get(f"/classes/{cid}/topics", headers=world["st"][0]).status_code == 403
    assert c.post(f"/classes/{cid}/topics/refresh", headers=world["st"][0]).status_code == 403


def test_no_llm_call_below_the_floor(world):
    ask(world, 0, "How does the TCP handshake work?")
    world["c"].post(f"/classes/{world['cls']['id']}/topics/refresh", headers=world["lec"])
    assert TP.LLM.calls == 0


# ------------------------------------------------------------------ class overview (aggregates only)
def test_overview_shows_counts_and_disagreements_but_no_identities_or_notes(world, db):
    c, cid, lec = world["c"], world["cls"]["id"], world["lec"]
    v = c.get(f"/classes/{cid}/overview", headers=lec).json()
    assert v["students"] == 4
    w1, w2, w3 = v["weeks"]
    assert (w1["writers"], w1["participation"]) == (4, 100)
    assert (w2["writers"], w2["participation"]) == (1, 25)
    assert w3["writers"] == 0 and w3["points"] == 0
    assert w1["points"] > 0 and w1["withheld"] >= 1                 # FakeLLM's invented sentence was withheld
    assert [[x["students"] for x in g] for g in w1["disagreements"]] == [[3, 1]]
    assert v["trend"] == "falling" and v["least_captured"]["week"] == 2
    raw = json.dumps(v)
    assert "SYN-ACK" not in raw                                      # ordinary note content never reaches the lecturer
    for u in db.query(User).all():
        assert u.email not in raw and u.display_name not in raw
    assert "open_questions" in v


def test_rep_sees_overview_students_do_not_and_contribution_weeks_stay_hidden(world):
    c, cid, lec = world["c"], world["cls"]["id"], world["lec"]
    mem = c.get(f"/classes/{cid}/members", headers=lec).json()
    assert all("weeks_contributed" not in a for a in mem["active"])  # home students: never per-student data
    rep_id = mem["active"][0]["user_id"]
    assert c.post(f"/classes/{cid}/rep", json={"user_id": rep_id}, headers=lec).status_code == 200
    rep = next(h for h in world["st"] if c.get("/me", headers=h).json()["id"] == rep_id)
    other = next(h for h in world["st"] if h is not rep)
    v = c.get(f"/classes/{cid}/overview", headers=rep)
    assert v.status_code == 200 and "open_questions" not in v.json()
    assert c.get(f"/classes/{cid}/overview", headers=other).status_code == 403
    assert all("weeks_contributed" not in a for a in c.get(f"/classes/{cid}/members", headers=rep).json()["active"])


# ------------------------------------------------------------------ NoteGenie chats (22 Oct)
def test_chats_keep_questions_together_and_follow_ups_see_the_chat(world, db):
    c, cid, me, other = world["c"], world["cls"]["id"], world["st"][0], world["st"][1]
    seen = []
    llm = A.ENGINES[0]
    real = llm.json_obj

    def spy(prompt, **k):
        seen.append(prompt)
        return real(prompt, **k)
    llm.json_obj = spy
    first = c.post(f"/classes/{cid}/ask", json={"question": "How does the TCP handshake work?"}, headers=me).json()
    chat = first["chat_id"]
    second = c.post(f"/classes/{cid}/ask", json={"question": "And what about UDP handshake?", "chat_id": chat},
                    headers=me).json()
    assert second["chat_id"] == chat
    follow = [p for p in seen if "QUESTION from a student" in p][-1]
    assert "EARLIER CONVERSATION (for context only)" in follow and "Student: How does the TCP handshake work?" in follow
    assert "EARLIER CONVERSATION (for" not in [p for p in seen if "QUESTION from a student" in p][0]   # a new chat starts clean
    new = c.post(f"/classes/{cid}/ask", json={"question": "What does DNS do with domain names?"}, headers=me).json()
    assert new["chat_id"] != chat                                       # no chat_id -> a new chat
    lst = c.get("/me/chats", headers=me).json()
    assert [x["id"] for x in lst] == [new["chat_id"], chat]             # most recent first
    assert lst[1]["title"] == "How does the TCP handshake work?" and lst[1]["questions"] == 2
    v = c.get(f"/chats/{chat}", headers=me).json()
    assert [t["question"] for t in v["turns"]] == ["How does the TCP handshake work?", "And what about UDP handshake?"]
    # private: another student can't read, continue, rename or delete it
    assert c.get(f"/chats/{chat}", headers=other).status_code == 404
    assert c.post(f"/classes/{cid}/ask", json={"question": "hi there", "chat_id": chat}, headers=other).status_code == 404
    assert c.patch(f"/chats/{chat}", json={"title": "x"}, headers=other).status_code == 404
    assert c.get("/me/chats", headers=other).json() == []
    assert c.patch(f"/chats/{chat}", json={"title": "  TCP and UDP  "}, headers=me).json()["title"] == "TCP and UDP"
    assert c.delete(f"/chats/{chat}", headers=other).status_code == 404
    assert c.delete(f"/chats/{chat}", headers=me).status_code == 200
    assert [x["id"] for x in c.get("/me/chats", headers=me).json()] == [new["chat_id"]]
    from notesynth.db import AskLog
    assert db.query(AskLog).filter(AskLog.chat_id == chat).count() == 0     # its questions are gone too


def test_questions_from_before_chats_become_earlier_questions(world, db):
    from notesynth.db import AskLog
    c, cid, me = world["c"], world["cls"]["id"], world["st"][2]
    c.post(f"/classes/{cid}/ask", json={"question": "How many bits is an IPv4 address?"}, headers=me)
    c.post(f"/classes/{cid}/ask", json={"question": "How does the TCP handshake work?"}, headers=me)
    db.query(AskLog).update({"chat_id": None}); db.commit()             # as they were before 22 Oct
    from notesynth.db import AskChat
    db.query(AskChat).delete(); db.commit()
    lst = c.get("/me/chats", headers=me).json()
    assert len(lst) == 1 and lst[0]["title"] == "Earlier questions" and lst[0]["questions"] == 2
    assert len(c.get(f"/chats/{lst[0]['id']}", headers=me).json()["turns"]) == 2


def test_a_question_naming_a_week_uses_that_weeks_notes(world):
    """22 Oct: "what did we learn in week 2?" shares no words with the notes; that week's notes are sent anyway."""
    llm = A.ENGINES[0]
    seen, real = [], llm.json_obj
    llm.json_obj = lambda prompt, **k: (seen.append(prompt), real(prompt, **k))[1]
    ask(world, 0, "what did we learn in week 2?")
    sent = [p for p in seen if "QUESTION from a student" in p][0]
    assert "--- Week 2 ---" in sent and "DNS translates domain names into IP addresses." in sent

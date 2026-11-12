"""20 Oct: inappropriate questions are hidden automatically (class questions and live questions)."""
import pytest

from notesynth.services import moderation as M, questions as Q
from test_screens import w  # noqa: F401  (the shared class fixture)

BAD = ["what the fuck is TCP", "f*ck this", "f**k subnetting", "fu.ck", "f u c k this", "fuuuuck", "fuuck", "sh1t",
       "$hit lecture", "a$$hole", "this is bullshit", "motherfuckers", "s**t", "b*tch", "WTF",
       "babi punya soalan", "bodoh lah", "haram jadah", "cibai", "pukimak", "chutiya question", "khanki"]
FINE = ["What is a class?", "assignment due Friday", "Scunthorpe", "cocktail party", "Dickens novel", "shiitake",
        "how to assess", "analysis of KNN", "a BS degree in CS", "100 BC", "circuit breaker CB", "konek wifi",
        "glass bass pass", "therapist", "Hancock", "basement", "is this a stupid question", "what the hell is DNS",
        "damn this is hard", "5 * 3 = 15", "x**2 + y**2", "**bold** text", "cumulative", "documentation"]


@pytest.mark.parametrize("text", BAD)
def test_word_list_catches_disguised_profanity(text):
    assert M.has_bad_words(text)


@pytest.mark.parametrize("text", FINE)
def test_word_list_leaves_ordinary_questions_alone(text):
    assert not M.has_bad_words(text)


def test_class_question_hidden_for_others_not_for_asker(w):
    c, cid, lec, s0, s1 = w["c"], w["cls"]["id"], w["lec"], w["st"][0], w["st"][1]
    r = c.post(f"/classes/{cid}/questions", json={"text": "why is this shit so hard", "reword": False}, headers=s0).json()
    assert r["flagged"] is True
    ok = c.post(f"/classes/{cid}/questions", json={"text": "What is a socket?", "reword": False}, headers=s0).json()
    assert ok["flagged"] is False
    inbox = c.get(f"/classes/{cid}/questions", headers=lec).json()["open"]
    assert {q["question"]: q["flagged"] for q in inbox} == {"why is this shit so hard": True, "What is a socket?": False}
    mine = c.get(f"/classes/{cid}/questions", headers=s0).json()["mine"]
    assert any(q["flagged"] for q in mine)                      # the asker is told others see it hidden
    c.post(f"/questions/{r['id']}/reply", json={"text": "Practice helps.", "scope": "class"}, headers=lec)
    seen = c.get(f"/classes/{cid}/questions", headers=s1).json()["class_answers"]
    assert seen[0]["flagged"] is True and seen[0]["id"] == r["id"]


def test_deepseek_catches_insults_without_swear_words(w):
    c, cid, s0 = w["c"], w["cls"]["id"], w["st"][0]

    class Mod:
        def json_obj(self, prompt, **k):
            return {"inappropriate": "useless teacher" in prompt}
    old, Q.LLM, M.USE_LLM = Q.LLM, Mod(), True
    try:
        r = c.post(f"/classes/{cid}/questions", json={"text": "why are you such a useless teacher", "reword": False},
                   headers=s0).json()
        assert r["flagged"] is True
        r = c.post(f"/classes/{cid}/questions", json={"text": "Can you explain ARP again?", "reword": False},
                   headers=s0).json()
        assert r["flagged"] is False
    finally:
        Q.LLM, M.USE_LLM = old, False

    class Broken:
        def json_obj(self, prompt, **k):
            raise RuntimeError("no network")
    Q.LLM, M.USE_LLM = Broken(), True
    try:                                                         # the API failing never blocks a question
        r = c.post(f"/classes/{cid}/questions", json={"text": "what is NAT", "reword": False}, headers=s0)
        assert r.status_code == 200 and r.json()["flagged"] is False
    finally:
        Q.LLM, M.USE_LLM = old, False


def test_live_question_hidden_and_projector_never_shows_it(w):
    c, cid, lec, s0, s1 = w["c"], w["cls"]["id"], w["lec"], w["st"][0], w["st"][1]
    c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=lec)
    bad = c.post(f"/classes/{cid}/live/questions", json={"text": "this lecture is f*cking boring"}, headers=s0).json()
    assert bad["flagged"] is True
    c.post(f"/classes/{cid}/live/questions", json={"text": "What is a port?"}, headers=s1)
    rows = {q["text"]: q for q in c.get(f"/classes/{cid}/live", headers=s1).json()["questions"]}
    assert rows["this lecture is f*cking boring"]["flagged"] and not rows["What is a port?"]["flagged"]
    tok = c.get(f"/classes/{cid}/live", headers=lec).json()["screen_token"]
    scr = c.get(f"/live-screen/{tok}/data").json()
    assert "f*cking" not in str(scr) and any(q["flagged"] and q["text"] == "" for q in scr["questions"])
    assert c.post(f"/live/questions/{bad['id']}/vote", headers=s1).status_code == 200   # still votable once seen

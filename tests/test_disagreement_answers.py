"""3 Nov: the lecturer answers a disagreement in the class notes for the whole class."""
from sqlalchemy import select

from notesynth.db import ClaimUnit, Disagreement, Synthesis
from test_screens import w  # noqa: F401  (the shared class: a lecturer, three students, week 1 built)


def _plant_disagreement(db, w):
    """Make two students' statements in week 1's latest build disagree."""
    done = db.scalar(select(Synthesis).where(Synthesis.week_id == w["w1"], Synthesis.status == "done")
                     .order_by(Synthesis.version.desc()))
    units = list(db.scalars(select(ClaimUnit).where(ClaimUnit.synthesis_id == done.id)))
    a = next(u for u in units if "UDP" in u.text)
    b = next(u for u in units if "DNS" in u.text and u.author_id != a.author_id)
    db.add(Disagreement(synthesis_id=done.id, unit_a=a.id, unit_b=b.id, nli=0.9)); db.commit()


def _info(w):
    v = w["c"].get(f"/classes/{w['cls']['id']}/overview", headers=w["lec"]).json()
    row = next(r for r in v["weeks"] if r["week"] == 1)
    assert len(row["disagreements"]) == 1
    return row["disagreement_info"][0]


def test_lecturer_answers_a_disagreement_for_the_whole_class(w, db):
    _plant_disagreement(db, w)
    c, cid = w["c"], w["cls"]["id"]
    info = _info(w)
    assert info["answers"] == [] and info["key"].startswith("w1-")
    url = f"/classes/{cid}/disagreements/answer"
    body = {"week": 1, "key": info["key"], "text": "DNS is right: it translates names into addresses."}
    assert c.post(url, json={**body, "text": "   "}, headers=w["lec"]).status_code == 400       # empty is refused
    assert c.post(url, json=body, headers=w["st"][0]).status_code == 403                       # a student can't
    other = w["signup"]("lec2@apu.edu.my", "lecturer")
    assert c.post(url, json=body, headers=other).status_code in (403, 404)                     # nor another lecturer
    assert c.post(url, json={**body, "key": "w1-nope"}, headers=w["lec"]).status_code == 404
    r = c.post(url, json=body, headers=w["lec"])
    assert r.status_code == 200, r.text
    assert _info(w)["answers"] == [body["text"]]                                               # shown on the dashboard
    for s in w["st"]:                                                                           # every student sees it
        v = c.get(f"/classes/{cid}/questions", headers=s).json()
        ans = [x for x in v["class_answers"] if any(a["text"] == body["text"] for a in x["answers"])]
        assert len(ans) == 1 and "disagree" in ans[0]["question"]
        assert "asker" not in str(ans[0]) and not any(m.get("original") == ans[0]["question"] for m in v["mine"])
    # not in the lecturer's inbox of student questions, and it can't be reported or restricted
    qid = r.json()["id"]
    inbox = c.get(f"/classes/{cid}/questions", headers=w["lec"]).json()
    assert all(q["id"] != qid for k in ("open", "answered", "hidden") for q in inbox[k])
    assert c.post(f"/questions/{qid}/report", headers=w["lec"]).status_code == 400
    assert c.post(f"/questions/{qid}/restrict", json={"weeks": 1}, headers=w["lec"]).status_code == 400
    # a second answer to the same disagreement joins the first
    c.post(url, json={**body, "text": "Also see slide 12."}, headers=w["lec"])
    assert _info(w)["answers"] == [body["text"], "Also see slide 12."]

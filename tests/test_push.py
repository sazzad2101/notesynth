"""29 Oct: push notifications when live questions start."""
import json

from test_screens import w  # noqa: F401  (a class: lecturer + 3 students)


def sub(n):
    return {"endpoint": f"https://push.example.com/send/{n}", "keys": {"p256dh": "BPk" + "a" * 84, "auth": "x" * 22}}


def test_subscribe_and_the_class_is_told_when_live_starts(w, db, tmp_path, monkeypatch):
    from notesynth.services import live, push
    monkeypatch.setattr(push, "VAPID_FILE", tmp_path / "vapid.pem")
    c, cid, lec, (s0, s1, s2) = w["c"], w["cls"]["id"], w["lec"], w["st"]
    key = c.get("/push/key").json()["key"]
    assert len(key) == 87 and (tmp_path / "vapid.pem").exists()                  # P-256 public key, made once
    assert c.get("/push/key").json()["key"] == key
    assert c.post("/me/push", json={"subscription": sub(0), "origin": "http://localhost:8501"}, headers=s0).json() == {"devices": 1}
    c.post("/me/push", json={"subscription": sub(1), "origin": "https://abc.trycloudflare.com"}, headers=s1)
    c.post("/me/push", json={"subscription": sub(2)}, headers=s1)                # a second device
    c.post("/me/push", json={"subscription": sub(9)}, headers=lec)
    assert c.post("/me/push", json={"subscription": {"endpoint": "http://x"}}, headers=s2).status_code == 400
    sent = []

    def fake(info, payload):
        sent.append((info["endpoint"], json.loads(payload)))
        return 410 if info["endpoint"].endswith("/2") else 201                 # device 2 no longer exists
    monkeypatch.setattr(push, "SEND", fake)
    calls = []
    monkeypatch.setattr(live, "NOTIFY", lambda cid_, starter: calls.append(push.notify_live_started(db, cid_, starter)))
    c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=lec)
    assert sorted(e for e, _ in sent) == [sub(n)["endpoint"] for n in (0, 1, 2)]   # not the lecturer who started it
    assert calls[0] == {"sent": 2, "gone": 1, "devices": 3}
    p = dict(sent)[sub(1)["endpoint"]]
    assert p["title"] == "Live questions started" and "Networks" in p["body"]
    assert p["url"] == f"https://abc.trycloudflare.com/?p=live&c={cid}"           # back to the address they use
    assert c.get("/me/push", headers=s1).json() == {"devices": 1}                 # the dead device was removed
    c.post(f"/classes/{cid}/live/start", json={"no_week": True}, headers=lec)                             # already running: no second round
    assert len(calls) == 1
    assert c.post("/me/push/off", json={"endpoint": sub(0)["endpoint"]}, headers=s1).json() == {"devices": 1}  # not theirs
    assert c.post("/me/push/off", json={"endpoint": sub(0)["endpoint"]}, headers=s0).json() == {"devices": 0}

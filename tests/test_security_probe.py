"""
Security probe (5 Nov 2026): every API route, tried the way an intruder would.

  1. With no login at all - only the sign-in / sign-up pages and public helpers may answer.
  2. With a forged or expired token, or an MFA ticket instead of a login.
  3. As another student (same class and another class) and another lecturer, on every route that takes an id, using
     the ids of student A's private things (personal note, photo, imported file, NoteGenie chat, own question, own
     page, staff ID...). Nothing private may come back, and nothing may be changed.
"""
import io
import re

import jwt
import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from notesynth.api import main as API
from notesynth.config import JWT_SECRET
from notesynth.db import AskChat, Note, User
from notesynth.services import imports as IM
from test_build2 import png_bytes, world  # noqa: F401
from test_imports import long_pdf

# routes anyone may call without signing in (they only start or finish a sign-in, or show public pages)
PUBLIC = {
    ("GET", "/health"), ("POST", "/auth/signup"), ("POST", "/auth/signup/lecturer"), ("POST", "/auth/login"),
    ("POST", "/auth/login/2fa"), ("GET", "/auth/university"), ("POST", "/auth/exchange"), ("POST", "/auth/forgot"),
    ("POST", "/auth/reset"), ("GET", "/auth/reset/{token}"), ("POST", "/auth/verify"), ("GET", "/auth/verify/{token}"),
    ("POST", "/auth/verify/resend"), ("GET", "/push/key"), ("GET", "/present/{join_code}"),
    ("POST", "/passkey/login/options"), ("POST", "/passkey/login/verify"), ("GET", "/passkey/login"),
    ("POST", "/passkey/register/options"), ("POST", "/passkey/register/verify"), ("GET", "/passkey/setup/{token}"),
    ("GET", "/passkey/register"), ("GET", "/passkey"), ("GET", "/verify/{token}"), ("GET", "/reset/{token}"),
    ("GET", "/live-screen/{token}"),     # the projector page: an empty shell; its data needs the random screen token
    ("POST", "/auth/resend-verification"),
    ("POST", "/auth/verify-code"), ("POST", "/auth/resend-code"),   # 6 Nov: the emailed sign-up code
    ("GET", "/export/{token}"), ("POST", "/export/{token}"),     # 10 Nov: the emailed data-download link (random token)
}


def routes():
    out = []
    for r in API.app.routes:
        if isinstance(r, APIRoute):
            for m in r.methods - {"HEAD"}:
                out.append((m, r.path))
    return sorted(out)


def fill(path, ids):
    return re.sub(r"{(\w+)}", lambda m: str(ids.get(m.group(1), 1)), path)


_SCHEMA = None


def _example(sch, comp, depth=0):
    """A plausible value for a JSON schema (so the request gets past input checks and reaches the permission check)."""
    if "$ref" in sch:
        return _example(comp[sch["$ref"].split("/")[-1]], comp, depth + 1)
    for k in ("anyOf", "oneOf", "allOf"):
        if k in sch:
            opts = [o for o in sch[k] if o.get("type") != "null"] or sch[k]
            return _example(opts[0], comp, depth + 1)
    if "default" in sch and sch["default"] is not None:
        return sch["default"]
    if "enum" in sch:
        return sch["enum"][0]
    t = sch.get("type")
    if t == "object" or "properties" in sch:
        if depth > 4:
            return {}
        return {k: _example(v, comp, depth + 1) for k, v in (sch.get("properties") or {}).items()}
    if t == "array":
        return [_example(sch.get("items") or {}, comp, depth + 1)] if depth < 4 else []
    if t == "integer":
        return max(1, sch.get("minimum", 1))
    if t == "number":
        return 1
    if t == "boolean":
        return True
    return "Intruder was here"


def body_for(m, path):
    global _SCHEMA
    _SCHEMA = _SCHEMA or API.app.openapi()
    op = (_SCHEMA["paths"].get(path) or {}).get(m.lower()) or {}
    rb = (op.get("requestBody") or {}).get("content", {}).get("application/json")
    if not rb:
        return None
    return _example(rb["schema"], _SCHEMA.get("components", {}).get("schemas", {}))


def call(c, m, url, h=None, path=None):
    body = body_for(m, path) if path and m in ("POST", "PUT", "PATCH", "DELETE") else None
    if body is None and m in ("POST", "PUT", "PATCH"):
        body = {}
    return c.request(m, url, headers=h or {}, json=body) if body is not None else c.request(m, url, headers=h or {})


@pytest.fixture
def setup(world, db, monkeypatch, tmp_path):
    from notesynth.services import uploads as UP
    monkeypatch.setattr(IM, "UPLOAD_DIR", tmp_path / "up2")
    monkeypatch.setattr(IM, "RUN", lambda i: None)
    c, a, b, lec, cls = world["c"], world["a"], world["b"], world["lec"], world["cls"]
    wk = cls["weeks"][0]["id"]
    # student A's private things
    c.put(f"/weeks/{wk}/note", json={"text": "A's private page. My secret line."}, headers=a)
    pn = c.post("/me/personal-notes", json={"title": "Diary", "body": "A's diary"}, headers=a).json()
    up = c.post(f"/weeks/{wk}/uploads", files={"file": ("p.png", png_bytes(), "image/png")}, headers=a).json()
    imp = c.post(f"/weeks/{wk}/uploads", files={"file": ("n.pdf", long_pdf(), "application/pdf")}, headers=a).json()["import"]
    q = c.post(f"/classes/{cls['id']}/questions", json={"text": "A asks something", "reword": False}, headers=a).json()
    aid = db.query(User).filter(User.email == "a@mail.apu.edu.my").one().id
    chat = AskChat(user_id=aid, class_id=cls["id"], title="A's chat"); db.add(chat); db.commit()
    note_id = db.query(Note).filter(Note.author_id == aid).first().id
    # an outsider: a student of another class, and another (approved) lecturer
    lec2 = world.get("lec2")
    from signup_helper import post_signup
    r = post_signup(c, {"email": "lec2@apu.edu.my", "name": "L2", "password": "password123", "role": "lecturer"})
    db.query(User).filter(User.email == "lec2@apu.edu.my").update({"lecturer_status": "approved"}); db.commit()
    lec2 = {"Authorization": f"Bearer {r.json()['token']}"}
    other = c.post("/classes", json={"code": "Z9", "name": "Other", "weeks": 2}, headers=lec2).json()
    r = post_signup(c, {"email": "z@mail.apu.edu.my", "name": "Z", "password": "password123"})
    z = {"Authorization": f"Bearer {r.json()['token']}"}
    c.post("/classes/join", json={"join_code": other["join_code"]}, headers=z)
    ids = {"class_id": cls["id"], "week_id": wk, "note_id": note_id, "upload_id": up["id"], "import_id": imp["id"],
           "chat_id": chat.id, "question_id": q["id"], "user_id": aid, "page": 1, "lecturer_id": aid,
           "report_id": 1, "topic_id": 1, "task_id": 1, "restriction_id": 1, "claim_id": 1, "passkey_id": 1,
           "inst_id": 1, "key": 1, "domain": "x.edu", "token": "x", "join_code": cls["join_code"]}
    secrets = ["My secret line", "A's diary", "A's chat", "A asks something"]
    lec2_id = db.query(User).filter(User.email == "lec2@apu.edu.my").one().id
    return {"c": c, "a": a, "b": b, "z": z, "lec2": lec2, "lec2_id": lec2_id, "ids": ids, "secrets": secrets, "db": db, "aid": aid,
            "pn": pn["id"]}


def test_nothing_answers_without_a_login(setup):
    c, ids = setup["c"], setup["ids"]
    leaks = []
    for m, p in routes():
        if (m, p) in PUBLIC or p.startswith(("/docs", "/openapi", "/redoc")):
            continue
        r = call(c, m, fill(p, ids), path=p)
        if r.status_code < 400:
            leaks.append((m, p, r.status_code))
    assert leaks == []


def test_forged_tokens_are_refused(setup):
    c = setup["c"]
    aid = setup["aid"]
    forged = jwt.encode({"sub": str(aid), "typ": "access", "exp": 9999999999}, "guessed-secret", algorithm="HS256")
    none_alg = jwt.encode({"sub": str(aid), "typ": "access"}, key=None, algorithm="none") if hasattr(jwt, "encode") else ""
    mfa = jwt.encode({"sub": str(aid), "typ": "mfa", "exp": 9999999999}, JWT_SECRET, algorithm="HS256")
    expired = jwt.encode({"sub": str(aid), "typ": "access", "exp": 1}, JWT_SECRET, algorithm="HS256")
    for t in (forged, none_alg, mfa, expired, "garbage"):
        assert c.get("/me", headers={"Authorization": f"Bearer {t}"}).status_code in (401, 403)


def test_nobody_else_reaches_student_as_private_things(setup):
    """Every route with an id, called by a classmate, a student of another class and another lecturer, with student
    A's ids: no response may contain A's private text, and nothing of A's may change."""
    c, ids, secrets = setup["c"], setup["ids"], setup["secrets"]
    leaks = []
    for who in ("b", "z", "lec2"):
        h = setup[who]
        for m, p in routes():
            if "{" not in p or (m, p) in PUBLIC:
                continue
            if m == "GET":
                r = call(c, m, fill(p, ids), h)
                shared = who == "b" and p.endswith("/synthesis")    # a classmate's notes ARE merged into the class notes
                if r.status_code < 400 and any(s in r.text for s in secrets if not (shared and s == "My secret line")):
                    leaks.append((who, m, p))
    assert leaks == []
    # the private things are all still there and unchanged after every write attempt below
    bad = []
    for who in ("b", "z", "lec2"):
        h = setup[who]
        for m, p in routes():
            if "{" not in p or m == "GET" or (m, p) in PUBLIC:
                continue
            r = call(c, m, fill(p, ids), h, path=p)
            if r.status_code == 422:
                bad.append((who, m, p))
    a = setup["a"]
    assert "My secret line" in c.get(f"/weeks/{ids['week_id']}/note", headers=a).json()["text"]
    assert c.get(f"/me/personal-notes/{setup['pn']}", headers=a).json()["body"] == "A's diary"
    assert c.get(f"/uploads/{ids['upload_id']}/file", headers=a).status_code == 200
    assert c.get(f"/imports/{ids['import_id']}", headers=a).json()["status"] == "sorting"
    assert c.get(f"/chats/{ids['chat_id']}", headers=a).status_code == 200
    mine = c.get(f"/classes/{ids['class_id']}/questions", headers=a).json()["mine"]
    assert any(q["original"] == "A asks something" for q in mine)
    # the one write that takes a file: nobody else can add a file to A's page
    for who in ("z", "lec2"):
        r = c.post(f"/weeks/{ids['week_id']}/uploads", files={"file": ("x.png", png_bytes(), "image/png")}, headers=setup[who])
        assert r.status_code in (403, 404), (who, r.status_code)
    assert bad == [("b", "POST", "/weeks/{week_id}/uploads"), ("z", "POST", "/weeks/{week_id}/uploads"),
                   ("lec2", "POST", "/weeks/{week_id}/uploads")], bad


def test_staff_id_photos_stay_private(setup):
    """A lecturer's staff ID photo: only the admin or an approved colleague at the same university - never students."""
    c, lid = setup["c"], setup["lec2_id"]
    for who in ("a", "b", "z"):
        assert c.get(f"/lecturer-requests/{lid}/staff-id", headers=setup[who]).status_code in (403, 404), who
    assert c.get(f"/lecturer-requests/{lid}/staff-id").status_code in (401, 403)

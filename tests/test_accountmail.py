"""Email confirmation, forgot password, change password, profile picture."""
import io
import re

import pytest
from fastapi.testclient import TestClient

from notesynth import config
from notesynth.api import main as API
from notesynth.db import EmailToken, Institution, User
from notesynth.services import mailer


@pytest.fixture
def c(db, tmp_path, monkeypatch):
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    mailer.SENT.clear()
    from notesynth.services import avatars
    monkeypatch.setattr(avatars, "UPLOAD_DIR", tmp_path)
    return TestClient(API.app)


def signup(c, email="a@mail.apu.edu.my", pw="password123"):
    return c.post("/auth/signup", json={"email": email, "name": "Ana", "password": pw})


def link_token(kind):
    to, subject, text = mailer.SENT[-1]
    return re.search(rf"\?{kind}=([\w-]+)", text).group(1)


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


def test_signup_sends_a_confirmation_link_and_the_link_confirms(c, db):
    r = signup(c).json()
    assert r["user"]["email_verified"] is False and "dev_link" not in r
    assert "Confirm your email" in mailer.SENT[-1][1]
    tok = link_token("verify")
    v = c.post("/auth/verify", json={"token": tok}).json()
    assert v["verified"] and v["user"]["email_verified"] is True
    assert c.post("/auth/verify", json={"token": tok}).status_code == 400          # works once


def test_required_confirmation_blocks_sign_in_until_confirmed(c, monkeypatch):
    monkeypatch.setattr(API, "REQUIRE_EMAIL_VERIFICATION", True)
    monkeypatch.setattr(config, "REQUIRE_EMAIL_VERIFICATION", True)
    r = signup(c).json()
    assert r.get("verify_required") and "token" not in r
    bad = c.post("/auth/login", json={"email": "a@mail.apu.edu.my", "password": "password123"})
    assert bad.status_code == 403 and "Confirm your email" in bad.text
    assert c.post("/auth/resend-verification", json={"email": "a@mail.apu.edu.my"}).json()["sent"]
    c.post("/auth/verify", json={"token": link_token("verify")})
    assert c.post("/auth/login", json={"email": "a@mail.apu.edu.my", "password": "password123"}).status_code == 200


def test_forgot_password_end_to_end_and_old_sign_ins_stop_working(c, db):
    old = signup(c).json()["token"]
    n = len(mailer.SENT)
    same = c.post("/auth/forgot", json={"email": "nobody@mail.apu.edu.my"}).json()
    assert same == {"sent": True} and len(mailer.SENT) == n                       # no hint the account doesn't exist
    assert c.post("/auth/forgot", json={"email": "a@mail.apu.edu.my"}).json() == {"sent": True}
    tok = link_token("reset")
    assert c.get(f"/auth/reset/{tok}").json()["email"] == "a@mail.apu.edu.my"
    assert c.post("/auth/reset", json={"token": tok, "password": "short"}).status_code == 400
    assert c.post("/auth/reset", json={"token": tok, "password": "newpassword9"}).json()["ok"]
    assert c.post("/auth/reset", json={"token": tok, "password": "another999"}).status_code == 400   # once only
    assert c.post("/auth/login", json={"email": "a@mail.apu.edu.my", "password": "password123"}).status_code == 403
    assert c.post("/auth/login", json={"email": "a@mail.apu.edu.my", "password": "newpassword9"}).status_code == 200
    assert c.get("/me", headers=H(old)).status_code == 403                         # signed out everywhere
    stored = [t.token_hash for t in db.query(EmailToken).all()]
    assert tok not in stored                                                         # only hashes are kept


def test_expired_link_and_rate_limit(c, db):
    signup(c)
    for _ in range(3):
        c.post("/auth/forgot", json={"email": "a@mail.apu.edu.my"})
    n = len(mailer.SENT)
    c.post("/auth/forgot", json={"email": "a@mail.apu.edu.my"})
    assert len(mailer.SENT) == n                                                     # 3 per hour
    tok = link_token("reset")
    from datetime import timedelta
    from notesynth.db import now
    for t in db.query(EmailToken).all():
        t.expires_at = now() - timedelta(minutes=1)
    db.commit()
    assert c.get(f"/auth/reset/{tok}").status_code == 400


def test_links_are_only_shown_in_local_test_mode(c, monkeypatch):
    signup(c)
    monkeypatch.setattr(config, "DEV_SHOW_EMAIL_LINKS", True)
    r = c.post("/auth/forgot", json={"email": "a@mail.apu.edu.my"}).json()
    assert r["dev_link"].startswith(config.UI_URL) and "?reset=" in r["dev_link"]


def test_change_password(c):
    tok = signup(c).json()["token"]
    assert c.post("/me/password", json={"current": "wrongpass1", "new": "newpassword9"}, headers=H(tok)).status_code == 403
    r = c.post("/me/password", json={"current": "password123", "new": "newpassword9"}, headers=H(tok)).json()
    assert c.get("/me", headers=H(r["token"])).status_code == 200                  # this browser stays signed in
    assert c.get("/me", headers=H(tok)).status_code == 403                         # older sign-ins end


def test_profile_picture(c):
    from PIL import Image
    tok = signup(c).json()["token"]
    buf = io.BytesIO(); Image.new("RGB", (900, 500), "red").save(buf, "PNG")
    r = c.put("/me/avatar", files={"file": ("me.png", buf.getvalue(), "image/png")}, headers=H(tok)).json()
    assert r["has_avatar"] and c.get("/me", headers=H(tok)).json()["has_avatar"]
    img = Image.open(io.BytesIO(c.get("/me/avatar", headers=H(tok)).content))
    assert img.size == (256, 256) and img.format == "JPEG"
    bad = c.put("/me/avatar", files={"file": ("x.png", b"not an image", "image/png")}, headers=H(tok))
    assert bad.status_code == 400
    c.delete("/me/avatar", headers=H(tok))
    assert c.get("/me/avatar", headers=H(tok)).status_code == 404

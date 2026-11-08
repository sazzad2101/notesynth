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


def sent_code():
    to, subject, text = mailer.SENT[-1]
    return re.search(r"\b(\d{6})\b", subject).group(1)


@pytest.fixture
def codes_on(monkeypatch):
    """The real server: sign-up needs the 6-digit code from the email (6 Nov)."""
    monkeypatch.setattr(API, "REQUIRE_EMAIL_VERIFICATION", True)
    monkeypatch.setattr(config, "REQUIRE_EMAIL_VERIFICATION", True)


def test_without_codes_sign_up_opens_straight_away_and_sends_nothing(c):
    n = len(mailer.SENT)
    r = signup(c).json()
    assert r["token"] and not r.get("verify_required")
    assert len(mailer.SENT) == n
    assert c.get("/health").json()["email_codes"] is False


def test_sign_up_stops_at_the_code_and_the_right_code_signs_in(c, codes_on):
    assert c.get("/health").json()["email_codes"] is True
    r = signup(c).json()
    assert r.get("verify_required") and "token" not in r and "dev_code" not in r
    to, subject, text = mailer.SENT[-1]
    assert to == "a@mail.apu.edu.my" and "is your NoteSynth code" in subject and sent_code() in text
    v = c.post("/auth/verify-code", json={"email": "a@mail.apu.edu.my", "code": sent_code()}).json()
    assert v["verified"] and v["token"] and v["user"]["email_verified"] is True
    assert c.post("/auth/login", json={"email": "a@mail.apu.edu.my", "password": "password123"}).json()["token"]


def test_a_code_works_once_and_a_wrong_one_is_refused(c, db, codes_on):
    signup(c)
    good = sent_code()
    bad = "000000" if good != "000000" else "111111"
    r = c.post("/auth/verify-code", json={"email": "a@mail.apu.edu.my", "code": bad})
    assert r.status_code == 400 and "isn't right" in r.text
    assert c.post("/auth/verify-code", json={"email": "a@mail.apu.edu.my", "code": f" {good[:3]} {good[3:]} "}).status_code == 200
    from notesynth.db import EmailToken as T
    assert all(t.used_at for t in db.query(T).filter(T.purpose == "code"))


def test_five_wrong_codes_cancel_it(c, codes_on):
    signup(c)
    good = sent_code()
    wrong = [f"{(int(good) + k) % 10 ** 6:06d}" for k in range(1, 6)]
    for w in wrong:
        r = c.post("/auth/verify-code", json={"email": "a@mail.apu.edu.my", "code": w})
    assert "no longer works" in r.text
    assert c.post("/auth/verify-code", json={"email": "a@mail.apu.edu.my", "code": good}).status_code == 400
    c.post("/auth/resend-code", json={"email": "a@mail.apu.edu.my"})            # a new code starts afresh
    assert c.post("/auth/verify-code", json={"email": "a@mail.apu.edu.my", "code": sent_code()}).status_code == 200


def test_expired_and_replaced_codes_stop_working(c, db, codes_on):
    signup(c)
    first = sent_code()
    c.post("/auth/resend-code", json={"email": "a@mail.apu.edu.my"})
    second = sent_code()
    if first != second:
        assert c.post("/auth/verify-code", json={"email": "a@mail.apu.edu.my", "code": first}).status_code == 400
    from datetime import timedelta
    from notesynth.db import EmailToken as T, now
    for t in db.query(T).filter(T.purpose == "code"):
        t.expires_at = now() - timedelta(minutes=1)
    db.commit()
    r = c.post("/auth/verify-code", json={"email": "a@mail.apu.edu.my", "code": second})
    assert r.status_code == 400 and "expired" in r.text


def test_signing_in_unconfirmed_goes_to_the_code_page(c, codes_on):
    signup(c)
    n = len(mailer.SENT)
    r = c.post("/auth/login", json={"email": "a@mail.apu.edu.my", "password": "password123"}).json()
    assert r.get("verify_required") and "token" not in r
    assert len(mailer.SENT) == n                       # the code from sign-up is still valid: no second email
    bad = c.post("/auth/login", json={"email": "a@mail.apu.edu.my", "password": "nope"})
    assert bad.status_code == 403                      # a wrong password never reaches the code page


def test_codes_for_unknown_or_confirmed_addresses_give_nothing_away(c, codes_on):
    assert c.post("/auth/resend-code", json={"email": "nobody@mail.apu.edu.my"}).json() == {"sent": True}
    r = c.post("/auth/verify-code", json={"email": "nobody@mail.apu.edu.my", "code": "123456"})
    assert r.status_code == 400


def test_the_code_is_only_shown_in_local_test_mode(c, codes_on, monkeypatch):
    monkeypatch.setattr(config, "DEV_SHOW_EMAIL_LINKS", True)
    r = signup(c).json()
    assert r["dev_code"] == sent_code()


def test_old_confirmation_links_still_work(c, db):
    from notesynth.db import User
    signup(c)
    u = db.query(User).filter(User.email == "a@mail.apu.edu.my").one()
    from notesynth.services import accountmail as AM
    AM.send_verification(db, u)
    v = c.post("/auth/verify", json={"token": link_token("verify")}).json()
    assert v["verified"] and v["user"]["email_verified"] is True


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

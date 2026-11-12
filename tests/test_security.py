"""Account security: authenticator-app 2FA (RFC 6238), recovery codes, passkeys (WebAuthn),
plus the full-screen join page and automatic class-notes updates."""
import base64
import hashlib
import json
import os
import time

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from notesynth.api import main as API
from notesynth.db import Institution, User
from notesynth.services import security as SEC, synthesis as S
from signup_helper import post_signup


# ---------------------------------------------------------------- RFC 6238 test vectors (Appendix B, SHA-1)
@pytest.mark.parametrize("t,expected", [(59, "94287082"), (1111111109, "07081804"), (1111111111, "14050471"),
                                        (1234567890, "89005924"), (2000000000, "69279037"), (20000000000, "65353130")])
def test_totp_matches_rfc6238(t, expected):
    secret = base64.b32encode(b"12345678901234567890").decode()
    assert SEC.totp(secret, at=t, digits=8) == expected


# ---------------------------------------------------------------- fixtures
@pytest.fixture
def client(db):
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    API.RUN_BUILD = S.build
    return TestClient(API.app)


def signup(c, email="a@mail.apu.edu.my", role="student"):
    r = post_signup(c, {"email": email, "name": "A", "password": "password123", "role": role})
    return {"Authorization": f"Bearer {r.json()['token']}"}


# ---------------------------------------------------------------- 2FA
def turn_on_2fa(c, h):
    secret = c.post("/me/2fa/start", headers=h).json()["secret"]
    codes = c.post("/me/2fa/confirm", json={"code": SEC.totp(secret)}, headers=h).json()["recovery_codes"]
    return secret, codes


def test_2fa_setup_and_two_step_login(client):
    c = client
    h = signup(c)
    assert c.post("/me/2fa/confirm", json={"code": "000000"}, headers=h).status_code == 400   # not started
    secret, codes = turn_on_2fa(c, h)
    assert len(codes) == 8 and c.get("/me/security", headers=h).json()["totp_enabled"]
    r = c.post("/auth/login", json={"email": "a@mail.apu.edu.my", "password": "password123"}).json()
    assert r["mfa_required"] and "token" not in r
    ticket = r["ticket"]
    assert c.get("/me", headers={"Authorization": f"Bearer {ticket}"}).status_code == 403    # a ticket is not a login
    assert c.post("/auth/login/2fa", json={"ticket": ticket, "code": "123456"}).status_code == 403
    nxt = SEC.totp(secret, at=time.time() + 30)          # the confirm step used the current code
    ok = c.post("/auth/login/2fa", json={"ticket": ticket, "code": nxt})
    assert ok.status_code == 200 and ok.json()["token"]
    assert c.post("/auth/login/2fa", json={"ticket": ticket, "code": nxt}).status_code == 403  # no replay


def test_recovery_code_works_once_and_2fa_can_be_turned_off(client):
    c = client
    h = signup(c)
    secret, codes = turn_on_2fa(c, h)
    ticket = c.post("/auth/login", json={"email": "a@mail.apu.edu.my", "password": "password123"}).json()["ticket"]
    assert c.post("/auth/login/2fa", json={"ticket": ticket, "code": codes[0].lower()}).status_code == 200
    assert c.post("/auth/login/2fa", json={"ticket": ticket, "code": codes[0]}).status_code == 403
    assert c.get("/me/security", headers=h).json()["recovery_codes_left"] == 7
    assert c.post("/me/2fa/disable", json={"code": "999999"}, headers=h).status_code == 403
    assert c.post("/me/2fa/disable", json={"code": codes[1]}, headers=h).status_code == 200
    assert "token" in c.post("/auth/login", json={"email": "a@mail.apu.edu.my", "password": "password123"}).json()


def test_totp_secret_is_stored_encrypted(client, db):
    c = client
    h = signup(c)
    secret = c.post("/me/2fa/start", headers=h).json()["secret"]
    from notesynth.db import TotpSecret
    row = db.query(TotpSecret).one()
    assert secret not in row.secret_enc


# ---------------------------------------------------------------- passkeys with a software authenticator
def b64u(b): return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


class SoftAuthenticator:
    """Acts like Touch ID: makes a P-256 key pair, signs challenges. Attestation 'none'."""
    def __init__(self, rp_id="localhost", origin="http://localhost:8000"):
        self.key, self.cred_id, self.count = ec.generate_private_key(ec.SECP256R1()), os.urandom(16), 0
        self.rp_hash, self.origin, self.user_handle = hashlib.sha256(rp_id.encode()).digest(), origin, b""

    def create(self, options):
        self.user_handle = base64.urlsafe_b64decode(options["user"]["id"] + "==")
        cd = json.dumps({"type": "webauthn.create", "challenge": options["challenge"], "origin": self.origin,
                         "crossOrigin": False}).encode()
        n = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
        auth = (self.rp_hash + bytes([0x45]) + self.count.to_bytes(4, "big") + bytes(16)
                + len(self.cred_id).to_bytes(2, "big") + self.cred_id + cose)
        att = cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": auth})
        return {"id": b64u(self.cred_id), "rawId": b64u(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64u(cd), "attestationObject": b64u(att), "transports": ["internal"]},
                "clientExtensionResults": {}}

    def get(self, options):
        self.count += 1
        cd = json.dumps({"type": "webauthn.get", "challenge": options["challenge"], "origin": self.origin,
                         "crossOrigin": False}).encode()
        auth = self.rp_hash + bytes([0x05]) + self.count.to_bytes(4, "big")
        sig = self.key.sign(auth + hashlib.sha256(cd).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64u(self.cred_id), "rawId": b64u(self.cred_id), "type": "public-key",
                "response": {"clientDataJSON": b64u(cd), "authenticatorData": b64u(auth), "signature": b64u(sig),
                             "userHandle": b64u(self.user_handle)}, "clientExtensionResults": {}}


def add_passkey(c, h, dev, name="Test Mac"):
    url = c.post("/me/passkeys/link", headers=h).json()["url"]
    code = url.split("code=")[1]
    assert c.get(f"/passkey/register?code={code}").status_code == 200
    o = c.post("/passkey/register/options", json={"code": code}).json()
    r = c.post("/passkey/register/verify", json={"code": code, "challenge_id": o["challenge_id"],
                                                  "credential": dev.create(o["options"]), "name": name})
    return code, r


def test_passkey_register_and_sign_in(client):
    c = client
    h = signup(c)
    dev = SoftAuthenticator()
    code, r = add_passkey(c, h, dev)
    assert r.status_code == 200, r.text
    assert c.post("/passkey/register/options", json={"code": code}).status_code == 403     # link used up
    assert [p["name"] for p in c.get("/me/security", headers=h).json()["passkeys"]] == ["Test Mac"]
    assert c.get("/passkey/login").status_code == 200
    o = c.post("/passkey/login/options").json()
    v = c.post("/passkey/login/verify", json={"challenge_id": o["challenge_id"], "credential": dev.get(o["options"])})
    assert v.status_code == 200, v.text
    login_code = v.json()["redirect"].split("login=")[1]
    tok = c.post("/auth/exchange", json={"code": login_code}).json()["token"]
    assert c.get("/me", headers={"Authorization": f"Bearer {tok}"}).json()["email"] == "a@mail.apu.edu.my"
    assert c.post("/auth/exchange", json={"code": login_code}).status_code == 403           # single use
    again = c.post("/passkey/login/verify", json={"challenge_id": o["challenge_id"], "credential": dev.get(o["options"])})
    assert again.status_code == 403                                                          # challenge used up


def test_passkey_from_wrong_site_is_rejected(client):
    c = client
    h = signup(c)
    phishing = SoftAuthenticator(origin="http://evil.example")
    _, r = add_passkey(c, h, phishing)
    assert r.status_code == 400


def test_passkey_sign_in_skips_2fa_and_unknown_passkey_fails(client):
    c = client
    h = signup(c)
    turn_on_2fa(c, h)
    dev = SoftAuthenticator()
    assert add_passkey(c, h, dev)[1].status_code == 200
    o = c.post("/passkey/login/options").json()
    assert c.post("/passkey/login/verify", json={"challenge_id": o["challenge_id"],
                                                 "credential": dev.get(o["options"])}).status_code == 200
    stranger = SoftAuthenticator()
    o = c.post("/passkey/login/options").json()
    assert c.post("/passkey/login/verify", json={"challenge_id": o["challenge_id"],
                                                 "credential": stranger.get(o["options"])}).status_code == 403


def test_remove_passkey(client):
    c = client
    h = signup(c)
    add_passkey(c, h, SoftAuthenticator())
    pid = c.get("/me/security", headers=h).json()["passkeys"][0]["id"]
    assert c.delete(f"/me/passkeys/{pid}", headers=h).status_code == 200
    assert c.get("/me/security", headers=h).json()["passkeys"] == []


# ---------------------------------------------------------------- full-screen join code, automatic updates
def make_class_with_students(c, db):
    lec = signup(c, "lec@apu.edu.my", "lecturer")
    db.query(User).filter(User.email == "lec@apu.edu.my").update({"lecturer_status": "approved"}); db.commit()
    cls = c.post("/classes", json={"code": "C1", "name": "Networks", "weeks": 2}, headers=lec).json()
    a, b = signup(c, "a@mail.apu.edu.my"), signup(c, "b@mail.apu.edu.my")
    for h in (a, b):
        c.post("/classes/join", json={"join_code": cls["join_code"]}, headers=h)
    for p in c.get(f"/classes/{cls['id']}/members", headers=lec).json()["pending"]:
        c.post(f"/classes/{cls['id']}/members/{p['user_id']}/decide", json={"approve": True}, headers=lec)
    return lec, cls, a, b


def test_present_page_is_full_screen_with_qr(client, db):
    lec, cls, a, b = make_class_with_students(client, db)
    r = client.get(f"/present/{cls['join_code']}")
    assert r.status_code == 200 and cls["join_code"] in r.text and "<svg" in r.text and "requestFullscreen" in r.text
    assert client.get("/present/ZZ-ZZZZ").status_code == 404


def test_class_notes_update_automatically_and_button_checks_for_changes(client, db):
    c = client
    lec, cls, a, b = make_class_with_students(c, db)
    wk = cls["weeks"][0]["id"]
    c.put(f"/weeks/{wk}/note", json={"text": "A MAC address is 48 bits long."}, headers=a)
    assert c.post("/me/refresh", headers=b).json()["started"] == 1          # sign-in brings it up to date
    assert c.get(f"/weeks/{wk}/synthesis", headers=b).json()["version"] == 1
    assert c.get(f"/weeks/{wk}/synthesis", headers=b).json()["version"] == 1  # nothing changed: no rebuild
    assert c.post(f"/weeks/{wk}/synthesis", headers=b).json()["status"] == "up-to-date"
    c.put(f"/weeks/{wk}/note", json={"text": "A hub repeats bits out of every port."}, headers=b)
    assert c.post(f"/weeks/{wk}/synthesis", headers=a).json()["status"] in ("queued", "done")   # button: changes found
    v = c.get(f"/weeks/{wk}/synthesis", headers=a).json()
    assert v["version"] == 2 and v["contributors"] == 2
    c.put(f"/weeks/{wk}/note", json={"text": "A MAC address is 48 bits long. Hubs repeat bits."}, headers=a)
    assert c.get(f"/weeks/{wk}/synthesis", headers=b).json()["version"] == 3   # opening the week updates it
    assert c.post("/me/refresh", headers=a).json()["started"] == 0


# ---------------------------------------------------------------- personal look (18 Oct)
def test_prefs_default_change_validate_reset(client):
    c = client
    h = signup(c)
    p = c.get("/me/prefs", headers=h).json()
    assert (p["app_font"], p["note_font"], p["accent"], p["dark"]) == ("cormorant", "atkinson", "graphite", False)
    assert c.put("/me/prefs", json={"accent": "sky"}, headers=h).json()["accent"] == "sky"
    assert c.get("/me/prefs", headers=h).json()["app_font"] == "cormorant"                 # untouched
    assert c.put("/me/prefs", json={"app_font": "comic-sans"}, headers=h).status_code == 400
    assert c.put("/me/prefs", json={"dark": True}, headers=h).json()["dark"] is True
    r = c.delete("/me/prefs", headers=h).json()
    assert r["accent"] == "graphite" and r["dark"] is True                                    # reset keeps light/dark


def test_page_style_is_per_student_and_per_class(client, db):
    c = client
    lec, cls, a, b = make_class_with_students(c, db)
    assert c.get(f"/classes/{cls['id']}/page-style", headers=a).json()["style"] == "plain"
    assert c.put(f"/classes/{cls['id']}/page-style", json={"style": "ruled"}, headers=a).json()["style"] == "ruled"
    assert c.get(f"/classes/{cls['id']}/page-style", headers=b).json()["style"] == "plain"   # classmate unaffected
    assert c.put(f"/classes/{cls['id']}/page-style", json={"style": "papyrus"}, headers=a).status_code == 400
    assert c.put(f"/classes/{cls['id']}/page-style", json={"style": "ruled"}, headers=lec).status_code == 404


def test_design_switch_turns_everything_off(tmp_path, monkeypatch):
    from notesynth import design as DS
    from notesynth.ui import look
    f = tmp_path / "design.toml"
    monkeypatch.setattr(DS, "DESIGN_FILE", f)
    f.write_text('preset = "new"\n')
    css = look.app_css({})
    assert "Cormorant Garamond" in css and "ns-note" in css and "ns-margin" in look.page_css("ruled")
    green = look.app_css({"accent": "green"})
    assert "--ns-side:#e8eeea" in green and "--ns-accent:#2f6150" in green                   # whole app tinted
    dark = look.app_css({"accent": "green", "dark": True})
    assert "--ns-bg:#000000" in dark and "--ns-side:#000000" in dark and "--ns-accent:#4ea889" in dark
    f.write_text('preset = "original"\n')
    assert look.app_css({"app_font": "quintessential"}) == "" and look.page_css("ruled") == ""
    f.write_text("this is not toml [[[")
    assert DS.preset() == "glass"                                                             # broken file: safe default


def test_injected_css_has_no_blank_lines():
    """Streamlit's markdown ends an HTML block at a blank line and drops the rest of the CSS."""
    from notesynth.ui import look
    for prefs in ({}, {"accent": "sky", "dark": True, "app_font": "original", "note_font": "original"}):
        assert "\n\n" not in look.app_css(prefs)
    for style in ("plain", "ruled", "legal", "engineering"):
        assert "\n\n" not in look.page_css(style)

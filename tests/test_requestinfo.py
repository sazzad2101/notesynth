"""Account emails say where the request came from (6 Nov 2026): time in UTC, IP address, device, approximate
location and a small OpenStreetMap picture. Uses stand-ins - no real lookups or map downloads."""
import email
import io
import re
from datetime import datetime, timezone

import pytest
from PIL import Image

from notesynth import config
from notesynth.services import mailer, requestinfo as RI

CHROME_MAC = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/141.0.0.0 Safari/537.36")
SAFARI_IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
                 "Version/18.1 Mobile/15E148 Safari/604.1")
EDGE_WIN = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 "
            "Safari/537.36 Edg/141.0.0.0")
FIREFOX_ANDROID = "Mozilla/5.0 (Android 15; Mobile; rv:132.0) Gecko/132.0 Firefox/132.0"


def test_devices_are_named_in_plain_words():
    assert RI.device_from_ua(CHROME_MAC) == "Chrome 141 on macOS"
    assert RI.device_from_ua(SAFARI_IPHONE) == "Safari 18 on iPhone (iOS)"
    assert RI.device_from_ua(EDGE_WIN) == "Edge 141 on Windows"
    assert RI.device_from_ua(FIREFOX_ANDROID) == "Firefox 132 on Android 15"
    assert RI.device_from_ua("curl/8.5.0") == "A program"
    assert RI.device_from_ua("") == "Unknown device"


def test_time_is_exact_and_says_utc():
    t = datetime(2026, 11, 6, 14, 3, 27, tzinfo=timezone.utc)
    assert RI.utc_stamp(t) == "6 November 2026, 14:03:27 UTC"


def test_private_addresses_get_no_lookup():
    calls = []
    RI.LOOKUPS[:] = [lambda ip: calls.append(ip)]
    d = RI.describe("192.168.1.20", CHROME_MAC)
    assert calls == [] and d["map_png"] is None
    assert dict(d["rows"])["Location"].startswith("A private or local network")


def fake_tile(z, x, y):
    im = Image.new("RGB", (256, 256), ((x * 40) % 255, (y * 70) % 255, 200))
    buf = io.BytesIO(); im.save(buf, "PNG"); return buf.getvalue()


@pytest.fixture
def located(monkeypatch):
    monkeypatch.setattr(RI, "LOOKUPS", [lambda ip: {"city": "Kuala Lumpur", "region": "Kuala Lumpur",
                                                    "country": "Malaysia", "lat": 3.139, "lon": 101.687}])
    monkeypatch.setattr(RI, "FETCH_TILE", fake_tile)


def test_public_address_gets_place_map_and_link(located):
    d = RI.describe("8.8.8.8", CHROME_MAC, datetime(2026, 11, 6, 1, 2, 3, tzinfo=timezone.utc))
    rows = dict(d["rows"])
    assert rows["Time"] == "6 November 2026, 01:02:03 UTC" and rows["IP address"] == "8.8.8.8"
    assert rows["Device"] == "Chrome 141 on macOS"
    assert rows["Approximate location"].startswith("Kuala Lumpur, Malaysia (based on the IP address")
    assert d["map_url"].startswith("https://www.openstreetmap.org/?mlat=3.1390&mlon=101.6870")
    im = Image.open(io.BytesIO(d["map_png"]))
    assert im.size == (RI.MAP_W, RI.MAP_H)
    assert im.getpixel((RI.MAP_W // 2, RI.MAP_H // 2))[0] > 180           # the red dot in the middle


def test_failed_lookup_or_map_never_stops_the_email(monkeypatch):
    def boom(ip):
        raise RuntimeError("down")
    monkeypatch.setattr(RI, "LOOKUPS", [boom])
    d = RI.describe("8.8.8.8", CHROME_MAC)
    assert d["map_png"] is None and len(d["rows"]) == 3
    monkeypatch.setattr(RI, "LOOKUPS", [lambda ip: {"city": "X", "region": "", "country": "Y", "lat": 1, "lon": 2}])
    d = RI.describe("8.8.8.8", CHROME_MAC)                               # tiles fail (conftest): place but no picture
    assert d["map_png"] is None and d["map_url"] and "X, Y" in dict(d["rows"])["Approximate location"]


def test_switch_off(monkeypatch, located):
    monkeypatch.setattr(RI, "GEOIP", False)
    d = RI.describe("8.8.8.8", CHROME_MAC)
    assert d["map_png"] is None and "Approximate location" not in dict(d["rows"])


def test_the_email_carries_the_details_and_the_map(tmp_path, monkeypatch, located):
    monkeypatch.setattr(config, "MAIL_MODE", "outbox")
    monkeypatch.setattr(config, "MAIL_OUTBOX", tmp_path)
    info = RI.describe("8.8.8.8", CHROME_MAC)
    mailer.send("a@mail.apu.edu.my", "123456 is your NoteSynth code", "Your code is 123456.", code="123456", origin=info)
    msg = email.message_from_bytes(next(tmp_path.glob("*.eml")).read_bytes())
    parts = {p.get_content_type(): p for p in msg.walk()}
    text = parts["text/plain"].get_payload(decode=True).decode()
    html = parts["text/html"].get_payload(decode=True).decode()
    assert "Where this request came from" in text and "UTC" in text and "8.8.8.8" in text and "openstreetmap.org" in text
    assert "Where this request came from" in html and "Chrome 141 on macOS" in html and "View on OpenStreetMap" in html
    cid = re.search(r'src="cid:([^"]+)"', html).group(1)
    img = parts["image/png"]
    assert img["Content-ID"] == f"<{cid}>" and img.get_payload(decode=True)[:4] == b"\x89PNG"
    assert "letter-spacing:10px" in html and ">123456<" in html                  # the code, shown large


def test_sign_up_and_reset_emails_say_where_from(db, monkeypatch, located):
    from fastapi.testclient import TestClient
    from notesynth.api import main as API
    from notesynth.db import Institution
    monkeypatch.setattr(API, "REQUIRE_EMAIL_VERIFICATION", True)
    monkeypatch.setattr(config, "REQUIRE_EMAIL_VERIFICATION", True)
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    c = TestClient(API.app)
    h = {"X-NS-Client-IP": "8.8.8.8", "X-NS-Client-UA": SAFARI_IPHONE}
    c.post("/auth/signup", json={"email": "w@mail.apu.edu.my", "name": "W", "password": "password123"}, headers=h)
    to, subject, text = mailer.SENT[-1]
    assert "is your NoteSynth code" in subject
    assert "IP address: 8.8.8.8" in text and "Safari 18 on iPhone (iOS)" in text and "UTC" in text
    assert "Kuala Lumpur, Malaysia" in text
    c.post("/auth/forgot", json={"email": "w@mail.apu.edu.my"}, headers=h)
    to, subject, text = mailer.SENT[-1]
    assert subject == "Reset your NoteSynth password" and "?reset=" in text and "IP address: 8.8.8.8" in text

"""
"Where did this come from?" (6 Nov 2026) - added to the sign-up code and password-reset emails, so the owner of the
address can tell straight away whether it was them:

  - the exact time, in UTC (and labelled UTC);
  - the IP address the request came from;
  - the device: browser and operating system, read from the browser's User-Agent;
  - the approximate location of that IP address (city, region, country) and a small map of it.

The map: email programs never run JavaScript, so an interactive Leaflet map can't live inside an email. Instead
NoteSynth draws a small picture from OpenStreetMap tiles on the server (with the required "(c) OpenStreetMap
contributors" credit) and attaches it to the email, plus a "View on OpenStreetMap" link that opens the interactive
map in the browser.

IP location is approximate (usually the city of the internet provider), and it's said so in the email. It is looked
up with a free service (ipapi.co, with ipwho.is as a fallback); if both fail, or the address is a local/private one,
the email simply has no location or map. Nothing here can stop an email from being sent.

  NOTESYNTH_GEOIP=off   in .env switches the lookup and the map off (the time, IP and device are still shown).
"""
import ipaddress
import io
import math
import os
import re
from datetime import datetime, timezone

import httpx

GEOIP = os.getenv("NOTESYNTH_GEOIP", "on").lower() not in ("0", "off", "false", "no")
UA = "NoteSynth/1.0 (student project; account emails)"
TIMEOUT = 2.5
ZOOM = 10                      # about city size
MAP_W, MAP_H = 520, 240
_tiles: dict = {}              # small cache of map tiles (z, x, y) -> PNG bytes


# ------------------------------------------------------------------ time and device
def utc_stamp(when: datetime | None = None) -> str:
    t = (when or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return t.strftime("%-d %B %Y, %H:%M:%S") + " UTC"


_BROWSERS = [("Edge", r"Edg(?:e|A|iOS)?/([\d]+)"), ("Opera", r"(?:OPR|Opera)/([\d]+)"),
             ("Samsung Internet", r"SamsungBrowser/([\d]+)"), ("Firefox", r"(?:Firefox|FxiOS)/([\d]+)"),
             ("Chrome", r"(?:Chrome|CriOS)/([\d]+)"), ("Safari", r"Version/([\d]+)[\d.]* .*Safari/")]


def device_from_ua(ua: str) -> str:
    """'Chrome 141 on macOS' from a User-Agent string (good enough to recognise your own device)."""
    ua = ua or ""
    if not ua.strip():
        return "Unknown device"
    browser = next((f"{name} {m.group(1)}" for name, rx in _BROWSERS if (m := re.search(rx, ua))), None)
    if re.search(r"iPhone", ua):
        os_ = "iPhone (iOS)"
    elif re.search(r"iPad", ua):
        os_ = "iPad (iPadOS)"
    elif m := re.search(r"Android ([\d.]+)", ua):
        os_ = f"Android {m.group(1).split('.')[0]}"
    elif re.search(r"Windows NT", ua):
        os_ = "Windows"
    elif re.search(r"Mac OS X|Macintosh", ua):
        os_ = "macOS"
    elif re.search(r"CrOS", ua):
        os_ = "ChromeOS"
    elif re.search(r"Linux", ua):
        os_ = "Linux"
    else:
        os_ = None
    if not browser:
        browser = "A program" if re.search(r"curl|python|httpx|wget|bot", ua, re.I) else "A browser"
    return f"{browser} on {os_}" if os_ else browser


def device_type(ua: str) -> str:
    """10 Nov: Phone / Tablet / Computer from the User-Agent (an iPad in desktop mode says it's a Mac, so it shows as a
    Computer - nothing in the request tells them apart)."""
    ua = ua or ""
    if not ua.strip():
        return "Unknown"
    if re.search(r"curl|python|httpx|wget|bot|spider", ua, re.I):
        return "Program"
    if re.search(r"iPad|Tablet|PlayBook|Silk|Android(?!.*Mobile)", ua):
        return "Tablet"
    if re.search(r"iPhone|iPod|Mobile|Android|Windows Phone", ua):
        return "Phone"
    return "Computer"


def is_public(ip: str) -> bool:
    try:
        a = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return False
    return a.is_global


# ------------------------------------------------------------------ approximate location
def _ipapi(ip):
    r = httpx.get(f"https://ipapi.co/{ip}/json/", headers={"User-Agent": UA}, timeout=TIMEOUT)
    d = r.json()
    if d.get("error") or d.get("latitude") is None:
        return None
    return {"city": d.get("city") or "", "region": d.get("region") or "", "country": d.get("country_name") or "",
            "lat": float(d["latitude"]), "lon": float(d["longitude"])}


def _ipwho(ip):
    r = httpx.get(f"https://ipwho.is/{ip}", headers={"User-Agent": UA}, timeout=TIMEOUT)
    d = r.json()
    if not d.get("success") or d.get("latitude") is None:
        return None
    return {"city": d.get("city") or "", "region": d.get("region") or "", "country": d.get("country") or "",
            "lat": float(d["latitude"]), "lon": float(d["longitude"])}


LOOKUPS = [_ipapi, _ipwho]      # tests put a stand-in here


def locate(ip: str) -> dict | None:
    if not GEOIP or not is_public(ip):
        return None
    for f in LOOKUPS:
        try:
            loc = f(ip)
            if loc:
                return loc
        except Exception:
            continue
    return None


_places: dict = {}             # ip -> place text (10 Nov: sign-ins and failed attempts look the same IPs up often)


def place_of(ip: str) -> str:
    """'Kuala Lumpur, Malaysia' for an IP address, or '' (local address, lookups off, or the services can't be reached).
    Slow (a network lookup) - call it in the background."""
    ip = (ip or "").strip()
    if ip in _places:
        return _places[ip]
    if ip and not is_public(ip):
        return "Local network"
    loc = locate(ip)
    text = place_text(loc) if loc else ""
    if loc:
        if len(_places) > 500:
            _places.clear()
        _places[ip] = text
    return text


def place_text(loc: dict) -> str:
    bits = [b for b in (loc.get("city"), loc.get("region"), loc.get("country")) if b]
    seen, out = set(), []
    for b in bits:                 # "Singapore, Singapore, Singapore" -> "Singapore"
        if b not in seen:
            seen.add(b); out.append(b)
    return ", ".join(out) or "Unknown place"


def map_link(lat: float, lon: float) -> str:
    return f"https://www.openstreetmap.org/?mlat={lat:.4f}&mlon={lon:.4f}#map={ZOOM}/{lat:.4f}/{lon:.4f}"


# ------------------------------------------------------------------ the map picture
def _tile(z, x, y) -> bytes:
    key = (z, x, y)
    if key not in _tiles:
        r = httpx.get(f"https://tile.openstreetmap.org/{z}/{x}/{y}.png", headers={"User-Agent": UA}, timeout=TIMEOUT)
        r.raise_for_status()
        if len(_tiles) > 200:
            _tiles.clear()
        _tiles[key] = r.content
    return _tiles[key]


FETCH_TILE = _tile               # tests put a stand-in here


def static_map(lat: float, lon: float) -> bytes | None:
    """A MAP_W x MAP_H PNG centred on (lat, lon), with a soft circle (the location is approximate) and the credit."""
    try:
        from PIL import Image, ImageDraw
        n = 2 ** ZOOM
        px = (lon + 180) / 360 * n * 256                                     # Web-Mercator pixel coordinates
        lat_r = math.radians(max(min(lat, 85.0), -85.0))
        py = (1 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2 * n * 256
        left, top = px - MAP_W / 2, py - MAP_H / 2
        canvas = Image.new("RGB", (MAP_W, MAP_H), (230, 230, 230))
        need = [(tx, ty) for tx in range(int(left // 256), int((left + MAP_W) // 256) + 1)
                for ty in range(int(top // 256), int((top + MAP_H) // 256) + 1) if 0 <= ty < n]
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=6) as pool:           # all tiles at once: one wait, not six
            pngs = list(pool.map(lambda t: FETCH_TILE(ZOOM, t[0] % n, t[1]), need))
        for (tx, ty), data in zip(need, pngs):
            im = Image.open(io.BytesIO(data)).convert("RGB")
            canvas.paste(im, (int(tx * 256 - left), int(ty * 256 - top)))
        over = Image.new("RGBA", (MAP_W, MAP_H), (0, 0, 0, 0))
        d = ImageDraw.Draw(over)
        cx, cy, r = MAP_W // 2, MAP_H // 2, 34
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(47, 102, 144, 55), outline=(47, 102, 144, 200), width=2)
        d.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill=(214, 64, 52, 255), outline=(255, 255, 255, 255), width=2)
        credit = "(c) OpenStreetMap contributors"
        w = int(d.textlength(credit)) + 10
        d.rectangle((MAP_W - w, MAP_H - 16, MAP_W, MAP_H), fill=(255, 255, 255, 210))
        d.text((MAP_W - w + 5, MAP_H - 14), credit, fill=(60, 60, 60, 255))
        out = io.BytesIO()
        Image.alpha_composite(canvas.convert("RGBA"), over).convert("RGB").save(out, "PNG", optimize=True)
        return out.getvalue()
    except Exception:
        return None


# ------------------------------------------------------------------ everything for one email
def describe(ip: str, user_agent: str, when: datetime | None = None) -> dict:
    """{'rows': [(label, value)...], 'map_png': bytes|None, 'map_url': str|None} - never raises."""
    ip = (ip or "").strip()
    rows = [("Time", utc_stamp(when)),
            ("IP address", ip or "Unknown"),
            ("Device", device_from_ua(user_agent))]
    out = {"rows": rows, "map_png": None, "map_url": None}
    try:
        if ip and not is_public(ip):
            rows.append(("Location", "A private or local network (no public location)"))
            return out
        loc = locate(ip)
        if loc:
            rows.append(("Approximate location", place_text(loc) + " (based on the IP address, so it may be off by a "
                         "few dozen kilometres)"))
            out["map_url"] = map_link(loc["lat"], loc["lon"])
            out["map_png"] = static_map(loc["lat"], loc["lon"])
    except Exception:
        pass
    return out

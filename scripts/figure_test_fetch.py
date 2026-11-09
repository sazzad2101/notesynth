"""
Figure test, step 1 (9 Nov 2026): download openly licensed test images from Wikimedia Commons - photos and scans of
handwritten notes with drawings (anatomy, architecture, maths/physics), plus doodle pages and text-only pages - to
test automatic figure detection. Only files whose licence is public domain or Creative Commons are kept.
Saved to data/figure-test/ (never goes to GitHub) with manifest.json (title, licence, author, source page).

    .venv/bin/python scripts/figure_test_fetch.py      (or double-click FIGURE-TEST-1-DOWNLOAD.command)
"""
import json
import re
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "figure-test"
API = "https://commons.wikimedia.org/w/api.php"
# Wikimedia refuses requests whose User-Agent has no contact website (their robot policy)
UA = {"User-Agent": "NoteSynthFigureTest/1.0 (https://notesynth.xyz; student research, one-off download) httpx"}
QUERIES = {
    "anatomy": ["handwritten anatomy notes", "anatomy sketch notebook", "medical student notes drawing",
                "hand drawn anatomy diagram"],
    "architecture": ["architectural sketch notebook", "hand drawn floor plan sketch", "architecture sketchbook"],
    "maths-physics": ["handwritten mathematics notes graph", "handwritten physics notes diagram",
                      "handwritten lecture notes diagram"],
    "small-diagram": ["handwritten notes page", "lecture notes notebook page"],
    "doodles": ["notebook doodles", "doodle page notebook"],
}
PER_QUERY = 6
OK_LICENCE = re.compile(r"^(public domain|pd|cc0|cc[ -]by)", re.I)


def search(q):
    r = httpx.get(API, params={
        "action": "query", "format": "json", "generator": "search", "gsrsearch": q, "gsrnamespace": 6,
        "gsrlimit": 20, "prop": "imageinfo", "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 1280},
        headers=UA, timeout=httpx.Timeout(20.0, connect=10.0))
    if r.status_code != 200:
        raise RuntimeError(f"Wikimedia answered {r.status_code}")
    pages = (r.json().get("query") or {}).get("pages") or {}
    return sorted(pages.values(), key=lambda p: p.get("index", 0))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    man_path = OUT / "manifest.json"
    manifest = json.loads(man_path.read_text()) if man_path.exists() else []
    have = {m["title"] for m in manifest}
    for group, queries in QUERIES.items():
        for q in queries:
            print(f"Searching: {q} ...", flush=True)
            try:
                pages = search(q)
            except Exception as e:
                print(f"  couldn't search: {type(e).__name__}: {e}", flush=True)
                continue
            got = 0
            for p in pages:
                if got >= PER_QUERY:
                    break
                ii = (p.get("imageinfo") or [{}])[0]
                if ii.get("mime") not in ("image/jpeg", "image/png") or p["title"] in have:
                    continue
                meta = ii.get("extmetadata") or {}
                lic = (meta.get("LicenseShortName") or {}).get("value", "")
                if not OK_LICENCE.match(lic.strip()):
                    continue
                url = ii.get("thumburl") or ii.get("url")
                print(f"  downloading {p['title'][5:60]} ...", end=" ", flush=True)
                name = f"{group}-{len(manifest) + 1:03d}" + (".png" if ii["mime"] == "image/png" else ".jpg")
                try:
                    resp = httpx.get(url, headers=UA, timeout=httpx.Timeout(20.0, connect=10.0), follow_redirects=True)
                    if resp.status_code != 200 or len(resp.content) < 2000:
                        raise RuntimeError(f"HTTP {resp.status_code}")
                    data = resp.content
                except Exception as e:
                    print(f"skipped ({type(e).__name__})", flush=True)
                    continue
                (OUT / name).write_bytes(data)
                artist = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", ""))[:200]
                manifest.append({"file": name, "group": group, "query": q, "title": p["title"], "licence": lic,
                                 "author": artist.strip(), "source": ii.get("descriptionurl", "")})
                have.add(p["title"])
                got += 1
                print(f"ok ({len(data) // 1024} KB)", flush=True)
                man_path.write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
                time.sleep(0.5)                      # be polite to Wikimedia
            print(f"  kept {got}", flush=True)
            man_path.write_text(json.dumps(manifest, indent=1, ensure_ascii=False))
    print(f"\nDone: {len(manifest)} images in data/figure-test/ (licences in manifest.json).")


if __name__ == "__main__":
    sys.exit(main())

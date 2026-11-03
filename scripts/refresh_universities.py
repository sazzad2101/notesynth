"""
Refresh the world list of universities and their email domains (used to put new students in their university's
group automatically - see notesynth/services/worldunis.py).

Source: Hipo "university-domains-list" (MIT licence), https://github.com/Hipo/university-domains-list
Run:    .venv/bin/python scripts/refresh_universities.py            (downloads the latest list)
        .venv/bin/python scripts/refresh_universities.py FILE.json  (uses a file you downloaded)
Writes notesynth/data_static/world_universities.json in a compact form: [name, country, [domains]] per university.
Universities already on NoteSynth are not changed by a refresh - the list is only read when someone signs up from a
domain NoteSynth doesn't know yet.
"""
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

URL = "https://raw.githubusercontent.com/Hipo/university-domains-list/master/world_universities_and_domains.json"
OUT = Path(__file__).resolve().parents[1] / "notesynth" / "data_static" / "world_universities.json"
SKIP = {"com.edu"}           # entries in the source that are a shared suffix, not one university's domain


def compact(raw: list) -> list:
    unis = []
    for e in raw:
        name, country = str(e.get("name") or "").strip(), str(e.get("country") or "").strip()
        doms = []
        for d in e.get("domains") or []:
            d = str(d).strip().lower().lstrip("@")
            if d.startswith("www."):
                d = d[4:]
            if d and "." in d and d not in SKIP and d not in doms:
                doms.append(d)
        if name and doms:
            unis.append([name, country, doms])
    unis.sort(key=lambda u: (u[1], u[0]))
    return unis


def main():
    if len(sys.argv) > 1:
        raw = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    else:
        print("Downloading the latest list from GitHub...")
        with urllib.request.urlopen(URL, timeout=60) as r:
            raw = json.loads(r.read().decode("utf-8"))
    unis = compact(raw)
    if len(unis) < 5000:
        sys.exit(f"Only {len(unis)} universities in the download - that looks wrong, so the list was NOT changed.")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"source": "https://github.com/Hipo/university-domains-list", "licence": "MIT",
                               "fetched": date.today().isoformat(), "universities": unis},
                              ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Saved {len(unis)} universities in {len({u[1] for u in unis})} countries to {OUT.name}.")


if __name__ == "__main__":
    main()

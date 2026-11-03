"""
The world list of universities (30 Oct 2026): automatic grouping at sign-up.

A student at the University of Dhaka signs up with name@du.ac.bd. If no university on NoteSynth has that domain yet,
NoteSynth looks it up in the world list (notesynth/data_static/world_universities.json - Hipo's university-domains-list,
MIT licence, ~10,000 universities) and, if it is there, adds "University of Dhaka" with all its domains and puts the
student in it. Grouping only: joining a class is still done by the student with the class code, and a lecturer from a
new university still waits for approval as before. A domain that isn't in the list goes to the admin's review queue,
as before.

Only universities somebody actually signs up from are added, so the admin's list stays short.
Matching: the address's domain or any parent of it (cse.du.ac.bd -> du.ac.bd); the longest match wins. A domain the
list gives to more than one university is ambiguous, so it goes to the review queue instead.
"""
import json
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "data_static" / "world_universities.json"
ENABLED = True            # tests can switch the world list off


@lru_cache(maxsize=1)
def _index() -> tuple[dict, dict]:
    """domain -> (name, country, [domains]); and the snapshot's details (source, licence, date, count)."""
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}, {"count": 0}
    by_domain, shared = {}, set()
    for name, country, domains in data.get("universities") or []:
        for d in domains:
            if d in by_domain and by_domain[d][0] != name:
                shared.add(d)
            by_domain.setdefault(d, (name, country, list(domains)))
    for d in shared:
        by_domain.pop(d, None)
    meta = {k: data.get(k) for k in ("source", "licence", "fetched")}
    meta["count"] = len(data.get("universities") or [])
    return by_domain, meta


def find(email_or_domain: str):
    """The world-list university for an address (or domain), or None: {name, country, domain, domains}."""
    if not ENABLED:
        return None
    domain = email_or_domain.rsplit("@", 1)[-1].strip().lower().rstrip(".")
    by_domain, _ = _index()
    labels = domain.split(".")
    for i in range(len(labels) - 1):                      # longest first: cse.du.ac.bd, du.ac.bd, ac.bd
        cand = ".".join(labels[i:])
        hit = by_domain.get(cand)
        if hit:
            name, country, domains = hit
            return {"name": name, "country": country, "domain": cand, "domains": domains}
    return None


def snapshot() -> dict:
    """Where the list came from and how old it is (shown on the admin's Universities page)."""
    return dict(_index()[1])

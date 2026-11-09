"""
Shared test setup. The app tests never call DeepSeek or load the local models:
they use an in-memory database and stand-in engines, so they run in seconds, for free.
If torch / transformers are not installed (e.g. a CI box), harmless stubs are used -
the stand-in engines never touch them.
"""
import difflib
import importlib.util
import re
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
for _m in ("torch", "transformers"):
    if importlib.util.find_spec(_m) is None:
        _stub = types.ModuleType(_m)
        _stub.__getattr__ = lambda name: None
        sys.modules[_m] = _stub


class FakeLLM:
    """Writes one sentence per statement, plus one invented sentence; checks by string similarity."""
    model = "fake"

    def __init__(self):
        self.usage_log = []

    def synthesise(self, topic, units, max_tokens=0):
        out = [{"section": "Notes", "text": t, "cites": [i]} for i, t in units.items()]
        return out + [{"section": "Notes", "text": "Quantum routers teleport packets instantly.", "cites": [1]}]

    def json_obj(self, prompt, **k):
        self.usage_log.append({"prompt_tokens": 1000, "completion_tokens": 100})
        if "SENTENCES from the summary" in prompt:
            stm = re.findall(r"^\[\d+\] (.*)$", prompt.split("SENTENCES from")[0], re.M)
            body = prompt.split("SENTENCES from the summary:")[1].split("For each sentence")[0]
            sents = re.findall(r"^(\d+)\. (.*)$", body, re.M)
            return {"results": [{"n": int(n), "supported": max(difflib.SequenceMatcher(None, s, t).ratio() for t in stm) > 0.8,
                                 "ids": []} for n, s in sents]}
        if "incompatible" in prompt:
            pairs = re.findall(r'^(\d+)\. A: "(.*)"\n\s+B: "(.*)"', prompt, re.M)
            return {"pairs": [{"n": int(n), "same": True, "incompatible": ("32" in a) != ("32" in b) and ("48" in a or "48" in b)}
                              for n, a, b in pairs]}
        return {}


def fake_probs(pairs):
    out = []
    for a, b in pairs:
        r = difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio()
        out.append({"entailment": r, "neutral": 0.0, "contradiction": 0.9 if (("32" in a) != ("32" in b)) else 0.0})
    return out


def fake_sim(texts):
    return [[difflib.SequenceMatcher(None, x.lower(), y.lower()).ratio() + 0.3 for y in texts] for x in texts]


def fake_split(t):
    return [x.strip() for x in re.split(r"(?<=[.!?])\s+", t) if len(x.split()) >= 2]


@pytest.fixture
def db():
    from notesynth import db as D
    from notesynth.services import synthesis as S
    from notesynth import config
    config.MAIL_MODE = "off"                  # tests never write emails to disk or send them
    from notesynth.services import moderation
    moderation.USE_LLM = False                # no real DeepSeek call to check questions (tests that need it opt in)
    from notesynth.services import live
    live.NOTIFY = lambda *a: None             # no push notifications from tests (test_push checks them directly)
    D.init_engine("sqlite://")
    D.reset_all()
    S.ENGINES = (FakeLLM(), fake_split, fake_probs, fake_sim)
    s = D.SessionLocal()
    yield s
    s.close()


@pytest.fixture
def world(db):
    """APU + Universiti Malaya, an approved lecturer, three APU students and one UM student."""
    from notesynth.db import Institution
    from notesynth.services import auth
    db.add_all([Institution(name="Asia Pacific University", email_domain="apu.edu.my"),
                Institution(name="Universiti Malaya", email_domain="um.edu.my")])
    db.commit()
    lec = auth.signup(db, "maythem@apu.edu.my", "Dr. Maythem", "password123", "lecturer")
    lec.lecturer_status = "approved"; db.commit()
    st = {n: auth.signup(db, f"{n.lower()}@mail.apu.edu.my", n, "password123") for n in ("Aisyah", "Daniel", "Mei")}
    out = auth.signup(db, "jason@siswa.um.edu.my", "Jason", "password123")
    return {"lec": lec, "out": out, **st}


@pytest.fixture(autouse=True)
def _staff_ids_in_tmp(tmp_path, monkeypatch):
    """Staff ID photos made by tests go to a temporary folder, never to data/uploads (2 Nov)."""
    from notesynth.services import staffid
    monkeypatch.setattr(staffid, "UPLOAD_DIR", tmp_path / "uploads")
    from notesynth.services import manualverify            # 6 Nov: student ID photos for manual verification too
    monkeypatch.setattr(manualverify, "UPLOAD_DIR", tmp_path / "uploads")


@pytest.fixture(autouse=True)
def _fresh_limits():
    """5 Nov: every test starts with no sign-in tries or AI use counted (services/limits.py)."""
    from notesynth.services import limits
    limits.reset()
    yield
    limits.reset()


@pytest.fixture(autouse=True)
def _no_ip_lookups(monkeypatch):
    """6 Nov: tests never look up IP locations or download map tiles (test_requestinfo uses stand-ins)."""
    from notesynth.services import requestinfo

    def no_tiles(*a):
        raise RuntimeError("no network in tests")
    monkeypatch.setattr(requestinfo, "LOOKUPS", [])
    monkeypatch.setattr(requestinfo, "FETCH_TILE", no_tiles)


class NoFigures:
    """9 Nov: the figure finder stand-in - finds nothing (test_figures.py uses its own)."""
    def find(self, image_bytes, subject=""):
        return []


@pytest.fixture(autouse=True)
def _no_figure_calls(tmp_path, monkeypatch):
    """Tests never ask DeepSeek for figures; figure pictures go to a temporary folder."""
    from notesynth.services import figures
    monkeypatch.setattr(figures, "DETECTOR", NoFigures())
    monkeypatch.setattr(figures, "UPLOAD_DIR", tmp_path / "uploads")


@pytest.fixture(autouse=True)
def _quiet_sessions(monkeypatch):
    """10 Nov: sign-ins never look up IP places or send "new sign-in" emails in tests (test_sessions.py checks them)."""
    from notesynth.services import sessions
    monkeypatch.setattr(sessions, "PLACE", lambda ip: "")
    monkeypatch.setattr(sessions, "NEW_DEVICE_MAIL", lambda user, ctx: None)

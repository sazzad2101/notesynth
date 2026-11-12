"""
Limits (5 Nov 2026, security check): slow down password guessing and sign-up spam, and cap how much of the paid AI
(DeepSeek) one account - or everyone together - can use in a day, so a stolen login or a script can't run up a bill.

Counters live in memory (the API is one process). A restart clears them, which only ever makes things easier for real
users. Numbers can be changed in .env:

    NOTESYNTH_AI_PER_USER_DAY   AI "units" one account may use per day (default 300)
    NOTESYNTH_AI_PER_DAY        AI units for the whole system per day (default 3000)
    NOTESYNTH_SIGNUPS_PER_HOUR  new accounts from one internet address per hour (default 60 - a whole class on the
                                campus Wi-Fi shares one address)

One unit is about one AI call: a NoteGenie question, a study-aid set, a question check, one page or photo read.
"""
import os
import threading
import time
from collections import defaultdict, deque
from datetime import date

from . import Invalid


class TooMany(Invalid):
    """Too many tries in a short time, or the day's AI allowance is used up (HTTP 429)."""


AI_PER_USER_DAY = int(os.getenv("NOTESYNTH_AI_PER_USER_DAY", "300"))
AI_PER_DAY = int(os.getenv("NOTESYNTH_AI_PER_DAY", "3000"))

# (how many, in how many seconds)
RULES = {
    "login-email": (8, 15 * 60),        # wrong passwords for one account
    "login-from": (100, 15 * 60),       # wrong passwords from one place (any account; a campus shares one address)
    "2fa-user": (8, 15 * 60),           # wrong two-step codes for one account
    "code-email": (5, 15 * 60),         # wrong email-confirmation codes for one address (then the code is cancelled)
    "signup-from": (int(os.getenv("NOTESYNTH_SIGNUPS_PER_HOUR", "60")), 60 * 60),   # new accounts from one place
    "mail-email": (3, 60 * 60),         # "send me a link" emails to one address
    "mail-from": (50, 60 * 60),         # "send me a link" emails from one place
    "newdevice-user": (5, 24 * 60 * 60),  # 10 Nov: "new sign-in" emails to one account per day
    "delete-code": (5, 15 * 60),        # 10 Nov: wrong account-deletion codes (then the code is cancelled)
}

_lock = threading.Lock()
_hits: dict = defaultdict(deque)
_ai: dict = defaultdict(int)            # (day, user id or "all") -> units used


def _prune(q, window, now):
    while q and q[0] <= now - window:
        q.popleft()


def _wait_text(seconds):
    m = max(1, round(seconds / 60))
    return f"{m} minute{'s' if m != 1 else ''}"


def check(rule: str, who, message: str = "Too many tries."):
    """Refuse when `who` has used up `rule` (doesn't count this try - see note())."""
    limit, window = RULES[rule]
    now = time.monotonic()
    with _lock:
        q = _hits[(rule, str(who).lower())]
        _prune(q, window, now)
        if len(q) >= limit:
            raise TooMany(f"{message} Please wait {_wait_text(q[0] + window - now)} and try again.")


def note(rule: str, who):
    with _lock:
        _hits[(rule, str(who).lower())].append(time.monotonic())


def take(rule: str, who, message: str = "Too many tries."):
    """check() and count this try."""
    check(rule, who, message)
    note(rule, who)


def count(rule: str, who) -> int:
    """How many tries `who` has used of `rule` right now (6 Nov: login asks for the robot check after a few)."""
    limit, window = RULES[rule]
    with _lock:
        q = _hits.get((rule, str(who).lower()))
        if not q:
            return 0
        _prune(q, window, time.monotonic())
        return len(q)


def forget(rule: str, who):
    """A correct password clears that account's wrong tries."""
    with _lock:
        _hits.pop((rule, str(who).lower()), None)


# ------------------------------------------------------------------ the AI allowance
def ai_left(user_id) -> int:
    d = date.today().isoformat()
    with _lock:
        return max(0, min(AI_PER_USER_DAY - _ai[(d, user_id)], AI_PER_DAY - _ai[(d, "all")]))


def ai(user, units: int = 1):
    """Count `units` of AI use for this account, or refuse if today's allowance (theirs or everyone's) is used up."""
    units = max(1, int(units))
    d = date.today().isoformat()
    with _lock:
        if _ai[(d, "all")] + units > AI_PER_DAY:
            raise TooMany("NoteSynth's AI has done all the work it can for today. It starts again tomorrow - your "
                          "notes are saved and still work as normal.")
        if _ai[(d, user.id)] + units > AI_PER_USER_DAY:
            left = AI_PER_USER_DAY - _ai[(d, user.id)]
            raise TooMany(("You've used today's AI allowance" if left <= 0 else
                           f"That needs {units} AI steps and you have {left} left today")
                          + " (it protects NoteSynth from runaway costs). It starts again tomorrow.")
        _ai[(d, user.id)] += units
        _ai[(d, "all")] += units


def reset():
    """Tests: start from nothing."""
    with _lock:
        _hits.clear()
        _ai.clear()

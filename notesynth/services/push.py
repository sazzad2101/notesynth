"""
Push notifications (29 Oct 2026): when the lecturer (or a class rep) starts Live questions, everyone else in the
class gets a notification on the devices where they turned notifications on - even with NoteSynth closed.

How it works (standard Web Push, no outside account needed):
  - The server has a key pair (VAPID), made once and kept in data/vapid_private.pem (never in the code).
  - A browser that agrees ("Allow") gives back a subscription: an address at its push service (Google for
    Chrome/Edge/Android, Mozilla for Firefox, Apple for Safari on Mac) plus two keys. We store it per user.
  - Sending = an encrypted message to that address; the browser's service worker (ui/static/notesynth-sw.js)
    shows it. Clicking it opens Live questions for that class.
  - A subscription the push service says is gone (404/410 - e.g. the student blocked notifications or cleared
    the browser) is deleted.
The notification says only the class and that live questions started - nothing personal, no question text.
"""
import base64
import json
import logging
import threading

from sqlalchemy import select

from ..config import VAPID_CONTACT, VAPID_FILE
from ..db import Class, Membership, PushSubscription, SessionLocal, User
from . import Invalid

log = logging.getLogger("notesynth.push")
SEND = None             # tests put a stand-in here: SEND(subscription_info: dict, payload: str) -> status code
_lock = threading.Lock()


# ------------------------------------------------------------------ keys
def _vapid():
    from py_vapid import Vapid
    with _lock:
        if not VAPID_FILE.exists():
            VAPID_FILE.parent.mkdir(parents=True, exist_ok=True)
            v = Vapid()
            v.generate_keys()
            v.save_key(str(VAPID_FILE))
        return Vapid.from_file(str(VAPID_FILE))


def public_key() -> str:
    """The key browsers need to subscribe (base64url of the uncompressed P-256 point)."""
    from cryptography.hazmat.primitives import serialization
    raw = _vapid().public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


# ------------------------------------------------------------------ subscriptions
def subscribe(db, user: User, sub: dict, origin: str = "", browser: str = "") -> dict:
    try:
        endpoint = str(sub["endpoint"])
        keys = sub["keys"]
        p256dh, auth = str(keys["p256dh"]), str(keys["auth"])
    except (KeyError, TypeError):
        raise Invalid("That isn't a browser notification subscription.")
    if not endpoint.startswith("https://") or len(endpoint) > 1000:
        raise Invalid("That isn't a browser notification subscription.")
    row = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == endpoint))
    if row is None:
        row = PushSubscription(endpoint=endpoint, user_id=user.id, p256dh=p256dh, auth=auth)
        db.add(row)
    row.user_id, row.p256dh, row.auth = user.id, p256dh, auth          # a shared computer: the latest user owns it
    row.origin, row.browser = (origin or "")[:300], (browser or "")[:300]
    db.commit()
    return {"devices": devices(db, user)}


def unsubscribe(db, user: User, endpoint: str) -> dict:
    db.query(PushSubscription).filter(PushSubscription.user_id == user.id,
                                      PushSubscription.endpoint == endpoint).delete(synchronize_session=False)
    db.commit()
    return {"devices": devices(db, user)}


def devices(db, user: User) -> int:
    return len(list(db.scalars(select(PushSubscription.id).where(PushSubscription.user_id == user.id))))


# ------------------------------------------------------------------ sending
def _send(sub: PushSubscription, payload: str) -> int:
    info = {"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}}
    if SEND is not None:
        return SEND(info, payload)
    from pywebpush import WebPushException, webpush
    try:
        r = webpush(subscription_info=info, data=payload, vapid_private_key=_vapid(),
                    vapid_claims={"sub": VAPID_CONTACT}, ttl=3 * 3600, timeout=10)
        return getattr(r, "status_code", 201)
    except WebPushException as e:
        return getattr(e.response, "status_code", 0) or 0


def notify_live_started(db, class_id: int, starter_id: int) -> dict:
    """Tell every active member of the class except whoever started it. Returns {"sent", "gone"}."""
    cls = db.get(Class, class_id)
    members = set(db.scalars(select(Membership.user_id).where(Membership.class_id == class_id,
                                                             Membership.status == "active")))
    members.discard(starter_id)
    subs = list(db.scalars(select(PushSubscription).where(PushSubscription.user_id.in_(members or {0}))))
    sent = gone = 0
    for s in subs:
        url = (s.origin or "").rstrip("/") + f"/?p=live&c={class_id}"
        payload = json.dumps({"title": "Live questions started",
                              "body": f"{cls.code} · {cls.name} - ask your lecturer anonymously, right now.",
                              "url": url, "tag": f"live-{class_id}"})
        code = _send(s, payload)
        if code in (404, 410):
            db.delete(s); gone += 1
        elif 200 <= code < 300:
            sent += 1
        else:
            log.warning("push to %s failed: %s", s.endpoint[:60], code)
    db.commit()
    return {"sent": sent, "gone": gone, "devices": len(subs)}


def notify_live_started_later(class_id: int, starter_id: int):
    """In the background, so starting live questions never waits for the push services."""
    def run():
        db = SessionLocal()
        try:
            notify_live_started(db, class_id, starter_id)
        except Exception:
            log.exception("live notification failed")
        finally:
            db.close()
    threading.Thread(target=run, daemon=True).start()

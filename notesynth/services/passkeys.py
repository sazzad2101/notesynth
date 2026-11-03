"""
Passkeys (WebAuthn / FIDO2): sign in with Touch ID, Face ID, a phone or a security key
instead of a password.

Plain English: the device makes a key pair. The private half never leaves the device;
NoteSynth keeps only the public half. To sign in, NoteSynth sends a random challenge, the
device signs it after the user touches the sensor, and NoteSynth checks the signature with
the stored public key. Nothing secret is stored on the server, and a passkey only works on
the site it was made for, so a look-alike phishing site can't use it.

Checking is done by the py_webauthn library (Duo Labs). Passkeys are "discoverable"
(resident) credentials, so the user doesn't type an email to sign in with one.
A passkey sign-in counts as two factors (the device + the fingerprint/PIN), so it does not
also ask for the authenticator-app code.
"""
import json
import secrets
from datetime import timedelta

from sqlalchemy import select
from webauthn import (generate_authentication_options, generate_registration_options, options_to_json,
                      verify_authentication_response, verify_registration_response)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor,
                                      ResidentKeyRequirement, UserVerificationRequirement)

from ..config import PASSKEY_ORIGINS, PASSKEY_RP_ID
from ..db import AuthChallenge, Passkey, User, now
from . import Invalid, NotAllowed, NotFound

RP_NAME = "NoteSynth"


def _challenge(db, purpose: str, user_id: int | None, challenge: bytes) -> int:
    c = AuthChallenge(user_id=user_id, purpose=purpose, challenge=bytes_to_base64url(challenge),
                      expires_at=now() + timedelta(minutes=5))
    db.add(c); db.commit()
    return c.id


def _take_challenge(db, challenge_id: int, purpose: str, user_id: int | None) -> bytes:
    c = db.get(AuthChallenge, challenge_id)
    if not c or c.used or c.purpose != purpose or (user_id is not None and c.user_id != user_id):
        raise NotAllowed("This passkey request has expired. Please try again.")
    exp = c.expires_at if c.expires_at.tzinfo else c.expires_at.replace(tzinfo=now().tzinfo)
    if exp < now():
        raise NotAllowed("This passkey request has expired. Please try again.")
    c.used = True
    db.commit()
    return base64url_to_bytes(c.challenge)


def _user_handle(user: User) -> bytes:
    return f"notesynth-user-{user.id}".encode()


# ------------------------------------------------------------------ add a passkey
def registration_options(db, user: User) -> dict:
    existing = list(db.scalars(select(Passkey).where(Passkey.user_id == user.id)))
    opts = generate_registration_options(
        rp_id=PASSKEY_RP_ID, rp_name=RP_NAME, user_id=_user_handle(user), user_name=user.email,
        user_display_name=user.display_name, challenge=secrets.token_bytes(32),
        authenticator_selection=AuthenticatorSelectionCriteria(resident_key=ResidentKeyRequirement.REQUIRED,
                                                               user_verification=UserVerificationRequirement.REQUIRED),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(p.credential_id)) for p in existing])
    cid = _challenge(db, "register", user.id, opts.challenge)
    return {"challenge_id": cid, "options": json.loads(options_to_json(opts))}


def register(db, user: User, challenge_id: int, credential: dict, name: str = "") -> Passkey:
    challenge = _take_challenge(db, challenge_id, "register", user.id)
    try:
        v = verify_registration_response(credential=credential, expected_challenge=challenge,
                                         expected_rp_id=PASSKEY_RP_ID, expected_origin=PASSKEY_ORIGINS,
                                         require_user_verification=True)
    except Exception as e:
        raise Invalid(f"The passkey couldn't be verified ({type(e).__name__}).")
    cred_id = bytes_to_base64url(v.credential_id)
    if db.scalar(select(Passkey).where(Passkey.credential_id == cred_id)):
        raise Invalid("This passkey is already registered.")
    p = Passkey(user_id=user.id, credential_id=cred_id, public_key=bytes_to_base64url(v.credential_public_key),
                sign_count=v.sign_count, name=(name or "Passkey").strip()[:100])
    db.add(p); db.commit()
    return p


# ------------------------------------------------------------------ sign in with a passkey
def authentication_options(db) -> dict:
    opts = generate_authentication_options(rp_id=PASSKEY_RP_ID, challenge=secrets.token_bytes(32),
                                           user_verification=UserVerificationRequirement.REQUIRED)
    cid = _challenge(db, "login", None, opts.challenge)
    return {"challenge_id": cid, "options": json.loads(options_to_json(opts))}


def authenticate(db, challenge_id: int, credential: dict) -> User:
    challenge = _take_challenge(db, challenge_id, "login", None)
    p = db.scalar(select(Passkey).where(Passkey.credential_id == str(credential.get("id", ""))))
    if not p:
        raise NotAllowed("This passkey isn't registered with NoteSynth. Sign in with your password and add it "
                         "in Profile & security.")
    try:
        v = verify_authentication_response(credential=credential, expected_challenge=challenge,
                                           expected_rp_id=PASSKEY_RP_ID, expected_origin=PASSKEY_ORIGINS,
                                           credential_public_key=base64url_to_bytes(p.public_key),
                                           credential_current_sign_count=p.sign_count,
                                           require_user_verification=True)
    except Exception as e:
        raise NotAllowed(f"The passkey couldn't be verified ({type(e).__name__}).")
    p.sign_count, p.last_used_at = v.new_sign_count, now()
    db.commit()
    return db.get(User, p.user_id)


# ------------------------------------------------------------------ manage
def list_for(db, user: User) -> list[dict]:
    return [{"id": p.id, "name": p.name, "created_at": p.created_at.isoformat(),
             "last_used_at": p.last_used_at.isoformat() if p.last_used_at else None}
            for p in db.scalars(select(Passkey).where(Passkey.user_id == user.id).order_by(Passkey.created_at))]


def remove(db, user: User, passkey_id: int) -> None:
    p = db.get(Passkey, passkey_id)
    if not p or p.user_id != user.id:
        raise NotFound("No such passkey.")
    db.delete(p); db.commit()

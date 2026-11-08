"""
"I'm not a robot" widget (6 Nov 2026; Cloudflare Turnstile or Yandex SmartCaptcha, whichever the server is set to)
- see services/captcha.py for when it's asked for.

    tok = robot_check("signup")      # "" until the visitor passes; None when the check is off
    ... send tok with the request ...
    on success: used("signup");  on an error: failed("signup", tok, message)
A token works once, so after it was sent the widget is redrawn fresh straight away (and the error shown again).
"""
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

_widget = components.declare_component("captcha", path=str(Path(__file__).parent / "components" / "captcha"))


def settings() -> dict:
    """Which check the server wants (from /health, once per browser session)."""
    if "_captcha" not in st.session_state:
        from notesynth.ui.common import api
        try:
            st.session_state["_captcha"] = api("GET", "/health").get("captcha") or {"provider": "off"}
        except Exception:
            return {"provider": "off"}
    return st.session_state["_captcha"]


def on() -> bool:
    return settings().get("provider") not in (None, "off") and bool(settings().get("site_key"))


def robot_check(where: str):
    """Draw the widget; returns its token ("" while not passed), or None when the check is off."""
    if not on():
        return None
    msg = st.session_state.pop(f"_cap-msg-{where}", None)
    if msg:
        st.error(msg)
    v = st.session_state.get(f"_cap-v-{where}", 0)
    val = _widget(provider=settings()["provider"], site_key=settings()["site_key"], action=where,
                  key=f"cap-{where}-{v}", default=None)
    return (val or {}).get("token", "") if isinstance(val, dict) else ""


def used(where: str):
    """After a request that carried the token: the next try gets a fresh widget (tokens work once)."""
    st.session_state[f"_cap-v-{where}"] = st.session_state.get(f"_cap-v-{where}", 0) + 1


def failed(where: str, token, message: str):
    """The request didn't go through. If it used up a token, redraw a fresh widget now (keeping the message);
    otherwise just show the message."""
    if token:
        used(where)
        st.session_state[f"_cap-msg-{where}"] = message
        st.rerun()
    st.error(message)

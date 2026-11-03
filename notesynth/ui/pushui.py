"""
Turning notifications on/off for this device (29 Oct 2026) - see components/push/index.html.
push_box("banner") on Live questions (first time only), push_box("settings") in Settings.
"""
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from notesynth.ui import look
from notesynth.ui.common import call, my_prefs
from notesynth.ui.notepage import new_event

_box = components.declare_component("push", path=str(Path(__file__).parent / "components" / "push"))


def push_box(mode="settings"):
    key = st.session_state.get("_push_key")
    if not key:
        r = call("GET", "/push/key")
        if not r:
            return
        key = st.session_state["_push_key"] = r["key"]
    k = f"push-{mode}"
    ev = new_event(k, _box(mode=mode, vapid=key, stored=bool(st.session_state.get("_push_stored")),
                           css=look.page_frame_css(my_prefs(), "plain"), key=k, default=None))
    if not ev:
        return
    if ev.get("event") == "on":
        if call("POST", "/me/push", json={"subscription": ev.get("subscription") or {}, "origin": ev.get("origin", ""),
                                          "browser": ev.get("browser", "")}):
            if not st.session_state.get("_push_stored"):
                st.session_state["_push_stored"] = True
                st.toast("Notifications are on for this device")
    elif ev.get("event") == "off":
        call("POST", "/me/push/off", json={"endpoint": ev.get("endpoint", "")}, ok="Notifications are off for this device")
        st.session_state["_push_stored"] = False

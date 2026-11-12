"""
NoteSynth interface (Streamlit). Talks to the API over HTTP only - no database access here.

Run:  .venv/bin/streamlit run notesynth/ui/app.py

Follows the interface draft v5 (claude.ai artifact "NoteSynth Interface"): one sidebar per role,
plus the features added after it (Settings, Profile & security, notebook page styles, dark mode).
  student   My classes · Personal notes · Search · Study aids · Live questions        (ui/student.py; class page in ui/notebook.py)
  class rep the student pages + Manage classes                  (ui/student.py)
  lecturer  Class dashboard · Student questions · Manage classes (ui/teach.py)
  admin     Lecturer approvals · Universities · Usage            (ui/admin.py)
  everyone  Dark mode · Settings · Profile & security · Sign out at the bottom of the sidebar
            (ui/common.py, ui/account.py)
"""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

st.set_page_config(page_title="NoteSynth", page_icon="✒", layout="centered")

from notesynth.ui.account import deletion_banner, flash, handle_verify_link, sign_in_page, unverified_banner  # noqa: E402
from notesynth.ui.admin import admin_home  # noqa: E402
from notesynth.ui.common import (CSS, api, apply_look, bug_button, call, cookie_writer, nav_from_url,  # noqa: E402
                                 nav_to_url, profile_menu, remember, restore_session)
from notesynth.ui.landing import home_page  # noqa: E402
from notesynth.ui.pagehelp import help_button  # noqa: E402
from notesynth.ui.student import student_home  # noqa: E402
from notesynth.ui.teach import lecturer_home  # noqa: E402

st.markdown(CSS, unsafe_allow_html=True)

qp = st.query_params
if qp.get("login"):                       # back from a passkey sign-in
    code = qp.get("login")
    del st.query_params["login"]
    res = call("POST", "/auth/exchange", json={"code": code})
    if res:
        st.session_state.token, st.session_state.user = res["token"], res["user"]
        st.session_state.pop("_signed_out", None)
        remember(res["token"])
if qp.get("join"):                        # scanned the classroom QR code
    st.session_state.pending_join = qp.get("join")
    del st.query_params["join"]
if qp.get("reset"):                       # "Choose a new password" link from the email
    st.session_state.reset_token = qp.get("reset")
    st.session_state.auth_view = "reset"
    del st.query_params["reset"]
restore_session()
if qp.get("verify"):                      # "Confirm my email" link from the email
    tok = qp.get("verify")
    del st.query_params["verify"]
    handle_verify_link(tok)
cookie_writer()
if st.session_state.get("auth_view") == "reset":     # the reset page shows even if this browser is signed in
    apply_look()
    sign_in_page()
elif not st.session_state.get("token"):
    if not st.session_state.get("auth_view") and not st.session_state.get("pending_join") \
            and not st.session_state.get("mfa_ticket") and st.session_state.get("page") != "lectreq":
        go = home_page()                  # the home page, until Sign in / Create account is pressed
        if go:
            st.session_state.auth_view = go
            if go in ("signin", "signup"):
                st.session_state["vt-auth"] = go
            st.rerun()
    else:
        apply_look()
        if st.session_state.get("pending_join"):
            st.info(f"Sign in (or create an account) to join the class with code **{st.session_state.pending_join}**.")
        sign_in_page()
else:
    nav_from_url()                        # a refresh or the browser's Back button: reopen that screen
    apply_look()
    user = api("GET", "/me")
    st.session_state.user = user
    # 2 Nov: the profile menu's place is reserved BEFORE the page, so it is at the same place on every screen.
    # (Placed after the page, as before, it moved whenever the page changed, and the menu you had just used stayed
    # behind as a faded copy.) It is filled in at the end, once the page has said who you are (e.g. class rep).
    menu_slot = st.container()
    help_slot = st.container()            # 3 Nov: the "?" (what each feature on this page does), same idea
    flash()
    if st.session_state.get("page") not in ("profile",):
        unverified_banner(user)
    deletion_banner(user)                 # 10 Nov: "Your account will be deleted on ..." + Cancel, on every page
    if user["role"] == "admin":
        admin_home(user)
    elif user["role"] == "lecturer":
        lecturer_home(user)
    else:
        student_home(user)
    with menu_slot:
        profile_menu(user)                # top-right: picture -> Dark mode, Settings, Profile & security, Sign out
    with help_slot:
        help_button(user)                 # bottom-right, just above the bug button
    bug_button()                          # bottom-right on every screen (22 Oct)
    nav_to_url()

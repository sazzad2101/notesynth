"""
Account screens: sign in / create account, Request lecturer access (interface v5), and the two pages
every role reaches from the bottom of the sidebar - Settings (fonts, theme colour) and Profile & security
(authenticator-app 2FA and passkeys).
"""

import streamlit as st

from notesynth import design as DS
from notesynth.config import PUBLIC_API_URL, REQUIRE_EMAIL_VERIFICATION
from notesynth.ui import look
from notesynth.ui.common import api, avatar_html, call, date, esc, mode, my_prefs, new_design, view_tabs

def signed_in(res):
    from notesynth.ui.common import remember
    st.session_state.pop("_signed_out", None)
    st.session_state.token, st.session_state.user = res["token"], res["user"]
    remember(res["token"])
    st.session_state.pop("mfa_ticket", None)
    st.session_state.page = None
    st.rerun()


def university_chip(email):
    """Shows which university an email belongs to, worked out from its domain (nobody types it in)."""
    if "@" not in (email or "") or "." not in email.rsplit("@", 1)[-1]:
        return
    r = call("GET", "/auth/university", params={"email": email.strip()})
    if r and r["university"]:
        st.markdown(f"<span class='ns-tag'>{esc(r['university'])} · detected from your email</span>",
                    unsafe_allow_html=True)
    elif r:
        st.markdown("<span class='ns-tag warn'>This university isn't on NoteSynth yet</span>", unsafe_allow_html=True)


def brand():
    st.markdown("<div class='ns-brand' style='font-size:2rem'>NoteSynth</div>", unsafe_allow_html=True)
    st.caption("One complete set of class notes, built from everyone's")


def to_home():
    for k in ("auth_view", "mfa_ticket", "unverified_email", "forgot_sent", "reset_token", "check_email"):
        st.session_state.pop(k, None)
    st.session_state.page = None
    st.rerun()


def open_view(view):
    st.session_state.auth_view = view
    st.rerun()


def back_home_button(key="to-home"):
    if st.button("← Back to home", key=key):
        to_home()


def show_dev_link(res, what):
    """While testing on this computer there is no email server: show the link the email contains.
    (Only when NOTESYNTH_DEV_EMAIL_LINKS is on - START-NOTESYNTH sets it, SHARE-WITH-A-FRIEND never does.)"""
    if res and res.get("dev_link"):
        st.markdown(f"<div class='ns-devlink'><b>Testing on this computer</b> - no email server is connected yet, so "
                    f"the email was saved in <code>data/outbox</code>. Its {what} link: "
                    f"<a href='{esc(res['dev_link'])}' target='_self'>open it here</a></div>", unsafe_allow_html=True)


def flash():
    f = st.session_state.pop("flash", None)
    if f:
        getattr(st, f[0])(f[1])


def after_signup(res, email):
    """Sign-up worked. On the deployed site (email confirmation required) the account waits for the link;
    locally it signs straight in and a banner asks to confirm the address later."""
    if res.get("verify_required"):
        st.session_state.check_email = {"email": res.get("email", email), "dev_link": res.get("dev_link")}
        st.session_state.auth_view = "checkemail"
        st.rerun()
    if res.get("dev_link"):
        st.session_state.verify_dev_link = res["dev_link"]
    signed_in(res)


def sign_in_page():
    view = st.session_state.get("auth_view")
    if st.session_state.get("page") == "lectreq" or view == "lecturer":
        request_lecturer_page()
        return
    if view == "forgot":
        forgot_page(); return
    if view == "reset":
        reset_page(); return
    if view == "checkemail":
        check_email_page(); return
    back_home_button()
    brand()
    flash()
    if st.session_state.get("mfa_ticket"):                # step 2 of 2
        st.markdown("#### Two-step verification")
        with st.form("mfa"):
            code = st.text_input("6-digit code from your authenticator app (or a recovery code)", max_chars=20)
            if st.form_submit_button("Verify", type="primary"):
                res = call("POST", "/auth/login/2fa", json={"ticket": st.session_state.mfa_ticket, "code": code})
                if res:
                    signed_in(res)
        if st.button("← Back"):
            st.session_state.pop("mfa_ticket", None); st.rerun()
        return
    tab = view_tabs({"signin": "Sign in", "signup": "Create account"}, "auth")
    if tab == "signin":
        with st.form("login"):
            email = st.text_input("University email")
            pw = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in", type="primary", use_container_width=True):
                try:
                    res = api("POST", "/auth/login", json={"email": email, "password": pw})
                except RuntimeError as e:
                    res = None
                    st.error(str(e))
                    if "confirm your email" in str(e).lower():
                        st.session_state.unverified_email = email.strip()
                if res and res.get("mfa_required"):
                    st.session_state.mfa_ticket = res["ticket"]; st.rerun()
                elif res:
                    signed_in(res)
        if st.session_state.get("unverified_email"):
            ue = st.session_state.unverified_email
            st.caption(f"Didn't get the confirmation email for {ue}? Check your spam folder, or:")
            if st.button("Send the confirmation link again", key="resend"):
                r = call("POST", "/auth/resend-verification", json={"email": ue})
                if r:
                    st.success(f"If {ue} has an unconfirmed account, a new link is on its way.")
                    show_dev_link(r, "confirmation")
        a, b = st.columns(2)
        a.markdown(f"<a href='{PUBLIC_API_URL}/passkey/login' target='_self'>Sign in with a passkey</a>",
                   unsafe_allow_html=True)
        with b.container(key="forgot-row"):
            if st.button("Forgot password?", key="to-forgot", type="tertiary"):
                open_view("forgot")
    else:
        email = st.text_input("University email", key="su_email", placeholder="you@mail.university.edu.my")
        university_chip(email)
        name = st.text_input("Full name", key="su_name")
        pw = st.text_input("Password (8+ characters)", type="password", key="su_pw")
        if st.button("Create account", type="primary", use_container_width=True, key="su_go"):
            res = call("POST", "/auth/signup", json={"email": email, "name": name, "password": pw, "role": "student"})
            if res:
                after_signup(res, email)
        st.caption("Every account starts as a student account."
                   + (" We'll email you a link to confirm your address." if REQUIRE_EMAIL_VERIFICATION else ""))
        st.divider()
        a, b = st.columns([2, 1.2], vertical_alignment="center")
        a.caption("Teaching here?")
        if b.button("Request lecturer access", key="to-lectreq", use_container_width=True):
            st.session_state.page = "lectreq"; st.rerun()


def forgot_page():
    if st.button("← Back to sign in", key="fp-back"):
        st.session_state.pop("forgot_sent", None)
        open_view("signin")
    st.markdown("# Forgot your password?")
    st.caption("Enter the email you signed up with. We'll send a link to choose a new password. "
               "It works for 1 hour, once.")
    sent = st.session_state.get("forgot_sent")
    if sent:
        st.success(f"If there's a NoteSynth account for **{sent['email']}**, we've sent it a link. "
                   "Check your inbox (and spam folder).")
        show_dev_link(sent, "reset")
        if st.button("Send another link", key="fp-again"):
            st.session_state.pop("forgot_sent", None); st.rerun()
        return
    with st.form("forgot"):
        email = st.text_input("University email")
        if st.form_submit_button("Send reset link", type="primary", use_container_width=True) and email.strip():
            r = call("POST", "/auth/forgot", json={"email": email.strip()})
            if r:
                st.session_state.forgot_sent = {"email": email.strip(), **r}
                st.rerun()


def reset_page():
    tok = st.session_state.get("reset_token", "")
    st.markdown("# Choose a new password")
    try:
        info = api("GET", f"/auth/reset/{tok}")
    except RuntimeError as e:
        st.error(str(e))
        if st.button("Ask for a new link", type="primary", key="rp-new"):
            st.session_state.pop("reset_token", None); open_view("forgot")
        if st.button("← Back to home", key="rp-home"):
            to_home()
        return
    st.caption(f"For **{esc(info['email'])}**. Setting it signs this account out on every other device.")
    with st.form("reset"):
        p1 = st.text_input("New password (8+ characters)", type="password")
        p2 = st.text_input("Type it again", type="password")
        if st.form_submit_button("Save new password", type="primary", use_container_width=True):
            if p1 != p2:
                st.error("The two passwords are different.")
            elif call("POST", "/auth/reset", json={"token": tok, "password": p1}):
                st.session_state.pop("reset_token", None)
                for k in ("token", "user", "prefs"):           # every older sign-in has just stopped working
                    st.session_state.pop(k, None)
                st.session_state["_cookie_set"] = ""
                st.session_state["_signed_out"] = True
                st.session_state.flash = ("success", "Password changed. Sign in with your new password.")
                st.session_state["vt-auth"] = "signin"
                open_view("signin")


def check_email_page():
    ce = st.session_state.get("check_email") or {}
    back_home_button("ce-home")
    st.markdown("# Check your email")
    st.markdown(f"We sent a confirmation link to **{esc(ce.get('email', 'your address'))}**. Open it to finish "
                "creating your account - the link works for 3 days.")
    st.caption("Nothing there? Check the spam folder, or send it again.")
    show_dev_link(ce, "confirmation")
    a, b = st.columns(2)
    if a.button("Send the link again", key="ce-again", use_container_width=True):
        r = call("POST", "/auth/resend-verification", json={"email": ce.get("email", "")})
        if r:
            st.session_state.check_email = {**ce, "dev_link": r.get("dev_link")}
            st.toast("Sent again")
            st.rerun()
    if b.button("I've confirmed it - sign in", key="ce-signin", type="primary", use_container_width=True):
        st.session_state["vt-auth"] = "signin"
        open_view("signin")


def handle_verify_link(tok):
    """?verify=<token> from the confirmation email."""
    try:
        res = api("POST", "/auth/verify", json={"token": tok})
    except RuntimeError as e:
        st.session_state.flash = ("error", f"{e}")
        if not st.session_state.get("token"):
            st.session_state.auth_view = "signin"
        return
    st.session_state.pop("verify_dev_link", None)
    if st.session_state.get("token"):
        st.session_state.flash = ("success", "Your email is confirmed.")
    elif res.get("token"):
        from notesynth.ui.common import remember
        st.session_state.pop("_signed_out", None)
        st.session_state.token, st.session_state.user = res["token"], res["user"]
        remember(res["token"])
        st.session_state.flash = ("success", "Your email is confirmed. Welcome to NoteSynth!")
    else:
        st.session_state.flash = ("success", "Your email is confirmed. Sign in to continue.")
        st.session_state.auth_view = "signin"
        st.session_state["vt-auth"] = "signin"


def unverified_banner(user):
    """Signed in but the email address isn't confirmed yet.
    5 Nov: switched off with email confirmation (REQUIRE_EMAIL_VERIFICATION) - while it's off (testing, sharing with
    friends, no mail server) nobody is asked to confirm anything. Setting it to true on the real server brings this,
    the "Email confirmed" tag and the sign-in check back together."""
    if not REQUIRE_EMAIL_VERIFICATION or user.get("email_verified", True):
        return
    with st.container(border=True, key="unverified"):
        a, b = st.columns([3.2, 1], vertical_alignment="center")
        a.markdown(f"**Confirm your email.** We sent a link to {esc(user['email'])}. "
                   "It lets you reset your password if you ever forget it.")
        if b.button("Send again", key="uv-send", use_container_width=True):
            r = call("POST", "/me/verification")
            if r:
                st.session_state.verify_dev_link = r.get("dev_link")
                st.toast("Sent - check your inbox")
        show_dev_link({"dev_link": st.session_state.get("verify_dev_link")}, "confirmation")


def request_lecturer_page():
    if st.button("← Back to sign in", key="lr-back"):
        st.session_state.page = None
        open_view("signin")
    st.markdown("# Request lecturer access")
    st.caption("Lecturers can create classes and see each class's dashboard. Someone already verified at your "
               "university will check your request.")
    email = st.text_input("University email", key="lr_email")
    university_chip(email)
    name = st.text_input("Full name", key="lr_name", placeholder="Dr. ...")
    pw = st.text_input("Password (8+ characters)", type="password", key="lr_pw")
    dept = st.text_input("School or department", key="lr_dept", placeholder="e.g. School of Computing")
    prof = st.text_input("Link to your staff profile", key="lr_prof", placeholder="e.g. apu.edu.my/staff/your-name")
    st.caption("Helps the reviewer confirm you teach here.")
    teaches = st.text_input("Classes you teach (optional)", key="lr_teach", placeholder="e.g. CT087-3-3 Machine Learning")
    sid = st.file_uploader("Photo of your staff ID card (required)", type=["jpg", "jpeg", "png", "webp"], key="lr_sid",
                           max_upload_size=8)
    st.caption("Only the people who check your request see it: the administrator and verified lecturers at your "
               "university. It's deleted once you're approved.")
    if st.button("Send request", type="primary", use_container_width=True, key="lr_go"):
        if sid is None:
            st.error("Add a photo of your staff ID card - it's needed to check your request.")
        else:
            res = call("POST", "/auth/signup/lecturer",
                       data={"email": email, "name": name, "password": pw, "department": dept, "profile_url": prof,
                             "teaches": teaches},
                       files={"staff_id": (sid.name, sid.getvalue(), sid.type or "image/jpeg")})
            if res:
                st.session_state.page = None
                after_signup(res, email)
    st.caption("A verified lecturer at your university, or the administrator, will look at your request. "
               "Sign in any time to see whether it has been approved.")


def pending_lecturer_home(user):
    from notesynth.ui.common import sidebar
    page = sidebar(user, [("Lecturer access", "waiting", ":material/hourglass_top:")], "Lecturer · waiting for approval")
    if page == "settings":
        settings_page(user); return
    if page == "profile":
        profile_page(user); return
    st.markdown("# Almost there")
    if user["lecturer_status"] == "declined":
        st.warning("Your request for lecturer access was declined. Contact the NoteSynth administrator if you think "
                   "this is a mistake.")
    else:
        st.info("Your request for lecturer access is waiting for a verified lecturer at your university, or the "
                "administrator, to approve it. Once approved, your class dashboard appears here.")
    # 2 Nov: requests need a staff ID photo; older requests (and declined ones) can add or change it here
    with st.container(border=True):
        has = user.get("has_staff_id")
        st.markdown("**Staff ID photo** " + ("<span class='ns-tag'>Added</span>" if has
                                             else "<span class='ns-tag warn'>Needed</span>"), unsafe_allow_html=True)
        st.caption("Only the administrator and verified lecturers at your university see it, to check your request. "
                   "It's deleted once you're approved.")
        n = st.session_state.get("_sid_n", 0)
        up = st.file_uploader("Change the photo" if has else "Add a photo of your staff ID card",
                              type=["jpg", "jpeg", "png", "webp"], key=f"sid-up-{n}", max_upload_size=8)
        if up is not None:
            st.session_state._sid_n = n + 1
            if call("PUT", "/me/staff-id", files={"file": (up.name, up.getvalue(), up.type or "image/jpeg")},
                    ok="Staff ID photo saved"):
                st.rerun()


def qr_png(text):
    import io
    import segno
    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="png", scale=6, border=2)
    return buf.getvalue()


def profile_page(user):
    st.markdown("# Profile & security")
    with st.container(border=True, key="profile-card"):
        a, b = st.columns([1, 3.4], vertical_alignment="center")
        a.markdown(avatar_html(user, 96), unsafe_allow_html=True)
        verified = "" if not REQUIRE_EMAIL_VERIFICATION else (
            "<span class='ns-tag'>Email confirmed</span>" if user.get("email_verified", True)
            else "<span class='ns-tag warn'>Email not confirmed yet</span>")
        b.markdown(f"**{esc(user['name'])}**  \n{esc(user['email'])} {verified}  \n"
                   f"{esc(user['institution'] or '')} · {user['role']}", unsafe_allow_html=True)
        n = st.session_state.get("_av_up", 0)
        with st.expander("Change profile picture" if user.get("has_avatar") else "Add a profile picture"):
            st.caption("JPG, PNG or WEBP, up to 8 MB. It's cropped to a square. Only you see it, at the top-right "
                       "and here - other students never see who wrote what.")
            up = st.file_uploader("Picture", type=["jpg", "jpeg", "png", "webp"], key=f"av-up-{n}",
                                  label_visibility="collapsed")
            if up is not None:
                r = call("PUT", "/me/avatar", files={"file": (up.name, up.getvalue(), up.type or "image/jpeg")},
                         ok="Profile picture saved")
                st.session_state._av_up = n + 1          # empty the uploader so it doesn't upload again
                if r:
                    st.session_state.user = {**user, **r}
                    st.rerun()
            if user.get("has_avatar") and st.button("Remove picture", key="av-rm"):
                r = call("DELETE", "/me/avatar", ok="Profile picture removed")
                if r:
                    st.session_state.user = {**user, **r}
                    st.rerun()
    unverified_banner(user)
    sec = call("GET", "/me/security")
    if sec is None:
        return

    st.markdown("#### Password")
    with st.container(border=True):
        n = st.session_state.get("_pw_form", 0)
        with st.expander("Change password"):
            with st.form(f"chpw-{n}"):
                cur = st.text_input("Current password", type="password")
                p1 = st.text_input("New password (8+ characters)", type="password")
                p2 = st.text_input("New password again", type="password")
                if st.form_submit_button("Change password", type="primary"):
                    if p1 != p2:
                        st.error("The two new passwords are different.")
                    else:
                        r = call("POST", "/me/password", json={"current": cur, "new": p1})
                        if r:
                            from notesynth.ui.common import remember
                            st.session_state.token, st.session_state.user = r["token"], r["user"]
                            remember(r["token"])
                            st.session_state._pw_form = n + 1
                            st.session_state.flash = ("success", "Password changed. You've been signed out on "
                                                      "your other devices.")
                            st.rerun()
        flash()
        st.caption("Forgot it? Sign out and use **Forgot password?** on the sign-in page.")

    st.markdown("#### Two-step verification")
    with st.container(border=True):
        if st.session_state.get("new_recovery_codes"):
            st.success("Two-step verification is on.")
            st.markdown("**Save these recovery codes.** Each one works once if you lose your phone. "
                        "They won't be shown again.")
            codes = st.session_state.new_recovery_codes
            st.code("\n".join(codes), language=None)
            st.download_button("Download recovery codes", "NoteSynth recovery codes\n\n" + "\n".join(codes) + "\n",
                               file_name="notesynth-recovery-codes.txt")
            if st.button("I've saved them"):
                st.session_state.pop("new_recovery_codes"); st.rerun()
        elif sec["totp_enabled"]:
            st.markdown(f"✅ **On** - signing in with a password also asks for the code from your authenticator app. "
                        f"Recovery codes left: **{sec['recovery_codes_left']}** of 8.")
            with st.expander("Turn off two-step verification"):
                code = st.text_input("Current code from the app (or a recovery code)", key="tfa_off")
                if st.button("Turn off", type="primary") and code:
                    if call("POST", "/me/2fa/disable", json={"code": code}, ok="Two-step verification turned off"):
                        st.rerun()
        elif st.session_state.get("totp_setup"):
            t = st.session_state.totp_setup
            st.markdown("**1.** Open an authenticator app (Google Authenticator, Microsoft Authenticator, "
                        "1Password, Authy…) and scan this code:")
            c1, c2 = st.columns([1, 2])
            c1.image(qr_png(t["uri"]), width=190)
            c2.caption("Can't scan? Enter this key in the app instead:")
            c2.code(" ".join(t["secret"][i:i + 4] for i in range(0, len(t["secret"]), 4)), language=None)
            st.markdown("**2.** Enter the 6-digit code the app shows:")
            code = st.text_input("Code", max_chars=6, key="tfa_code", label_visibility="collapsed", placeholder="123456")
            a, b = st.columns([1, 4])
            if a.button("Turn on", type="primary") and code:
                r = call("POST", "/me/2fa/confirm", json={"code": code})
                if r:
                    st.session_state.pop("totp_setup", None)
                    st.session_state.new_recovery_codes = r["recovery_codes"]
                    st.rerun()
            if b.button("Cancel"):
                st.session_state.pop("totp_setup", None); st.rerun()
        else:
            st.markdown("**Off.** Add a second step to signing in with a password: a 6-digit code from an "
                        "authenticator app on your phone.")
            if st.button("Set up two-step verification", type="primary"):
                r = call("POST", "/me/2fa/start")
                if r:
                    st.session_state.totp_setup = r; st.rerun()

    st.markdown("#### Passkeys")
    with st.container(border=True):
        st.caption("Sign in with Touch ID, your phone or a security key - no password. A passkey sign-in is already "
                   "two-step (your device + your fingerprint or PIN), so it doesn't ask for the app code.")
        for p in sec["passkeys"]:
            a, b = st.columns([5, 1])
            used = f" · last used {date(p['last_used_at'])}" if p["last_used_at"] else " · not used yet"
            a.markdown(f"**{esc(p['name'])}**  \n<span class='ns-cap'>Added {date(p['created_at'])}{used}</span>",
                       unsafe_allow_html=True)
            if b.button("Remove", key=f"pk{p['id']}"):
                if call("DELETE", f"/me/passkeys/{p['id']}", ok="Passkey removed"):
                    st.rerun()
        if not sec["passkeys"]:
            st.markdown("No passkeys yet.")
        if st.session_state.get("passkey_url"):
            st.link_button("Open the passkey page →", st.session_state.passkey_url, type="primary")
            st.caption("It opens in a new tab. When it says the passkey was added, come back here and press Refresh.")
            if st.button("Refresh"):
                st.session_state.pop("passkey_url", None); st.rerun()
        elif st.button("Add a passkey"):
            r = call("POST", "/me/passkeys/link")
            if r:
                st.session_state.passkey_url = r["url"]; st.rerun()


def settings_page(user):
    st.markdown("# Settings")
    if not new_design():
        st.info("Font and colour options are switched off: NoteSynth is using its original design. "
                "(To switch: DESIGN-NEW in the NoteSynth folder.)")
        return
    p = my_prefs()
    every = [g for _, _, g in list(DS.APP_FONTS.values()) + list(DS.NOTE_FONTS.values()) if g]
    st.markdown(f"<style>{look._fonts_link(*every)}</style>", unsafe_allow_html=True)
    # The three choices are saved ONLY when the user clicks one (on_change), and "Back to the default look"
    # moves the choices on screen too. (Before 21 Oct, a choice still showing the old value after a reset was
    # saved again on the next click, so the look drifted away from the default.)
    fields = {"set-app-font": "app_font", "set-note-font": "note_font", "set-accent": "accent"}
    for k, f in fields.items():
        if st.session_state.get(k) != p[f]:
            st.session_state[k] = p[f]                  # e.g. changed on another device: show what is saved

    with st.container(border=True):
        st.markdown("#### App font")
        st.caption("For NoteSynth's own words: menus, tabs, buttons, headings. Your notes keep the notes font.")
        pick = st.radio("App font", list(DS.APP_FONTS), format_func=lambda k: DS.APP_FONTS[k][0], key="set-app-font",
                        label_visibility="collapsed", on_change=_save_pref, args=("set-app-font", "app_font"))
        stack = DS.APP_FONTS[pick][1] or '"Source Sans Pro", "Source Sans 3", sans-serif'
        st.markdown(f"<style>.stApp .ns-prev-app, .stApp .ns-prev-app *{{font-family:{stack} !important}}</style>"
                    f"<div class='ns-prev-app' style='font-size:1.5rem;margin:.2rem 0'>Computer Networks · "
                    f"Personal · Synthesised · Update class notes</div>", unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown("#### Notes font")
        st.caption("For everything you study: your notebook, the class notes, tasks and questions.")
        pick = st.radio("Notes font", list(DS.NOTE_FONTS), format_func=lambda k: DS.NOTE_FONTS[k][0],
                        key="set-note-font", label_visibility="collapsed",
                        on_change=_save_pref, args=("set-note-font", "note_font"))
        stack = DS.NOTE_FONTS[pick][1] or '"Source Sans Pro", "Source Sans 3", sans-serif'
        st.markdown(f"<style>.stApp .ns-prev-note, .stApp .ns-prev-note *{{font-family:{stack} !important}}</style>"
                    f"<div class='ns-prev-note' style='font-size:1.02rem;line-height:1.65;margin:.2rem 0'>"
                    f"<b>Flow and congestion control</b><br>Flow control protects a slow receiver from a fast sender, "
                    f"using the receiver's window size. A /24 network has 256 addresses, 254 usable.</div>",
                    unsafe_allow_html=True)
    with st.container(border=True):
        st.markdown("#### Theme colour")
        st.caption("Buttons, the open tab and the selected week. Light or dark mode is separate (see below).")
        keys = list(DS.ACCENTS)
        dark = mode() == "dark"
        dots = "".join(f"<span title='{DS.ACCENTS[k][0]}' style='display:inline-block;width:22px;height:22px;"
                       f"border-radius:50%;margin-right:8px;border:1px solid rgba(128,128,128,.35);"
                       f"background:{DS.ACCENTS[k][2] if dark else DS.ACCENTS[k][1]}'></span>" for k in keys)
        st.markdown(dots, unsafe_allow_html=True)
        st.radio("Theme colour", keys, format_func=lambda k: DS.ACCENTS[k][0], key="set-accent", horizontal=True,
                 label_visibility="collapsed", on_change=_save_pref, args=("set-accent", "accent"))
        if dark:
            st.caption("In dark mode each colour is the same shade, only brighter, so it shows up on black. "
                       "Grey-ish becomes a light grey.")
    if user.get("role") == "student":             # 29 Oct: notifications when live questions start
        with st.container(border=True):
            st.markdown("#### Notifications")
            st.caption("A notification on this device when your lecturer starts live questions in one of your classes. "
                       "Turn it on separately on each device you use.")
            from notesynth.ui.pushui import push_box
            push_box("settings")
    st.caption("Light or dark: use the Dark mode switch in the profile menu (your picture, top-right). Dark mode is pure black.")
    st.button("Back to the default look", on_click=_reset_look)


def _save_pref(key, field):
    """A font or colour was clicked: save just that choice."""
    r = call("PUT", "/me/prefs", json={field: st.session_state.get(key)})
    if r:
        st.session_state.prefs = r


def _reset_look():
    """Back to Cormorant Garamond + Atkinson Hyperlegible + Graphite (light/dark stays as it is), and move the
    choices on screen to match."""
    r = call("DELETE", "/me/prefs")
    if r:
        st.session_state.prefs = r
        st.session_state["set-app-font"] = r["app_font"]
        st.session_state["set-note-font"] = r["note_font"]
        st.session_state["set-accent"] = r["accent"]
        st.toast("Back to the default look")


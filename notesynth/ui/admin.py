"""
Administrator screens (interface v5). Sidebar: Lecturer approvals · Universities (· Usage, added later).
The administrator exists for moderation and support: no admin screen shows notes or who wrote what.
"""
import streamlit as st

from notesynth.ui.common import api, approve_lecturer_button, approve_lecturer_confirm, call, date, esc, pl, sidebar, staff_id_view, view_tabs

ITEMS = [("Lecturer approvals", "approvals", ":material/verified_user:"),
         ("Email verification", "verify", ":material/mark_email_read:"),
         ("Universities", "universities", ":material/account_balance:"),
         ("Usage", "usage", ":material/monitoring:"),
         ("Bug reports", "bugs", ":material/bug_report:")]


def verification_page():
    """6 Nov: students whose confirmation code never arrived (often blocked by university mail) send their student ID
    number and a photo of the card. Approving confirms the account, like typing the code."""
    st.markdown("# Email verification")
    st.caption("Students whose confirmation code never arrived. Check that the student ID matches the name, email and "
               "university, then approve.")
    v = call("GET", "/admin/manual-verifications")
    if v is None:
        return
    sel = view_tabs({"wait": f"Waiting ({len(v['pending'])})", "ok": f"Approved ({len(v['approved'])})",
                     "no": f"Declined ({len(v['declined'])})"}, "manualv")
    if sel == "wait":
        if not v["pending"]:
            st.caption("Nobody is waiting.")
        for r in v["pending"]:
            with st.container(border=True):
                st.markdown(f"**{esc(r['name'])}**<br><span class='ns-cap'>{esc(r['email'])}"
                            + (f" · {esc(r['university'])}" if r["university"] else " · <i>university not recognised</i>")
                            + "</span>", unsafe_allow_html=True)
                st.markdown(f"<span class='ns-cap'>Student ID number: <b>{esc(r['student_number'])}</b> · Requested "
                            f"{date(r['requested_at'])}</span>", unsafe_allow_html=True)
                _photo(r)
                k = f"mv-{r['id']}"
                if st.session_state.get(k + "-decline"):
                    reason = st.text_input("Reason (optional - the student sees it)", key=k + "-reason",
                                           placeholder="e.g. The photo is blurry / the name doesn't match")
                    a, b, _ = st.columns([1, 1, 3])
                    if a.button("Decline", type="primary", key=k + "-dyes", use_container_width=True):
                        call("POST", f"/admin/manual-verifications/{r['id']}", json={"approve": False, "note": reason},
                             ok="Declined")
                        st.session_state.pop(k + "-decline", None); st.rerun()
                    if b.button("Cancel", key=k + "-dno", use_container_width=True):
                        st.session_state.pop(k + "-decline", None); st.rerun()
                elif st.session_state.get(k + "-approve"):
                    st.markdown(f"Confirm **{esc(r['name'])}**'s account? They'll be able to sign in straight away.")
                    a, b, _ = st.columns([1.2, 1, 2.8])
                    if a.button("Yes, approve", type="primary", key=k + "-ayes", use_container_width=True):
                        call("POST", f"/admin/manual-verifications/{r['id']}", json={"approve": True},
                             ok="Approved - the account is confirmed")
                        st.session_state.pop(k + "-approve", None); st.rerun()
                    if b.button("Cancel", key=k + "-ano", use_container_width=True):
                        st.session_state.pop(k + "-approve", None); st.rerun()
                else:
                    a, b, _ = st.columns([1, 1, 3])
                    if a.button("Approve", type="primary", key=k + "-ok", use_container_width=True):
                        st.session_state[k + "-approve"] = True; st.rerun()
                    if b.button("Decline", key=k + "-no", use_container_width=True):
                        st.session_state[k + "-decline"] = True; st.rerun()
    if sel == "ok":
        if not v["approved"]:
            st.caption("No manual approvals yet.")
        for r in v["approved"]:
            st.markdown(f"**{esc(r['name'])}** · {esc(r['email'])}<br><span class='ns-cap'>Student ID "
                        f"{esc(r['student_number'])} · approved by {esc(r['decided_by'] or 'the administrator')}"
                        f"{' · ' + date(r['decided_at']) if r['decided_at'] else ''}</span>", unsafe_allow_html=True)
        st.caption("The ID photo is deleted once a request is approved.")
    if sel == "no":
        if not v["declined"]:
            st.caption("Nothing declined.")
        for r in v["declined"]:
            a, b = st.columns([5, 1.4], vertical_alignment="center")
            a.markdown(f"**{esc(r['name'])}** · {esc(r['email'])}<br><span class='ns-cap'>"
                       f"{esc(r['note'] or 'No reason given')}{' · ' + date(r['decided_at']) if r['decided_at'] else ''}"
                       "</span>", unsafe_allow_html=True)
            if b.button("Reconsider", key=f"mvrc-{r['id']}", use_container_width=True):
                call("POST", f"/admin/manual-verifications/{r['id']}/reconsider", ok="Back under Waiting"); st.rerun()


def _photo(r):
    k = f"mv-show-{r['id']}"
    if not r.get("has_photo"):
        st.caption("No photo.")
        return
    shown = st.session_state.get(k)
    if st.button("Hide student ID" if shown else "View student ID", icon=":material/badge:", key=k + "-btn"):
        st.session_state[k] = not shown; st.rerun()
    if shown:
        try:
            st.image(api("GET", f"/admin/manual-verifications/{r['id']}/photo", raw=True), width=420)
        except RuntimeError as e:
            st.caption(str(e))


def approvals_page():
    st.markdown("# Lecturer approvals")
    st.caption("Requests for lecturer access, across all universities")
    v = call("GET", "/lecturer-requests")
    if v is None:
        return
    sel = view_tabs({"wait": f"Waiting ({len(v['pending'])})", "ok": f"Approved ({len(v['approved'])})",
                     "no": f"Declined ({len(v['declined'])})"}, "approvals")
    if sel == "wait":
        if not v["pending"]:
            st.caption("Nobody is waiting.")
        for r in v["pending"]:
            with st.container(border=True):
                first = r["colleagues_can_approve"] == 0
                tag = ("First lecturer at this university" if first
                       else f"{pl(r['colleagues_can_approve'], 'lecturer')} can also approve")
                st.markdown(f"**{esc(r['name'])}**<br><span class='ns-cap'>{esc(r['email'])} · {esc(r['university'])}"
                            + (f" · {esc(r['department'])}" if r["department"] else "")
                            + f"</span> <span class='ns-tag{' warn' if first else ''}'>{tag}</span>", unsafe_allow_html=True)
                bits = [f"Staff profile: {esc(r['profile_url'])}" if r["profile_url"] else "No staff profile link given.",
                        f"Teaches {esc(r['teaches'])}" if r["teaches"] else "", f"Requested {date(r['requested_at'])}"]
                st.markdown(f"<span class='ns-cap'>{' · '.join(b for b in bits if b)}</span>", unsafe_allow_html=True)
                staff_id_view(r)
                if first:
                    st.caption("No verified lecturer here yet, so only an administrator can approve.")
                k = f"lr-{r['id']}"
                if approve_lecturer_confirm(r, k):
                    pass
                elif st.session_state.get(k + "-decline"):
                    reason = st.text_input("Reason (optional, kept on record)", key=k + "-reason",
                                           placeholder="e.g. Student ID address, no staff profile")
                    a, b, _ = st.columns([1, 1, 3])
                    if a.button("Decline", type="primary", key=k + "-dyes", use_container_width=True):
                        call("POST", f"/lecturer-requests/{r['id']}", json={"approve": False, "reason": reason},
                             ok="Declined")
                        st.session_state.pop(k + "-decline", None); st.rerun()
                    if b.button("Cancel", key=k + "-dno", use_container_width=True):
                        st.session_state.pop(k + "-decline", None); st.rerun()
                else:
                    a, b, _ = st.columns([1, 1, 3])
                    with a:
                        approve_lecturer_button(r, k)
                    if b.button("Decline", key=k + "-no", use_container_width=True):
                        st.session_state[k + "-decline"] = True; st.rerun()
    if sel == "ok":
        if not v["approved"]:
            st.caption("No approved lecturers yet.")
        for r in v["approved"]:
            a, b = st.columns([5, 1.4], vertical_alignment="center")
            a.markdown(f"**{esc(r['name'])}** · {esc(r['university'])}<br><span class='ns-cap'>Approved by "
                       f"{esc(r['decided_by'] or 'the administrator')}{' · ' + date(r['decided_at']) if r['decided_at'] else ''}"
                       "</span>", unsafe_allow_html=True)
            if b.button("Withdraw access", key=f"wd-{r['id']}", use_container_width=True):
                call("POST", f"/lecturer-requests/{r['id']}", json={"approve": False, "reason": "Access withdrawn"},
                     ok="Access withdrawn"); st.rerun()
        st.caption('"Approved by" shows the chain: the administrator approves the first lecturer at a university, '
                   "who can then approve colleagues.")
    if sel == "no":
        if not v["declined"]:
            st.caption("Nothing declined.")
        for r in v["declined"]:
            a, b = st.columns([5, 1.4], vertical_alignment="center")
            a.markdown(f"**{esc(r['name'])}** · {esc(r['email'])} · {esc(r['university'])}<br><span class='ns-cap'>"
                       f"{esc(r['reason'] or 'No reason given')}{' · ' + date(r['decided_at']) if r['decided_at'] else ''}"
                       "</span>", unsafe_allow_html=True)
            if b.button("Reconsider", key=f"rc-{r['id']}", use_container_width=True,
                        help="Puts the request back under Waiting, to decide again."):
                call("POST", f"/lecturer-requests/{r['id']}/reopen", ok="Back under Waiting"); st.rerun()
    st.caption("Once a university has one verified lecturer, that lecturer can approve colleagues at the same university. "
               "Every decision is recorded, and access can be withdrawn later.")


def universities_page():
    st.markdown("# Universities")
    st.caption("Which email addresses can sign up, and which university each belongs to")
    queue = call("GET", "/admin/domain-requests") or []
    for q in queue:
        with st.container(border=True):
            st.markdown(f"**Unknown email domain: `{esc(q['domain'])}`** <span class='ns-tag warn'>Needs review</span><br>"
                        f"<span class='ns-cap'>{pl(q['attempts'], 'sign-up attempt')} · last {date(q['last_at'])}</span>",
                        unsafe_allow_html=True)
            k = f"dq-{q['domain']}"
            a, b = st.columns([2, 1])
            name = a.text_input("University name", key=k + "-name", placeholder="e.g. Universiti Malaya")
            parts = q["domain"].split(".")
            guess = ".".join(parts[1:]) if len(parts) > 3 else q["domain"]     # siswa.um.edu.my -> um.edu.my
            dom = b.text_input("Email domain", guess, key=k + "-dom", help="A domain also covers its sub-domains.")
            x, y, _ = st.columns([1.3, 1, 3])
            if x.button("Add university", type="primary", key=k + "-add", use_container_width=True) and name.strip():
                if call("POST", "/admin/universities", json={"name": name, "email_domain": dom}, ok="University added"):
                    st.rerun()
            if y.button("Reject", key=k + "-rej", use_container_width=True):
                call("POST", f"/admin/domain-requests/{q['domain']}/reject", ok="Rejected"); st.rerun()
    st.markdown("### Registered")
    world = call("GET", "/admin/world-list") or {}
    if world.get("count"):
        st.caption(f"New students from {world['count']:,} universities worldwide are put in their university "
                   f"automatically: it is added here the first time someone signs up from it (world list of "
                   f"{date(world.get('fetched') or '')} {(world.get('fetched') or '')[:4]}, Hipo university-domains-list, MIT licence). Domains not in "
                   "the list come to Needs review above. Joining a class is still up to each student.")
    rows = call("GET", "/admin/universities") or []
    for r in rows:
        with st.container(border=True):
            a, b = st.columns([5, 1], vertical_alignment="center")
            nolec = " <span class='ns-tag warn'>No lecturer yet</span>" if not r["lecturers"] else ""
            src = ("<span class='ns-tag'>World list</span>" if r.get("source") == "world"
                   else "<span class='ns-tag'>Added by admin</span>")
            doms = " ".join(f"`{esc(d)}`" for d in r.get("domains") or [r["email_domain"]])
            where = f"{esc(r['country'])} · " if r.get("country") else ""
            a.markdown(f"**{esc(r['name'])}** · {doms} {src}{nolec}<br>"
                       f"<span class='ns-cap'>{where}{pl(r['lecturers'], 'lecturer')} · {pl(r['students'], 'student')} · "
                       f"{pl(r['classes'], 'class')}</span>", unsafe_allow_html=True)
            k = f"uni-edit-{r['id']}"
            if b.button("Edit", key=k + "-btn", use_container_width=True):
                st.session_state[k] = not st.session_state.get(k); st.rerun()
            if st.session_state.get(k):
                nm = st.text_input("Name", r["name"], key=k + "-name")
                dm = st.text_input("Main email domain", r["email_domain"], key=k + "-dom")
                ex = st.text_input("Other email domains", ", ".join(r.get("extra_domains") or []), key=k + "-ex",
                                   placeholder="e.g. apiit.edu.my", help="Separate with commas. Leave empty for none.")
                if st.button("Save", key=k + "-save", type="primary"):
                    if call("PATCH", f"/admin/universities/{r['id']}",
                            json={"name": nm, "email_domain": dm, "extra_domains": ex}, ok="Saved"):
                        st.session_state.pop(k, None); st.rerun()
    with st.expander("Add a university", expanded=not rows):
        n = st.session_state.get("uni-n", 0)
        name = st.text_input("Name", key=f"uni-name-{n}", placeholder="e.g. Sunway University")
        dom = st.text_input("Email domain", key=f"uni-dom-{n}", placeholder="e.g. sunway.edu.my",
                            help="A domain also covers its sub-domains (apu.edu.my covers mail.apu.edu.my).")
        ex = st.text_input("Other email domains (optional)", key=f"uni-ex-{n}", placeholder="e.g. apiit.edu.my",
                           help="Separate with commas.")
        if st.button("Add university", type="primary", key=f"uni-add-{n}") and name.strip() and dom.strip():
            if call("POST", "/admin/universities", json={"name": name, "email_domain": dom, "extra_domains": ex},
                    ok="University added"):
                st.session_state["uni-n"] = n + 1; st.rerun()
    st.caption("Each university's classes, notes and searches are kept separate. Nobody at one university can see "
               "anything from another, unless a lecturer lets students from other universities join a class.")


def usage_page():
    st.markdown("# Usage")
    v = call("GET", "/admin/usage")
    if v is None:
        return
    m = st.columns(4)
    m[0].metric("Students", v["students"]); m[1].metric("Lecturers", v["lecturers"])
    m[2].metric("Classes", v["classes"]); m[3].metric("Class memberships", v["memberships"])
    m = st.columns(4)
    m[0].metric("Notebook pages", v["notes"]); m[1].metric("Class-notes builds", v["builds"])
    m[2].metric("Failed builds", v["failed_builds"]); m[3].metric("Ask questions", v["ask_questions"])
    st.metric("Model spend on class-notes builds (estimate)", f"${v['build_spend_usd']:.4f}",
              help="From token counts at DeepSeek's list price. Ask, photo reading and rewording are not included.")


# ------------------------------------------------------------------ bug reports (22 Oct)
def browser_label(ua):
    """'Safari on Mac' from a browser's User-Agent text."""
    ua = ua or ""
    name = ("Edge" if "Edg/" in ua else "Opera" if "OPR/" in ua else "Firefox" if "Firefox/" in ua
            else "Chrome" if ("Chrome/" in ua or "CriOS/" in ua) else "Safari" if "Safari/" in ua else "")
    osn = ("iPhone" if "iPhone" in ua else "iPad" if "iPad" in ua else "Android" if "Android" in ua
           else "Mac" if "Mac OS X" in ua else "Windows" if "Windows" in ua else "Linux" if "Linux" in ua else "")
    return " on ".join(x for x in (name, osn) if x) or "unknown browser"


def _when(iso):
    from datetime import datetime
    try:
        return datetime.fromisoformat(iso).strftime("%-d %b, %-I:%M %p").replace("AM", "am").replace("PM", "pm")
    except Exception:
        return iso or ""


def bugs_page():
    st.markdown("# Bug reports")
    st.caption("Sent with the bug button at the bottom-right of every screen. Only you (the system administrator) "
               "see these.")
    v = call("GET", "/admin/bugs")
    if v is None:
        return
    n = v["counts"]
    sel = view_tabs({"new": f"New ({n['new']})", "seen": f"Seen ({n['seen']})", "fixed": f"Fixed ({n['fixed']})",
                     "all": f"All ({len(v['reports'])})"}, "bugs")
    rows = [r for r in v["reports"] if sel == "all" or r["status"] == sel]
    if not rows:
        st.caption({"new": "No new reports.", "seen": "Nothing marked seen.", "fixed": "Nothing marked fixed yet.",
                    "all": "No bug reports yet."}[sel])
    for r in rows:
        with st.container(border=True, key=f"bug-{r['id']}"):
            tag = {"new": "<span class='ns-tag live'>New</span>", "seen": "<span class='ns-tag'>Seen</span>",
                   "fixed": "<span class='ns-tag ok'>Fixed</span>"}[r["status"]]
            st.markdown(f"<span class='ns-cap'>{esc(_when(r['at']))}</span> {tag}<br><b>{esc(r['where'] or r['page'])}</b>",
                        unsafe_allow_html=True)
            st.markdown(f"<div style='white-space:pre-wrap;margin:.3rem 0 .4rem'>{esc(r['text'])}</div>",
                        unsafe_allow_html=True)
            st.markdown(f"<span class='ns-cap'>{esc(r['name'])} · {esc(r['email'])} · {esc(r['role'])} · "
                        f"{esc(browser_label(r['browser']))}"
                        + (f" · address <code>{esc(r['page'])}</code>" if r["page"] and r["page"] != "?" else "")
                        + "</span>", unsafe_allow_html=True)
            if r["has_screenshot"]:
                with st.expander("Screenshot"):
                    try:
                        st.image(api("GET", f"/admin/bugs/{r['id']}/screenshot", raw=True))
                    except RuntimeError:
                        st.caption("Couldn't load the screenshot.")
            nxt = {"new": [("Mark seen", "seen"), ("Mark fixed", "fixed")], "seen": [("Mark fixed", "fixed"), ("Back to new", "new")],
                   "fixed": [("Reopen", "new")]}[r["status"]]
            cols = st.columns([1.2] * len(nxt) + [1, 4 - len(nxt)])
            for col, (label, status) in zip(cols, nxt):
                if col.button(label, key=f"bug-{r['id']}-{status}", use_container_width=True,
                              type="primary" if status == "fixed" else "secondary"):
                    call("POST", f"/admin/bugs/{r['id']}/status", json={"status": status}); st.rerun()
            if cols[len(nxt)].button("Delete", key=f"bug-{r['id']}-del", use_container_width=True):
                call("DELETE", f"/admin/bugs/{r['id']}", ok="Report deleted"); st.rerun()


def admin_home(user):
    new = (call("GET", "/admin/bugs/new-count") or {}).get("new", 0)
    waiting = (call("GET", "/admin/manual-verifications/count") or {}).get("pending", 0)
    items = [(f"Bug reports · {new}" if (it[1] == "bugs" and new) else
              f"Email verification · {waiting}" if (it[1] == "verify" and waiting) else it[0], *it[1:]) for it in ITEMS]
    page = sidebar(user, items, "System administrator · all universities")
    if page == "bugs":
        bugs_page()
        return
    if page == "verify":
        verification_page()
        return
    if page == "universities":
        universities_page()
    elif page == "usage":
        usage_page()
    elif page in ("settings", "profile"):
        from notesynth.ui import account
        (account.settings_page if page == "settings" else account.profile_page)(user)
    else:
        approvals_page()

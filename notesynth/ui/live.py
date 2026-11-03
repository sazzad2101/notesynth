"""
Live questions (sidebar section, 19 Oct): during the physical lecture, students send anonymous questions in
real time and say "me too" to others'. The lecturer or a class rep turns it on and off. The lecturer's screen
only shows the questions (no answer box), can hide or restrict, and can put them on the projector.
Everything is deleted when the session ends; only counts are kept.
"""
from datetime import datetime

import streamlit as st

from notesynth.config import PUBLIC_API_URL
from notesynth.ui.common import call, date, esc, go, guarded_text, pl


def live_items(items):
    """While any of your classes has live questions on, the sidebar's Live questions row gets a beating red dot
    (29 Oct; it used to say "· 1 live")."""
    rows = call("GET", "/me/live") or []
    if any(r["live"] for r in rows):
        st.markdown("<style>.st-key-nav-live button{position:relative}"
                    ".st-key-nav-live button::after{content:'';position:absolute;right:14px;top:50%;width:9px;height:9px;"
                    "margin-top:-4.5px;border-radius:50%;background:#e5484d;animation:ns-beat 1.6s ease-out infinite}"
                    "@keyframes ns-beat{0%{box-shadow:0 0 0 0 rgba(229,72,77,.55)}70%{box-shadow:0 0 0 8px rgba(229,72,77,0)}"
                    "100%{box-shadow:0 0 0 0 rgba(229,72,77,0)}}"
                    "@media (prefers-reduced-motion:reduce){.st-key-nav-live button::after{animation:none}}</style>",
                    unsafe_allow_html=True)
        return [(it[0], it[1], ":material/podcasts:") if isinstance(it, tuple) and it[1] == "live" else it
                for it in items]
    return items


def live_page(user):
    rows = call("GET", "/me/live")
    if rows is None:
        return
    if user["role"] != "lecturer":                 # 29 Oct: first visit - offer notifications for live questions
        from notesynth.ui.pushui import push_box
        push_box("banner")
    cid = st.session_state.get("live_class")
    if cid and any(r["class_id"] == cid for r in rows):
        live_detail(cid)
        return
    st.markdown("# Live questions")
    if not rows:
        st.caption("Join a class first." if user["role"] != "lecturer" else "Create a class first.")
        return
    for r in rows:
        with st.container(border=True):
            a, b = st.columns([3, 1.2], vertical_alignment="center")
            tag = (f" <span class='ns-tag live'>● Live now · {pl(r['questions'], 'question')}</span>" if r["live"]
                   else " <span class='ns-tag'>Off</span>")
            a.markdown(f"<div class='ns-code'>{esc(r['code'])}</div><b>{esc(r['name'])}</b>{tag}", unsafe_allow_html=True)
            if b.button("Open", key=f"live-open-{r['class_id']}", type="primary" if r["live"] else "secondary",
                        use_container_width=True):
                st.session_state.live_class = r["class_id"]
                st.rerun()


def _left(iso):
    try:
        end = datetime.fromisoformat(iso)
        now = datetime.now(end.tzinfo)
        mins = max(0, int((end - now).total_seconds() // 60))
        return f"{mins // 60} h {mins % 60:02d} min" if mins >= 60 else f"{mins} min"
    except Exception:
        return ""


def live_detail(cid):
    if st.button("← All classes", key="live-back"):
        st.session_state.pop("live_class", None); st.rerun()
    v = call("GET", f"/classes/{cid}/live")
    if v is None:
        return
    st.markdown(f"# {esc(v['name'])}")
    st.caption(f"{v['code']} · Live questions")
    from notesynth.ui.common import here
    here(v["name"])
    if v["can_manage"]:
        controls(v)
    if not v["live"]:
        st.info("Live questions are off in this class." + (" Start them when the lecture begins." if v["can_manage"]
                                                            else " Your lecturer or a class rep turns them on in class."),
                icon=":material/sensors_off:")
        if v["role"] == "lecturer":
            past_sessions(v)
        return
    if v["role"] != "lecturer":
        ask_box(v)
    if v["role"] == "lecturer":
        from notesynth.ui.teach import restrictions_list
        restrictions_list(cid)
    questions_live(cid)
    if v["role"] == "lecturer":
        past_sessions(v)


def controls(v):
    cid = v["class_id"]
    with st.container(border=True):
        if not v["live"]:
            a, b = st.columns([3, 1.3], vertical_alignment="center")
            a.markdown("**Start live questions** for this lecture. They turn off by themselves after 3 hours.")
            if b.button("Start", key=f"live-start-{cid}", type="primary", use_container_width=True):
                call("POST", f"/classes/{cid}/live/start", ok="Live questions are on"); st.rerun()
            return
        a, b, c = st.columns([2.6, 1.3, 1.1], vertical_alignment="center")
        a.markdown(f"<span class='ns-tag live'>● Live</span> &nbsp;<span class='ns-cap'>ends by itself in "
                   f"{_left(v['ends_at'])}</span>", unsafe_allow_html=True)
        if v["role"] == "lecturer" and v.get("screen_token"):
            b.link_button("Projector", f"{PUBLIC_API_URL}/live-screen/{v['screen_token']}", use_container_width=True,
                          help="Opens the questions full screen in a new tab, for the classroom projector.")
        k = f"live-end-{cid}"
        if st.session_state.get(k):
            st.warning("End live questions now? Every question is deleted; only the counts are kept.")
            y, n, _ = st.columns([1, 1, 3])
            if y.button("End now", type="primary", key=k + "-yes"):
                r = call("POST", f"/classes/{cid}/live/end")
                st.session_state.pop(k, None)
                if r and r.get("ended"):
                    st.toast(f"Ended - {pl(r['questions'], 'question')} from {pl(r['students'], 'student')}, deleted.")
                st.rerun()
            if n.button("Cancel", key=k + "-no"):
                st.session_state.pop(k, None); st.rerun()
        elif c.button("End", key=k + "-btn", use_container_width=True):
            st.session_state[k] = True; st.rerun()


def ask_box(v):
    cid = v["class_id"]
    if v.get("restricted"):
        st.warning(v["restricted"])
        return
    n = st.session_state.get(f"live-n-{cid}", 0)
    with st.form(f"live-form-{cid}-{n}", border=True):
        q = st.text_area("Your question", max_chars=v["max_len"], height=80, label_visibility="collapsed",
                         placeholder="Ask anything about what's being taught right now…")
        a, b = st.columns([3, 1], vertical_alignment="center")
        rw = a.checkbox("Reword it so my writing style can't give me away (takes a few seconds)", key=f"live-rw-{cid}")
        send = b.form_submit_button("Send", type="primary", use_container_width=True)
    if send and q.strip():
        with st.spinner("Sending…"):
            r = call("POST", f"/classes/{cid}/live/questions", json={"text": q, "reword": rw}, timeout=60)
        if r:
            st.session_state[f"live-n-{cid}"] = n + 1
            st.toast("Sent anonymously")
            st.rerun()
    st.caption(f"Anonymous - nobody sees who asked. One question every {v['rate_seconds']} seconds.")


@st.fragment(run_every=4)
def questions_live(cid):
    v = call("GET", f"/classes/{cid}/live")
    if v is None or not v["live"]:
        if v is not None and not v["live"]:
            st.caption("Live questions have ended. Refresh the page.")
        return
    qs = v.get("questions", [])
    lect = v["role"] == "lecturer"
    pulse_box(v, lect)
    st.markdown(f"#### {pl(len(qs), 'question')}" + (" · most \"me too\" first" if len(qs) > 1 else ""))
    if not qs:
        st.caption("No questions yet." + ("" if lect else " Be the first - nobody will know it was you."))
    sp = f"lsel-{cid}-"
    if lect and qs:
        from notesynth.ui.common import delete_toolbar
        delete_toolbar(sp, f"ldel-{cid}", f"/classes/{cid}/live/questions/delete", len(qs), fragment=True)
    with st.container(key=f"live-list-{cid}"):
        for q in qs:
            with st.container(border=True):
                if lect:
                    st.checkbox("Select", key=f"{sp}{q['id']}")
                a, b = st.columns([5, 1.4], vertical_alignment="center")
                with a:
                    guarded_text(q["text"], q.get("flagged"), f"lq{q['id']}", own=bool(q.get("mine")),
                                 render=lambda t: st.markdown(f"<div style='font-size:1.05rem;line-height:1.45'>"
                                                              f"{esc(t)}</div>", unsafe_allow_html=True))
                if q.get("answered"):
                    a.markdown("<span class='ns-tag ok'>✓ Answered</span>", unsafe_allow_html=True)
                if lect:
                    b.markdown(f"<div style='text-align:center'><b style='font-size:1.25rem'>{q['votes']}</b><br>"
                               f"<span class='ns-cap'>me too</span></div>", unsafe_allow_html=True)
                    if q.get("answered"):
                        st.markdown(f"<span class='ns-cap'>After your answer: <b>{q['got']}</b> got it · "
                                    f"<b>{q['issue']}</b> still unsure</span>", unsafe_allow_html=True)
                    w_, x, y, z = st.columns([1.5, 1, 1, 1.6])
                    with z:
                        from notesynth.ui.common import confirm_delete
                        confirm_delete(f"lqd-{q['id']}", lambda qid=q["id"]: call("DELETE", f"/live/questions/{qid}",
                                                                                  ok="Question deleted"),
                                       label="Delete", wide=True, fragment=True, question="Delete this question?")
                    if w_.button("Not answered" if q.get("answered") else "Mark answered", key=f"la-{q['id']}",
                                 use_container_width=True, type="secondary" if q.get("answered") else "primary",
                                 help="Undo" if q.get("answered") else
                                 "You answered it in class - students can now say if they got it"):
                        call("POST", f"/live/questions/{q['id']}/answered", json={"answered": not q.get("answered")})
                        st.rerun(scope="fragment")
                    if x.button("Hide", key=f"lh-{q['id']}", use_container_width=True):
                        call("POST", f"/live/questions/{q['id']}/hide", ok="Hidden"); st.rerun(scope="fragment")
                    with y:
                        from notesynth.ui.teach import restrict_menu
                        restrict_menu(f"/live/questions/{q['id']}/restrict", f"lr-{q['id']}", session=True)
                elif q.get("mine"):
                    b.markdown(f"<div style='text-align:center'><span class='ns-tag'>Yours</span><br>"
                               f"<span class='ns-cap'>{q['votes']} me too</span></div>", unsafe_allow_html=True)
                    with b:
                        from notesynth.ui.common import confirm_delete
                        confirm_delete(f"mlq-{q['id']}", lambda qid=q["id"]: call("DELETE", f"/live/questions/{qid}",
                                                                                  ok="Question deleted"),
                                       label="Delete", wide=True, fragment=True, question="Delete your question?")
                else:
                    label = f"Me too · {q['votes']}"
                    if b.button(label, key=f"lv-{q['id']}", use_container_width=True,
                                type="primary" if q.get("voted") else "secondary",
                                help="Press again to take it back" if q.get("voted") else "I want to know this too"):
                        call("POST", f"/live/questions/{q['id']}/vote"); st.rerun(scope="fragment")
                if not lect and q.get("answered"):
                    key = f"lu-{q['id']}"
                    x, y = st.columns([1.6, 3], vertical_alignment="center")
                    x.markdown("<span class='ns-cap'>Did the answer help?</span>", unsafe_allow_html=True)
                    with y:
                        st.segmented_control("Did the answer help?", list(UNDERSTOOD), format_func=UNDERSTOOD.get,
                                             key=key, default=None if key in st.session_state else q.get("my_mark"),
                                             label_visibility="collapsed", on_change=_understood, args=(q["id"], key))
    if lect and v.get("hidden"):
        with st.expander(f"Hidden by you ({len(v['hidden'])})"):
            for q in v["hidden"]:
                a, b = st.columns([4, 1.2], vertical_alignment="center")
                with a:
                    guarded_text(q["text"], q.get("flagged"), f"lhq{q['id']}")
                if b.button("Unhide", key=f"lun-{q['id']}", use_container_width=True):
                    call("POST", f"/live/questions/{q['id']}/unhide", ok="Question is back"); st.rerun(scope="fragment")
    st.caption(f"Updated {datetime.now().strftime('%H:%M:%S')} · refreshes every few seconds.")


UNDERSTOOD = {"got": ":material/check_circle: Got it", "issue": ":material/help: Still unsure"}


def _understood(qid, key):
    call("POST", f"/live/questions/{qid}/understood", json={"choice": st.session_state.get(key)})


def _pulse_bar(got, lost):
    tot = got + lost
    g = round(100 * got / tot) if tot else 0
    return (f"<div style='display:flex;height:12px;border-radius:6px;overflow:hidden;background:var(--ns-line,#e3e3e3);"
            f"margin:.35rem 0'><div style='width:{g}%;background:#2a78d6'></div>"
            f"<div style='width:{100 - g if tot else 0}%;background:#eb6834'></div></div>"
            f"<span class='ns-cap'><b>{got}</b> got it · <b>{lost}</b> lost</span>")


def pulse_box(v, lect):
    """Pulse check: the lecturer asks 'Got it? / Lost?' and sees the split; students answer (anonymous)."""
    cid, p = v["class_id"], v.get("pulse")
    with st.container(border=True, key=f"pulse-{cid}"):
        if lect:
            if p:
                a, b = st.columns([3, 1.2], vertical_alignment="center")
                a.markdown(f"**Pulse check:** {esc(p['prompt'])}", unsafe_allow_html=True)
                if b.button("Close", key=f"pc-{cid}", use_container_width=True):
                    call("POST", f"/classes/{cid}/live/pulse/close"); st.rerun(scope="fragment")
                st.markdown(_pulse_bar(p["got"], p["lost"]), unsafe_allow_html=True)
            else:
                a, b = st.columns([3, 1.2], vertical_alignment="center")
                a.markdown("**Pulse check** - ask the room \"Got it? / Lost?\" and see the answer in seconds.")
                if b.button("Ask now", key=f"po-{cid}", type="primary", use_container_width=True):
                    call("POST", f"/classes/{cid}/live/pulse", json={"prompt": ""}); st.rerun(scope="fragment")
            if v.get("past_pulses"):
                st.markdown("<span class='ns-cap'>Earlier this session: " + " · ".join(
                    f"{x['got']} got it / {x['lost']} lost" for x in v["past_pulses"][:5]) + "</span>",
                    unsafe_allow_html=True)
        elif p:
            st.markdown(f"**Pulse check from your lecturer:** {esc(p['prompt'])}")
            a, b, _ = st.columns([1, 1, 1.4])
            for col, ch, label in ((a, "got", "Got it"), (b, "lost", "Lost")):
                if col.button(label, key=f"pv-{p['id']}-{ch}", use_container_width=True,
                              type="primary" if p.get("mine") == ch else "secondary",
                              icon=":material/check_circle:" if ch == "got" else ":material/help:"):
                    call("POST", f"/classes/{cid}/live/pulse/vote", json={"choice": ch}); st.rerun(scope="fragment")
            st.caption("Anonymous. You can change your answer while it's open.")
        else:
            st.caption(":material/monitor_heart: No pulse check right now.")


def past_sessions(v):
    if not v.get("past"):
        return
    with st.expander(f"Past sessions ({len(v['past'])})"):
        st.caption("Questions are deleted when a session ends. Only these counts are kept.")
        st.dataframe([{"Date": date(p["started_at"]), "Questions": p["questions"], "Students who asked": p["students"],
                       "\"Me too\"": p["me_too"]} for p in v["past"]], hide_index=True, use_container_width=True)


def live_banner(cid):
    """On a class page: a banner while live questions are on."""
    v = call("GET", f"/classes/{cid}/live")
    if v and v["live"]:
        a, b = st.columns([4, 1.3], vertical_alignment="center")
        a.markdown("<span class='ns-tag live'>● Live now</span> &nbsp;Live questions are on in this class.",
                   unsafe_allow_html=True)
        if b.button("Open", key=f"live-banner-{cid}", type="primary", use_container_width=True):
            go("live", live_class=cid)

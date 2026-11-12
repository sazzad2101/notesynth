"""
Live questions (sidebar section, 19 Oct): during the physical lecture, students send anonymous questions in
real time and say "me too" to others'. The lecturer or a class rep turns it on and off (11 Nov: for a week or topic,
or with no week or topic - then the date says when). The lecturer can hide or restrict, put the questions on the
projector, mark one "Answered in class", or TYPE an answer (11 Nov) - students see it at once; ticking "Mark as
important" highlights it as an important note.
11 Nov: when a session ends its questions are saved (anonymous) - Past sessions here, and the class's Live Q&A tab.
"""
from datetime import datetime

import streamlit as st

from notesynth.config import PUBLIC_API_URL
from notesynth.ui.common import call, date, esc, go, guarded_text, pl
from notesynth.ui.common import card, group, row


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
    with group("live-classes"):
        for r in rows:
            tag = (f"<span class='ns-tag live'>● Live now · {pl(r['questions'], 'question')}</span>" if r["live"]
                   else "<span class='ns-tag'>Off</span>")
            _, right = row(f"live-{r['class_id']}", "live", esc(r["name"]), esc(r["code"]), tag)
            if right.button("Open", key=f"live-open-{r['class_id']}", type="primary" if r["live"] else "secondary"):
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
    st.caption(f"{v['code']} · Live questions" + (f" · {v['week']['label']}" if v.get("week") else ""))
    from notesynth.ui.common import here
    here(v["name"])
    if v["can_manage"]:
        controls(v)
    if not v["live"]:
        st.info("Live questions are off in this class." + (" Start them when the lecture begins." if v["can_manage"]
                                                            else " Your lecturer or a class rep turns them on in class."),
                icon=":material/sensors_off:")
        past_sessions(cid, v["role"] == "lecturer")
        return
    if v["role"] != "lecturer":
        ask_box(v)
    if v["role"] == "lecturer":
        from notesynth.ui.teach import restrictions_list
        restrictions_list(cid)
        answer_editor(cid)
    questions_live(cid)
    past_sessions(cid, v["role"] == "lecturer")


def controls(v):
    cid = v["class_id"]
    if not v["live"]:
        weeks = {w["id"]: w["label"] for w in v.get("weeks", [])}
        unit = v.get("unit", "Week")
        with group(f"live-ctl-{cid}"):
            box, right = row(f"live-start-{cid}", "live", "Start live questions")
            with box:
                a, b = st.columns([2.2, 1.6], vertical_alignment="center")
                none = b.checkbox("No week or topic (use the date)", key=f"live-noweek-{cid}")
                wk = a.selectbox(f"{unit} this lecture is about", list(weeks), format_func=weeks.get, index=None,
                                 placeholder=f"Choose the {unit.lower()}…", key=f"live-week-{cid}", disabled=none,
                                 label_visibility="collapsed")
            if right.button("Start", key=f"live-start-{cid}", type="primary", disabled=not (none or wk)):
                call("POST", f"/classes/{cid}/live/start", json={"week_id": None if none else wk, "no_week": bool(none)},
                     ok="Live questions are on"); st.rerun()
        return
    with card():
        a, b, c = st.columns([2.6, 1.3, 1.1], vertical_alignment="center")
        a.markdown(f"<span class='ns-tag live'>● Live</span> &nbsp;<span class='ns-cap'>ends by itself in "
                   f"{_left(v['ends_at'])}</span>", unsafe_allow_html=True)
        if v["role"] == "lecturer" and v.get("screen_token"):
            b.link_button("Projector", f"{PUBLIC_API_URL}/live-screen/{v['screen_token']}", use_container_width=True,
                          help="Opens the questions full screen in a new tab, for the classroom projector.")
        k = f"live-end-{cid}"
        if st.session_state.get(k):
            st.warning("End live questions now? The questions are saved in Past sessions - never who asked.")
            y, n, _ = st.columns([1, 1, 3])
            if y.button("End now", type="primary", key=k + "-yes"):
                r = call("POST", f"/classes/{cid}/live/end")
                st.session_state.pop(k, None)
                if r and r.get("ended"):
                    st.toast(f"Ended - {pl(r['questions'], 'question')} saved in Past sessions.")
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
        st.caption("No questions yet.")
    sp = f"lsel-{cid}-"
    if lect and qs:
        from notesynth.ui.common import delete_toolbar
        delete_toolbar(sp, f"ldel-{cid}", f"/classes/{cid}/live/questions/delete", len(qs), fragment=True)
    with st.container(key=f"live-list-{cid}"):
        for q in qs:
            with card():
                if lect:
                    st.checkbox("Select", key=f"{sp}{q['id']}")
                a, b = st.columns([5, 1.4], vertical_alignment="center")
                with a:
                    guarded_text(q["text"], q.get("flagged"), f"lq{q['id']}", own=bool(q.get("mine")),
                                 render=lambda t: st.markdown(f"<div style='font-size:1.05rem;line-height:1.45'>"
                                                              f"{esc(t)}</div>", unsafe_allow_html=True))
                if q.get("answered"):
                    a.markdown("<span class='ns-tag ok'>✓ Answered in class</span>", unsafe_allow_html=True)
                if q.get("answer"):
                    st.markdown(answer_html(q["answer"], "Your typed answer" if lect else "Lecturer's answer",
                                            q.get("important")), unsafe_allow_html=True)
                if lect:
                    b.markdown(f"<div style='text-align:center'><b style='font-size:1.25rem'>{q['votes']}</b><br>"
                               f"<span class='ns-cap'>me too</span></div>", unsafe_allow_html=True)
                    if q.get("answered") or q.get("answer"):
                        st.markdown(f"<span class='ns-cap'>After your answer: <b>{q['got']}</b> got it · "
                                    f"<b>{q['issue']}</b> still unsure</span>", unsafe_allow_html=True)
                    w_, t_, x, y, z = st.columns([1.6, 1.4, 1, 1, 1.4])
                    if t_.button("Edit answer" if q.get("answer") else "Type answer", key=f"lv-type-{q['id']}",
                                 use_container_width=True):
                        st.session_state[f"_lvtype-{cid}"] = {"id": q["id"], "text": q["text"],
                                                             "answer": q.get("answer", ""),
                                                             "important": bool(q.get("important"))}
                        st.rerun()                    # the editor sits above the list (outside the 4-second refresh)
                    with z:
                        from notesynth.ui.common import confirm_delete
                        confirm_delete(f"lqd-{q['id']}", lambda qid=q["id"]: call("DELETE", f"/live/questions/{qid}",
                                                                                  ok="Question deleted"),
                                       label="Delete", wide=True, fragment=True, question="Delete this question?")
                    if w_.button("Not answered" if q.get("answered") else "Answered in class", key=f"la-{q['id']}",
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
                if not lect and (q.get("answered") or q.get("answer")):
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
    with card(key=f"pulse-{cid}"):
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
        else:
            st.caption(":material/monitor_heart: No pulse check right now.")


def answer_html(text, label="Lecturer's answer", important=False):
    """A typed answer. Marked important by the lecturer: an amber box with a star; otherwise a plain answer box."""
    from notesynth.ui.icons import glyph
    body = esc(text).replace("\n", "<br>")
    if important:
        return (f"<div class='ns-ans'><b>{glyph('star')} {esc(label)} · important</b>"
                f"<span class='ns-note'>{body}</span></div>")
    return f"<div class='ns-ans ns-ans0'><b>{esc(label)}</b><span class='ns-note'>{body}</span></div>"


def answer_editor(cid):
    """The lecturer's typed answer to one question of the running session (11 Nov). It sits ABOVE the list, outside
    the list's 4-second refresh, so nothing is lost while typing."""
    k = f"_lvtype-{cid}"
    q = st.session_state.get(k)
    if not q:
        return
    with st.container(key=f"nsanswer-{cid}"):
        st.markdown(f"**Answer:** {esc(q['text'])}")
        n = st.session_state.get(f"{k}-n", 0)
        text = st.text_area("Your answer", q.get("answer", ""), key=f"{k}-text-{n}", height=110,
                            label_visibility="collapsed", placeholder="Type the answer - students see it straight away")
        imp = st.checkbox("Mark as important", value=bool(q.get("important")), key=f"{k}-imp-{n}")
        a, b, c = st.columns([1.3, 1, 2.2])
        if a.button("Save answer", key=f"{k}-save", type="primary", use_container_width=True) and text.strip():
            if call("PUT", f"/live/questions/{q['id']}/answer", json={"text": text, "important": imp},
                    ok="Answer saved - students see it"):
                st.session_state.pop(k, None); st.session_state[f"{k}-n"] = n + 1; st.rerun()
        if b.button("Cancel", key=f"{k}-cancel", use_container_width=True):
            st.session_state.pop(k, None); st.rerun()
        if q.get("answer") and c.button("Remove answer", key=f"{k}-rm"):
            call("PUT", f"/live/questions/{q['id']}/answer", json={"text": ""}, ok="Answer removed")
            st.session_state.pop(k, None); st.rerun()


def _session_title(s):
    from zoneinfo import ZoneInfo
    try:
        t = datetime.fromisoformat(s["started_at"])
        t = t.replace(tzinfo=t.tzinfo or ZoneInfo("UTC")).astimezone(ZoneInfo(st.context.timezone or "UTC"))
        when = t.strftime("%a %-d %b · %H:%M")
    except Exception:
        when = s["started_at"][:16]
    bits = [pl(s["n_questions"], "question")]
    if s["n_in_class"]:
        bits.append(f"{s['n_in_class']} answered in class")
    if s["n_typed"]:
        bits.append(pl(s["n_typed"], "typed answer") + (f" ({s['n_important']} important)" if s.get("n_important") else ""))
    return (f"{when}" + (f" · {s['week']['label']}" if s.get("week") else "") + " · " + " · ".join(bits))


def past_sessions(cid, lect, key="lp", important_only=False, expanded_first=False):
    """Saved sessions of the class (11 Nov): every question, still anonymous - answered in class, typed answers
    (important notes) and unanswered ones. The lecturer can add or edit a typed answer afterwards."""
    sessions = call("GET", f"/classes/{cid}/live/past")
    if sessions is None:
        return
    if key == "lp":
        st.markdown("#### Past sessions")
    if not sessions:
        st.caption("No past sessions yet.")
        return
    shown = 0
    for i, s in enumerate(sessions):
        qs = [q for q in s["questions"] if q.get("important")] if important_only else s["questions"]
        if important_only and not qs:
            continue
        shown += 1
        with st.expander(_session_title(s), expanded=expanded_first and shown == 1):
            if s["pulses"]:
                st.markdown("<span class='ns-cap'>Pulse checks: " + " · ".join(
                    f"{esc(p['prompt'])} - {p['got']} got it / {p['lost']} lost" for p in s["pulses"]) + "</span>",
                    unsafe_allow_html=True)
            if not qs:
                st.caption("No questions in this session.")
            for q in qs:
                with st.container(key=f"nsq-{key}-{q['id']}"):
                    tags = [f"<span class='ns-tag'>{q['me_too']} me too</span>"]
                    if q["answered_in_class"]:
                        tags.append("<span class='ns-tag ok'>✓ Answered in class</span>")
                    elif not q["answer"]:
                        tags.append("<span class='ns-tag'>Not answered</span>")
                    if q["got"] or q["issue"]:
                        tags.append(f"<span class='ns-cap'>{q['got']} got it · {q['issue']} still unsure</span>")
                    st.markdown(f"<div class='ns-note' style='font-size:1.02rem;line-height:1.45'>{esc(q['text'])}</div>"
                                + " ".join(tags), unsafe_allow_html=True)
                    if q["answer"]:
                        st.markdown(answer_html(q["answer"], important=q.get("important")), unsafe_allow_html=True)
                    if lect:
                        _saved_answer_controls(q, key)
    if important_only and not shown:
        st.caption("No important answers yet.")


def _saved_answer_controls(q, key):
    k = f"_lvs-{key}-{q['id']}"
    if st.session_state.get(k):
        text = st.text_area("Your answer", q["answer"], key=f"{k}-text", height=100, label_visibility="collapsed",
                            placeholder="Type the answer - it's saved with this session for the class")
        imp = st.checkbox("Mark as important", value=bool(q.get("important")), key=f"{k}-imp")
        a, b, _ = st.columns([1.3, 1, 2.2])
        if a.button("Save answer", key=f"{k}-save", type="primary", use_container_width=True):
            if call("PUT", f"/live/saved/{q['id']}/answer", json={"text": text, "important": imp}, ok="Answer saved"):
                st.session_state.pop(k, None); st.rerun()
        if b.button("Cancel", key=f"{k}-cancel", use_container_width=True):
            st.session_state.pop(k, None); st.rerun()
        return
    a, b, _ = st.columns([1.5, 1.1, 2.2])
    if a.button("Edit typed answer" if q["answer"] else "Add typed answer", key=f"lvs-type-{key}-{q['id']}",
                use_container_width=True):
        st.session_state[k] = True; st.rerun()
    with b:
        from notesynth.ui.common import confirm_delete
        confirm_delete(f"lvsd-{key}-{q['id']}", lambda qid=q["id"]: call("DELETE", f"/live/saved/{qid}",
                                                                          ok="Question deleted"),
                       label="Delete", wide=True, question="Delete this saved question for everyone?")


def live_banner(cid):
    """On a class page: a banner while live questions are on."""
    v = call("GET", f"/classes/{cid}/live")
    if v and v["live"]:
        a, b = st.columns([4, 1.3], vertical_alignment="center")
        a.markdown("<span class='ns-tag live'>● Live now</span> &nbsp;Live questions are on in this class.",
                   unsafe_allow_html=True)
        if b.button("Open", key=f"live-banner-{cid}", type="primary", use_container_width=True):
            go("live", live_class=cid)

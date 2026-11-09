"""
Student screens (interface v5). Sidebar: My classes · Personal notes · Search · Study aids
(a class rep also gets Manage classes). Settings, Profile & security and Sign out sit at the bottom.
"""

import streamlit as st

from notesynth.ui.common import (api, call, date, esc, go, highlight, metric_row, pl, remember_units, set_week, sidebar, unit_setting,
                                 uw, view_tabs, week_label)
from notesynth.ui.notebook import anon_box, class_page

ITEMS = [("My classes", "classes", ":material/class:"), ("Personal notes", "notes", ":material/sticky_note_2:"),
         ("Search", "search", ":material/search:"), ("Study aids", "study", ":material/menu_book:"),
         ("NoteGenie", "genie", ":material/auto_awesome:"),        # drawn by genie.genie_nav (chats under it)
         ("Live questions", "live", ":material/sensors:")]


def open_class(cid, view="personal", week=None):
    """Go to a class page, on a given view and week (used by Search)."""
    st.session_state[f"seg-{cid}"] = view
    if week:
        set_week(cid, week)
    go("class", class_id=cid)


# ------------------------------------------------------------------ My classes
def my_classes_page(user, cards):
    st.markdown("# My classes")
    st.caption(user["institution"])
    with st.form("join", border=False):
        st.markdown("**Join a class**")
        a, b = st.columns([5, 1], vertical_alignment="bottom")
        code = a.text_input("Join code", placeholder="Enter the join code from your lecturer or class rep",
                            label_visibility="collapsed")
        if b.form_submit_button("Join", use_container_width=True) and code.strip():
            if call("POST", "/classes/join", ok="Request sent - the lecturer or class rep will approve it",
                    json={"join_code": code.strip()}):
                st.rerun()
    active = [c for c in cards if not c["archived"]]
    old = [c for c in cards if c["archived"]]
    sel = view_tabs({"active": f"Active ({len(active)})", "old": f"Archived ({len(old)})"}, "myclasses")
    if sel == "active":
        if not active:
            st.caption("No classes yet. Ask your lecturer or class rep for the join code.")
        for c in active:
            with st.container(border=True):
                head, btns = st.columns([3, 2], vertical_alignment="top")
                rep = " <span class='ns-tag'>You're class rep</span>" if c["your_role"] == "rep" else ""
                wait = " <span class='ns-tag warn'>Waiting for approval</span>" if c["your_role"] == "pending" else ""
                head.markdown(f"<div class='ns-code'>{esc(c['code'])}</div>"
                              f"<div style='font-size:1.25rem;font-weight:600'>{esc(c['name'])}{rep}{wait}</div>",
                              unsafe_allow_html=True)
                if c["your_role"] == "pending":
                    st.caption("You asked to join with a code. The class rep or lecturer will approve you.")
                    continue
                b1, b2 = btns.columns(2)
                if b1.button("Archive", key=f"arch-{c['id']}", use_container_width=True):
                    call("POST", f"/classes/{c['id']}/archive", json={"archived": True}, ok="Archived"); st.rerun()
                if b2.button("Open", key=f"open-{c['id']}", type="primary", use_container_width=True):
                    go("class", class_id=c["id"])
                metric_row([(f"{uw(c, plural=True)} so far", c.get("weeks_so_far", 0)), ("Taking part", f"{c.get('taking_part', 0)}%"),
                            ("Your notes", c.get("your_notes", 0))])
                hint = [x for x in [pl(c.get("new_tasks", 0), "new task") if c.get("new_tasks") else "",
                                    pl(c.get("answers", 0), "answer") + " to your questions" if c.get("answers") else ""] if x]
                if hint:
                    st.markdown(f"<div class='ns-hint'>{' · '.join(hint)}</div>", unsafe_allow_html=True)
    if sel == "old":
        if not old:
            st.caption("Nothing archived.")
        for c in old:
            with st.container(border=True):
                a, b = st.columns([3, 2], vertical_alignment="center")
                if c["your_role"] == "removed":
                    why, tag = f"Removed by the lecturer on {date(c.get('removed_at'))} · your own notes are kept", "Removed"
                elif c.get("status") == "ended":
                    why, tag = "Ended by your lecturer · read-only, kept for one year", "Ended"
                else:
                    why, tag = "Archived by you · still running", ""
                a.markdown(f"<div class='ns-code'>{esc(c['code'])}</div><b>{esc(c['name'])}</b>"
                           + (f" <span class='ns-tag'>{tag}</span>" if tag else "")
                           + f"<br><span class='ns-cap'>{esc(why)}</span>", unsafe_allow_html=True)
                b1, b2 = b.columns(2)
                if c["your_role"] == "removed":
                    if b2.button("My pages", key=f"mn-{c['id']}", use_container_width=True):
                        go("class", class_id=c["id"])
                    continue
                if not tag and b1.button("Unarchive", key=f"unarch-{c['id']}", use_container_width=True):
                    call("POST", f"/classes/{c['id']}/archive", json={"archived": False}, ok="Back in Active"); st.rerun()
                if b2.button("Open", key=f"open-{c['id']}", use_container_width=True):
                    go("class", class_id=c["id"])


# ------------------------------------------------------------------ Search
SCOPES = {"all": "Everything", "class": "Class notes only", "mine": "My class pages only",
          "questions": "Questions and answers only"}


def search_page(cards):
    st.markdown("# Search")
    q = st.text_input("Search", key="sq", placeholder="Search notes and questions, e.g. vanishing gradient",
                      label_visibility="collapsed")
    mine = [c for c in cards if c["your_role"] in ("active", "rep", "removed")]
    a, b = st.columns(2)
    cid = a.selectbox("Class", [None] + [c["id"] for c in mine], key="s-class", label_visibility="collapsed",
                      format_func=lambda i: "All classes" if i is None else
                      next(f"{c['code']} · {c['name']}" for c in mine if c["id"] == i))
    scope = b.selectbox("Look in", list(SCOPES), format_func=SCOPES.get, key="s-scope", label_visibility="collapsed")
    if not q.strip():
        return
    params = {"q": q, "scope": scope} | ({"class_id": cid} if cid else {})
    r = call("GET", "/search", params=params)
    if r is None:
        return
    st.caption(f"{pl(r['count'], 'result')} across {pl(r['classes'], 'class')}"
               + (" (showing the best 60)" if r["count"] > len(r["results"]) else ""))
    with st.container(key="study-search"):
        for i, x in enumerate(r["results"]):
            with st.container(border=False):
                a, b = st.columns([6, 1], vertical_alignment="center")
                if x["kind"] == "question":
                    tag = ("My question" if x.get("mine") else "Answered for the class") + f" · {date(x.get('at'))}"
                    a.markdown(f"<span class='ns-crumb'>{esc(x['class_code'])} › Questions</span>"
                               f"<span class='ns-tag'>{tag}</span><br><b>Q:</b> {highlight(x['title'], r['terms'])}"
                               + (f"<br><b>A:</b> {highlight(x['text'], r['terms'])}" if x["text"] else
                                  "<br><span class='ns-cap'>Not answered yet</span>"), unsafe_allow_html=True)
                else:
                    tag = "Class notes" if x["kind"] == "class" else f"My page · {date(x.get('at'))}"
                    a.markdown(f"<span class='ns-crumb'>{esc(x['class_code'])} › {uw(x['class_id'])} {x['week']}</span>"
                               f"<span class='ns-tag'>{tag}</span><br>"
                               + (f"<b>{esc(x['title'])}</b><br>" if x["title"] else "")
                               + highlight(x["text"], r["terms"]), unsafe_allow_html=True)
                if b.button("Open", key=f"sr-{i}"):
                    view = {"class": "synth", "mine": "personal", "question": "questions"}[x["kind"]]
                    open_class(x["class_id"], view, x["week"])
                st.divider()


# ------------------------------------------------------------------ Study aids (and Ask)
def study_page(cards):
    st.markdown("# Study aids")
    mine = [c for c in cards if c["your_role"] in ("active", "rep") and not c["archived"]]
    if not mine:
        st.caption("Join a class first.")
        return
    a, b = st.columns([1.3, 1])
    cid = a.selectbox("Class", [c["id"] for c in mine], key="sa-class",
                      format_func=lambda i: next(f"{c['code']} · {c['name']}" for c in mine if c["id"] == i))
    cls = next(c for c in mine if c["id"] == cid)
    weeks = [None] + [w["n"] for w in cls["weeks"]]
    week = b.selectbox(uw(cls, plural=True), weeks, key=f"sa-week-{cid}",
                       format_func=lambda n: f"All {uw(cls, plural=True, lower=True)}" if n is None else
                       week_label(n, next((w["title"] for w in cls["weeks"] if w["n"] == n), ""), cls))
    qs = {"week": week} if week else {}
    tabs = st.tabs(["Key points", "Flashcards", "Summary"])        # Ask moved to NoteGenie (22 Oct)
    with tabs[0]:
        key_points(cid, qs)
    with tabs[1]:
        flashcards(cid, week, qs)
    with tabs[2]:
        summary(cid, week, qs)


def key_points(cid, qs):
    with st.spinner("Picking the key points from your class notes…"):
        kp = call("GET", f"/classes/{cid}/study/points", params=qs, timeout=180)
    if kp is None:
        return
    if not kp["points"] and not kp.get("disputed"):
        st.caption("No key points yet for this selection: they appear once the class notes for a week are ready.")
        return
    st.caption("Picked from your class's checked notes only - nothing from outside. Each point is checked against "
               "the notes." if kp.get("condensed") else "Your class's checked notes, as they are.")
    with st.container(key=f"study-kp-{cid}"):
        last = None
        for i, p in enumerate(kp["points"], 1):
            if p["week"] != last:
                last = p["week"]
                st.markdown(f"<div class='ns-sec'>{esc(week_label(p['week'], p['week_title'], cid))}</div>",
                            unsafe_allow_html=True)
            st.markdown(f"<div class='ns-pt'>{i}. {esc(p['text'])}</div>", unsafe_allow_html=True)
        if kp.get("disputed"):
            st.markdown("<div class='ns-sec'>Your class doesn't agree on these</div>", unsafe_allow_html=True)
            st.caption("Both versions, as students wrote them. Check your slides or ask your lecturer.")
            for p in kp["disputed"]:
                st.markdown(f"<div class='ns-pt'><span class='ns-dis'>{esc(p['text'])}</span> "
                            f"<span class='ns-cap'>· {uw(cid)} {p['week']}</span></div>", unsafe_allow_html=True)


def flashcards(cid, week, qs):
    k = f"fc-{cid}-{week}"
    if k not in st.session_state:
        if st.button("Make flashcards", key=k + "-go", type="primary"):
            with st.spinner("Making flashcards from your class notes…"):
                r = call("POST", f"/classes/{cid}/study/cards", params=qs, timeout=180)
            if r is not None:
                st.session_state[k], st.session_state[k + "-i"] = r, 0
                st.rerun()
        return
    cards = st.session_state[k]["cards"]
    if not cards:
        st.caption("No flashcards yet: there are no class notes for this selection.")
        return
    i = st.session_state.get(k + "-i", 0) % len(cards)
    c = cards[i]
    with st.container(border=True, key=f"study-fc-{cid}"):
        st.markdown(f"<div style='text-align:center'><span class='ns-cap'>CARD {i + 1} OF {len(cards)} · {uw(cid)} {c['week']}</span>"
                    f"<div style='font-size:1.2rem;font-weight:600;margin:.6rem 0'>{esc(c['q'])}</div></div>",
                    unsafe_allow_html=True)
        if st.session_state.get(k + "-show"):
            st.markdown(f"<div style='text-align:center'>{esc(c['a'])}</div>", unsafe_allow_html=True)
        b1, b2, b3 = st.columns(3)
        if b1.button("← Previous", key=k + "-prev", use_container_width=True):
            st.session_state[k + "-i"], st.session_state[k + "-show"] = i - 1, False; st.rerun()
        if b2.button("Hide answer" if st.session_state.get(k + "-show") else "Show answer", key=k + "-show-btn",
                     type="primary", use_container_width=True):
            st.session_state[k + "-show"] = not st.session_state.get(k + "-show"); st.rerun()
        if b3.button("Next →", key=k + "-next", use_container_width=True):
            st.session_state[k + "-i"], st.session_state[k + "-show"] = i + 1, False; st.rerun()


def summary(cid, week, qs):
    k = f"sum-{cid}-{week}"
    if k not in st.session_state:
        if st.button("Write summary", key=k + "-go", type="primary"):
            with st.spinner("Writing the summary…"):
                r = call("POST", f"/classes/{cid}/study/summary", params=qs, timeout=180)
            if r is not None:
                st.session_state[k] = r; st.rerun()
        return
    r = st.session_state[k]
    if not r["weeks"]:
        st.caption("Nothing to summarise yet for this selection.")
        return
    with st.container(key=f"study-sum-{cid}"):
        for wk in r["weeks"]:
            st.markdown(f"<div class='ns-sec'>{esc(week_label(wk['week'], wk['title'], cid))}</div>", unsafe_allow_html=True)
            st.markdown(esc(wk["text"]))


def ask_answer(cls, a):
    """One answer from the Ask assistant: checked sentences, the weeks, any disagreement (both versions,
    no pick), and - when the notes can't settle it - "Ask your lecturer anonymously"."""
    if a.get("sample"):
        st.caption("Sample question added with the demo data - not answered.")
        return
    if a.get("no_notes"):
        st.markdown("There are no class notes to answer from yet. They appear once classmates have written notes.")
    elif not a["covered"]:
        st.markdown("The class notes don't cover this yet.")
    else:
        st.markdown("\n\n".join(esc(s["text"]) for s in a["answer"]))
        st.markdown("<span class='ns-cap'>From the class notes of</span> "
                    + " ".join(f"<span class='ns-tag'>{uw(cls)} {w}</span>" for w in a["weeks"]), unsafe_allow_html=True)
    for d in a.get("disagreements", []):
        vs = "".join(f"<br><b>Version {j}:</b> {esc(v['text'])}" for j, v in enumerate(d["versions"], 1))
        st.markdown(f"<div style='margin:.5rem 0'><span class='ns-dis'>Your class doesn't agree on this</span> "
                    f"<span class='ns-cap'>· {uw(cls)} {d['week']}</span>{vs}<br>"
                    f"<span class='ns-cap'>Check your slides or ask your lecturer.</span></div>", unsafe_allow_html=True)
    if not a["covered"] or a.get("disagreements"):
        k = f"askanon-{a['id']}"
        if st.session_state.get(k):
            anon_box(cls, k, prefill=a["question"])
        elif st.button("Ask your lecturer anonymously", key=k + "-open"):
            st.session_state[k] = True; st.rerun()


def ask_chat(cls):
    cid = cls["id"]
    st.info("Answers come only from your class's checked notes and say which weeks they came from. Nobody sees your "
            "questions with your name on them. Your lecturer sees only topics that several students asked about.",
            icon=":material/info:")
    hist = call("GET", f"/classes/{cid}/ask") or []
    with st.container(key=f"study-ask-{cid}"):
        for a in reversed(hist):
            with st.chat_message("user", avatar=":material/person:"):
                st.markdown(esc(a["question"]))
            with st.chat_message("assistant", avatar=":material/menu_book:"):
                ask_answer(cls, a)
    n = st.session_state.get(f"ask-n-{cid}", 0)
    with st.form(f"ask-form-{cid}-{n}", border=False):
        a, b = st.columns([6, 1], vertical_alignment="bottom")
        q = a.text_input("Your question", label_visibility="collapsed",
                         placeholder="Ask about this class's notes, e.g. What happens in the TCP handshake?")
        go_ = b.form_submit_button("Ask", type="primary", use_container_width=True)
    if go_ and q.strip():
        with st.spinner("Checking the class notes…"):
            r = call("POST", f"/classes/{cid}/ask", timeout=120, json={"question": q})
        if r:
            st.session_state[f"ask-n-{cid}"] = n + 1
            st.rerun()
    st.caption("Ask always looks across every week of the class. Only you can see your questions and answers.")


# ------------------------------------------------------------------ class rep: Manage classes
def rep_page(cards):
    reps = [c for c in cards if c["your_role"] == "rep"]
    cid = st.session_state.get("rep_class")
    cls = next((c for c in reps if c["id"] == cid), None)
    if not cls:
        st.markdown("<span class='ns-crumb'>Class representative</span>", unsafe_allow_html=True)
        st.markdown("# Manage classes")
        st.caption("Classes where you're the class rep")
        for c in reps:
            with st.container(border=True):
                a, b = st.columns([5, 1], vertical_alignment="center")
                bits = ([f"{c['pending']} waiting"] if c.get("pending") else []) + \
                       ([f"{c['flagged']} flagged"] if c.get("flagged") else [])
                waiting = " · ".join(bits) or "nothing waiting"
                a.markdown(f"**{esc(c['name'])}** · {esc(c['code'])} · {waiting}")
                if b.button("Manage", key=f"rm-{c['id']}", use_container_width=True):
                    st.session_state.rep_class = c["id"]; st.rerun()
        return
    from notesynth.ui.common import here
    here(cls["name"])
    if st.button("← Classes", key="rep-back"):
        st.session_state.pop("rep_class", None); st.rerun()
    st.markdown(f"# {esc(cls['name'])}")
    st.caption(f"{cls['code']} · appointed by your lecturer")
    mem = call("GET", f"/classes/{cls['id']}/members")
    ov = call("GET", f"/classes/{cls['id']}/overview")
    if mem is None or ov is None:
        return
    from notesynth.config import PUBLIC_API_URL
    a, b, c = st.columns([3, 1.4, 1], vertical_alignment="center")
    a.markdown(f"Join code **`{esc(mem['join_code'])}`** · expires {date(mem['join_code_expires'])}")
    b.link_button("Show full screen", f"{PUBLIC_API_URL}/present/{mem['join_code']}", type="primary",
                  use_container_width=True)
    if c.button("New code", key="rep-code", use_container_width=True):
        call("POST", f"/classes/{cls['id']}/join-code", ok="New code made"); st.rerun()
    flags = call("GET", f"/classes/{cls['id']}/flags") or []
    sel = view_tabs({"weeks": uw(cls, plural=True), "wait": f"Waiting to join ({len(mem['pending'])})",
                     "flags": f"Flagged ({len(flags)})"}, f"rep-{cls['id']}")
    if sel == "flags":
        flagged_tab(cls, flags)
    if sel == "weeks":
        unit_setting(cls)                                  # 4 Nov: a class rep can organise by weeks or topics
        writers = {r["week"]: r for r in ov["weeks"]}
        latest = max([r["week"] for r in ov["weeks"] if r["writers"]], default=0)
        for w in cls["weeks"]:
            r = writers.get(w["n"], {"writers": 0})
            a, b = st.columns([4, 1.3], vertical_alignment="center")
            new = a.text_input(f"{uw(cls)} {w['n']}", w["title"], key=f"rwt{w['id']}", placeholder="Title (optional)")
            count = "This week · " if w["n"] == latest else ""
            b.markdown(f"<span class='ns-cap'>{count}{pl(r['writers'], 'student') if r['writers'] else 'Not yet'}</span>",
                       unsafe_allow_html=True)
            if new != w["title"]:
                call("PATCH", f"/weeks/{w['id']}", json={"title": new}, ok=f"{uw(cls)} {w['n']} renamed")
        a, b = st.columns([4, 1.3], vertical_alignment="bottom")
        title = a.text_input("New week", key=f"rep-nw-{cls['id']}-{st.session_state.get('rep-nw', 0)}",
                             placeholder=f"{uw(cls)} {len(cls['weeks']) + 1} title, e.g. Attention and Transformers",
                             label_visibility="collapsed")
        if b.button("Add week", key="rep-addweek", use_container_width=True):
            if call("POST", f"/classes/{cls['id']}/weeks", json={"title": title}, ok=f"{uw(cls)} added"):
                st.session_state["rep-nw"] = st.session_state.get("rep-nw", 0) + 1; st.rerun()
    if sel == "wait":
        if not mem["pending"]:
            st.caption("Nobody is waiting.")
        for p in mem["pending"]:
            a, b, c = st.columns([5, 1, 1], vertical_alignment="center")
            chip = f" <span class='ns-tag warn'>Other university · {esc(p['university'])}</span>" if p["outsider"] else ""
            a.markdown(f"{esc(p['email'])}{chip}", unsafe_allow_html=True)
            if b.button("Approve", key=f"rap{p['user_id']}", use_container_width=True):
                call("POST", f"/classes/{cls['id']}/members/{p['user_id']}/decide", json={"approve": True}); st.rerun()
            if c.button("Decline", key=f"rde{p['user_id']}", use_container_width=True):
                call("POST", f"/classes/{cls['id']}/members/{p['user_id']}/decide", json={"approve": False}); st.rerun()


def flagged_tab(cls, flags):
    """Statements classmates flagged as unusable. The rep never sees who wrote them or who flagged them."""
    if not flags:
        st.caption("Nothing flagged. Classmates can flag a point in the Synthesised notes that isn't a real note - "
                   "a photo of the wrong page, a joke, something from another class.")
        return
    with st.container(key=f"study-flags-{cls['id']}"):
        for f in flags:
            with st.container(border=True):
                why = " / ".join(f'"{r}"' for r in f["reasons"])
                st.markdown(f"<span class='ns-crumb'>{esc(week_label(f['week'], f['week_title'], cls))} · flagged by "
                            f"{pl(f['students'], 'student')} as {esc(why)}</span>", unsafe_allow_html=True)
                if f.get("figure_id"):                   # 9 Nov: a flagged drawing - the rep sees the picture
                    try:
                        st.image(api("GET", f"/figures/{f['figure_id']}/image", raw=True), width=420)
                    except RuntimeError as e:
                        st.caption(str(e))
                    st.markdown(f"<div class='ns-cap'>{esc(f['text'])}</div>", unsafe_allow_html=True)
                    st.caption("Removing it takes the drawing out of the class notes straight away. The student keeps "
                               "it on their own page. Nobody is told who drew it or who flagged it.")
                else:
                    st.markdown(f"<div class='ns-quote'>{esc(f['text'])}</div>", unsafe_allow_html=True)
                    st.caption(f"Removing it rebuilds {uw(cls)} {f['week']} without it. The writer keeps it on their own "
                               "page. Nobody is told who wrote it or who flagged it.")
                a, b, _ = st.columns([1, 1, 3])
                if a.button("Remove", key=f"fl-rm-{f['key']}", type="primary", use_container_width=True):
                    if call("POST", f"/classes/{cls['id']}/flags/{f['key']}", json={"remove": True},
                            ok="Drawing removed" if f.get("figure_id") else f"Removed - rebuilding {uw(cls)} {f['week']}"):
                        st.rerun()
                if b.button("Keep", key=f"fl-keep-{f['key']}", use_container_width=True):
                    if call("POST", f"/classes/{cls['id']}/flags/{f['key']}", json={"remove": False}, ok="Kept"):
                        st.rerun()


# ------------------------------------------------------------------ the student app
def student_home(user):
    if st.session_state.get("pending_join"):               # arrived via the classroom QR code
        code = st.session_state.pop("pending_join")
        if call("POST", "/classes/join", ok="Request sent - the lecturer or class rep will approve it",
                json={"join_code": code}):
            st.session_state.page = "classes"
    if not st.session_state.get("refreshed"):              # once per sign-in: bring class notes up to date
        st.session_state.refreshed = True
        r = call("POST", "/me/refresh")
        if r and r["started"]:
            st.toast(f"Updating class notes for {r['started']} week(s) with classmates' new notes…")
    cards = call("GET", "/me/home") or []
    remember_units(cards)
    items = list(ITEMS)
    if any(c["your_role"] == "rep" for c in cards):
        items += [None, ("Manage classes", "rep", ":material/group:")]
    rep = any(c["your_role"] == "rep" for c in cards)
    from notesynth.ui.genie import genie_nav
    from notesynth.ui.live import live_items
    items = [genie_nav if (it and it[1] == "genie") else it for it in items]
    page = sidebar(user, live_items(items), ("Class rep · " if rep else "") + (user.get("institution") or ""))
    if page == "class":
        cls = next((c for c in cards if c["id"] == st.session_state.get("class_id")), None)
        if cls:
            class_page(cls)
            return
        page = "classes"
    if page == "notes":
        from notesynth.ui.personalnotes import personal_notes_page
        personal_notes_page()
    elif page == "search":
        search_page(cards)
    elif page == "study":
        study_page(cards)
    elif page == "genie":
        from notesynth.ui.genie import genie_page
        genie_page(cards)
    elif page == "live":
        from notesynth.ui.live import live_page
        live_page(user)
    elif page == "rep" and rep:
        rep_page(cards)
    elif page == "settings":
        from notesynth.ui.account import settings_page
        settings_page(user)
    elif page == "profile":
        from notesynth.ui.account import profile_page
        profile_page(user)
    else:
        my_classes_page(user, cards)


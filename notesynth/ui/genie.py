"""
NoteGenie (22 Oct 2026): the class-notes assistant ("Ask"), as its own page with chats - like a chat app.

Sidebar: "NoteGenie" opens like a folder while you're on it - "+ New chat", your recent chats, "All chats…".
A new chat is an empty screen: "What do you want to revise?", a class picker and a few starting questions,
with the message box at the bottom. Your question sits in a bubble on the right, NoteGenie's answer on the
left with the weeks it came from. Follow-up questions ("why?") understand the chat so far, but every answer
still comes ONLY from the class's checked notes and is fact-checked (services/ask.py). Only you see your chats.
"""

import streamlit as st

from notesynth.ui.common import call, confirm_delete, date, esc, here, icon_popover, new_design, uw

RECENT = 6
ICON = ":material/auto_awesome:"


# ------------------------------------------------------------------ sidebar
def genie_nav():
    """The NoteGenie sidebar row; while NoteGenie is open, its chats are listed under it."""
    from notesynth.ui.common import nav_button
    nav_button("NoteGenie", "genie", ICON)
    if st.session_state.get("page") != "genie":
        return
    cur = st.session_state.get("genie_chat")
    with st.container(key="ng-side"):
        if st.button("New chat", icon=":material/add:", key="ng-new", use_container_width=True,
                     type="primary" if cur is None and new_design() else "secondary"):
            st.session_state.genie_chat = None; st.rerun()
        for c in call("GET", "/me/chats", params={"limit": RECENT}) or []:
            if st.button(c["title"], key=f"ng-c-{c['id']}", use_container_width=True,
                         type="primary" if cur == c["id"] and new_design() else "secondary"):
                st.session_state.genie_chat = c["id"]; st.rerun()
        if st.button("All chats…", key="ng-all", use_container_width=True,
                     type="primary" if cur == "all" and new_design() else "secondary"):
            st.session_state.genie_chat = "all"; st.rerun()


# ------------------------------------------------------------------ the page
def genie_page(cards):
    mine = [c for c in cards if c["your_role"] in ("active", "rep") and not c["archived"]]
    cur = st.session_state.get("genie_chat")
    here("a chat" if isinstance(cur, int) else "")
    if cur == "all":
        all_chats()
    elif isinstance(cur, int):
        chat_page(cur, mine)
    else:
        new_chat(mine)


def _ask(cid, question, chat_id=None):
    """Send a question (shows it at once with a spinner), then open its chat."""
    st.markdown(_bubble(question), unsafe_allow_html=True)
    with st.spinner("NoteGenie is reading your class notes…"):
        r = call("POST", f"/classes/{cid}/ask", timeout=120,
                 json={"question": question, **({"chat_id": chat_id} if chat_id else {})})
    if r:
        st.session_state.genie_chat = r["chat_id"]
        st.rerun()


def _bubble(text):
    return f"<div class='ng-q'><div class='ns-note'>{esc(text)}</div></div>"


def new_chat(mine):
    with st.container(key="ng-empty"):
        st.markdown(f"<div class='ng-hello'><span class='ng-star'>✦</span><h2>What do you want to revise?</h2>"
                    "<p>NoteGenie answers only from your class's checked notes, and says which weeks it used.</p></div>",
                    unsafe_allow_html=True)
        if not mine:
            st.caption("Join a class first - NoteGenie answers from your class notes.")
            return
        if len(mine) > 1:
            _, mid, _ = st.columns([1, 3, 1])
            cid = mid.selectbox("Class", [c["id"] for c in mine], key="ng-class", label_visibility="collapsed",
                                format_func=lambda i: next(f"{c['code']} · {c['name']}" for c in mine if c["id"] == i))
        else:
            cid = mine[0]["id"]
            st.markdown(f"<div class='ng-class'>{esc(mine[0]['code'])} · {esc(mine[0]['name'])}</div>",
                        unsafe_allow_html=True)
        cls = next(c for c in mine if c["id"] == cid)
        ideas = [f"What are the main ideas of {uw(cls)} {w['n']}" + (f": {w['title']}?" if w["title"] else "?")
                 for w in cls["weeks"][:4]]
        if ideas:
            with st.container(key="ng-ideas"):
                cols = st.columns(2)
                for i, q in enumerate(ideas):
                    if cols[i % 2].button(q, key=f"ng-idea-{cid}-{i}", use_container_width=True):
                        st.session_state["_ng_send"] = (cid, q, None)
    q = st.chat_input(f"Ask about {cls['code']}…" if mine else "Ask NoteGenie…", key="ng-input")
    if q and q.strip():
        st.session_state["_ng_send"] = (cid, q.strip(), None)
    send = st.session_state.pop("_ng_send", None)
    if send:
        _ask(*send)


def chat_page(chat_id, mine):
    v = call("GET", f"/chats/{chat_id}")
    if v is None:
        st.session_state.genie_chat = None
        return
    cls = next((c for c in mine if c["id"] == v["class_id"]), None)
    a, b = st.columns([6, 1], vertical_alignment="center")
    a.markdown(f"<div class='ng-head'><b>{esc(v['title'])}</b><span>{esc(v['class_code'])} · {esc(v['class_name'])}"
               "</span></div>", unsafe_allow_html=True)
    with b:
        chat_menu(v)
    with st.container(key=f"ng-chat-{chat_id}"):
        for t in v["turns"]:
            st.markdown(_bubble(t["question"]), unsafe_allow_html=True)
            with st.container(key=f"ng-a-{t['id']}"):
                answer(cls, t)
    q = st.chat_input("Ask a follow-up…", key="ng-input")
    if q and q.strip():
        _ask(v["class_id"], q.strip(), chat_id)


def answer(cls, a):
    """One NoteGenie answer: checked sentences, the weeks it used, any disagreement (both versions, no pick),
    and - when the notes can't settle it - "Ask your lecturer anonymously"."""
    if a.get("sample"):
        st.caption("Sample question added with the demo data - not answered.")
        return
    body = ""
    if a.get("no_notes"):
        body = "<p class='ng-none'>There are no class notes to answer from yet. They appear once classmates have written notes.</p>"
    elif not a.get("covered"):
        body = "<p class='ng-none'>Your class notes don't cover this yet.</p>"
    else:
        body = "".join(f"<p>{esc(s['text'])}</p>" for s in a["answer"])
        body += "<div class='ng-weeks'>From " + " ".join(f"<span class='ns-tag'>{uw(cls)} {w}</span>" for w in a["weeks"]) + "</div>"
    for d in a.get("disagreements", []):
        vs = "".join(f"<div><b>Version {j}:</b> {esc(x['text'])}</div>" for j, x in enumerate(d["versions"], 1))
        body += (f"<div class='ng-dis'><span class='ns-dis'>Your class doesn't agree on this</span> "
                 f"<span class='ns-cap'>· {uw(cls)} {d['week']}</span>{vs}"
                 "<span class='ns-cap'>Check your slides or ask your lecturer.</span></div>")
    st.markdown(f"<div class='ng-a'><span class='ng-star'>✦</span><div class='ng-body ns-note'>{body}</div></div>",
                unsafe_allow_html=True)
    if cls and (not a.get("covered") or a.get("disagreements")) and not a.get("no_notes"):
        from notesynth.ui.notebook import anon_box
        k = f"askanon-{a['id']}"
        if st.session_state.get(k):
            anon_box(cls, k, prefill=a["question"])
        elif st.button("Ask your lecturer anonymously", key=k + "-open", icon=":material/forum:"):
            st.session_state[k] = True; st.rerun()


def chat_menu(v):
    with icon_popover("⋯", f"chat-{v['id']}", help="Rename or delete this chat"):
        t = st.text_input("Name", v["title"], key=f"ng-ren-{v['id']}")
        if st.button("Rename", key=f"ng-ren-go-{v['id']}", use_container_width=True) and t.strip():
            call("PATCH", f"/chats/{v['id']}", json={"title": t}, ok="Renamed"); st.rerun()
        confirm_delete(f"ng-del-{v['id']}", lambda: _delete(v["id"]), label="Delete chat", wide=True,
                       question="Delete this chat and its answers? This can't be undone.")


def _delete(chat_id, stay=False):
    if call("DELETE", f"/chats/{chat_id}", ok="Chat deleted") is not None and not stay:
        st.session_state.genie_chat = None


def all_chats():
    st.markdown("# Your chats")
    st.caption("Only you can see these.")
    rows = call("GET", "/me/chats") or []
    if not rows:
        st.caption("No chats yet. Start one with New chat.")
    for c in rows:
        with st.container(border=True, key=f"ng-row-{c['id']}"):
            a, b, d = st.columns([5, 1.1, 1.1], vertical_alignment="center")
            a.markdown(f"**{esc(c['title'])}**<br><span class='ns-cap'>{esc(c['class_code'])} · "
                       f"{c['questions']} question{'s' if c['questions'] != 1 else ''} · {date(c['updated_at'])}</span>",
                       unsafe_allow_html=True)
            if b.button("Open", key=f"ng-open-{c['id']}", use_container_width=True):
                st.session_state.genie_chat = c["id"]; st.rerun()
            with d:
                confirm_delete(f"ng-delrow-{c['id']}", lambda cid=c["id"]: _delete(cid, stay=True), wide=True,
                               question="Delete this chat?")

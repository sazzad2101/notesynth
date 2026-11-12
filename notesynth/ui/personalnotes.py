"""
Personal notes (sidebar): a private notes app, separate from classes - shopping lists, to-dos, anything.
Works without joining a class. Many notes, each with its own title. Nothing here is shared, searched,
used by the class notes or study aids, or seen by anyone else.
"""
import streamlit as st

from notesynth import design as DS
from notesynth.ui import look
from notesynth.ui.common import call, date, esc, my_prefs, stamp
from notesynth.ui.common import card
from notesynth.ui import icons
from notesynth.ui.notepage import new_event, notepage


def personal_notes_page():
    nid = st.session_state.get("pn_open")
    if nid:
        from notesynth.ui.common import here
        here("a note")                    # never its title: personal notes are private
        editor(nid)
    else:
        note_list()


def _new():
    r = call("POST", "/me/personal-notes", json={"title": ""})
    if r:
        st.session_state.pn_open = r["id"]
        st.session_state.pn_focus_title = True
        st.rerun()


def note_list():
    a, b = st.columns([3, 1.2], vertical_alignment="bottom")
    a.markdown("# Personal notes")
    if b.button("New note", icon=":material/add:", type="primary", use_container_width=True, key="pn-new"):
        _new()
    q = st.text_input("Find a note", key="pn-q", placeholder="Find a note…", label_visibility="collapsed")
    notes = call("GET", "/me/personal-notes", params={"q": q} if q.strip() else {})
    if notes is None:
        return
    if not notes:
        st.markdown("<div class='ns-cap' style='margin:1.2rem 0'>"
                    + ("No notes match that." if q.strip() else "No notes yet. Press <b>New note</b> to start one.")
                    + "</div>", unsafe_allow_html=True)
        return
    cols = st.columns(2)
    for i, n in enumerate(notes):
        with card(key=f"pn-card-{n['id']}", parent=cols[i % 2]):
            pin = icons.glyph("pin", "1em") + " " if n["pinned"] else ""
            # 2 Nov: when it was last changed sits top-right as numbers, so it can't be mistaken for the note's text
            st.markdown(f"<div class='pn-head'><b>{pin}{esc(n['title'])}</b>"
                        f"<span class='ns-cap pn-time'>{stamp(n['updated_at'])}</span></div>"
                        f"<span class='ns-cap'>{esc(n['preview']) or 'Empty'}</span>", unsafe_allow_html=True)
            if st.button("Open", key=f"pn-open-{n['id']}", use_container_width=True):
                st.session_state.pn_open = n["id"]
                st.rerun()


def _save_title(nid):
    t = st.session_state.get(f"pn-title-{nid}", "")
    call("PUT", f"/me/personal-notes/{nid}", json={"title": t})


def editor(nid):
    n = call("GET", f"/me/personal-notes/{nid}")
    if n is None:
        st.session_state.pop("pn_open", None)
        return
    top = st.columns([1.4, 3, 1, 1], vertical_alignment="center")
    if top[0].button("← All notes", key="pn-back"):
        st.session_state.pop("pn_open", None); st.rerun()
    if top[2].button("Unpin" if n["pinned"] else "Pin", key=f"pn-pin-{nid}", use_container_width=True):
        call("PUT", f"/me/personal-notes/{nid}", json={"pinned": not n["pinned"]}); st.rerun()
    if top[3].button("Delete", key=f"pn-del-{nid}", use_container_width=True):
        st.session_state[f"pn-ask-{nid}"] = True
    if st.session_state.get(f"pn-ask-{nid}"):
        st.warning("Delete this note for good?")
        y, no, _ = st.columns([1, 1, 3])
        if y.button("Delete", type="primary", key=f"pn-yes-{nid}"):
            if call("DELETE", f"/me/personal-notes/{nid}", ok="Note deleted"):
                st.session_state.pop(f"pn-ask-{nid}", None); st.session_state.pop("pn_open", None); st.rerun()
        if no.button("Cancel", key=f"pn-no-{nid}"):
            st.session_state.pop(f"pn-ask-{nid}", None); st.rerun()
    tk = f"pn-title-{nid}"
    if tk not in st.session_state:
        st.session_state[tk] = "" if n["title"] == "Untitled" else n["title"]
    with st.container(key="pn-titlebox"):
        st.text_input("Title", key=tk, placeholder="Title", label_visibility="collapsed",
                      on_change=_save_title, args=(nid,), max_chars=200)
    # the page keeps what you type in the browser; reload it only if the note changed somewhere else
    last, rev = f"pn-last-{nid}", f"pn-rev-{nid}"
    if st.session_state.get(last) is not None and st.session_state[last] != n["body"]:
        st.session_state[rev] = st.session_state.get(rev, 0) + 1
    st.session_state[last] = n["body"]
    k = f"pn-page-{nid}-{st.session_state.get(rev, 0)}"
    css = look.page_frame_css(my_prefs(), DS.DEFAULT_PAGE_STYLE)
    ev = new_event(k, notepage("private", key=k, css=css, text=n["body"], editable=True,
                               placeholder="Write anything… (Cmd/Ctrl+B bold, # heading, - list)",
                               saved=f"Last saved {date(n['updated_at'])}" if n["updated_at"] else ""))
    if ev and ev.get("event") == "save" and ev["text"] != n["body"]:
        if call("PUT", f"/me/personal-notes/{nid}", json={"body": ev["text"]}) is not None:
            st.session_state[last] = ev["text"]

"""
Inside a class (interface v5): ← My classes, then Personal | Synthesised | Tasks | Questions.
Personal and Synthesised read like a notebook - one week per page, a small row of week labels, the
upload arrow (PDF / Word) and the page-style ⚙ beside the week title; photos sit inside the page (6 Nov). Synthesised keeps only two marks: yellow where
classmates disagree, a dotted underline where only one student wrote something.
"""
import re
from datetime import datetime

import streamlit as st

from notesynth.ui import look
from notesynth.ui.common import (api, call, confirm_delete, date, esc, icon_popover, find_box, found, go, guarded_text, my_prefs, page_gear, page_style,
                                 uw, week_label)
from notesynth.ui.notepage import new_event, notepage

def week_pills(cls, key):
    weeks = cls["weeks"]
    labels = [f"{uw(cls)} {w['n']}" for w in weeks]
    cur = st.session_state.get("week_n", 1)
    cur = cur if 1 <= cur <= len(weeks) else 1
    k = f"{key}-{cls['id']}"
    if k in st.session_state and st.session_state[k] not in labels:
        del st.session_state[k]
    pick = st.pills("Week", labels, default=None if k in st.session_state else labels[cur - 1], key=k,
                    label_visibility="collapsed")
    n = labels.index(pick) + 1 if pick else cur
    st.session_state.week_n = n
    return weeks[n - 1]


def note_markdown(text, excluded):
    """The student's page as formatted text. Each line keeps its own line; lines kept private
    ("Don't share") are shown greyed with "private" so the student can see what the class won't."""
    out, pos, prev_list = [], 0, False
    list_item = re.compile(r"^\s*([-*+]|\d+[.)])\s+")
    for ln in (text or "").split("\n"):
        private = ln.strip() and any(a <= pos and pos + len(ln) <= b for a, b in excluded)
        pos += len(ln) + 1
        is_list = bool(list_item.match(ln))
        if prev_list and ln.strip() and not is_list:
            out.append("<!-- -->")          # ends the list, so the next line isn't swallowed into the last item
        prev_list = is_list
        if private:
            out.append(f"<span class='ns-private'>{esc(ln)} · private</span>  ")
        else:
            out.append(ln + "  ")
    return "\n".join(out)


def upload_menu(w):
    """The small upload icon next to the week title: PDF or Word files (6 Nov: photos go in with 📷 on the page)."""
    with icon_popover("⇪", f"up-{w['id']}", help="Add a PDF or Word file"):
        st.markdown("**Add a PDF or Word file**")
        st.caption("Its text - typed, handwritten or both - goes into your page, where you can edit it. A file of 6 "
                   f"pages or more: you first choose which pages go to which {uw(None, lower=True)}. "
                   "For a photo, use 📷 Photo on the page itself.")
        n_up = st.session_state.get(f"upl-n-{w['id']}", 0)
        k = f"upl-{w['id']}-{n_up}"
        f = st.file_uploader("File", type=["pdf", "docx"], key=k,
                             label_visibility="collapsed", max_upload_size=100)
        only = False
        if f is not None and f.name.lower().endswith(".pdf"):
            only = st.checkbox("These are lecture slides - keep only what I wrote", key=k + "-only",
                               help="The printed slide text is left out; only your own writing on them is kept.")
        add = False
        if f is not None:
            with st.container(key=f"ns-closepop-{k}"):       # the pop-up closes once the file is on its way
                add = st.button("Add to this page", type="primary", key=k + "-go")
        if add:
            with st.spinner("Reading the file…"):
                r = call("POST", f"/weeks/{w['id']}/uploads", timeout=180, data={"only_mine": "true" if only else "false"},
                         files={"file": (f.name, f.getvalue(), f.type or "application/octet-stream")})
            if r and r.get("needs_sort"):                   # a long file: sort it into weeks first (4 Nov)
                st.session_state.sorter = r["import"]["id"]
                st.session_state[f"upl-n-{w['id']}"] = st.session_state.get(f"upl-n-{w['id']}", 0) + 1
                st.rerun()
            if r:
                if r["status"] == "failed":
                    st.toast("The file was added, but it couldn't be read.")
                else:
                    st.toast("Added to your page.")
                st.session_state[f"upl-n-{w['id']}"] = st.session_state.get(f"upl-n-{w['id']}", 0) + 1
                st.session_state.pop(f"edit-{w['id']}", None)
                st.rerun()


def photo_previews(uploads) -> dict:
    """6 Nov: the photos shown inside the page - a small JPEG of each (made once per session), with its text."""
    import base64
    import io as _io
    out = {}
    for u in uploads:
        if u["kind"] != "image":
            continue
        key = f"thumb-{u['id']}"
        if key not in st.session_state:
            src = ""
            try:
                from PIL import Image, ImageOps
                im = ImageOps.exif_transpose(Image.open(_io.BytesIO(api("GET", f"/uploads/{u['id']}/file", raw=True))))
                im = im.convert("RGB")
                im.thumbnail((1100, 1100))
                buf = _io.BytesIO(); im.save(buf, "JPEG", quality=78)
                src = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
            except Exception:
                pass
            st.session_state[key] = src
        out[str(u["id"])] = {"src": st.session_state[key], "text": u["text"] or "", "status": u["status"],
                             "shared": u["shared"], "name": u["filename"]}
    return out


def _put_photo_in(w, note, ev):
    """The page sent a photo it wants where the cursor is: read it, then save the page with the photo in place."""
    import base64
    try:
        data = base64.b64decode(ev.get("data") or "")
    except Exception:
        data = b""
    if not data:
        return
    with st.spinner("Reading the photo…"):
        r = call("POST", f"/weeks/{w['id']}/uploads", timeout=180,
                 files={"file": (ev.get("name") or "photo.jpg", data, ev.get("type") or "image/jpeg")})
    if not r or r.get("needs_sort"):
        return
    ph, real = ev.get("placeholder", ""), f"[[photo:{r['id']}]]"
    text, ex = ev.get("text") or "", ev.get("excluded") or []
    if ph and ph in text:
        at, d = text.index(ph), len(real) - len(ph)
        text = text.replace(ph, real, 1)
        ex = [[a + (d if a > at else 0), b + (d if b > at else 0)] for a, b in ex]
    else:                                                   # no cursor: it stays at the end, as the server put it
        return
    call("PUT", f"/weeks/{w['id']}/note", json={"text": text, "excluded": ex})
    if r.get("status") == "failed":
        st.toast("The photo was added, but it couldn't be read. Hover it to type its text.")


def photo_list(w, uploads, can_edit):
    photos = []                     # 6 Nov: photos live inside the page now (photo_previews); files stay listed here
    files = [u for u in uploads if u["kind"] != "image"]
    for u in photos:
        key = f"img-{u['id']}"
        if key not in st.session_state:
            try:
                st.session_state[key] = api("GET", f"/uploads/{u['id']}/file", raw=True)
            except RuntimeError:
                st.session_state[key] = None
        if st.session_state[key]:
            st.image(st.session_state[key], caption=u["filename"], width=520)
        with st.expander("Text in this photo"):
            if u["status"] == "failed":
                st.caption("This photo couldn't be read. You can type its text here.")
            if not can_edit:
                with st.container(key=f"study-photo-{u['id']}"):
                    st.markdown(note_markdown(u["text"] or "(no text)", []))
                continue
            t = st.text_area("Text", u["text"], height=180, key=f"photo-text-{u['id']}", label_visibility="collapsed")
            share = st.checkbox("Use this photo's text in the class notes", value=u["shared"], key=f"photo-share-{u['id']}")
            a, b = st.columns([1, 4])
            if a.button("Save", key=f"photo-save-{u['id']}"):
                if call("PATCH", f"/uploads/{u['id']}", json={"text": t, "shared": share}, ok="Saved"):
                    st.rerun()
            if b.button("Remove photo", key=f"photo-remove-{u['id']}"):
                if call("DELETE", f"/uploads/{u['id']}", ok="Photo removed"):
                    st.rerun()
    if files:                                      # 4 Nov: each file (or sorted piece) can be removed
        with st.expander(f"Files on this page ({len(files)})"):
            for u in files:
                a, b = st.columns([4, 1.2], vertical_alignment="center")
                a.markdown(f"<span class='ns-cap'>{esc(u['filename'])}"
                           + (" · couldn't be read" if u["status"] == "failed" else "") + "</span>", unsafe_allow_html=True)
                if can_edit:
                    with b:
                        confirm_delete(f"file-{u['id']}", lambda uid=u["id"]: call("DELETE", f"/uploads/{uid}", ok="File removed"),
                                       label="Remove", wide=True,
                                       question="Remove this file? Its text leaves your page too, unless you've changed it.")


def personal_tab(cls):
    from notesynth.ui.sorter import import_banner, sorter_screen
    if st.session_state.get("sorter"):              # a long file being sorted into weeks (4 Nov)
        sorter_screen(cls, st.session_state.sorter)
        return
    import_banner(cls)
    w = week_pills(cls, "pw")
    note = call("GET", f"/weeks/{w['id']}/note")
    if note is None:
        return
    uploads = call("GET", f"/weeks/{w['id']}/uploads") or []
    title = week_label(w['n'], w['title'], cls)
    head = st.columns([6, 2], vertical_alignment="center")
    head[0].markdown(f"<div class='ns-week-title ns-note'>{esc(title)}</div>", unsafe_allow_html=True)
    with head[1], st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center",
                               gap=None, key=f"ns-icons-p-{w['id']}"):     # the icons sit close together (22 Oct)
        if note["can_edit"]:
            upload_menu(w)
        page_gear(cls, "p")
        page_menu(w, note)
    if note.get("id") and not note.get("shared", True):
        st.caption("You stopped sharing this page, so it's left out of the class notes. (⋯ → Share this page again)")
    if not note["can_edit"]:
        st.caption("Read-only: you can no longer add to this class. Your notes are still yours.")
    # The page keeps what you type in the browser. If the note changed somewhere else (a PDF or Word file was
    # added, another tab saved), load the new text into a fresh page instead of saving over it.
    sig = [note["text"] or "", note["excluded"]]
    last, rev = f"np-last-{w['id']}", f"np-rev-{w['id']}"
    if st.session_state.get(last) is not None and st.session_state[last] != sig:
        st.session_state[rev] = st.session_state.get(rev, 0) + 1
    st.session_state[last] = sig
    k = f"np-{w['id']}-{st.session_state.get(rev, 0)}"
    ev = new_event(k, notepage("personal", key=k, css=frame_css(cls), text=note["text"] or "",
                               excluded=note["excluded"], editable=note["can_edit"],
                               placeholder="Start writing… (Cmd/Ctrl+B bold, Cmd/Ctrl+I italic, # heading, - list)",
                               saved=f"Last saved {date(note['updated_at'])}" if note["updated_at"] else "",
                               photos=photo_previews(uploads)))
    if ev and ev.get("event") == "save" and note["can_edit"]:
        if ev["text"] != (note["text"] or "") or ev["excluded"] != note["excluded"]:
            if call("PUT", f"/weeks/{w['id']}/note", json={"text": ev["text"], "excluded": ev["excluded"]}) is not None:
                st.session_state[last] = [ev["text"], ev["excluded"]]      # our own save: keep the same page
    elif ev and ev.get("event") == "photo" and note["can_edit"]:          # 6 Nov: a photo put in at the cursor
        _put_photo_in(w, note, ev)
        st.rerun()
    elif ev and ev.get("event") == "photo_text" and note["can_edit"]:     # corrected the text read from a photo
        if call("PATCH", f"/uploads/{ev['id']}", json={"text": ev.get("text", "")}, ok="Photo text saved"):
            st.rerun()
    photo_list(w, uploads, note["can_edit"])


def page_menu(w, note):
    """⋯ beside the week title: stop sharing the whole page, or delete it (both used to live in My notes)."""
    if not note.get("id"):
        return
    with icon_popover("⋯", f"pm-{w['id']}", help="This page"):
        k = f"pm-{note['id']}"
        if note["can_edit"]:
            shared = note.get("shared", True)
            if st.button("Stop sharing this page" if shared else "Share this page again", key=k + "-share",
                         use_container_width=True):
                if call("POST", f"/notes/{note['id']}/share", json={"shared": not shared},
                        ok="Not shared - the class notes are being updated without it" if shared else
                           "Shared again - the class notes are being updated"):
                    st.rerun()
            st.caption("To keep back only part of it, select the text and right-click (on a phone: tap Options): Don't share this.")
        if st.session_state.get(k + "-ask"):
            st.warning("Delete this page for good? Its photos and files go too, and the class notes are rebuilt "
                       "without it.")
            a, b = st.columns(2)
            if a.button("Delete", type="primary", key=k + "-yes", use_container_width=True):
                if call("DELETE", f"/notes/{note['id']}", ok="Page deleted"):
                    st.session_state.pop(k + "-ask", None); st.rerun()
            if b.button("Cancel", key=k + "-no", use_container_width=True):
                st.session_state.pop(k + "-ask", None); st.rerun()
        elif st.button("Delete this page", key=k + "-del", use_container_width=True):
            st.session_state[k + "-ask"] = True; st.rerun()


def frame_css(cls):
    return look.page_frame_css(my_prefs(), page_style(cls))


@st.fragment(run_every=4)
def synthesised_body(w, cls):
    v = call("GET", f"/weeks/{w['id']}/synthesis")
    if v is None:
        return
    title = week_label(w['n'], w['title'], cls)
    head = st.columns([6, 2], vertical_alignment="center")
    head[0].markdown(f"<div class='ns-week-title ns-note'>{esc(title)}</div>", unsafe_allow_html=True)
    icons = head[1].container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", gap=None,
                              key=f"ns-icons-s-{w['id']}")
    with icons, icon_popover("ⓘ", f"info-{w['id']}"):
        st.markdown("**How these notes are made**\n\nEverything here comes from your classmates' shared notes for this "
                    f"{uw(cls, lower=True)} - nothing is added from outside. Each sentence was checked against what students wrote; "
                    "anything no one wrote is left out.\n\n"
                    "<span class='ns-dis'>Yellow</span>: classmates' notes disagree here - both versions are shown, "
                    "the system doesn't pick a side.\n\n"
                    "<span class='ns-one'>Dotted underline</span>: only one student wrote this down.\n\n"
                    "Names are never shown. Personal remarks and lines you keep private are never used.\n\n"
                    "**Drawings** from classmates' photos and files sit next to the point they belong to (doodles are "
                    "left out). Click one to see it bigger, see other students' versions, or flag it.\n\n"
                    "Something here isn't a real note (wrong page, a joke)? Select it, right-click (on a phone: tap Options), "
                    "Flag this.",
                    unsafe_allow_html=True)
    with icons:
        page_gear(cls, "s")
    if v["building"]:
        st.info(f"Combining this {uw(cls, lower=True)}'s notes… this takes about a minute.")
    elif v["last_failed"]:
        st.warning("The last attempt to combine the notes didn't work. Try again in a moment.")
    if not v["sections"]:
        if not v["building"]:
            st.caption(f"No class notes for this {uw(cls, lower=True)} yet.")
    else:
        k = f"sp-{w['id']}"
        ev = new_event(k, notepage("synthesised", key=k, css=frame_css(cls), points=with_figure_pictures(v),
                                   editable=True))
        if ev and ev.get("event") == "flag":
            done = 0
            for pid in ev.get("ids", []):
                r = call("POST", f"/claims/{pid}/flag", json={"reason": ev.get("reason")})
                done += bool(r and r["flagged"])
            st.toast("Flagged - your class rep will look at it." if done else "You've already flagged that.")
        if ev and ev.get("event") == "figure":                # 9 Nov: a drawing was clicked - open it bigger
            g = next((g for g in _all_groups(v) if g["id"] == ev.get("id")), None)
            if g:
                st.session_state["_fig_open"] = g
                st.rerun()
        st.caption(f"From {v['contributors']} classmates' notes · version {v['version']} · updated {date(v['updated_at'])}"
                   " · select text and right-click to flag something that isn't a real note")
    if not v["building"] and st.button("↻ Update class notes", key=f"rb-{w['id']}",
                                       help=f"Notes update by themselves when you sign in or open a {uw(cls, lower=True)}. "
                                            "Press this to check for classmates' latest changes right now."):
        r = call("POST", f"/weeks/{w['id']}/synthesis")
        if r and r["status"] == "up-to-date":
            st.toast("Already up to date - no new notes since the last update.")
        elif r:
            st.toast("Combining the latest notes…")
        st.rerun(scope="fragment")


def synthesised_tab(cls):
    w = week_pills(cls, "sw")
    synthesised_body(w, cls)
    if st.session_state.get("_fig_open"):
        figure_dialog(st.session_state["_fig_open"])


# ------------------------------------------------------------------ drawings in the class notes (9 Nov)
def _all_groups(v):
    return [g for s in v["sections"] for p in s["points"] for g in p.get("figures", [])] + v.get("other_figures", [])


def figure_src(fid, wide=False, side=760) -> str:
    """A drawing as a data URI for the page (made once per session - a drawing's picture never changes)."""
    import base64
    import io as _io
    key = f"fig-{fid}-{'w' if wide else 's'}"
    if key not in st.session_state:
        src = ""
        try:
            data = api("GET", f"/figures/{fid}/image" + ("?wide=1" if wide else ""), raw=True)
            from PIL import Image
            im = Image.open(_io.BytesIO(data)).convert("RGB")
            im.thumbnail((side, side))
            buf = _io.BytesIO(); im.save(buf, "JPEG", quality=80)
            src = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        except Exception:
            pass
        st.session_state[key] = src
    return st.session_state[key]


def with_figure_pictures(v) -> list:
    """The sections for the page, each drawing with its picture; drawings that match no point go at the end."""
    def pic(g):
        return {**g, "src": figure_src(g["id"])}
    secs = [{**s, "points": [{**p, "figures": [pic(g) for g in p.get("figures", [])]} for p in s["points"]]}
            for s in v["sections"]]
    if v.get("other_figures"):
        secs.append({"heading": "Other drawings from the class", "points": [],
                     "figures": [pic(g) for g in v["other_figures"]]})
    return secs


def _close_figure():
    st.session_state.pop("_fig_open", None)


FIGURE_REASONS = {"bad_crop": "Badly cut out", "not_relevant": "Not about this class", "joke": "Joke or spam",
                  "unreadable": "Can't be made out"}


@st.dialog("Drawing from the class notes", width="large", on_dismiss=_close_figure)
def figure_dialog(g):
    vs = g["versions"]
    v = vs[0]
    if len(vs) > 1:
        n = g["drawn_by"]
        st.caption((f"{n} classmates drew this. " if n > 1 else "") +
                   f"{len(vs)} versions, each from a student's own notes - names are never shown.")
        names = [f"Version {k + 1}" + (" (yours)" if x["mine"] else "") for k, x in enumerate(vs)]
        pick = st.radio("Version", names, horizontal=True, label_visibility="collapsed", key=f"figv-{g['id']}")
        v = vs[names.index(pick)]
    src = figure_src(v["id"], wide=True, side=1600)
    if src:
        st.markdown(f"<img src='{src}' alt='{esc(v['caption'])}' style='display:block;max-width:100%;max-height:62vh;"
                    f"width:auto;height:auto;margin:0 auto;border-radius:8px;border:1px solid var(--ns-line,#ddd);"
                    f"background:#fff'>", unsafe_allow_html=True)
    else:
        st.caption("This drawing's picture couldn't be loaded.")
    st.markdown(f"**{esc(v['caption'])}**")
    st.caption("Shown with a little of the page around it, so labels at the edge aren't cut off. The rest of the "
               "page is never shown to anyone - it's the writer's own. Names are never shown.")
    if v["mine"]:
        if v["hidden"]:
            st.info("This is your drawing. You switched it off, so classmates don't see it.")
            if st.button("Use my drawing again", type="primary", key=f"figon-{v['id']}"):
                if call("PATCH", f"/figures/{v['id']}", json={"hidden": False}, ok="Your drawing is back in the class notes"):
                    _close_figure(); st.rerun()
        else:
            st.caption("This is your drawing. Classmates see it in the class notes.")
            if st.button("Don't use my drawing", key=f"figoff-{v['id']}",
                         help="Takes it out of the class notes straight away. It stays on your own page."):
                if call("PATCH", f"/figures/{v['id']}", json={"hidden": True}, ok="Taken out of the class notes"):
                    _close_figure(); st.rerun()
            st.caption("To stop using all your drawings: Settings → Drawings in class notes.")
    else:
        a, b = st.columns([3, 1], vertical_alignment="bottom")
        why = a.selectbox("Something wrong with this drawing?", list(FIGURE_REASONS), index=None,
                          format_func=FIGURE_REASONS.get, placeholder="Choose why…", key=f"figwhy-{v['id']}")
        if b.button("Flag it", disabled=not why, key=f"figflag-{v['id']}", use_container_width=True):
            r = call("POST", f"/figures/{v['id']}/flag", json={"reason": why})
            if r:
                st.toast("Flagged - your class rep will look at it." if r["flagged"] else "You've already flagged it.")
                _close_figure(); st.rerun()


def task_card(t):
    due = f" · due {datetime.fromisoformat(t['due_on']).strftime('%-d %B')}" if t.get("due_on") else ""
    new = " <span class='ns-chip'>New</span>" if t.get("new") else ""
    st.markdown(f"**{esc(t['title'])}**{new}  \n<span class='ns-cap'>{t['kind_label']}{due}</span>",
                unsafe_allow_html=True)
    if t["details"]:
        st.markdown(note_markdown(t["details"], []), unsafe_allow_html=True)


def tasks_tab(cls, tv):
    w = week_pills(cls, "tw")
    if tv is None:
        return
    weeks = {x["week_id"]: x for x in tv["weeks"]}
    cur = weeks.get(w["id"])
    if tv["new"]:
        a, b = st.columns([4, 1], vertical_alignment="center")
        a.caption(f"{tv['new']} new since you last looked")
        if b.button("Mark as read", key=f"seen-{cls['id']}"):
            call("POST", f"/classes/{cls['id']}/tasks/seen"); st.rerun()
    with st.container(key=f"study-tasks-{cls['id']}"):
        title = week_label(w['n'], w['title'], cls)
        st.markdown(f"<div class='ns-week-title ns-note'>{esc(title)}</div>", unsafe_allow_html=True)
        if cur and cur["instructions"]:
            with st.container(border=True):
                st.markdown(note_markdown(cur["instructions"], []), unsafe_allow_html=True)
        if cur and cur["tasks"]:
            for t in cur["tasks"]:
                with st.container(border=True):
                    task_card(t)
        elif not (cur and cur["instructions"]):
            st.caption(f"Nothing posted for this {uw(cls, lower=True)}.")
        others = [x for x in tv["weeks"] if x["week_id"] != w["id"] and (x["tasks"] or x["instructions"])]
        if others:
            with st.expander(f"Other weeks ({sum(len(x['tasks']) for x in others)} tasks)"):
                for x in others:
                    st.markdown(f"**{uw(cls)} {x['week']}**" + (f" · {esc(x['title'])}" if x["title"] else ""),
                                unsafe_allow_html=True)
                    if x["instructions"]:
                        st.markdown(note_markdown(x["instructions"], []), unsafe_allow_html=True)
                    for t in x["tasks"]:
                        task_card(t)


def anon_box(cls, k, prefill="", paused=False, restricted=""):
    """Write a question -> (reworded preview, still editable) -> Send. Used in the Questions tab and
    under an Ask answer the class notes couldn't settle."""
    if restricted:
        st.warning(restricted + " You can still talk to your lecturer directly.")
    elif paused:
        st.warning("Your anonymous questions are paused because several were reported. "
                   "You can still talk to your lecturer directly.")
    elif st.session_state.get(k + "-preview"):
        pv = st.session_state[k + "-preview"]
        st.caption("This is what your lecturer will see. You can still change it.")
        shown = st.text_area("Reworded", pv["reworded"], key=k + "-shown", label_visibility="collapsed")
        a, b = st.columns([1, 4])
        if a.button("Send", type="primary", key=k + "-send2"):
            if call("POST", f"/classes/{cls['id']}/questions", ok="Sent anonymously",
                    json={"text": pv["original"], "reword": True, "shown_text": shown}):
                st.session_state.pop(k + "-preview", None)
                st.session_state[k + "-n"] = st.session_state.get(k + "-n", 0) + 1
                st.session_state[k + "-sent"] = True
                st.rerun()
        if b.button("Back", key=k + "-back"):
            st.session_state.pop(k + "-preview", None); st.rerun()
    elif st.session_state.get(k + "-sent") and prefill:
        st.success("Sent to your lecturer anonymously. The answer will appear in the Questions tab.")
    else:
        text = st.text_area("Your question", prefill, key=f"{k}-text-{st.session_state.get(k + '-n', 0)}",
                            placeholder="e.g. Why does TCP need three steps to open a connection?")
        reword = st.checkbox("Reword my question so my writing style can't be recognised", value=True, key=k + "-rw")
        if st.button("Preview" if reword else "Send", type="primary", key=k + "-go") and text.strip():
            if reword:
                with st.spinner("Rewording…"):
                    pv = call("POST", f"/classes/{cls['id']}/questions/preview", timeout=60, json={"text": text})
                if pv:
                    st.session_state[k + "-preview"] = pv; st.rerun()
            elif call("POST", f"/classes/{cls['id']}/questions", ok="Sent anonymously",
                      json={"text": text, "reword": False}):
                st.session_state[k + "-n"] = st.session_state.get(k + "-n", 0) + 1
                st.session_state[k + "-sent"] = True
                st.rerun()


def questions_tab(cls):
    v = call("GET", f"/classes/{cls['id']}/questions")
    if v is None:
        return
    with st.container(border=True):
        st.markdown("#### Ask your lecturer anonymously")
        anon_box(cls, f"q-{cls['id']}", paused=v["paused"], restricted=v.get("restricted", ""))
    if v["mine"] or v["class_answers"]:
        terms = find_box(f"qfind-{cls['id']}")
        if terms:
            v["mine"] = [q for q in v["mine"] if found(terms, q["original"], q["shown_text"],
                                                       *[r["text"] for r in q["replies"]])]
            v["class_answers"] = [x for x in v["class_answers"]
                                  if found(terms, x["question"], *[r["text"] for r in x["answers"]])]
            if not v["mine"] and not v["class_answers"]:
                st.caption("No questions match.")
                return
    with st.container(key=f"study-qa-{cls['id']}"):
        if v["mine"]:
            st.markdown("#### Your questions")
            for q in v["mine"]:
                with st.container(border=True, key=f"myq-{q['id']}"):
                    label = {"waiting": "Waiting for an answer", "answered": "Answered", "removed": "Removed by the lecturer"}[q["status"]]
                    st.markdown(f"<span class='ns-cap'>{label} · {date(q['at'])}</span>", unsafe_allow_html=True)
                    guarded_text(q["shown_text"], q.get("flagged"), f"mq{q['id']}", own=True)
                    if q["reworded"] and q["original"] != q["shown_text"]:
                        st.markdown(f"<span class='ns-cap'>You wrote: {esc(q['original'])}</span>", unsafe_allow_html=True)
                    for r in q["replies"]:
                        who = "Answer for the whole class" if r["scope"] == "class" else "Answer to you"
                        st.markdown(f"**{who}:** {esc(r['text'])}")
                    if q["status"] != "removed":            # a question the lecturer removed stays (reports)
                        from notesynth.ui.common import confirm_delete
                        confirm_delete(f"myq-{q['id']}", lambda qid=q["id"]: call("DELETE", f"/questions/{qid}",
                                                                                  ok="Question deleted"),
                                       icon=":material/delete:", question="Delete this question? Its answer goes too.")
        if v["class_answers"]:
            st.markdown("#### Answered for the whole class")
            for x in v["class_answers"]:
                with st.container(border=True):
                    guarded_text(x["question"], x.get("flagged"), f"cq{x.get('id')}",
                                 render=lambda t: st.markdown(f"**Q:** {esc(t)}"))
                    for r in x["answers"]:
                        st.markdown(f"**A:** {esc(r['text'])}")
        if not v["mine"] and not v["class_answers"]:
            st.caption("No questions yet.")


VIEWS = {"personal": "Personal", "synth": "Synthesised", "tasks": "Tasks", "questions": "Questions", "qol": "QoL"}


def class_page(cls):
    """One class, as a student sees it. The ⓘ / ⚙ buttons and uploads live inside the notebook pages."""
    from notesynth.ui.common import here
    here(cls["name"])
    css = look.page_css(page_style(cls)) if cls["your_role"] in ("active", "rep", "removed") else ""
    if css:
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    if st.button("← My classes", key="back-classes"):
        go("classes")
    st.markdown(f"# {esc(cls['name'])}")
    st.caption(f"{cls['code']} · {cls['university']}" + (" · ended, read-only" if cls.get("status") == "ended" else ""))
    if cls["your_role"] == "pending":
        st.info("Your request to join is waiting for the lecturer or class rep to approve it.")
        return
    if cls["your_role"] == "removed":
        st.warning(f"You were removed from this class by the lecturer on {date(cls.get('removed_at'))}. "
                   "Your own notes are kept below.")
        personal_tab(cls)
        return
    from notesynth.ui.live import live_banner
    live_banner(cls["id"])
    tv = call("GET", f"/classes/{cls['id']}/tasks")
    new = tv["new"] if tv else 0
    key = f"seg-{cls['id']}"
    labels = dict(VIEWS, tasks=f"Tasks · {new} new" if new else "Tasks")
    with st.container(key="ns-viewtabs"):          # styled as the planned underline tabs (common.CSS)
        from notesynth.ui.common import _keep_tab
        view = st.segmented_control("View", list(VIEWS), format_func=labels.get, key=key,
                                    default=None if key in st.session_state else "personal",
                                    label_visibility="collapsed", on_change=_keep_tab, args=(key,)) or "personal"
        st.session_state[f"_last-{key}"] = view
    if view == "personal":
        personal_tab(cls)
    elif view == "synth":
        synthesised_tab(cls)
    elif view == "tasks":
        tasks_tab(cls, tv)
    elif view == "qol":
        qol_tab(cls)
    else:
        questions_tab(cls)


# ------------------------------------------------------------------ QoL (quality of learning)
QOL_OPTS = {"got": ":material/check_circle: Got it", "issue": ":material/help: Still have issues"}


def _qol_changed(tid, key):
    choice = st.session_state.get(key)
    call("POST", f"/qol/topics/{tid}/mark", json={"choice": choice})


def qol_tab(cls):
    v = call("GET", f"/classes/{cls['id']}/qol")
    if v is None:
        return
    if v.get("next"):
        n = v["next"]
        st.markdown(f"<span class='ns-cap'>{uw(cls)} {n['week']} opens {_when(n['opens_at'])}.</span>",
                    unsafe_allow_html=True)
    if not v["weeks"]:
        st.info(f"Nothing to check in on yet. Your lecturer's topics appear here {uw(cls, lower=True)} by {uw(cls, lower=True)}.",
                icon=":material/school:")
        return
    for wk in v["weeks"]:
        st.markdown(f"<div class='ns-sec'>{esc(week_label(wk['week'], wk['title'], cls))}</div>",
                    unsafe_allow_html=True)
        for t in wk["topics"]:
            with st.container(border=True, key=f"qol-row-{t['id']}"):
                a, b = st.columns([3, 2.6], vertical_alignment="center")
                a.markdown(esc(t["text"]))
                key = f"qol-{t['id']}"
                with b:
                    st.segmented_control("Your answer", list(QOL_OPTS), format_func=QOL_OPTS.get, key=key,
                                         default=None if key in st.session_state else t["mine"],
                                         label_visibility="collapsed", on_change=_qol_changed, args=(t["id"], key))


def _when(iso):
    from datetime import datetime
    try:
        d = datetime.fromisoformat(iso)
        return d.strftime("%a %-d %b, %-I:%M %p").replace("AM", "am").replace("PM", "pm")
    except Exception:
        return iso or ""

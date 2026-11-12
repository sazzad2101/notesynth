"""
Download Centre (11 Nov 2026) - the one page in the sidebar where everything is downloaded.

Students and class reps: classes, what to include (My notes, Class notes, Live Q&A, Ask), weeks/topics, a format.
Lecturers: a class report (everything ticked by default) and the numbers as a spreadsheet.
One button, "Prepare and Download": the file is made, then the browser saves it straight away; a "Download again"
button stays in case the browser didn't. Names only on the page - what each part means is in the "?".
"""
from urllib.parse import unquote

import streamlit as st
import streamlit.components.v1 as components

from notesynth.ui.common import api, call, esc, group, row

PARTS = {"mine": "My notes", "class": "Class notes", "live": "Live Q&A", "ask": "Ask"}
REPORT = {"participation": "Taking part", "disagreements": "Disagreements + answers", "qol": "QoL",
          "topics": "Topics needing attention", "live": "Live sessions + answers", "tasks": "Tasks"}


def _click_once(key: str, n: int):
    """Press the "Download again" button once, right after the file was made, so the browser saves it straight away
    (a frame can't save files itself, but it can press a button on the page). n makes each file a new script."""
    components.html(f"""<script>/* {n} */
(function(){{let t=0;const go=()=>{{const b=window.parent.document.querySelector('.st-key-{key}-again button');
if(b){{b.click();}}else if(t++<40){{setTimeout(go,150);}}}};go();}})();</script>""", height=0)


def _get(method, path, **kw):
    try:
        r = api(method, path, raw="response", timeout=180, **kw)
    except RuntimeError as e:
        st.error(str(e))
        return None
    name = unquote(r.headers.get("x-ns-filename", "NoteSynth download"))
    return r.content, name, r.headers.get("content-type", "application/octet-stream").split(";")[0]


def _weeks_rows(classes, key):
    """'Weeks / Topics': all of them, or chosen ones. Returns None (all) or a list of numbers."""
    box, right = row(f"{key}-weeks", "week", "Weeks / Topics")
    mode = right.pills("Weeks / Topics", ["All", "Choose"], default="All", key=f"{key}-wmode",
                       label_visibility="collapsed")
    if mode != "Choose":
        return None
    if len(classes) == 1:
        opts = {w["n"]: w["label"] for w in classes[0]["weeks"]}
    else:
        top = max((len(c["weeks"]) for c in classes), default=0)
        opts = {n: f"{n}" for n in range(1, top + 1)}
    picked = box.pills("Which", list(opts), format_func=opts.get, selection_mode="multi", key=f"{key}-wpick",
                       label_visibility="collapsed")
    return sorted(picked or [])


def _format_row(fmts, key):
    _, right = row(f"{key}-fmt", "type", "Format")
    return right.selectbox("Format", list(fmts), format_func=fmts.get, key=f"{key}-format",
                           label_visibility="collapsed")


def _deliver(got, key):
    if not got:
        return
    st.session_state[f"{key}-file"] = got
    st.session_state[f"{key}-auto"] = st.session_state.get(f"{key}-auto", 0) + 1
    st.session_state[f"{key}-fresh"] = True


def _again(key):
    f = st.session_state.get(f"{key}-file")
    if f:
        data, name, mime = f
        with st.container(key=f"nsfile-{key}"):
            a, b = st.columns([3, 1.3], vertical_alignment="center")
            a.markdown(f"<div class='ns-file'><b>{esc(name)}</b><span>{len(data) / 1024 / 1024:.1f} MB · saved to "
                       "your Downloads</span></div>", unsafe_allow_html=True)
            b.download_button("Download again", data, file_name=name, mime=mime, key=f"{key}-again",
                              use_container_width=True, on_click="ignore")
        if st.session_state.pop(f"{key}-fresh", False):
            _click_once(key, st.session_state.get(f"{key}-auto", 0))


def download_centre(user):
    st.markdown("# Download Centre")
    o = call("GET", "/downloads/options")
    if o is None:
        return
    if not o["classes"]:
        st.caption("No classes yet.")
        return
    (_lecturer if o["role"] == "lecturer" else _student)(o)


def _student(o):
    key = "dl"
    byid = {c["id"]: c for c in o["classes"]}
    with group(key):
        box, _ = row(f"{key}-classes", "book", "Classes")
        cids = box.pills("Classes", list(byid), format_func=lambda i: byid[i]["name"], selection_mode="multi",
                           default=[o["classes"][0]["id"]] if len(o["classes"]) == 1 else None, key=f"{key}-classes",
                           label_visibility="collapsed")
        box, _ = row(f"{key}-parts", "task", "Include")
        parts = box.pills("Include", list(PARTS), format_func=PARTS.get, selection_mode="multi",
                            default=["mine", "class"], key=f"{key}-parts", label_visibility="collapsed")
        weeks = _weeks_rows([byid[i] for i in (cids or [])] or o["classes"], key)
        fmt = _format_row(o["formats"], key)
    ready = bool(cids) and bool(parts) and weeks != []
    if st.button("Prepare and Download", key=f"{key}-go", type="primary", disabled=not ready):
        with st.spinner("Preparing your file…"):
            got = _get("POST", "/downloads/notes", json={"class_ids": list(cids), "parts": list(parts),
                                                          "weeks": weeks, "format": fmt})
        _deliver(got, key)
    _again(key)


def _lecturer(o):
    key = "dlr"
    byid = {c["id"]: c for c in o["classes"]}
    with group(key):
        _, right = row(f"{key}-class", "book", "Class")
        cid = right.selectbox("Class", list(byid), format_func=lambda i: f"{byid[i]['code']} · {byid[i]['name']}",
                              key=f"{key}-class", label_visibility="collapsed")
        box, _ = row(f"{key}-parts", "chart", "Report")
        parts = box.pills("Report", list(REPORT), format_func=REPORT.get, selection_mode="multi",
                            default=list(REPORT), key=f"{key}-parts", label_visibility="collapsed")
        weeks = _weeks_rows([byid[cid]], key)
        fmt = _format_row(o["formats"], key)
    ready = bool(parts) and weeks != []
    a, b = st.columns([1.4, 1])
    if a.button("Prepare and Download", key=f"{key}-go", type="primary", disabled=not ready, use_container_width=True):
        with st.spinner("Preparing the report…"):
            got = _get("POST", "/downloads/report", json={"class_id": cid, "parts": list(parts), "weeks": weeks,
                                                           "format": fmt})
        _deliver(got, key)
    if b.button("Numbers (.csv)", key=f"{key}-csv", use_container_width=True):
        _deliver(_get("GET", f"/downloads/report/{cid}/csv"), key)
    _again(key)

"""
"Sort this file" (4 Nov 2026): a PDF or Word file with 6+ pages is sorted into weeks (or topics) before it's read.
Small previews of the pages, then simple rows: "Pages 1 to 5 -> Week 1". NoteSynth pre-fills the rows where a page
clearly says "Lecture 3" / "Week 3" in typed text; the student checks them. Nothing is read until "Read pages".
Service: services/imports.py.
"""
import streamlit as st

from notesynth.ui.common import api, call, esc, pl, uw, week_label

GRID = 6          # previews per row
BATCH = 30        # previews shown at a time


def _rows_key(iid):
    return f"srt-rows-{iid}"


def _initial_rows(v):
    if v.get("suggestions"):
        return [{"from": s["from"], "to": s["to"], "week_id": s["week_id"]} for s in v["suggestions"]]
    return [{"from": 1, "to": min(v["pages"], 5), "week_id": v["from_week_id"] or v["weeks"][0]["id"]}]


def _assigned(rows, pages):
    """page -> week id (or None when skipped)."""
    out = {p: None for p in range(1, pages + 1)}
    for r in rows:
        for p in range(max(1, r["from"]), min(pages, r["to"]) + 1):
            out[p] = r["week_id"]
    return out


def _problems(rows, v):
    used, bad = {}, []
    for i, r in enumerate(rows, 1):
        if r["from"] > r["to"]:
            bad.append(f"Range {i}: the first page is after the last page.")
        for p in range(r["from"], r["to"] + 1):
            if p in used:
                bad.append(f"Page {p} is in two ranges.")
                break
            used[p] = i
    if len(used) > v["max_read"]:
        bad.append(f"That's {len(used)} pages - read up to {v['max_read']} at a time (sort the rest in a second go).")
    if not rows:
        bad.append("Add at least one range of pages.")
    return bad, len(used)


def sorter_screen(cls, iid):
    v = call("GET", f"/imports/{iid}")
    if v is None or v["status"] in ("cancelled",) or v["class_id"] != cls["id"]:
        st.session_state.pop("sorter", None)
        return
    if v["status"] != "sorting":
        progress_view(cls, v)
        return
    unit = uw(cls, lower=True)
    units = uw(cls, plural=True, lower=True)
    if st.button("← Back to my page", key=f"srt-back-{iid}"):
        st.session_state.pop("sorter", None); st.rerun()
    st.markdown(f"### Sort {esc(v['filename'])} into {units}", unsafe_allow_html=True)
    st.caption(f"{v['pages']} pages. Choose which pages go to which {unit}; pages you leave out are skipped. "
               f"Nothing is read until you press Read.")
    rk = _rows_key(iid)
    if rk not in st.session_state:
        st.session_state[rk] = _initial_rows(v)
        if v.get("suggestions"):
            st.session_state[f"srt-sug-{iid}"] = True
    rows = st.session_state[rk]
    if st.session_state.get(f"srt-sug-{iid}"):
        st.info(f"NoteSynth filled in the ranges below from headings like \"Lecture 2\" or \"{uw(cls)} 2\" in the file. "
                "Check them before reading - it can guess wrong.", icon=":material/auto_fix_high:")
    weeks = v["weeks"]
    wid = {w["id"]: w for w in weeks}
    label = lambda i: week_label(wid[i]["n"], wid[i]["title"], cls)  # noqa: E731  ("has notes" is said below)

    # ---- the ranges
    ver = st.session_state.get(f"srt-ver-{iid}", 0)        # new widgets whenever the rows are replaced
    with st.container(border=True, key=f"srt-ranges-{iid}"):
        st.markdown("**Which pages go where**")
        for i, r in enumerate(rows):
            a, b, c, d, e = st.columns([0.9, 0.9, 0.35, 2.4, 0.5], vertical_alignment="bottom")
            r["from"] = int(a.number_input("Pages", 1, v["pages"], r["from"], key=f"srt-f-{iid}-{ver}-{i}"))
            r["to"] = int(b.number_input("to", 1, v["pages"], max(r["to"], 1), key=f"srt-t-{iid}-{ver}-{i}"))
            c.markdown("<div style='padding-bottom:.55rem;text-align:center'>→</div>", unsafe_allow_html=True)
            ids = [w["id"] for w in weeks]
            r["week_id"] = d.selectbox(uw(cls), ids, index=ids.index(r["week_id"]) if r["week_id"] in ids else 0,
                                       format_func=label, key=f"srt-w-{iid}-{ver}-{i}")
            if e.button("✕", key=f"srt-x-{iid}-{i}", help="Remove this range"):
                rows.pop(i)
                _reset_inputs(iid)
                st.rerun()
        x, y, _ = st.columns([1.4, 1.6, 2])
        if x.button("Add another range", key=f"srt-add-{iid}", icon=":material/add:", use_container_width=True):
            start = (max(r["to"] for r in rows) + 1) if rows else 1
            if start <= v["pages"]:
                last = rows[-1]["week_id"] if rows else weeks[0]["id"]
                nxt = next((w["id"] for w in weeks if w["n"] == wid[last]["n"] + 1), last)
                rows.append({"from": start, "to": min(v["pages"], start + 4), "week_id": nxt})
                _reset_inputs(iid); st.rerun()
        with y.popover("Split evenly", icon=":material/view_week:", use_container_width=True):
            per = st.number_input(f"Pages per {unit}", 1, v["pages"], 5, key=f"srt-per-{iid}")
            first = st.number_input("Starting at page", 1, v["pages"], 1, key=f"srt-fp-{iid}")
            start_w = st.selectbox(f"First {unit}", [w["id"] for w in weeks], format_func=label, key=f"srt-sw-{iid}")
            with st.container(key=f"ns-closepop-srt-{iid}"):       # the pop-up closes after filling in
                fill = st.button("Fill in the ranges", type="primary", key=f"srt-fill-{iid}", use_container_width=True)
            if fill:
                new, p = [], int(first)
                order = [w["id"] for w in weeks]
                for w_id in order[order.index(start_w):]:
                    if p > v["pages"]:
                        break
                    new.append({"from": p, "to": min(v["pages"], p + int(per) - 1), "week_id": w_id})
                    p += int(per)
                st.session_state[rk] = new
                st.session_state.pop(f"srt-sug-{iid}", None)
                _reset_inputs(iid); st.rerun()

    # ---- what's on each page
    where = _assigned(rows, v["pages"])
    short = lambda p: f"{uw(cls)[0]}{wid[where[p]]['n']}" if where[p] else "skip"  # noqa: E731
    shown = st.session_state.get(f"srt-shown-{iid}", BATCH)
    with st.expander(f"See the pages ({v['pages']})", expanded=v["kind"] == "pdf"):
        if v["kind"] == "pdf":
            pages = list(range(1, min(v["pages"], shown) + 1))
            for k in range(0, len(pages), GRID):
                cols = st.columns(GRID)
                for col, p in zip(cols, pages[k:k + GRID]):
                    key = f"srt-img-{iid}-{p}"
                    if key not in st.session_state:
                        try:
                            st.session_state[key] = api("GET", f"/imports/{iid}/pages/{p}", raw=True)
                        except RuntimeError:
                            st.session_state[key] = None
                    if st.session_state[key]:
                        col.image(st.session_state[key], use_container_width=True)
                    col.markdown(f"<div class='ns-cap' style='text-align:center'>p{p} · <b>{short(p)}</b></div>",
                                 unsafe_allow_html=True)
        else:
            for p, t in enumerate(v.get("previews") or [], 1):
                if p > shown:
                    break
                st.markdown(f"<span class='ns-cap'>Page {p} · <b>{short(p)}</b></span> {esc(t) or '<i>(pictures only)</i>'}",
                            unsafe_allow_html=True)
        if shown < v["pages"] and st.button("Show more pages", key=f"srt-more-{iid}"):
            st.session_state[f"srt-shown-{iid}"] = shown + BATCH; st.rerun()

    # ---- check and read
    only = False
    if v["kind"] == "pdf":
        only = st.checkbox("These are lecture slides - keep only what I wrote", key=f"srt-only-{iid}",
                           help="The printed slide text is left out; only your own handwriting (and typing) on them is kept.")
    bad, n = _problems(rows, v)
    targets = sorted({r["week_id"] for r in rows}, key=lambda i: wid[i]["n"])
    for t in targets:
        if wid[t]["has_notes"]:
            st.caption(f":material/info: {week_label(wid[t]['n'], '', cls)} already has notes - these pages will be "
                       "added at the end.")
    skipped = v["pages"] - n
    for b_ in bad:
        st.warning(b_)
    a, b, _ = st.columns([1.6, 1, 2.4])
    go_ = a.button(f"Read {pl(n, 'page')} into {pl(len(targets), unit)}", type="primary", key=f"srt-go-{iid}",
                   disabled=bool(bad), use_container_width=True)
    if b.button("Cancel", key=f"srt-cancel-{iid}", use_container_width=True):
        call("POST", f"/imports/{iid}/cancel")
        st.session_state.pop("sorter", None); st.session_state.pop(rk, None); st.rerun()
    if skipped > 0 and not bad:
        st.caption(f"{pl(skipped, 'page')} will be skipped (not read).")
    if go_:
        r = call("POST", f"/imports/{iid}/read", json={"ranges": rows, "only_mine": only})
        if r:
            st.session_state.pop(rk, None); st.rerun()


def _reset_inputs(iid):
    """Row widgets keep their own values; give the rows new widgets so they show the new numbers."""
    st.session_state[f"srt-ver-{iid}"] = st.session_state.get(f"srt-ver-{iid}", 0) + 1


@st.fragment(run_every=2)
def progress_view(cls, v):
    v = call("GET", f"/imports/{v['id']}") or v
    st.markdown(f"### {esc(v['filename'])}", unsafe_allow_html=True)
    if v["status"] == "reading":
        st.progress(v["done"] / max(1, v["total"]), text=f"Reading page {min(v['done'] + 1, v['total'])} of {v['total']}…")
        st.caption("You can leave this screen - it keeps reading.")
        return
    if v["status"] == "failed":
        st.error("Reading stopped: " + (v.get("error") or "unknown error"))
    else:
        names = ", ".join(week_label(next(w["n"] for w in v["weeks"] if w["id"] == r["week_id"]), "", cls)
                          for r in v["plan"])
        st.success(f"Done - added to {names}. The text is at the end of each page, under \"(from {v['filename']} …)\"; "
                   "you can correct it there.")
    if st.button("Back to my page", type="primary", key=f"srt-done-{v['id']}"):
        st.session_state.pop("sorter", None)
        st.rerun(scope="app")


def import_banner(cls):
    """On a class page: a file waiting to be sorted, or being read."""
    rows = call("GET", f"/classes/{cls['id']}/imports") or []
    for f in rows:
        with st.container(border=True):
            a, b = st.columns([4, 1.3], vertical_alignment="center")
            if f["status"] == "reading":
                a.markdown(f"Reading **{esc(f['filename'])}** · {f['done']} of {f['total']} pages", unsafe_allow_html=True)
                if b.button("Show", key=f"imp-show-{f['id']}", use_container_width=True):
                    st.session_state.sorter = f["id"]; st.rerun()
            else:
                a.markdown(f"**{esc(f['filename'])}** ({pl(f['pages'], 'page')}) is waiting to be sorted into "
                           f"{uw(cls, plural=True, lower=True)}", unsafe_allow_html=True)
                if b.button("Continue", key=f"imp-go-{f['id']}", type="primary", use_container_width=True):
                    st.session_state.sorter = f["id"]; st.rerun()

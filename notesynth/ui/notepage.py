"""
The notebook page as a small custom component (components/notepage/index.html, plain JavaScript).

Personal page: click and type; formatting shows as you type; select text + right-click -> "Don't share this".
It saves by itself, so there is no Edit or Save button. Class notes: select text + right-click -> "Flag this as".
The component returns events; the caller sends them to the API once each (events carry a unique "n").
"""
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

_page = components.declare_component("notepage", path=str(Path(__file__).parent / "components" / "notepage"))
def notepage(mode, *, key, css, text="", excluded=None, points=None, editable=True, placeholder="", saved="",
             photos=None):
    """photos (6 Nov): {id: {"src": data-URI preview, "text": text read from it, "status", "shared"}} for the
    [[photo:id]] lines in the page. When given (a class page), the page also offers the camera button, paste and
    drag-and-drop to put a photo where the cursor is."""
    return _page(mode=mode, text=text, excluded=excluded or [], points=points, editable=editable, css=css,
                 placeholder=placeholder, saved=saved, photos=photos, key=key, default=None)


def new_event(key, value):
    """The event dict if it hasn't been handled yet on this run of the page, else None."""
    if not value or not isinstance(value, dict):
        return None
    seen = st.session_state.setdefault("_np_seen", {})
    if seen.get(key) == value.get("n"):
        return None
    seen[key] = value.get("n")
    return value

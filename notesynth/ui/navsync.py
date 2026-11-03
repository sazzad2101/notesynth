"""
Browser Back / Forward support (21 Oct 2026): a tiny invisible component (components/navsync/index.html) that
tells the app when the browser's Back or Forward button changed the page address. See common.nav_from_url.
"""
from pathlib import Path

import streamlit.components.v1 as components

_nav = components.declare_component("navsync", path=str(Path(__file__).parent / "components" / "navsync"))


def navsync():
    """Returns {"search": "?p=...", "n": unique} after Back/Forward, else None."""
    return _nav(key="navsync", default=None)

"""
The home page people see before signing in (components/landing/index.html: graphite look, plain HTML/JS with
small animations). Its buttons return {"go": "signin" | "signup" | "lecturer", "n": ...}.
Liquid glass design (10 Nov 2026): components/landing_glass/index.html instead - light only, glass cards, the same
buttons. The "new" and "original" designs keep the graphite page.
"""
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from notesynth import design as DS
from notesynth.ui.notepage import new_event

_landing = components.declare_component("landing", path=str(Path(__file__).parent / "components" / "landing"))
_landing_glass = components.declare_component("landing_glass", path=str(Path(__file__).parent / "components" / "landing_glass"))

FULL_WIDTH = """<style>
[data-testid="stHeader"]{display:none !important}
.stMain .block-container,[data-testid="stMainBlockContainer"]{max-width:100% !important;padding:0 !important}
.stMain [data-testid="stVerticalBlock"]{gap:0 !important}
.stApp{background:#1d2025 !important}
iframe[title="notesynth.ui.landing.landing"],iframe[title="notesynth.ui.landing.landing_glass"]{display:block;width:100%;border:0}
[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"]{display:none !important}
</style>"""


def home_page():
    """Shows the home page. Returns "signin", "signup" or "lecturer" once when a button is pressed."""
    if DS.glass():
        st.markdown(FULL_WIDTH.replace("background:#1d2025", "background:#eef1f6"), unsafe_allow_html=True)
        ev = new_event("landing", _landing_glass(key="landing", default=None))
    else:
        st.markdown(FULL_WIDTH, unsafe_allow_html=True)
        ev = new_event("landing", _landing(key="landing", default=None))
    return ev["go"] if ev else None

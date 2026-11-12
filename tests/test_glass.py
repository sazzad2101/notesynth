"""Liquid glass (10 Nov 2026): the design switch, the backgrounds a user can pick, readable text on every one of
them, NoteSynth's own icons, and the rows that replaced most cards."""
import re

import pytest

from fastapi.testclient import TestClient

from notesynth import design as DS
from notesynth.api import main as API
from notesynth.db import Institution
from notesynth.services import synthesis as S
from notesynth.ui import icons, look
from signup_helper import post_signup


@pytest.fixture
def client(db):
    db.add(Institution(name="Asia Pacific University", email_domain="apu.edu.my")); db.commit()
    API.RUN_BUILD = S.build
    return TestClient(API.app)


def signup(c, email):
    r = post_signup(c, {"email": email, "name": "A", "password": "password123", "role": "student"})
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.fixture
def glass(tmp_path, monkeypatch):
    f = tmp_path / "design.toml"
    f.write_text('preset = "glass"\n')
    monkeypatch.setattr(DS, "DESIGN_FILE", f)
    return f


def test_three_designs_and_the_flat_one_is_untouched(glass):
    assert DS.preset() == "glass" and DS.styled() and DS.glass()
    css = look.app_css({})
    assert "backdrop-filter" in css and "--ns-glass:" in css and "ns-squish" in css
    glass.write_text('preset = "new"\n')
    flat = look.app_css({})
    assert DS.styled() and not DS.glass()
    assert "backdrop-filter" not in flat and "--ns-glass" not in flat and "--ns-bg:#f6f6f6" in flat   # as before
    glass.write_text('preset = "original"\n')
    assert not DS.styled() and look.app_css({}) == ""
    assert "ns-row" in look.structure_css(False)          # the rows and icons exist under every design


@pytest.mark.parametrize("dark", [False, True])
def test_every_background_draws_and_keeps_text_readable(glass, dark):
    names = DS.BG_DARK if dark else DS.BG_LIGHT
    for key in names:
        for accent in DS.ACCENTS:
            prefs = {"dark": dark, "accent": accent, ("bg_dark" if dark else "bg_light"): key}
            bd = look.backdrop(prefs)
            assert bd["bg"] and re.fullmatch(r"#[0-9a-f]{6}", bd["base"]) and re.fullmatch(r"#[0-9a-f]{6}", bd["worst"])
            t = look.tokens(prefs)
            for ground in t["grounds"]:                      # the page, and glass lying over the strongest patch
                assert look.contrast(t["fg"], ground, t["bg"]) >= 7, (key, accent, ground)
                assert look.contrast(t["muted"], ground, t["bg"]) >= 4.5, (key, accent, ground)
                assert look.contrast(t["accent"], ground, t["bg"]) >= 4.5, (key, accent, ground)
            css = look.app_css(prefs)
            assert "\n\n" not in css and bd["bg"][:40] in css
            assert look.backdrop_swatch(prefs, key, dark).startswith("background:")
    assert "ns-drift" in look.backdrop({"dark": dark, "bg_light": "aurora", "bg_dark": "aurora"})["layer"]


def test_unknown_background_falls_back_to_the_first(glass):
    p = DS.valid_prefs({"bg_light": "lava", "bg_dark": 7})
    assert p["bg_light"] == "mist" and p["bg_dark"] == "glow"


def test_background_choice_is_saved_per_user_and_checked(client):
    h = signup(client, "glass.a@mail.apu.edu.my")
    h2 = signup(client, "glass.b@mail.apu.edu.my")
    p = client.get("/me/prefs", headers=h).json()
    assert p["bg_light"] == "mist" and p["bg_dark"] == "glow"
    assert client.put("/me/prefs", json={"bg_light": "waves"}, headers=h).json()["bg_light"] == "waves"
    assert client.put("/me/prefs", json={"bg_dark": "stars"}, headers=h).json()["bg_dark"] == "stars"
    p = client.get("/me/prefs", headers=h).json()
    assert (p["bg_light"], p["bg_dark"], p["accent"]) == ("waves", "stars", "graphite")       # nothing else moved
    assert client.put("/me/prefs", json={"bg_light": "stars"}, headers=h).status_code == 400  # a dark one for light
    assert client.put("/me/prefs", json={"bg_dark": "nope"}, headers=h).status_code == 400
    assert client.get("/me/prefs", headers=h2).json()["bg_light"] == "mist"                   # someone else: untouched
    r = client.delete("/me/prefs", headers=h).json()
    assert (r["bg_light"], r["bg_dark"]) == ("mist", "glow")                                  # Reset


def test_icons_are_our_own_drawings_and_every_button_icon_exists():
    for name, (hue, body) in icons.GLYPHS.items():
        assert 0 <= hue <= 360 and "<" in body and "\n" not in body, name
        assert icons.data_uri(name).startswith("data:image/svg+xml;base64,")
    for name in list(icons.BUTTONS) + list(icons.POPOVERS.values()):
        assert name in icons.GLYPHS, name
    keys = [k for ks in icons.BUTTONS.values() for k in ks]
    assert len(keys) == len(set(keys))                                 # one icon per button
    for dark in (False, True):
        css = icons.css(dark)
        assert "\n\n" not in css and "--ns-i-trash:url(data:image/svg+xml;base64," in css
        assert ".st-key-del-start" in css and '[class*="st-key-pk-rm-"]' in css
    html = icons.tile("shield")
    assert "ns-i-shield" in html and "<svg" not in html                # painted by CSS, so it follows the theme
    assert "ns-i-more" in icons.tile("no-such-icon")                   # an unknown name never breaks a page


def test_structure_css_is_one_block_and_has_no_emoji():
    for dark in (False, True):
        css = look.structure_css(dark)
        assert "\n\n" not in css
        assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", css)


def test_no_emoji_icons_left_in_the_interface():
    """10 Nov: icons are NoteSynth's own drawings (or the icon font) - no emoji pictures in the screens."""
    import pathlib
    ui = pathlib.Path(look.__file__).parent
    bad = {}
    for f in list(ui.glob("*.py")) + [ui / "components" / "notepage" / "index.html"]:
        if f.name == "pagehelp.py":
            continue
        hits = re.findall("[\U0001F300-\U0001FAFF]|&#12[0-9]{4};", f.read_text())
        if hits:
            bad[f.name] = hits
    assert not bad, bad


def test_glass_home_page_has_the_same_buttons_and_is_light_only():
    from pathlib import Path
    import notesynth.ui.landing as L
    page = (Path(L.__file__).parent / "components" / "landing_glass" / "index.html").read_text()
    for go in ("signin", "signup", "lecturer"):
        assert f'data-go="{go}"' in page
    for to in ("how", "features", "privacy", "lecturers"):
        assert f'data-to="{to}"' in page and f'id="{to}"' in page
    assert "streamlit:setComponentValue" in page and "streamlit:setFrameHeight" in page
    assert "body.dark" not in page and 'href="#"' not in page          # light only; every button does something
    assert "prefers-reduced-motion" in page


def test_loading_text_gets_the_sweeping_light(glass):
    css = look.app_css({})
    assert "@keyframes ns-sweep" in css and ".ns-shimmer" in css and 'stSpinner' in css
    assert "prefers-reduced-motion" in css


def test_fonts_load_because_the_import_comes_first(glass):
    """10 Nov fix: the icon styles were put before the font @import, so browsers ignored it and the app font
    (Cormorant Garamond) never loaded."""
    css = look.first_imports(look.structure_css(False) + "\n" + look.app_css({}))
    assert css.startswith("@import url('https://fonts.googleapis.com/") and css.count("@import") == 1
    assert "Cormorant+Garamond" in css.split("\n")[0]


def test_popups_never_animate_transform(glass):
    """Pop-ups (? help, bug button, menus) are placed by the browser; the opening animation must not use transform,
    and starts invisible, so a pop-up never flashes in the top-left corner first."""
    import re as _re
    css = look.app_css({})
    pop = _re.search(r"@keyframes ns-pop\{(.*?)\}\}", css).group(1)
    assert "transform" not in pop and "opacity:0" in pop

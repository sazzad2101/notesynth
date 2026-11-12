"""
Turns the design choices (notesynth/design.py) into CSS for the Streamlit interface.

Two kinds of text, kept strictly apart:
  APP text   - the app's own, mostly static words: name, menus, tabs, week labels, buttons,
               captions, settings. Uses the app font (Cormorant Garamond by default).
  NOTE text  - anything a student writes or reads as study material: the notebook page, its
               week heading, the class notes, tasks, questions, answers. Uses the notes font.
               Mark such HTML with class "ns-note"; note text boxes have keys starting "note-".

Colour: the chosen theme colour tints the whole app in light mode (palette in design.ACCENTS);
dark mode is NoteSynth's own (sidebar switch), pure black #000, with the colour on highlights.
Everything is painted from CSS variables (--ns-*), set once per page.

Liquid glass (10 Nov, preset "glass"): the same pieces, but the page sits on a BACKDROP the user picks
(design.BG_LIGHT / BG_DARK, drawn by BACKDROPS below) and the sidebar, cards, lists, pop-ups and tabs are panes of
translucent glass over it (_glass_css). The flat "new" design is untouched - it is the fallback.

Streamlit 1.63 hooks used: data-testid on widgets, data-selected on chosen items, role= on tabs,
radios, switches and list boxes. (Streamlit no longer exposes "data-baseweb".)
"""
import base64
import re

from .. import design as DS
from . import icons

LINE = 26          # px: line height of the notebook, so text sits on the ruled lines


def _fonts_link(*specs):
    fams = [s for s in specs if s]
    if not fams:
        return ""
    url = "https://fonts.googleapis.com/css2?" + "&".join(f"family={f}" for f in dict.fromkeys(fams)) + "&display=swap"
    return f"@import url('{url}');"


def _rgba(hex_, a):
    h = hex_.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{a})"


def _mix(a, b, w):
    """Colour a moved a fraction w of the way towards colour b."""
    a, b = a.lstrip("#"), b.lstrip("#")
    ca = [int(a[i:i + 2], 16) for i in (0, 2, 4)]
    cb = [int(b[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(x + (y - x) * w):02x}" for x, y in zip(ca, cb))


# Secondary text (captions, hints, "this does that" lines) sits between the palette's muted grey and
# the main text colour, so it reads clearly but stays lighter than the main text (21 Oct fix).
# Streamlit also draws captions at 60% opacity, which made them faint on light and nearly invisible on black;
# that is switched off below (app_css), so captions use exactly this colour.
MUTED_PULL = {"light": .12, "dark": .25}
MIN_CONTRAST = 4.5          # WCAG AA for normal-size text (3 Nov)


# ------------------------------------------------------------------ contrast (3 Nov)
def _rgb(c, over="#ffffff"):
    """(r, g, b) 0-255 of '#rrggbb' or 'rgba(r,g,b,a)' (an rgba colour is laid over `over`)."""
    if c.startswith("rgba"):
        r, g, b, a = [float(x) for x in c[c.index("(") + 1:-1].split(",")]
        o = _rgb(over)
        return tuple(round(x * a + y * (1 - a)) for x, y in zip((r, g, b), o))
    h = c.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _lum(rgb):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg, bg, over="#ffffff") -> float:
    """WCAG contrast ratio of text colour fg on background bg (1 to 21)."""
    a, b = _lum(_rgb(fg, over)), _lum(_rgb(bg, over))
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def reach_contrast(color, backgrounds, toward, target=MIN_CONTRAST, over="#ffffff"):
    """Move `color` towards `toward` (the main text colour) in small steps until it has at least `target`
    contrast on EVERY background. Colours that already pass are returned unchanged."""
    c = color
    for i in range(51):
        if all(contrast(c, bg, over) >= target for bg in backgrounds):
            return c
        c = _mix(color, toward, min(1.0, (i + 1) * 0.02))
    return c


def tokens(prefs: dict) -> dict:
    """The full colour set for this user's choices."""
    p = DS.valid_prefs(prefs)
    _, light_acc, dark_acc, pal = DS.ACCENTS[p["accent"]]
    if p["dark"]:
        t = dict(DS.DARK)
        t.update(accent=dark_acc, on="#000000", chip=_rgba(dark_acc, .16), hl="rgba(250,204,21,.30)",
                 rule="#13203a", margin="#4a1a22", grid="#171c23", dot="#2b3038", legal_paper="#000000",
                 legal_rule="#2a2410", legal_margin="#4a1a22", eng_paper="#000000", eng_grid="#0f2215", scheme="dark")
    else:
        t = dict(pal)
        t.update(accent=light_acc, on="#ffffff", hl="#fde68a", rule="#d4e0ee", margin="#e7a1a9", grid="#e1e6ec",
                 dot="#c3c8cf", legal_paper="#fff7c2", legal_rule="#b7cbe0", legal_margin="#e48d8d",
                 eng_paper="#f3f9f2", eng_grid="#cde3cc", scheme="light")
    t["muted"] = _mix(t["muted"], t["fg"], MUTED_PULL[t["scheme"]])
    grounds = [t["bg"], t["side"], t["surface"], t["chip"]]
    if DS.glass():
        # 10 Nov: text now sits on glass over the chosen backdrop. `base` is the backdrop's main colour (also used
        # where a solid colour is needed, e.g. the notebook page frame); `worst` is the darkest (light mode) or
        # brightest (dark mode) patch a pane of glass can lie over - captions must stay readable there too.
        bd = backdrop(p)
        if t["scheme"] == "light":
            t.update(bg=bd["base"], side=bd["base"], surface="#ffffff",
                     glass="rgba(255,255,255,.36)", glass2="rgba(255,255,255,.62)", glass3="rgba(255,255,255,.82)",
                     edge="rgba(255,255,255,.78)", line="rgba(31,35,40,.11)",
                     shine="inset 0 1px 1px rgba(255,255,255,.95),inset 0 -1px 1px rgba(255,255,255,.35),inset 0 0 20px rgba(255,255,255,.16)",
                     drop="0 10px 30px rgba(20,30,50,.10)", blur="blur(16px) saturate(175%) brightness(1.04)")
            grounds = [bd["base"], "#ffffff", _over("#ffffff", bd["worst"], .36)]
        else:
            t.update(glass="rgba(255,255,255,.055)", glass2="rgba(255,255,255,.10)", glass3="rgba(16,18,24,.84)",
                     edge="rgba(255,255,255,.14)", line="rgba(255,255,255,.10)",
                     shine="inset 0 1px 0 rgba(255,255,255,.16),inset 0 0 18px rgba(255,255,255,.03)",
                     drop="0 0 0 1px rgba(0,0,0,.55),0 12px 32px rgba(0,0,0,.5)", blur="blur(18px) saturate(160%)")
            grounds = ["#000000", _over("#ffffff", bd["worst"], .10)]
        t["chip"] = t["glass2"]
    # 3 Nov: grey captions and the accent (selected tab, links) must reach 4.5:1 on every background they sit on
    t["muted"] = reach_contrast(t["muted"], grounds, t["fg"], over=t["bg"])
    t["accent"] = reach_contrast(t["accent"], grounds, t["fg"], over=t["bg"])
    t["grounds"] = grounds
    return t


def _over(top, under, a):
    """Solid colour of `top` at opacity a laid over `under` (both '#rrggbb')."""
    return _mix(under, top, a)


def app_css(prefs: dict) -> str:
    """CSS for the whole app under the NEW design. Returns '' under the original design."""
    if not DS.styled():
        return ""
    p = DS.valid_prefs(prefs)
    t = tokens(p)
    t.pop("grounds", None)
    _, app_stack, app_g = DS.APP_FONTS[p["app_font"]]
    _, note_stack, note_g = DS.NOTE_FONTS[p["note_font"]]
    note_font = note_stack or '"Source Sans Pro","Source Sans 3",sans-serif'
    css = [_fonts_link(app_g, note_g)]
    css.append(":root{" + "".join(f"--ns-{k}:{v};" for k, v in t.items() if k != "scheme")
               + f"--ns-notefont:{note_font};color-scheme:{t['scheme']}}}")
    # ---------------------------------------------------------------- surfaces and text
    css.append("""
.stApp,[data-testid="stAppViewContainer"],[data-testid="stMain"],[data-testid="stAppScrollToBottomContainer"],[data-testid="stBottom"],
[data-testid="stBottom"] > div{background:var(--ns-bg) !important;color:var(--ns-fg)}
.stApp [data-testid="stChatInput"],.stApp [data-testid="stChatInput"] > div{background:var(--ns-surface) !important;border-color:var(--ns-line) !important}
.stApp [data-testid="stChatInput"] textarea{color:var(--ns-fg) !important}
.stApp [data-testid="stChatInputSubmitButton"]{background:var(--ns-chip) !important;color:var(--ns-fg) !important}
[data-testid="stHeader"]{background:transparent !important}
[data-testid="stMainMenuButton"],[data-testid="stMainMenuButton"] *{color:var(--ns-muted) !important}
[data-testid="stSidebar"],[data-testid="stSidebarContent"]{background:var(--ns-side) !important}
[data-testid="stSidebar"]{border-right:1px solid var(--ns-line)}
[data-testid="stSidebarCollapseButton"] *, [data-testid="stBaseButton-headerNoPadding"] *{color:var(--ns-muted) !important}
.stApp [data-testid="stMarkdownContainer"],.stApp [data-testid="stWidgetLabel"],.stApp :is(h1,h2,h3,h4,h5,h6){color:var(--ns-fg)}
.stApp [data-testid="stCaptionContainer"],.stApp [data-testid="stCaptionContainer"] *{color:var(--ns-muted) !important}
.stApp [data-testid="stCaptionContainer"]{opacity:1 !important}
.stApp hr{border-color:var(--ns-line) !important;background:var(--ns-line)}
.stApp [data-testid="stIconMaterial"]{color:inherit}
.stApp a{color:var(--ns-accent) !important}
/* 3 Nov readability: lining numbers (Cormorant's old-style "0" looked like "o"), visible keyboard focus,
   italic placeholders (so they don't look pre-filled), disabled buttons that look disabled */
.stApp,.stApp *,[data-testid="stPopoverBody"],[data-testid="stPopoverBody"] *{font-variant-numeric:lining-nums;font-feature-settings:"lnum" 1}
.stApp [data-testid="stMetricValue"],.stApp [data-testid="stMetricValue"] *{font-family:var(--ns-notefont) !important;
  font-variant-numeric:lining-nums tabular-nums;font-feature-settings:"lnum" 1,"tnum" 1}
.stApp :is(button,a,summary,[role="tab"],[role="radio"],[role="checkbox"],[role="switch"],[role="option"]):focus-visible,
[data-testid="stPopoverBody"] :is(button,a,summary):focus-visible{outline:2px solid var(--ns-accent) !important;outline-offset:2px}
.stApp :is(input,textarea)::placeholder,[data-testid="stPopoverBody"] :is(input,textarea)::placeholder{font-style:italic}
.stApp button:disabled,.stApp button[disabled],.stApp button.ns-wait-text,[data-testid="stPopoverBody"] button:disabled{
  opacity:.45 !important;cursor:not-allowed !important;filter:saturate(.4)}
""")
    # ---------------------------------------------------------------- buttons
    css.append("""
.stApp :is([data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-secondaryFormSubmit"],[data-testid="stBaseLinkButton-secondary"],[data-testid="stPopoverButton"]){
  background:var(--ns-surface) !important;border:1px solid var(--ns-line) !important;color:var(--ns-fg) !important}
.stApp :is([data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-secondaryFormSubmit"],[data-testid="stBaseLinkButton-secondary"],[data-testid="stPopoverButton"]):hover{
  border-color:var(--ns-accent) !important;color:var(--ns-accent) !important}
.stApp :is([data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-secondaryFormSubmit"],[data-testid="stBaseLinkButton-secondary"],[data-testid="stPopoverButton"]) [data-testid="stMarkdownContainer"]{color:inherit !important}
.stApp :is([data-testid="stBaseButton-primary"],[data-testid="stBaseButton-primaryFormSubmit"],[data-testid="stBaseLinkButton-primary"]){
  background:var(--ns-accent) !important;border:1px solid var(--ns-accent) !important;color:var(--ns-on) !important}
.stApp :is([data-testid="stBaseButton-primary"],[data-testid="stBaseButton-primaryFormSubmit"],[data-testid="stBaseLinkButton-primary"]) *{color:var(--ns-on) !important}
/* sidebar: a quiet list, the current page as a tinted row (as in the approved mock-up) */
[data-testid="stSidebar"] :is([data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-primary"]){
  background:transparent !important;border:0 !important;box-shadow:none !important;justify-content:flex-start;padding-left:.7rem}
[data-testid="stSidebar"] :is([data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-primary"]) > div{justify-content:flex-start;width:100%}
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"] *{color:var(--ns-fg) !important}
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]:hover{background:var(--ns-chip) !important}
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"]{background:var(--ns-chip) !important}
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"] *{color:var(--ns-accent) !important}
""")
    # ---------------------------------------------------------------- inputs, popovers, lists, boxes
    css.append("""
.stApp :is([data-testid="stTextInputRootElement"],[data-testid="stTextAreaRootElement"],[data-testid="stNumberInputContainer"]){
  background:var(--ns-surface) !important;border-color:var(--ns-line) !important}
.stApp :is(input,textarea){color:var(--ns-fg) !important;caret-color:var(--ns-accent);background-color:transparent !important}
.stApp :is(input,textarea)::placeholder{color:var(--ns-muted) !important}
.stApp [data-testid="stMultiSelect"] > div > div,.stApp [data-testid="stSelectbox"] > div > div{background:var(--ns-surface) !important;border-color:var(--ns-line) !important;color:var(--ns-fg)}
.stApp [data-tag]{background:var(--ns-chip) !important;color:var(--ns-fg) !important}
[data-testid="stPopoverBody"]{background:var(--ns-surface) !important;border:1px solid var(--ns-line) !important;color:var(--ns-fg)}
[role="listbox"]{background:var(--ns-surface) !important;color:var(--ns-fg) !important;border:1px solid var(--ns-line)}
[role="option"]{color:var(--ns-fg) !important}
[role="option"]:hover,[role="option"][data-focused="true"],[role="option"][aria-selected="true"]{background:var(--ns-chip) !important}
.stApp [data-testid="stExpander"] details{background:var(--ns-surface);border-color:var(--ns-line) !important}
.stApp [data-testid="stExpander"] summary,.stApp [data-testid="stExpander"] summary *{color:var(--ns-fg) !important}
.stApp [data-testid="stVerticalBlock"][data-test-scroll-behavior]{border-color:var(--ns-line) !important}
.stApp [data-testid="stAlertContainer"]{background:var(--ns-chip) !important;color:var(--ns-fg) !important}
.stApp [data-testid="stAlertContainer"] *{color:var(--ns-fg) !important}
.stApp [data-testid="stCode"] pre{background:var(--ns-chip) !important}
.stApp [data-testid="stCode"] code{color:var(--ns-fg) !important}
[data-testid="stToast"]{background:var(--ns-surface) !important;color:var(--ns-fg) !important;border:1px solid var(--ns-line)}
[data-testid="stToast"] *{color:var(--ns-fg) !important}
""")
    # ---------------------------------------------------------------- tabs, week labels, choices
    css.append("""
.stApp [role="tablist"]{box-shadow:inset 0 -1px 0 var(--ns-line) !important;border-color:var(--ns-line) !important}
.stApp [data-testid="stTab"] [data-testid="stMarkdownContainer"] p{color:var(--ns-muted) !important}
.stApp [data-testid="stTab"][data-selected="true"] [data-testid="stMarkdownContainer"] p{color:var(--ns-accent) !important}
.stApp .react-aria-SelectionIndicator{background:var(--ns-accent) !important}
.stApp [data-testid="stButtonGroup"] button{background:var(--ns-surface) !important;border:1px solid var(--ns-line) !important;color:var(--ns-fg) !important}
.stApp [data-testid="stButtonGroup"] button *{color:inherit !important}
.stApp [data-testid="stButtonGroup"] button[data-selected="true"]{background:var(--ns-chip) !important;border-color:var(--ns-accent) !important;color:var(--ns-accent) !important}
/* radio circles */
.stApp [data-testid="stRadioOption"] > div > div > div:first-child{border-color:var(--ns-muted) !important;background:var(--ns-muted) !important}
.stApp [data-testid="stRadioOption"][data-selected="true"] > div > div > div:first-child{border-color:var(--ns-accent) !important;background:var(--ns-accent) !important}
.stApp [data-testid="stRadioOption"] > div > div > div:first-child > div{background:var(--ns-surface) !important}
/* checkboxes and switches */
.stApp [data-testid="stCheckbox"] label > div:first-of-type{border-color:var(--ns-muted) !important;background:var(--ns-surface) !important}
.stApp [data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type{border-color:var(--ns-accent) !important;background:var(--ns-accent) !important}
.stApp [data-testid="stCheckbox"] label svg polyline{stroke:var(--ns-on) !important}
.stApp [data-testid="stCheckbox"] label:has(input[role="switch"]) > div:first-of-type{background:var(--ns-line) !important;border-color:transparent !important}
.stApp [data-testid="stCheckbox"] label:has(input[role="switch"])[data-selected="true"] > div:first-of-type{background:var(--ns-accent) !important}
.stApp [data-testid="stCheckbox"] label:has(input[role="switch"]) > div:first-of-type > div{background:var(--ns-surface) !important}
""")
    # ---------------------------------------------------------------- our own pieces
    css.append("""
.stApp .ns-cap{color:var(--ns-muted)}
.stApp .ns-chip{background:var(--ns-chip);color:var(--ns-fg)}
.stApp .ns-dis{background:var(--ns-hl)}
.stApp .ns-one{text-decoration-color:var(--ns-muted)}
.stApp .ns-accent{color:var(--ns-accent)}
""")
    if app_stack:
        css.append(f"""
.stApp :is(h1,h2,h3,h4,h5,h6,p,li,label,summary,small,a){{font-family:{app_stack} !important}}
.stApp [data-testid="stCaptionContainer"] p{{font-size:1rem;font-weight:600}}
.stApp :is(.ns-cap,.ns-crumb,.ns-hidden,.ns-who span){{font-weight:600}}
.stApp :is(button,[data-testid="stTab"],[data-testid="stSidebar"]) p{{font-size:1.05rem;font-weight:500}}
.stApp :is(.ns-row,.ns-me-head,.ns-thumb-n) :is(b,span,div):not(.ns-note,.ns-joincode),.stApp .ns-thumb-n{{font-family:{app_stack} !important}}
.stApp .ns-row .ns-row-t > b{{font-size:1.12rem}}.stApp .ns-row .ns-row-t > span{{font-size:.98rem}}
.stApp a[data-testid^="stBaseLinkButton"] p{{font-size:1.05rem;font-weight:500}}""")
    # Never restyle Streamlit's icons (they are a font too): an icon in the notes font shows its NAME instead,
    # e.g. "keyboard_arrow_right" written over an expander's title (21 Oct fix).
    css.append(f"""
.stApp .ns-note,.stApp .ns-note :is(h1,h2,h3,h4,h5,h6,p,li,label,summary,small,a,div,span):not([data-testid="stIconMaterial"]){{font-family:{note_font} !important;letter-spacing:normal}}
.stApp [class*="st-key-note-"] textarea{{font-family:{note_font} !important}}
.stApp [class*="st-key-notepage"] [data-testid="stMarkdown"] :is(p,li,h1,h2,h3,h4,h5,h6,span,strong,em,code,a):not([data-testid="stIconMaterial"]){{font-family:{note_font} !important;letter-spacing:normal}}
.stApp [class*="st-key-study"] [data-testid="stMarkdown"] :is(p,li,span,strong,em,code,a):not([data-testid="stIconMaterial"]){{font-family:{note_font} !important;letter-spacing:normal}}
.stApp [class*="st-key-study"] [data-testid="stExpander"] summary :is(p,span):not([data-testid="stIconMaterial"]){{font-family:{note_font} !important;letter-spacing:normal}}
.stApp .ns-private{{color:var(--ns-muted);font-style:italic}}
.stApp .ns-brand{{font-size:1.85rem;font-weight:600;line-height:1.1;color:var(--ns-fg);{f"font-family:{app_stack};" if app_stack else ""}}}""")
    if DS.glass():
        css.append(_glass_css(p, t))
    # Popovers (ⓘ, ⚙ page style) open in a layer OUTSIDE .stApp: give them the same rules.
    out = re.sub(r"\.stApp (?=[\[:.a-z])", ':is(.stApp,[data-testid="stPopoverBody"],[data-testid="stDialog"]) ', "\n".join(css))
    return _compact(out)


def first_imports(css: str) -> str:
    """Browsers ignore an @import that isn't at the very top of its <style>. 10 Nov fix: the icon styles came first, so
    the fonts (Cormorant Garamond...) silently never loaded and a fallback serif showed. Move every @import up."""
    imports = re.findall(r"@import url\('[^']*'\);", css)
    rest = re.sub(r"@import url\('[^']*'\);", "", css)
    return "\n".join(dict.fromkeys(imports)) + ("\n" if imports else "") + rest.lstrip()


def _compact(css: str) -> str:
    """One compact block, no blank lines: keeps the injected <style> robust in Streamlit's markdown."""
    return re.sub(r"\n\s*\n+", "\n", css).strip()


# ------------------------------------------------------------------ notebook page styles
def _background(style: str) -> tuple[str, str]:
    """(background CSS, extra left padding) for a page style. Colours come from --ns-* variables."""
    L = LINE
    if style == "ruled":
        return (f"background-image:linear-gradient(to right,transparent 0 40px,var(--ns-margin) 40px 41px,transparent 41px),"
                f"repeating-linear-gradient(to bottom,transparent 0 {L-1}px,var(--ns-rule) {L-1}px {L}px);", "52px")
    if style == "squared":
        return (f"background-image:linear-gradient(var(--ns-grid) 1px,transparent 1px),"
                f"linear-gradient(90deg,var(--ns-grid) 1px,transparent 1px);background-size:{L}px {L}px;", "")
    if style == "dotted":
        return (f"background-image:radial-gradient(circle,var(--ns-dot) 1.15px,transparent 1.5px);"
                f"background-size:{L}px {L}px;", "")
    if style == "legal":
        return ("background-color:var(--ns-legal_paper) !important;"
                "background-image:linear-gradient(to right,transparent 0 38px,var(--ns-legal_margin) 38px 39px,transparent 39px 42px,"
                "var(--ns-legal_margin) 42px 43px,transparent 43px),"
                f"repeating-linear-gradient(to bottom,transparent 0 {L-1}px,var(--ns-legal_rule) {L-1}px {L}px);", "56px")
    if style == "engineering":
        return ("background-color:var(--ns-eng_paper) !important;"
                "background-image:linear-gradient(var(--ns-eng_grid) 1px,transparent 1px),"
                f"linear-gradient(90deg,var(--ns-eng_grid) 1px,transparent 1px);background-size:{L/2}px {L/2}px;", "")
    return ("", "")


def page_css(style: str) -> str:
    """CSS for the student's notebook page (Personal text box and Synthesised page) in one class."""
    if not DS.styled():
        return ""
    bg, pad_left = _background(style if style in DS.PAGE_STYLES else "plain")
    pl = f"padding-left:{pad_left} !important;" if pad_left else ""
    return _compact(f"""
.stApp [class*="st-key-note-"] textarea{{line-height:{LINE}px !important;font-size:15.5px !important;
  padding-top:8px !important;{bg}background-position:0 8px;background-attachment:local;{pl}}}
.stApp .ns-page{{line-height:{LINE}px;font-size:15.5px;padding:13px 18px 13px;border:1px solid var(--ns-line);
  border-radius:8px;background-color:var(--ns-surface);{bg}background-position:0 13px;{pl}}}
.stApp .ns-page .ns-sec{{margin:{LINE}px 0 0;line-height:{LINE}px;font-weight:600}}
.stApp .ns-page .ns-sec:first-child{{margin-top:0}}
.stApp .ns-page .ns-pt{{margin:0;line-height:{LINE}px}}
.stApp [class*="st-key-notepage"]{{line-height:{LINE}px;padding:13px 18px 13px;border:1px solid var(--ns-line);gap:0;
  border-radius:8px;background-color:var(--ns-surface);{bg}background-position:0 13px;{pl}}}
.stApp [class*="st-key-notepage"] [data-testid="stMarkdownContainer"] :is(p,li){{line-height:{LINE}px !important;margin:0 !important;font-size:15.5px}}
.stApp [class*="st-key-notepage"] [data-testid="stMarkdownContainer"] :is(h1,h2,h3,h4,h5,h6){{line-height:{LINE}px !important;
  margin:0 !important;padding:0 !important;font-size:1.12rem !important;font-weight:700 !important}}
.stApp [class*="st-key-notepage"] [data-testid="stMarkdownContainer"] h1{{font-size:1.3rem !important}}
.stApp [class*="st-key-notepage"] [data-testid="stMarkdownContainer"] :is(ul,ol){{margin:0 !important;padding-left:1.3em}}
.stApp [class*="st-key-notepage"] [data-testid="stHeadingWithActionElements"] a{{display:none}}""")


def page_preview(style: str) -> str:
    """A tiny swatch of a page style, for the gear menu."""
    bg, _ = _background(style)
    return (f"<div style='height:46px;border-radius:6px;border:1px solid var(--ns-line);"
            f"background-color:var(--ns-surface);{bg.replace(' !important', '')}background-position:0 6px'></div>")


def page_frame_css(prefs: dict, style: str) -> str:
    """Full CSS for the notebook page component (it runs in its own frame, so it gets its own copy of
    the colours, the notes font and the page style). Works under both design presets."""
    p = DS.valid_prefs(prefs)
    new = DS.styled()
    t = tokens(p) if new else {"bg": "#ffffff", "surface": "#ffffff", "fg": "#262730", "muted": "#808495",
                               "line": "#e6e6e6", "accent": "#2f6690", "hl": "#fde68a", "chip": "#eef2f6",
                               "scheme": "light"}
    _, note_stack, note_g = DS.NOTE_FONTS[p["note_font"]] if new else (None, None, None)
    font = note_stack or '"Source Sans Pro","Source Sans 3",-apple-system,"Segoe UI",sans-serif'
    bg, pad_left = _background(style if (new and style in DS.PAGE_STYLES) else "plain")
    return _compact(_fonts_link(note_g) + "\n:root{" + "".join(f"--ns-{k}:{v};" for k, v in t.items() if k not in ("scheme", "grounds"))
                    + f"color-scheme:{t['scheme']};--line:{LINE}px;--font:{font};--padl:{pad_left or '18px'}}}\n"
                    + ".page{" + bg + "}")


# ================================================================== liquid glass (10 Nov)
def _b64svg(svg: str) -> str:
    return "url(data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode() + ")"


_WAVES = _b64svg("<svg xmlns='http://www.w3.org/2000/svg' width='700' height='340'><g fill='none' stroke='#ffffff' "
                 "stroke-width='2.2' stroke-opacity='.85'>" + "".join(
                     f"<path d='M0 {y} Q175 {y - 40} 350 {y + 5} T700 {y - 5}'/>" for y in (40, 95, 150, 205, 260, 315))
                 + "</g></svg>")
_PAPER = _b64svg("<svg xmlns='http://www.w3.org/2000/svg' width='300' height='300'><filter id='n'><feTurbulence "
                 "type='fractalNoise' baseFrequency='.85' numOctaves='3'/><feColorMatrix values='0 0 0 0 .35  0 0 0 0 .3  "
                 "0 0 0 0 .25  0 0 0 .09 0'/></filter><rect width='300' height='300' filter='url(#n)'/></svg>")
_APPLE = _b64svg("<svg xmlns='http://www.w3.org/2000/svg' width='1200' height='800' preserveAspectRatio='xMidYMid slice' "
                 "viewBox='0 0 1200 800'><defs><linearGradient id='g' x1='0' x2='1' y1='0' y2='1'><stop offset='0' "
                 "stop-color='#a7c4e6'/><stop offset='.5' stop-color='#e8d6f0'/><stop offset='1' stop-color='#f7d9c4'/>"
                 "</linearGradient></defs><rect width='1200' height='800' fill='url(#g)'/><circle cx='300' cy='220' r='170' "
                 "fill='#ffffff' opacity='.35'/><g stroke='#ffffff' stroke-opacity='.55' stroke-width='3' fill='none'>"
                 "<path d='M0 120 Q300 60 600 140 T1200 110'/><path d='M0 300 Q300 240 600 320 T1200 290'/>"
                 "<path d='M0 480 Q300 420 600 500 T1200 470'/></g><circle cx='760' cy='170' r='90' fill='#ffd29a' "
                 "opacity='.6'/><circle cx='900' cy='560' r='240' fill='#b8e0d2' opacity='.5'/><path d='M0 640 C 300 520 "
                 "520 760 1200 600 L1200 800 L0 800Z' fill='#ffffff' opacity='.25'/></svg>")
_STARS = ("radial-gradient(1px 1px at 20px 30px,#fff,transparent),radial-gradient(1px 1px at 120px 80px,#cfe3ff,transparent),"
          "radial-gradient(1.5px 1.5px at 210px 150px,#fff,transparent),radial-gradient(1px 1px at 330px 40px,#fff,transparent),"
          "radial-gradient(1px 1px at 400px 210px,#d9d0ff,transparent),radial-gradient(1.5px 1.5px at 520px 110px,#fff,transparent),"
          "radial-gradient(1px 1px at 60px 250px,#fff,transparent),radial-gradient(1px 1px at 470px 290px,#cfe3ff,transparent)")


def _cloud(colour, a, x, y, size="58vmax"):
    """One soft colour cloud (what a blurred circle looks like), as a CSS gradient."""
    return f"radial-gradient({size} {size} at {x} {y},{_rgba(colour, a)},{_rgba(colour, 0)} 62%)"


def backdrop(prefs: dict) -> dict:
    """The chosen background behind the glass:
       base   its main solid colour (for contrast sums, and anywhere a plain colour is needed)
       worst  the strongest colour patch a pane of glass can lie over
       bg     CSS background for the whole app
       layer  CSS for an extra moving layer (or '')"""
    p = DS.valid_prefs(prefs)
    _, light_acc, dark_acc, _ = DS.ACCENTS[p["accent"]]
    if not p["dark"]:
        k = p["bg_light"]
        if k == "theme":
            c1, c2 = _mix(light_acc, "#ffffff", .62), _mix(light_acc, "#ffffff", .74)
            return {"base": _mix(light_acc, "#ffffff", .93), "worst": c1, "layer": "",
                    "bg": f"{_cloud(c1, .9, '-5%', '-10%')},{_cloud(c2, .9, '105%', '110%')},linear-gradient(135deg,"
                          f"{_mix(light_acc, '#ffffff', .90)},{_mix(light_acc, '#f7f7f5', .96)} 55%,{_mix(light_acc, '#ffffff', .84)})"}
        if k == "waves":
            return {"base": "#eef0f6", "worst": "#dfe5f0", "layer": "",
                    "bg": f"{_WAVES} center/cover,{_cloud('#f6d9b8', .7, '92%', '0%', '40vmax')},"
                          "linear-gradient(160deg,#e8eef7,#f3eef6 50%,#f6efe8)"}
        if k == "grid":
            return {"base": "#f6f5f0", "worst": "#dfe9f3", "layer": "",
                    "bg": "linear-gradient(rgba(47,102,144,.10) 1px,transparent 1px) 0 0/24px 24px,"
                          "linear-gradient(90deg,rgba(47,102,144,.10) 1px,transparent 1px) 0 0/24px 24px,"
                          f"{_cloud('#dfe9f3', .95, '100%', '-5%', '46vmax')},#f6f5f0"}
        if k == "paper":
            return {"base": "#f3eee4", "worst": "#dccfb4", "layer": "",
                    "bg": f"{_PAPER},{_cloud('#d8c7a6', .6, '-4%', '108%', '44vmax')},"
                          f"{_cloud('#c9d6cc', .65, '104%', '-6%', '42vmax')},#f3eee4"}
        if k == "aurora":
            return {"base": "#f6f4fb", "worst": "#c4d6fb", "bg": "#f6f4fb",
                    "layer": f"background:{_cloud('#bcd3ff', .85, '8%', '4%', '52vmax')},"
                             f"{_cloud('#ffd0e6', .85, '92%', '30%', '48vmax')},{_cloud('#c8f3e2', .85, '45%', '100%', '46vmax')};"
                             "animation:ns-drift 22s ease-in-out infinite alternate"}
        if k == "apple":
            return {"base": "#e4e0ee", "worst": "#a7c4e6", "layer": "", "bg": f"{_APPLE} center/cover,#dfe6ee"}
        return {"base": "#edf0f3", "worst": "#c9d8ea", "layer": "",
                "bg": f"{_cloud('#c9d8ea', .95, '-5%', '-10%')},{_cloud('#eadccb', .95, '105%', '110%')},"
                      "linear-gradient(135deg,#eef1f6,#e7eef2 45%,#f1ede7)"}
    k = p["bg_dark"]
    if k == "black":
        return {"base": "#000000", "worst": "#000000", "layer": "", "bg": "#000"}
    if k == "aurora":
        return {"base": "#000000", "worst": _mix("#000000", "#1a6fa8", .5), "bg": "#000",
                "layer": f"background:{_cloud('#0f6b78', .55, '10%', '0%', '54vmax')},{_cloud('#6b3fa0', .5, '95%', '25%', '50vmax')},"
                         f"{_cloud('#1a6fa8', .5, '45%', '105%', '48vmax')};animation:ns-drift 26s ease-in-out infinite alternate"}
    if k == "stars":
        return {"base": "#000000", "worst": "#0d1a2e",
                "bg": f"{_STARS},radial-gradient(ellipse at 70% 120%,#0d1a2e 0%,#000 60%)",
                "layer": f"background:{_STARS};background-size:580px 320px;background-position:140px 90px;"
                         "animation:ns-twinkle 4s ease-in-out infinite alternate", "size": "580px 320px,auto"}
    if k == "grid":
        return {"base": "#000000", "worst": _mix("#000000", "#1a4f8a", .55), "layer": "",
                "bg": "linear-gradient(rgba(120,170,230,.09) 1px,transparent 1px) 0 0/24px 24px,"
                      "linear-gradient(90deg,rgba(120,170,230,.09) 1px,transparent 1px) 0 0/24px 24px,"
                      f"{_cloud('#1a4f8a', .55, '45%', '112%', '50vmax')},#000"}
    if k == "theme":
        return {"base": "#000000", "worst": _mix("#000000", dark_acc, .26), "layer": "",
                "bg": f"{_cloud(dark_acc, .26, '-5%', '-10%')},{_cloud(dark_acc, .18, '105%', '110%')},#000"}
    return {"base": "#000000", "worst": _mix("#000000", "#5b3a99", .45), "layer": "",
            "bg": f"{_cloud('#2f6690', .45, '-5%', '-10%')},{_cloud('#5b3a99', .45, '105%', '110%')},#000"}


def backdrop_swatch(prefs: dict, key: str, dark: bool) -> str:
    """A small preview of one background (Settings)."""
    bd = backdrop({**DS.valid_prefs(prefs), "dark": dark, ("bg_dark" if dark else "bg_light"): key})
    bg = bd["bg"]
    layer = re.search(r"background:([^;]*)", bd["layer"] or "")
    if layer and not bd.get("size"):               # aurora: its colours live in the moving layer - show them too
        bg = f"{layer.group(1)},{bg}"
    # sizes made for a whole screen (vmax) shrink to the swatch, or a swatch shows one flat colour (10 Nov fix)
    bg = re.sub(r"(\d+(?:\.\d+)?)vmax (\d+(?:\.\d+)?)vmax", lambda m: f"{float(m.group(1)) * 1.5:g}% {float(m.group(2)) * 2.4:g}%", bg)
    size = f"background-size:{bd['size']} !important;" if bd.get("size") else ""
    # !important: the glass button style would otherwise paint over the preview (it did - blank white swatches)
    return f"background:{bg} !important;{size}"


def _glass_css(p: dict, t: dict) -> str:
    """Everything that turns the flat design into liquid glass. Comes AFTER the flat rules, so it wins."""
    bd = backdrop(p)
    dark = t["scheme"] == "dark"
    acc = t["accent"]
    size = f"background-size:{bd['size']} !important;" if bd.get("size") else ""
    css = [f"""
.stApp{{background:{bd['bg']} !important;{size}}}
[data-testid="stAppViewContainer"],[data-testid="stMain"],[data-testid="stAppScrollToBottomContainer"],[data-testid="stBottom"],
[data-testid="stBottom"] > div{{background:transparent !important}}
@keyframes ns-drift{{0%{{transform:translate(0,0) scale(1)}}50%{{transform:translate(4%,3%) scale(1.08)}}100%{{transform:translate(-3%,5%) scale(.96)}}}}
@keyframes ns-twinkle{{from{{opacity:.15}}to{{opacity:.7}}}}
@keyframes ns-rise{{from{{opacity:0;translate:0 8px;scale:.99}}to{{opacity:1;translate:0 0;scale:1}}}}
@keyframes ns-pop{{0%,35%{{opacity:0;scale:.96}}100%{{opacity:1;scale:1}}}}
@keyframes ns-squish{{0%{{transform:scale(1)}}30%{{transform:scale(.93,.89)}}60%{{transform:scale(1.03,1.05)}}100%{{transform:scale(1)}}}}
@keyframes ns-sweep{{from{{background-position:100% 0}}to{{background-position:0 0}}}}
.ns-shimmer,[data-testid="stSpinner"] [data-testid="stMarkdownContainer"] p{{
  background:linear-gradient(100deg,{'#8b929b' if dark else '#5d636b'} 0%,{'#8b929b' if dark else '#5d636b'} 40%,{'#ffffff' if dark else '#d3d8df'} 50%,{'#8b929b' if dark else '#5d636b'} 60%,{'#8b929b' if dark else '#5d636b'} 100%);
  background-size:250% 100%;-webkit-background-clip:text;background-clip:text;color:transparent !important;
  -webkit-text-fill-color:transparent;animation:ns-sweep 2.2s linear infinite}}
[data-testid="stSpinner"] i{{display:none !important}}
.ns-busy{{display:flex;gap:.5rem;align-items:baseline;flex-wrap:wrap;margin:.2rem 0 .8rem;font-weight:600}}
@media (prefers-reduced-motion:reduce){{.ns-shimmer,[data-testid="stSpinner"] [data-testid="stMarkdownContainer"] p{{animation:none}}}}"""]
    if bd["layer"]:
        css.append(f'.stApp::before{{content:"";position:fixed;inset:-8%;z-index:0;pointer-events:none;{bd["layer"]}}}')
    # ---------------------------------------------------------------- panes of glass
    pane = ("background:var(--ns-glass) !important;-webkit-backdrop-filter:var(--ns-blur);backdrop-filter:var(--ns-blur);"
            "border:1px solid var(--ns-edge) !important;box-shadow:var(--ns-shine),var(--ns-drop) !important")
    css.append(f"""
[data-testid="stSidebar"]{{{pane};border-width:0 1px 0 0 !important}}
[data-testid="stSidebarContent"]{{background:transparent !important}}
.stApp [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"]:first-child .ns-cardmark){{{pane};
  border-radius:18px !important;position:relative;animation:ns-rise .4s cubic-bezier(.2,.9,.3,1.15) both}}
.stApp [class*="st-key-nslist-"]{{{pane};border-radius:18px !important;position:relative;
  animation:ns-rise .4s cubic-bezier(.2,.9,.3,1.15) both}}
.stApp [data-testid="stExpander"] details{{background:var(--ns-glass) !important;border:1px solid var(--ns-edge) !important;
  border-radius:14px !important;box-shadow:var(--ns-shine)}}
.stApp [data-testid="stForm"]{{border-color:var(--ns-edge) !important;border-radius:16px !important;background:var(--ns-glass)}}
[data-testid="stPopoverBody"],[role="listbox"],[data-testid="stToast"]{{background:var(--ns-glass3) !important;
  -webkit-backdrop-filter:var(--ns-blur);backdrop-filter:var(--ns-blur);border:1px solid var(--ns-edge) !important;
  border-radius:16px !important;box-shadow:var(--ns-shine),var(--ns-drop) !important}}
[data-testid="stPopoverBody"]{{animation:ns-pop .4s cubic-bezier(.2,.9,.3,1.2) both}}
[data-testid="stDialog"] [role="dialog"]{{background:var(--ns-glass3) !important;-webkit-backdrop-filter:blur(26px) saturate(170%);
  backdrop-filter:blur(26px) saturate(170%);border:1px solid var(--ns-edge) !important;border-radius:22px !important;
  box-shadow:var(--ns-shine),0 24px 70px rgba(0,0,0,{'.6' if dark else '.22'}) !important;color:var(--ns-fg);
  animation:ns-pop .32s cubic-bezier(.2,.9,.3,1.2)}}
[data-testid="stDialog"] [role="dialog"] :is(h1,h2,h3,h4,p,li,label,span){{color:var(--ns-fg)}}
[data-testid="stDialog"] > div:first-child{{-webkit-backdrop-filter:blur(3px);backdrop-filter:blur(3px)}}
.stApp [data-testid="stAlertContainer"]{{background:var(--ns-glass2) !important;border:1px solid var(--ns-edge);border-radius:14px !important;
  box-shadow:var(--ns-shine)}}
.stApp [data-testid="stChatInput"],.stApp [data-testid="stChatInput"] > div{{background:var(--ns-glass2) !important;
  border-color:var(--ns-edge) !important}}
.stApp [data-testid="stChatInput"]{{-webkit-backdrop-filter:var(--ns-blur);backdrop-filter:var(--ns-blur);border-radius:22px !important}}
.stApp [data-testid="stCode"] pre{{background:var(--ns-glass2) !important}}
.stApp [data-testid="stMetric"]{{background:var(--ns-glass);border:1px solid var(--ns-edge);border-radius:16px;padding:.7rem .9rem;
  box-shadow:var(--ns-shine)}}""")
    # the light that follows the pointer (set by the navsync component), on the big panes
    css.append(f"""
:is([data-testid="stSidebar"],.stApp [class*="st-key-nslist-"],.stApp [data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"]:first-child .ns-cardmark))::after{{
  content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;z-index:0;opacity:var(--ns-lit,0);transition:opacity .35s;
  background:radial-gradient(320px circle at var(--mx,30%) var(--my,0%),rgba(255,255,255,{'.10' if dark else '.5'}),transparent 46%);
  mix-blend-mode:{'screen' if dark else 'soft-light'}}}""")
    # ---------------------------------------------------------------- buttons
    sec = ('[data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-secondaryFormSubmit"],'
           '[data-testid="stBaseLinkButton-secondary"],[data-testid="stPopoverButton"]')
    pri = '[data-testid="stBaseButton-primary"],[data-testid="stBaseButton-primaryFormSubmit"],[data-testid="stBaseLinkButton-primary"]'
    if dark:
        sec_bg = "linear-gradient(180deg,rgba(255,255,255,.13),rgba(255,255,255,.05))"
        sec_sh = "inset 0 1px 0 rgba(255,255,255,.18),0 3px 10px rgba(0,0,0,.4)"
        pri_bg = f"linear-gradient(180deg,{_mix(acc, '#ffffff', .22)},{acc})"
        pri_sh = f"inset 0 1px 0 rgba(255,255,255,.5),0 0 20px {_rgba(acc, .28)}"
        danger = ("background:linear-gradient(180deg,rgba(255,90,80,.26),rgba(255,90,80,.12)) !important;"
                  "border-color:rgba(255,120,110,.4) !important;color:#ffb4ab !important")
        hot = "background:linear-gradient(180deg,#f0595e,#c4262c) !important;border-color:transparent !important;color:#fff !important"
    else:
        sec_bg = "linear-gradient(180deg,rgba(255,255,255,.9),rgba(255,255,255,.55))"
        sec_sh = "inset 0 1px 0 #fff,0 3px 9px rgba(20,30,50,.09)"
        pri_bg = f"linear-gradient(180deg,{_mix(acc, '#ffffff', .16)},{acc})"
        pri_sh = f"inset 0 1px 0 rgba(255,255,255,.3),0 6px 16px {_rgba(acc, .26)}"
        danger = ("background:linear-gradient(180deg,rgba(255,238,236,.96),rgba(255,216,212,.8)) !important;"
                  "border-color:rgba(255,255,255,.95) !important;color:#b42318 !important")
        hot = "background:linear-gradient(180deg,#e5484d,#c4262c) !important;border-color:transparent !important;color:#fff !important"
    css.append(f"""
.stApp :is({sec}){{background:{sec_bg} !important;border:1px solid var(--ns-edge) !important;border-radius:999px !important;
  box-shadow:{sec_sh} !important;transition:transform .18s cubic-bezier(.3,1.5,.5,1),box-shadow .2s,border-color .2s}}
.stApp :is({pri}){{background:{pri_bg} !important;border:1px solid transparent !important;border-radius:999px !important;
  box-shadow:{pri_sh} !important;transition:transform .18s cubic-bezier(.3,1.5,.5,1),box-shadow .2s}}
.stApp :is({sec},{pri}):hover:not(:disabled){{transform:translateY(-1px)}}
.stApp :is({sec},{pri}):active:not(:disabled){{transform:scale(.95)}}
.stApp :is({sec},{pri}).ns-press{{animation:ns-squish .45s cubic-bezier(.3,1.6,.5,1)}}
.stApp [class*="st-key-"][class*="-danger"] :is({sec}),.stApp [class*="st-key-nsdanger-"] :is({sec}){{{danger}}}
.stApp [class*="st-key-"][class*="-danger"] :is({sec}) *,.stApp [class*="st-key-nsdanger-"] :is({sec}) *{{color:inherit !important}}
.stApp [class*="st-key-nshot-"] :is({pri}){{{hot};box-shadow:inset 0 1px 0 rgba(255,255,255,.35),0 4px 14px rgba(196,38,44,.35) !important}}
.stApp [class*="st-key-nshot-"] :is({pri}) *{{color:#fff !important}}
.stApp [data-testid="stBaseButton-tertiary"]{{border-radius:999px !important}}
[data-testid="stSidebar"] :is([data-testid="stBaseButton-secondary"],[data-testid="stBaseButton-primary"]){{border-radius:12px !important;
  box-shadow:none !important;background:transparent !important;border:0 !important;transform:none !important}}
[data-testid="stSidebar"] [data-testid="stBaseButton-secondary"]:hover{{background:var(--ns-glass) !important}}
[data-testid="stSidebar"] [data-testid="stBaseButton-primary"]{{background:{_rgba(acc, .14) if dark else 'var(--ns-glass2)'} !important;
  box-shadow:{f'inset 0 0 0 1px {_rgba(acc, .38)},0 0 18px {_rgba(acc, .22)}' if dark else 'inset 0 1px 1px #fff,0 2px 8px rgba(20,30,50,.06)'} !important}}
[data-testid="stPopoverBody"] .st-key-ns-me-menu [data-testid="stBaseButton-secondary"]{{border-radius:12px !important;box-shadow:none !important;
  transform:none !important}}
.stApp :is(.st-key-ns-bug,.st-key-ns-help) [data-testid="stPopoverButton"],.stApp [class*="st-key-ns-ico"] [data-testid="stPopoverButton"]{{
  box-shadow:none !important;background:transparent !important;border:0 !important}}
.stApp .st-key-ns-me [data-testid="stPopoverButton"]{{background-size:cover !important;background-position:center !important;
  box-shadow:0 0 0 2px var(--ns-edge),0 4px 12px rgba(0,0,0,.18) !important;border-radius:50% !important}}""")
    # ---------------------------------------------------------------- inputs
    css.append(f"""
.stApp :is([data-testid="stTextInputRootElement"],[data-testid="stTextAreaRootElement"],[data-testid="stNumberInputContainer"]){{
  background:var(--ns-glass2) !important;border-color:var(--ns-edge) !important;border-radius:12px !important;
  box-shadow:inset 0 1px 2px rgba(0,0,0,{'.35' if dark else '.05'})}}
.stApp [data-testid="stMultiSelect"] > div > div,.stApp [data-testid="stSelectbox"] > div > div{{background:var(--ns-glass2) !important;
  border-color:var(--ns-edge) !important;border-radius:12px !important}}
.stApp [data-testid="stFileUploaderDropzone"]{{background:var(--ns-glass) !important;border-color:var(--ns-edge) !important;border-radius:14px !important}}
.stApp [class*="st-key-note-"] :is([data-testid="stTextAreaRootElement"]){{background:var(--ns-glass3) !important}}
.stApp .ns-page,.stApp [class*="st-key-notepage"]{{background-color:var(--ns-glass3) !important;border-color:var(--ns-edge) !important;
  border-radius:16px !important;box-shadow:var(--ns-shine),var(--ns-drop)}}
.stApp iframe[title*="notepage"]{{border-radius:16px;box-shadow:var(--ns-drop)}}""")
    # ---------------------------------------------------------------- tabs: a glass bar with a bubble that slides
    bubble = (f"background:{_rgba(acc, .2)} !important;box-shadow:inset 0 0 0 1px {_rgba(acc, .55)},0 0 20px {_rgba(acc, .4)}"
              if dark else "background:rgba(255,255,255,.9) !important;box-shadow:inset 0 1px 1px #fff,0 4px 14px rgba(31,35,40,.12)")
    css.append(f"""
.stApp [role="tablist"]{{box-shadow:var(--ns-shine) !important;background:var(--ns-glass);border:1px solid var(--ns-edge) !important;
  border-radius:999px;padding:4px;gap:2px;width:fit-content;max-width:100%;-webkit-backdrop-filter:var(--ns-blur);backdrop-filter:var(--ns-blur)}}
.stApp [data-testid="stTab"]{{padding:.3rem .95rem !important;border-radius:999px;height:auto !important;z-index:1}}
.stApp [data-testid="stTab"] [data-testid="stMarkdownContainer"] p{{color:var(--ns-muted) !important;position:relative;z-index:2}}
.stApp [data-testid="stTab"][data-selected="true"] [data-testid="stMarkdownContainer"] p{{color:var(--ns-fg) !important;font-weight:600}}
.stApp [data-testid="stTab"] .react-aria-SelectionIndicator{{inset:0 !important;width:auto !important;height:auto !important;
  border-radius:999px !important;{bubble};z-index:0}}
.stApp [class*="st-key-ns-viewtabs"] [data-testid="stButtonGroup"]{{border-bottom:0 !important;background:var(--ns-glass);
  border:1px solid var(--ns-edge);border-radius:999px;padding:4px;width:fit-content !important;max-width:100%;box-shadow:var(--ns-shine);
  -webkit-backdrop-filter:var(--ns-blur);backdrop-filter:var(--ns-blur);gap:2px}}
.stApp [class*="st-key-ns-viewtabs"] [data-testid="stButtonGroup"] button{{border-radius:999px !important;border:0 !important;margin:0 !important;
  padding:.3rem .95rem !important;transition:background .3s,box-shadow .3s,color .3s}}
.stApp [class*="st-key-ns-viewtabs"] [data-testid="stButtonGroup"] button:is([data-selected="true"],[aria-checked="true"]){{
  {bubble};border:0 !important;color:var(--ns-fg) !important}}
.stApp [data-testid="stButtonGroup"] button{{background:var(--ns-glass) !important;border-color:var(--ns-edge) !important;border-radius:999px !important}}
.stApp [data-testid="stButtonGroup"] button[data-selected="true"]{{{bubble};border-color:transparent !important;color:var(--ns-fg) !important}}""")
    # ---------------------------------------------------------------- small things
    css.append(f"""
.stApp .ns-tag{{background:var(--ns-glass2);box-shadow:inset 0 1px 0 {'rgba(255,255,255,.12)' if dark else '#fff'}}}
.stApp .ns-bar{{background:var(--ns-glass2)}}
.stApp .ns-brand{{letter-spacing:.01em}}
.stApp [data-testid="stCheckbox"] label:has(input[role="switch"]) > div:first-of-type{{background:{'rgba(255,255,255,.16)' if dark else 'rgba(31,35,40,.16)'} !important;
  box-shadow:inset 0 1px 2px rgba(0,0,0,.18)}}
.stApp [data-testid="stCheckbox"] label:has(input[role="switch"]) > div:first-of-type > div{{background:#fff !important;
  box-shadow:0 1px 3px rgba(0,0,0,.3);transition:transform .28s cubic-bezier(.4,1.5,.5,1) !important}}
.stApp [data-testid="stExpander"] summary{{border-radius:14px}}
.stApp hr{{border-color:var(--ns-line) !important;background:var(--ns-line)}}
[class*="st-key-darkbtn"] button::after{{background:{'rgba(255,255,255,.18)' if dark else 'rgba(31,35,40,.18)'}}}
@media (prefers-reduced-motion:reduce){{.stApp::before,.stApp *{{animation:none !important;transition:none !important}}}}
@media (max-width:640px){{[data-testid="stSidebar"]{{background:var(--ns-glass3) !important}}}}""")
    if not dark:
        # Apple-style bending of what is behind the glass (Chrome and Edge only; the navsync component adds
        # the ns-lens class once it has put the bending filter on the page - elsewhere it's plain frosted glass).
        css.append("""
html.ns-lens [data-testid="stSidebar"]{backdrop-filter:url(#ns-lens) blur(7px) saturate(175%) brightness(1.04)}
html.ns-lens .stApp :is([role="tablist"],[class*="st-key-ns-viewtabs"] [data-testid="stButtonGroup"]){backdrop-filter:url(#ns-lens) blur(5px) saturate(175%)}""")
    return "\n".join(css)


def structure_css(dark: bool) -> str:
    """Layout pieces that exist under EVERY design (10 Nov, "fewer cards"): rows in a list, the glass icon tiles,
    icons on buttons, the one-button photo picker, the profile head. Colours fall back to plain ones when the
    design's own variables (--ns-*) are not set."""
    return _compact(icons.css(dark) + """
.ns-cardmark{display:none}
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .ns-cardmark){display:none !important}
.stApp [class*="st-key-nslist-"]{gap:0 !important;padding:0 !important;border:1px solid var(--ns-line,#e3e3e3);border-radius:14px;overflow:hidden}
.stApp [class*="st-key-nslist-"] > *{padding:.72rem 1rem;border-top:1px solid var(--ns-line,#e3e3e3);position:relative;z-index:1}
.stApp [class*="st-key-nslist-"] > *:first-child{border-top:0}
.stApp [class*="st-key-nslist-"] > [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .ns-cardmark) + *{border-top:0}
.stApp [class*="st-key-nsrow-"]{gap:.5rem !important}
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"]{flex-wrap:nowrap !important;gap:.75rem !important;align-items:center}
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]{min-width:0 !important}
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child{
  flex:0 0 auto !important;width:auto !important;min-width:0 !important}
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child{flex:1 1 0 !important}
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child [data-testid="stVerticalBlock"]{align-items:flex-end}
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child :is(.stButton,.stPopover,.stLinkButton,.stDownloadButton){width:auto !important}
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child button{white-space:nowrap}
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child [data-testid="stCheckbox"]{width:auto}
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child [data-testid="stCheckbox"] [data-testid="stWidgetLabel"]{display:none}
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child [data-testid="stSelectbox"]{min-width:13.5rem}
[data-testid="stMarkdownContainer"]:has(> :is(.ns-row,.ns-me-head,.ns-thumb-n,.ns-joinline)){margin-bottom:0 !important}
.ns-row{display:flex;align-items:center;gap:.8rem;min-width:0}
.ns-row.ns-row-sub{padding-left:calc(38px + .8rem)}
.ns-row .ns-row-t{min-width:0;line-height:1.3}
.ns-row .ns-row-t > b{display:block;font-weight:700;font-size:1rem;overflow-wrap:anywhere}
.ns-row .ns-row-t span{display:block;color:var(--ns-muted,#666);font-size:.86rem;font-weight:600;overflow-wrap:anywhere}
.ns-row .ns-row-t .ns-tag{display:inline-block;margin-left:0}
.ns-row .ns-row-t > b .ns-tag{margin-left:6px;vertical-align:3px}
.stApp [class*="st-key-nsrow-"] .ns-row-t b,.stApp [class*="st-key-nsrow-"] .ns-row-t span{font-family:inherit}
.ns-swatches{display:flex;gap:7px;flex-wrap:wrap;justify-content:flex-end}
.ns-swatches span{width:22px;height:22px;border-radius:50%;border:2px solid #fff;box-shadow:0 0 0 1px rgba(128,128,128,.45)}
.ns-swatches span.on{box-shadow:0 0 0 2px var(--ns-fg,#222)}
.stApp [class*="st-key-acc-"] button{width:28px;height:28px;min-height:0 !important;padding:0 !important;border-radius:50% !important;
  border:2px solid rgba(255,255,255,.92) !important;box-shadow:0 0 0 1px rgba(128,128,128,.45) !important}
.stApp [class*="st-key-acc-"] button p,.stApp [class*="st-key-bgp-"] button p{font-size:0 !important}
.stApp [class*="st-key-bgp-"] button{width:118px;height:60px;min-height:0 !important;padding:0 !important;border-radius:13px !important;
  border:2px solid rgba(255,255,255,.92) !important;box-shadow:0 0 0 1px rgba(128,128,128,.4) !important;background-size:cover !important}
.stApp .st-key-nsbar-bgs [data-testid="stColumn"] [data-testid="stVerticalBlock"]{gap:.1rem;align-items:center}
.ns-thumb{height:54px;border-radius:12px;border:2px solid rgba(255,255,255,.9);box-shadow:0 0 0 1px rgba(128,128,128,.4);overflow:hidden}
.ns-thumb.on{box-shadow:0 0 0 2.5px var(--ns-accent,#2f6690)}
.ns-thumb-n{font-size:.82rem;font-weight:600;text-align:center;margin:.25rem 0 .1rem;color:var(--ns-fg,#222)}
/* the profile head: picture, name, and ONE button that opens the phone's / computer's photo picker */
.stApp .st-key-profile-head{gap:.7rem !important}
.ns-me-head{display:flex;align-items:center;gap:1.1rem}
.ns-me-head .ns-av{box-shadow:0 0 0 3px var(--ns-edge,#fff),0 8px 22px rgba(20,30,50,.18)}
.ns-me-head b{display:block;font-size:1.45rem;line-height:1.2}
.ns-me-head span{color:var(--ns-muted,#666);font-size:.92rem;font-weight:600}
.stApp [class*="st-key-nsphoto-"] [data-testid="stFileUploader"]{width:auto}
.stApp [class*="st-key-nsphoto-"] [data-testid="stFileUploader"] > label{display:none}
.stApp [class*="st-key-nsphoto-"] [data-testid="stFileUploaderDropzone"]{background:transparent !important;border:0 !important;padding:0 !important;
  min-height:0 !important;width:auto;display:inline-flex}
.stApp [class*="st-key-nsphoto-"] [data-testid="stFileUploaderDropzoneInstructions"]{display:none !important}
.stApp [class*="st-key-nsphoto-"] [data-testid="stFileUploaderDropzone"] button span:has(> [data-testid="stIconMaterial"]){display:none}
.stApp [class*="st-key-nsphoto-"] [data-testid="stFileUploaderDropzone"] button p{font-size:0 !important}
.stApp [class*="st-key-nsphoto-"] [data-testid="stFileUploaderDropzone"] button p::after{content:var(--ns-photo-label,"Add photo");font-size:1.05rem;font-weight:500}
.stApp [class*="st-key-nsphoto-"] [data-testid="stFileUploaderDropzone"] button p::before{content:"";display:inline-block;width:1.15rem;height:1.15rem;
  margin-right:.42rem;vertical-align:-.2rem;background:currentColor;-webkit-mask:var(--ns-i-camera) center/contain no-repeat;
  mask:var(--ns-i-camera) center/contain no-repeat}
.stApp [class*="st-key-nsphoto-"] [data-testid="stFileUploaderFile"]{display:none}
.stApp [class*="st-key-nsbar-"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"]{flex-wrap:wrap !important;gap:.55rem !important;align-items:center}
.stApp [class*="st-key-nsbar-"] > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]{flex:0 0 auto !important;
  width:auto !important;min-width:0 !important}
.stApp [class*="st-key-nsbar-"] :is(.stButton,.stPopover,.stLinkButton) {width:auto !important}
.stApp [class*="st-key-nsbar-"] button{white-space:nowrap}
@media (max-width:640px){
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"]{flex-wrap:wrap !important}
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child{flex:1 1 12rem !important}
.stApp [class*="st-key-nsrow-"] > [data-testid="stLayoutWrapper"]:first-child > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child{margin-left:auto}
.stApp [class*="st-key-nslist-"] > *{padding:.7rem .8rem}
.ns-row.ns-row-sub{padding-left:0}
.ns-me-head{gap:.8rem}.ns-me-head b{font-size:1.25rem}
}
.ns-joincode{font-family:'IBM Plex Mono',ui-monospace,Menlo,monospace !important;font-weight:600;font-size:1.35rem;color:var(--ns-fg,#222);letter-spacing:.08em;
  padding:.3rem .8rem;border-radius:12px;background:var(--ns-glass2,rgba(128,128,128,.12));border:1px solid var(--ns-edge,transparent);display:inline-block}
.stApp [class*="st-key-nsdanger-"] button,.stApp [class*="st-key-"][class*="-danger"] button{color:#b42318}
.ns-ans{margin:.45rem 0 .25rem;padding:.6rem .85rem;border-radius:12px;line-height:1.55;
  background:""" + ("rgba(196,138,0,.14)" if dark else "rgba(255,246,220,.88)") + """;border:1px solid rgba(196,138,0,.3)}
.ns-ans b{display:flex;gap:.35rem;align-items:center;font-size:.92rem;color:""" + ("#f3d27a" if dark else "#7a5600") + """;margin-bottom:.1rem}
.ns-ans span{display:block}
.ns-ans.ns-ans0{background:""" + ("rgba(255,255,255,.06)" if dark else "rgba(255,255,255,.6)") + """;border-color:var(--ns-line,#e3e3e3)}
.ns-ans.ns-ans0 b{color:var(--ns-muted,#666)}
.ns-file b{display:block;overflow-wrap:anywhere}.ns-file span{font-size:.85rem;color:var(--ns-muted,#666)}
.stApp [class*="st-key-nsanswer-"],.stApp [class*="st-key-nsfile-"]{padding:.9rem 1rem;border-radius:16px;
  border:1px solid var(--ns-line,#e3e3e3);background:var(--ns-glass,rgba(255,255,255,.55))}
.stApp [class*="st-key-nsq-"]{padding:.55rem 0 .7rem;border-bottom:1px solid var(--ns-line,#e3e3e3)}
.stApp [class*="st-key-nsq-"]:last-child{border-bottom:0}
.stApp [data-testid="stButtonGroup"] button[aria-pressed="true"][aria-pressed],
.stApp :is([class*="st-key-dl"],[class*="st-key-lqa-filter"]) [data-testid="stButtonGroup"] button[aria-checked="true"][aria-checked]{
  background:var(--ns-accent,#202124) !important;color:var(--ns-on,#fff) !important;border-color:var(--ns-accent,#202124) !important}
.stApp [data-testid="stButtonGroup"] button[aria-pressed="true"] *,
.stApp :is([class*="st-key-dl"],[class*="st-key-lqa-filter"]) [data-testid="stButtonGroup"] button[aria-checked="true"] *{color:inherit !important}
.stApp [data-testid="stButtonGroup"] button[aria-pressed="true"] p::before{content:"\\2713\\00a0";font-weight:700}""")

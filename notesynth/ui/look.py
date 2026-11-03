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

Streamlit 1.63 hooks used: data-testid on widgets, data-selected on chosen items, role= on tabs,
radios, switches and list boxes. (Streamlit no longer exposes "data-baseweb".)
"""
import re

from .. import design as DS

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
    # 3 Nov: grey captions and the accent (selected tab, links) must reach 4.5:1 on every background they sit on
    grounds = [t["bg"], t["side"], t["surface"], t["chip"]]
    t["muted"] = reach_contrast(t["muted"], grounds, t["fg"], over=t["bg"])
    t["accent"] = reach_contrast(t["accent"], grounds, t["fg"], over=t["bg"])
    return t


def app_css(prefs: dict) -> str:
    """CSS for the whole app under the NEW design. Returns '' under the original design."""
    if DS.preset() != "new":
        return ""
    p = DS.valid_prefs(prefs)
    t = tokens(p)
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
.stApp :is(button,[data-testid="stTab"],[data-testid="stSidebar"]) p{{font-size:1.05rem;font-weight:500}}""")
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
    # Popovers (ⓘ, ⚙ page style) open in a layer OUTSIDE .stApp: give them the same rules.
    out = re.sub(r"\.stApp (?=[\[:.a-z])", ':is(.stApp,[data-testid="stPopoverBody"]) ', "\n".join(css))
    return _compact(out)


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
    if DS.preset() != "new":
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
    new = DS.preset() == "new"
    t = tokens(p) if new else {"bg": "#ffffff", "surface": "#ffffff", "fg": "#262730", "muted": "#808495",
                               "line": "#e6e6e6", "accent": "#2f6690", "hl": "#fde68a", "chip": "#eef2f6",
                               "scheme": "light"}
    _, note_stack, note_g = DS.NOTE_FONTS[p["note_font"]] if new else (None, None, None)
    font = note_stack or '"Source Sans Pro","Source Sans 3",-apple-system,"Segoe UI",sans-serif'
    bg, pad_left = _background(style if (new and style in DS.PAGE_STYLES) else "plain")
    return _compact(_fonts_link(note_g) + "\n:root{" + "".join(f"--ns-{k}:{v};" for k, v in t.items() if k != "scheme")
                    + f"color-scheme:{t['scheme']};--line:{LINE}px;--font:{font};--padl:{pad_left or '18px'}}}\n"
                    + ".page{" + bg + "}")

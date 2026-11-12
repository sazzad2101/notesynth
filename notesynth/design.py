"""
The look of NoteSynth in ONE place: the design switch, and every font, theme colour and
notebook page style a user can choose. Nothing here imports Streamlit, so the API can
check choices against the same lists.

THE SWITCH (zero code): design.toml in the project folder
    preset = "glass"      Liquid glass (10 Nov 2026): frosted backgrounds with Apple-style liquid glass on top
                          (light), dark liquid glass (dark), each user picks a background in Settings.
                          Everything from "new" (fonts, theme colours, page styles) still applies.
    preset = "new"        Graphite design (18 Oct 2026): flat colours, Cormorant Garamond for the app's own
                          text, pure-black dark mode, notebook page styles, per-user choices in Settings.
    preset = "original"   Exactly how NoteSynth looked before the redesign. User choices are ignored.
Double-click DESIGN-GLASS / DESIGN-FLAT / DESIGN-ORIGINAL (.command), then restart NoteSynth.

To add a font: add one line to APP_FONTS or NOTE_FONTS (label, CSS font stack, Google Fonts name).
To add a theme colour: add one line to ACCENTS (label, colour on light, colour on dark, light palette).
"""
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DESIGN_FILE = ROOT / "design.toml"


def preset() -> str:
    """'new' or 'original'. Read every time, so the switch needs no code change."""
    try:
        p = tomllib.loads(DESIGN_FILE.read_text()).get("preset", "glass")
    except (OSError, tomllib.TOMLDecodeError):
        p = "glass"
    return p if p in PRESETS else "glass"


PRESETS = ("glass", "new", "original")


def styled() -> bool:
    """True when NoteSynth paints its own look (glass or the flat Graphite design), False for the original."""
    return preset() in ("glass", "new")


def glass() -> bool:
    return preset() == "glass"


# key: (label, CSS font stack, Google Fonts family spec or None)
APP_FONTS = {
    "cormorant": ("Cormorant Garamond · elegant serif", '"Cormorant Garamond", Garamond, Georgia, serif', "Cormorant+Garamond:wght@500;600;700"),
    "quintessential": ("Quintessential · calligraphic", '"Quintessential", "Palatino Linotype", Palatino, Georgia, serif', "Quintessential"),
    "spectral": ("Spectral · quiet serif", 'Spectral, Georgia, serif', "Spectral:wght@400;600"),
    "atkinson": ("Atkinson Hyperlegible · very clear", '"Atkinson Hyperlegible", -apple-system, "Segoe UI", sans-serif', "Atkinson+Hyperlegible:wght@400;700"),
    "original": ("Original · Streamlit's Source Sans", None, None),
}
NOTE_FONTS = {
    "atkinson": ("Atkinson Hyperlegible · very clear", '"Atkinson Hyperlegible", -apple-system, "Segoe UI", sans-serif', "Atkinson+Hyperlegible:wght@400;700"),
    "literata": ("Literata · made for long reading", 'Literata, Georgia, serif', "Literata:opsz,wght@7..72,400;7..72,600"),
    "newsreader": ("Newsreader · crisp serif", 'Newsreader, Georgia, serif', "Newsreader:opsz,wght@6..72,400;6..72,600"),
    "crimson": ("Crimson Pro · bookish", '"Crimson Pro", Georgia, serif', "Crimson+Pro:wght@400;600"),
    "original": ("Original · Streamlit's Source Sans", None, None),
}
# Theme colours. Each one tints the WHOLE app in light mode (background, sidebar, cards, selected items);
# dark mode stays pure black and the colour only tints highlights.
# key: (label, accent on light, accent on pure black, light palette)
#   The accent on black is the SAME hue and saturation as on light, only brighter, so a colour looks like itself
#   in both modes (21 Oct; before, dark mode used softer pastels). Each has at least 7:1 contrast on black.
#   Graphite can't stay near-black on black, so it becomes a light grey.
#   light palette: bg = page background, side = sidebar, surface = cards / text boxes, fg = text,
#                  muted = secondary text, line = borders, chip = selected-item tint
def _pal(bg, side, surface, fg, muted, line, chip):
    return {"bg": bg, "side": side, "surface": surface, "fg": fg, "muted": muted, "line": line, "chip": chip}


ACCENTS = {
    "graphite": ("Grey-ish", "#202124", "#bfc2c8", _pal("#f6f6f6", "#eeeeee", "#ffffff", "#202124", "#63666b", "#e0e0e0", "#e6e6e6")),
    "sky": ("Blue-ish", "#1a6fa8", "#309ce4", _pal("#f2f8fc", "#e3f0f9", "#fbfdff", "#142430", "#54677a", "#d3e4f0", "#d9eaf7")),
    "ink": ("Navy-ish", "#27408b", "#7d95dd", _pal("#f4f6fa", "#e9eef6", "#fbfcfe", "#1b2230", "#5b6575", "#dbe2ec", "#dfe6f5")),
    "green": ("Green-ish", "#2f6150", "#4ea889", _pal("#f3f6f4", "#e8eeea", "#fbfcfb", "#1c2622", "#5a6a63", "#d9e2dd", "#dce9e2")),
    "teal": ("Teal-ish", "#0f6b78", "#13a7bb", _pal("#f2f7f8", "#e5eff1", "#fbfdfd", "#172629", "#56686c", "#d6e3e6", "#d9ebee")),
    "plum": ("Purple-ish", "#6b3fa0", "#a987d2", _pal("#f7f5fa", "#eee9f5", "#fdfcfe", "#241d2e", "#665e72", "#e3dcec", "#e8dff5")),
    "red": ("Red-ish", "#b23a48", "#d77b86", _pal("#fbf6f6", "#f5eaeb", "#fffdfd", "#2a1f21", "#6e5f62", "#ecdfe0", "#f4e0e3")),
    "amber": ("Orange-ish", "#8a5a00", "#d18900", _pal("#faf7f1", "#f3ecdf", "#fffdf9", "#2a2418", "#6e6555", "#e9e0cf", "#f1e4c9")),
}
DARK = {"bg": "#000000", "side": "#000000", "surface": "#000000", "fg": "#ececec", "muted": "#8e9196",
        "line": "#262626"}
PAGE_STYLES = {
    "plain": "Plain",
    "ruled": "Ruled · exercise book",
    "squared": "Squared · maths",
    "dotted": "Dotted · bullet journal",
    "legal": "Legal pad",
    "engineering": "Engineering grid",
}

# Backgrounds behind the glass (10 Nov; liquid-glass design only). One list for light mode, one for dark;
# each user picks one of each in Settings. The CSS for every key is in ui/look.py (BACKDROPS).
BG_LIGHT = {
    "mist": "Calm mist",
    "theme": "Your theme colour",
    "waves": "Soft waves",
    "grid": "Notebook grid",
    "paper": "Paper and ink",
    "aurora": "Pastel aurora",
    "apple": "Liquid glass",
}
BG_DARK = {
    "glow": "Night glow",
    "black": "Pure black",
    "aurora": "Night aurora",
    "stars": "Starfield",
    "grid": "Midnight grid",
    "theme": "Your theme colour",
}

DEFAULTS = {"app_font": "cormorant", "note_font": "atkinson", "accent": "graphite", "dark": False,
            "bg_light": "mist", "bg_dark": "glow"}
DEFAULT_PAGE_STYLE = "plain"
ORIGINAL_ACCENT = ("#2f6690", "#2f6690")        # the blue of the pre-redesign look


def valid_prefs(p: dict) -> dict:
    """Keep only known keys and known values; fill the rest with defaults."""
    p = p or {}
    return {"app_font": p.get("app_font") if p.get("app_font") in APP_FONTS else DEFAULTS["app_font"],
            "note_font": p.get("note_font") if p.get("note_font") in NOTE_FONTS else DEFAULTS["note_font"],
            "accent": p.get("accent") if p.get("accent") in ACCENTS else DEFAULTS["accent"],
            "dark": bool(p.get("dark", DEFAULTS["dark"])),
            "bg_light": p.get("bg_light") if p.get("bg_light") in BG_LIGHT else DEFAULTS["bg_light"],
            "bg_dark": p.get("bg_dark") if p.get("bg_dark") in BG_DARK else DEFAULTS["bg_dark"]}

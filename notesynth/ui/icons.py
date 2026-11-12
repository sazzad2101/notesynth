"""
NoteSynth's own icons (10 Nov 2026) - drawn for NoteSynth, not emoji and not a downloaded icon pack.

Each icon is a small line drawing on a 24 x 24 grid (GLYPHS). They are used in two ways:
  tile(name)        a "glass tile": a small frosted square with the coloured, slightly raised symbol, shown at the
                    start of a settings row (Profile & security, Settings, Manage class).
  BUTTONS           the same drawings on buttons, in the button's own text colour. A button gets its icon from
                    its key (see BUTTONS below), so no button has to be rebuilt to carry one.

How it is drawn: the drawing is sent to the browser once, as a CSS "mask" (--ns-i-<name>). A tile or a button
then paints a colour THROUGH that mask - which is why one drawing can be any colour, follows the theme colour and
dark mode, and stays sharp at every size.

To add an icon: add one line to GLYPHS (name: (hue 0-360, drawing)). To put it on a button: add the button's key
to BUTTONS under that icon's name (a key ending in * matches every key that starts with it).
"""
import base64

# name: (hue for the tile, SVG drawing on a 24x24 grid; lines are stroked, <circle class dot> are filled)
_DOT = "fill='#000' stroke='none'"
GLYPHS = {
    "key": (38, "<circle cx='8' cy='15.5' r='4.2'/><path d='M11.2 12.6 20 3.8M16.6 7.2l2.6 2.6M14.4 9.4l2 2'/>"),
    "shield": (212, "<path d='M12 2.8 19.2 5.6v5.6c0 4.6-3 8.1-7.2 9.8-4.2-1.7-7.2-5.2-7.2-9.8V5.6Z'/><path d='m8.8 12 2.2 2.2 4.3-4.4'/>"),
    "finger": (272, "<path d='M4.6 9.4a8 8 0 0 1 14.8 0M7.2 18a14 14 0 0 1-1.1-5.4 5.9 5.9 0 0 1 11.8 0v.6M12 12.4v1.4c0 2.9.9 5.3 2.3 7.2M9 13c0 2.7.6 5.3 1.9 7.7M17.7 16.4c-.2 1.5-.6 2.9-1.2 4.1'/>"),
    "laptop": (188, "<rect x='4.5' y='5' width='15' height='10.5' rx='1.8'/><path d='M2.5 18.8h19'/>"),
    "phone": (188, "<rect x='7' y='2.8' width='10' height='18.4' rx='2.4'/><path d='M10.8 18h2.4'/>"),
    "tablet": (188, "<rect x='4.6' y='2.8' width='14.8' height='18.4' rx='2.2'/><path d='M10.6 18h2.8'/>"),
    "devices": (188, "<rect x='2.8' y='5' width='12.4' height='9' rx='1.6'/><path d='M1.8 17.4h9.4'/><rect x='14.6' y='9' width='6.8' height='11.6' rx='1.6'/>"),
    "terminal": (215, "<rect x='3' y='4.6' width='18' height='14.8' rx='2.2'/><path d='m7 9.6 3 2.6-3 2.6M12.6 15h4.4'/>"),
    "alert": (28, f"<path d='M12 3.5 21 19.5H3Z'/><path d='M12 9.5v4.5'/><circle cx='12' cy='16.9' r='1.1' {_DOT}/>"),
    "download": (145, "<path d='M12 3.8v11M7.4 10.4 12 15l4.6-4.6M4.8 19.8h14.4'/>"),
    "upload": (145, "<path d='M12 15V4M7.4 8.6 12 4l4.6 4.6M4.8 19.8h14.4'/>"),
    "trash": (358, "<path d='M4 6.8h16M9.2 6.8V4.2h5.6v2.6M6.2 6.8l.9 13h9.8l.9-13M10.2 10.6v5.6M13.8 10.6v5.6'/>"),
    "palette": (24, "<path d='M12 3a9 9 0 1 0 0 18c1.4 0 2-.9 2-1.9 0-1.2-1-1.5-1-2.5 0-1 .8-1.6 1.9-1.6h2.2A3.9 3.9 0 0 0 21 11.1C21 6.6 17 3 12 3Z'/>"
                     f"<circle cx='7.6' cy='11.2' r='1.25' {_DOT}/><circle cx='10' cy='7.3' r='1.25' {_DOT}/><circle cx='14.8' cy='7.3' r='1.25' {_DOT}/>"),
    "image": (326, "<rect x='3' y='4.6' width='18' height='14.8' rx='2.4'/><circle cx='8.6' cy='9.6' r='1.6'/><path d='m20.6 15.6-4.8-4.8L6.4 19.2'/>"),
    "moon": (245, "<path d='M19.8 14.6A8.2 8.2 0 1 1 9.4 4.2a6.6 6.6 0 0 0 10.4 10.4Z'/>"),
    "type": (215, "<path d='M3.6 18.4 8.2 6l4.6 12.4M5.4 14h5.6M19.8 12.4v6M19.8 15.4a2.7 2.7 0 1 1-2.7-2.7 2.7 2.7 0 0 1 2.7 2.7Z'/>"),
    "pen": (42, "<path d='M4.2 19.8 5.2 16 16 5.2a2.1 2.1 0 0 1 3 3L8.2 19Z M14 7.2l3 3'/>"),
    "reset": (215, "<path d='M4.4 12a7.6 7.6 0 1 0 2.2-5.4L4.2 9M4.2 4.4V9h4.6'/>"),
    "bell": (6, "<path d='M6.2 16.2v-5a5.8 5.8 0 0 1 11.6 0v5l1.8 2H4.4Z M10 20.8h4'/>"),
    "draw": (48, "<path d='M3.8 17.6c2.2-4.6 4.4-9.8 6.6-9.8 2.6 0-.8 8.6 1.8 8.6 1.8 0 3-4.4 4.6-4.4 1.2 0 1.2 2.2 3.4 2.2'/>"),
    "camera": (215, "<path d='M4.6 7.4h2.8L9 4.8h6l1.6 2.6h2.8a1.8 1.8 0 0 1 1.8 1.8v8.8a1.8 1.8 0 0 1-1.8 1.8H4.6a1.8 1.8 0 0 1-1.8-1.8V9.2a1.8 1.8 0 0 1 1.8-1.8Z'/><circle cx='12' cy='13.4' r='3.4'/>"),
    "globe": (205, "<circle cx='12' cy='12' r='8.8'/><path d='M3.4 12h17.2M12 3.2c2.8 2.6 2.8 15 0 17.6M12 3.2c-2.8 2.6-2.8 15 0 17.6'/>"),
    "plus": (150, "<path d='M12 5v14M5 12h14'/>"),
    "copy": (215, "<rect x='8.6' y='8.6' width='11.4' height='11.4' rx='2.2'/><path d='M15.4 8.6V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v7.4a2 2 0 0 0 2 2h2.6'/>"),
    "qr": (215, "<rect x='3.6' y='3.6' width='6.4' height='6.4' rx='1.2'/><rect x='14' y='3.6' width='6.4' height='6.4' rx='1.2'/><rect x='3.6' y='14' width='6.4' height='6.4' rx='1.2'/><path d='M14 14h2.6v2.6M20.4 14v.2M14 20.4h2.6M19.4 18v2.4'/>"),
    "expand": (215, "<path d='M14 4h6v6M10 20H4v-6M20 4l-7 7M4 20l7-7'/>"),
    "refresh": (150, "<path d='M19.6 12a7.6 7.6 0 1 1-2.2-5.4L19.8 9M19.8 4.4V9h-4.6'/>"),
    "chart": (188, "<path d='M4 20.2h16.4M7 16.4v-4.6M11.4 16.4V7.2M15.8 16.4v-6.4M20 16.4V4.6'/>"),
    "star": (42, "<path d='M12 3.6l2.6 5.3 5.8.8-4.2 4.1 1 5.8L12 16.9l-5.2 2.7 1-5.8-4.2-4.1 5.8-.8Z'/>"),
    "task": (160, "<rect x='5' y='4.4' width='14' height='16.6' rx='2.2'/><path d='M9 3.2h6v2.6H9ZM8.8 13l2.2 2.2 4.2-4.2'/>"),
    "book": (28, "<path d='M12 6.4c-1.8-1.4-4.4-2-7.6-2v13.4c3.2 0 5.8.6 7.6 2 1.8-1.4 4.4-2 7.6-2V4.4c-3.2 0-5.8.6-7.6 2ZM12 6.4v13.4'/>"),
    "handover": (265, "<path d='M4 8.2h14.6M15 4.6l3.6 3.6L15 11.8M20 15.8H5.4M9 12.2l-3.6 3.6L9 19.4'/>"),
    "flag": (0, "<path d='M5.6 21V4M5.6 4.6h11.6l-2.4 4 2.4 4H5.6'/>"),
    "logout": (10, "<path d='M14 4.2h4.4a1.6 1.6 0 0 1 1.6 1.6v12.4a1.6 1.6 0 0 1-1.6 1.6H14M10 8l-4 4 4 4M6 12h10'/>"),
    "more": (215, f"<circle cx='5.6' cy='12' r='1.5' {_DOT}/><circle cx='12' cy='12' r='1.5' {_DOT}/><circle cx='18.4' cy='12' r='1.5' {_DOT}/>"),
    "check": (150, "<path d='m5 12.6 4.4 4.4L19 7.4'/>"),
    "x": (215, "<path d='M6.4 6.4l11.2 11.2M17.6 6.4 6.4 17.6'/>"),
    "chat": (232, "<path d='M4.2 6.2a2 2 0 0 1 2-2h11.6a2 2 0 0 1 2 2v8.6a2 2 0 0 1-2 2H11l-4.4 3.6v-3.6H6.2a2 2 0 0 1-2-2Z'/><path d='M8.4 9.4h7.2M8.4 12.4h4.6'/>"),
    "users": (200, "<circle cx='9' cy='8.4' r='3.4'/><path d='M2.8 19.6c.6-3.4 3.2-5.4 6.2-5.4s5.6 2 6.2 5.4M15.6 5.2a3.3 3.3 0 0 1 0 6.4M17.6 14.6c1.8.6 3.2 2.4 3.6 5'/>"),
    "user": (215, "<circle cx='12' cy='8.2' r='3.8'/><path d='M4.6 20c.8-4 3.8-6.2 7.4-6.2s6.6 2.2 7.4 6.2'/>"),
    "mail": (212, "<rect x='3' y='5' width='18' height='14' rx='2.4'/><path d='m3.6 7.4 8.4 6 8.4-6'/>"),
    "idcard": (200, "<rect x='2.8' y='5' width='18.4' height='14' rx='2.4'/><circle cx='8.4' cy='11' r='2.1'/><path d='M5.4 16c.5-1.5 1.6-2.2 3-2.2s2.5.7 3 2.2M14.4 9.8h3.8M14.4 13.2h3.8'/>"),
    "clock": (215, "<circle cx='12' cy='12' r='8.8'/><path d='M12 7v5.4l3.4 2'/>"),
    "live": (6, f"<circle cx='12' cy='12' r='2' {_DOT}/><path d='M8 8a5.7 5.7 0 0 0 0 8M16 8a5.7 5.7 0 0 1 0 8M5.2 5.2a9.6 9.6 0 0 0 0 13.6M18.8 5.2a9.6 9.6 0 0 1 0 13.6'/>"),
    "week": (160, "<rect x='3.4' y='5' width='17.2' height='15' rx='2.4'/><path d='M3.4 9.6h17.2M8 3v4M16 3v4'/>"),
    "eye": (215, "<path d='M2.6 12C4.8 7.8 8.2 5.6 12 5.6s7.2 2.2 9.4 6.4c-2.2 4.2-5.6 6.4-9.4 6.4S4.8 16.2 2.6 12Z'/><circle cx='12' cy='12' r='2.8'/>"),
    "settings": (215, "<circle cx='12' cy='12' r='3'/><path d='M12 2.8v2.6M12 18.6v2.6M2.8 12h2.6M18.6 12h2.6M5.5 5.5l1.8 1.8M16.7 16.7l1.8 1.8M18.5 5.5l-1.8 1.8M7.3 16.7l-1.8 1.8'/>"),
    "lock": (38, "<rect x='5' y='10.4' width='14' height='10' rx='2.2'/><path d='M8.2 10.4V7.6a3.8 3.8 0 0 1 7.6 0v2.8'/>"),
    "block": (358, "<circle cx='12' cy='12' r='8.8'/><path d='M5.8 5.8l12.4 12.4'/>"),
    "info": (212, f"<circle cx='12' cy='12' r='8.8'/><path d='M12 11v5.4'/><circle cx='12' cy='7.9' r='1.15' {_DOT}/>"),
    "pin": (6, "<path d='M9 3.6h6l-.8 6 3.2 3.4H6.6l3.2-3.4ZM12 13v7.4'/>"),
    "send": (212, "<path d='M20.6 3.6 3.4 10.4l6.4 3 3 6.4ZM9.8 13.4l4.6-4.6'/>"),
}
# The small icon-only menus (common.icon_popover): which drawing each one shows, by the start of its key.
POPOVERS = {"gear-": "settings", "chat-": "more", "pm-": "more", "up-": "upload", "info-": "info"}

GREY = {"type", "camera", "copy", "qr", "reset", "more", "x", "terminal", "expand", "user", "clock", "eye", "settings"}

# Which buttons carry which icon, by the button's key ("name*" = every key starting with name).
BUTTONS = {
    "trash": ["del-start", "av-rm", "pk-rm-*"],
    "download": ["exp-go", "rc-dl", "dl-go", "dlr-go", "dl-again", "dlr-again"],
    "chart": ["dlr-csv"],
    "pen": ["lv-type-*", "lvs-type-*"],
    "refresh": ["exp-again", "pk-refresh", "mc-newcode-*"],
    "plus": ["pk-add", "mc-task-o-*"],
    "logout": ["signout", "cd-btn-sess-*"],
    "reset": ["set-reset"],
    "handover": ["mc-hand-o-*"],
    "flag": ["mc-end-*"],
    "expand": ["mc-full-*"],
    "book": ["mc-instr-o-*"],
    "key": ["pw-open"],
    "shield": ["tfa-open"],
    "check": ["tfa-saved"],
    "x": ["pw-close", "tfa-cancel", "tfa-close", "bg-close", "mc-hand-x-*", "mc-instr-x-*", "mc-task-x-*"],
    "image": ["bg-open"],
    "mail": ["del-resend", "del-send"],
    "settings": ["me-settings"],
    "user": ["me-profile"],
    "moon": ["dark-switch"],
}


def _svg(name: str) -> str:
    return ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='#000' stroke-width='2.05' "
            f"stroke-linecap='round' stroke-linejoin='round'>{GLYPHS[name][1]}</svg>")


def data_uri(name: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(_svg(name).encode()).decode()


def tile(name: str, size: int = 38, hue=None) -> str:
    """HTML for a glass tile with the icon. Colours come from CSS (so it follows light / dark mode)."""
    if name not in GLYPHS:
        name = "more"
    h = GLYPHS[name][0] if hue is None else hue
    sat = "12%" if name in GREY and hue is None else "78%"
    return (f"<span class='ns-ico ns-i-{name}' style='--h:{h};--s:{sat};--z:{size}px'><b><i></i></b></span>")


def glyph(name: str, size: str = "1.05em") -> str:
    """HTML for the bare symbol in the surrounding text colour (for a line of text)."""
    if name not in GLYPHS:
        name = "more"
    return f"<i class='ns-gl ns-i-{name}' style='width:{size};height:{size}'></i>"


def _sel(key: str, tail: str) -> str:
    return (f'[class*="st-key-{key[:-1]}"]' if key.endswith("*") else f".st-key-{key}") + tail


def css(dark: bool) -> str:
    """The masks, the glass tile, the bare glyph and the button icons. No blank lines (see look._compact)."""
    out = [":root{" + "".join(f"--ns-i-{n}:url({data_uri(n)});" for n in GLYPHS) + "}"]
    for n in GLYPHS:
        out.append(f".ns-i-{n}{{--m:var(--ns-i-{n})}}")
    out.append("""
.ns-ico{width:var(--z,38px);height:var(--z,38px);flex:none;display:inline-grid;place-items:center;vertical-align:middle;
  border-radius:calc(var(--z,38px)*.3);transition:transform .25s cubic-bezier(.3,1.6,.5,1)}
.ns-ico b{display:grid;place-items:center;width:62%;height:62%}
.ns-ico i{display:block;width:100%;height:100%;-webkit-mask:var(--m) center/contain no-repeat;mask:var(--m) center/contain no-repeat}
.ns-gl{display:inline-block;vertical-align:-.16em;background:currentColor;-webkit-mask:var(--m) center/contain no-repeat;
  mask:var(--m) center/contain no-repeat}
.ns-row:hover .ns-ico{transform:translateY(-1px) scale(1.06)}""")
    if dark:
        out.append("""
.ns-ico{background:linear-gradient(160deg,rgba(255,255,255,.17),rgba(255,255,255,.04));border:1px solid rgba(255,255,255,.2);
  box-shadow:inset 0 1px 1px rgba(255,255,255,.32),0 4px 12px rgba(0,0,0,.5)}
.ns-ico b{filter:drop-shadow(0 1.5px 1.5px rgba(0,0,0,.6))}
.ns-ico i{background:linear-gradient(160deg,hsl(var(--h) var(--s) 78%),hsl(var(--h) var(--s) 60%))}""")
    else:
        out.append("""
.ns-ico{background:linear-gradient(160deg,rgba(255,255,255,.9),rgba(255,255,255,.4));border:1px solid rgba(255,255,255,.95);
  box-shadow:inset 0 1.5px 1px #fff,inset 0 -2px 4px hsla(var(--h),40%,50%,.12),0 4px 10px hsla(var(--h),40%,30%,.18)}
.ns-ico b{filter:drop-shadow(0 1.5px 1.2px hsla(var(--h),70%,30%,.35))}
.ns-ico i{background:linear-gradient(160deg,hsl(var(--h) var(--s) 56%),hsl(var(--h) var(--s) 36%))}""")
    # icons on buttons: painted in the button's own text colour, before its label
    every = [_sel(k, "") for keys in BUTTONS.values() for k in keys]
    out.append(":is(" + ",".join(every) + ") :is(button,a) [data-testid=\"stMarkdownContainer\"] p::before{content:\"\";display:inline-block;"
               "width:1.05em;height:1.05em;margin-right:.42em;vertical-align:-.17em;background:currentColor;"
               "-webkit-mask:var(--m) center/contain no-repeat;mask:var(--m) center/contain no-repeat}")
    for name, keys in BUTTONS.items():
        out.append(":is(" + ",".join(_sel(k, "") for k in keys) + f"){{--m:var(--ns-i-{name})}}")
    # the icon-only menus next to a page title: the drawing replaces the old text symbol
    for pre, name in POPOVERS.items():
        q = f'.stApp [class*="st-key-ns-ico-{pre}"] [data-testid="stPopoverButton"] p'
        out.append(f"{q}{{font-size:0 !important}}\n{q}::before{{content:\"\";display:block;width:1.35rem;height:1.35rem;"
                   f"background:currentColor;-webkit-mask:var(--ns-i-{name}) center/contain no-repeat;"
                   f"mask:var(--ns-i-{name}) center/contain no-repeat}}")
    return "\n".join(part.strip() for part in out)

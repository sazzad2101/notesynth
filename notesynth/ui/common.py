"""
Shared pieces of the NoteSynth interface: the API helper, the look (design.toml + Settings), the sidebar
and small formatting helpers. Every page module imports from here.
"""
import html
import re
from datetime import datetime

import httpx
import streamlit as st

from notesynth import design as DS
from notesynth.config import API_URL
from notesynth.ui import look

CSS = """
<style>
.ns-week-title{font-size:1.28rem;font-weight:600;margin:.2rem 0 .6rem;line-height:1.3}
.ns-sec{font-weight:600;margin:1.1rem 0 .3rem;font-size:1.02rem}
.ns-pt{margin:.15rem 0 .35rem;line-height:1.6}
.ns-dis{background:rgba(250,204,21,.32);border-radius:3px;padding:0 2px}
.ns-one{text-decoration:underline dotted;text-underline-offset:3px}
.ns-cap{color:#888;font-size:.85rem}
.ns-chip{display:inline-block;font-size:.75rem;padding:1px 8px;border-radius:10px;
  background:rgba(250,204,21,.25);margin-left:6px}
[data-testid="InputInstructions"]{display:none !important}
.ns-bar{height:6px;background:var(--ns-line,#e3e3e3);border-radius:3px;margin:.35rem 0 .45rem;overflow:hidden}
.ns-bar>div{height:100%;background:var(--ns-accent,#2f6690);border-radius:3px}
.st-key-profile-card [data-testid="stExpander"]{margin-top:1rem}
.pn-head{display:flex;justify-content:space-between;align-items:baseline;gap:10px}.pn-head b{min-width:0;overflow-wrap:anywhere}
.pn-time{flex:none;font-variant-numeric:tabular-nums;white-space:nowrap}
.ns-who{font-size:.85rem;line-height:1.35;margin-top:.6rem;padding-top:.7rem;border-top:1px solid var(--ns-line,#e3e3e3)}
.ns-who{display:flex;align-items:center;gap:10px}.ns-who b{display:block;font-weight:600}.ns-who span{color:var(--ns-muted,#888);font-size:.8rem}
.ns-code{font-size:.78rem;font-weight:600;letter-spacing:.05em;color:var(--ns-muted,#888)}
.ns-tag{display:inline-block;font-size:.72rem;font-weight:600;padding:1px 9px;border-radius:20px;
  background:var(--ns-chip,#eef1f4);color:var(--ns-fg,#333);vertical-align:2px;margin-left:6px;white-space:nowrap}
.ns-tag.warn{background:rgba(250,204,21,.28)}
.ns-tag.live{background:rgba(229,72,77,.16);color:#c4282d}
.ns-tag.ok{background:rgba(27,175,122,.16);color:#127a55}
.ns-hidden{color:var(--ns-muted,#888);font-style:italic}
[class*="st-key-ns-hidden-"] button{padding:.15rem .5rem !important;min-height:0 !important}
.ns-crumb{font-size:.8rem;color:var(--ns-muted,#888)}
mark.ns-hl{background:rgba(250,204,21,.38);color:inherit;padding:0 1px;border-radius:2px}
.ns-hint{font-size:.88rem;margin-top:.2rem}
.ns-hint:before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--ns-accent,#2f6690);margin-right:8px;vertical-align:1px}
.ns-quote{border-left:3px solid var(--ns-line,#ddd);padding-left:10px;margin:.25rem 0;color:var(--ns-fg,#333)}
.ns-sep{border-top:1px solid var(--ns-line,#e3e3e3);margin:.5rem 0}
.ns-sep-foot{margin-top:2.2rem}
[class*="st-key-sb-nav"]{margin-top:.9rem}
[class*="st-key-sb-nav"] [data-testid="stVerticalBlock"],[class*="st-key-sb-foot"] [data-testid="stVerticalBlock"]{gap:.15rem}
/* the class page's four views look like the planned underline tabs */
.stApp .st-key-ns-navsync{position:absolute !important;width:0;height:0;overflow:hidden;margin:0;padding:0}
/* NoteGenie (22 Oct): chats under the sidebar row, the empty "new chat" screen, question / answer */
[data-testid="stSidebar"] .st-key-ng-side [data-testid="stVerticalBlock"]{gap:0}
[data-testid="stSidebar"] .st-key-ng-side button{min-height:32px;padding:.15rem .6rem .15rem 2.35rem !important}
[data-testid="stSidebar"] .st-key-ng-side button p{font-size:.92rem !important;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
  max-width:190px;text-align:left}
.stApp .st-key-ng-empty{margin-top:12vh}
.stApp .ng-hello{text-align:center;margin-bottom:1rem}
.stApp .ng-hello h2{margin:.2rem 0 .3rem;padding:0;font-size:2rem}
.stApp .ng-hello p{color:var(--ns-muted,#666);margin:0}
.stApp .ng-hello .ng-star{font-size:1.9rem;color:var(--ns-accent,#2f6690)}
.stApp .ng-class{text-align:center;color:var(--ns-muted,#666);margin:.2rem 0 .8rem}
.stApp .st-key-ng-ideas{margin-top:1rem}
.stApp .st-key-ng-ideas button{text-align:left;justify-content:flex-start;min-height:3rem;border-radius:12px !important}
.stApp .st-key-ng-ideas button p{text-align:left;font-size:.95rem !important}
.stApp .ng-head b{display:block;font-size:1.15rem}.stApp .ng-head span{color:var(--ns-muted,#666);font-size:.85rem}
.stApp .ng-q{display:flex;justify-content:flex-end;margin:1.4rem 0 .6rem}
.stApp .ng-q > div{max-width:78%;background:var(--ns-chip,#e9ecef);color:var(--ns-fg,#222);padding:.6rem .95rem;
  border-radius:18px 18px 4px 18px;white-space:pre-wrap;line-height:1.45}
.stApp .ng-a{display:flex;gap:.7rem;align-items:flex-start;margin:.2rem 0 .4rem}
.stApp .ng-a .ng-star{color:var(--ns-accent,#2f6690);font-size:1.15rem;line-height:1.6;flex:none}
.stApp .ng-a .ng-body{flex:1;min-width:0;line-height:1.6}
.stApp .ng-a .ng-body p{margin:0 0 .45rem}
.stApp .ng-a .ng-none{color:var(--ns-muted,#666);font-style:italic}
.stApp .ng-weeks{font-size:.82rem;color:var(--ns-muted,#666);margin-top:.15rem}
.stApp .ng-weeks .ns-tag{margin-left:2px}
.stApp .ng-dis{border:1px solid var(--ns-line,#e3e3e3);border-left:3px solid #e0a800;border-radius:8px;padding:.55rem .75rem;margin:.5rem 0}
.stApp .ng-dis > div{margin:.2rem 0}
.stApp:has([data-testid="stChatInput"]) .st-key-ns-bug{bottom:96px}
.stApp [class*="st-key-ns-ico"] [data-testid="stPopoverButton"]{background:transparent !important;border:0 !important;box-shadow:none !important;
  padding:0 .3rem !important;min-height:34px;width:auto;color:var(--ns-muted,#666) !important}
.stApp [class*="st-key-ns-ico"] [data-testid="stPopoverButton"]:hover{color:var(--ns-fg,#222) !important;background:transparent !important}
.stApp [class*="st-key-ns-ico"] [data-testid="stPopoverButton"] div[aria-hidden="true"]{display:none !important}
.stApp [class*="st-key-ns-ico"] [data-testid="stPopoverButton"] p{font-size:1.3rem !important;line-height:1 !important;color:inherit !important}
.stApp [class*="st-key-ns-ico"]{align-items:flex-end;width:auto !important;flex:0 0 auto !important}
.stApp [class*="st-key-ns-icons"]{gap:.15rem !important}
.stApp [class*="st-key-ns-icons"] > div{width:auto !important;flex:0 0 auto !important}
.stApp .st-key-ns-me{position:fixed !important;right:22px;top:14px;z-index:999991;width:auto !important}
.stApp .st-key-ns-me [data-testid="stPopoverButton"]{width:40px;height:40px;min-height:40px;padding:0 !important;border-radius:50% !important;
  border:0 !important;box-shadow:0 0 0 1px var(--ns-line,#e0e0e0) !important;background-size:cover !important;background-position:center !important}
.stApp .st-key-ns-me [data-testid="stPopoverButton"] *{opacity:0}
.stApp .st-key-ns-me [data-testid="stPopoverButton"]:hover{box-shadow:0 0 0 2px var(--ns-accent,#2f6690) !important}
[data-testid="stPopoverBody"]:has(.st-key-ns-me-menu){min-width:290px}
[data-testid="stDialog"] [role="dialog"]{max-height:calc(100dvh - 5rem);overflow-y:auto;overscroll-behavior:contain}
.st-key-ns-me-menu [data-testid="stVerticalBlock"]{gap:.1rem}
.st-key-ns-me-menu .ns-me-who{border-top:0;margin:0 0 .5rem;padding:0 0 .7rem;border-bottom:1px solid var(--ns-line,#e3e3e3)}
.st-key-ns-me-menu .ns-me-who span{display:block}
[data-testid="stPopoverBody"] .st-key-ns-me-menu [data-testid="stBaseButton-secondary"]{background:transparent !important;border:0 !important;
  box-shadow:none !important;justify-content:flex-start !important;padding-left:.5rem !important;color:var(--ns-fg,#222) !important}
[data-testid="stPopoverBody"] .st-key-ns-me-menu [data-testid="stBaseButton-secondary"] > div{justify-content:flex-start;width:100%}
[data-testid="stPopoverBody"] .st-key-ns-me-menu [data-testid="stBaseButton-secondary"]:hover{background:var(--ns-chip,#eef1f4) !important;
  color:var(--ns-fg,#222) !important}
.stApp .st-key-ns-me [data-testid="stPopoverButton"]:focus:not(:hover){box-shadow:0 0 0 1px var(--ns-line,#e0e0e0) !important}
.stApp .st-key-ns-bug{position:fixed !important;right:20px;bottom:20px;z-index:999990;width:auto !important}
.stApp .st-key-ns-help{position:fixed !important;right:20px;bottom:66px;z-index:999990;width:auto !important}
.stApp:has([data-testid="stChatInput"]) .st-key-ns-help{bottom:142px}
.stApp :is(.st-key-ns-bug,.st-key-ns-help) [data-testid="stPopoverButton"]{width:40px;height:40px;min-height:40px;padding:0 !important;
  background:transparent !important;border:0 !important;box-shadow:none !important;display:flex;align-items:center;justify-content:center}
.stApp :is(.st-key-ns-bug,.st-key-ns-help) [data-testid="stPopoverButton"] *{margin:0 !important;padding:0 !important;gap:0 !important;line-height:1 !important}
.stApp :is(.st-key-ns-bug,.st-key-ns-help) [data-testid="stPopoverButton"] > div{display:flex;align-items:center;justify-content:center;width:100%}
.stApp :is(.st-key-ns-bug,.st-key-ns-help) [data-testid="stPopoverButton"] span[role="img"]{font-size:1.75rem;display:block !important;color:var(--ns-muted,#666)}
.stApp :is(.st-key-ns-bug,.st-key-ns-help) [data-testid="stPopoverButton"]:hover span[role="img"]{color:var(--ns-fg,#222)}
.stApp :is(.st-key-ns-bug,.st-key-ns-help) [data-testid="stPopoverButton"] div[aria-hidden="true"]{display:none !important}
[data-testid="stPopoverBody"]:has(.st-key-ns-helptext){max-width:440px}
.stApp [class*="st-key-ns-viewtabs"] [data-testid="stButtonGroup"]{border-bottom:1px solid var(--ns-line,#e3e3e3);width:100%}
.stApp [class*="st-key-ns-viewtabs"] [data-testid="stButtonGroup"] button{background:transparent !important;border:none !important;
  border-bottom:2px solid transparent !important;border-radius:0 !important;box-shadow:none !important;padding:.35rem .1rem !important;
  margin:0 1.3rem -1px 0 !important;color:var(--ns-muted,#777) !important}
.stApp [class*="st-key-ns-viewtabs"] [data-testid="stButtonGroup"] button[data-selected="true"],
.stApp [class*="st-key-ns-viewtabs"] [data-testid="stButtonGroup"] button[aria-checked="true"]{background:transparent !important;border-bottom-color:var(--ns-accent,#2f6690) !important;
  color:var(--ns-fg,#222) !important;font-weight:600}
/* Dark mode row: same layout as the other sidebar rows, with a switch drawn on the right */
[class*="st-key-darkbtn"] button{position:relative}
[class*="st-key-darkbtn"] button::after{content:"";position:absolute;right:12px;top:50%;margin-top:-9px;width:32px;height:18px;
  border-radius:9px;background:var(--ns-line,#d0d0d0);transition:background .15s}
[class*="st-key-darkbtn"] button::before{content:"";position:absolute;right:28px;top:50%;margin-top:-7px;width:14px;height:14px;
  border-radius:50%;background:#fff;z-index:1;transition:right .15s;box-shadow:0 1px 2px rgba(0,0,0,.35)}
[class*="st-key-darkbtn-on"] button::after{background:var(--ns-accent,#2f6690)}
[class*="st-key-darkbtn-on"] button::before{right:14px}
.ns-av{border-radius:50%;object-fit:cover;flex:none;display:inline-block}
.ns-av-i{display:inline-flex;align-items:center;justify-content:center;background:#3a3f47;color:#eef0f2 !important;font-weight:600;letter-spacing:.02em}
.ns-devlink{font-size:.85rem;background:rgba(250,204,21,.16);border:1px dashed rgba(180,140,0,.45);border-radius:8px;padding:.55rem .8rem;margin:.5rem 0}
[class*="st-key-forgot-row"]{align-items:flex-end}
[class*="st-key-forgot-row"] button{padding:0 !important;min-height:0 !important}
.ns-big{font-family:'IBM Plex Mono',ui-monospace,Menlo,monospace;font-size:5.5rem;font-weight:600;
  letter-spacing:.08em;text-align:center;padding:2rem 0}
</style>
"""


def _client_ip():
    """Where the person is (sign-in limits, and the "where this came from" part of account emails). Through
    Cloudflare, Cloudflare says. Behind a web server on the same machine (nginx on the real server), its
    X-Real-IP / X-Forwarded-For says - trusted only when the connection itself comes from this machine.
    Otherwise Streamlit sees the visitor directly."""
    try:
        h = st.context.headers
        peer = getattr(st.context, "ip_address", None) or ""
        if h.get("Cf-Connecting-Ip"):
            return h["Cf-Connecting-Ip"]
        if peer in ("127.0.0.1", "::1", "") and (h.get("X-Real-Ip") or h.get("X-Forwarded-For")):
            return (h.get("X-Real-Ip") or h.get("X-Forwarded-For").split(",")[0]).strip()
        return peer
    except Exception:
        return ""


def _client_ua():
    try:
        return (st.context.headers.get("User-Agent") or "")[:500]
    except Exception:
        return ""


DEVICE_COOKIE = "ns_device"     # 10 Nov: a random id for this browser, so a sign-in from a new device can be told


def device_id() -> str:
    """This browser's device id (made once and kept in a cookie for 400 days). Not a sign-in - only used to tell
    whether the account was used on this device before ("New sign-in" email)."""
    if not st.session_state.get("_device_id"):
        have = ""
        try:
            have = st.context.cookies.get(DEVICE_COOKIE) or ""
        except Exception:
            pass
        if re.fullmatch(r"[0-9a-f]{32}", have or ""):
            st.session_state["_device_id"] = have
        else:
            import secrets
            st.session_state["_device_id"] = secrets.token_hex(16)
            st.session_state["_device_cookie_set"] = True
    return st.session_state["_device_id"]


def _client_tz() -> str:
    try:
        return (st.context.timezone or "")[:64]
    except Exception:
        return ""


def client_headers() -> dict:
    """Who is using NoteSynth, passed on to the API: IP, browser, the device's time zone, its device id."""
    headers = {}
    ip = _client_ip()
    if ip:
        headers["X-NS-Client-IP"] = ip
    ua = _client_ua()
    if ua:
        headers["X-NS-Client-UA"] = ua
    tz = _client_tz()
    if tz:
        headers["X-NS-Client-TZ"] = tz
    headers["X-NS-Device"] = device_id()
    return headers


def api(method, path, timeout=30, raw=False, **kw):
    headers = {"Authorization": f"Bearer {st.session_state.token}"} if st.session_state.get("token") else {}
    headers.update(client_headers())
    try:
        r = httpx.request(method, API_URL + path, headers=headers, timeout=timeout, **kw)
    except httpx.HTTPError:
        st.error("Can't reach the NoteSynth server. Is it running? (START-NOTESYNTH starts it.)")
        st.stop()
    if r.status_code == 401 or (r.status_code == 403 and "sign in again" in r.text.lower()):
        keep = st.session_state.get("_device_id")
        st.session_state.clear()                      # signed out (maybe from another device, 10 Nov)
        if keep:
            st.session_state["_device_id"] = keep
        st.session_state["flash"] = ("info", "You've been signed out on this device - your sign-in ended, or it was "
                                     "signed out from another device. Please sign in again.")
        st.session_state["_cookie_set"] = ""          # the saved sign-in is no longer valid
        st.rerun()
    if r.status_code >= 400:
        try:
            msg = r.json().get("detail", r.text)
        except ValueError:
            msg = r.text
        raise RuntimeError(msg if isinstance(msg, str) else str(msg))
    if raw == "response":                 # 11 Nov (downloads): the whole response, for its file name
        return r
    return r.content if raw else r.json()


def call(method, path, ok=None, **kw):
    """API call that shows a friendly error instead of a traceback."""
    try:
        res = api(method, path, **kw)
        if ok:
            st.toast(ok)
        return res
    except RuntimeError as e:
        st.error(str(e))
        return None


def date(iso):
    if not iso:
        return ""
    return datetime.fromisoformat(iso).strftime("%-d %B")


def stamp(iso):
    """Date and time as numbers in the viewer's own time zone: 02/11/26 13:56 (2 Nov)."""
    if not iso:
        return ""
    from datetime import timezone
    from zoneinfo import ZoneInfo
    t = datetime.fromisoformat(iso)
    if t.tzinfo is None:                      # stored in UTC
        t = t.replace(tzinfo=timezone.utc)
    try:
        t = t.astimezone(ZoneInfo(st.context.timezone or "UTC"))
    except Exception:
        pass
    return t.strftime("%d/%m/%y %H:%M")


def mode():
    """NoteSynth's own light/dark (sidebar switch, saved per user). Pure black when dark."""
    return "dark" if (new_design() and DS.valid_prefs(my_prefs())["dark"]) else "light"


def my_prefs():
    if not st.session_state.get("token"):
        return dict(DS.DEFAULTS)
    if "prefs" not in st.session_state:
        st.session_state.prefs = call("GET", "/me/prefs") or dict(DS.DEFAULTS)
    return st.session_state.prefs


def apply_look():
    """The design's own CSS (colours, glass, fonts) plus the layout pieces every design shares (rows, icon tiles)."""
    css = look.app_css(my_prefs())
    st.markdown(f"<style>{look.first_imports(look.structure_css(mode() == 'dark') + chr(10) + css)}</style>",
                unsafe_allow_html=True)


def new_design():
    """NoteSynth paints its own look (liquid glass, or the flat Graphite design) - not the original Streamlit one."""
    return DS.styled()


# ------------------------------------------------------------------ cards, lists and rows (10 Nov: fewer cards)
def card(key=None, parent=None, **kw):
    """A box with a border - for things that really are one separate item (a question, a note, a figure).
    Under liquid glass it is a pane of glass. (The hidden mark is how the CSS finds it.)"""
    c = (parent or st).container(border=True, key=key, **kw)
    c.markdown("<span class='ns-cardmark'></span>", unsafe_allow_html=True)
    return c


def group(key):
    """One list of rows (like a phone's Settings): a single pane holding several row(...)s."""
    return st.container(key=f"nslist-{key}")


def row_html(icon, title, caption="", tag="", sub=False):
    from notesynth.ui import icons
    cap = f"<span>{caption}</span>" if caption else ""
    return (f"<div class='ns-row{' ns-row-sub' if sub else ''}'>{icons.tile(icon) if icon else ''}"
            f"<div class='ns-row-t'><b>{title}{tag}</b>{cap}</div></div>")


def row(key, icon, title, caption="", tag="", ratio=(3, 1.4), sub=False):
    """A row: icon tile, title and a caption on the left; returns (row, right) - put the row's ONE control in `right`
    (a button, a switch, a drop-down), and anything that opens underneath in `row`. title/caption are HTML: escape
    user text with esc(). sub=True: a row that belongs to the row above it (no icon, lined up with its text)."""
    box = st.container(key=f"nsrow-{key}")
    a, b = box.columns(list(ratio), vertical_alignment="center")
    a.markdown(row_html(icon, title, caption, tag, sub), unsafe_allow_html=True)
    return box, b


def bar(key, n):
    """n buttons side by side, each only as wide as its label (wraps on a phone)."""
    return st.container(key=f"nsbar-{key}").columns(n)


def page_style(cls):
    key = f"ps-{cls['id']}"
    if key not in st.session_state:
        r = call("GET", f"/classes/{cls['id']}/page-style")
        st.session_state[key] = r["style"] if r else DS.DEFAULT_PAGE_STYLE
    return st.session_state[key]


from contextlib import contextmanager


@contextmanager
def icon_popover(label, key, **kw):
    """A pop-up opened by a bare icon (no box around it), like the bug button (22 Oct)."""
    with st.container(key=f"ns-ico-{key}"):
        with st.popover(label, **kw) as p:
            yield p


def page_gear(cls, key):
    """⚙ under the ⓘ: this student's notebook page style for this class (Personal and Synthesised)."""
    if not new_design():
        return
    with icon_popover("⚙", f"gear-{key}-{cls['id']}", help="Notebook page style"):
        st.markdown("**Page style**")
        cur = page_style(cls)
        keys = list(DS.PAGE_STYLES)
        pick = st.radio("Page style", keys, index=keys.index(cur), format_func=lambda k: DS.PAGE_STYLES[k],
                        key=f"psr-{key}-{cls['id']}", label_visibility="collapsed")
        st.markdown(look.page_preview(pick), unsafe_allow_html=True)
        if pick != cur:
            if call("PUT", f"/classes/{cls['id']}/page-style", json={"style": pick}):
                st.session_state[f"ps-{cls['id']}"] = pick
                st.rerun()


def dark_switch():
    """Dark mode, as a sidebar row like the others: moon icon and label on the left, a switch on the right
    (interface v5). Saved per user. New design only."""
    if not new_design():
        return
    cur = DS.valid_prefs(my_prefs())["dark"]
    with st.container(key="darkbtn-on" if cur else "darkbtn-off"):
        if st.button("Dark mode", use_container_width=True, key="dark-switch"):
            r = call("PUT", "/me/prefs", json={"dark": not cur})
            if r:
                st.session_state.prefs = r
                st.rerun()


# ------------------------------------------------------------------ staying signed in across a browser refresh
COOKIE = "ns_session"
COOKIE_DAYS = 7          # the same as the sign-in token's lifetime (services/auth.TOKEN_DAYS)


def remember(token):
    """Ask the next run to store the sign-in token in a browser cookie (a refresh then keeps you signed in)."""
    st.session_state["_cookie_set"] = token


def sign_out():
    if st.session_state.get("token"):             # 10 Nov: end this device's session on the server too
        try:
            httpx.post(API_URL + "/auth/logout", headers={"Authorization": f"Bearer {st.session_state.token}",
                                                          **client_headers()}, timeout=10)
        except httpx.HTTPError:
            pass
    keep = st.session_state.get("_device_id")
    st.session_state.clear()
    if keep:
        st.session_state["_device_id"] = keep
    st.query_params.clear()                       # the next person to sign in starts on their home page
    st.session_state["_signed_out"] = True        # don't sign back in from the cookie this session
    st.session_state["_cookie_set"] = ""          # and clear the cookie
    st.rerun()


def cookie_writer():
    """Writes (or clears) the cookie. Runs inside a tiny frame from the app's own address, so it can set it."""
    import streamlit.components.v1 as components
    if "_cookie_set" not in st.session_state:
        return
    tok = st.session_state.pop("_cookie_set")
    age = COOKIE_DAYS * 86400 if tok else 0
    # 5 Nov: "Secure" on the share link (https), so the browser never sends the sign-in over plain http
    c = f"{COOKIE}={tok}; path=/; max-age={age}; SameSite=Strict"
    # 10 Nov: at sign-in, this browser's device id is kept too (400 days) - written in the same little frame, so the
    # page gets no extra element (an extra one shifted the page and undid the greyed-out answer buttons)
    d = (f"{DEVICE_COOKIE}={device_id()}; path=/; max-age={400 * 86400}; SameSite=Lax"
         if tok and st.session_state.pop("_device_cookie_set", False) else "")
    js = f"document.cookie='{c}'+s;" + (f"document.cookie='{d}'+s;" if d else "")
    components.html(f"<script>var s=(location.protocol==='https:'||window.parent.location.protocol==='https:')?'; Secure':'';"
                    f"try{{var document_=window.parent.document;{js.replace('document.cookie', 'document_.cookie')}}}"
                    f"catch(e){{{js}}}</script>", height=0)


def restore_session():
    """On a fresh page load: sign in again from the cookie, if it holds a valid token."""
    if st.session_state.get("token") or st.session_state.get("_signed_out"):
        return
    tok = st.context.cookies.get(COOKIE) if hasattr(st.context, "cookies") else None
    if not tok:
        return
    try:
        r = httpx.get(API_URL + "/me", headers={"Authorization": f"Bearer {tok}", **client_headers()}, timeout=15)
    except httpx.HTTPError:
        return
    if r.status_code == 200:
        st.session_state.token, st.session_state.user = tok, r.json()
    else:
        st.session_state["_cookie_set"] = ""     # expired or revoked: forget it


def pl(n, word):
    return f"{n} {word if n == 1 else word + ('es' if word.endswith('s') else 's')}"


def esc(s):
    """Text someone typed, shown on a page: never HTML, and (5 Nov) never a Markdown link or picture either - so a
    name like "[Verify your account](https://...)" can't turn into a clickable link on someone else's screen."""
    return html.escape(str(s or "")).replace("[", "&#91;").replace("]", "&#93;")


def remember_units(cards):
    """4 Nov: which classes are organised by topic instead of week (from the class lists)."""
    st.session_state["_units"] = {c["id"]: c.get("unit", "week") for c in cards or []}


def uw(cls=None, plural=False, lower=False):
    """'Week' or 'Topic' for a class (a class dict, a class id, or None for the class open now)."""
    if isinstance(cls, dict):
        kind = cls.get("unit") or st.session_state.get("_units", {}).get(cls.get("id"), "week")
    else:
        cid = cls if cls is not None else (st.session_state.get("class_id") or st.session_state.get("dash_class")
                                           or st.session_state.get("q_class") or st.session_state.get("manage_class")
                                           or st.session_state.get("rep_class") or st.session_state.get("live_class"))
        kind = st.session_state.get("_units", {}).get(cid, "week")
    w = ("Topic" if kind == "topic" else "Week") + ("s" if plural else "")
    return w.lower() if lower else w


def unit_setting(cls):
    """Organised by Weeks or Topics (lecturer or class rep, 4 Nov). Only the labels change; no notes move."""
    cur = cls.get("unit", "week")
    a, b = st.columns([1.2, 3], vertical_alignment="center")
    a.markdown("**Organised by**")
    pick = b.radio("Organised by", ["week", "topic"], index=0 if cur == "week" else 1, horizontal=True,
                   key=f"unit-{cls['id']}", label_visibility="collapsed",
                   format_func={"week": "Weeks (Week 1, Week 2 …)", "topic": "Topics (a topic can run over several weeks)"}.get)
    if pick != cur:
        if call("POST", f"/classes/{cls['id']}/settings/unit", json={"unit": pick},
                ok="Organised by topics" if pick == "topic" else "Organised by weeks"):
            st.session_state.setdefault("_units", {})[cls["id"]] = pick
            st.rerun()


def week_label(n, title, cls=None):
    return f"{uw(cls)} {n}" + (f" · {title}" if title else "")


def go(page, **state):
    """Open a page from the sidebar or a button. Clears the sub-page state of the page we leave."""
    for k in ("class_id", "dash_class", "q_class", "manage_class", "rep_class", "creating", "pn_open", "live_class",
              "genie_chat", "sorter"):
        st.session_state.pop(k, None)
    st.session_state.page = page
    st.session_state.update(state)
    st.rerun()


# ------------------------------------------------------------------ the screen lives in the address (21 Oct)
# Each screen writes where it is into the page address (?p=class&c=3&v=synth&w=2). So a browser refresh
# reopens the same screen, and - because Streamlit adds a browser-history entry each time the address
# changes - the browser's Back and Forward buttons move between screens.
CLASS_KEY = {"class": "class_id", "dashboard": "dash_class", "questions": "q_class", "manage": "manage_class",
             "rep": "rep_class", "live": "live_class"}
_NAV = ("p", "c", "v", "w", "n", "g")
_SUB = ("class_id", "dash_class", "q_class", "manage_class", "rep_class", "creating", "pn_open", "live_class",
        "genie_chat")


def _url_now():
    return {k: st.query_params[k] for k in _NAV if k in st.query_params}


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _apply_url(url):
    """Open the screen an address names."""
    for k in _SUB:
        st.session_state.pop(k, None)
    page = url.get("p") or None
    st.session_state.page = page
    cid = _int(url.get("c"))
    if page in CLASS_KEY and cid:
        st.session_state[CLASS_KEY[page]] = cid
    if page == "class" and cid:
        from notesynth.ui.notebook import VIEWS
        st.session_state[f"seg-{cid}"] = url.get("v") if url.get("v") in VIEWS else "personal"
        set_week(cid, _int(url.get("w")) or 1)
    if page == "notes" and _int(url.get("n")):
        st.session_state.pn_open = _int(url["n"])
    if page == "genie" and url.get("g"):                     # NoteGenie: a chat (id) or the list of all chats
        st.session_state.genie_chat = "all" if url["g"] == "all" else _int(url["g"])


def set_week(cid, n):
    """Show week n of a class (the week labels on the Personal / Synthesised / Tasks views follow)."""
    st.session_state.week_n = n
    for k in [k for k in st.session_state if str(k).startswith(("pw-", "sw-", "tw-"))]:
        if str(k).endswith(f"-{cid}"):
            st.session_state[k] = f"{uw(cid)} {n}"    # a label on screen must be told to move, not just forgotten
        else:
            del st.session_state[k]


# ------------------------------------------------------------------ bug button (22 Oct)
PAGE_NAMES = {"classes": "My classes", "class": "My classes", "notes": "Personal notes", "search": "Search",
              "study": "Study aids", "genie": "NoteGenie", "live": "Live questions", "rep": "Manage classes", "settings": "Settings",
              "profile": "Profile & security", "dashboard": "Class dashboard", "questions": "Student questions",
              "manage": "Manage classes", "approvals": "Lecturer approvals", "universities": "Universities",
              "usage": "Usage", "bugs": "Bug reports", "downloads": "Download Centre"}


def here(name):
    """A page names the class (or note) it shows, for the bug button's "You're on ..." line."""
    st.session_state["_where_name"] = name


def where_label():
    page = st.session_state.get("page") or st.session_state.get("_home_page") or ""
    parts = [PAGE_NAMES.get(page, page.title())]
    if st.session_state.get("_where_name"):
        parts.append(st.session_state["_where_name"])
    if page == "class" and st.session_state.get("class_id"):
        from notesynth.ui.notebook import VIEWS
        cid = st.session_state.class_id
        v = st.session_state.get(f"seg-{cid}") or st.session_state.get(f"_last-seg-{cid}") or "personal"
        parts += [VIEWS.get(v, v), f"{uw(cid)} {st.session_state.get('week_n', 1)}"]
    return " › ".join(p for p in parts if p)


def bug_button():
    """The small bug icon at the bottom-right of every screen: says where you are, you type what went wrong,
    it goes to the system administrator (Admin > Bug reports)."""
    from urllib.parse import urlencode
    n = st.session_state.get("_bug_n", 0)
    with st.container(key="ns-bug"):
        with st.popover(":material/bug_report:"):
            st.markdown("**Report a bug**")
            where = where_label()
            st.markdown(f"<span class='ns-cap'>You're on</span><br><b>{esc(where)}</b>", unsafe_allow_html=True)
            text = st.text_area("What went wrong?", key=f"bug-text-{n}", height=110,
                                placeholder="What did you do, and what happened instead?")
            shot = st.file_uploader("Screenshot (optional)", type=["png", "jpg", "jpeg", "webp"], key=f"bug-shot-{n}")
            if st.button("Send", type="primary", key=f"bug-send-{n}", use_container_width=True):
                if not text.strip():
                    st.warning("Write what went wrong first.")
                else:
                    ua = st.context.headers.get("User-Agent", "") if hasattr(st.context, "headers") else ""
                    data = {"text": text, "page": "?" + urlencode(_url_for_state()), "where": where, "browser": ua}
                    files = {"file": (shot.name, shot.getvalue(), shot.type or "image/png")} if shot else None
                    if call("POST", "/bugs", ok="Thanks! Your report was sent.", data=data, files=files):
                        st.session_state["_bug_n"] = n + 1          # fresh, empty form next time
                        st.rerun()


# Two addresses are tracked: _nav_srv is the one the SERVER holds (st.query_params - it only changes when the
# app writes it, or on a fresh page load), _nav_url is the one the BROWSER shows (it also changes on Back).
def nav_from_url():
    """Start of a run: on a fresh page load (refresh, pasted link) open the screen the address names; when
    Back/Forward was pressed, open the screen the browser now shows."""
    st.session_state.pop("_where_name", None)            # the page sets it again (here()) as it draws
    url = _url_now()
    if url != st.session_state.get("_nav_srv"):
        st.session_state["_nav_srv"] = st.session_state["_nav_url"] = url
        _apply_url(url)
    from notesynth.ui.navsync import navsync
    from notesynth.ui.notepage import new_event
    with st.container(key="ns-navsync"):
        ev = new_event("navsync", navsync())
    if ev:
        from urllib.parse import parse_qs
        q = {k: v[-1] for k, v in parse_qs(ev.get("search", "").lstrip("?")).items() if k in _NAV}
        st.session_state["_nav_url"] = q
        _apply_url(q)


def _url_for_state():
    page = st.session_state.get("page")
    url = {}
    if page and page != st.session_state.get("_home_page"):     # the home screen is the bare address
        url["p"] = page
    cid = st.session_state.get(CLASS_KEY[page]) if page in CLASS_KEY else None
    if cid:
        url["c"] = str(cid)
    if page == "class" and cid:
        v = st.session_state.get(f"seg-{cid}") or st.session_state.get(f"_last-seg-{cid}")
        if v and v != "personal":
            url["v"] = v
        if st.session_state.get("week_n"):
            url["w"] = str(st.session_state.week_n)
    if page == "notes" and st.session_state.get("pn_open"):
        url["n"] = str(st.session_state.pn_open)
    if page == "genie" and st.session_state.get("genie_chat"):
        url["g"] = str(st.session_state.genie_chat)
    return url


def nav_to_url():
    """End of a run: put the screen that is open into the address (a new browser-history entry) if it changed."""
    url = _url_for_state()
    if url != st.session_state.get("_nav_url"):
        st.query_params.from_dict(url)
        st.session_state["_nav_srv"] = st.session_state["_nav_url"] = url


ALIAS = {"class": "classes"}     # pages reached from another page keep that page lit in the sidebar


def nav_button(label, page, icon=None, key=None):
    """Sidebar link; the open page is shown as the tinted (primary) row."""
    cur = st.session_state.get("page")
    active = ALIAS.get(cur, cur) == page and new_design()
    if st.button(label, icon=icon, use_container_width=True, key=key or f"nav-{page}",
                 type="primary" if active else "secondary"):
        go(page)


def sidebar(user, items, who):
    """The sidebar: NoteSynth and the role's pages. items: [(label, page, material icon)] - an item may also be a
    function, drawn in its place (NoteGenie's chat list). Dark mode, Settings, Profile & security, Sign out and
    who is signed in moved to the profile menu at the top-right on 22 Oct (profile_menu)."""
    if items:
        st.session_state["_home_page"] = items[0][1]
    if st.session_state.get("page") is None and items:
        st.session_state.page = items[0][1]
    with st.sidebar:
        if new_design():
            st.markdown("<div class='ns-brand'>NoteSynth</div>", unsafe_allow_html=True)
        else:
            st.markdown("**NoteSynth**")
        with st.container(key="sb-nav"):
            for it in items:
                if it is None:                                   # separator (e.g. before the rep's Manage classes)
                    st.markdown("<div class='ns-sep'></div>", unsafe_allow_html=True)
                elif callable(it):
                    it()
                else:
                    nav_button(*it)
    st.session_state["_who"] = who          # for the profile menu (top-right, profile_menu)
    return st.session_state.page


def avatar_bytes(user):
    """The user's profile picture (256 x 256 JPEG) or None. Kept in the session until it changes (avatar_v)."""
    if not user.get("has_avatar"):
        return None
    c = st.session_state.get("_avatar")
    if c and c[0] == user["id"] and c[1] == user.get("avatar_v"):
        return c[2]
    try:
        data = api("GET", "/me/avatar", raw=True)
    except RuntimeError:
        data = None
    st.session_state._avatar = (user["id"], user.get("avatar_v"), data)
    return data


# The plain person figure shown when someone has no profile picture (22 Oct: like Google / YouTube).
PERSON_SVG = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 40 40'><circle cx='20' cy='20' r='20' fill='#bfc4cb'/>"
              "<circle cx='20' cy='15.5' r='7' fill='#ffffff'/><path d='M6.6 33.6C8.9 27.4 14.1 24 20 24s11.1 3.4 13.4 9.6"
              "A19.9 19.9 0 0 1 20 40 19.9 19.9 0 0 1 6.6 33.6z' fill='#ffffff'/></svg>")


def avatar_uri(user):
    """data: address of the user's picture, or of the person figure."""
    import base64
    from urllib.parse import quote
    data = avatar_bytes(user)
    if data:
        return "data:image/jpeg;base64," + base64.b64encode(data).decode()
    return "data:image/svg+xml;utf8," + quote(PERSON_SVG)


def avatar_html(user, size=40):
    """A round picture, or the plain person figure when there's no picture."""
    cls = "ns-av" if avatar_bytes(user) else "ns-av ns-av-i"
    return f"<img class='{cls}' src=\"{avatar_uri(user)}\" style='width:{size}px;height:{size}px' alt=''>"


def _default_who(user):
    """The role line before the sidebar has said it (the menu is drawn before the page)."""
    inst = user.get("institution") or ""
    if user["role"] == "admin":
        return "System administrator · all universities"
    if user["role"] == "lecturer":
        return f"Lecturer · {inst}" if user.get("lecturer_status") == "approved" else "Lecturer · waiting for approval"
    return inst


def profile_menu(user):
    """Top-right: the user's picture (or the person figure). Clicking it opens who is signed in, Dark mode,
    Settings, Profile & security and Sign out - like Google or YouTube (22 Oct; these used to fill the sidebar)."""
    who = st.session_state.get("_who") or _default_who(user)
    st.markdown(f"<style>.stApp .st-key-ns-me [data-testid='stPopoverButton']{{background-image:url(\"{avatar_uri(user)}\") "
                f"!important}}</style>", unsafe_allow_html=True)
    with st.container(key="ns-me"):
        with st.popover(":material/person:"):
            with st.container(key="ns-me-menu"):
                st.markdown(f"<div class='ns-who ns-me-who'>{avatar_html(user, 44)}<div><b>{esc(user['name'])}</b>"
                            f"<span>{esc(who)}</span><span>{esc(user.get('email', ''))}</span></div></div>",
                            unsafe_allow_html=True)
                dark_switch()
                if st.button("Settings", use_container_width=True, key="me-settings"):
                    go("settings")
                if st.button("Profile & security", use_container_width=True, key="me-profile"):
                    go("profile")
                if st.button("Sign out", key="signout", use_container_width=True):
                    sign_out()


# ------------------------------------------------------------------ lecturer requests: the staff ID photo (2 Nov)
def staff_id_view(r):
    """For whoever decides a lecturer request: 'Staff ID' button that shows the photo (fetched only when asked)."""
    k = f"sid-show-{r['id']}"
    if not r.get("has_staff_id"):
        st.markdown("<span class='ns-tag warn'>No staff ID photo</span> <span class='ns-cap'>(requested before "
                    "it was required)</span>", unsafe_allow_html=True)
        return
    shown = st.session_state.get(k)
    if st.button("Hide staff ID" if shown else "View staff ID", icon=":material/badge:", key=k + "-btn"):
        st.session_state[k] = not shown; st.rerun()
    if shown:
        try:
            st.image(api("GET", f"/lecturer-requests/{r['id']}/staff-id", raw=True), width=420)
        except RuntimeError as e:
            st.caption(str(e))


# ------------------------------------------------------------------ hidden (maybe inappropriate) questions
def _forget_reveal():
    st.session_state.pop("_reveal_ask", None)


@st.dialog("Show this question?", on_dismiss=_forget_reveal)
def _confirm_reveal(key):
    st.markdown("This question **may contain inappropriate words**. It was hidden automatically. Do you want to see it?")
    a, b = st.columns(2)
    if a.button("Show it", type="primary", use_container_width=True, key=f"rv-yes-{key}"):
        st.session_state.setdefault("_revealed", set()).add(key)
        _forget_reveal()
        st.rerun()
    if b.button("Cancel", use_container_width=True, key=f"rv-no-{key}"):
        _forget_reveal()
        st.rerun()


def guarded_text(text, flagged, key, render=None, own=False):
    """Show a question, or - if it may be inappropriate - a hidden line with an eye icon. The eye asks for
    confirmation first; once confirmed, this viewer sees it for the rest of the session. The asker (own=True)
    always sees their own words, with a note that others see it hidden. render(text) draws the text."""
    render = render or (lambda t: st.markdown(esc(t)))
    revealed = st.session_state.setdefault("_revealed", set())
    if not flagged or own:
        render(text)
        if flagged and own:
            st.caption(":material/visibility_off: Others see this hidden: it may contain inappropriate words.")
        return
    if key in revealed:                          # shown after the warning: the eye-off icon hides it again (21 Oct)
        with st.container(key=f"ns-shown-{key}"):
            a, b = st.columns([10, 1.2], vertical_alignment="center")
            with a:
                render(text)
            if b.button(":material/visibility_off:", key=f"rh-{key}", help="Hide this question again"):
                revealed.discard(key)
                st.rerun()
        return
    with st.container(key=f"ns-hidden-{key}"):
        a, b = st.columns([10, 1.2], vertical_alignment="center")
        a.caption(":material/visibility_off: *Hidden · may contain inappropriate words*")
        if b.button(":material/visibility:", key=f"rv-{key}", help="Show this question"):
            st.session_state["_reveal_ask"] = key
    if st.session_state.get("_reveal_ask") == key:
        _confirm_reveal(key)


def view_tabs(options, key):
    """Tabs that stay on the chosen tab after the page refreshes. (Streamlit's own tabs jump back to the first
    tab whenever a label changes - e.g. "Waiting (2)" becoming "Waiting (1)" after an approval.)
    options: {key: label}. Looks like the planned underline tabs (see .st-key-ns-viewtabs in CSS)."""
    keys = list(options)
    with st.container(key=f"ns-viewtabs-{key}"):
        preset = f"vt-{key}" in st.session_state          # chosen in code (e.g. "Create account" on the home page)
        sel = st.segmented_control(key, keys, format_func=lambda k: options[k], key=f"vt-{key}",
                                   default=None if preset else keys[0], label_visibility="collapsed",
                                   on_change=_keep_tab, args=(f"vt-{key}",))
    sel = sel if sel in keys else keys[0]
    st.session_state[f"_last-vt-{key}"] = sel
    return sel


def _keep_tab(k):
    """Clicking the open tab again would un-select it (segmented control); keep it open instead."""
    if st.session_state.get(k) is None:
        st.session_state[k] = st.session_state.get(f"_last-{k}")


def metric_row(items):
    """[(label, value)] as the big-number row used on cards and dashboards."""
    cols = st.columns(len(items))
    for col, (label, value) in zip(cols, items):
        col.metric(label, value)


def confirm_delete(key, on_yes, label="Delete", question="Delete this question?", help=None, icon=None,
                   fragment=False, wide=False, yes="Yes, delete", kind="secondary", disabled=False):
    """A delete button that asks once ("Delete this question?" Yes, delete / Cancel) before doing it (22 Oct).
    The two answers are stacked, so it also fits in a narrow column."""
    rerun = (lambda: st.rerun(scope="fragment")) if fragment else st.rerun
    if st.session_state.get(f"cd-{key}"):
        st.markdown(f"<span class='ns-cap'>{esc(question)}</span>", unsafe_allow_html=True)
        if st.button(yes, key=f"cd-yes-{key}", type="primary", use_container_width=wide):
            st.session_state.pop(f"cd-{key}", None)
            on_yes()
            rerun()
        if st.button("Cancel", key=f"cd-no-{key}", use_container_width=wide):
            st.session_state.pop(f"cd-{key}", None)
            rerun()
        return
    if st.button(label, key=f"cd-btn-{key}", help=help, icon=icon, use_container_width=wide, type=kind,
                 disabled=disabled):
        st.session_state[f"cd-{key}"] = True
        rerun()


def approve_lecturer_button(r, key):
    """3 Nov: the Approve button of a lecturer request. It doesn't approve yet - it opens the question shown by
    approve_lecturer_confirm. Not the highlighted button when the request has no staff ID photo."""
    if st.button("Approve", key=f"apl-{key}", type="primary" if r.get("has_staff_id") else "secondary",
                 use_container_width=True):
        st.session_state[f"apl-ask-{key}"] = True
        st.rerun()


def approve_lecturer_confirm(r, key) -> bool:
    """While asking: 'Approve <name> as a lecturer? ...' with Yes, approve / Cancel, full width. True while asking."""
    if not st.session_state.get(f"apl-ask-{key}"):
        return False
    st.markdown(f"**Approve {esc(r['name'])} as a lecturer?** They'll be able to create classes, see class dashboards "
                "and student questions, and approve other lecturers at their university.", unsafe_allow_html=True)
    if not r.get("has_staff_id"):
        st.caption("There's no staff ID photo with this request.")
    a, b, _ = st.columns([1.2, 1, 3])
    if a.button("Yes, approve", type="primary", key=f"apl-yes-{key}", use_container_width=True):
        st.session_state.pop(f"apl-ask-{key}", None)
        call("POST", f"/lecturer-requests/{r['id']}", json={"approve": True}, ok="Approved")
        st.rerun()
    if b.button("Cancel", key=f"apl-no-{key}", use_container_width=True):
        st.session_state.pop(f"apl-ask-{key}", None)
        st.rerun()
    return True


def selected_ids(prefix):
    """Ids of the questions ticked with checkboxes keyed f"{prefix}{id}"."""
    return [int(k[len(prefix):]) for k, v in st.session_state.items()
            if isinstance(k, str) and k.startswith(prefix) and v and k[len(prefix):].isdigit()]


def clear_selection(prefix):
    for k in [k for k in st.session_state if isinstance(k, str) and k.startswith(prefix)]:
        del st.session_state[k]


def delete_toolbar(prefix, key, path, total, fragment=False):
    """Lecturer: "Delete selected (n)" and "Delete all" (with a confirmation) above a list of questions."""
    sel = selected_ids(prefix)
    a, b, _ = st.columns([1.4, 1.2, 2.4], vertical_alignment="center")
    with a:                                    # 3 Nov: asks first, like Delete all
        def _sel():
            if call("POST", path, json={"ids": sel}, ok=f"Deleted {pl(len(sel), 'question')}"):
                clear_selection(prefix)
        confirm_delete(f"{key}-sel", _sel, label=f"Delete selected ({len(sel)})", wide=True, fragment=fragment,
                       icon=":material/delete:", disabled=not sel,
                       question=f"Delete {pl(len(sel), 'question')} for good?")
    with b:
        def _all():
            if call("POST", path, json={"all": True}, ok="All questions deleted"):
                clear_selection(prefix)
        confirm_delete(f"{key}-all", _all, label="Delete all", wide=True, fragment=fragment,
                       question=f"Delete all {pl(total, 'question')}? This can't be undone.")


def find_box(key, placeholder="Search these questions"):
    """A small search box above a list; returns the words typed (lower case)."""
    q = st.text_input("Search", key=key, placeholder=placeholder, label_visibility="collapsed",
                      icon=":material/search:")
    return [t for t in re.findall(r"[\w'-]+", (q or "").lower()) if len(t) >= 2]


def found(terms, *texts):
    """True when every word appears somewhere in the texts (word starts, case ignored)."""
    low = " ".join(t or "" for t in texts).lower()
    return all(re.search(r"(?<!\w)" + re.escape(t), low) for t in terms)


def highlight(text, terms):
    out = esc(text)
    for t in sorted(set(terms), key=len, reverse=True):
        out = re.sub(r"(?i)(?<![\w>])(" + re.escape(esc(t)) + r"[\w'-]*)", r"<mark class='ns-hl'>\1</mark>", out)
    return out

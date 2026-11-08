"""Shared helpers for the end-to-end click-through (Playwright against the dev servers)."""
import asyncio, base64, io, json, os, re, sys, time
import httpx
from playwright.async_api import async_playwright

SP = "/tmp/claude-0/-home-claude/404025e6-42e9-5b04-9ac8-8e77f4b90374/scratchpad"
OUT = SP + "/E2E"
os.makedirs(OUT, exist_ok=True)
UI, API = "http://localhost:8501", "http://localhost:8000"
PW = "notesynth123"
F = SP + "/fonts"


def b64(p): return base64.b64encode(open(p, "rb").read()).decode()


_faces = [("Cormorant Garamond", w, f"{F}/cormorant/files/cormorant-garamond-latin-{w}-normal.woff2") for w in (500, 600, 700)]
_faces += [("Atkinson Hyperlegible", w, f"{F}/atkinson-hyperlegible/files/atkinson-hyperlegible-latin-{w}-normal.woff2") for w in (400, 700)]
CSS = "".join(f"@font-face{{font-family:'{n}';font-weight:{w};src:url(data:font/woff2;base64,{b64(p)}) format('woff2')}}"
              for n, w, p in _faces if os.path.exists(p))


async def _fonts(r): await r.fulfill(status=200, content_type="text/css", body=CSS)


class Results:
    def __init__(self, path):
        self.path = path
        self.rows = json.load(open(path)) if os.path.exists(path) else []

    def add(self, area, name, ok, detail=""):
        self.rows.append({"area": area, "name": name, "ok": bool(ok), "detail": str(detail)[:300]})
        print(("PASS " if ok else "FAIL ") + f"[{area}] {name}" + (f" -- {detail}" if detail and not ok else ""), flush=True)
        json.dump(self.rows, open(self.path, "w"), indent=1)
        return ok


R = Results(OUT + "/results.json")


def api(method, path, token=None, **kw):
    h = {"Authorization": f"Bearer {token}"} if token else {}
    return httpx.request(method, API + path, headers=h, timeout=60, **kw)


def token(email, pw=PW):
    r = api("POST", "/auth/login", json={"email": email, "password": pw})
    return r.json().get("token")


async def browser(p):
    return await p.chromium.launch()


async def page(b, w=1280, h=1000):
    ctx = await b.new_context(viewport={"width": w, "height": h})
    await ctx.route("https://fonts.googleapis.com/**", _fonts)
    pg = await ctx.new_page()
    pg._errors = []
    pg.on("pageerror", lambda e: pg._errors.append(str(e)))
    return pg


async def _busy(pg):
    return await pg.evaluate("""() => !!document.querySelector('[data-testid="stStatusWidget"]') ||
                                     document.querySelectorAll('[data-stale="true"]').length > 0""")


async def settle(pg, ms=700):
    """Wait for Streamlit to finish running the script and the page to stop changing."""
    await pg.wait_for_timeout(ms)
    last, same = None, 0
    for _ in range(80):
        cur = await pg.evaluate("() => (document.querySelector('[data-testid=stMain]')||document.body).innerText.length")
        if not await _busy(pg) and cur == last:
            same += 1
            if same >= 2:
                break
        else:
            same = 0
        last = cur
        await pg.wait_for_timeout(250)


async def no_exception(pg, area, where):
    n = await pg.locator('[data-testid="stException"]').count()
    if n:
        txt = await pg.locator('[data-testid="stException"]').first.inner_text()
        await shot(pg, f"EXC-{area}-{where}")
        return R.add(area, f"no app error on {where}", False, txt[:250])
    errs = [e for e in pg._errors if "ResizeObserver" not in e]
    if errs:
        return R.add(area, f"no browser error on {where}", False, errs[-1])
    return True


async def shot(pg, name):
    await pg.screenshot(path=f"{OUT}/{re.sub(r'[^A-Za-z0-9_.-]+', '_', name)}.png", full_page=True)


LANDING = 'iframe[title*="landing"]'


async def on_landing(pg):
    return await pg.locator(LANDING).count() > 0


async def landing_go(pg, label="Sign in"):
    """On the home page: press one of its buttons (Sign in / Create account / Request lecturer access)."""
    await pg.wait_for_selector(LANDING, timeout=30000)
    fr = pg.frame_locator(LANDING).first
    await fr.locator("button, a", has_text=label).first.click()
    await settle(pg, 1000)


async def signed_out(pg):
    return await on_landing(pg) or "Sign in" in await text(pg)


async def login(pg, email, pw=PW, expect_home=True):
    await pg.goto(UI)
    await pg.locator(LANDING).or_(pg.get_by_text("Sign in").first).first.wait_for(timeout=30000)
    await settle(pg)
    if await on_landing(pg):
        await landing_go(pg, "Sign in")
    await pg.get_by_label("University email").first.fill(email)
    await pg.get_by_label("Password").first.fill(pw)
    await pg.get_by_role("button", name="Sign in", exact=True).click()
    await settle(pg, 1500)


ME_MENU = ("Dark mode", "Settings", "Profile & security", "Sign out")


async def open_me(pg):
    """Open the profile menu (top-right picture) unless it is already open."""
    body = pg.locator('[data-testid="stPopoverBody"]').filter(has=pg.locator('[class*="st-key-ns-me-menu"]'))
    if not await body.count() or not await body.first.is_visible():
        bb = await pg.locator('[class*="st-key-ns-me"] [data-testid="stPopoverButton"]').first.bounding_box()
        await pg.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)      # like a person: click the picture
        await settle(pg, 500)
    menu = pg.locator('[data-testid="stPopoverBody"] [class*="st-key-ns-me-menu"]').last
    try:
        await menu.locator("button", has_text="Sign out").wait_for(state="visible", timeout=8000)
    except Exception:                          # a rerun closed it while it opened: click the picture again
        await settle(pg, 800)
        bb = await pg.locator('[class*="st-key-ns-me"] [data-testid="stPopoverButton"]').first.bounding_box()
        await pg.mouse.click(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
        await menu.locator("button", has_text="Sign out").wait_for(state="visible", timeout=15000)
    return menu


async def nav(pg, label):
    if label in ME_MENU:                       # 22 Oct: these live in the profile menu at the top-right
        menu = await open_me(pg)
        await menu.locator("button", has_text=label).first.click()
        await settle(pg)
        return
    await pg.locator('[data-testid="stSidebar"] button', has_text=label).first.click()
    await settle(pg)


async def sign_out(pg):
    await nav(pg, "Sign out")


async def text(pg):
    await settle(pg, 100)
    return await pg.locator('[data-testid="stMain"], [data-testid="stAppScrollToBottomContainer"]').first.inner_text()


async def toast_text(pg):
    t = pg.locator('[data-testid="stToast"]')
    return " ".join([await t.nth(i).inner_text() for i in range(await t.count())])


def frame(pg):
    return pg.frame_locator('iframe[title*="notepage"]').first


def png_bytes():
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (240, 120), "white"); d = ImageDraw.Draw(im); d.text((10, 50), "handwritten page", fill="black")
    buf = io.BytesIO(); im.save(buf, "PNG"); return buf.getvalue()


def docx_bytes():
    import zipfile
    doc = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
           '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Transport layer</w:t></w:r></w:p>'
           '<w:p><w:r><w:t>UDP is connectionless.</w:t></w:r></w:p></w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", doc)
    return buf.getvalue()


def pdf_bytes():
    import pymupdf
    d = pymupdf.open(); pg = d.new_page(); pg.insert_text((72, 72), "HTTPS is HTTP over TLS, which encrypts the traffic.")
    return d.tobytes()


def run(main):
    async def go():
        async with async_playwright() as p:
            b = await browser(p)
            try:
                await main(b)
            finally:
                await b.close()
    asyncio.run(go())


def card(pg, has_text, has):
    """The innermost container that holds both some text and a given element (e.g. a button)."""
    return pg.locator('[data-testid="stVerticalBlock"]').filter(has_text=has_text).filter(has=has).last


async def tab(pg, name, exact=False):
    """Click a tab - Streamlit tabs or NoteSynth's own tabs that keep their place."""
    loc = pg.get_by_role("tab", name=name, exact=exact)
    if await loc.count():
        await loc.first.click()
    else:
        await pg.locator('[class*="st-key-ns-viewtabs"] button', has_text=name).first.click()
    await settle(pg)


async def wait_for_text(pg, *subs, timeout=60):
    """Poll the page until one of the strings shows up (for slow steps like the stand-in models)."""
    end = time.time() + timeout
    while time.time() < end:
        t = await pg.locator('[data-testid="stMain"], [data-testid="stAppScrollToBottomContainer"]').first.inner_text()
        if any(s in t for s in subs):
            return t
        await pg.wait_for_timeout(1000)
    return await pg.locator('[data-testid="stMain"], [data-testid="stAppScrollToBottomContainer"]').first.inner_text()


def row(pg, has_text, button):
    return pg.locator('[data-testid="stHorizontalBlock"]').filter(has_text=has_text).filter(
        has=pg.get_by_role("button", name=button)).last

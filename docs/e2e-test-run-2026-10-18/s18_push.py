"""29 Oct: notifications when live questions start; beating red dot; Start from the class dashboard."""
from lib import *

A = "Push notifications"
LEC, DAN = "lecturer@apu.edu.my", "daniel@mail.apu.edu.my"
PUSHF = 'iframe[title*="pushui.push"]'


# Headless Chromium answers every notification question with "Block". To test like a person, the browser's
# "not asked yet" state is simulated, and clicking Allow is simulated by granting the permission up front.
NOT_ASKED = """(() => { let asked = false;
  Object.defineProperty(Notification, 'permission', {get() { return asked ? 'granted' : 'default'; }});
  Notification.requestPermission = () => { asked = true; return Promise.resolve('granted'); };
  // the browser builds used for testing have no push service (Chrome uses Google's), so the subscription it
  // would return is simulated too; everything around it (worker, permission flow, storing it) is real
  let sub = null;
  const fake = () => ({endpoint: 'https://fcm.googleapis.com/fcm/send/test-' + Math.random().toString(36).slice(2),
                       toJSON() { return {endpoint: this.endpoint, keys: {p256dh: 'BPk' + 'a'.repeat(84), auth: 'x'.repeat(22)}}; },
                       unsubscribe() { sub = null; return Promise.resolve(true); }});
  PushManager.prototype.subscribe = function () { sub = sub || fake(); return Promise.resolve(sub); };
  PushManager.prototype.getSubscription = function () { return Promise.resolve(sub); }; })()"""


async def ctx_page(b, grant, not_asked=True):
    ctx = await b.new_context(viewport={"width": 1280, "height": 1000})
    if grant:
        await ctx.grant_permissions(["notifications"], origin=UI)
    if not_asked:
        await ctx.add_init_script(NOT_ASKED)
    await ctx.route("https://fonts.googleapis.com/**", lambda r: r.fulfill(status=200, content_type="text/css", body=""))
    pg = await ctx.new_page(); pg._errors = []
    pg.on("pageerror", lambda e: pg._errors.append(str(e)))
    return pg


async def main(b):
    tk = token(DAN)
    cid = api("GET", "/me/home", tk).json()[0]["id"]
    # 1. first visit to Live questions: the banner offers notifications
    pg = await ctx_page(b, grant=False)
    await login(pg, DAN)
    await nav(pg, "Live questions"); await settle(pg, 2000)
    fr = pg.frame_locator(PUSHF).first
    t = await fr.locator("body").inner_text()
    R.add(A, "first visit: banner offers notifications", "Get a notification when live questions start" in t
          and "Turn on notifications" in t and "Not now" in t, t)
    await shot(pg, "s18-banner")
    await fr.locator("#later").click(); await settle(pg, 800)
    await pg.reload(); await settle(pg, 2500)
    h = await pg.locator(PUSHF).first.evaluate("e => e.getBoundingClientRect().height")
    R.add(A, "'Not now' hides the banner on this device", h < 10, h)
    await pg.context.close()

    # 2. a browser that allows notifications: subscribing works and is stored
    pg = await ctx_page(b, grant=True)
    await login(pg, DAN)
    await nav(pg, "Settings"); await settle(pg, 2500)
    fr = pg.frame_locator(PUSHF).first
    t = await wait_frame(fr, "Turn on notifications")
    R.add(A, "Settings has Turn on notifications", "Turn on notifications" in t, t)
    await fr.locator("#on").click()
    t = await wait_frame(fr, "on for this device", "Couldn't", timeout=40)
    devices = api("GET", "/me/push", tk).json()["devices"]
    R.add(A, "Allow -> subscribed and stored for the student", "on for this device" in t and devices == 1, f"{t} | devices={devices}")
    await shot(pg, "s18-settings")
    await fr.locator("#off").click(); await settle(pg, 1500)
    t = await wait_frame(fr, "Turn on notifications")
    R.add(A, "Turn off here removes this device", api("GET", "/me/push", tk).json()["devices"] == 0 and "Turn on" in t, t)
    await fr.locator("#on").click(); await wait_frame(fr, "on for this device")
    sw = await pg.evaluate("navigator.serviceWorker.getRegistration('/app/static/').then(r => r && r.active && r.active.scriptURL)")
    R.add(A, "the service worker is installed", bool(sw) and sw.endswith("/app/static/notesynth-sw.js"), sw)

    # blocked browser: Settings explains how to unblock (browsers never ask twice)
    bp = await ctx_page(b, grant=False, not_asked=False)
    await login(bp, "weijie@mail.apu.edu.my")
    await nav(bp, "Settings"); await settle(bp, 2500)
    t = await wait_frame(bp.frame_locator(PUSHF).first, "blocked")
    R.add(A, "blocked: Settings explains how to allow again", "blocked in this browser" in t and "Allow" in t, t)
    await shot(bp, "s18-blocked")
    await bp.context.close()

    # 3. lecturer starts from the class dashboard; the student sees a beating red dot
    lp = await page(b)
    await login(lp, LEC)
    await lp.get_by_role("button", name="Open").first.click(); await settle(lp, 2500)
    R.add(A, "class dashboard has Start live questions", await lp.get_by_role("button", name="Start live questions").count() == 1)
    await lp.get_by_role("button", name="Start live questions").click(); await settle(lp, 2500)
    t = await text(lp)
    R.add(A, "starting opens the live session", "?p=live" in lp.url and "End" in t, lp.url)
    await pg.reload(); await settle(pg, 2500)
    dot = await pg.evaluate("""() => { const b = document.querySelector('.st-key-nav-live button');
        const s = b && getComputedStyle(b, '::after'); return s ? [s.backgroundColor, s.animationName] : null }""")
    R.add(A, "student's Live questions row has a beating red dot", dot and dot[0] == "rgb(229, 72, 77)" and dot[1] == "ns-beat", dot)
    side = await pg.locator('[data-testid="stSidebar"]').inner_text()
    R.add(A, "no '1 live' text any more", "1 live" not in side, side[:200])
    await pg.locator('[data-testid="stSidebar"]').screenshot(path=f"{OUT}/s18-dot.png")
    api("POST", f"/classes/{cid}/live/end", token(LEC))
    for x in (pg, lp):
        await no_exception(x, A, "end")


async def wait_frame(fr, *subs, timeout=30):
    end = time.time() + timeout
    t = ""
    while time.time() < end:
        t = await fr.locator("body").inner_text()
        if any(s in t for s in subs):
            return t
        await asyncio.sleep(1)
    return t

run(main)

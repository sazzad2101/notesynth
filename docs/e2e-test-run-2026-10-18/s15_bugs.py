"""22 Oct: bug button (bottom-right, every screen) -> Admin > Bug reports."""
from lib import *

A = "Bug reports"
ME, ADMIN, LEC = "sazzad@mail.apu.edu.my", "admin@apu.edu.my", "lecturer@apu.edu.my"


async def main(b):
    pg = await page(b)
    await login(pg, ME)
    btn = pg.locator('[class*="st-key-ns-bug"] [data-testid="stPopoverButton"]').first
    box = await btn.bounding_box()
    vp = pg.viewport_size
    R.add(A, "bug button sits at the bottom-right", box and box["x"] > vp["width"] - 90 and box["y"] > vp["height"] - 90, box)
    await pg.get_by_role("button", name="Open", exact=True).first.click(); await settle(pg, 1500)
    await tab(pg, "Synthesised"); await settle(pg)
    await pg.locator("button", has_text="Week 2").first.click(); await settle(pg)
    await btn.click(); await settle(pg, 800)
    pop = pg.locator('[data-testid="stPopoverBody"]').last
    t = await pop.inner_text()
    R.add(A, "it says where you are", "You're on" in t and "My classes › Computer Networks › Synthesised › Week 2" in t, t)
    R.add(A, "no 'admin will see your name' notice", "admin" not in t.lower(), t)
    await shot(pg, "s15-bug-popover")
    await pop.locator("textarea").fill("The week labels jump back to Week 1 after I flag something.")
    await pop.locator('input[type="file"]').set_input_files(files=[{"name": "screen.png", "mimeType": "image/png", "buffer": png_bytes()}])
    await settle(pg, 1000)
    await pop.get_by_role("button", name="Send").click(); await settle(pg, 1500)
    R.add(A, "sent, with a thank-you", "Thanks" in await toast_text(pg), await toast_text(pg))
    await no_exception(pg, A, "student report")

    lp = await page(b)
    await login(lp, LEC)
    await lp.locator('[class*="st-key-ns-bug"] [data-testid="stPopoverButton"]').first.click(); await settle(lp, 600)
    p2 = lp.locator('[data-testid="stPopoverBody"]').last
    R.add(A, "lecturers have the button too", "Class dashboard" in await p2.inner_text())
    await p2.locator("textarea").fill("Chart labels overlap on my phone."); await p2.get_by_role("button", name="Send").click()
    await settle(lp, 1500)
    side = await lp.locator('[data-testid="stSidebar"]').inner_text()
    R.add(A, "lecturers have no Bug reports page", "Bug reports" not in side)

    ap = await page(b)
    await login(ap, ADMIN)
    side = await ap.locator('[data-testid="stSidebar"]').inner_text()
    R.add(A, "admin sidebar shows Bug reports with the new count", "Bug reports · 2" in side, side)
    await nav(ap, "Bug reports"); await settle(ap, 1500)
    t = await text(ap)
    R.add(A, "admin sees where, what, who and the browser",
          "My classes › Computer Networks › Synthesised › Week 2" in t and "jump back to Week 1" in t and "Sazzad" in t
          and "Chrome on Linux" in t and "Chart labels overlap" in t, t[:900])
    card_ = ap.locator('[class*="st-key-bug-"]').filter(has_text="jump back to Week 1")
    await card_.locator("summary", has_text="Screenshot").click(); await settle(ap, 1200)
    R.add(A, "the screenshot opens", await card_.locator("img").count() == 1)
    await shot(ap, "s15-admin")
    await card_.get_by_role("button", name="Mark fixed").click(); await settle(ap, 1500)
    t = await text(ap)
    R.add(A, "Mark fixed moves it out of New", "New (1)" in t and "Fixed (1)" in t, t[:300])
    side = await ap.locator('[data-testid="stSidebar"]').inner_text()
    R.add(A, "the sidebar count goes down", "Bug reports · 1" in side, side)
    for x in (pg, lp, ap):
        await no_exception(x, A, "end")

run(main)

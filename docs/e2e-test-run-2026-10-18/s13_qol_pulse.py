"""21 Oct: QoL check-ins (lecturer sets up, students mark, dashboard chart) and Live pulse + answered marks."""
from lib import *

A = "QoL & pulse"
LEC, ME, DAN, ARJ = "lecturer@apu.edu.my", "sazzad@mail.apu.edu.my", "daniel@mail.apu.edu.my", "hafiz@mail.apu.edu.my"


async def open_class(p):
    await nav(p, "My classes"); await p.get_by_role("button", name="Open", exact=True).first.click(); await settle(p, 2000)


async def main(b):
    cid = next(c["id"] for c in api("GET", "/me/home", token(ME)).json() if c["code"] == "CT043-3-2")
    lp = await page(b, 1280, 1100)
    await login(lp, LEC)
    await nav(lp, "Manage classes"); await lp.get_by_role("button", name="Manage", exact=True).first.click(); await settle(lp, 2000)
    await lp.get_by_role("tab", name="QoL").click(); await settle(lp)
    t = await text(lp)
    R.add(A, "Manage classes has a QoL tab with the schedule", "When weeks open" in t and "Week 1 opens on" in t, t[:300])
    await lp.locator('[data-testid="stExpander"] summary', has_text="sub-topics").first.click(); await settle(lp)
    for topic in ("OSI layers and what each does", "Encapsulation", "MAC vs IP addresses"):
        box = lp.get_by_placeholder("e.g. Counting usable hosts in a subnet").first
        await box.fill(topic); await lp.get_by_role("button", name="Add", exact=True).first.click(); await settle(lp, 1200)
        if not await lp.get_by_placeholder("e.g. Counting usable hosts in a subnet").first.is_visible():
            await lp.locator('[data-testid="stExpander"] summary', has_text="sub-topics").first.click(); await settle(lp)
    res = api("GET", f"/classes/{cid}/qol/results", token(LEC)).json()
    R.add(A, "lecturer adds sub-topics to week 1", [t["text"] for t in res["weeks"][0]["topics"]] ==
          ["OSI layers and what each does", "Encapsulation", "MAC vs IP addresses"], res["weeks"][0]["topics"])
    pg = await page(b)
    await login(pg, ME); await open_class(pg)
    await pg.locator('[class*="st-key-ns-viewtabs"] button', has_text="QoL").first.click(); await settle(pg, 1500)
    t = await text(pg)
    R.add(A, "student sees nothing before the week opens", "Nothing to check in on yet" in t, t[:300])
    if not await lp.get_by_role("button", name="Open now").count():
        await lp.locator('[data-testid="stExpander"] summary', has_text="sub-topics").first.click(); await settle(lp)
    await lp.get_by_role("button", name="Open now").first.click(); await settle(lp, 1500)
    await pg.reload(); await settle(pg, 2500); await open_class(pg)
    await pg.locator('[class*="st-key-ns-viewtabs"] button', has_text="QoL").first.click(); await settle(pg, 1500)
    t = await text(pg)
    R.add(A, "after Open now the student sees week 1's topics", "Encapsulation" in t and "Got it" in t, t[:400])
    rows = pg.locator('[class*="st-key-qol-row-"]')
    await rows.nth(0).locator("button", has_text="Got it").click(); await settle(pg, 1200)
    await rows.nth(1).locator("button", has_text="Still have issues").click(); await settle(pg, 1200)
    await rows.nth(1).locator("button", has_text="Got it").click(); await settle(pg, 1200)       # changes mind
    await rows.nth(2).locator("button", has_text="Still have issues").click(); await settle(pg, 1200)
    await shot(pg, "s13-student-qol")
    dp = await page(b)
    await login(dp, DAN); await open_class(dp)
    await dp.locator('[class*="st-key-ns-viewtabs"] button', has_text="QoL").first.click(); await settle(dp, 1500)
    await dp.locator('[class*="st-key-qol-row-"]').nth(2).locator("button", has_text="Still have issues").click(); await settle(dp, 1200)
    res = api("GET", f"/classes/{cid}/qol/results", token(LEC)).json()
    counts = [(t["got"], t["issue"]) for t in res["weeks"][0]["topics"]]
    R.add(A, "marks counted anonymously (and a changed mark counts once)", counts == [(1, 0), (1, 0), (0, 2)], counts)
    await nav(lp, "Class dashboard"); await lp.get_by_role("button", name="Open").first.click(); await settle(lp, 3000)
    t = await text(lp)
    R.add(A, "dashboard shows Quality of learning with the worst topic", "Quality of learning" in t and
          "MAC vs IP addresses (2)" in t, t[t.find("Quality"):t.find("Quality") + 300])
    R.add(A, "dashboard now has 4 charts", await lp.locator('[data-testid="stVegaLiteChart"]').count() == 4)
    await lp.locator('[data-testid="stVegaLiteChart"]').nth(3).scroll_into_view_if_needed(); await lp.wait_for_timeout(600)
    await lp.screenshot(path=f"{OUT}/s13-dashboard-qol.png")
    await no_exception(lp, A, "dashboard")

    # ---- live: pulse + answered
    api("POST", f"/classes/{cid}/live/start", token(LEC))
    q = api("POST", f"/classes/{cid}/live/questions", token(ARJ), json={"text": "Why does TCP need three messages?"}).json()
    await nav(lp, "Live questions"); await lp.get_by_role("button", name="Open").first.click(); await settle(lp, 1500)
    await lp.get_by_role("button", name="Ask now").click(); await settle(lp, 1500)
    await nav(pg, "Live questions"); await pg.get_by_role("button", name="Open").first.click(); await settle(pg, 1500)
    await pg.wait_for_timeout(4500); await settle(pg)
    R.add(A, "student sees the pulse check", "Pulse check from your lecturer" in await text(pg))
    await pg.get_by_role("button", name="Lost").click(); await settle(pg, 1200)
    await nav(dp, "Live questions"); await dp.get_by_role("button", name="Open").first.click(); await settle(dp, 1500)
    await dp.get_by_role("button", name="Got it").first.click(); await settle(dp, 1200)
    await pg.get_by_role("button", name="Got it").first.click(); await settle(pg, 1200)              # changes mind
    await lp.wait_for_timeout(4500); await settle(lp)
    t = await text(lp)
    R.add(A, "lecturer sees the live split", "2 got it · 0 lost" in t, t[:500])
    await lp.get_by_role("button", name="Mark answered").first.click(); await settle(lp, 1500)
    await pg.wait_for_timeout(4500); await settle(pg)
    t = await text(pg)
    R.add(A, "answered question shows to students with Got it / Still unsure", "Answered" in t and "Still unsure" in t, t[:600])
    await pg.locator('[class*="st-key-lu-"] button', has_text="Still unsure").first.click(); await settle(pg, 1500)
    await lp.wait_for_timeout(4500); await settle(lp)
    t = await text(lp)
    R.add(A, "lecturer sees how the answer landed", "0 got it · 1 still unsure" in t, t[:600])
    await shot(lp, "s13-live-lecturer")
    scr = api("GET", f"/classes/{cid}/live", token(LEC)).json()["screen_token"]
    sp = await page(b, 1280, 720)
    await sp.goto(f"{API}/live-screen/{scr}"); await sp.wait_for_timeout(3500)
    body = await sp.inner_text("body")
    R.add(A, "projector shows the pulse and the answered mark", "2 got it" in body and "answered" in body, body[:300])
    await sp.screenshot(path=f"{OUT}/s13-projector.png")
    await lp.get_by_role("button", name="Close", exact=True).click(); await settle(lp, 1200)
    api("POST", f"/classes/{cid}/live/end", token(LEC))
    for p in (lp, pg, dp):
        await no_exception(p, A, "end")

run(main)

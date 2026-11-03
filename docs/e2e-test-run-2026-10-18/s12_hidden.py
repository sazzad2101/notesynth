"""20 Oct: inappropriate questions hidden automatically, shown after an eye click + confirmation."""
from lib import *

A = "Hidden questions"
LEC, ME, DAN = "lecturer@apu.edu.my", "sazzad@mail.apu.edu.my", "daniel@mail.apu.edu.my"
BAD = "why is subnetting so f*cking hard"


async def open_live(p):
    await nav(p, "Live questions"); await settle(p)
    await p.get_by_role("button", name="Open").first.click(); await settle(p, 1500)


async def main(b):
    tk = token(ME)
    cid = next(c["id"] for c in api("GET", "/me/home", tk).json() if c["code"] == "CT043-3-2")
    api("POST", f"/classes/{cid}/live/start", token(LEC))
    api("POST", f"/classes/{cid}/live/questions", tk, json={"text": BAD})
    api("POST", f"/classes/{cid}/live/questions", token(DAN), json={"text": "What does /26 mean?"})

    lp = await page(b)
    await login(lp, LEC); await open_live(lp)
    t = await text(lp)
    R.add(A, "lecturer sees it hidden, the clean one normally",
          "Hidden · may contain inappropriate words" in t and BAD not in t and "What does /26 mean?" in t, t[:500])
    eye = lp.locator('[class*="st-key-ns-hidden-"] button').first
    R.add(A, "an eye icon (not a text button) to show it", (await eye.inner_text()).strip() in ("visibility", "") , await eye.inner_text())
    await eye.click(); await settle(lp, 800)
    dlg = lp.locator('[role="dialog"]')
    d = await dlg.inner_text() if await dlg.count() else ""
    R.add(A, "clicking the eye asks first", "may contain inappropriate words" in d and "Show it" in d, d)
    await shot(lp, "s12-confirm")
    await dlg.get_by_role("button", name="Cancel").click(); await settle(lp, 800)
    R.add(A, "Cancel keeps it hidden", BAD not in await text(lp))
    await lp.locator('[class*="st-key-ns-hidden-"] button').first.click(); await settle(lp, 800)
    await lp.locator('[role="dialog"]').get_by_role("button", name="Show it").click(); await settle(lp, 1200)
    await lp.wait_for_timeout(5000); await settle(lp)                 # survives the live list's auto-refresh
    R.add(A, "Show it reveals it (and it stays shown)", BAD in await text(lp))
    await shot(lp, "s12-revealed")

    dp = await page(b)
    await login(dp, DAN); await open_live(dp)
    t = await text(dp)
    R.add(A, "another student also sees it hidden", "Hidden · may contain inappropriate words" in t and BAD not in t, t[:400])
    mp = await page(b)
    await login(mp, ME); await open_live(mp)
    t = await text(mp)
    R.add(A, "the asker sees their own words, with a note", BAD in t and "Others see this hidden" in t, t[:400])
    scr = api("GET", f"/classes/{cid}/live", token(LEC)).json()["screen_token"]
    sp = await page(b, 1280, 720)
    await sp.goto(f"{API}/live-screen/{scr}"); await sp.wait_for_timeout(3500)
    body = await sp.inner_text("body")
    R.add(A, "projector keeps it hidden", "f*cking" not in body and "Hidden" in body and "/26" in body, body[:300])
    await sp.screenshot(path=f"{OUT}/s12-projector.png")
    api("POST", f"/classes/{cid}/live/end", token(LEC))

    # class (anonymous) question
    api("POST", f"/classes/{cid}/questions", token(DAN), json={"text": "this module is bullshit, why so many labs", "reword": False})
    await nav(lp, "Student questions"); await settle(lp)
    await lp.get_by_role("button", name="Open").first.click(); await settle(lp)
    await tab(lp, "Asked anonymously")
    t = await text(lp)
    R.add(A, "lecturer inbox hides the flagged question", "Hidden · may contain inappropriate words" in t and "bullshit" not in t, t[:500])
    await shot(lp, "s12-inbox")
    for p in (lp, dp, mp):
        await no_exception(p, A, "end")

run(main)

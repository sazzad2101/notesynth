"""21 Oct fixes: text colours, Other-weeks banner, QoL closed weeks, question search, restrict + lift, unhide,
hide-again, Settings reset, address/back button."""
from lib import *

A = "21 Oct fixes"
LEC, ME, DAN, ARJ = "lecturer@apu.edu.my", "sazzad@mail.apu.edu.my", "daniel@mail.apu.edu.my", "irfan@mail.apu.edu.my"


async def color_of(pg, sel):
    """Colour of the first match, or 'faded' when something above it is see-through (Streamlit's 60% captions)."""
    return await pg.evaluate("""(s)=>{const e=document.querySelector(s); if(!e) return null;
        for(let x=e;x;x=x.parentElement) if(getComputedStyle(x).opacity!=="1") return "faded";
        return getComputedStyle(e).color}""", sel)


async def main(b):
    tk, lt = token(ME), token(LEC)
    cid = next(c["id"] for c in api("GET", "/me/home", tk).json() if c["code"] == "CT043-3-2")
    weeks = api("GET", "/me/home", tk).json()[0]["weeks"]
    w1, w3 = weeks[0]["id"], weeks[2]["id"]
    api("POST", f"/classes/{cid}/tasks", lt, json={"week_id": w3, "kind": "class_task", "title": "Subnet worksheet",
                                                   "details": "Do questions 1-5"})
    # ---------------------------------------------------------- student: captions, Other weeks banner
    pg = await page(b)
    await login(pg, ME)
    cap = await color_of(pg, '[data-testid="stCaptionContainer"] p')
    R.add(A, "captions are darker than before (light)", cap == "rgb(91, 94, 98)", cap)
    await pg.get_by_role("button", name="Open", exact=True).first.click(); await settle(pg, 1500)
    await tab(pg, "Tasks"); await settle(pg)
    summ = pg.locator("summary", has_text="Other weeks").first
    fam = await summ.evaluate("(e)=>getComputedStyle(e.querySelector('[data-testid=stIconMaterial]')).fontFamily")
    R.add(A, "Other weeks: arrow stays an icon (no 'keyboard_arrow_right' text)", "Material" in fam, fam)
    await shot(pg, "s14-other-weeks")
    # ---------------------------------------------------------- dark mode text
    await nav(pg, "Dark mode"); await settle(pg, 1500)
    await nav(pg, "Settings"); await settle(pg)
    cap = await color_of(pg, '[data-testid="stCaptionContainer"] p')
    R.add(A, "captions lighter on black (dark)", cap == "rgb(166, 168, 172)", cap)
    t = await text(pg)
    R.add(A, "dark Settings explains the brighter colours", "same shade, only brighter" in t)
    await shot(pg, "s14-settings-dark")
    await nav(pg, "Dark mode"); await settle(pg, 1500)

    # ---------------------------------------------------------- QoL: closed week with answers still on dashboard
    t1 = api("POST", f"/weeks/{w1}/qol/topics", lt, json={"text": "OSI vs TCP/IP"}).json()
    api("POST", f"/weeks/{w1}/qol/open", lt, json={"open": True})
    api("POST", f"/qol/topics/{t1['id']}/mark", token(DAN), json={"choice": "issue"})
    api("POST", f"/weeks/{w1}/qol/open", lt, json={"open": False})
    lp = await page(b)
    await login(lp, LEC)
    await lp.get_by_role("button", name="Open").first.click(); await settle(lp, 2500)
    t = await text(lp)
    R.add(A, "QoL dashboard shows a closed week's answers", "Quality of learning" in t and "Closed" in t
          and "No QoL check-ins open yet" not in t, t[t.find("Quality"):t.find("Quality") + 300])
    await shot(lp, "s14-qol-closed")

    # ---------------------------------------------------------- search questions
    q = api("POST", f"/classes/{cid}/questions", tk, json={"text": "Why is the subnet mask 255.255.255.192?", "reword": False}).json()
    await nav(pg, "Search")
    await pg.get_by_placeholder("Search notes and questions").fill("subnet mask"); await pg.keyboard.press("Enter"); await settle(pg, 1500)
    t = await text(pg)
    R.add(A, "Search finds my question", "My question" in t and "255.255.255.192" in t, t[:600])
    await shot(pg, "s14-search")
    await pg.locator('[data-testid="stHorizontalBlock"]').filter(has_text="255.255.255.192").get_by_role("button", name="Open").click(); await settle(pg, 1500)
    R.add(A, "Open goes to the class's Questions", "Ask your lecturer anonymously" in await text(pg) and "v=questions" in pg.url, pg.url)

    # ---------------------------------------------------------- restrict -> Lift now; Report -> Unhide; hide again
    await nav(lp, "Student questions")
    await lp.get_by_role("button", name="Open").first.click(); await settle(lp)
    await tab(lp, "Asked anonymously"); await settle(lp)
    await lp.get_by_placeholder("Search questions and your answers").fill("255.255.255.192"); await lp.keyboard.press("Enter"); await settle(lp)
    R.add(A, "lecturer can search the inbox", "1 question match" in await text(lp))
    await lp.get_by_placeholder("Search questions and your answers").fill(""); await lp.keyboard.press("Enter"); await settle(lp)
    card_ = lp.locator('[data-testid="stVerticalBlock"]').filter(has_text="255.255.255.192").filter(has=lp.get_by_role("button", name="Report")).last
    await card_.get_by_role("button", name="Restrict").click(); await settle(lp, 600)
    await lp.locator('[data-testid="stPopoverBody"]').get_by_role("button", name="Restrict").click(); await settle(lp, 1500)
    t = await text(lp)
    R.add(A, "Restricted askers box is visible with Lift now", "Restricted askers (" in t and "Lift now" in t, t[:700])
    await shot(lp, "s14-restricted")
    R.add(A, "student is restricted", api("POST", f"/classes/{cid}/questions", tk, json={"text": "hello", "reword": False}).status_code == 403)
    row = lp.locator('[class*="st-key-restricted-"] [data-testid="stHorizontalBlock"]').filter(has_text="255.255.255.192")
    await row.get_by_role("button", name="Lift now").click(); await settle(lp, 1500)
    R.add(A, "Lift now: student can ask again at once",
          api("POST", f"/classes/{cid}/questions", tk, json={"text": "What is CIDR?", "reword": False}).status_code == 200
          and not any("255.255.255.192" in r["because"] for r in api("GET", f"/classes/{cid}/restrictions", lt).json()))
    await lp.reload(); await settle(lp, 2500)
    R.add(A, "refresh keeps the lecturer on this class's questions", "Topics needing attention" in await text(lp), lp.url)
    await tab(lp, "Asked anonymously"); await settle(lp)
    await lp.locator("summary", has_text="Hidden by you").click(); await settle(lp)
    await lp.locator('[data-testid="stHorizontalBlock"]').filter(has_text="255.255.255.192").get_by_role("button", name="Unhide").click(); await settle(lp, 1500)
    inbox = api("GET", f"/classes/{cid}/questions", lt).json()
    R.add(A, "Unhide brings a hidden question back", any("255.255.255.192" in x["question"] for x in inbox["open"]))
    # hide again after showing a flagged question
    api("POST", f"/classes/{cid}/questions", token(DAN), json={"text": "this module is bullshit honestly", "reword": False})
    await lp.reload(); await settle(lp, 2500)
    await tab(lp, "Asked anonymously"); await settle(lp)
    await lp.locator('[class*="st-key-ns-hidden-"] button').first.click(); await settle(lp, 800)
    await lp.locator('[role="dialog"]').get_by_role("button", name="Show it").click(); await settle(lp, 1200)
    R.add(A, "shown after the warning", "bullshit" in await text(lp))
    await lp.locator('[class*="st-key-ns-shown-"] button').first.click(); await settle(lp, 1200)
    t = await text(lp)
    R.add(A, "eye-off hides it again", "bullshit" not in t and "Hidden · may contain inappropriate words" in t)
    await shot(lp, "s14-hidden-again")

    # ---------------------------------------------------------- live: restrict -> Lift now on the Live page, unhide
    api("POST", f"/classes/{cid}/live/start", lt)
    lq = api("POST", f"/classes/{cid}/live/questions", token(DAN), json={"text": "Can you repeat the /26 example?"}).json()
    api("POST", f"/live/questions/{lq['id']}/restrict", lt, json={"scope": "session"})
    await nav(lp, "Live questions"); await lp.get_by_role("button", name="Open").first.click(); await settle(lp, 2000)
    t = await text(lp)
    R.add(A, "Live page shows Restricted askers + Hidden by you", "Restricted askers (" in t and "Hidden by you (1)" in t, t[:800])
    await shot(lp, "s14-live-lift")
    row = lp.locator('[class*="st-key-restricted-"] [data-testid="stHorizontalBlock"]').filter(has_text="/26 example")
    await row.get_by_role("button", name="Lift now").click(); await settle(lp, 1500)
    await lp.wait_for_timeout(31000)                     # live questions: one per student every 30 seconds
    r = api("POST", f"/classes/{cid}/live/questions", token(DAN), json={"text": "And /27?"})
    R.add(A, "lifted on the Live page", r.status_code == 200 and not any("/26 example" in x["because"] for x in api("GET", f"/classes/{cid}/restrictions", lt).json()), r.text)
    api("POST", f"/classes/{cid}/live/end", lt)

    # ---------------------------------------------------------- Settings: back to default sticks
    await nav(pg, "Settings")
    for lab in ("Spectral · quiet serif", "Crimson Pro · bookish", "Plum"):
        await pg.get_by_text(lab).click(); await settle(pg, 1000)
    await pg.get_by_role("button", name="Back to the default look").click(); await settle(pg, 1500)
    await pg.get_by_text("Sky blue").click(); await settle(pg, 1500)
    p = api("GET", "/me/prefs", tk).json()
    R.add(A, "after Back to default, one new click changes only that choice",
          (p["app_font"], p["note_font"], p["accent"]) == ("cormorant", "atkinson", "sky"), p)
    api("DELETE", "/me/prefs", tk)
    for x in (pg, lp):
        await no_exception(x, A, "end")

run(main)

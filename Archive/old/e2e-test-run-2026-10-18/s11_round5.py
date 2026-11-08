"""19 Oct round: Study aids without counts, Personal notes, dashboard charts, several reps, Live questions,
restrictions."""
from lib import *

A = "Round 5"
LEC, ME, DAN, ARJ = "lecturer@apu.edu.my", "sazzad@mail.apu.edu.my", "daniel@mail.apu.edu.my", "arjun@mail.apu.edu.my"


def cid_of(tk):
    return next(c["id"] for c in api("GET", "/me/home", tk).json() if c["code"] == "CT043-3-2")


async def main(b):
    tk = token(ME)
    cid = cid_of(tk)
    home = api("GET", "/me/home", tk).json()
    for wk in next(c for c in home if c["id"] == cid)["weeks"]:
        api("POST", f"/weeks/{wk['id']}/synthesis", tk)
    for _ in range(40):
        if all(api("GET", f"/weeks/{wk['id']}/synthesis", tk).json().get("status") != "building"
               for wk in next(c for c in home if c["id"] == cid)["weeks"]):
            break
        time.sleep(2)

    # ---- student: Study aids, Personal notes, class page menu
    pg = await page(b)
    await login(pg, ME)
    side = await pg.locator('[data-testid="stSidebar"]').inner_text()
    R.add(A, "sidebar: Personal notes and Live questions, no My notes",
          "Personal notes" in side and "Live questions" in side and "My notes" not in side, side[:200])
    await nav(pg, "Study aids"); await settle(pg, 1500)
    t = await text(pg)
    R.add(A, "study aids show no student counts", not re.search(r"\b\d+ students?\b", t.split("Key points", 1)[-1]), t[:400])
    await no_exception(pg, A, "study aids")
    await nav(pg, "Personal notes"); await settle(pg)
    await pg.get_by_role("button", name="New note").click(); await settle(pg, 1500)
    await pg.get_by_placeholder("Title").fill("Groceries"); await pg.keyboard.press("Enter"); await settle(pg)
    fr = frame(pg)
    await fr.locator("#page").click(); await pg.keyboard.type("Bananas and oat milk"); await pg.wait_for_timeout(2600)
    await settle(pg)
    notes = api("GET", "/me/personal-notes", tk).json()
    R.add(A, "personal note saved with its title", any(n["title"] == "Groceries" and "Bananas" in n["preview"] for n in notes), notes)
    # right-click inside a personal note: no "Don't share" (nothing is shared)
    await fr.locator("#page").dblclick(); await fr.locator("#page").click(button="right"); await pg.wait_for_timeout(400)
    menu = await fr.locator(".menu").inner_text() if await fr.locator(".menu").count() else ""
    R.add(A, "personal note's right-click has no Don't share", "share" not in menu.lower(), menu)
    await pg.keyboard.press("Escape")
    s = api("GET", "/search", tk, params={"q": "Bananas", "scope": "all"}).text
    R.add(A, "personal notes are not searched", "Bananas" not in s, s[:200])
    await pg.get_by_role("button", name="← All notes").click(); await settle(pg)
    R.add(A, "note listed as a card", "Groceries" in await text(pg))
    await no_exception(pg, A, "personal notes")
    await shot(pg, "s11-personal")
    # class page: ⋯ menu has Stop sharing and Delete
    await nav(pg, "My classes"); await pg.get_by_role("button", name="Open").first.click(); await settle(pg, 2000)
    await pg.locator('[data-testid="stPopover"] button', has_text="⋯").first.click(); await settle(pg)
    pop = await pg.locator('[data-testid="stPopoverBody"]').inner_text()
    R.add(A, "class page ⋯ menu: stop sharing and delete", "Stop sharing this page" in pop and "Delete this page" in pop, pop)
    await pg.keyboard.press("Escape")

    # ---- lecturer: dashboard charts, reps
    lp = await page(b, 1280, 1100)
    await login(lp, LEC)
    await lp.get_by_role("button", name="Open").first.click(); await settle(lp, 3000)
    charts = await lp.locator('[data-testid="stVegaLiteChart"]').count()
    R.add(A, "dashboard shows 3 charts", charts == 3, charts)
    await no_exception(lp, A, "dashboard")
    await shot(lp, "s11-dashboard")
    await nav(lp, "Manage classes")
    await lp.get_by_role("button", name="Manage", exact=True).first.click(); await settle(lp, 2000)
    t = await text(lp)
    R.add(A, "manage shows reps out of 3", "Class reps (1 of 3)" in t, t[:300])
    await lp.locator('[data-testid="stSelectbox"]').filter(has_text="Add a class rep").click(); await settle(lp, 500)
    await lp.get_by_role("option", name="Daniel Wong").click(); await settle(lp)
    await lp.get_by_role("button", name="Add", exact=True).click(); await settle(lp, 1500)
    t = await text(lp)
    R.add(A, "lecturer adds a second rep", "Class reps (2 of 3)" in t and "Daniel Wong" in t, t[:400])
    dp = await page(b)
    await login(dp, DAN)
    R.add(A, "the second rep gets Manage classes", "Manage classes" in await dp.locator('[data-testid="stSidebar"]').inner_text())

    # ---- Live questions
    await nav(lp, "Live questions"); await settle(lp)
    await lp.get_by_role("button", name="Open").first.click(); await settle(lp)
    await lp.get_by_role("button", name="Start", exact=True).click(); await settle(lp, 1500)
    t = await text(lp)
    R.add(A, "lecturer starts live questions", "Live" in t and "ends by itself" in t, t[:300])
    R.add(A, "lecturer has no question box", await lp.locator("textarea").count() == 0)
    await pg.reload(); await settle(pg, 2500)
    await nav(pg, "My classes"); await pg.get_by_role("button", name="Open", exact=True).first.click(); await settle(pg, 2000)
    R.add(A, "class page shows the Live now banner", "Live questions are on" in await text(pg))
    await pg.locator(f'[class*="st-key-live-banner-{cid}"] button').click(); await settle(pg, 1500)
    dot = await pg.evaluate("""() => { const b = document.querySelector('.st-key-nav-live button');
        return b ? getComputedStyle(b, '::after').animationName : null }""")
    R.add(A, "sidebar shows the beating red dot (29 Oct; was '1 live')", dot == "ns-beat", dot)
    await pg.locator("textarea").fill("Why does TCP need three messages?"); await pg.get_by_role("button", name="Send").click()
    await settle(pg, 2000)
    t = await text(pg)
    R.add(A, "student sends a live question", "Why does TCP need three messages?" in t and "Yours" in t, t[:400])
    ap = await page(b)
    await login(ap, ARJ)
    await nav(ap, "Live questions"); await settle(ap)
    await ap.get_by_role("button", name="Open").first.click(); await settle(ap, 1500)
    await ap.get_by_role("button", name="Me too · 0").first.click(); await settle(ap, 1500)
    R.add(A, "classmate says me too", await ap.get_by_role("button", name="Me too · 1").count() == 1)
    await ap.locator("textarea").fill("this lecture is boring lol"); await ap.get_by_role("button", name="Send").click()
    await settle(ap, 2000)
    await lp.wait_for_timeout(5000); await settle(lp)
    t = await text(lp)
    R.add(A, "lecturer sees both, most me-too first", t.find("Why does TCP") < t.find("boring") and t.find("Why does TCP") > 0, t[:600])
    R.add(A, "lecturer never sees who asked", "Arjun" not in t and "Sazzad" not in t)
    await shot(lp, "s11-live-lecturer")
    # restrict the asker of the rude one for the session
    card_ = lp.locator('[data-testid="stVerticalBlock"]').filter(has_text="boring").filter(
        has=lp.get_by_role("button", name="Hide")).last
    await card_.locator('[data-testid="stPopover"] button').first.click(); await settle(lp)
    await lp.locator('[data-testid="stPopoverBody"]').get_by_text("For the rest of this live session").click()
    await lp.locator('[data-testid="stPopoverBody"]').get_by_role("button", name="Restrict").click(); await settle(lp, 2000)
    await lp.wait_for_timeout(4500); await settle(lp)
    lst = await lp.locator('[class*="st-key-live-list-"]').inner_text()     # (21 Oct: it is listed under Restricted askers)
    R.add(A, "restricted question disappears from the list", "boring" not in lst, lst[:300])
    await ap.reload(); await settle(ap, 2500)
    await nav(ap, "Live questions"); await ap.get_by_role("button", name="Open").first.click(); await settle(ap, 1500)
    t = await text(ap)
    R.add(A, "restricted student is told", "paused your live questions" in t, t[:400])
    scr = api("GET", f"/classes/{cid}/live", token(LEC)).json()["screen_token"]
    sp = await page(b, 1280, 720)
    await sp.goto(f"{API}/live-screen/{scr}"); await sp.wait_for_timeout(3500)
    body = await sp.inner_text("body")
    R.add(A, "projector page shows the questions", "Why does TCP need three messages?" in body and "ME TOO" in body, body[:300])
    await sp.screenshot(path=f"{OUT}/s11-projector.png")
    # rep ends it
    await nav(pg, "Live questions"); await settle(pg)
    await pg.get_by_role("button", name="Open").first.click(); await settle(pg, 1500)
    await pg.get_by_role("button", name="End", exact=True).click(); await settle(pg)
    await pg.get_by_role("button", name="End now").click(); await settle(pg, 2000)
    t = await text(pg)
    R.add(A, "class rep ends the session", "off in this class" in t, t[:300])
    v = api("GET", f"/classes/{cid}/live", token(LEC)).json()
    R.add(A, "questions deleted, counts kept", not v["live"] and v["past"][0]["questions"] == 2 and v["past"][0]["me_too"] == 1, v.get("past"))

    # ---- regular anonymous question: restrict for 1 week
    q = api("POST", f"/classes/{cid}/questions", token(ARJ), json={"text": "rude regular question", "reword": False}).json()
    await nav(lp, "Student questions"); await settle(lp)
    await lp.get_by_role("button", name="Open").first.click(); await settle(lp)
    await tab(lp, "Asked anonymously")
    card_ = lp.locator('[data-testid="stVerticalBlock"]').filter(has_text="rude regular question").filter(
        has=lp.get_by_role("button", name="Send answer")).last
    await card_.locator('[data-testid="stPopover"] button').first.click(); await settle(lp)
    await lp.locator('[data-testid="stPopoverBody"]').get_by_text("For 1 week").click()
    await lp.locator('[data-testid="stPopoverBody"]').get_by_role("button", name="Restrict").click(); await settle(lp, 2000)
    t = await text(lp)
    R.add(A, "restriction listed by question, not student", "Restricted askers (1)" in t and "Arjun" not in t, t[-500:])
    r = api("POST", f"/classes/{cid}/questions", token(ARJ), json={"text": "another", "reword": False})
    R.add(A, "restricted student can't ask for a week", r.status_code == 403 and "until" in r.text, r.text)
    await no_exception(lp, A, "questions")
    for p in (pg, dp, ap):
        await no_exception(p, A, "end")

run(main)

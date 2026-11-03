"""Class rep: Manage classes list, approve a joiner, rename and add weeks, new join code."""
from lib import *

A = "Class rep"


async def main(b):
    pg = await page(b)
    await login(pg, "sazzad@mail.apu.edu.my")
    await settle(pg, 2500)
    side = await pg.locator('[data-testid="stSidebar"]').inner_text()
    R.add(A, "rep sidebar: My classes, Personal notes, Search, Study aids, Live questions, Manage classes",
          all(x in side for x in ["My classes", "Personal notes", "Search", "Study aids", "NoteGenie", "Live questions",
                                  "Manage classes"]) and "Sign out" not in side, side)
    menu = await (await open_me(pg)).inner_text()
    R.add(A, "profile menu (top-right): name, role, Dark mode, Settings, Profile & security, Sign out",
          all(x in menu for x in ["Sazzad", "Class rep", "Dark mode", "Settings", "Profile & security", "Sign out"]), menu)
    await pg.keyboard.press("Escape"); await settle(pg)
    await nav(pg, "Manage classes"); await settle(pg, 1200)
    t = await text(pg)
    R.add(A, "rep's class list shows what's waiting", "waiting" in t, t[:300])
    await pg.get_by_role("button", name="Manage", exact=True).first.click(); await settle(pg)
    await no_exception(pg, A, "rep class page")
    old = api("GET", "/classes", token("sazzad@mail.apu.edu.my")).json()[0]["join_code"]
    await pg.get_by_role("button", name="New code").click(); await settle(pg, 1200)
    new = api("GET", "/classes", token("sazzad@mail.apu.edu.my")).json()[0]["join_code"]
    R.add(A, "New code makes a new join code", new and new != old, f"{old} -> {new}")
    # rename week 4 and add week 5
    box = pg.get_by_label("Week 4", exact=True)
    await box.fill("Application Layer (renamed)"); await box.press("Enter"); await settle(pg, 1200)
    await pg.get_by_placeholder("Week 5 title").fill("Network Security"); await pg.get_by_role("button", name="Add week").click()
    await settle(pg, 1500)
    weeks = api("GET", "/classes", token("sazzad@mail.apu.edu.my")).json()[0]["weeks"]
    R.add(A, "rep renames a week", any(w["title"] == "Application Layer (renamed)" for w in weeks), weeks)
    R.add(A, "rep adds a week", len(weeks) == 5 and weeks[-1]["title"] == "Network Security", weeks)
    # approve newstu, decline nobody else yet
    await tab(pg, "Waiting to join"); await settle(pg)
    t = await text(pg)
    R.add(A, "waiting list shows the new students", "newstu@mail.apu.edu.my" in t and "qrstu@mail.apu.edu.my" in t, t[:400])
    R.add(A, "outsider request is marked Other university", "Other university" in t)
    for email in ("newstu@mail.apu.edu.my", "qrstu@mail.apu.edu.my"):
        row = pg.locator('[data-testid="stHorizontalBlock"]').filter(has_text=email).last
        await row.get_by_role("button", name="Approve").click(); await settle(pg, 1800)
    mine = api("GET", "/classes", token("newstu@mail.apu.edu.my", "password123")).json()
    R.add(A, "approved student is now in the class", mine and mine[0]["your_role"] == "active", mine)
    await shot(pg, "s2-rep")

run(main)

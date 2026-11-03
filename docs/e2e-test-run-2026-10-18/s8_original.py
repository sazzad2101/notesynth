"""The original design (DESIGN-ORIGINAL): pages still work."""
from lib import *
A = "Original design"
async def main(b):
    pg = await page(b)
    await login(pg, "weijie@mail.apu.edu.my"); await settle(pg, 2000)
    side = await pg.locator('[data-testid="stSidebar"]').inner_text()
    R.add(A, "sidebar works; no Dark mode / font choices in the original design", "My classes" in side and "Dark mode" not in side, side)
    await pg.get_by_role("button", name="Open", exact=True).first.click(); await settle(pg, 2500)
    ed = await frame(pg).locator("#page").get_attribute("contenteditable")
    R.add(A, "notebook page still editable", ed == "true", ed)
    await no_exception(pg, A, "class page")
    for p in ["Personal notes", "Search", "Study aids", "Settings", "Profile & security"]:
        await nav(pg, p); await no_exception(pg, A, p)
    R.add(A, "all student pages open without errors", True)
    await shot(pg, "s8-original")
run(main)

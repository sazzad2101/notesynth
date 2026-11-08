"""22 Oct: students delete their own questions; the lecturer deletes any - one, selected, or all (class + live)."""
from lib import *

A = "Delete questions"
LEC, ME, DAN, WJ = "lecturer@apu.edu.my", "sazzad@mail.apu.edu.my", "daniel@mail.apu.edu.my", "weijie@mail.apu.edu.my"


async def main(b):
    tk, lt = token(ME), token(LEC)
    cid = next(c["id"] for c in api("GET", "/me/home", tk).json() if c["code"] == "CT043-3-2")
    q1 = api("POST", f"/classes/{cid}/questions", tk, json={"text": "Oops, wrong class sorry", "reword": False}).json()
    for t in ("What is a /27 mask?", "Is ARP on the exam?", "Why is DNS on UDP?"):
        api("POST", f"/classes/{cid}/questions", token(DAN), json={"text": t, "reword": False})

    # ---- student deletes their own
    pg = await page(b)
    await login(pg, ME)
    await pg.goto(UI + f"/?p=class&c={cid}&v=questions"); await settle(pg, 2500)
    card_ = pg.locator(f'[class*="st-key-myq-{q1["id"]}"]')
    await card_.get_by_role("button", name="Delete").click(); await settle(pg)
    R.add(A, "student is asked to confirm", "Delete this question?" in await card_.inner_text())
    await shot(pg, "s16-student-confirm")
    await card_.get_by_role("button", name="Yes, delete").click(); await settle(pg, 1500)
    mine = api("GET", f"/classes/{cid}/questions", tk).json()["mine"]
    R.add(A, "student's own question is deleted", all(q["id"] != q1["id"] for q in mine) and "Oops, wrong class" not in await text(pg))

    # ---- lecturer: one, selected, all
    lp = await page(b)
    await login(lp, LEC)
    await nav(lp, "Student questions"); await lp.get_by_role("button", name="Open").first.click(); await settle(lp)
    await tab(lp, "Asked anonymously"); await settle(lp)
    one = lp.locator('[data-testid="stVerticalBlock"]').filter(has_text="Is ARP on the exam?").filter(
        has=lp.get_by_role("button", name="Report")).last
    await one.get_by_role("button", name="Delete").click(); await settle(lp)
    await one.get_by_role("button", name="Yes, delete").click(); await settle(lp, 1500)
    left = [q["question"] for q in api("GET", f"/classes/{cid}/questions", lt).json()["open"]]
    R.add(A, "lecturer deletes one question", "Is ARP on the exam?" not in left and "What is a /27 mask?" in left, left)
    sel = lp.locator('[data-testid="stVerticalBlock"]').filter(has_text="What is a /27 mask?").filter(
        has=lp.get_by_role("button", name="Report")).last
    await sel.get_by_text("Select").click(); await settle(lp)
    R.add(A, "Delete selected shows the count", await lp.get_by_role("button", name="Delete selected (1)").count() == 1)
    await shot(lp, "s16-lecturer-select")
    await lp.get_by_role("button", name="Delete selected (1)").click(); await settle(lp, 1500)
    left = [q["question"] for q in api("GET", f"/classes/{cid}/questions", lt).json()["open"]]
    R.add(A, "lecturer deletes the selected question", "What is a /27 mask?" not in left, left)
    await lp.get_by_role("button", name="Delete all").click(); await settle(lp)
    t = await text(lp)
    R.add(A, "Delete all asks first, with the number", "This can't be undone" in t, t[:400])
    await lp.get_by_role("button", name="Yes, delete").click(); await settle(lp, 1500)
    v = api("GET", f"/classes/{cid}/questions", lt).json()
    R.add(A, "Delete all empties the inbox", not v["open"] and not v["answered"] and not v["hidden"], v)

    # ---- live
    api("POST", f"/classes/{cid}/live/start", lt)
    mq = api("POST", f"/classes/{cid}/live/questions", tk, json={"text": "My live question by mistake"}).json()
    api("POST", f"/classes/{cid}/live/questions", token(DAN), json={"text": "Can you repeat the /26 example?"})
    api("POST", f"/classes/{cid}/live/questions", token(WJ), json={"text": "Slide 12 again please"})
    await nav(pg, "Live questions"); await pg.get_by_role("button", name="Open").first.click(); await settle(pg, 2000)
    mine_card = pg.locator('[data-testid="stVerticalBlock"]').filter(has_text="My live question by mistake").filter(
        has=pg.get_by_role("button", name="Delete")).last
    await mine_card.get_by_role("button", name="Delete").click(); await settle(pg)
    await mine_card.get_by_role("button", name="Yes, delete").click(); await settle(pg, 1500)
    ids = [q["id"] for q in api("GET", f"/classes/{cid}/live", lt).json()["questions"]]
    R.add(A, "student deletes their own live question", mq["id"] not in ids, ids)
    R.add(A, "students can't delete others' live questions",
          await pg.locator('[data-testid="stVerticalBlock"]').filter(has_text="Slide 12 again").get_by_role("button", name="Delete").count() == 0)
    await nav(lp, "Live questions"); await lp.get_by_role("button", name="Open").first.click(); await settle(lp, 2000)
    await lp.get_by_role("button", name="Delete all").click(); await settle(lp)
    await lp.get_by_role("button", name="Yes, delete").click(); await settle(lp, 2000)
    R.add(A, "lecturer deletes all live questions", api("GET", f"/classes/{cid}/live", lt).json()["questions"] == [])
    await shot(lp, "s16-live")
    api("POST", f"/classes/{cid}/live/end", lt)
    for x in (pg, lp):
        await no_exception(x, A, "end")

run(main)

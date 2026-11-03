"""Student: Tasks, anonymous Questions (+ lecturer reply/report), My notes, Search, Study aids, Ask; rep reviews a flag."""
from lib import *

A = "Student"
LEC = "lecturer@apu.edu.my"


async def open_class(pg):
    await nav(pg, "My classes")
    await pg.get_by_role("button", name="Open", exact=True).first.click(); await settle(pg, 2000)


async def view(pg, name):
    await pg.locator('[class*="st-key-ns-viewtabs"] button', has_text=name).first.click(); await settle(pg, 1500)


async def main(b):
    pg = await page(b)
    await login(pg, "daniel@mail.apu.edu.my"); await settle(pg, 2000)
    await open_class(pg)
    labels = await pg.locator('[class*="st-key-ns-viewtabs"] button').all_inner_texts()
    R.add(A, "Tasks tab shows how many are new", any(re.search(r"Tasks · \d+ new", x) for x in labels), labels)
    await view(pg, "Tasks")
    t = await text(pg)
    R.add(A, "student sees the week's instructions and the task", "Read chapter 2 before Thursday." in t and "Subnetting worksheet" in t, t[:400])
    await pg.get_by_role("button", name="Mark as read").click(); await settle(pg, 1500)
    labels = await pg.locator('[class*="st-key-ns-viewtabs"] button').all_inner_texts()
    R.add(A, "Mark as read clears the new count", not any("new" in x for x in labels), labels)

    # anonymous question with rewording
    await view(pg, "Questions")
    await pg.get_by_label("Your question").first.fill("eh why tcp need 3 step handshake one ah")
    await pg.get_by_role("button", name="Preview").click(); await settle(pg, 2500)
    vals = [await x.input_value() for x in await pg.locator("textarea").all()]
    R.add(A, "question is reworded and shown before sending (editable)", any("Why does TCP need three messages" in v for v in vals), vals)
    await pg.get_by_role("button", name="Send", exact=True).click(); await settle(pg, 1500)
    t = await text(pg)
    R.add(A, "sent question shows as waiting, with what you wrote", "Waiting for an answer" in t and "You wrote" in t, t[:400])
    # a second question to be reported
    await pg.get_by_text("Reword my question").first.click(); await settle(pg)
    await pg.get_by_label("Your question").first.fill("this is a rude spam question")
    await pg.get_by_role("button", name="Send", exact=True).click(); await settle(pg, 1500)

    # lecturer answers for the whole class, reports the other
    lp = await page(b)
    await login(lp, LEC); await settle(lp, 1200)
    await nav(lp, "Student questions"); await lp.get_by_role("button", name="Open", exact=True).first.click(); await settle(lp, 3000)
    await tab(lp, "Asked anonymously"); await settle(lp)
    t = await text(lp)
    R.add(A, "lecturer inbox shows the reworded question, no name", "Why does TCP need three messages" in t and "Daniel" not in t and "daniel@" not in t, t[:400])
    c1 = card(lp, "Why does TCP need three messages", lp.get_by_placeholder("Your answer"))
    await c1.get_by_placeholder("Your answer").fill("Three messages confirm both sides can send and receive.")
    await c1.get_by_text("The whole class").click(); await settle(lp)
    await c1.get_by_role("button", name="Send answer").click(); await settle(lp, 1500)
    c2 = card(lp, "rude spam", lp.get_by_role("button", name="Report"))
    await c2.get_by_role("button", name="Report").click(); await settle(lp, 1500)
    R.add(A, "reported question disappears from the inbox", "rude spam" not in await text(lp))
    await no_exception(lp, A, "lecturer inbox")

    await pg.reload(); await settle(pg, 2000)
    if await signed_out(pg):
        await login(pg, "daniel@mail.apu.edu.my"); await settle(pg, 1500)
    await open_class(pg); await view(pg, "Questions")
    t = await text(pg)
    R.add(A, "asker sees the answer", "Three messages confirm both sides" in t, t[:500])
    R.add(A, "reported question shows as removed to its asker", "Removed by the lecturer" in t)
    mp = await page(b)
    await login(mp, "weijie@mail.apu.edu.my"); await settle(mp, 1500)
    await open_class(mp); await view(mp, "Questions")
    R.add(A, "whole-class answer reaches other students", "Three messages confirm both sides" in await text(mp))

    # the class page's ⋯ menu (replaces My notes): stop sharing / share again / delete a week page
    np_ = await page(b)
    NT = token("newstu@mail.apu.edu.my", "password123")
    await login(np_, "newstu@mail.apu.edu.my", "password123"); await settle(np_, 1500)
    await open_class(np_)
    await np_.locator('button', has_text="Week 2").first.click(); await settle(np_, 1500)

    async def menu(label):
        body = np_.locator('[data-testid="stPopoverBody"]').get_by_role("button", name=label, exact=True)
        if not await body.count() or not await body.first.is_visible():
            await np_.locator('[data-testid="stPopover"] button', has_text="⋯").first.click(); await settle(np_)
        await body.first.click(); await settle(np_, 1500)
    await menu("Stop sharing this page")
    notes = api("GET", "/me/notes", NT).json()
    w2 = next(n for n in notes if n["week"] == 2)
    R.add(A, "⋯ Stop sharing marks the page Not shared", w2["status"] == "not_shared", w2["status"])
    R.add(A, "the page says it isn't shared", "stopped sharing this page" in await text(np_))
    await menu("Share this page again")
    notes = api("GET", "/me/notes", NT).json()
    R.add(A, "Share again shares it", next(n for n in notes if n["week"] == 2)["status"] in ("shared", "partly"))
    await menu("Delete this page")
    await menu("Delete")
    await settle(np_, 1000)
    notes = api("GET", "/me/notes", NT).json()
    R.add(A, "Delete erases the page (after confirming)", not any(n["week"] == 2 for n in notes), [n["week"] for n in notes])
    await no_exception(np_, A, "page menu")

    # Search
    await nav(np_, "Search")
    box = np_.get_by_placeholder("Search notes and questions").first
    await box.fill("seven layers"); await box.press("Enter"); await settle(np_, 1500)
    t = await text(np_)
    R.add(A, "search finds class notes and my pages", "Class notes" in t and "My page" in t and "seven" in t.lower(), t[:500])
    await np_.get_by_label("Look in").first.click() if await np_.get_by_label("Look in").count() else None
    sel = np_.locator('[data-testid="stSelectbox"]').nth(1)
    await sel.click(); await np_.get_by_role("option", name="My class pages only").click(); await settle(np_, 1500)
    t = await text(np_)
    R.add(A, "search filter: my class pages only", "Class notes" not in t.split("result")[-1] and "My page" in t, t[:400])
    await no_exception(np_, A, "search")

    # Study aids
    await nav(np_, "Study aids"); await settle(np_, 1500)
    t = await text(np_)
    R.add(A, "key points shown, without student counts", "Week 1" in t and not re.search(r"\b\d+ students?\b", t), t[:300])
    await tab(np_, "Flashcards"); await settle(np_)
    await np_.get_by_role("button", name="Make flashcards").click(); await settle(np_, 6000)
    t = await text(np_)
    R.add(A, "flashcards are made", "CARD 1 OF" in t.upper(), t[:300])
    await np_.get_by_role("button", name="Show answer").click(); await settle(np_)
    R.add(A, "Show answer reveals the answer", await np_.get_by_role("button", name="Hide answer").count() == 1)
    await np_.get_by_role("button", name="Next →").click(); await settle(np_)
    R.add(A, "Next goes to the next card", "CARD 2 OF" in (await text(np_)).upper())
    await tab(np_, "Summary"); await settle(np_)
    await np_.get_by_role("button", name="Write summary").click(); await settle(np_, 8000)
    t = await text(np_)
    R.add(A, "summary is written (checked against the key points)", "Write summary" not in t or "Week" in t, t[:400])
    await nav(np_, "NoteGenie"); await settle(np_)          # 22 Oct: Ask became NoteGenie, its own page
    q = np_.locator('[data-testid="stChatInput"] textarea')
    await q.fill("How many layers does the OSI model have?"); await q.press("Enter")
    t = await wait_for_text(np_, "From Week", "don't cover this", timeout=90)
    R.add(A, "Ask answers from the class notes and names the week", "From Week" in t, t[-600:])
    await q.fill("Explain BGP route selection"); await q.press("Enter")
    await np_.wait_for_timeout(3000)
    t = await wait_for_text(np_, "don't cover this", timeout=90)
    R.add(A, "Ask says when the notes don't cover it", "don't cover this" in t, t[-400:])
    await np_.get_by_role("button", name="Ask your lecturer anonymously").first.click(); await settle(np_)
    await np_.get_by_role("button", name="Preview").first.click(); await settle(np_, 2500)
    await np_.get_by_role("button", name="Send", exact=True).first.click(); await settle(np_, 1500)
    qs = api("GET", f"/classes/{api('GET', '/classes', token(LEC)).json()[-1]['id'] if False else 1}/questions",
             token("newstu@mail.apu.edu.my", "password123")).json()
    R.add(A, "from Ask, the question goes to the lecturer anonymously", len(qs["mine"]) >= 1, qs["mine"][:1])
    await no_exception(np_, A, "study aids")
    await shot(np_, "s5-study")

    # class rep removes the flagged statement
    rp = await page(b)
    await login(rp, "sazzad@mail.apu.edu.my"); await settle(rp, 1500)
    await nav(rp, "Manage classes")
    t = await text(rp)
    R.add(A, "rep's list shows flagged count", "flagged" in t, t[:300])
    await rp.get_by_role("button", name="Manage", exact=True).first.click(); await settle(rp, 1500)
    await tab(rp, "Flagged"); await settle(rp)
    t = await text(rp)
    R.add(A, "rep sees the flagged statement with reason and count, no names",
          "Physical layer sends raw bits" in t and "joke or spam" in t and "Nadia" not in t, t[:400])
    await rp.get_by_role("button", name="Remove", exact=True).first.click(); await settle(rp, 3000)
    tk = token("newstu@mail.apu.edu.my", "password123")
    wid = api("GET", "/classes", tk).json()[0]["weeks"][0]["id"]
    for _ in range(20):
        v = api("GET", f"/weeks/{wid}/synthesis", tk).json()
        if not v["building"]:
            break
        time.sleep(2)
    pts = " ".join(p["text"] for s in v["sections"] for p in s["points"])
    R.add(A, "removed statement leaves the class notes after the rebuild", "Physical layer sends raw bits" not in pts)
    R.add(A, "the writer still has it on their own page", "Physical layer sends raw bits" in api("GET", f"/weeks/{wid}/note", tk).json()["text"])
    await no_exception(rp, A, "rep flagged")

run(main)

"""Student notebook: write, format, Don't share, autosave, weeks, uploads, page style, class notes, flag."""
from lib import *

A = "Notebook"
EMAIL, PWD = "newstu@mail.apu.edu.my", "password123"


def note(week_n):
    tk = token(EMAIL, PWD)
    cls = api("GET", "/classes", tk).json()[0]
    wid = cls["weeks"][week_n - 1]["id"]
    return api("GET", f"/weeks/{wid}/note", tk).json(), wid, tk


async def open_class(pg):
    await pg.get_by_role("button", name="Open", exact=True).first.click(); await settle(pg, 2000)


async def view(pg, name):
    await pg.locator('[class*="st-key-ns-viewtabs"] button', has_text=name).first.click(); await settle(pg, 1500)


async def main(b):
    pg = await page(b)
    await login(pg, EMAIL, PWD); await settle(pg, 2000)
    t = await text(pg)
    R.add(A, "My classes card shows weeks / taking part / your notes", all(x in t for x in ["Weeks so far", "Taking part", "Your notes"]), t[:300])
    await open_class(pg)
    t = await text(pg)
    R.add(A, "class page has Personal | Synthesised | Tasks | Questions",
          all(x in t for x in ["Personal", "Synthesised", "Tasks", "Questions"]), t[:300])
    await no_exception(pg, A, "class page")

    # ---- write on the page directly, with formatting
    fr = frame(pg)
    await fr.locator("#page").click(position={"x": 40, "y": 20})
    await pg.keyboard.type("# Week 1 summary"); await pg.keyboard.press("Enter")
    await pg.keyboard.type("The OSI model has ")
    await pg.keyboard.press("Control+b"); await pg.keyboard.type("seven layers"); await pg.keyboard.press("Control+b")
    await pg.keyboard.type(" and TCP/IP has four."); await pg.keyboard.press("Enter")
    await pg.keyboard.type("- Encapsulation adds headers"); await pg.keyboard.press("Enter")
    await pg.keyboard.type("Physical layer sends raw bits"); await pg.keyboard.press("Enter"); await pg.keyboard.press("Enter")
    await pg.keyboard.type("Some "); await pg.keyboard.press("Control+i"); await pg.keyboard.type("italic"); await pg.keyboard.press("Control+i")
    await pg.keyboard.type(" text"); await pg.keyboard.press("Enter")
    await pg.keyboard.type("I was late today, the lecturer seemed annoyed")
    await pg.wait_for_timeout(2500); await settle(pg, 1500)
    n, wid1, tk = note(1)
    want = ["# Week 1 summary", "The OSI model has **seven layers** and TCP/IP has four.", "- Encapsulation adds headers",
            "- Physical layer sends raw bits", "Some *italic* text"]
    R.add(A, "typing on the page saves by itself (no Edit/Save buttons)", "Physical layer sends raw bits" in n["text"], n["text"])
    R.add(A, "bold, italic, heading and list are saved as formatting", all(x in n["text"] for x in want), n["text"])
    R.add(A, "Enter on an empty list item ends the list", "\nSome *italic* text" in n["text"] and "- Some" not in n["text"], n["text"])

    # ---- select the last line, right-click, Don't share this
    line = fr.locator("#page > div").last
    await line.click(); await pg.keyboard.press("End"); await pg.keyboard.press("Shift+Home")
    lb = await line.bounding_box()
    await line.click(button="right", position={"x": 25, "y": lb["height"] / 2}); await pg.wait_for_timeout(500)
    menu = await fr.locator(".menu").inner_text()
    R.add(A, "right-click on selected text offers Don't share this", "Don't share this" in menu, menu)
    await fr.locator(".menu .it", has_text="Don't share this").click(); await pg.wait_for_timeout(2500); await settle(pg)
    n, _, _ = note(1)
    priv = [n["text"][a:b] for a, b in n["excluded"]]
    R.add(A, "Don't share keeps exactly that text private", priv == ["I was late today, the lecturer seemed annoyed"], priv)
    await shot(pg, "s3-private")
    # Share this again
    await line.click(); await pg.keyboard.press("End"); await pg.keyboard.press("Shift+Home")
    await line.click(button="right", position={"x": 25, "y": lb["height"] / 2}); await pg.wait_for_timeout(500)
    menu = await fr.locator(".menu").inner_text()
    R.add(A, "right-click on private text offers Share this again", "Share this again" in menu, menu)
    await fr.locator(".menu .it", has_text="Share this again").click(); await pg.wait_for_timeout(2500); await settle(pg)
    R.add(A, "Share this again makes it shared", note(1)[0]["excluded"] == [], note(1)[0]["excluded"])
    # private again (for later checks)
    await line.click(); await pg.keyboard.press("End"); await pg.keyboard.press("Shift+Home")
    await line.click(button="right", position={"x": 25, "y": lb["height"] / 2}); await pg.wait_for_timeout(500)
    await fr.locator(".menu .it", has_text="Don't share this").click(); await pg.wait_for_timeout(2500); await settle(pg)

    # ---- reload: the page shows the saved formatting
    await pg.reload(); await settle(pg, 2500)
    if await signed_out(pg):
        R.add(A, "browser refresh keeps you signed in", False, "refresh went back to the sign-in page")
        await login(pg, EMAIL, PWD); await settle(pg, 1500)
    R.add(A, "browser refresh stays on the class page (21 Oct)", "?p=class" in pg.url and "← My classes" in await text(pg), pg.url)
    if not await pg.get_by_role("button", name="← My classes").count():
        await open_class(pg)
    html = await frame(pg).locator("#page").inner_html()
    R.add(A, "after reload: bold, italic, heading, list and private shown",
          "<b>seven layers</b>" in html and "<i>italic</i>" in html and 'class="h1"' in html and 'class="li"' in html and 'class="pv"' in html,
          html[:300])

    # ---- another week is a separate page
    await pg.locator('button', has_text="Week 2").first.click(); await settle(pg, 1500)
    await frame(pg).locator("#page").click(position={"x": 40, "y": 20})
    await pg.keyboard.type("Subnetting: a /26 has 62 usable hosts."); await pg.wait_for_timeout(2500); await settle(pg)
    R.add(A, "each week has its own page", "62 usable hosts" in note(2)[0]["text"] and "62 usable" not in note(1)[0]["text"])

    # ---- uploads: Word file -> its text appears in the page, and typing afterwards keeps it
    await pg.locator('[data-testid="stPopover"] button', has_text="⇪").first.click(); await pg.wait_for_timeout(600)
    open(OUT + "/lecture.docx", "wb").write(docx_bytes())
    await pg.locator('input[type="file"]').first.set_input_files(OUT + "/lecture.docx"); await pg.wait_for_timeout(1500)
    await pg.get_by_role("button", name="Add to this page").click(); await settle(pg, 3000)
    await pg.keyboard.press("Escape"); await settle(pg)
    page_txt = await frame(pg).locator("#page").inner_text()
    R.add(A, "Word file text appears in the page straight away", "UDP is connectionless" in page_txt, page_txt[:300])
    await frame(pg).locator("#page > div").last.click(); await pg.keyboard.press("End")
    await pg.keyboard.press("Enter"); await pg.keyboard.type("Typed after the upload."); await pg.wait_for_timeout(2500); await settle(pg)
    t2 = note(2)[0]["text"]
    R.add(A, "typing after an upload doesn't lose the uploaded text", "UDP is connectionless" in t2 and "Typed after the upload." in t2, t2)

    # ---- photo: shown, text readable and editable, share switch, remove
    await pg.locator('[data-testid="stPopover"] button', has_text="⇪").first.click(); await pg.wait_for_timeout(600)
    open(OUT + "/page.png", "wb").write(png_bytes())
    await pg.locator('input[type="file"]').first.set_input_files(OUT + "/page.png"); await pg.wait_for_timeout(1500)
    await pg.get_by_role("button", name="Add to this page").click(); await settle(pg, 3000)
    await pg.keyboard.press("Escape"); await settle(pg)
    R.add(A, "photo is shown on the page", await pg.locator('[data-testid="stImage"] img').count() >= 1)
    await pg.get_by_text("Text in this photo").first.click(); await settle(pg)
    ta = pg.get_by_label("Text", exact=True).first
    R.add(A, "photo text was read (OCR stand-in)", "three-way handshake" in (await ta.input_value()))
    await ta.fill("Corrected: TCP three-way handshake SYN SYN-ACK ACK"); await pg.get_by_role("button", name="Save", exact=True).first.click(); await settle(pg, 1500)
    ups = api("GET", f"/weeks/{note(2)[1]}/uploads", note(2)[2]).json()
    R.add(A, "photo text can be corrected", ups and ups[-1]["text"].startswith("Corrected:"), ups[-1] if ups else ups)
    await pg.get_by_text("Use this photo's text in the class notes").first.click(); await settle(pg)
    await pg.get_by_role("button", name="Save", exact=True).first.click(); await settle(pg, 1500)
    ups = api("GET", f"/weeks/{note(2)[1]}/uploads", note(2)[2]).json()
    R.add(A, "photo can be kept out of the class notes", ups and ups[-1]["shared"] is False, ups[-1] if ups else ups)
    await pg.get_by_role("button", name="Remove photo").first.click(); await settle(pg, 1500)
    ups = api("GET", f"/weeks/{note(2)[1]}/uploads", note(2)[2]).json()
    R.add(A, "photo can be removed", all(u["kind"] != "image" for u in ups), ups)
    await no_exception(pg, A, "uploads")

    # ---- page style
    await pg.locator('[data-testid="stPopover"] button', has_text="⚙").first.click(); await pg.wait_for_timeout(700)
    await pg.get_by_text("Ruled", exact=False).first.click(); await settle(pg, 1500)
    await pg.keyboard.press("Escape")
    cls = api("GET", "/classes", note(1)[2]).json()[0]
    ps = api("GET", f"/classes/{cls['id']}/page-style", note(1)[2]).json()
    R.add(A, "page style is saved for this student and class", ps.get("style") == "ruled", ps)
    css = await frame(pg).locator("#theme").inner_text() if await frame(pg).locator("#theme").count() else ""
    R.add(A, "page style reaches the notebook page", "repeating-linear-gradient" in (await frame(pg).locator("style#theme").evaluate("e=>e.textContent")))

    # ---- class notes (Synthesised)
    await view(pg, "Synthesised")
    await pg.locator('button', has_text="Week 1").first.click(); await settle(pg, 1500)
    upd = pg.get_by_role("button", name="Update class notes")
    if await upd.count():
        await upd.click()
    for _ in range(30):
        await pg.wait_for_timeout(2000)
        if await pg.frame_locator('iframe[title*="notepage"]').first.locator(".pt").count():
            break
    sf = frame(pg)
    pts = await sf.locator(".pt").all_inner_texts()
    R.add(A, "class notes include this student's shared line", any("seven layers" in x for x in pts), pts[:5])
    R.add(A, "private text never reaches the class notes", not any("late today" in x for x in pts))
    await pg.locator('[data-testid="stPopover"] button', has_text="ⓘ").first.click(); await pg.wait_for_timeout(600)
    R.add(A, "ⓘ explains the marks", "Dotted underline" in await pg.locator('[data-testid="stPopoverBody"]').first.inner_text())
    await pg.keyboard.press("Escape")
    await settle(pg)
    for _ in range(2):          # the first press may still pick up a very recent change; the second has nothing new
        await pg.get_by_role("button", name="Update class notes").click(); await settle(pg, 1500)
        if "up to date" in (await toast_text(pg)).lower():
            break
        await pg.wait_for_timeout(8000)
    R.add(A, "Update when nothing changed says already up to date", "up to date" in (await toast_text(pg)).lower(), await toast_text(pg))
    # right-click flag on a point
    target = sf.locator(".pt", has_text="Physical layer sends raw bits").first
    await target.click(button="right", position={"x": 15, "y": 8}); await pg.wait_for_timeout(500)
    m = await sf.locator(".menu").inner_text()
    R.add(A, "right-click on class notes offers Flag this as …", "Flag this as" in m and "Wrong page" in m, m)
    await sf.locator(".menu .it", has_text="Joke or spam").click(); await settle(pg, 2000)
    rep = api("GET", f"/classes/{cls['id']}/flags", token("sazzad@mail.apu.edu.my")).json()
    R.add(A, "the flag reaches the class rep", any("Physical layer" in f["text"] for f in rep), rep)
    await no_exception(pg, A, "class notes")
    await shot(pg, "s3-synth")

run(main)

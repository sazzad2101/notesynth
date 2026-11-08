"""Sign in, create account, unknown university, join a class, request lecturer access, QR join link."""
from lib import *

A = "Accounts"


async def main(b):
    pg = await page(b)
    # wrong password
    await login(pg, "sazzad@mail.apu.edu.my", "wrongpass1")
    t = await text(pg)
    R.add(A, "wrong password is refused with a message", "Sign in" in t and ("password" in t.lower() or "wrong" in t.lower()), t[:200])
    await no_exception(pg, A, "sign-in")

    # unknown university
    await tab(pg, "Create account"); await settle(pg)
    await pg.get_by_label("University email").last.fill("someone@newuni.edu.my"); await pg.keyboard.press("Tab"); await settle(pg)
    await pg.get_by_label("Full name").first.fill("New Uni Student")
    await pg.get_by_label("Password (8+ characters)").first.fill("password123")
    await pg.get_by_role("button", name="Create account").click(); await settle(pg, 1200)
    t = await text(pg)
    R.add(A, "unregistered university is refused (and queued for the admin)", "isn't on NoteSynth" in t or "not on NoteSynth" in t or "administrator" in t, t[-300:])

    # new APU student: university chip, account created, lands on My classes
    await pg.reload(); await settle(pg, 1500)
    await landing_go(pg, "Create account")
    await tab(pg, "Create account"); await settle(pg)
    await pg.get_by_label("University email").last.fill("newstu@mail.apu.edu.my"); await pg.keyboard.press("Tab"); await settle(pg)
    R.add(A, "university detected from the email", "Asia Pacific University" in await text(pg))
    await pg.get_by_label("Full name").first.fill("Nadia Student")
    await pg.get_by_label("Password (8+ characters)").first.fill("password123")
    await pg.get_by_role("button", name="Create account").click(); await settle(pg, 2000)
    t = await text(pg)
    R.add(A, "new student lands on My classes", "My classes" in t and "Join a class" in t, t[:200])
    await no_exception(pg, A, "new student home")

    # join the demo class with its code -> waiting for approval
    lec = token("lecturer@apu.edu.my")
    code = api("GET", "/classes", lec).json()[0]["join_code"]
    await pg.get_by_placeholder("Enter the join code").fill(code)
    await pg.get_by_role("button", name="Join", exact=True).click(); await settle(pg, 1500)
    t = await text(pg)
    R.add(A, "joining with a code shows Waiting for approval", "Waiting for approval" in t or "waiting" in t.lower(), t[:300])
    await shot(pg, "s1-join-pending")

    # QR link: ?join=CODE before signing in, then create account -> request sent
    pg2 = await page(b)
    await pg2.goto(f"{UI}/?join={code}"); await settle(pg2, 2000)
    R.add(A, "QR link asks to sign in to join", code in await text(pg2))
    await tab(pg2, "Create account"); await settle(pg2)
    await pg2.get_by_label("University email").last.fill("qrstu@mail.apu.edu.my"); await pg2.keyboard.press("Tab"); await settle(pg2)
    await pg2.get_by_label("Full name").first.fill("QR Student")
    await pg2.get_by_label("Password (8+ characters)").first.fill("password123")
    await pg2.get_by_role("button", name="Create account").click(); await settle(pg2, 2500)
    tq = token("qrstu@mail.apu.edu.my", "password123")
    mine = api("GET", "/classes", tq).json()
    R.add(A, "QR link sends the join request after sign-up", any(c["your_role"] == "pending" for c in mine), mine)

    # request lecturer access
    pg3 = await page(b)
    await pg3.goto(UI); await settle(pg3, 1500)
    await landing_go(pg3, "Create account")
    await tab(pg3, "Create account"); await settle(pg3)
    await pg3.get_by_role("button", name="Request lecturer access").click(); await settle(pg3)
    await pg3.get_by_label("University email").first.fill("newlec@apu.edu.my")
    await pg3.get_by_label("Full name").first.fill("Dr. New Lecturer")
    await pg3.get_by_label("Password (8+ characters)").first.fill("password123")
    await pg3.get_by_label("School or department").first.fill("School of Computing")
    await pg3.get_by_label("Link to your staff profile").first.fill("apu.edu.my/staff/new")
    await pg3.get_by_label("Classes you teach (optional)").first.fill("CT043-3-2")
    await pg3.get_by_role("button", name="Send request").click(); await settle(pg3, 2000)
    t = await text(pg3)
    R.add(A, "lecturer request shows the waiting page", "Almost there" in t or "waiting" in t.lower(), t[:200])
    await no_exception(pg3, A, "lecturer waiting page")

run(main)

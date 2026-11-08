"""Deployed-site mode: email confirmation required before signing in."""
from lib import *
A = "Email required"
EM = "kumar@mail.apu.edu.my"

async def main(b):
    pg = await page(b)
    await pg.goto(UI); await settle(pg, 1500)
    await landing_go(pg, "Create account")
    await pg.get_by_label("University email").last.fill(EM); await pg.keyboard.press("Tab"); await settle(pg)
    await pg.get_by_label("Full name").first.fill("Kumar Raj")
    await pg.get_by_label("Password (8+ characters)").first.fill("password123")
    await pg.get_by_role("button", name="Create account").click(); await settle(pg, 2000)
    t = await text(pg)
    R.add(A, "sign-up shows Check your email (not signed in)", "Check your email" in t and EM in t and "My classes" not in t, t[:300])
    await shot(pg, "s10-check")
    href = await pg.get_by_role("link", name="open it here").last.get_attribute("href")
    await pg.get_by_role("button", name="I've confirmed it - sign in").click(); await settle(pg)
    await pg.get_by_label("University email").first.fill(EM)
    await pg.get_by_label("Password").first.fill("password123")
    await pg.get_by_role("button", name="Sign in", exact=True).click(); await settle(pg, 1500)
    t = await text(pg)
    R.add(A, "unconfirmed account can't sign in yet", "Confirm your email first" in t, t[:300])
    await pg.get_by_role("button", name="Send the confirmation link again").click(); await settle(pg, 1500)
    t = await text(pg)
    R.add(A, "Send the confirmation link again works", "new link is on its way" in t, t[:300])
    await pg.goto(href); await settle(pg, 2500)
    t = await text(pg)
    R.add(A, "the link confirms and signs in", "Your email is confirmed" in t and "My classes" in t, t[:300])
    await no_exception(pg, A, "confirmed")
run(main)

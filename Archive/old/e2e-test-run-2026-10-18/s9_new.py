"""Home page, email confirmation, forgot password, profile picture, change password."""
import glob
from lib import *

A = "Home & email"
EM = "farah@mail.apu.edu.my"


def dev_link(t):
    return None


async def link_href(pg, text="open it here"):
    loc = pg.get_by_role("link", name=text)
    return await loc.last.get_attribute("href") if await loc.count() else None


async def main(b):
    pg = await page(b)
    await pg.goto(UI); await pg.wait_for_selector(LANDING, timeout=30000); await settle(pg, 2000)
    R.add(A, "signed-out visitors see the home page", await on_landing(pg))
    fr = pg.frame_locator(LANDING).first
    body = await fr.locator("body").inner_text()
    R.add(A, "home page explains the features", all(s in body for s in ("How it works", "Features", "Your notes stay yours", "For lecturers")), body[:200])
    R.add(A, "home page has Sign in and Create account", await fr.locator("button", has_text="Sign in").count() >= 2
          and await fr.locator("button", has_text="Create account").count() >= 1)
    await no_exception(pg, A, "home page")
    await shot(pg, "s9-home")
    # buttons
    await landing_go(pg, "Sign in")
    t = await text(pg)
    R.add(A, "Sign in opens the sign-in form", "Forgot password?" in t and not await on_landing(pg), t[:200])
    await pg.get_by_role("button", name="← Back to home").click(); await settle(pg)
    R.add(A, "Back to home returns to the home page", await on_landing(pg))
    await landing_go(pg, "Create account")
    t = await text(pg)
    R.add(A, "Create account opens with the sign-up form chosen", "Full name" in t, t[:200])
    await tab(pg, "Create account")                       # clicking the open tab again keeps it open
    R.add(A, "clicking the open tab again keeps it open", "Full name" in await text(pg))
    await pg.get_by_role("button", name="← Back to home").click(); await settle(pg)
    await landing_go(pg, "Request lecturer access")
    R.add(A, "Request lecturer access link opens that form", "Request lecturer access" in await text(pg))
    await pg.get_by_role("button", name="← Back to sign in").click(); await settle(pg)
    await tab(pg, "Create account")

    # ---- sign up -> banner -> confirm with the link
    await pg.get_by_label("University email").last.fill(EM); await pg.keyboard.press("Tab"); await settle(pg)
    await pg.get_by_label("Full name").first.fill("Farah Lim")
    await pg.get_by_label("Password (8+ characters)").first.fill("password123")
    await pg.get_by_role("button", name="Create account").click(); await settle(pg, 2000)
    t = await text(pg)
    R.add(A, "after sign-up: signed in, asked to confirm the email", "My classes" in t and "Confirm your email" in t, t[:300])
    href = await link_href(pg)
    R.add(A, "testing link shown while there's no email server", bool(href and "verify=" in href), href)
    files = glob.glob(SP + "/outbox/*farah*")
    R.add(A, "the confirmation email is saved in the outbox", len(files) >= 1, files)
    if files:
        raw = open(sorted(files)[-1], "rb").read().decode("utf-8", "replace")
        R.add(A, "the email has the link and the HTML version", "verify=" in raw and "text/html" in raw)
    await pg.goto(href); await settle(pg, 2000)
    t = await text(pg)
    R.add(A, "following the link confirms the email", "Your email is confirmed" in t and "Confirm your email." not in t, t[:300])
    R.add(A, "the link is removed from the address bar", "verify=" not in pg.url, pg.url)
    await pg.goto(href); await settle(pg, 2000)
    R.add(A, "a used confirmation link says so", "expired or was already used" in await text(pg))
    await no_exception(pg, A, "after confirming")

    # ---- profile picture
    await nav(pg, "Profile & security")
    t = await text(pg)
    R.add(A, "profile shows Email confirmed", "Email confirmed" in t, t[:300])
    await pg.get_by_text("Add a profile picture").click(); await settle(pg)
    from PIL import Image
    im = Image.new("RGB", (900, 600), (60, 120, 200)); p = SP + "/face.jpg"; im.save(p)
    await pg.locator('[data-testid="stFileUploaderDropzoneInput"]').set_input_files(p); await settle(pg, 2500)
    menu = await open_me(pg)
    R.add(A, "uploaded picture shows in the profile menu", await menu.locator("img.ns-av:not(.ns-av-i)").count() == 1)
    await pg.keyboard.press("Escape"); await settle(pg)
    R.add(A, "uploaded picture shows on the profile", await pg.locator('[data-testid="stMain"] img.ns-av').count() == 1)
    tk = token(EM, "password123")
    raw = api("GET", "/me/avatar", tk)
    R.add(A, "stored as a 256x256 square", raw.status_code == 200 and Image.open(io.BytesIO(raw.content)).size == (256, 256))
    await pg.reload(); await settle(pg, 2500)
    R.add(A, "picture still there after refresh",
          await (await open_me(pg)).locator("img.ns-av:not(.ns-av-i)").count() == 1)
    await pg.keyboard.press("Escape"); await settle(pg)
    await nav(pg, "Profile & security")
    await pg.get_by_text("Change profile picture").click(); await settle(pg)
    await pg.get_by_role("button", name="Remove picture").click(); await settle(pg, 1500)
    menu = await open_me(pg)
    R.add(A, "Remove picture goes back to the person figure", await menu.locator(".ns-av-i").count() == 1
          and await menu.locator("img.ns-av:not(.ns-av-i)").count() == 0)
    await pg.keyboard.press("Escape"); await settle(pg)
    await no_exception(pg, A, "profile picture")
    await shot(pg, "s9-profile")

    # ---- change password
    await pg.get_by_text("Change password").first.click(); await settle(pg)
    await pg.get_by_label("Current password").fill("wrongwrong")
    await pg.get_by_label("New password (8+ characters)").fill("newpass456")
    await pg.get_by_label("New password again").fill("newpass456")
    await pg.get_by_role("button", name="Change password").last.click(); await settle(pg, 1500)
    R.add(A, "wrong current password is refused", "current password isn't right" in await text(pg))
    await pg.get_by_label("Current password").fill("password123")
    await pg.get_by_role("button", name="Change password").last.click(); await settle(pg, 2000)
    t = await text(pg)
    R.add(A, "password changed, still signed in here", "Password changed" in t and "Profile & security" in t, t[:300])
    R.add(A, "the old sign-in stops working elsewhere", api("GET", "/me", tk).status_code in (401, 403), api("GET", "/me", tk).text)
    await pg.reload(); await settle(pg, 2500)
    # (21 Oct: a refresh now stays on Profile & security, whose passkey text says "Sign in with Touch ID")
    R.add(A, "refresh after changing password keeps you signed in",
          not await on_landing(pg) and await pg.locator('[class*="st-key-ns-me"] [data-testid="stPopoverButton"]').count() >= 1)

    # ---- forgot password
    await sign_out(pg)
    R.add(A, "sign out shows the home page", await on_landing(pg))
    await landing_go(pg, "Sign in")
    await pg.get_by_role("button", name="Forgot password?").click(); await settle(pg)
    await pg.get_by_label("University email").fill("nobody@mail.apu.edu.my")
    await pg.get_by_role("button", name="Send reset link").click(); await settle(pg, 1500)
    t = await text(pg)
    R.add(A, "unknown email gets the same reply (no account leak)", "If there's a NoteSynth account" in t and not await link_href(pg), t[:300])
    await pg.get_by_role("button", name="Send another link").click(); await settle(pg)
    await pg.get_by_label("University email").fill(EM)
    await pg.get_by_role("button", name="Send reset link").click(); await settle(pg, 1500)
    href = await link_href(pg)
    R.add(A, "reset link sent", bool(href and "reset=" in href), href)
    await pg.goto(href); await settle(pg, 2000)
    t = await text(pg)
    R.add(A, "reset page shows which account", "Choose a new password" in t and EM in t, t[:300])
    await pg.get_by_label("New password (8+ characters)").fill("resetpass789")
    await pg.get_by_label("Type it again").fill("different789")
    await pg.get_by_role("button", name="Save new password").click(); await settle(pg)
    R.add(A, "different passwords are caught", "two passwords are different" in await text(pg))
    await pg.get_by_label("Type it again").fill("resetpass789")
    await pg.get_by_role("button", name="Save new password").click(); await settle(pg, 2000)
    t = await text(pg)
    R.add(A, "after reset: back to sign in with a message", "Password changed. Sign in" in t, t[:300])
    R.add(A, "old password no longer works", api("POST", "/auth/login", json={"email": EM, "password": "newpass456"}).status_code != 200)
    await pg.get_by_label("University email").first.fill(EM)
    await pg.get_by_label("Password").first.fill("resetpass789")
    await pg.get_by_role("button", name="Sign in", exact=True).click(); await settle(pg, 2000)
    R.add(A, "new password signs in", "My classes" in await text(pg))
    p2 = await page(b)
    await p2.goto(href); await settle(p2, 2000)
    t = await text(p2)
    R.add(A, "a reset link works only once", "expired or was already used" in t, t[:200])
    await no_exception(p2, A, "used reset link")

    # ---- phone width: home page fits
    m = await page(b, 390, 844)
    await m.goto(UI); await m.wait_for_selector(LANDING); await settle(m, 2500)
    f = [x for x in m.frames if "landing" in x.url][0]
    w = await f.evaluate("() => document.documentElement.scrollWidth")
    R.add(A, "home page fits a phone screen", w <= 390, w)

run(main)

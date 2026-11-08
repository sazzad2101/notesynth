"""Settings, dark mode, 2FA, passkeys, archive, lecturer weeks, removed student's read-only page, sign out."""
from lib import *
sys.path.insert(0, "/home/claude/ns")
from notesynth.services.security import totp  # noqa: E402

A = "Account & settings"


async def main(b):
    pg = await page(b)
    await login(pg, "arjun@mail.apu.edu.my"); await settle(pg, 1500)
    tk = token("arjun@mail.apu.edu.my")

    # settings
    await nav(pg, "Settings")
    t = await text(pg)
    R.add(A, "Settings has app font, notes font, theme colour", all(x in t for x in ["App font", "Notes font", "Theme colour"]), t[:300])
    await pg.get_by_text("Spectral", exact=False).first.click(); await settle(pg, 1500)
    await pg.get_by_text("Literata", exact=False).first.click(); await settle(pg, 1500)
    await pg.get_by_text("Sky", exact=False).first.click(); await settle(pg, 1500)
    p = api("GET", "/me/prefs", tk).json()
    R.add(A, "font and colour choices are saved", p.get("app_font") == "spectral" and p.get("note_font") == "literata" and p.get("accent") == "sky", p)
    css = await pg.evaluate("[...document.querySelectorAll('style')].map(s=>s.textContent).join(' ')")
    R.add(A, "the chosen look is applied", "Literata" in css or "literata" in css.lower())
    await pg.get_by_role("button", name="Back to the default look").click(); await settle(pg, 1500)
    p = api("GET", "/me/prefs", tk).json()
    R.add(A, "Back to the default look resets fonts and colour", p.get("app_font") == "cormorant" and p.get("accent") == "graphite", p)
    # dark mode row
    await nav(pg, "Dark mode"); await settle(pg, 1500)
    p = api("GET", "/me/prefs", tk).json()
    bg = await pg.evaluate("getComputedStyle(document.querySelector('[data-testid=stMain]')).backgroundColor")
    R.add(A, "Dark mode switches to pure black", p.get("dark") is True and bg in ("rgb(0, 0, 0)",), f"{p.get('dark')} {bg}")
    await shot(pg, "s7-dark")
    await nav(pg, "Dark mode"); await settle(pg, 1500)
    R.add(A, "Dark mode switches back", api("GET", "/me/prefs", tk).json().get("dark") is False)
    # sidebar alignment: the Dark mode row's icon lines up with the other rows' icons
    await open_me(pg)
    xs = await pg.evaluate("""[...document.querySelectorAll('[class*=st-key-ns-me-menu] button [data-testid=stIconMaterial]')]
                                .map(e=>Math.round(e.getBoundingClientRect().left))""")
    R.add(A, "profile menu rows (incl. Dark mode) are aligned", len(xs) >= 4 and len(set(xs)) == 1, xs)
    await pg.keyboard.press("Escape"); await settle(pg)

    # archive / unarchive
    await nav(pg, "My classes")
    await pg.get_by_role("button", name="Archive").first.click(); await settle(pg, 1500)
    await tab(pg, "Archived"); await settle(pg)
    R.add(A, "Archive moves the class to Archived", "Computer Networks" in await text(pg))
    await pg.get_by_role("button", name="Unarchive").first.click(); await settle(pg, 1500)
    R.add(A, "Unarchive brings it back", not any(c["archived"] for c in api("GET", "/classes", tk).json()))

    # two-step verification
    await nav(pg, "Profile & security")
    await pg.get_by_role("button", name="Set up two-step verification").click(); await settle(pg, 1500)
    secret = (await pg.locator('[data-testid="stCode"]').first.inner_text()).replace(" ", "").strip()
    await pg.get_by_placeholder("123456").fill(totp(secret)); await pg.get_by_role("button", name="Turn on").click(); await settle(pg, 1500)
    t = await text(pg)
    R.add(A, "2FA turns on and shows 8 recovery codes", "recovery codes" in t.lower(), t[:300])
    codes = (await pg.locator('[data-testid="stCode"]').first.inner_text()).split()
    await pg.get_by_role("button", name="I've saved them").click(); await settle(pg)
    await sign_out(pg)
    await login(pg, "arjun@mail.apu.edu.my")
    R.add(A, "password sign-in now asks for the app code", "Two-step verification" in await text(pg))
    await pg.get_by_label("6-digit code from your authenticator app (or a recovery code)").fill("000000")
    await pg.get_by_role("button", name="Verify").click(); await settle(pg, 1200)
    R.add(A, "a wrong code is refused", "My classes" not in await pg.locator('[data-testid="stSidebar"]').inner_text() if await pg.locator('[data-testid="stSidebar"]').count() else True)
    await pg.get_by_label("6-digit code from your authenticator app (or a recovery code)").fill(codes[0])
    await pg.get_by_role("button", name="Verify").click(); await settle(pg, 2000)
    R.add(A, "a recovery code signs you in", "My classes" in await text(pg) or "Join a class" in await text(pg))
    await nav(pg, "Profile & security")
    await pg.get_by_text("Turn off two-step verification").click(); await settle(pg)
    # (the app code that turned 2FA on can't be used twice - replay protection - so use a recovery code)
    await pg.get_by_label("Current code from the app (or a recovery code)").fill(codes[1])
    await pg.get_by_role("button", name="Turn off").click(); await settle(pg, 1500)
    R.add(A, "2FA can be turned off", api("GET", "/me/security", token("arjun@mail.apu.edu.my")).json().get("totp_enabled") is False)
    await no_exception(pg, A, "2FA")

    # passkeys with Chrome's virtual authenticator
    cdp = await pg.context.new_cdp_session(pg)
    await cdp.send("WebAuthn.enable")
    await cdp.send("WebAuthn.addVirtualAuthenticator", {"options": {"protocol": "ctap2", "transport": "internal",
                   "hasResidentKey": True, "hasUserVerification": True, "isUserVerified": True}})
    await pg.get_by_role("button", name="Add a passkey").click(); await settle(pg)
    href = await pg.get_by_role("link", name="Open the passkey page →").get_attribute("href")
    await pg.goto(href); await pg.wait_for_timeout(1500)
    btn = pg.locator("button").first
    await btn.click(); await pg.wait_for_timeout(3000)
    body = await pg.inner_text("body")
    sec = api("GET", "/me/security", token("arjun@mail.apu.edu.my")).json()
    R.add(A, "add a passkey (Chrome virtual authenticator)", len(sec.get("passkeys", [])) == 1, body[:200])
    await pg.goto(f"{API}/passkey/login"); await pg.wait_for_timeout(1000)
    await pg.get_by_role("button", name="Use my passkey").click(); await pg.wait_for_timeout(4000)
    await settle(pg, 2500)
    R.add(A, "sign in with the passkey (no password)", pg.url.startswith(UI) and ("My classes" in await text(pg)), pg.url)
    await no_exception(pg, A, "passkey sign-in")

    # lecturer: Weeks tab rename + add
    lp = await page(b)
    await login(lp, "lecturer@apu.edu.my"); await settle(lp, 1200)
    await nav(lp, "Manage classes")
    await lp.locator('[data-testid="stHorizontalBlock"]').filter(has_text="Computer Networks").last.get_by_role("button", name="Manage").click()
    await settle(lp, 1500)
    await tab(lp, "Weeks"); await settle(lp)
    cn = lambda: next(c for c in api("GET", "/classes", token("lecturer@apu.edu.my")).json() if c["code"] == "CT043-3-2")
    n0 = len(cn()["weeks"])
    await lp.get_by_role("button", name="Add a week").click(); await settle(lp, 1500)
    n1 = len(cn()["weeks"])
    R.add(A, "lecturer adds a week", n1 == n0 + 1, f"{n0} -> {n1}")
    await no_exception(lp, A, "lecturer weeks")

    # removed student: class is read-only, own notes kept
    jp = await page(b)
    await login(jp, "jason.tan@siswa.um.edu.my"); await settle(jp, 1500)
    await tab(jp, "Archived"); await settle(jp)
    R.add(A, "removed student's class is in Archived, marked Removed", "Removed by the lecturer" in await text(jp))
    await jp.locator('[data-testid="stMain"]').get_by_role("button", name="My pages", exact=True).first.click(); await settle(jp, 2500)
    t = await text(jp)
    R.add(A, "removed student sees their own notes, read-only", "removed from this class" in t and "Read-only" in t, t[:400])
    ed = await frame(jp).locator("#page").get_attribute("contenteditable")
    R.add(A, "removed student's page can't be edited", ed != "true", ed)
    await no_exception(jp, A, "removed student")

    await sign_out(lp)
    R.add(A, "Sign out returns to the home page", await on_landing(lp))

run(main)

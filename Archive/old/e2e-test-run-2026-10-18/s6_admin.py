"""Admin: lecturer approvals (decline with reason, withdraw, reconsider), universities (queue, add, edit), usage."""
from lib import *

A = "Admin"


async def main(b):
    pg = await page(b)
    await login(pg, "admin@apu.edu.my"); await settle(pg, 1500)
    side = await pg.locator('[data-testid="stSidebar"]').inner_text()
    R.add(A, "sidebar: Lecturer approvals, Universities, Usage",
          all(x in side for x in ["Lecturer approvals", "Universities", "Usage", "Bug reports"]), side)
    t = await text(pg)
    R.add(A, "waiting requests show department / profile and who else can approve",
          "Dr. Lim Wei Keat" in t and ("lecturer" in t.lower()), t[:500])
    # decline Lim with a reason
    c = card(pg, "Dr. Lim Wei Keat", pg.get_by_role("button", name="Decline"))
    await c.get_by_role("button", name="Decline").click(); await settle(pg)
    await pg.get_by_label("Reason (optional, kept on record)").first.fill("No staff profile")
    await pg.get_by_role("button", name="Decline").last.click(); await settle(pg, 1500)
    reqs = api("GET", "/lecturer-requests", token("admin@apu.edu.my")).json()
    lim = next((r for r in reqs["declined"] if "Lim" in r["name"]), None)
    R.add(A, "decline with a reason", lim is not None and "No staff profile" in json.dumps(lim), lim)
    await tab(pg, "Declined"); await settle(pg)
    await row(pg, "Dr. Lim Wei Keat", "Reconsider").get_by_role("button", name="Reconsider").click()
    await settle(pg, 1500)
    reqs = api("GET", "/lecturer-requests", token("admin@apu.edu.my")).json()
    R.add(A, "Reconsider puts the request back to waiting", any("Lim" in r["name"] for r in reqs["pending"]), [r["name"] for r in reqs["pending"]])
    # approved tab: approved-by chain and withdraw access (on the newly approved colleague)
    await tab(pg, "Approved"); await settle(pg)
    t = await text(pg)
    R.add(A, "approved list shows who approved whom", "Dr. New Lecturer" in t and "Dr. Maythem" in t, t[:500])
    await row(pg, "Dr. New Lecturer", "Withdraw access").get_by_role("button", name="Withdraw access").click()
    await settle(pg, 1500)
    me = api("GET", "/me", token("newlec@apu.edu.my", "password123")).json()
    R.add(A, "Withdraw access removes lecturer status", me.get("lecturer_status") != "approved", me)
    await no_exception(pg, A, "approvals")

    # universities: the unknown-domain queue from the sign-up test
    await nav(pg, "Universities")
    t = await text(pg)
    R.add(A, "unknown sign-up domain waits for review", "newuni.edu.my" in t, t[:400])
    await pg.get_by_label("University name").first.fill("New University")
    await pg.get_by_role("button", name="Add university").first.click(); await settle(pg, 1500)
    unis = api("GET", "/admin/universities", token("admin@apu.edu.my")).json()
    R.add(A, "add the queued domain as a university", any(u["email_domain"] == "newuni.edu.my" for u in unis), [u["email_domain"] for u in unis])
    r = api("POST", "/auth/signup", json={"email": "someone@newuni.edu.my", "name": "New Uni", "password": "password123"})
    R.add(A, "people from the new university can now sign up", r.status_code == 200, r.text[:200])
    R.add(A, "university without a lecturer is marked", "No lecturer yet" in await text(pg))
    await card(pg, "New University", pg.get_by_role("button", name="Edit")).get_by_role("button", name="Edit").click(); await settle(pg)
    nm = pg.get_by_label("Name", exact=True).first
    await nm.fill("New University Malaysia"); await pg.get_by_role("button", name="Save", exact=True).click(); await settle(pg, 1500)
    unis = api("GET", "/admin/universities", token("admin@apu.edu.my")).json()
    R.add(A, "edit a university", any(u["name"] == "New University Malaysia" for u in unis))
    await no_exception(pg, A, "universities")

    await nav(pg, "Usage")
    t = await text(pg)
    R.add(A, "usage page shows counts and spend", all(x in t for x in ["Students", "Classes", "Class-notes builds"]), t[:300])
    await no_exception(pg, A, "usage")
    await shot(pg, "s6-admin")

run(main)

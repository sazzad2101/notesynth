"""Lecturer: dashboard, colleague approval, class dashboard, student questions, manage classes, classwork."""
from lib import *

A = "Lecturer"
LEC = "lecturer@apu.edu.my"


async def main(b):
    pg = await page(b)
    await login(pg, LEC); await settle(pg, 1500)
    side = await pg.locator('[data-testid="stSidebar"]').inner_text()
    R.add(A, "sidebar: Class dashboard, Student questions, Manage classes",
          all(x in side for x in ["Class dashboard", "Student questions", "Manage classes"]) and "My notes" not in side
          and "NoteGenie" not in side, side)
    t = await text(pg)
    R.add(A, "dashboard shows class cards with students / taking part / disagreements",
          all(x in t for x in ["Students", "Taking part", "Disagreements", "Computer Networks"]), t[:400])
    R.add(A, "colleague waiting for approval appears", "Dr. New Lecturer" in t, t[:400])
    R.add(A, "outsider line on the class card", "another university" in t)
    card = pg.locator('[data-testid="stVerticalBlockBorderWrapper"]').filter(has_text="Dr. New Lecturer").last
    row = pg.locator('[data-testid="stHorizontalBlock"]').filter(has_text="Dr. New Lecturer").last
    await row.get_by_role("button", name="Approve").click(); await settle(pg, 1500)
    me = api("GET", "/me", token("newlec@apu.edu.my", "password123")).json()
    R.add(A, "approving a colleague makes them a lecturer", me.get("role") == "lecturer" and me.get("lecturer_status") == "approved", me)

    # class dashboard
    await pg.get_by_role("button", name="Open", exact=True).first.click(); await settle(pg, 2500)
    t = await text(pg)
    R.add(A, "class dashboard: taking part, weeks with notes, disagreements",
          all(x in t for x in ["Taking part", "Weeks with notes", "Disagreements", "Weeks worth checking",
                               "Where your class does not agree"]), t[:500])
    R.add(A, "class dashboard never shows names or emails", "sazzad" not in t.lower() and "@mail.apu.edu.my" not in t)
    await no_exception(pg, A, "class dashboard")
    await shot(pg, "s4-dashboard")

    # student questions: topics briefing
    await nav(pg, "Student questions"); await settle(pg, 1000)
    t = await text(pg)
    R.add(A, "questions page: waiting / topics flagged / asked this week",
          all(x in t for x in ["Waiting for you", "Topics flagged", "Asked this week"]), t[:300])
    await pg.get_by_role("button", name="Open", exact=True).first.click(); await settle(pg, 4000)
    t = await text(pg)
    R.add(A, "topics needing attention appear (3+ students)", "Hosts per subnet" in t and "Choosing UDP over TCP" in t, t[:600])
    R.add(A, "topic with fewer than 3 students is hidden", "Hubs and switches" not in t)
    R.add(A, "example questions are shown reworded", "How many usable hosts does a /26 network have?" in t)
    await pg.get_by_role("button", name="Mark as retaught").first.click(); await settle(pg, 2000)
    t2 = await text(pg)
    R.add(A, "Mark as retaught removes the topic", t2.count("Mark as retaught") == t.count("Mark as retaught") - 1, t2[:300])
    await tab(pg, "Asked anonymously"); await settle(pg)
    await no_exception(pg, A, "student questions")

    # manage classes: create a class, then end it
    await nav(pg, "Manage classes")
    await pg.get_by_role("button", name="Create a class").click(); await settle(pg)
    await pg.get_by_label("Class code").fill("TEST-101"); await pg.get_by_label("Class name").fill("Test Class")
    await pg.get_by_label("Weeks").fill("3"); await pg.get_by_label("Term").fill("Oct 2026")
    await pg.get_by_role("button", name="Create class").click(); await settle(pg, 2000)
    classes = api("GET", "/classes", token(LEC)).json()
    test = next((c for c in classes if c["code"] == "TEST-101"), None)
    R.add(A, "lecturer creates a class with its weeks", test and len(test["weeks"]) == 3, test)
    t = await text(pg)
    if "Members and access" not in t:
        await nav(pg, "Manage classes")
        await pg.locator('[data-testid="stHorizontalBlock"]').filter(has_text="Test Class").last.get_by_role("button", name="Manage").click()
        await settle(pg, 1500)
    await pg.get_by_role("button", name="End class").first.click(); await settle(pg)
    await pg.get_by_role("button", name="End class").last.click(); await settle(pg, 1500)
    test = next(c for c in api("GET", "/classes", token(LEC)).json() if c["code"] == "TEST-101")
    R.add(A, "End class makes it ended (read-only)", test["status"] == "ended", test["status"])
    await nav(pg, "Manage classes")
    await tab(pg, "Archived"); await settle(pg)
    R.add(A, "ended class moves to Archived", "Test Class" in await text(pg))

    # manage Computer Networks
    await tab(pg, "Active"); await settle(pg)
    await pg.locator('[data-testid="stHorizontalBlock"]').filter(has_text="Computer Networks").last.get_by_role("button", name="Manage").click()
    await settle(pg, 2000)
    t = await text(pg)
    R.add(A, "class page tabs: Members and access, Weeks, Classwork",
          all(x in t for x in ["Members and access", "Weeks", "Classwork"]), t[:300])
    R.add(A, "flagged notes waiting are shown as a count", "flagged note" in t, t[:600])
    cid = next(c for c in classes if c["code"] == "CT043-3-2")["id"]
    code0 = api("GET", f"/classes/{cid}/members", token(LEC)).json()["join_code"]
    await pg.get_by_role("button", name="New code").click(); await settle(pg, 1200)
    code1 = api("GET", f"/classes/{cid}/members", token(LEC)).json()["join_code"]
    R.add(A, "lecturer makes a new join code", code1 != code0)
    r = httpx.get(f"{API}/present/{code1}")
    R.add(A, "Show full screen page shows the code and a QR", r.status_code == 200 and code1 in r.text and "<svg" in r.text)
    # outsider removal with block, then unblock
    await pg.get_by_role("button", name="Remove", exact=True).first.click(); await settle(pg)
    await pg.get_by_text("Also stop them rejoining with a new code").click(); await settle(pg)
    await pg.get_by_role("button", name="Remove from class").click(); await settle(pg, 2500)
    mem = api("GET", f"/classes/{cid}/members", token(LEC)).json()
    R.add(A, "lecturer removes an outsider (and blocks them)", any(x["blocked"] for x in mem["removed"]), mem["removed"])
    tj = token("jason.tan@siswa.um.edu.my")
    R.add(A, "removed student loses access to the class notes",
          api("GET", f"/weeks/{test['weeks'][0]['id'] if False else mem['class_id'] and 1}/synthesis", tj).status_code == 403)
    R.add(A, "blocked student can't rejoin", api("POST", "/classes/join", tj, json={"join_code": code1}).status_code == 403)
    await pg.get_by_text("Removed (").click(); await settle(pg)
    await pg.get_by_role("button", name="Unblock").click(); await settle(pg, 1500)
    mem = api("GET", f"/classes/{cid}/members", token(LEC)).json()
    R.add(A, "lecturer can unblock", not any(x["blocked"] for x in mem["removed"]))
    # integrity toggle
    await pg.get_by_text("Students from other universities can ask to join").click(); await settle(pg, 1500)
    mem = api("GET", f"/classes/{cid}/members", token(LEC)).json()
    R.add(A, "lecturer switches off other universities", mem["allow_other_universities"] is False)
    pend = [p["email"] for p in mem["pending"]]
    R.add(A, "switching off declines waiting outsiders", "ravi.k@student.taylors.edu.my" not in pend, pend)
    await pg.get_by_text("Students from other universities can ask to join").click(); await settle(pg, 1500)
    await no_exception(pg, A, "members and access")

    # classwork
    await tab(pg, "Classwork"); await settle(pg)
    await pg.get_by_label("Instructions", exact=True).first.fill("Read chapter 2 before Thursday."); await pg.get_by_role("button", name="Save instructions").click()
    await settle(pg, 1500)
    await pg.get_by_label("Title", exact=True).first.fill("Subnetting worksheet"); await pg.get_by_label("Details", exact=True).first.fill("Questions 1-6.")
    await pg.get_by_text("Due date").click(); await settle(pg)
    await pg.get_by_role("button", name="Post task").click(); await settle(pg, 1500)
    tv = api("GET", f"/classes/{cid}/tasks", token(LEC)).json()
    w1 = tv["weeks"][0]
    R.add(A, "lecturer saves week instructions", w1["instructions"] == "Read chapter 2 before Thursday.", w1["instructions"])
    R.add(A, "lecturer posts a task with a due date", any(t["title"] == "Subnetting worksheet" and t["due_on"] for t in w1["tasks"]), w1["tasks"])
    await no_exception(pg, A, "classwork")
    await shot(pg, "s4-classwork")

run(main)

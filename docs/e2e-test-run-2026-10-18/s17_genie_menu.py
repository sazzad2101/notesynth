"""22 Oct: NoteGenie (chats, empty new chat, question/answer look, follow-ups) and the top-right profile menu."""
from lib import *

A = "NoteGenie & profile menu"
ME = "weijie@mail.apu.edu.my"


async def main(b):
    tk = token(ME)
    base = len(api("GET", "/me/chats", tk).json())          # the demo data may already hold "Earlier questions"
    pg = await page(b)
    await login(pg, ME)
    btn = pg.locator('[class*="st-key-ns-me"] [data-testid="stPopoverButton"]').first
    box = await btn.bounding_box()
    R.add(A, "profile picture sits at the top-right", box["x"] > 1180 and box["y"] < 60, box)
    side = await pg.locator('[data-testid="stSidebar"]').inner_text()
    R.add(A, "sidebar no longer has Dark mode / Settings / Sign out", not any(x in side for x in ["Dark mode", "Settings", "Sign out"]), side)
    menu = await open_me(pg)
    R.add(A, "no picture: the plain person figure", await menu.locator("img.ns-av-i").count() == 1)
    await shot(pg, "s17-menu")
    await pg.keyboard.press("Escape"); await settle(pg)

    await nav(pg, "NoteGenie"); await settle(pg, 1200)
    t = await text(pg)
    R.add(A, "a new chat is an empty screen with a greeting and starters",
          "What do you want to revise?" in t and "main ideas of Week 1" in t, t[:400])
    side = await pg.locator('[data-testid="stSidebar"]').inner_text()
    R.add(A, "the NoteGenie row opens: New chat, All chats", "New chat" in side and "All chats" in side, side)
    await shot(pg, "s17-empty")
    q = pg.locator('[data-testid="stChatInput"] textarea')
    await q.fill("How many layers does the OSI model have?"); await q.press("Enter")
    t = await wait_for_text(pg, "From Week", "don't cover this", timeout=90)
    R.add(A, "the question becomes a chat with an answer", "?p=genie&g=" in pg.url and "From Week" in t, t[-300:])
    R.add(A, "question bubble on the right, answer with the ✦ mark",
          await pg.locator(".ng-q").count() == 1 and await pg.locator(".ng-a").count() == 1)
    await q.fill("And what does each layer do?"); await q.press("Enter")
    await pg.wait_for_timeout(2500); await settle(pg, 1500)
    chats = api("GET", "/me/chats", tk).json()
    R.add(A, "the follow-up stays in the same chat", len(chats) == base + 1 and chats[0]["questions"] == 2, chats)
    side = await pg.locator('[data-testid="stSidebar"]').inner_text()
    R.add(A, "the chat is listed under NoteGenie by its first question", "How many layers" in side, side)
    await shot(pg, "s17-chat")
    await pg.reload(); await settle(pg, 2500)
    R.add(A, "refresh keeps the chat open", await pg.locator(".ng-q").count() == 2)
    await pg.locator('[data-testid="stSidebar"] button', has_text="New chat").first.click(); await settle(pg)
    R.add(A, "New chat starts empty again", "What do you want to revise?" in await text(pg))
    await pg.locator("button", has_text="main ideas of Week 2").first.click()
    await pg.wait_for_timeout(2500); await settle(pg, 1500)
    R.add(A, "a starter question opens a second chat", len(api("GET", "/me/chats", tk).json()) == base + 2)
    await pg.locator('[data-testid="stSidebar"] button', has_text="All chats").first.click(); await settle(pg)
    t = await text(pg)
    R.add(A, "All chats lists both", "Your chats" in t and t.count("questions") + t.count("question ·") >= 2, t[:400])
    row = pg.locator('[class*="st-key-ng-row-"]').filter(has_text="Week 2").first
    await row.get_by_role("button", name="Delete").click(); await settle(pg)
    await row.get_by_role("button", name="Yes, delete").click(); await settle(pg, 1200)
    R.add(A, "a chat can be deleted", len(api("GET", "/me/chats", tk).json()) == base + 1)
    await nav(pg, "Study aids"); await settle(pg)
    R.add(A, "Study aids no longer has an Ask tab", await pg.get_by_role("tab", name="Ask", exact=True).count() == 0)
    # dark mode look
    await nav(pg, "Dark mode"); await settle(pg, 1500)
    await nav(pg, "NoteGenie"); await settle(pg)
    await pg.locator('[data-testid="stSidebar"] button', has_text="How many layers").first.click(); await settle(pg, 1200)
    await shot(pg, "s17-chat-dark")
    await nav(pg, "Dark mode"); await settle(pg, 1500)
    await no_exception(pg, A, "end")
run(main)

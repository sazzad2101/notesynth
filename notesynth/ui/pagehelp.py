"""
The "?" button (3 Nov 2026), just above the bug button on every screen: what each feature on THIS page does,
written for whoever is looking (student, lecturer or admin). The long "this does that" lines that used to sit on
the pages themselves live here now, so the pages stay clean and the explanation is always one click away.

To change a help text: edit HELP below. Keys are (role, page) or (role, page, sub-view).
"""
import streamlit as st

# ------------------------------------------------------------------ students (class reps see the same, plus "rep")
STUDENT = {
    "classes": """**My classes**
- **Join a class:** type the join code from your lecturer or class rep. The lecturer or a class rep approves you.
- **Open** a class to write your notes for each week and read the class notes.
- **Archive** only hides a class from your list; it keeps running. **Back in Active** brings it back.
- When a lecturer **ends** a class it becomes read-only and is kept for one year. Your own notes stay yours.""",

    ("class", "personal"): """**Personal** - your own notebook page for each week
- Pick a week, click the page and write. It saves by itself.
- **Formatting:** **B** bold, *I* italic, **H** heading, **•** list - or type `# ` for a heading and `- ` for a list.
- **Keep something private:** select the text and right-click (on a phone or tablet: tap **Options**), then
  **Don't share this**. Private text stays on your page and never reaches the class notes.
- **📷 Photo** (on the page): puts a photo of your handwritten notes where your cursor is - you can also paste or
  drag one in - and you keep writing below it. **Hover** it (on a phone or tablet: **press and hold**) to see the
  text NoteSynth read from it; that text goes into the class notes by itself. **Click** it (or hold) to correct a
  misread word or remove the photo. Backspace next to a photo marks it; a second Backspace removes it.
- **⇪ Add a PDF or Word file:** its text goes into your page, where you can edit it - typed text, handwriting
  (tablet notes, scans) or both. For lecture slides you wrote on, tick **keep only what I wrote** to leave the
  printed slide text out.
- **Long files (6 pages or more):** you first choose which pages go to which week or topic (NoteSynth suggests
  ranges from headings like "Lecture 3"); only those pages are read. **Files on this page** lets you remove one.
- **⚙** changes the paper (plain, ruled, squared and more). **⋯** stops sharing the whole page, or deletes it.
- Personal remarks ("so tired today") are left out of the class notes automatically.""",

    ("class", "synth"): """**Synthesised** - the class notes for the week, combined from everyone's shared notes
- That includes the text read from photos on everyone's pages, and from PDF and Word files they added.
- Every sentence was checked against what students wrote. Nothing is added from outside, and names are never shown.
- **Yellow:** classmates' notes disagree here. Both versions are shown; NoteSynth doesn't pick a side.
- **Dotted underline:** only one student wrote this down.
- **Flag** something that isn't a real note (wrong page, a joke): select it, right-click (on a phone: tap
  **Options**), **Flag this**. Your class rep looks at it. A point that's simply wrong is a disagreement - don't flag it.
- **Drawings:** diagrams and sketches in classmates' photos and files (an anatomy diagram, a floor plan, a graph)
  appear next to the point they belong to. They're found automatically; doodles are left out. Only the drawing is
  shown, never the rest of anyone's page. **Drawn by 3 students** means three classmates drew the same thing.
  **Click a drawing** to see it bigger, look at the other students' versions, or flag it (badly cut out, not about this
  class). Your own drawing: click it and choose **Don't use my drawing** to take it out.
- The notes update by themselves; **Update class notes** checks for classmates' latest changes right now.""",

    ("class", "tasks"): """**Tasks** - what your lecturer posted for each week (readings, exercises, deadlines).
- New tasks are counted on the tab. Hand work in through your university's usual system.""",

    ("class", "questions"): """**Questions** - ask your lecturer anonymously
- Your lecturer never sees who asked. Answers come back here.
- **Reword my question** (on by default) rewrites it in plain neutral English so your writing style can't give you
  away. You see the reworded version before it's sent and can change it.
- **Answered for the whole class:** answers your lecturer gave everyone - including answers to points where the
  class notes disagree.
- A question that may contain inappropriate words is shown hidden to others (eye icon). You always see your own.
- You can delete your own question.""",

    ("class", "qol"): """**QoL (quality of learning)** - for each topic your lecturer lists, say whether you **got it** or
**still have issues**.
- It's anonymous: your lecturer only sees how many chose each answer. Change your answer any time.""",

    "notes": """**Personal notes** - your own private notes app: lists, to-dos, ideas, anything.
- They don't belong to a class: nothing here goes into class notes, study aids or search, and nobody else sees them.
- **New note** starts one; **Pin** keeps it at the top; **Find a note** searches them.
- The time on each card is when you last changed it.""",

    "search": """**Search** - one box across your classes
- **Class notes:** what everyone in a class can read.
- **My class pages:** your own pages, including the lines you keep private (only you see those) and the text read
  from your photos and files.
- **Questions:** your own anonymous questions, and answers your lecturer gave the whole class.
- Personal notes are searched in Personal notes. Choose a class and what to look in with the two boxes.""",

    "study": """**Study aids** - made from your class's checked notes only, nothing from outside the class
- **Key points:** the points that matter most for revision, each checked against the class notes. Points the class
  disagrees on are listed separately with both versions - check your slides or ask your lecturer.
- **Flashcards:** question first, answer on click. Every answer is checked against the notes.
- **Summary:** a short summary; each sentence is checked against the notes.
- Choose one week or all weeks. Got a question? Ask **NoteGenie** in the sidebar.
- There's a daily limit on AI use per account; it starts again the next day.""",

    "genie": """**NoteGenie** - answers questions from your class's checked notes only, and says which weeks it used
- **New chat** starts a conversation; follow-up questions remember the last few turns.
- Ask about a week ("What are the main ideas of Week 2?") or anything across the class.
- If the notes don't cover it, NoteGenie says so - then **Ask your lecturer anonymously**.
- Only you can see your chats. Rename or delete them from the chat's menu.
- There's a daily limit on AI use per account (it keeps NoteSynth's costs safe); it starts again the next day.""",

    "live": """**Live questions** - ask during a lecture without putting your hand up
- Questions are anonymous. Classmates can press **Me too** on a question they also want answered.
- When your lecturer marks a question answered, say whether the answer helped.
- **Pulse check:** when your lecturer asks "Got it? / Lost?", answer anonymously.
- Everything is deleted when the session ends; only counts are kept.
- **Notifications:** turn them on to be told when your lecturer starts live questions (Settings → Notifications).""",

    "rep": """**Manage classes** (class rep)
- **Join code:** give it to classmates; make a new one if it leaks. **Show full screen** shows it with a QR code.
- **Waiting to join:** approve or decline classmates who used the code.
- **Weeks / Topics:** organise the class by weeks or by topics, rename them and add new ones. Student counts are how many classmates wrote notes that week - never who.
- **Flagged:** points classmates flagged as not real notes. **Remove** rebuilds that week without it (the writer
  keeps it on their own page); **Keep** leaves it. Nobody is told who wrote or flagged it.
  Flagged **drawings** show the picture; **Remove** takes the drawing out of the class notes straight away.""",
}

LECTURER = {
    "dashboard": """**Class dashboard** - choose a class to see how it's going.""",

    ("dashboard", "detail"): """**Class dashboard** (one class)
- **Taking part:** the share of students who wrote notes in the latest week with notes.
- **Live questions:** start a session from here; students get a notification.
- **Charts:** taking part, what the class notes hold, and disagreements over the weeks. Hover a bar for the numbers.
- **Weeks worth checking:** weeks where few students contributed, or where points came from only one student - a
  point that didn't land, or a minor one.
- **Where your class does not agree:** both versions with how many students wrote each. **Answer for the whole
  class** posts your answer to every student (Questions tab → Answered for the whole class), with nobody shown as
  having asked. NoteSynth can't tell which side is right.
- You see class-wide figures and disagreements only - never students' notes, who wrote what, or who hasn't written.""",

    "questions": """**Student questions**
- **Waiting for you:** anonymous questions from students. You never see who asked. Type an answer and choose
  **This student only** or **The whole class**, then **Send answer**.
- **Report or delete:** **Report and hide** an abusive question (repeated reports pause that account's anonymous
  questions); **Restrict** stops whoever asked from asking more for 1-3 weeks (you still won't know who);
  **Delete for good** removes it.
- **Restricted askers:** each restriction with **Lift now**. **Hidden by you:** reported questions, with **Unhide**.
- **Topics needing attention:** what students keep asking NoteGenie, grouped into topics. A topic appears only when
  at least 3 different students asked; examples are reworded and carry no names. **Mark as retaught** takes it off.
- You never see any student's own NoteGenie chat.""",

    "live": """**Live questions** (lecturer)
- **Start live questions** for a class; enrolled students get a notification and can ask anonymously.
- **Show on projector** opens the questions full screen in a new tab (hidden questions stay hidden there).
- Questions are sorted by **Me too** votes. **Mark answered** asks students whether the answer helped.
- **Pulse check:** ask "Got it? / Lost?" and see the split - anonymous.
- **Restrict** stops whoever asked a question for the rest of the session or 1-3 weeks; you never learn who.
- **End live questions** deletes every question; only the counts are kept (Past sessions).""",

    "manage": """**Manage classes**
- **Create a class** with its weeks; students join with the **join code** (show it full screen with a QR code).
- **Members and access:** approve or decline students, appoint up to 3 **class reps**, remove a student (with or
  without blocking them from rejoining), and choose whether students from **other universities** may join.
- **Weeks / Topics:** choose whether the class is organised by weeks or by topics (a topic can run over several
  weeks; a class rep can change it too). Titles help students find their way. **Classwork:** post tasks with due dates.
- **QoL:** list a few sub-topics per week; students mark each "Got it" or "Still have issues", anonymously.
- **End class** makes it read-only for everyone; it's kept for one year.""",
}

ADMIN = {
    "approvals": """**Lecturer approvals**
- Each request shows the university, department, staff profile link and **View staff ID** (the photo is deleted once
  approved). **Approve** asks you to confirm first.
- Once a university has one verified lecturer, that lecturer can approve colleagues at the same university.
- **Declined** keeps the reason; **Reconsider** puts a request back under Waiting. **Withdraw access** removes lecturer
  status.""",
    "verify": """**Email verification**
- Students whose 6-digit confirmation code never arrived (some university mail systems block it). They see
  **Request manual verification** after pressing "I haven't received my code" twice.
- Each request shows the name, email, university and the student ID number they typed. **View student ID** opens the
  photo of their card - check that it matches.
- **Approve** (asks you to confirm) confirms the account: they can sign in straight away, and the photo is deleted.
  **Decline** can give a reason the student sees; they can send a new request. **Reconsider** puts a declined
  request back under Waiting.""",
    "universities": """**Universities**
- New students from universities in the world list are put in their university automatically; it appears here the
  first time someone signs up from it.
- **Needs review:** sign-ups from email domains in neither list. **Add university** lets them sign up; **Reject**
  dismisses the request.
- **Edit** renames a university or changes its email domains (a domain also covers its sub-domains).""",
    "usage": """**Usage** - counts and the total model spend, for running costs and the report.""",
    "bugs": """**Bug reports** - what people reported with the bug button, with the page they were on and their browser.""",
}

COMMON = {
    "settings": """**Settings**
- **App font**, **Notes font** and **Theme colour** change how NoteSynth looks for you; **Back to the default look**
  undoes them. Dark mode is in the menu under your picture (top-right).
- **Notifications** (students): be told when live questions start in one of your classes.
- **Drawings in class notes** (students): on by default - diagrams in your photos and files can appear in the class
  notes (only the drawing, never your page or your name). Switch it off to keep all your drawings out.""",
    "profile": """**Profile & security**
- **Profile picture:** only you see it.
- **Password:** change it here. **Two-step verification:** add an authenticator app code when signing in, and keep
  the recovery codes somewhere safe. **Passkeys:** sign in with Touch ID, your phone or a security key.
- **Confirm your email** (only if that box appears): press **Send me a code** and type the 6-digit code from the
  email. Forgot your password? Use **Forgot password?** on the sign-in page: we email a one-time link (1 hour).
- **Devices → Signed in:** every device signed in to your account - phone, tablet or computer, browser, IP address
  and its approximate place, the device's time zone, and when it was last active. **Sign out** any device you don't
  recognise (it's signed out straight away), or **Sign out all other devices**. Then change your password.
- **Devices → Failed attempts:** sign-ins to your account that didn't get through in the last 30 days, and where they
  stopped: wrong password, the robot check, wrong two-step code, stopped at two-step verification (someone had your
  password), wrong email code, or a passkey that wasn't accepted.
- When your account is signed in on a **new device**, we email you the time, IP, device and a map.""",
    "waiting": """**Lecturer access** - your request is waiting for the administrator or a verified lecturer at your
university. Add or change your staff ID photo here while you wait.""",
}


def _text(user) -> str:
    page = st.session_state.get("page") or st.session_state.get("_home_page") or ""
    if page in COMMON and page != "waiting":
        return COMMON[page]
    role = user.get("role")
    if role == "admin":
        return ADMIN.get(page, "")
    if role == "lecturer":
        if user.get("lecturer_status") != "approved":
            return COMMON["waiting"]
        if page == "dashboard" and st.session_state.get("dash_class"):
            return LECTURER[("dashboard", "detail")]
        return LECTURER.get(page, "")
    if page == "class":
        cid = st.session_state.get("class_id")
        v = st.session_state.get(f"seg-{cid}") or st.session_state.get(f"_last-seg-{cid}") or "personal"
        return STUDENT.get(("class", v), STUDENT[("class", "personal")])
    return STUDENT.get(page, "")


def help_button(user):
    """The "?" just above the bug button. Shows nothing when a page has no help text."""
    text = _text(user)
    if not text:
        return
    with st.container(key="ns-help"):
        with st.popover(":material/help:"), st.container(key="ns-helptext"):
            st.markdown(text)

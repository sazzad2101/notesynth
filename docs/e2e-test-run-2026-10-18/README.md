# End-to-end test run - 18 Oct 2026

Browser click-through of every screen (Playwright + Chromium) against the real app and API, on a fresh demo
database. DeepSeek, the NLI model and OCR were replaced by stand-ins (dev_server_with_standins.py), so this tests
the app, not the models. Plus the original design (s8). Scripts ran in the cloud workspace; paths are set for it.

Result: 133 of 133 checks passed (+3 original-design checks).


## Accounts
- PASS wrong password is refused with a message
- PASS unregistered university is refused (and queued for the admin)
- PASS university detected from the email
- PASS new student lands on My classes
- PASS joining with a code shows Waiting for approval
- PASS QR link asks to sign in to join
- PASS QR link sends the join request after sign-up
- PASS lecturer request shows the waiting page

## Class rep
- PASS rep sidebar: My classes, My notes, Search, Study aids, Manage classes
- PASS rep's class list shows what's waiting
- PASS New code makes a new join code
- PASS rep renames a week
- PASS rep adds a week
- PASS waiting list shows the new students
- PASS outsider request is marked Other university
- PASS approved student is now in the class

## Notebook
- PASS My classes card shows weeks / taking part / your notes
- PASS class page has Personal | Synthesised | Tasks | Questions
- PASS typing on the page saves by itself (no Edit/Save buttons)
- PASS bold, italic, heading and list are saved as formatting
- PASS Enter on an empty list item ends the list
- PASS right-click on selected text offers Don't share this
- PASS Don't share keeps exactly that text private
- PASS right-click on private text offers Share this again
- PASS Share this again makes it shared
- PASS after reload: bold, italic, heading, list and private shown
- PASS each week has its own page
- PASS Word file text appears in the page straight away
- PASS typing after an upload doesn't lose the uploaded text
- PASS photo is shown on the page
- PASS photo text was read (OCR stand-in)
- PASS photo text can be corrected
- PASS photo can be kept out of the class notes
- PASS photo can be removed
- PASS page style is saved for this student and class
- PASS page style reaches the notebook page
- PASS class notes include this student's shared line
- PASS private text never reaches the class notes
- PASS ⓘ explains the marks
- PASS Update when nothing changed says already up to date
- PASS right-click on class notes offers Flag this as …
- PASS the flag reaches the class rep

## Lecturer
- PASS sidebar: Class dashboard, Student questions, Manage classes
- PASS dashboard shows class cards with students / taking part / disagreements
- PASS colleague waiting for approval appears
- PASS outsider line on the class card
- PASS approving a colleague makes them a lecturer
- PASS class dashboard: taking part, weeks with notes, disagreements
- PASS class dashboard never shows names or emails
- PASS questions page: waiting / topics flagged / asked this week
- PASS topics needing attention appear (3+ students)
- PASS topic with fewer than 3 students is hidden
- PASS example questions are shown reworded
- PASS Mark as retaught removes the topic
- PASS lecturer creates a class with its weeks
- PASS End class makes it ended (read-only)
- PASS ended class moves to Archived
- PASS class page tabs: Members and access, Weeks, Classwork
- PASS flagged notes waiting are shown as a count
- PASS lecturer makes a new join code
- PASS Show full screen page shows the code and a QR
- PASS lecturer removes an outsider (and blocks them)
- PASS removed student loses access to the class notes
- PASS blocked student can't rejoin
- PASS lecturer can unblock
- PASS lecturer switches off other universities
- PASS switching off declines waiting outsiders
- PASS lecturer saves week instructions
- PASS lecturer posts a task with a due date

## Student
- PASS Tasks tab shows how many are new
- PASS student sees the week's instructions and the task
- PASS Mark as read clears the new count
- PASS question is reworded and shown before sending (editable)
- PASS sent question shows as waiting, with what you wrote
- PASS lecturer inbox shows the reworded question, no name
- PASS reported question disappears from the inbox
- PASS asker sees the answer
- PASS reported question shows as removed to its asker
- PASS whole-class answer reaches other students
- PASS My notes lists notes across classes with status
- PASS Stop sharing marks the note Not shared
- PASS Share again shares it
- PASS Delete erases the note (after confirming)
- PASS search finds class notes and my notes
- PASS search filter: my notes only
- PASS key points with how many students wrote each
- PASS flashcards are made
- PASS Show answer reveals the answer
- PASS Next goes to the next card
- PASS summary is written (checked against the key points)
- PASS Ask answers from the class notes and names the week
- PASS Ask says when the notes don't cover it
- PASS from Ask, the question goes to the lecturer anonymously
- PASS rep's list shows flagged count
- PASS rep sees the flagged statement with reason and count, no names
- PASS removed statement leaves the class notes after the rebuild
- PASS the writer still has it on their own page

## Admin
- PASS sidebar: Lecturer approvals, Universities, Usage
- PASS waiting requests show department / profile and who else can approve
- PASS decline with a reason
- PASS Reconsider puts the request back to waiting
- PASS approved list shows who approved whom
- PASS Withdraw access removes lecturer status
- PASS unknown sign-up domain waits for review
- PASS add the queued domain as a university
- PASS people from the new university can now sign up
- PASS university without a lecturer is marked
- PASS edit a university
- PASS usage page shows counts and spend

## Account & settings
- PASS Settings has app font, notes font, theme colour
- PASS font and colour choices are saved
- PASS the chosen look is applied
- PASS Back to the default look resets fonts and colour
- PASS Dark mode switches to pure black
- PASS Dark mode switches back
- PASS sidebar rows (incl. Dark mode) are aligned
- PASS Archive moves the class to Archived
- PASS Unarchive brings it back
- PASS 2FA turns on and shows 8 recovery codes
- PASS password sign-in now asks for the app code
- PASS a wrong code is refused
- PASS a recovery code signs you in
- PASS 2FA can be turned off
- PASS add a passkey (Chrome virtual authenticator)
- PASS sign in with the passkey (no password)
- PASS lecturer adds a week
- PASS removed student's class is in Archived, marked Removed
- PASS removed student sees their own notes, read-only
- PASS removed student's page can't be edited
- PASS Sign out returns to the sign-in page

## Original design
- PASS sidebar works; no Dark mode / font choices in the original design
- PASS notebook page still editable
- PASS all student pages open without errors

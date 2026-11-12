# Where I left off

**Last updated: 10 November 2026**

LATEST (11 Nov): app47 - Download Centre in the sidebar (students: my notes / class notes / Live Q&A / Ask as ONE
PDF, Word or Markdown file; lecturers: class report + numbers CSV). Live questions: pick the week/topic when starting,
type answers (important notes), sessions are saved (Past sessions + the class's new Live Q&A tab). "Questions" tab is
now "Ask". First start after this installs the Word-file library once (needs internet). RESEARCH-LOG 11 Nov (app47).

LATEST (10 Nov, newest): app46 - pages show names only; what each thing does is in the "?" (bottom-right).
Fixed: Cormorant Garamond not loading, blank Background previews, pop-ups flashing top-left. RESEARCH-LOG (app46).

LATEST (10 Nov, later): app45 - new look: liquid glass (light) / dark liquid glass (dark), a Background choice in
Settings, NoteSynth's own icons, rows and buttons instead of most cards, a sweeping light on anything loading, and a
new light-glass home page. Go back any time: double-click SWITCH-DESIGN (2 = the flat look before today); a zip of the
old interface is in Archive/design-before-liquid-glass-2026-11-10/. See RESEARCH-LOG 10 Nov (app45).

LATEST (10 Nov, latest): app44 - Download my data (Profile & security): a ZIP of everything, sent as an emailed link
only (7 days, 3 downloads); the app shows just the status. See RESEARCH-LOG 10 Nov (app44).

LATEST (10 Nov, later): app43 - Delete my account (bottom of Profile & security): emailed code -> 7 days with a red
banner and Cancel -> reminder the day before -> everything erased + a last email. Lecturers can hand a class to a
colleague (Manage classes); classes not handed over end and stay for students. See RESEARCH-LOG 10 Nov (app43).

LATEST (10 Nov): app42 - Profile & security -> Devices: every signed-in device (Phone/Tablet/Computer, browser, IP,
place, time zone, last active) with Sign out for any other device; a Failed attempts tab (wrong password, stopped at
two-step, robot check, passkey...); Sign out really ends the session; "new sign-in" email for a new device. Everyone
signs in once more after this update. See RESEARCH-LOG 10 Nov.

LATEST (9 Nov): app41 - drawn figures (anatomy diagrams, floor plans, sketches) in students' photos and PDF/Word pages
are found automatically and shown in the class notes after the point they belong to; doodles left out; "drawn by N
students"; click to enlarge / flag / switch your own off; Settings switch. Figure test first (42/42 pages right). See
RESEARCH-LOG 9 Nov. To do: check figure placement and duplicate merging on real students' photos in the pilot.

8 Nov: folder tidied - old spikes, experiments and their launchers are in `Archive/` (see Archive/README.md); old DB
backups in `data/backups/`. Everything needed to run, test and deploy stays where it was.

LATEST (6 Nov, latest): app38 - Cloudflare Turnstile "I'm not a robot" check (sign-up, lecturer request, Forgot
password; login after 3 wrong passwords). Off until CAPTCHA_* keys are in the server's .env. RESEARCH-LOG 6 Nov.

LATEST (6 Nov, later): app36 - photos sit INSIDE the page (📷 Photo / paste / drag, at the cursor); hover or hold
shows the text read from it, which goes into the class notes by itself; ⇪ is PDF/Word only. RESEARCH-LOG 6 Nov.

LATEST (6 Nov): app35 - sign-up by 6-digit emailed code (on the server), "Request manual verification" after two
resends (admin approves under Email verification), and code/reset emails show time (UTC), IP, device, approximate
location and a map. Needs the server update steps in RESEARCH-LOG 6 Nov / the deployment chat.

LATEST (5 Nov): app33 - security check. Every API route probed (no login, forged tokens, other users) and every typed
field probed for script injection: no leaks. Fixed: app reachable from the whole Wi-Fi (now this Mac only), password /
sign-up / email limits, daily AI allowance (cost cap), hidden /docs, safe signing-key fallback, a projector-page
script hole. See RESEARCH-LOG 5 Nov.

LATEST (4 Nov): app32 - handwriting + typed in one PDF/Word file, classes by weeks OR topics, long files sorted
into weeks before reading (suggested from "Lecture N"). See RESEARCH-LOG 4 Nov. To do: test with a real tablet export.

LATEST (3 Nov): app31 - lecturer answers disagreements, easier Student questions page, approval/delete confirmations,
readability (numbers, contrast, focus), home page clean-up, "?" help button. See RESEARCH-LOG 3 Nov.

LATEST (1 Nov): app27 world university list done + full system check passed (see RESEARCH-LOG 30-31 Oct).
NEXT: pilot quality testing with 2 friends (engineering, law) runs in a SEPARATE chat - plan in the project doc
`claude/pilot-testing-plan.md`. Development (fixes) stays in the development chat.

## Done today
- Spikes: GPU, NLI, embeddings, forced citations, OCR - all pass. Results: `spikes/`.
- Model chosen: DeepSeek V4.1 Flash, direct (`deepseek-flash`), for synthesis AND photo OCR (thinking off for OCR).
- Test sets frozen: `eval/corpus/v1`, `eval/corpus/v2` (v1 + personal remarks), `eval/corpus/v3` (HELD-OUT, Computer Networks, 8 students).
- Personal-remark filter + 38 unit tests (`notesynth/pipeline/personal.py`, `tests/`).
- Experiments 1, 2, 3 (`eval/runs/`). Everything explained in `docs/RESEARCH-LOG.md`.

## Headline so far
- Plain API vs pipeline: baseline adds outside material to 14% of sentences, leaks 23% of personal
  remarks, and silently "corrects" every planted mistake; pipeline 0% / 0% / keeps both versions.
- Disagreement detector (NLI + LLM confirm): 8/8 planted mistakes caught, 18/18 flags real.
- Fact-checker: NLI alone catches ~73-85% of planted sentences. E4 (17 Oct): DeepSeek check catches 96/96, withholds 0/237 real.
  E5 (subtle one-word edits): NLI 82%, DeepSeek 100%. Thinking none hid 2 real student-mistake sentences (silent correction);
  thinking low hid 0. -> DESIGN FROZEN: DeepSeek check (low) decides, disagreement safeguard, NLI logged.
- FINAL on held-out v3 (17 Oct): NoteSynth 100% coverage, 1% added (a segmenter bug, now fixed), 0% personal leaked,
  12/12 disagreements kept vs plain DeepSeek 97%, 5%, 10%, 0/12 (silently corrected all, even the majority-wrong one).
- Class integrity feature designed (interface v5, spec amendment 17 Oct).

- APP thin slice WORKS (18 Oct): sign in, classes by week, join + approval, class integrity (other universities,
  remove + block, rebuild), Personal notes with "Don't share" lines, Synthesised notes with the yellow / dotted marks.
  Double-click START-NOTESYNTH.command. Logins: lecturer@apu.edu.my, aisyah@mail.apu.edu.my ... password notesynth123.

## Next session
DONE 18 Oct: redesign (Graphite, Settings, page styles, dark switch), 2FA + passkeys, formatted notes, uploads
(photo OCR / PDF / Word), classwork + Tasks tab, anonymous questions,
Ask assistant (student "Ask" tab) + lecturer "Topics needing attention" (in "Student questions").
DONE 18 Oct (morning): Ask + topic briefing; class Overview (lecturer tab + class rep's new "Class rep" tab);
admin screens (admin@apu.edu.my: Lecturer requests, Universities, Usage) + colleague approvals on the lecturer home.
RESET-DEMO once to get the admin account, a waiting lecturer (lim.wk@apu.edu.my) and 8 sample Ask questions.
DONE 18 Oct (afternoon): interface rebuilt to match the planned design (interface v5) - see RESEARCH-LOG.
5. DONE 18 Oct: flag-and-review (students flag a point, class rep removes or keeps it). Next: deployment.
DONE 18 Oct (evening): home page (graphite, animated), confirm-email + forgot-password emails (data/outbox until a
mail server is connected - docs/EMAIL-SETUP.md), change password, profile picture.
DONE 19 Oct: Personal notes (private app, replaces My notes), no student counts in Study aids, dashboard charts,
up to 3 class reps, Live questions (+ me too, projector), restricting askers. ClassTranscript scrapped.
DONE 20 Oct: inappropriate questions hidden automatically (eye icon + warning).
DONE 21 Oct: QoL check-ins (weekly sub-topics, Got it / Still have issues), live pulse check, answered live questions rated by students.
Parked: home-page nav bar (tester wanted real pages; idea: make Privacy and For lecturers real pages).
4. Deployment (VPS + PostgreSQL + domain; passkeys need the real domain; email = SMTP lines in .env), then UAT with friends.

## One-click scripts (double-click in Finder)
RUN-SPIKES, COMPARE-MODELS, SETUP-DEEPSEEK, OCR-BAKEOFF, RUN-EXPERIMENT-1/2/3/4/5, RUN-FINAL-EVALUATION, START-NOTESYNTH, RESET-DEMO, RUN-TESTS (.command)

## 21 Oct (evening) - friend-test fixes DONE
14 fixes (fonts/dark text, Safari heading/list, * formatting, Don't share colour + share again word by word,
refresh + browser Back, Other-weeks banner, QoL closed weeks on the dashboard, question search, dark colours,
Back to default, hide again, Lift now / Unhide). Details: docs/RESEARCH-LOG.md. 201 tests, 240 browser checks pass.
Still parked: home page nav bar (Privacy / For lecturers pages); deployment.

Note (21 Oct): an experimental Bangla copy lives in ../notesynth-bangla (worked on in a separate chat). This folder stays the FYP version.

## 22 Oct - DONE: bug button, deleting questions, study aids for small classes, NoteGenie chats, profile menu (top-right)
Details in docs/RESEARCH-LOG.md. 209 tests pass.

## 29 Oct - DONE: notifications when live questions start + red dot + Start on the class dashboard
To check on a real browser: Settings -> Notifications -> Turn on, then start live questions from another account.

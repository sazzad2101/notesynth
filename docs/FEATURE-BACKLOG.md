# NoteSynth - feature backlog (ideas logged, NOT built yet)

Logged 18 October 2026 from Sazzad's ideas. **Items 1, 3 and 4 were built on 19 October 2026** (see RESEARCH-LOG);
the notes below are kept as the design record. Item 2 was scrapped. Each needs a short spec amendment
before it is built (like spec-amendments-2026-10-15 / -17).

## Current state these build on
- One class rep per class (`classes.rep_id`, set by the lecturer).
- Anonymous questions to the lecturer (`services/questions.py`): reworded by DeepSeek so writing style can't
  identify the student; the lecturer never sees the asker; "Report" hides a question; after 3 reported
  questions an account's anonymous questions are paused (no time limit, no lecturer choice).

---

## 1. More than one class rep (redundancy) - BUILT 19 Oct
**Idea:** a class can have several reps, so the class keeps running if one is sick or absent.
**Notes / decisions to make:**
- Replace `classes.rep_id` with a rep flag on the membership; the lecturer appoints and removes reps.
- Suggested limit: up to 3 reps per class.
- All reps have equal powers (approve joins, add weeks, review flags, turn Live Questions on/off).
- Show the class who the reps are (already shown for one rep).
**Size:** small (about a day, including tests).

## 2. ClassTranscript - SCRAPPED (18 Oct 2026)
Recording + transcribing the lecture was dropped by Sazzad (consent, a new speech-to-text engine, and it
would change what the class notes are based on). Not planned.

## 3. Live Questions (during the physical class) - BUILT 19 Oct
**Decision 19 Oct:** a separate sidebar section ("Live questions") for students, reps and lecturers, plus a
"Live now" banner on the class page - not inside the class's Questions tab.
**Idea:** while the lecturer teaches, students send questions in real time from their phones/laptops.
- Lives under the class's Questions area.
- The lecturer (or a class rep) turns a session on and off during their lecture.
- Anonymous, like the existing questions.
- The lecturer's screen only shows the questions - no answering/typing box.
- Questions are stored only during the session and deleted when it ends.
**Notes / decisions to make:**
- Streamlit isn't real-time: the lecturer's view refreshes every few seconds (polling). Fine for a classroom.
- Auto-end a session after e.g. 3 hours in case nobody turns it off; one session per class at a time.
- Rewording (DeepSeek) adds a few seconds per question - make it optional for live questions or skip it.
- Rate limit per student (e.g. one question every 30 seconds) to stop flooding.
- Deleted at session end: keep only counts (how many questions, how many students) for the dashboard and the
  report - no text. The asker link is kept only while the session is running (needed for item 4).
- **"Me too" votes - agreed (18 Oct):** students can +1 a live question; the lecturer's list is sorted by votes so the
  most-wanted questions rise to the top. Votes are anonymous; a student can vote once per question.
- A full-screen "projector" view of live questions, like the join-code page.
**Size:** medium (3-5 days).

## 4. Restrict a student who asks inappropriate questions - BUILT 19 Oct
**Idea:** the system knows who asked (the lecturer doesn't). The lecturer can restrict the asker of a
question:
- for this live session only (Live Questions only), or
- for 1, 2 or 3 weeks (both regular and Live Questions).
**Notes / decisions to make:**
- The lecturer acts on the *question* ("Restrict whoever asked this"); the system applies it to the account.
  The lecturer still never learns who it was - anonymity holds.
- Only the lecturer can restrict, not class reps (reps are classmates; they shouldn't be able to silence peers).
- The restricted student sees "You can't ask questions until <date>" (or "for the rest of this session").
- Replaces/extends the current automatic pause after 3 reports; keep the automatic pause as a backstop.
- Small anonymity risk in a live room: if only a few students are asking, a restriction can hint who it was.
  Accept and note it.
**Size:** small to medium (1-2 days), easiest built together with item 3.

---

## Suggested order
1 (multiple reps) -> 4 (restrictions on existing questions) -> 3 (Live Questions with "me too" votes,
+ session restriction). Item 2 is scrapped.
None of these are research contributions; schedule them so user testing and the report keep their time.


---

## Added 21 Oct 2026 - BUILT the same day
### 5. QoL (quality of learning)
The lecturer lists sub-topics per week (Manage classes → QoL). Students see them in the class's **QoL** tab and mark
each "Got it" / "Still have issues" - anonymous, changeable any time. Weeks open on a schedule (week 1 date + time,
then every 7 days, Malaysia time) or by hand ("Open now" / "Hide again"), so nobody marks a topic before it's taught.
The lecturer's dashboard shows a "Quality of learning" chart per week (got it / still have issues / not answered)
and the topics with most issues. Counts only, never names.
### 6. Live questions: pulse check + "did the answer help?"
- **Pulse check:** the lecturer presses "Ask now" → students get "Did you get that? Got it / Lost" (anonymous,
  changeable while open); the lecturer sees the split live (also on the projector); Close keeps the result for the
  session.
- **Answered:** the lecturer marks a live question "answered" (answered aloud in class - no typed answers, no FAQ).
  Students can then say "Got it" / "Still unsure"; the lecturer sees the counts. All deleted when the session ends.

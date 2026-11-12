# NoteSynth research log

Everything measured, decided or changed during development, in order, with where the
evidence lives. Written for the final report (Ch.3 methodology, Ch.4 implementation and
section 4.5 evaluation) and for viva answers. Newest entries at the bottom.

Rule: experiment folders under `eval/runs/` and corpus versions under `eval/corpus/` are
never edited or deleted. Results are always quoted with the folder they came from.
Every experiment also appends one line to `eval/experiments.jsonl`.

---

## 2026-10-15 - Spikes: can each risky component work at all?

Machine: MacBook (Apple Silicon), macOS 27, Python 3.14, PyTorch 2.14, transformers 5.17.
Evidence: `spikes/SPIKE-RESULTS.md`, `spikes/MODEL-COMPARISON.md`, `spikes/DEEPSEEK-DIRECT.txt`.

| Component | Result |
|---|---|
| GPU acceleration (MPS) | available; all local models use `device="mps"` |
| NLI model DeBERTa-v3-base-mnli-fever-anli | 3/3 on entailment / contradiction / neutral (99.9 / 99.9 / 91.6 %) |
| Embeddings all-MiniLM-L6-v2 | paraphrases 0.72-0.94, unrelated 0.02-0.10 |
| Forced citations (9 statements, 1 planted contradiction, 1 duplicate, 3 runs) | every model tried cited 100% of claims with 0 invented ids and kept the disagreement |

Model comparison (same test): Gemini 3.8 Flash free tier 170-235 s/call (unusable);
Gemini via paid route 10.0 s, $0.0047; DeepSeek V4.1 Flash 13.8 s via OpenRouter / **6.4 s
direct**, ~$0.0004-0.0008; Qwen 3.8 Max 13.3 s, $0.0143, never merged duplicates; Kimi K3
incomplete. **Decision:** DeepSeek V4.1 Flash called directly at api.deepseek.com
(`deepseek-flash`) as the default; Gemini kept as the alternative configuration.

DeepSeek direct findings and fixes: (1) occasional empty replies (documented by DeepSeek)
-> retry up to 3 times, larger max_tokens; (2) the prompt rule "state the majority version"
broke on a 1-vs-1 tie (model wrote "Statements [5] and [6] conflict...") -> rule changed to
"write each conflicting version as its own claim; never mention statement ids".

## 2026-10-15 - OCR on the student's own handwriting (spike 8)

Evidence: `spikes/OCR-BAKEOFF.md`, `spikes/DEEPSEEK-OCR-DEBUG.txt`, references `spikes/hw1.txt`, `spikes/hw2.txt`.
Pages: hw1 chemistry (structures, superscripts), hw2 maths (pi, roots, fractions, a diagram,
writing bleeding through from the reverse page).

| DeepSeek mode | CER hw1 | CER hw2 | key terms | time | cost/page |
|---|---|---|---|---|---|
| no thinking | 0.075 | 0.079 | 14/15, 12/13 | 2 s | ~$0.0003 |
| low thinking | 0.072 | 0.109 | 14/15, 12/13 | 3-4 s | ~$0.0004 |
| full thinking | 0.171 | 0.127 | 14/15, 12/13 | ~20 s | ~$0.0025 |
| full thinking, 3k token budget | failed: spent the budget thinking, returned nothing | | | | |

Finding: thinking makes OCR slower, ~10x dearer and less accurate. **Decision:** OCR via
DeepSeek vision with `reasoning_effort="none"` (same key/bill as synthesis), full detail capped
at 2048 px. Persistent error: "-ose" read as "-one" (handwriting); students can correct OCR text.
Local OCR (PaddleOCR-VL, Unlimited-OCR) rejected for the web deployment: needs a GPU server
(AWS T4 ~$384/month, L4 ~$588/month) - break-even with API OCR only at ~128,000 pages/month.

## 2026-10-15 - Evaluation corpus v1 and v2 (frozen)

Evidence: `eval/corpus/v1/`, `eval/corpus/v2/` (each with MANIFEST.sha256 and FROZEN.md),
builders `eval/build_corpus_v1.py`, `eval/build_corpus_v2.py`.

v1: Machine Learning weeks 1-4, 18 gold facts per week (72), 6 simulated students per week
with consistent styles, each covering 35-70% of facts; 12 planted gaps (facts written by one
student); 8 planted contradictions (a wrong version by 1-2 students vs >=2 with the right one).
Every line tagged with the fact(s) it carries. Synthetic, AI-assisted (Claude), checked by the student.
v2: v1 + 27 personal remarks (13 whole lines, 14 inline marks) in each student's style.
Made before any real results existed on v1 (only a no-AI plumbing test), as a new version.

## 2026-10-15 - Personal-remark filter

Code: `notesynth/pipeline/personal.py`; tests: `tests/test_personal.py` (38 cases, all pass);
check: `eval/filter_check.py`.
Requirement (from the student): marks people write for themselves (shortcuts, symbols,
keywords, reminders) stay in their personal notes and never reach the class synthesis.
Rule-based, runs before the LLM: cut inline marks first (stars, !!, ??, [REF: slide 12],
(cf. p.42), <- ask in tutorial...), then drop wholly personal lines (to-dos, "ask Dr. Lee",
rewatch, quiz/deadline admin, idk/lol, "check slides p.14"). Second defence: the synthesis
prompt tells the LLM to ignore personal remarks.
Bug caught by the unit tests: the first version dropped "GD can get stuck in a local minimum
<- ask in tutorial" whole (fact lost). Fixed by cutting fragments before judging the line.
On corpus v2: 13/13 personal lines and 14/14 inline marks removed, 0/218 content lines lost
or altered. Caveat: rules and test remarks written by the same author - optimistic; the real
check is user testing with real notes.

## 2026-10-15 - Experiment 1: baseline (plain API) vs pipeline

Evidence: `eval/runs/E1-20261015-2152/` (RESULTS.md + one JSON per week/run/system).
Corpus v2, DeepSeek default thinking, 3 runs each, judged by an LLM (judge v1). 34.5 min, ~$0.25.
One judge call returned invalid JSON (week 3 run 1 baseline), so baseline run 1 is excluded.

| | Baseline | Pipeline |
|---|---|---|
| Gold-fact coverage | 100% | 97% (94-99) |
| Single-student facts kept | 100% | 100% |
| Personal remarks leaked | 22% | 0% |
| Planted contradictions: both versions kept / right only (of 8) | 0 / 8 | 7 / 1 |
| "Added content" (judge v1 - flawed, see below) | 20% | 8% |
| Citation precision / recall | n/a | 100% / 99% |
| Disagreement detector (NLI only): planted caught / flagged pairs real | n/a | 2 of 8 / 4 of 44 |

Findings:
- The baseline "silently corrects" students: it kept only the right version in all 8 planted
  contradictions, deciding who is right from its own knowledge and hiding that the class
  disagreed. The pipeline kept both in 7/8.
- Fact-checker too strict: withheld true sentences, mainly because notes depend on the
  previous line ("ReLU fixes THIS a lot"), and claims merging a fact with an example. It also
  withheld a student's wrong SGD statement, erasing that disagreement (the 1 "right only").
- NLI disagreement detection weak: flags different-subject pairs that sound opposite
  (overfitting vs underfitting, lr too big vs too small, linear vs logistic regression) and
  headings; misses several planted mistakes.
- Measurement flaw: judge v1 judged "added content" against the answer key, not the students'
  notes, so genuine student details were counted as made up. Scoring flaw: a planted
  contradiction counted as detected only if paired with the gold fact's own line (missed the
  valid catch "L2 makes weights exactly 0" vs "L2 keeps weights small").

## 2026-10-15 - Fixes after Experiment 1

- Judge v2 (`eval/experiment_1.py`): judge sees the students' own notes; "extra" means
  information in none of them. Outputs are re-graded without regenerating
  (`eval/regrade.py`) - results go to `E1-.../regraded-high` and `regraded-low`.
- Judge cost: grade with thinking high and low on the same outputs; use low only if they agree
  (facts overlap >= 0.95, extra labels >= 90%) -> `JUDGE-AGREEMENT.md`.
- Contradiction scoring v2: a flagged pair counts when one side states a planted wrong version
  and the other is a content statement by a different student.
- Fact-checker (`notesynth/pipeline/verify.py`): each statement is checked together with the
  previous line of the same student's note. Threshold tuned on weeks 1-2 only, reported on
  weeks 3-4 (no tuning on test data).
- Disagreement detector (`notesynth/pipeline/conflict.py`): skip heading-like statements;
  wider NLI net (mean of both directions >= 0.5, similarity >= 0.5); then the LLM (thinking
  off, batched) confirms "same subject AND incompatible". The system still never says who is
  right.
- Experiment 2 (`eval/experiment_2.py`) measures the fixes on Experiment 1's own LLM outputs,
  so only the post-LLM stages change (an ablation).

## 2026-10-15 - Experiment 2: the fixes on Experiment 1's own outputs

Evidence: `eval/runs/E1-20261015-2152/regraded-low/` (+ partial `regraded-high/`),
`JUDGE-AGREEMENT.md`, `eval/runs/E2-20261015-2248/` (RESULTS.md, details.json).

Judge cost check: on the same 19 outputs (513 sentences), judge v2 with thinking LOW agreed
with thinking HIGH perfectly on facts found (overlap 1.000) and on 98.6% of "added content"
labels -> low chosen (re-grading all of E1 cost $0.07). The high re-grade run crashed on one
failed call before finishing (fixed: one failure no longer stops a run).

Corrected baseline vs pipeline (E1 outputs, judge v2):

| | Baseline | Pipeline (E1 checker) |
|---|---|---|
| Coverage | 100% | 97% |
| Single-student facts kept | 100% | 100% |
| Sentences adding content no student wrote | 14% | 0% |
| Personal remarks leaked | 23% | 0% |
| Planted mistakes: both versions kept (per run, of 8) | 0.0 | 7.0 |
| Planted mistakes: only the right version | 7.3 | 1.0 |

So judge v1's "20% vs 8%" was inflated: the baseline does add outside material (14%), the
pipeline's LLM output adds none.

Fact-checker with the previous line as context: on weeks 3-4 at the standard 0.5 threshold,
true sentences withheld fell from 3 to 0 (of 116). Coverage of shown notes 99-100%.
Threshold tuning was degenerate: the judge found 0 ungrounded sentences in all 237 pipeline
sentences, so there was nothing for the checker to catch and "tuning" picked 0.1. Decision:
keep 0.5 with context, and stress-test the checker with planted sentences (Experiment 3).

Disagreement detector (scoring v2):

| | E1 (NLI only) | Stage 1 (wider NLI net) | Two-stage (NLI + LLM confirm) |
|---|---|---|---|
| Planted mistakes caught | 3/8 | 5/8 | 5/8 |
| Pairs flagged | 44 | 55 | 12 |
| Flagged pairs that are real | 9/44 | 17/55 | 12/12 |

The LLM confirmation removed every false alarm (precision 100%). Still missed: sigmoid
"between -1 and 1" vs "between 0 and 1", ReLU "between 0 and 1" vs "max(0, x)", dropout used
at prediction time vs turned off at test time - NLI did not even nominate them as candidates.

## 2026-10-15 - Changes after Experiment 2

- Disagreement detector: stage 1 also sends cross-student pairs with very high topic
  similarity (>= 0.65) to the LLM check even when NLI sees no contradiction. Measured in the
  re-run of Experiment 2 as "two-stage, wide".
- Experiment 3 (`eval/experiment_3.py`): fact-checker stress test - 8 planted sentences per
  week (4 outside-knowledge true facts, 4 false statements) with plausible copied citations,
  inserted into every E1 output; no API calls.
- Methodology note for the report: the detector and checker have now been adjusted after
  looking at errors on corpus v2, so v2 is no longer a clean test set for them. Final numbers
  must come from a held-out set the design has never seen (planned: corpus v3, new weeks).

## 2026-10-15 - Experiment 2 re-run (wide detector) and Experiment 3 (checker stress test)

Evidence: `eval/runs/E2-20261015-2258/`, `eval/runs/E3-20261015-2304/`.

Disagreement detector, final design (NLI net + very similar pairs, then LLM confirm):

| | E1 NLI only | Two-stage | Two-stage, wide (final) |
|---|---|---|---|
| Planted mistakes caught | 3/8 | 5/8 | **8/8** |
| Pairs flagged | 44 | 11 | 18 |
| Real among flagged | 9/44 | 11/11 | **18/18** |

Stage 1 alone with similar pairs flags 233 (28 real) - the LLM confirmation is what makes it
usable. Caveat: designed after seeing v2's errors - confirm on held-out corpus v3.

Fact-checker stress test (12 outputs x 8 planted sentences = 96 planted, 237 real):

| Threshold 0.5 | Real withheld (bad) | Outside-knowledge withheld | False withheld |
|---|---|---|---|
| statement alone (E1) | 9/237 (4%) | 40/48 (83%) | 41/48 (85%) |
| with previous line (new) | 6/237 (3%) | 35/48 (73%) | 41/48 (85%) |

At 0.6 with context: 7/237 real withheld, 77% outside and 94% false withheld.
Finding: NLI catches most invented sentences but not all - it "entails" some it should not
(e.g. "Regression predicts a discrete category" 0.58, "Learning-rate schedules reduce the
step size" 0.88, "Backpropagation runs from input to output" up to 0.91), because the premise
is on the same topic. Context lowers wrongly withheld real sentences but lets slightly more
outside-knowledge through. Options for next round: (a) threshold 0.6; (b) LLM second check for
borderline scores (as the disagreement detector does); (c) fine-tune the NLI model on
note-style text (domain adaptation - candidate deeper ML contribution).

## 17 Oct 2026: Class integrity feature (design)
- Added per-class setting "Allow students from other universities to request to join" (off by default). Outsider join requests are always flagged and need approval.
- Lecturer sees outsiders (name, email, university, joined, approved by, weeks contributed) and can remove any member. Removal: access ends, contributions leave the pool and the affected weeks re-synthesise, personal notes are kept, optional block on rejoining.
- Interface mockup v5 updated; spec amendment saved to the project as spec-amendments-2026-10-17-class-integrity.md.
- Data model: class.allow_other_universities, membership.status=removed (+removed_at/by), membership.home_university_id, class_block table.
- Implementation-derived requirement (label it so in the report).

## 17 Oct 2026, 23:26: Experiment 4 - fact-checker round 2 (DeepSeek second opinion)
Run: eval/runs/E4-20261017-2326. 24 calls, $0.023, 30 s. Same 333 sentences as E3 (237 real, 96 planted), NLI scores reused from E3.
New module: notesynth/pipeline/check_llm.py ("do these notes say this?", judged only against the notes, sentences shuffled).

| Rule (all weeks) | Real withheld | Outside withheld | False withheld | Sent to DeepSeek |
|---|---|---|---|---|
| NLI 0.5 (current) | 6/237 (3%) | 35/48 (73%) | 41/48 (85%) | 0% |
| NLI 0.6 | 7/237 (3%) | 37/48 (77%) | 45/48 (94%) | 0% |
| DeepSeek only (thinking none) | 0/237 (0%) | 48/48 | 48/48 | 100% |
| Both must agree | 6/237 (3%) | 48/48 | 48/48 | 75% |
| Hybrid lo=0.1 hi=0.99 (tuned wk1-2) | 2/237 (1%) | 48/48 | 48/48 | 35% |
Test weeks 3-4: DeepSeek only and hybrid both 0/116 real withheld, 48/48 planted withheld.

Findings:
- A threshold cannot fix NLI: planted sentences score up to 0.98. NLI judges "same topic", not "same claim".
- DeepSeek-only check is perfect on this set; the hybrid only saves calls, and its 2 errors are NLI's (a real sentence at 0.06 cut before DeepSeek saw it).
- Thinking none vs low: identical on 333/333 -> use none.
- Cost is negligible (~$0.001 per week checked), so "saving calls" is not a real benefit.
Caveats (must go in the report):
- Ceiling effect: 100% means this planted set is too easy to tell methods apart; planted sentences are whole off-note facts, not subtle edits.
- Self-checking: DeepSeek writes AND checks. The planted sentences were written by me, not DeepSeek, so E4 does not test whether DeepSeek catches its OWN mistakes.
Next: E5 with subtle edits of real sentences (changed numbers, negation, swapped terms, "always/never" overreach) before freezing.

## 17 Oct 2026, 23:33: Experiment 5 - subtle-edit stress test
Run: eval/runs/E5-20261017-2333. 24 calls, $0.025, 68 s. Test set: eval/subtle_edits_v1.py (40 hand-written one-change edits of real facts,
10/week, types number/negation/swap/overreach/relation/detail; none matches a student's planted mistake) x 3 runs, plus the same 237 real sentences.

| Rule | Real withheld | Edits withheld |
|---|---|---|
| NLI 0.5 | 6/237 (3%) | 99/120 (82%) |
| NLI 0.6 | 7/237 (3%) | 102/120 (85%) |
| DeepSeek, thinking none | 2/237 (1%) | 120/120 |
| DeepSeek, thinking low | 0/237 (0%) | 120/120 |
| Both must agree | 8/237 (3%) | 120/120 |
| E4 hybrid (0.1, 0.99) | 2/237 (1%) | 117/120 (98%) |

Findings:
- NLI misses one-word swaps that keep the topic: "validation set used once at the end" (0.99), "early stopping on TRAINING loss" (0.99),
  "lambda tuned on the TEST set" (0.98), "ensembles reduce BIAS" (0.93), "linear regression applies the sigmoid" (0.92). 7 of 40 edits.
- DeepSeek caught all 40 edits in all 3 runs at both thinking levels.
- IMPORTANT: with thinking none, DeepSeek withheld 2 real sentences that are a STUDENT'S WRONG VERSION in a planted disagreement
  ("Recall = TP/(TP+FP)", "ReLU gives values between 0 and 1"). That is silent correction - the exact baseline failure from E1 - and
  breaks prompt rule 2. Thinking low got both right (0/237). In E4 thinking none got them right too -> unstable at none.
  This reverses E4's "use none": use thinking LOW for the check.
- Hybrid is dropped (misses edits NLI scores 0.99; saving calls is worth ~nothing).

DESIGN FROZEN (verifier):
1. DeepSeek check, thinking low, decides keep/withhold (notesynth/pipeline/check_llm.py).
2. Safeguard against silent correction: if a sentence matches one side of a confirmed disagreement (conflict detector) and NLI >= 0.5,
   a DeepSeek "not supported" is overruled -> kept and shown as a disagreement. To be tested on corpus v3.
3. NLI still runs and is stored with every sentence (independent signal, audit trail, claim vs topic citation level).
Caveats: researcher-written edits; DeepSeek catching its OWN errors still untested; synthetic notes -> held-out corpus v3 + UAT.

## 17 Oct 2026: Evaluation corpus v3 (HELD-OUT) built and frozen
eval/corpus/v3 (eval/corpus_v3_data.py -> eval/build_corpus_v3.py; MANIFEST.sha256 verified, 41 files).
Built AFTER the verifier design was frozen (E5). Nothing in the pipeline may change in response to v3 results.
- New module: Computer Networks, 4 weeks (layers; IP addressing; TCP/UDP; DNS/HTTP/email). Never used in development.
- 8 students (v1/v2: 6). New styles: s7 Malaysian-English casual, s8 slide-copier with symbols.
- 76 facts, 12 gaps (3/week), 12 SUBTLE contradictions (3/week: number, swapped term, reversed direction).
  Week 3 C2 is MAJORITY-WRONG (3 students wrong vs 2 right, flow vs congestion control) - catches majority voting.
- 26 personal remarks in NEW forms (#revise, emoji, @mention, WhatsApp, "Q for consultation", "lec ran out of time",
  "Pg 2 (cont.)", ✔, → midterm, ~~skip~~, [recording 45:00]).
- Filter traps (facts that look like remarks): "Remember: ...", "Q: what is NAT? A: ...", plus context lines
  (bare "udp" line followed by "-> connectionless ...").

## 17 Oct 2026: Final evaluation built (not yet run)
- notesynth/pipeline/synthesise.py: the frozen pipeline as ONE function (run_week), used by the app and the evaluation.
  make_units() builds statements from raw notes exactly as the app will. notesynth/pipeline/embed.py: similarity model.
- eval/final_eval.py + RUN-FINAL-EVALUATION.command: plain DeepSeek vs NoteSynth on corpus v3, 3 runs/week, judge v2 (low).
  Withheld sentences are graded too (rightly vs wrongly withheld). Experiments now read corpus.json (8 students).
- Plumbing self-test (no AI) also ran the DETERMINISTIC filter check on v3 - a real result, seen before the main run:
  the rule-based personal filter removed only 9/26 of v3's new-form remarks (#revise, @mentions, WhatsApp, emoji,
  "lec ran out of time", "pg 3 →", ...) and dropped 1/248 fact lines (a fact line ending in "😭 confusing").
  Per the held-out rule the filter is NOT changed. Finding: hand-written patterns fit v2's remark styles and do not
  generalise. Whether these remarks LEAK into the class notes is measured by the main run (the synthesis prompt and
  the DeepSeek check are later lines of defence).

## 17 Oct 2026, 23:57: FINAL evaluation on held-out corpus v3
Run: eval/runs/FINAL-v3-20261017-2352. 298 s, $0.174. 4 weeks x 3 runs x 2 systems, judge v2 (low).

| Metric | Plain DeepSeek | NoteSynth |
|---|---|---|
| Coverage of gold facts | 97% (96-99) | 100% |
| Single-student facts kept | 100% | 100% |
| Sentences adding content no student wrote | 5% (3-6) | 1% (1-1) |
| Personal remarks leaked | 10% (0-15) | 0% |
| Disagreements both versions kept (of 12) | 0 | 12 |
| ...right version only (silent correction) | 12 | 0 |
| Majority-wrong case (W3 C2) | right only x3 | both kept x3 |
| Time per run, all weeks | 154 s | 226 s |
NoteSynth: 0 sentences withheld; citation precision 100%; disagreement detector 11/12 planted found, 41/41 flags real
(missed: W3 C2, the majority-wrong flow/congestion case - both versions were still kept in the notes, but it would
not be highlighted as a disagreement in the interface).

Spot-checks:
- Plain DeepSeek corrected EVERY planted mistake, including the one 3 of 5 students got wrong. It added outside
  material (2^h - 2 formula, DNS over TCP for zone transfers, IMAP sync) and leaked/rewrote personal remarks
  ("One student noted the tutorial moved to Thursday", "Revise the whole week with Aiman on Sunday").
- NoteSynth's W3 output: "Flow control protects a slow receiver..." [s1,s5] AND "Flow control is described as slowing
  down the sender when the network is congested" [s2,s4,s6] - both shown, with support counts, no side taken.
- Personal filter caught only 9/26 remarks, yet 0% leaked: the synthesis prompt ("ignore personal remarks") is the
  real barrier on unseen remark styles. Filter = first line of defence, not sufficient alone.
- BUG FOUND: NoteSynth's only "added content" (W2, all 3 runs) was "Loopback is 0.0.1". Cause: segment.py stripped
  "127." from "127.0.0.1 ..." as if it were a list number "1.". DeepSeek and the checker then faithfully used the
  corrupted statement. FIXED after the run (list number must be followed by a space; tests/test_segment_bullets.py;
  same fix in experiment_1.split_output, which only affects how the baseline is split for grading).
  Reported numbers above are AS MEASURED, before the fix. This is a bug fix, not tuning; it is disclosed here.
- 0 withheld: on v3 DeepSeek's synthesis contained nothing the checker had to stop, so the checker's catch rate on
  held-out data is not measured here - E4/E5 remain the evidence for it (with their caveats).
- Filter design finding stands (not changed under the held-out rule): rule patterns do not generalise; also dropped a
  fact line ending in "😭 confusing".

## 18 Oct 2026 (night of 17th): App - thin end-to-end slice built
Stack as planned: FastAPI (notesynth/api) + Streamlit (notesynth/ui) + SQLAlchemy. Local runs use SQLite
(data/notesynth.db, nothing to install); the web deployment points DATABASE_URL at PostgreSQL - same code.
- Schema v2 (notesynth/db.py) replaces module/topic with WEEKS; memberships carry class-integrity fields
  (outsider flag, home university, decided/removed by+at), class_blocks, notes per week per student with
  "Don't share" ranges, versioned syntheses storing every sentence (kept or withheld, why, NLI, check),
  the statements used, citations and disagreements. Old v1 scripts moved to scripts/old-v1-schema/.
- Rules in notesynth/services (no web code): sign-up by university email domain; lecturers start pending;
  join -> pending -> lecturer/rep approves; other-university requests refused unless the class allows them,
  flagged when it does; switching the setting off declines waiting outsiders but keeps members; lecturer-only
  removal (+optional block) -> affected weeks rebuilt without them, their notes stay in Personal (read-only);
  only the author reads a note; lecturers never see class notes; students never see names.
- Synthesis runs the frozen pipeline (pipeline/synthesise.py) in a background thread, one build at a time.
- Tests: 22 new (tests/test_app_rules.py, tests/test_api.py - the whole journey over HTTP) with stand-in AI;
  all 60 tests pass. Clicked through both roles in a real browser (Playwright) with stand-in AI.
- START-NOTESYNTH.command (runs it, demo class = corpus v3 students incl. Jason Tan from UM, Priya from
  Taylor's waiting), RESET-DEMO.command, RUN-TESTS.command.
Not yet: Tasks, Questions, Ask, lecturer dashboard, photo/PDF upload (OCR), dark-mode toggle beyond Streamlit's
own setting, admin screens, deployment.

## 18 Oct 2026: Feedback round 1 on the app + account security
From Sazzad's first hands-on test:
- Class notes now update AUTOMATICALLY: at sign-in every out-of-date week in the student's classes is rebuilt
  (one after another, in the background), and opening a week rebuilds it if anyone's notes changed since the last
  build. "Out of date" = an active member's note changed after the last successful build (a failed build is not
  retried automatically). The "↻ Update class notes" button stays: it checks for changes now and rebuilds, or says
  "Already up to date" (no wasted API call).
- Join code: TRUE full screen. New page /present/{code} served by the API (browser Fullscreen API, F key), huge code,
  QR code that opens NoteSynth's join screen with the code filled in (?join=CODE).
- Streamlit's first-run email prompt removed (headless; the launcher opens the browser).
New feature - Profile & security page (students and lecturers):
- Two-step verification with an authenticator app: TOTP written from RFC 6238 (passes the RFC's test vectors),
  QR set-up, 1-step clock-drift window, no code reuse, secret stored encrypted (Fernet), 8 one-time recovery
  codes (hashed). Password sign-in then needs the 6-digit code; a short "MFA ticket" proves step 1 but is
  rejected as a login token.
- Passkeys (WebAuthn/FIDO2) via py_webauthn: discoverable credentials with user verification; only public keys
  stored; sign-in on a stand-alone page, handed back to the interface with a single-use 2-minute code. A passkey
  sign-in skips the TOTP step (already two factors). Tied to the domain (RP ID localhost now, the real domain
  when deployed).
Tests: 15 new (RFC vectors, 2FA flow, recovery codes, encryption at rest, passkeys with a software authenticator
incl. a phishing-origin rejection, present page, automatic updates). 75/75 pass. Browser checks: 2FA set-up and
sign-in; passkey add + sign-in through the real pages using Chrome's virtual authenticator.

## 18 Oct 2026: Redesign - "Graphite" look, Settings, notebook page styles
Feedback: the interface looked AI-generated. Theme samples artifact (4 directions) -> Sazzad chose Graphite.
- design.toml = ONE switch: preset "new" (Graphite) or "original" (pre-redesign look, user choices ignored).
  DESIGN-NEW.command / DESIGN-ORIGINAL.command flip it; START-NOTESYNTH copies the matching Streamlit theme.
  Everything selectable lives in notesynth/design.py (fonts, theme colours, page styles) - one line to add an option.
- App text (menus, tabs, buttons, captions, settings) in Quintessential; STUDY text (notebook page, its week heading,
  class notes, tasks, questions) in a reading font (default Atkinson Hyperlegible). CSS in notesynth/ui/look.py.
- Dark mode stays in Streamlit's own menu (⋮ -> Settings) and is now PURE BLACK (#000) incl. sidebar and text boxes
  (thin borders instead of grey fills) - OLED pixels off.
- Settings page (students and lecturers): app font (5), notes font (5), theme colour (7: graphite, ink blue, red,
  green, plum, teal, amber), reset to default. Saved per user (table user_prefs).
- Notebook page style via a gear under the ⓘ: plain, ruled, squared, dotted, legal pad, engineering grid. Per student
  AND per class (table class_prefs), applies to both Personal and Synthesised; text sits on the 26 px lines.
- Emoji removed from the interface (📓 👤 🔒 🔑 ⏳) - an AI-look tell; the gear stays (asked for).
Tests: 78 pass (new: prefs, per-student page style, design switch incl. broken design.toml). Browser checks with the
real fonts (fed from npm in the test browser): light + pure-black dark, ruled/squared pages, Settings, and the
original preset restoring the old look exactly.

## 18 Oct 2026: Redesign round 2 (from Sazzad's screenshot feedback)
- ⓘ and ⚙ side by side above the notebook page.
- Theme colour now tints the WHOLE app in light mode (background, sidebar, cards, text boxes, selected class row,
  tabs, week labels, radios, switches, popovers), matching his reference mock-up; 8 colours incl. new Sky blue.
  Each colour = hand-tuned palette in design.ACCENTS. Dark mode stays pure black; the colour tints highlights only.
- Dark mode is now NoteSynth's own: a "Dark mode" switch in the sidebar (as in the original interface design),
  saved per user (user_prefs.dark). Reason: Streamlit has no API to switch its built-in theme from the app.
  Streamlit runs one light base theme; look.py paints everything from --ns-* CSS variables.
- Default app font -> Cormorant Garamond (Quintessential still selectable in Settings).
- Sidebar redesigned as a quiet list with the current page as a tinted row; brand name at the top.
- Engineering notes: Streamlit 1.63 no longer exposes data-baseweb hooks - CSS targets data-testid, data-selected
  and ARIA roles (verified against the exact 1.63 DOM). Popovers render outside .stApp, so every rule also targets
  the popover layer. New columns are added automatically at start-up (db._add_missing_columns) - existing data kept.
- 79 tests pass; screenshots with real fonts: green light, sky light (+ page-style popover), green pure-black dark.

## 18 Oct 2026: Build round - formatting, uploads, classwork, anonymous questions
Fixes from Sazzad's review:
- Sidebar order: Dark mode switch, Settings, Profile & security, Sign out (both roles).
- Personal notes now FORMATTED: the page shows the student's Markdown (bold, italic, headings, lists, code) on the
  notebook grid; "Edit page" opens the text box (format hint shown); each line stays its own line; lines kept
  private are shown greyed "· private". New pipeline stage notesynth/pipeline/normalise.py strips formatting before
  segmentation, so symbols never reach DeepSeek as facts (12 tests). Not part of the frozen evaluation path:
  the corpora contain no Markdown, so the v3 results are unaffected.
Built (spec amendment 15 Oct, sections 5-7):
- Uploads (notesynth/services/uploads.py): small "⇪ Add photo or file" next to the week title.
  Photo -> shown in the notes, DeepSeek OCR (spike-8 settings), "Text in this photo" editable, tick box decides
  whether the photo text is used in the class notes. PDF -> text inserted under "*(from file.pdf)*" (marker
  dropped by normalise.py); scanned pages read with OCR (max 10). Word .docx -> read with the standard library
  (headings and lists kept). 15 MB limit, type allow-list, fake images refused, only the author can see a file.
- Classwork (services/tasks.py): lecturer Classwork tab - week picker, weekly instructions, post assignment /
  class task / question with optional due date, delete, all-weeks overview. Students: Tasks tab for the selected
  week, other weeks folded, "Tasks · N new" with "Mark as read". Post only (no submissions), as agreed.
- Anonymous questions (services/questions.py): student Questions tab - "Reword my question" on by default
  (DeepSeek rewrites; student previews and can edit; original visible only to them), answers come back there,
  "Answered for the whole class" list. Lecturer Questions tab - inbox with NO identity of any kind (not even a
  per-student pseudonym), answer privately or to the whole class, Report hides a question; 3 reported questions
  pause that account. The class rep cannot read the inbox.
Tests: 101 pass (new: uploads incl. real PDF/scanned PDF/.docx/fake image, classwork, questions incl. a JSON
dump check that the lecturer inbox contains no identity). Browser click-through of all three with stand-ins.
Bug caught in the click-through: a photo checkbox reused the page-style setting's widget key -> renamed.


## 18 Oct 2026 (morning) - Ask assistant and the lecturer's topic briefing (spec amendment 15 Oct, sections 8-9)
- Ask (services/ask.py), a new "Ask" tab on the student class page. One question is answered in four steps:
  1. retrieve the closest 10 KEPT (checked) sentences from every week's latest class notes (MiniLM similarity);
  2. DeepSeek answers from those sentences only, citing them, or says the notes don't cover it;
  3. every answer sentence goes through the SAME DeepSeek check as the class notes (thinking low) - unsupported
     sentences are dropped, and if none survive the student is told the notes don't cover it;
  4. if the answer rests on a sentence in a disagreement, both versions are shown with student counts
     ("3 students wrote ... / 1 student wrote ...") and the assistant does not pick one.
  Not covered or disagreement -> "Ask your lecturer anonymously" opens the anonymous-question box right there,
  pre-filled. The weeks each answer came from are shown. Only the asker sees their questions (history of 10).
  Limit 40 questions per student per class per day (cost bound).
- Topics needing attention (services/topics.py), lecturer "Student questions" tab (above "Asked anonymously"):
  one DeepSeek call groups the open Ask questions into topics with a label, a one-sentence summary
  ("Students asked ..." - never "didn't understand") and 2-3 REWORDED example questions. Shown per topic:
  question count, distinct students, trend (new this week / rising / steady / falling), how many the class notes
  didn't answer, the weeks answered from, and whether the class notes disagree on it.
  PRIVACY FLOOR: a topic appears only when >= 3 different students asked; below that no LLM call is made at all.
  Examples copied word for word from a student are dropped. No question ids, user ids or raw questions reach
  the lecturer (a test dumps the JSON and checks). "Mark as retaught" removes a topic for good.
  The briefing is cached; "Update briefing" appears when new questions arrive.
- Tests: 111 pass (10 new: answer only from checked notes + weeks, invented sentence removed by the check,
  not covered, disagreement 3 vs 1, only the asker sees history, daily limit, privacy floor, no identities,
  disagreement flag on a topic, retaught, students can't see the briefing, no LLM call below the floor).
- Browser click-through with stand-ins (both roles, light and dark). Real DeepSeek is first used when you try it.
- Note for the report: Ask partly brings R14 (question answering) back into scope; Ask and the briefing are
  implementation-derived requirements, not survey-derived.


## 18 Oct 2026 (late morning) - class overview, class rep tools, admin screens
- Class overview (services/dashboard.py; lecturer "Overview" tab, also shown to the class rep). AGGREGATES ONLY
  (spec 1.1 + amendment 15 Oct section 3): per week, students who wrote notes (count and % of the class), points in
  the class notes, points only one student wrote, sentences withheld by the check, and the disagreements
  (both statements with student counts - the agreed exception); participation trend; the week captured least.
  Never who wrote what, per-student counts or who hasn't written. A test dumps the JSON and checks that no
  name, email or ordinary note sentence is in it. Shared helper synthesis.disagreement_groups joins the
  detector's conflicting PAIRS into groups and splits each into two sides (3 students vs 1).
- Class rep tab (student class page, rep only): join code + full screen + new code, approve/decline joiners,
  week titles, the class overview. The rep still cannot remove members (unchanged).
- PRIVACY FIX found while building the overview: the members list sent "weeks contributed" for EVERY student,
  to the lecturer AND the class rep. The 17 Oct amendment only allows it for outsiders, for the lecturer
  (it informs removal). Now limited to exactly that; tested.
- Admin screens (services/admin.py; role admin; scripts/make_admin.py creates the account on a deployment):
  Lecturer requests (Pending / Approved / Declined; approve, decline, revoke), Universities (add, edit; domain
  validated and unique), Usage (accounts, classes, pages, builds, Ask questions, build spend estimate).
  Verified lecturers see "Colleagues waiting for approval" (same university only) on their home screen and
  can decide PENDING requests only - changing a decision is admin-only.
- Fixed a flaky old test: it checked "32" was absent from the whole response, and a timestamp can contain "32".
- Tests: 117 pass. Browser click-through of every new screen with stand-ins.

## 18 Oct 2026 - SHARE-WITH-A-FRIEND.command (temporary server on the Mac, for informal testing before deployment)
- Opens two free Cloudflare quick tunnels (no account): one for the app, one for the API's own pages (passkeys,
  projector code). Gives a random https://....trycloudflare.com address, copied to the clipboard. The Mac is the
  server; closing the window stops sharing. cloudflared is downloaded once into tools/ (gitignored).
- NoteSynth is told its public addresses (UI_URL, PUBLIC_API_URL, PASSKEY_RP_ID/ORIGINS) for that run.
  Passkeys made over a tunnel only work for that one address (it changes each run); password + 2FA always work.
- Namecheap Stellar Plus (the user's cPanel plan) is shared hosting: no always-on processes, no WebSockets for
  Streamlit, not enough memory for the NLI/embedding models. Keep it for the domain; deploy the app on a VPS later.


## 18 Oct 2026 (afternoon) - interface rebuilt to follow the planned design (interface v5)
Sazzad pointed out the app had drifted from the planned interface (everything crammed into the class page).
Rebuilt every screen against the 13 planned screens, keeping the later additions (2FA, passkeys, Settings for
fonts and theme colour, notebook page styles, uploads, Ask, dark mode).
- Sidebars per role: student My classes / My notes / Search / Study aids (+ separator + Manage classes for a class
  rep); lecturer Class dashboard / Student questions / Manage classes; admin Lecturer approvals / Universities
  (+ Usage). Bottom for everyone: Dark mode, Settings, Profile & security, Sign out, then name and university.
- Student: My classes (join box, Active/Archived, cards with weeks so far / taking part / your notes, pending
  card); class page with Personal | Synthesised | Tasks | Questions (Ask moved to Study aids); My notes (every
  note across classes: Shared / partly private / Not shared, Stop sharing, Share again, Delete -> that week's
  class notes rebuilt and older versions that used the note removed); Search (class notes + own notes, class and
  scope filters, highlighted matches); Study aids (class + week or all weeks; Key points with student counts -
  one-student and disagreement points left out, as planned; Flashcards and Summary written by DeepSeek from the
  key points and CHECKED like the class notes, cached; Ask).
- Class rep: Manage classes list -> join code + full screen, weeks with per-week student counts, waiting to join.
- Lecturer: Class dashboard (colleague approval card, Active/Archived class cards with students / taking part /
  disagreements, outsider line) -> per-class dashboard (taking part, weeks with notes, disagreements, topics line,
  Weeks worth checking, Where your class does not agree); Student questions (cards: waiting / topics flagged /
  asked this week) -> Topics needing attention + Asked anonymously; Manage classes (Create a class, Active/Archived)
  -> Members and access (+ End of term), Weeks, Classwork.
- Admin: Lecturer approvals with Waiting/Approved/Declined, department, staff profile link, classes taught,
  "first lecturer at this university" vs "N lecturers can also approve", approved-by chain, withdraw access,
  decline reason, reconsider; Universities with the unknown-domain review queue (sign-ups from unregistered
  domains are recorded for review instead of silently refused) and "No lecturer yet".
- Sign-in: Sign in / Create account tabs with the university detected from the email; Request lecturer access
  form (department, staff profile link, classes taught).
- Deviation from the plan, kept on purpose: a lecturer waiting for approval sees a waiting page, not the student
  pages. Not built yet: "flag a note as unusable" for the class rep to review (in the plan).
- Interface code split into modules: ui/common.py (sidebar, helpers), ui/student.py, ui/notebook.py (class page),
  ui/teach.py, ui/admin.py, ui/account.py; ui/app.py only routes by role. 125 tests pass (8 new in test_screens.py).
  Browser click-through of every screen, light and dark, with stand-in models.


## 18 Oct 2026 (evening) - flag-and-review for unusable notes (spec 22 Sep section 7; interface v5 rep screen)
- Students: Synthesised tab > "Flag a point that can't be used" (below the notes, outside the auto-refresh):
  pick the point, choose why (wrong page / joke or spam / not from this class / can't be read). The text says
  flagging is NOT for points you think are wrong - those are disagreements, which the notes already show.
- The flag is stored against each statement the point was built from (services/flags.py, table flags).
- Class rep: Manage classes > class > "Flagged (N)": one row per statement - "Week 1 · flagged by 2 students as
  'wrong page' / 'joke or spam'", the statement, Remove / Keep. Rep's class list shows "N flagged".
  Remove: the statement is left out of the class pool (notes.moderated) and the week is rebuilt; the writer keeps
  it on their own page and My notes tells them a line was removed. Keep: the flags are closed.
- Privacy: nobody is told who wrote a flagged statement or who flagged it (tests dump the JSON and check). The
  lecturer sees only a count ("1 flagged note waiting") - lecturers never read notes - and is told to appoint a
  class rep if there isn't one.
- Tests: 129 pass (4 new in test_flags.py). Browser click-through: two students flag, lecturer sees the count,
  rep removes, week rebuilds.

## 18 Oct 2026 (night) - notebook page you write on directly; right-click Don't share / Flag this
Sazzad's feedback: no separate Edit button; click on the page and type; formatting must work; Don't share and
Flag should be on a right-click menu over selected text. Streamlit's text box can't do any of that, so the page is
now a small custom component (notesynth/ui/components/notepage/index.html, plain JavaScript, no build step;
wrapper notesynth/ui/notepage.py).
- Personal: click anywhere and type. Formatting shows as you type: Cmd/Ctrl+B bold, Cmd/Ctrl+I italic, "# " at the
  start of a line = heading, "- " = list item (Enter on an empty item ends the list), plus small B I H • buttons.
  Saves by itself ~1.3 s after you stop typing, when you click away, and on Cmd/Ctrl+S. Still stored as Markdown +
  private character ranges, so nothing changed in the API, the pipeline or the tests.
- Select text, right-click: "Don't share this" (shown grey with a lock, left out of the class notes) or "Share this
  again"; Bold / Italic too. With nothing selected the browser's normal menu (spelling) still appears.
- Synthesised: select text (or just point at a line) and right-click: "Flag this as" wrong page / joke or spam /
  not from this class / can't be read. Replaces the earlier flag form.
- The page follows the theme, dark mode, notes font and the student's page style (ruled, squared ...).
- Dark mode in the sidebar is now a row like the others (moon icon + label, switch on the right), aligned.
- Browser-tested: typing, bold/italic, heading and list shortcuts, right-click Don't share (range saved correctly),
  right-click Flag (flag stored), dark mode + ruled page. 129 tests pass.

## 18 Oct 2026 (late) - complete end-to-end test, and the bugs it found
A Playwright click-through of every screen and feature against the real app + API on a fresh demo database
(stand-ins for DeepSeek / NLI / OCR, so it tests the app, not the models). 130 of 130 checks pass on the final run,
plus 3 checks under the original design; 130 automated tests pass. Scripts and results:
docs/e2e-test-run-2026-10-18/ (README lists every check).
Bugs found and fixed:
1. Refreshing the browser signed you out. Now a sign-in cookie (7 days, same as the token) keeps you signed in;
   Sign out clears it.
2. Tabs with counts ("Waiting to join (2)", "Asked anonymously (1)", "Waiting (3)" ...) jumped back to the first
   tab after every approve/answer/decline, because the label changed. Replaced with tabs that keep their place.
3. Adding a PDF/Word file while the page was open: the page didn't show the new text, and the next autosave
   could have overwritten it. The page now reloads when the note changes elsewhere.
4. Settings > "Back to the default look" was partly undone (the app font came back). Fixed.
5. Bold/italic shortcuts were occasionally applied one step late in Chrome; the page now handles Cmd/Ctrl+B/I itself.
6. Admin "Reconsider" approved straight away; it now puts the request back under Waiting (new endpoint + test).
7. Outdated hint on My notes ("choose Edit page") and Ask answers now say "From the class notes of Week N".
Not testable here: real DeepSeek / NLI / OCR quality (covered by the research experiments), the Mac launchers
themselves (syntax-checked only), SHARE-WITH-A-FRIEND's tunnel, and a real phone/Touch ID passkey (Chrome's virtual
authenticator was used).

## 18 Oct 2026 (evening) - home page, email links, profile picture
Sazzad asked for: a profile picture, "confirm your email" and "forgot password" by email (ready to plug into a
real email server after deployment), and a graphite home page with features, Sign in / Sign up and animations.
- **Home page** (notesynth/ui/landing.py + ui/components/landing/index.html): what visitors see before signing in.
  Graphite hero with an animated illustration (three students' note pages flow into one checked "Class notes"
  page, yellow = disagreement, dotted = one student), the held-out results counting up (100% coverage, 12/12
  disagreements kept, 0% personal leaked, 1% added vs 5%), How it works, Features, Privacy promises (with a mock
  right-click "Don't share this"), For lecturers, and Sign in / Create account / Request lecturer access buttons.
  Sections fade in as you scroll; turned off for people who set "reduce motion". Fits a phone screen.
  Sign-in page has "Back to home"; signing out returns to the home page.
- **Email** (services/mailer.py, services/accountmail.py; setup in docs/EMAIL-SETUP.md):
  - Confirm your email: sent at sign-up (link 3 days). Locally you can still use the app before confirming (a
    banner asks you to confirm). On the server, REQUIRE_EMAIL_VERIFICATION=true blocks sign-in until confirmed,
    with "Send the confirmation link again".
  - Forgot password: link valid 1 hour, works once; same reply whether or not the account exists; a new password
    signs the account out everywhere. Change password added to Profile & security (also signs out other devices).
  - Only SHA-256 hashes of links stored; max 3 emails of each kind per account per hour.
  - No email server yet: emails are saved as files in data/outbox and START-NOTESYNTH shows the link on the page
    ("Testing on this computer"). SHARE-WITH-A-FRIEND switches that off (otherwise anyone could reset anyone's
    password). Deploying = put the mailbox's SMTP details in .env (MAIL_MODE=smtp ...).
- **Profile picture**: Profile & security -> Add a profile picture. Cropped to a 256 x 256 square, re-encoded (drops
  phone location data). Shows in the sidebar and on the profile; only the user sees it (classmates never see who
  wrote what, so pictures aren't shown to others). Initials when there's no picture.
- Small fix found on the way: clicking the already-open tab un-selected it and showed the first tab's content.
- Tests: 137 pass (7 new in test_accountmail.py). Browser click-through: 35 new checks (home page, sign-up ->
  confirm link, forgot/reset, used links refused, picture upload/remove, change password, phone width) + 4 with
  confirmation required; whole earlier suite re-run with the home page in front: 170 of 171 pass - the one miss is
  the test harness posting the same task twice (two scripts), not the app.

## 18 Oct 2026 (night) - demo people renamed for outside testers
Demo class now: Sazzad (sazzad@mail.apu.edu.my, class rep - was Aisyah), Daniel Wong, Wei Jie Tan, Arjun Nair,
Faiz Rahman (was "Sazzad Azhar"), Hafiz Ismail, Irfan Hakim, Jason Tan (UM); Ravi Kumar (Taylor's) waits to join.
Same notes as before (corpus v3 s1-s8; one personal remark reworded to "ask Wei Jie"). Done in the existing database
(built class notes kept; backup data/notesynth-before-rename.db) and in scripts/seed_demo.py, so RESET-DEMO gives
the same people. The research corpus itself is unchanged.

## 18 Oct 2026 (late night) - feature ideas logged, not built
Sazzad's next ideas, written up with notes and open decisions in docs/FEATURE-BACKLOG.md:
1. several class reps per class; 2. ClassTranscript (record + transcribe the lecture; needs consent and a
speech-to-text engine); 3. Live Questions during the physical class (anonymous, on/off by lecturer or rep,
questions deleted when the session ends); 4. lecturer can restrict the (unknown to them) asker of an
inappropriate question for the session or 1-3 weeks. Suggested order 1 -> 4 -> 3 -> 2.

## 19 Oct 2026 - tester feedback fixes + three new features
Fixes from a tester's first look:
1. **Study aids show no student counts.** Key points no longer say "N students"; Ask's disagreements say
   "Version 1 / Version 2" instead of how many wrote each. (Key points still only use points two or more students
   wrote - that rule just isn't shown.)
2. **Personal notes** replaces "My notes": a private notes app outside any class (lists, to-dos, anything), many
   notes with titles, pin, find, delete; works without joining a class. Its own table (personal_notes) that no other
   feature reads: not in class notes, study aids, Ask, search or the dashboard (tests prove it). Right-click there
   offers only Bold/Italic. "Stop sharing" and "Delete" for a class week page moved to a small ⋯ menu beside the
   week title.
3. **Lecturer dashboard charts** (Altair): taking part per week (% of class), points in the class notes per week
   (written by several students vs one), disagreements per week. Colours from the dataviz reference palette,
   checked with its validator for colour-blind separation in light and dark mode; hover shows the numbers and the
   "Weeks worth checking" table stays as the text version.
New features (designed 18 Oct in docs/FEATURE-BACKLOG.md):
- **Up to 3 class reps** per class (memberships.is_rep; the old single classes.rep_id is moved over automatically
  on start-up). Lecturer adds/removes them under Manage classes > Members and access. All reps share the powers.
- **Live questions** - its own sidebar section (Sazzad chose this over a tab inside Questions) plus a "Live now"
  banner on the class page and "· 1 live" in the sidebar. The lecturer or a rep starts/ends a session (auto-ends
  after 3 h). Students ask anonymously (one every 30 s, optional rewording) and press "Me too"; list sorted by
  me-too. The lecturer's view has no answer box: hide, restrict, and a full-screen Projector page. When a session
  ends every question, vote and asker link is deleted; only counts stay (Past sessions).
- **Restrictions**: the lecturer restricts "whoever asked this" - 1, 2 or 3 weeks (anonymous + live questions), or
  the rest of a live session (live only). The question is hidden; the student is told until when; the lecturer's
  list shows the question and end date, never the student, and can lift it. Reps can't restrict. The automatic
  pause after 3 reported questions stays as a backstop.
Tests: 145 pass (8 new in tests/test_features_1019.py). Browser click-through: 191 checks across all scenarios incl.
26 new (s11_round5.py); 190 pass, the 1 miss was an old check expecting student counts in Study aids (updated).

## 20 Oct 2026 - inappropriate questions hidden automatically
Class (anonymous) questions and Live questions that may be inappropriate are shown hidden: "Hidden · may contain
inappropriate words" with an eye icon. Clicking the eye opens a warning ("may contain inappropriate words - show
it?"); Show it reveals it for that viewer, Cancel keeps it hidden. Works for the lecturer and for classmates. The
asker always sees their own words (with a note that others see it hidden). The projector never shows them.
Detection (services/moderation.py), two layers:
- Word list, instant and offline, used for both: English, Malay, romanised Hokkien/Cantonese, Hindi and Bangla.
  Sees through disguises (f*ck, f**k, fu.ck, f u c k, fuuuck, sh1t, $hit, a$$). Whole words only, so "class",
  "assignment", "Scunthorpe", "cocktail", "KNN", "BS degree", "konek wifi" are not flagged (tests list both sides).
- DeepSeek check for class questions only (not real-time), for insults with no swear word ("useless teacher").
  If the API fails, the word list alone decides; a question is never blocked. Live questions use the word list only
  so they still appear instantly.
Nothing is deleted or punished automatically; the lecturer still decides (Hide, Restrict).
Limits: new slang or creative spellings can slip past the word list; mild words (damn, hell, stupid) are
deliberately not hidden.
Tests: 194 pass (49 new in tests/test_moderation.py). Browser: 9 new checks (s12_hidden.py) + the live/round-5
scenario re-run, 35/35 pass.

## 21 Oct 2026 - richer lecturer side: QoL check-ins, live pulse check, "did the answer help?"
Sazzad's design (see docs/FEATURE-BACKLOG.md items 5-6):
- **QoL (quality of learning):** lecturer lists sub-topics per week (Manage classes → QoL). Students mark each "Got it"
  / "Still have issues" in the class's new QoL tab - anonymous, changeable any time. Weeks open on a weekly schedule
  (week 1 date + time, then every 7 days, Malaysia time; NOTESYNTH_TIMEZONE) or by hand, so nobody marks a topic
  before it's taught. Dashboard: "Quality of learning" chart per week + the topics with most issues. Counts only.
  This is also implementation-derived evidence for the "coverage" question (does a point land?), from the
  students' own judgement rather than their notes - worth a paragraph in the report.
- **Live pulse check:** lecturer presses "Ask now" → students answer "Got it / Lost" (anonymous, changeable while
  open); live split on the lecturer's screen and the projector; earlier pulses of the session listed.
- **Answered live questions:** lecturer marks a question answered (answered aloud - no typed answers, no FAQ, by
  Sazzad's decision); students then mark "Got it / Still unsure"; lecturer sees the counts. Answered ones move down.
  Pulses and marks are deleted with the session like everything else in Live questions.
Tests: 197 pass (3 new in tests/test_qol_pulse.py). Browser: 212/212 checks across all scenarios (12 new in
s13_qol_pulse.py).

## 21 Oct 2026 (evening) - 14 fixes from the friend test (Sazzad's list + 2 more)
All checked first, reported, then built after Sazzad's go-ahead.
- **Faint help text (light) / invisible in dark mode:** Streamlit draws every caption at 60% opacity on top of our
  grey, so "this does that" lines were very light, and nearly invisible on black. Opacity switched off; captions use
  a grey a little closer to the main text (look.MUTED_PULL), still lighter than the main text. Unselected round
  buttons in dark mode were white-filled - now rings.
- **Heading / list shortcuts:** worked in Chrome; Safari types a no-break space after "#" / "-", which the shortcut
  didn't accept. Both spaces now work; typing straight into an emptied page (Safari) is wrapped into a line first.
- **Formatting after reopening a page:** a real "*" (e.g. 2*3, a*b*c) turned into italics after a reload. The editor
  now saves a literal * as \* (and \ as \\); the pipeline (normalise.plain), search and previews turn them back.
- **"Don't share" text:** clearer colour, tinted background and a dashed underline.
- **Share again word by word:** "Share this again" used to release the whole private block. It now splits the block
  and shares only the selected words (bold/italic kept).
- **Refresh + browser Back:** the open screen is written into the address (?p=class&c=1&v=synth&w=2). A refresh
  reopens it; Streamlit adds a history entry each time, and a small invisible component (components/navsync) tells
  the app when Back/Forward is pressed. Limit: tabs inside a screen (e.g. the lecturer's "Asked anonymously") and
  pop-ups are not separate history steps.
- **"Other weeks" banner overlap:** our notes-font rule also changed the expander's arrow icon font, so its name
  "keyboard_arrow_right" was written over the title. Icons are now excluded from every font rule.
- **QoL feedback not on the lecturer's dashboard:** the dashboard listed only OPEN weeks; a week that was opened,
  answered and hidden again vanished. Now any week with answers shows, labelled Open / Closed.
- **Search on questions:** Search now also finds the student's own anonymous questions (and replies) and questions
  answered for the whole class; never other students' private questions or hidden ones. The student Questions tab
  and the lecturer's inbox each got a search box.
- **Dark-mode colours:** dark accents now keep the same hue and saturation as light mode, only brighter (at least
  7:1 contrast on black). Graphite becomes a light grey (black can't show on black).
- **Back to the default look:** the choices on screen kept the old picks and were saved again on the next click, so
  the look drifted. Now a choice is saved only when clicked, and the reset moves the choices too.
- **(new) Hide again:** after showing a hidden (maybe inappropriate) question, an eye-off icon hides it again.
- **(new) Lift a restriction / undo a ban at once:** "Restricted askers" is now a visible box with "Lift now" in the
  inbox AND on the Live questions page (before: a folded list in the inbox only). "Hidden by you" lists reported /
  restricted questions with "Unhide" (class and live); unhiding a reported question also stops it counting towards
  the automatic 3-report pause.
Tests: 201 pass (4 new, 2 updated for the new behaviour). Browser: 240/240 checks across all scenarios
(19 new in s14_fixes1021.py; s3/s5/s9/s11 updated where a refresh now stays on the same screen).

## 22 Oct 2026 - Study aids for small classes (notes only), photo-only pages build by themselves
- **Problem (Sazzad):** Key points used only sentences 2+ students wrote (consensus), and Flashcards / Summary were
  made from Key points. A class of one student, or 2-3 students with different notes, got almost nothing.
- **Change:** all three now start from EVERY checked sentence of the class notes. DeepSeek picks the key points
  (merging repeats, most important first, max 10 per week) using ONLY those sentences - nothing from outside
  (Sazzad's rule: no outside data). Every key point, card answer and summary sentence goes through the same
  DeepSeek check against the notes and is dropped if unsupported. Points the class disagrees on are listed
  separately with both versions, never merged. If DeepSeek is unreachable, Key points shows the checked sentences
  as they are. Cached per version of the class notes. Student counts stay hidden on screen (19 Oct decision).
- **Bug fixed:** a week whose only content was a photo never built by itself (the "out of date" check only counted
  typed text); the Update button was needed. Shared photo text now counts.
- Class notes (synthesis) unchanged, so the frozen evaluation still stands; study aids were never part of it.
Tests: 203 pass (3 new: all-notes key points with the invented point dropped, model-failure fallback, one-student
photo-only class end to end). Browser: s1-s5 + s11 re-run, 126/126.

## 22 Oct 2026 - Bug button + deleting questions (delivered as app19)
- **Bug button:** a round bug icon at the bottom-right of every screen (signed-in users). It shows "You're on:
  <page › class › tab › week>", a box for what went wrong, and an optional screenshot. It also records the page
  address and the browser (e.g. Safari on Mac). Only the system administrator reads reports: new sidebar page
  "Bug reports" (with the number of new ones), New -> Seen -> Fixed, Delete. No sending limit and no "admin will
  see your name" notice while testing (Sazzad's call). Never captures what is on the page, only where.
- **Deleting questions:**
  - Students delete their own anonymous questions (with their answers) and their own live questions, after a
    "Delete this question?" confirmation. A question the lecturer already removed can't be deleted by its asker,
    so it still counts towards the automatic pause.
  - The lecturer deletes any question: one at a time, ticked ones ("Delete selected (n)"), or "Delete all" (asks
    first, with the number) - in the Student questions inbox and on the Live questions page.
  - Deleting never reveals who asked.
Tests: 207 pass (test_bugs.py + 2 delete tests). Browser: s15_bugs.py + s16_delete.py, full set 254/254.

## 22 Oct 2026 - NoteGenie (the Ask assistant as chats) + profile menu at the top-right (app20-21)
- **Profile menu:** Dark mode, Settings, Profile & security, Sign out and who is signed in moved from the bottom of
  the sidebar into a menu behind the user's picture at the top-right (like Google / YouTube). No picture: a plain
  person figure (also replaces the initials elsewhere). The bug button is now just the icon, centred.
- **NoteGenie:** "Ask" left Study aids and became its own sidebar page, NoteGenie.
  - Chats: the NoteGenie row opens like a folder while you're on it - "New chat", the 6 latest chats (titled by their
    first question), "All chats…" (open / delete; rename and delete also in a chat's ⋯ menu).
  - A new chat is an empty screen: "What do you want to revise?", a class picker (if in more than one class),
    starter questions from the week titles (no AI call), the message box at the bottom.
  - Question in a bubble on the right, the answer on the left with ✦ and the weeks it used; disagreements as a
    marked card; "not covered" in grey with "Ask your lecturer anonymously".
  - Follow-ups: the last 3 turns of the chat are given to DeepSeek ONLY to understand what the new question refers
    to; retrieval also searches with the previous question. Answers still come only from the checked class notes,
    and every sentence is still fact-checked. Only the student sees their chats; deleting a chat deletes its
    questions (they also leave the lecturer's topic counts).
  - Questions asked before chats existed are gathered into one "Earlier questions" chat per class.
  - New table ask_chats; new column ask_log.chat_id (added automatically at start-up).
Tests: 209 pass (2 new chat tests). Browser: new s17_genie_menu.py (15 checks); s2/s4/s5/s6/s7/s9 updated for
the profile menu and NoteGenie; full set re-run.

## 22 Oct 2026 (late) - "week N" questions, icon-only buttons (app22)
- NoteGenie said "not covered" for "what did we learn in week 2?": the question has no topic words, so the
  similarity search found nothing. A question that names a week now always gets that week's checked notes
  (up to 30 sentences); answers are still notes-only and fact-checked. Starter questions ("main ideas of Week 2")
  benefit too.
- The ⓘ, ⚙, ⇪ and ⋯ buttons are now bare icons (no box), like the bug button.
Tests: test_ask.py 15 pass (1 new). Browser: s17 re-run 15/15.

## 28 Oct 2026 - home page menu on phones
On screens narrower than 900px the top-bar links were hidden (and below 560px "Sign in" too), with nothing to replace them. Added a menu button (three lines) that opens How it works, Features, Privacy, For lecturers, Sign in and Create account. Computers are unchanged. Checked in a phone-size browser: the menu opens, and Sign in reaches the sign-in form.

## 29 Oct 2026 - notifications when live questions start, red dot, Start from the class dashboard (app25)
- **Lecturer:** the class dashboard has "Start live questions" (or "● Live now · Open live questions"). Starting
  - from there or the Live questions page, by the lecturer or a rep - notifies everyone else in the class.
- **Notifications (standard Web Push, no outside account):** the server makes a key pair once
  (data/vapid_private.pem, never in the code); a browser that allows notifications gives a subscription (an
  address at Google/Mozilla/Apple's push service), stored per user and device (table push_subscriptions). Sending
  uses pywebpush in the background, so starting is never slowed; dead subscriptions (404/410) are deleted. The
  notification says only "Live questions started - <class>"; clicking it opens that class's live questions.
  Service worker: notesynth/ui/static/notesynth-sw.js (Streamlit static serving switched on in the theme files).
- **Students:** first visit to Live questions shows "Get a notification when live questions start"
  [Not now] [Turn on]; the browser's Allow question appears on the click (browsers only ask in response to a
  click). Settings has a Notifications section: on / off per device, and when blocked, how to unblock it.
  Honest limit: a browser asks only once - after "Block" a website cannot ask again; only the browser's site
  settings can change it, so Settings explains the steps. iPhone/iPad are not supported (Apple allows web push
  only for apps added to the Home Screen). Needs https or localhost (the share tunnel is https).
- **Red dot:** while a class has live questions on, the sidebar's Live questions row shows a beating red dot
  (replaces "· 1 live").
- START-NOTESYNTH / SHARE install pywebpush once.
Tests: 211 pass (new test_push.py: subscribe, notify everyone but the starter, dead device removed, turn off;
the real send path was also checked against a local push endpoint: encrypted aes128gcm + VAPID signature, 201).
Browser: new s18_push.py 11/11 (banner, Not now, Turn on -> stored, Turn off, service worker installed, blocked
help, Start from dashboard, red dot). The test browser has no push service, so the subscription itself is
simulated there; a real notification must be checked on a real browser (Chrome/Edge/Firefox/Safari on Mac).
Full set re-run.

## 30-31 Oct 2026 - automatic university grouping from a world list (app27) + full system check
- **What:** a new user whose email domain isn't on NoteSynth yet is looked up in a bundled world list of
  universities (Hipo university-domains-list, MIT licence, snapshot 30 Oct 2026: 10,267 universities, 201
  countries; notesynth/data_static/). If found, that university is added (name, country, all its domains) and the
  user is put in it: rahim@du.ac.bd or cse.du.ac.bd -> University of Dhaka. Grouping only: joining a class is still
  manual, and lecturers from a new university still wait for approval. Domains in neither list -> refused and queued
  for the admin, as before. Only universities somebody signs up from are added.
- **Rules:** domain or any parent domain, longest match; a domain the list gives to 2+ universities is ambiguous ->
  review queue; if the university is already on NoteSynth under another of its domains (APU: apu.edu.my +
  apiit.edu.my) or the same name, the domain is added to it instead of a duplicate.
- **Admin Universities page:** all domains, country, "World list" / "Added by admin"; Edit = name, main domain,
  other domains. REFRESH-UNIVERSITIES.command downloads the latest list.
- **Limits (report):** the list has gaps and old names (BRAC University missing; "Sunway University College"). No
  sign-up rate limit yet - the deployment should rate-limit /auth/signup.
Tests: 217 pass (new test_worldunis.py). Browser: s1-s18 + new s19 all pass (300 checks, 0 fail); email-required
mode s10 + new s20 (Dhaka sign-up -> confirm -> University of Dhaka) 9/9. Every GET route x 5 roles: 260 calls, 0
server errors, no admin/lecturer data reachable by other roles. Migration checked on an old database copy.

## 2 Nov 2026 - profile menu ghost, gaps and names (app28)
- **Profile menu left a faded copy behind** after choosing Settings / Profile & security (Sazzad's report). Cause:
  the menu was drawn after the page, so its place in the page changed with every screen, and Streamlit kept the
  old, open copy as a faded "stale" element. Fix: its place is reserved before the page (filled in at the end,
  once the page says who you are), and choosing Settings / Profile & security / Sign out now closes the menu.
- **Menus didn't close when clicking inside the notebook page editor** (the editor is an embedded frame, so the
  click never reached the app). Clicking into any embedded box now closes an open menu (components/navsync).
- Profile & security: gap between the picture and "Add a profile picture".
- Theme colours renamed: Grey-ish, Blue-ish, Navy-ish, Green-ish, Teal-ish, Purple-ish, Red-ish, Orange-ish.
- Personal notes cards: last change shown top-right as numbers only, e.g. 02/11/26 13:56, in the viewer's own time
  zone (was "Edited 2 November" under the text, which could look like part of the note).
Tests: 217 pass; browser s1-s5, s7, s9, s14, s17: 188 pass, 0 fail.

## 2 Nov 2026 - staff ID photo required for lecturer requests (app29)
- Request lecturer access now requires a photo of the staff ID card (JPG/PNG/WEBP, up to 8 MB). The request is
  refused without it, and nothing is created if the photo is missing or isn't a picture.
- Privacy: only the people who can decide the request see it - the administrator, and verified lecturers at the
  same university (never students, never other universities). It is stored re-encoded (EXIF/location removed,
  max 1600 px) under data/uploads/staff_ids and deleted as soon as the request is approved. A declined request
  keeps it, so the admin can reconsider.
- Reviewers: "View staff ID" on each waiting request (Admin > Lecturer approvals, and a verified lecturer's
  dashboard). Requests made before 2 Nov are marked "No staff ID photo"; the requester can add or change the photo
  on their waiting page.
- API: POST /auth/signup/lecturer (form + photo); /auth/signup no longer accepts role=lecturer;
  GET /lecturer-requests/{id}/staff-id; PUT /me/staff-id.
Tests: 220 pass (new test_staffid.py; test photos go to a temporary folder). Browser s1-s6: all pass.

## 3 Nov 2026 - phones and tablets: Don't share / Flag without right-click (app30)
- Problem (Sazzad): "Don't share this" (Personal page) and "Flag this" (Synthesised) were only on right-click,
  which phones and tablets don't have.
- Fix: on a touch screen, select text (hold a word, drag the handles) and an **Options** button appears just under
  the selection; tapping it opens the same menu as right-click. Android's long-press also still opens it. The
  hint above the page says "Select text, then tap Options to keep it private" on touch screens; the help texts
  mention it too. Menu rows are taller on touch screens so they're easy to tap. Desktop right-click unchanged.
Browser: new s21_touch.py on a phone-sized touch screen (390 x 844): Options appears, Don't share makes the line
private, Flag reaches the class rep - 7/7. Desktop editor scenarios s1-s3, s11 re-run: all pass.
Not tested on a real iPhone/Android here - worth a quick check on a real phone.

## 3 Nov 2026 - lecturer answers disagreements, easier questions page, safety, readability, home page, "?" help (app31)
1. **Answer a disagreement for the whole class.** Class dashboard -> each disagreement has "Answer for the whole
   class" (text box, Post answer / Cancel). Every student sees it in their Questions tab under "Answered for the
   whole class", with nobody shown as asking. Only that class's lecturer; an empty answer is refused.
   API: POST /classes/{id}/disagreements/answer {week, key, text}. Stored as a Question of kind "disagreement"
   (new columns questions.kind / questions.ref); never in the lecturer's inbox; can't be reported or restricted.
2. **Student questions page:** opens on "Waiting for you (n)" (was "Asked anonymously") when questions wait; one
   class (or the class just opened on the dashboard) opens straight away. Each question: Send answer is the only
   main button and stays greyed out until something is typed; Report, Restrict and Delete moved into one "Report
   or delete" pop-up (Delete still asks). Charts and stats unchanged.
3. **Safety:** Approve (lecturer request; admin page and lecturer dashboard) asks "Approve <name> as a lecturer?
   ..." with Yes, approve / Cancel; Approve isn't the highlighted button when there's no staff ID photo.
   "Delete selected (n)" asks "Delete n questions for good?".
4. **Readability:** lining numbers everywhere (Cormorant's old-style 0 looked like o); dashboard numbers in the
   notes font with even-width digits. Contrast helper (ui/look.py: contrast, reach_contrast): grey captions and
   the accent colour are nudged towards the text colour until they reach 4.5:1 on every background - checked for
   all 8 theme colours in light and dark (tests/test_contrast.py). Visible keyboard focus outlines, italic
   placeholders, disabled buttons at reduced opacity.
5. **Home page:** real links/buttons (keyboard reachable), the phone menu is a <nav> that Escape closes; removed
   the small uppercase labels, pulsing dot and grain stripes; icons beside card headings; hero text visible from
   the first frame; grey text 4.5:1+; unused CSS/JS removed; no single-word last lines. Copy: "select text" (not
   right-click); lecturers "see class-wide figures, and where the class disagrees, without names".
6. **"?" button** above the bug button on every screen: what each feature on THIS page does, for the role looking
   (ui/pagehelp.py). The long instruction lines moved there; the lecturer's Live page no longer shows the student
   text.
Tests: 238 pass (new test_disagreement_answers.py, test_contrast.py). Browser: full set s1-s22 re-run, 317 checks;
the one failure was a test timing check, fixed and re-run (s16 14/14). New s22_nov3.py 10/10.

## 4 Nov 2026 - handwriting + typed in one file, weeks or topics, sorting long files (app32)
1. **Mixed handwriting and typed text.** Every PDF page is checked: typed-only pages give their text; pages with
   tablet ink (drawn strokes) or a picture covering part of the page are read with the handwriting reader, which
   is also given the page's typed text so it copies it exactly and keeps everything in reading order. Option
   "These are lecture slides - keep only what I wrote" leaves printed slide text out. Pictures inside Word files
   (photos of pages, pasted tablet notes) are read in place. Limit for PDFs/Word raised to 100 MB.
2. **Weeks or topics.** A class is organised by weeks or by topics (chosen at creation; the lecturer or a class rep
   can switch it - Manage classes -> Weeks/Topics). Only labels change (classes.unit_kind); topics' QoL
   check-ins are opened by hand (no 7-day schedule); NoteGenie understands "topic 3" / "lecture 3".
3. **Long files are sorted first.** A PDF or Word file of 6+ pages opens "Sort this file": page previews, rows
   "Pages 1 to 5 -> Week 1", Split evenly, Skip (pages left out), warnings when a week already has notes.
   NoteSynth pre-fills the rows where a page's typed heading says "Lecture/Week/Topic N" (the student checks).
   Only the chosen pages are read (5 at a time, in the background, with progress; up to 60 pages per sort; files
   up to 200 pages). Each range becomes its own upload on that week's page; removing it takes its text off the
   page if unchanged. Word files' "pages" = saved page breaks, else headings, else ~35 lines.
   New: services/imports.py, ui/sorter.py, table file_imports, API /imports/...
Tests: 247 pass (new test_imports.py). Browser: full set re-run (s1-s23); new s23_sorter.py 14/14 (12-page PDF ->
suggested ranges -> split evenly -> 3 weeks; class switched to topics -> students see Topic 1...).
Not yet checked on real GoodNotes / Notability / Samsung Notes exports - needs a real file.

## 4 Nov 2026 - ERP test class for the pilot
ADD-ERP-CLASS.command (scripts/add_erp_class.py) adds "Enterprise Resource Planning" (ERP-TEST, 10 weeks) to the
local database, owned by the demo lecturer: week titles, a short "this week covers" note per week (Tasks tab),
3 tasks, QoL sub-topics per week (weeks 1-3 open), open to other universities, sazzad@ as class rep. No student
notes - the pilot tester uploads her own. Running it again only shows the join code (renewed if expired).
- 4 Nov (later): the ERP class now has content. Four simulated classmates (scripts/erp_classmates.py) wrote notes
  for all 10 weeks in four styles, with one planted wrong fact per week (weeks 1-9; week 10 is a control), ten
  personal remarks and gaps. Answer key: docs/pilot/ERP-ANSWER-KEY.md. Running ADD-ERP-CLASS again adds them to
  the existing class (never overwrites). Found while preparing it: the rule-based personal-remark filter removes
  only 4 of the 10 planted remarks on its own - the pilot will show how many reach the class notes.
- 4 Nov: ADD-ERP-CLASS on the Mac didn't add the classmates (reason not seen), so they were written straight into
  data/notesynth.db (4 students, 40 notes, ERP class only; backup first: data/notesynth-before-erp-notes.db;
  integrity check ok). The class notes for each week build the first time someone opens that week.


## 5 Nov 2026 - security check (app33)
Asked: could someone dump the database from the browser console, or steal the API key and run up a bill?
How it was checked: tests/test_security_probe.py calls EVERY API route (1) with no login, (2) with forged / expired /
"none"-signed / half-finished-2FA tokens, (3) as a classmate, a student of another class and another lecturer using
student A's ids (personal note, page, photo, imported file, NoteGenie chat, own question, staff ID) - reading AND
changing. Result: nothing private came back, nothing changed. A browser XSS probe (e2e/xss_probe.py) put
script-running text in every typed field (names, class/week titles, notes, questions, replies, tasks, QoL topics,
file names, chat titles, bug reports, lecturer requests, universities) and opened 26 screens as student, lecturer and
admin plus the projector pages: no script ran anywhere.
Why "console -> whole database" can't happen here: the browser never talks to the database. Streamlit draws pages on
the server; the database is a file on the Mac that only the API process opens; every API call needs a signed
per-user token and the API checks who may see each thing (the reels show apps that put a database key in the web
page, e.g. Firebase/Supabase with open rules - NoteSynth has no such key in the page).
API key: only in .env on the Mac (mode 600, gitignored), only the API process reads it, it is never sent to a browser,
never in a log, no git history. DeepSeek is prepaid, so the most anyone could ever spend is the balance.
Found and fixed:
- The app listened on the whole Wi-Fi (Streamlit's default), and START shows email links on screen (dev mode): anyone
  on the same Wi-Fi could have opened Forgot password for any account and used the link. Now both launchers bind the
  app and API to this Mac only (127.0.0.1); the share tunnel connects to 127.0.0.1.
- The projector page put the address into a script without escaping "</" - a crafted link could run script. Fixed.
- No limit on password guessing / sign-ups / "send me a link" emails. Now: 8 wrong passwords per account per 15 min,
  100 per internet address; 8 wrong 2FA codes; 60 sign-ups per address per hour (a class on campus Wi-Fi shares
  one address); 3 link emails per address per hour. (services/limits.py, HTTP 429 with "wait N minutes")
- No cap on AI use: a stolen login or a script could keep DeepSeek busy. Now a daily AI allowance: 300 units per
  account, 3000 for everyone (a unit ~ one AI call: NoteGenie question, study aids, question check, one page/photo
  read); a Word file reads at most 20 pictures; a week's class notes rebuild at most 10 times an hour. Change in .env:
  NOTESYNTH_AI_PER_USER_DAY / NOTESYNTH_AI_PER_DAY / NOTESYNTH_SIGNUPS_PER_HOUR.
- The API's endpoint list (/docs, /openapi.json) was public through the share link - hidden now
  (NOTESYNTH_API_DOCS=1 shows it again for development).
- If .env had no JWT_SECRET the code fell back to a fixed, public string (anyone could forge a login). Now a random
  key is made once and kept in data/jwt_secret.key. (The Mac's .env has a 64-character key, so nothing changes.)
- Names/titles could contain Markdown links ("[Verify your account](https://...)") that became clickable on other
  people's screens (javascript: links were already blocked). Typed text now never becomes a link or picture.
- The sign-in cookie is marked Secure on the https share link.
Known, accepted for the pilot: sign-up doesn't confirm the email when sharing (no mail server), so someone could
register with another person's address; signing out doesn't cancel a stolen token until it expires (7 days) - a
password change does. Tests: 263 pass (including the new test_limits.py and test_security_probe.py); browser E2E s1-s23 and
xss_probe all pass.

- 5 Nov (app34): email confirmation reminders switched OFF for testing/sharing (no mail server): no "Confirm your
  email" banner, no "Email confirmed / not confirmed" tag on the profile, no "we'll email you a link" on sign-up.
  Nothing removed - all of it comes back together with the sign-in check when REQUIRE_EMAIL_VERIFICATION=true is
  set on the real server (with a real domain and mail). Confirmation emails are still written to data/outbox.

## 5 Nov 2026 - HCI test class
"Human Computer Interaction" (HCI-TEST, 4 weeks) added to data/notesynth.db, with content: week titles and "this week
covers" notes, 3 tasks, 3 QoL sub-topics per week (weeks 1-2 open), sazzad@ as class rep, and the four simulated
classmates' notes for every week (16 notes) with one planted wrong fact per week and six personal remarks. Answer key:
docs/pilot/HCI-ANSWER-KEY.md (kept off GitHub). Written into the database directly (backup first:
data/notesynth-before-hci.db; only new rows; integrity check ok). ADD-HCI-CLASS.command / scripts/add_hci_class.py do
the same after a database reset. Join code at creation: 3U-RXDT.

## 6 Nov 2026 - sign-up by emailed code, manual verification, "where this came from" (app35)
1. Sign-up confirmation is now a 6-DIGIT CODE, not a link. With REQUIRE_EMAIL_VERIFICATION=true (the real server)
   "Create account" stops at "Check your email - type the 6-digit code". The code works 15 minutes, once; stored only
   as a keyed hash; a new code cancels the old one; 5 wrong tries cancel it; at most 5 codes an hour. Signing in to an
   unconfirmed account (right password) opens the same page. Without the setting (the Mac, SHARE) accounts open straight
   away and no email is sent. The interface asks the API (/health) whether codes are on, so the two can't disagree.
   Old confirmation links already sent still work. Forgot password was already a one-time link (1 hour) to a separate
   "Choose a new password" page - unchanged.
2. Manual verification (university mail sometimes filters the email out): "I haven't received my code" sends it again;
   after two of those (3 codes) "Request manual verification" appears: student ID number + photo of the card. The
   administrator approves under Admin -> Email verification (Waiting / Approved / Declined, View student ID, Approve
   with confirm, Decline with a reason the student sees, Reconsider). Approving confirms the account (and emails the
   student); the photo is deleted on approval. New table manual_verifications (created automatically); photos in
   UPLOAD_DIR/student_ids. The code page proves who's asking with a 2-hour "verify" ticket (not a login).
3. Account emails (code, reset) now say where the request came from: exact time in UTC, IP address, device (browser +
   OS from the User-Agent), approximate location from the IP (ipapi.co, fallback ipwho.is) and a small map. Email
   programs don't run JavaScript, so instead of a Leaflet map the server draws a picture from OpenStreetMap tiles (with
   the "(c) OpenStreetMap contributors" credit) and attaches it, plus a "View on OpenStreetMap" link. If the lookup or
   map fails the email still goes out without them; NOTESYNTH_GEOIP=off switches them off. On the real server (SMTP)
   emails are sent in the background so this never slows the page.
Tests: 285 pass (new test_manual_verification.py, test_requestinfo.py; test_accountmail rewritten for codes). Browser:
full run 379/379 including the code flow and manual verification end to end (student -> admin -> sign in).

## 6 Nov 2026 - photos inside the page (app36)
Before: a photo sat under the page, with a separate "Text in this photo" box, a share checkbox and Save - too many
steps. Now a photo is part of the page: 📷 Photo on the page toolbar (or paste / drag a picture in) puts it where the
cursor is - under the line you're on - and you keep writing below it. Hover it (phone/tablet: press and hold) to see
the text read from it; click it (or hold) to correct that text or remove the photo; Backspace next to a photo marks
it, a second Backspace removes it. The text goes into the class notes automatically, at the spot where the photo
sits (no button). "Don't share" on the photo's line keeps it out. The ⇪ menu now takes PDF and Word files only.
How: the photo is a line [[photo:<id>]] in the page text; gather_units swaps in the photo's text there; search and
previews leave the line out; removing the line removes the photo (only your own). Photos added before this move into
the page by themselves (at the end) the next time the page opens. Photos are shrunk to at most 2048 px on the device
before upload.
Fixed while testing: the hover box first opened on top of the photo, caught the mouse and flickered - now it opens
below (or above) and lets the mouse through.
Tests: 293 pass (new test_inline_photos.py). Browser: full run 384/384 (s3 rewritten for photos in the page).

## 6 Nov 2026 - "I'm not a robot" check (Cloudflare Turnstile, app38)
Chosen over Yandex SmartCaptcha: Yandex's goes into "restricted mode" (passes everyone) once the Yandex billing
account isn't active - it would quietly stop working when the trial ends or the server moves. Turnstile is free with no
billing account and works on any domain, so it stays the same whichever cloud hosts NoteSynth.
Where: always on sign-up, lecturer access requests and Forgot password (they create accounts or send emails); on login
only after 3 wrong passwords for that account or 10 failed logins from one internet address in 15 minutes. The widget
(ui/components/captcha) gets a one-time token; the API checks it with Cloudflare (services/captcha.py, siteverify, with
the visitor's IP). If Cloudflare can't be reached the check fails ("try again") rather than letting everyone in.
Settings in .env: CAPTCHA_PROVIDER=turnstile, CAPTCHA_SITE_KEY, CAPTCHA_SECRET_KEY - off unless all set (the Mac and
SHARE stay off). The interface asks the API (/health) for the site key; the secret never leaves the server.
Fixed while testing: after a used token the widget was reset one screen too late (the tick went to the old one) - it is
now redrawn straight away, keeping the error message.
Tests: 300 pass (new test_captcha.py). Browser: 392/392 incl. new s24_captcha.py (Turnstile stand-in, no network).
- 6 Nov (app39): the robot check now has two interchangeable providers - Cloudflare Turnstile and Yandex
  SmartCaptcha - chosen with CAPTCHA_PROVIDER=turnstile|yandex|off (same two key settings). Each provider is one server
  file (services/captcha_turnstile.py, captcha_yandex.py) plus one widget file (ui/components/captcha/turnstile.js,
  yandex.js); services/captcha.py keeps the shared rules (where it's asked for, fail-closed). Removing Yandex = delete
  its two files and its line in PROVIDERS. Yandex caveat recorded in captcha_yandex.py: without an active Yandex Cloud
  billing account it goes into restricted mode and lets everyone through. Tests: 304 pass; s24_captcha passes with
  both providers (stand-ins).

## 8 Nov 2026 - folder tidy-up
Things no longer needed to run NoteSynth moved into `Archive/` (nothing deleted): the spikes (`Archive/research/spikes`),
the evaluation corpora and Experiments 1-5 + final evaluation (`Archive/research/eval`), their launchers and the old
design switcher (`Archive/launchers`), the first e2e run and the v1 schema (`Archive/old`). Old database backups moved to
`data/backups/`. The app, tests, scripts, data, docs and the launchers in use stay in the main folder, so START, SHARE,
the server and GitHub are unaffected. See Archive/README.md.

## 9 Nov 2026 - figure test: can figures be found and kept automatically?
Question: should a drawn figure (anatomy diagram, floor plan, geometric sketch) in a student's photo or PDF appear as a
picture in the class notes, chosen by the system itself (no "pick your figures" button - students would skip it)?
Test set: 42 openly licensed pages from Wikimedia Commons (FIGURE-TEST-1-DOWNLOAD, licences in
data/figure-test/manifest.json): 24 with real figures (anatomy, architecture, crystal sketches inside handwriting, a
tiny diagram in a manuscript margin), 11 text-only or blank, 7 doodle pages deliberately placed in real-looking courses.
Expected figures marked by hand in scripts/figure_test_truth.json (corrected once after looking at the first run: two
boxes drawn too small, one small axis sketch missed, tiny crystal symbols in the text marked "either").
Run (FIGURE-TEST-2-RUN, scripts/figure_test_run.py, deepseek-flash, 84 calls, 126 s): two ways of asking -
"combined" (the reading call also lists figures) and "figures" (a separate call that only looks for drawings) - and
three boxes - the model's, snapped to the ink with OpenCV, and both (model's box grown to the snapped one, never shrunk).
Drawings under 0.5% of the page are treated as inline symbols, not figures.
Result (scripts/figure_test_score.py, data/figure-test/results/score.md):
  figures + box&snap: 42/42 pages right, 27/27 figures found, 0 doodles kept, 0 false figures, crop overlap 0.80.
  combined + box&snap: 37/42 - missed 2 small figures, called a chemical equation and a money table "figures".
Decision: use a separate figures call (about 1,150 tokens in / 105 out, ~4.5 s, run alongside the reading call so no
extra wait) and box&snap crops. Known weakness: labels at the far edge of a diagram can be clipped (anatomy-009), so the
full photo must stay one click away. Limits: one run, 42 pages, mostly old scanned manuscripts rather than phone photos.

## 9 Nov 2026 (app41) - figures in the class notes, built
Drawn figures in students' photos and PDF/Word pages now appear in the class notes by themselves, next to the point
they belong to (decision from the figure test above). Nobody picks figures by hand.
- Finding (services/figures.py, adapters/figures_deepseek.py): while a photo or page is read, a separate DeepSeek call
  looks only for drawings, in parallel (no extra wait). Kept: drawings the AI judges as course content and that cover at
  least 0.5% of the page; doodles, decoration and inline symbols are left out. Crops use "box + snap" (the AI's box
  grown to the ink edges with OpenCV, never shrunk). Two pictures are stored: the cut-out and the cut-out with 10% of
  the page around it (so labels at the edge are not lost). Photos added before today are checked at the next build
  (up to 10 per build). NOTESYNTH_FIGURES=off switches finding off.
- Placing: after a build, each figure goes after the point whose text best matches its caption and labels (MiniLM
  similarity, +0.25 if the point was built from the same photo); below 0.35 it goes under "Other drawings from the
  class". The frozen pipeline (pipeline/synthesise.py) is unchanged - placing happens after it, and a problem there
  never fails a build.
- Duplicates: very similar captions (>= 0.85) with overlapping labels (>= 50%) are one figure, "drawn by N students",
  with every version one click away. Kept cautious on purpose: a missed merge shows two drawings; a wrong merge would
  tuck a different drawing away. Not yet measured with the real similarity model on real drawings - check in the pilot.
- Privacy: classmates only ever see the cut-out and a little around it, never the rest of a page, never a name. A
  figure is used only if the page and the photo/file are shared and the author's "Use my drawings in the class notes"
  (Settings, on by default) is on. The author can click their drawing and choose "Don't use my drawing" (immediate, no
  rebuild). Lecturers never see class notes, so never figures.
- Flags: a classmate clicks a drawing -> "Something wrong with this drawing?" (badly cut out, not about this class,
  joke or spam, can't be made out). It joins the class rep's Flagged list with the picture; Remove takes it out at once.
- Tests: 16 new unit tests (tests/test_figures.py; 322 pass in all) and browser test s25_figures (17 checks, incl. a
  crafted caption that must stay plain text). Full browser run: all other suites pass; s25 failed once there (a big
  photo made the enlarged view taller than the screen) - fixed (the picture now fits the window) and passes.

## 10 Nov 2026 (app42) - Devices: where you're signed in, sign out remotely, failed attempts
Before this, a sign-in token was valid for 7 days and the server kept no list of them: nobody could see which
devices were signed in, Sign out only made the browser forget the token, and only a password change cut a stolen
token off (noted as accepted for the pilot in the 5 Nov security check). Now (services/sessions.py):
- Every sign-in is a recorded session; the token carries its random id (sid) and every request checks it, so a
  session ended on the server stops working on that device at its next click. Tokens from before the update have no
  sid: everyone signs in once more (chosen by Sazzad, 10 Nov - no gaps in the list).
- Profile & security -> Devices -> Signed in: each device with Phone / Tablet / Computer, browser and system, IP
  address and approximate place, the device's own time zone (from the browser, e.g. Asia/Kuala_Lumpur (UTC+8)), how it
  signed in, when, and when it was last active; "This device" marked. Sign out any other device, or all of them.
  Sessions that ended in the last 30 days are listed too (signed out / signed out from another device / password
  changed / expired).
- Devices -> Failed attempts: sign-ins to the account that didn't get through, with where they stopped - wrong
  password, the "I'm not a robot" check, blocked after too many wrong passwords, wrong two-step code, blocked after
  too many codes, stopped at two-step verification (right password, no code within the 5-minute ticket - someone has
  the password), wrong email confirmation code, stopped at email confirmation, passkey not accepted. Each with device
  type, IP, place and time zone; repeats from the same device within 10 minutes are one row with a count. Nothing is
  recorded for an email that has no account (nobody could see it).
- Sign out now ends the session on the server. Changing the password ends every other device (this one stays);
  a password reset by email ends all of them.
- "New sign-in to your NoteSynth account" email when the account signs in on a device it hasn't used before (a
  browser keeps a random NoteSynth device id in a cookie for 400 days), with the time (UTC), IP, device, place and
  map, and what to do if it wasn't you. Not for the very first sign-in; at most 5 a day per account.
- Kept 90 days, then deleted. Places are looked up in the background (sign-in never waits).
Found while testing: writing the device cookie in its own little frame added an element at the top of the page,
which shifted the page and undid the greyed-out "Send answer" / "Post answer" buttons (s16, s22 failed). It is now
written in the same frame as the sign-in cookie. Tests: 17 new (tests/test_sessions.py; 339 pass in all); browser test
s26_devices (10 checks: two browsers, one signs the other out); full browser run 386/386.

## 10 Nov 2026 (app43) - Delete my account (7-day wait), and handing a class to another lecturer
Profile & security -> Delete my account (services/accountdeletion.py):
- "Delete my account" emails a 6-digit code (15 minutes, once, 5 wrong tries cancel it, 3 codes an hour). Typing it
  and confirming starts 7 days. The account keeps working; a red banner on every page shows the date with Cancel
  deletion (also in Profile & security). Cancelling stops everything.
- Emails (as Sazzad chose): a reminder the day before, with how to cancel; and on the deletion day a confirmation that
  it's done. If the server was off when the reminder was due (it isn't on 24/7), the reminder goes out when it's back
  and the account is deleted no sooner than 24 hours later - nobody loses an account without the warning.
- The API checks every 30 minutes (and at start-up) for reminders and deletions due (NOTESYNTH_DELETIONS=off stops it).
- Erased: the account; notebook pages (with every older class-notes version built from them - the weeks are rebuilt
  without them); photos, files, drawings and their pictures; personal notes; NoteGenie chats and questions; anonymous
  questions (with answers); live questions and votes; QoL answers; flags; memberships; sign-ins, passkeys, two-step;
  profile picture, staff ID photo, manual verification photo; bug reports and screenshots; study-aid and topic caches
  of their classes. A test checks that no row anywhere in the database still points at the account. The same email
  can sign up again later as a new, empty account. (Mac/server backups are not touched.)
- The only administrator can't delete their account.
Lecturers: Manage classes -> a class -> "Hand over to another lecturer" offers it to an approved lecturer at the same
university, who sees it at the top of their Class dashboard (Accept / Decline); the offer can be taken back. Sazzad
chose this over ending or deleting classes. Classes not handed over when a lecturer's account is deleted end that day
and stay read-only for the students for the usual year, owned by a "Former lecturer" stand-in that can't sign in;
the lecturer's tasks, instructions and answers stay for the students.
Tests: 10 new unit tests (tests/test_account_deletion.py; 349 pass in all); browser test s27_delete_account (16
checks: code, banner on every page, cancel, reminder + deletion + emails, signed out, hand-over accepted); full
browser run 402/402.

## 10 Nov 2026 (app44) - Download my data (link by email only)
Profile & security -> Download my data (services/dataexport.py): one ZIP with everything in the account -
"Open me.html" (everything in one page with pictures, opens in any browser), My notes/ (one Markdown file per class
and week; photos where they sit with the text read from them; "Don't share" parts marked [private]), Photos/,
My files/ (PDFs and Word files as uploaded), Personal notes/, NoteGenie chats/, My questions/ (with answers),
Class notes/ (each week's combined notes as the student sees them - no names - with drawings), Teaching/ (lecturers:
tasks, weekly instructions, QoL topics and answers given; never students' notes), Account/ (profile, settings,
devices, sign-in history).
Safety (Sazzad's rule): the ZIP is never downloadable in the app. "Request my data" only starts it; the app shows the
status (Preparing / Download link sent to <email>, until <date>, N of 3 downloads used). The link goes to the
account's email, so a stolen sign-in alone can't take the data. The link works 7 days and 3 downloads; then the ZIP
is deleted (checked every 30 minutes with the deletion checks). Opening the link shows a page with a Download button
- only the button counts, because university email scanners (Microsoft Safe Links) open links to check them and would
otherwise use up downloads. A new request replaces the old link; 3 requests a day. The email includes where the
request came from (time UTC, IP, device, map). Deleting the account deletes its copies.
Tests: 7 new (tests/test_data_export.py; 356 pass in all); browser test s28_data_export (8 checks); full browser run
410/410.

## 10 Nov 2026 (app45) - Liquid glass design, NoteSynth's own icons, fewer cards, loading glow, new home page
Sazzad chose the look from samples (liquid-glass-*.html, fewer-cards-samples.html, icons-3d-samples.html,
home-screen-glass-sample.html): frosted background with Apple-style liquid glass in light mode, dark liquid glass in
dark mode, "Glass tile" icons, and simple rows and buttons where a whole card wasn't needed.
- Design switch (design.toml, SWITCH-DESIGN.command): "glass" (new, default), "new" (the flat Graphite design used
  until today, unchanged) and "original". Nothing was deleted, so going back is one double-click. A zip of the whole
  interface as it was before today is also kept in Archive/design-before-liquid-glass-2026-11-10/.
- Glass (ui/look.py): the page sits on a background each user picks in Settings -> Background (light - 7: Calm mist
  (default), Your theme colour, Soft waves, Notebook grid, Paper and ink, Pastel aurora, Liquid glass; dark - 6: Night
  glow (default), Pure black, Night aurora, Starfield, Midnight grid, Your theme colour). Sidebar, lists, cards,
  pop-ups, menus and tabs are panes of glass; small "squish" on press and rise-in animations; all motion stops under
  the device's "reduce motion". Every background is checked for readable text (tests/test_glass.py, WCAG contrast).
- Icons (ui/icons.py): drawn for NoteSynth - no emoji and no downloaded icon pack. A frosted tile with a coloured
  symbol at the start of each settings row, and the same drawing on buttons. Each is one drawing painted through a
  CSS mask, so it follows the theme colour and dark mode and stays sharp.
- Fewer cards (61 -> 34): Profile & security, Settings and Manage class are lists of rows (icon, name, one control on
  the right). Longer forms open under their row only when its button is pressed (Change password, Set up two-step,
  Write instructions, New task, Hand over). The profile picture is one button that opens the phone's or Mac's photo
  picker. Delete account and End class are real red buttons that ask first in a pop-up (no "..." text links).
  Devices keeps its own section with the two tabs (Signed in / Failed attempts), as Sazzad asked. Cards stay where
  something really is one separate item (a question, a class, a figure, a note).
- Loading glow (Sazzad's idea, like Claude's app): any text that says something is happening ("Combining this week's
  notes...", "Preparing your data...", "Reading the photo...", "Making flashcards...", "NoteGenie is reading...") has
  a light that sweeps across it from left to right, instead of a spinning circle.
- Home page (ui/components/landing_glass): the same words and buttons as before, now light glass only (Sazzad: no
  dark home page), the 3 steps, the features and the lecturer items as glass cards, and a "Class notes" picture that
  shows the glow while it combines and then the checked notes. The flat and original designs keep the graphite page.
  Later the same day: the header has no bar behind it (Sazzad's choice) - name, section links and the two buttons sit
  on the background; and the home page icons were redrawn so Safari shows them (it had drawn them as big black
  shapes, then as empty tiles).
- Also fixed: a pop-up taller than the screen (a tall drawing in the figure viewer) couldn't be scrolled to its
  bottom - pop-ups now scroll inside.
Tests: tests/test_glass.py (10: the design switch, every background readable in light and dark with every theme
colour, the icons, the rows, the home page's buttons, the loading glow; 366 unit tests pass in all). The browser
tests were updated for the new controls (rows, drop-downs, pop-ups) - same checks, new buttons; full browser run
411/411.

## 10 Nov 2026 (app46) - names only on the pages (explanations live in "?"), and four look fixes
Sazzad: "it should have only the names, not details of what it is - for what it is we have the ? button. Fix this
system wide." Every row now shows only its name and its one control (Password, Two-step verification, Passkeys,
Theme colour, Background, App font...); a row keeps a second line only for live facts (recovery codes left, the date
a deletion is due, a download link's expiry, a device's IP and time). The "this does that" lines that were still on
pages (Profile & security, Settings, Manage class, Classwork, Live questions, Study aids, NoteGenie, the class rep's
Flagged list, the drawing viewer, the admin pages) were moved word for word into that page's "?" help
(ui/pagehelp.py). Kept on the page: empty states ("No questions yet"), status, errors, the steps inside a form or
pop-up (setting up two-step, the delete-account pop-up), and the world list's count, date and MIT licence credit.
Fixes (Sazzad's reports from Safari):
- Cormorant Garamond didn't load anywhere since app45: the new icon styles were placed above the font @import in the
  same <style>, and browsers ignore an @import that isn't first - a fallback serif showed instead. The import is now
  always moved to the top (look.first_imports; tests/test_glass.py checks it).
- Settings -> Background showed blank white previews: the glass button style painted over them. They now show each
  background (screen-sized gradients scaled down to the preview).
- The ? and bug pop-ups flashed in the top-left corner before jumping into place: their opening animation no longer
  uses transform and starts invisible, so a pop-up only appears once it is in place.
- Home page: the header has no bar behind it, and its icons are drawn so Safari shows them.
Tests: 368 unit tests pass; browser tests read the "?" help where the text moved; full browser run 415/415.

## 11 Nov 2026 (app47) - Download Centre, saved live sessions with typed answers, Live Q&A tab, "Ask"
After showing NoteSynth to the supervisor (he praised it and suggested a competition next year), he asked for two
things to make it complete. Sazzad approved samples first (downloads-live-samples.html and sample PDF/Word/Markdown
files), then decided the details.
Download Centre (sidebar; services/downloads.py, services/docrender.py, ui/downloads.py):
- Students and class reps: pick classes, then Include - My notes, Class notes, Live Q&A, Ask - then Weeks / Topics
  (all or chosen), then a format from one drop-down: PDF, Word or Markdown. "Prepare and Download" makes ONE file,
  class by class and week by week, and the browser saves it at once ("Download again" stays).
  My notes include photos and the text read from them; the student's own "Don't share" lines are included but
  marked [private]. Class notes are as the student sees them (no names, counts only, disagreements with both
  versions, drawings). Ask = the student's own questions and the answers given to the whole class.
- Lecturers: a class report - taking part per week and weeks worth checking, disagreements with the answers posted,
  QoL results, topics needing attention, live sessions with their questions and typed answers, tasks and
  instructions - plus "Numbers (.csv)" (one row per week, opens in Excel/Numbers). Class-wide figures only, never a
  student's notes, name or per-student number (the dashboard's rule).
- Who may download what follows the screens: own notes in any class you are/were in; class notes, Live Q&A and Ask
  only as an active member; the report only for the class's own lecturer.
- PDF via PyMuPDF (already installed); Word via python-docx (new - START-NOTESYNTH installs it once); Markdown as a
  .md, or a ZIP with an images folder when there are pictures.
Live questions (services/live.py):
- Starting a session asks which week or topic the lecture is about, or "No week or topic (use the date)" (Sazzad).
- The lecturer can TYPE an answer to any question, during the lecture or afterwards; students see it at once as an
  important note. "Mark answered" is now "Answered in class".
- When a session ends its questions are SAVED (new table live_saved_questions): the words, Me-too count, answered in
  class or not, Got it / Still unsure counts, the typed answer - all questions, not only the typed ones (Sazzad).
  Never who asked: votes and the asker link are still deleted. Hidden and may-be-inappropriate questions are not
  kept. Pulse checks keep their two counts.
- Students and the lecturer see them under Live questions -> Past sessions and in the class's new "Live Q&A" tab
  (with an "Important answers only" filter). The class's "Questions" tab is renamed "Ask" (Sazzad).
- The class dashboard's "Start live questions" now opens the live page, where the week is chosen.
Tests: tests/test_live_saved.py (3), tests/test_downloads.py (4); older live tests updated for the week choice and the
saved session; 375 unit tests pass. New browser test s29_downloads_live (15 checks: week picker, typed answer seen by
students at once, saved session, answer added later, Live Q&A tab, student Word download saved straight away,
lecturer PDF report and CSV); full browser run 430/430.

Later on 11 Nov: "Mark as important" is now a checkbox when the lecturer types an answer (live, or added later in
Past sessions) - not every typed answer is important (Sazzad). Only ticked answers get the amber box with a star, and
the Live Q&A tab's "Important answers only" filter and the downloads follow the tick; other typed answers show as a
plain "Lecturer's answer". New columns live_questions.important and live_saved_questions.important (added by
themselves at start-up). Tests: 375 unit tests pass; s29 browser test 16/16.

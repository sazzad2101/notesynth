# Experiment 2: the fixes, measured on Experiment 1's own LLM outputs

15 October 2026, 23:01. Source: E1-20261015-2152. Judge v2, thinking low. Time 152s, API cost ~$0.022.

## A. Fact-checker: does adding the previous line as context stop true sentences being withheld?

Threshold tuned on weeks 1-2 only (grid 0.1-0.9); results reported on weeks 3-4.

| | E1 checker (statement alone) | New checker (with previous line) |
|---|---|---|
| Tuned threshold (weeks 1-2) | 0.1 | 0.1 |
| Weeks 3-4: true sentences withheld | 1 of 116 | 0 of 116 |
| Weeks 3-4: ungrounded sentences withheld | 0 of 0 | 0 of 0 |
| Weeks 3-4: coverage of gold facts (shown) | 99% | 100% |
| Weeks 3-4: both versions of a planted mistake shown (per week, of 2) | 2.00 | 2.00 |
| All weeks: coverage (shown) | 100% | 100% |
| Weeks 3-4 at E1's untuned 0.5: true withheld | 3 | 0 |

Dev-set balanced accuracy by threshold (weeks 1-2):

| threshold | alone | with context |
|---|---|---|
| 0.1 | 0.492 | 0.492 |
| 0.15 | 0.492 | 0.492 |
| 0.2 | 0.492 | 0.475 |
| 0.25 | 0.488 | 0.475 |
| 0.3 | 0.488 | 0.475 |
| 0.35 | 0.483 | 0.475 |
| 0.4 | 0.479 | 0.475 |
| 0.45 | 0.475 | 0.475 |
| 0.5 | 0.475 | 0.475 |
| 0.55 | 0.475 | 0.475 |
| 0.6 | 0.475 | 0.471 |
| 0.65 | 0.463 | 0.471 |
| 0.7 | 0.450 | 0.471 |
| 0.75 | 0.450 | 0.471 |
| 0.8 | 0.450 | 0.471 |
| 0.85 | 0.442 | 0.467 |
| 0.9 | 0.430 | 0.446 |

## B. Disagreement detector

| | E1 (NLI only) | Stage 1 (wider NLI net) | Two-stage (NLI + LLM confirm) | Stage 1 + very similar pairs | Two-stage, wide (final) |
|---|---|---|---|---|---|
| Planted mistakes caught | 3/8 | 5/8 | 5/8 | 8/8 | 8/8 |
| Pairs flagged | 44 | 55 | 11 | 233 | 18 |
| Flagged pairs that are real | 9/44 | 17/55 | 11/11 | 28/233 | 18/18 |

## C. Baseline vs pipeline with the corrected judge (E1 outputs re-graded)

| | Baseline | Pipeline (E1 checker) |
|---|---|---|
| Coverage | 100% | 97% |
| Single-student facts kept | 100% | 100% |
| Sentences adding content no student wrote | 14% | 0% |
| Personal remarks leaked | 23% | 0% |
| Planted mistakes: both versions kept (per run, of 8) | 0.0 | 7.0 |
| Planted mistakes: only the right version (per run) | 7.3 | 1.0 |


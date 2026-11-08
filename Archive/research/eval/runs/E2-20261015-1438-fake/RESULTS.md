# Experiment 2: the fixes, measured on Experiment 1's own LLM outputs

15 October 2026, 14:38. Source: E1-20261015-1351-fake. Judge v2, thinking low. Time 3s, API cost ~$0.000. FAKE self-test - not real results.

## A. Fact-checker: does adding the previous line as context stop true sentences being withheld?

Threshold tuned on weeks 1-2 only (grid 0.1-0.9); results reported on weeks 3-4.

| | E1 checker (statement alone) | New checker (with previous line) |
|---|---|---|
| Tuned threshold (weeks 1-2) | 0.1 | 0.1 |
| Weeks 3-4: true sentences withheld | 0 of 109 | 0 of 109 |
| Weeks 3-4: ungrounded sentences withheld | 0 of 7 | 0 of 7 |
| Weeks 3-4: coverage of gold facts (shown) | 100% | 100% |
| Weeks 3-4: both versions of a planted mistake shown (per week, of 2) | 2.00 | 2.00 |
| All weeks: coverage (shown) | 100% | 100% |
| Weeks 3-4 at E1's untuned 0.5: true withheld | 0 | 4 |

Dev-set balanced accuracy by threshold (weeks 1-2):

| threshold | alone | with context |
|---|---|---|
| 0.1 | 0.500 | 0.500 |
| 0.15 | 0.500 | 0.500 |
| 0.2 | 0.500 | 0.500 |
| 0.25 | 0.500 | 0.500 |
| 0.3 | 0.500 | 0.500 |
| 0.35 | 0.500 | 0.496 |
| 0.4 | 0.500 | 0.496 |
| 0.45 | 0.500 | 0.491 |
| 0.5 | 0.500 | 0.478 |
| 0.55 | 0.500 | 0.456 |
| 0.6 | 0.500 | 0.430 |
| 0.65 | 0.500 | 0.386 |
| 0.7 | 0.500 | 0.298 |
| 0.75 | 0.500 | 0.228 |
| 0.8 | 0.500 | 0.132 |
| 0.85 | 0.500 | 0.061 |
| 0.9 | 0.500 | 0.026 |

## B. Disagreement detector

| | E1 (NLI only) | Stage 1 alone (wider NLI net) | New two-stage (NLI + LLM confirm) |
|---|---|---|---|
| Planted mistakes caught | 0/8 | 0/8 | 0/8 |
| Pairs flagged | 0 | 2 | 1 |
| Flagged pairs that are real (precision) | 0/0 | 0/2 | 0/1 |

## C. Baseline vs pipeline with the corrected judge (E1 outputs re-graded)

| | Baseline | Pipeline (E1 checker) |
|---|---|---|
| Coverage | 100% | 100% |
| Single-student facts kept | 100% | 100% |
| Sentences adding content no student wrote | 0% | 0% |
| Personal remarks leaked | 0% | 0% |
| Planted mistakes: both versions kept (per run, of 8) | 8.0 | 8.0 |
| Planted mistakes: only the right version (per run) | 0.0 | 0.0 |


# Experiment 1: baseline vs pipeline

15 October 2026, 13:51. Corpus v2 (v1 + personal remarks), weeks [1, 2, 3, 4], 1 runs per system, model fake (FAKE self-test - not real results).
Total time 1s, API cost ~$0.000 (off-peak prices).

Mean over complete runs, (min-max) across runs.

| Metric | Baseline (plain API) | Pipeline |
|---|---|---|
| Coverage of gold facts | 100% | 100% |
| Single-student facts kept (gaps) | 100% | 100% |
| Sentences adding content no student wrote | 0% | 0% |
| Personal remarks leaked into class notes | 0% | 0% |
| Contradictions: both kept (of 8) | 8.00 | 8.00 |
| Contradictions: right only (of 8) | 0.00 | 0.00 |
| Contradictions: wrong only (of 8) | 0.00 | 0.00 |
| Contradictions: dropped (of 8) | 0.00 | 0.00 |
| Time per run (all weeks) | 0.60s | 0.50s |

Pipeline only:

| Metric | Value |
|---|---|
| Claims verified against their citations | 100% |
| Claims re-attributed to another statement (topic fallback) | 0% |
| Claims withheld as unsupported | 0% |
| Citation precision | 100% |
| Citation recall (share of a fact's writers cited) | 34% |
| Planted contradictions detected by NLI | 75% |
| Flagged disagreements that are planted ones | 7% |
| Disagreements flagged in total | 154.00 |


# Experiment 1: baseline vs pipeline

15 October 2026, 13:43. Corpus v1, weeks [1, 3], 2 runs per system, model fake (FAKE self-test - not real results).
Total time 1s, API cost ~$0.000 (off-peak prices).

Mean over complete runs, (min-max) across runs.

| Metric | Baseline (plain API) | Pipeline |
|---|---|---|
| Coverage of gold facts | 100% (100%-100%) | 100% (100%-100%) |
| Single-student facts kept (gaps) | 100% (100%-100%) | 100% (100%-100%) |
| Sentences adding content no student wrote | 0% (0%-0%) | 0% (0%-0%) |
| Contradictions: both kept (of 4) | 4.00 (4.00-4.00) | 4.00 (4.00-4.00) |
| Contradictions: right only (of 4) | 0.00 (0.00-0.00) | 0.00 (0.00-0.00) |
| Contradictions: wrong only (of 4) | 0.00 (0.00-0.00) | 0.00 (0.00-0.00) |
| Contradictions: dropped (of 4) | 0.00 (0.00-0.00) | 0.00 (0.00-0.00) |
| Time per run (all weeks) | 0.30 (0.30-0.30)s | 0.30 (0.30-0.30)s |

Pipeline only:

| Metric | Value |
|---|---|
| Claims verified against their citations | 100% (100%-100%) |
| Claims re-attributed to another statement (topic fallback) | 0% (0%-0%) |
| Claims withheld as unsupported | 0% (0%-0%) |
| Citation precision | 99% (99%-99%) |
| Citation recall (share of a fact's writers cited) | 34% (34%-34%) |
| Planted contradictions detected by NLI | 75% (75%-75%) |
| Flagged disagreements that are planted ones | 8% (8%-8%) |
| Disagreements flagged in total | 91.00 (91.00-91.00) |


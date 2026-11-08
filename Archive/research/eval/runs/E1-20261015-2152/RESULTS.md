# Experiment 1: baseline vs pipeline

15 October 2026, 22:26. Corpus v2 (v1 + personal remarks), weeks [1, 2, 3, 4], 3 runs per system, model deepseek-flash.
Total time 2068s, API cost ~$0.251 (off-peak prices).

Mean over complete runs, (min-max) across runs.

| Metric | Baseline (plain API) | Pipeline |
|---|---|---|
| Coverage of gold facts | 100% (100%-100%) | 97% (94%-99%) |
| Single-student facts kept (gaps) | 100% (100%-100%) | 100% (100%-100%) |
| Sentences adding content no student wrote | 20% (18%-22%) | 8% (4%-11%) |
| Personal remarks leaked into class notes | 22% (22%-22%) | 0% (0%-0%) |
| Contradictions: both kept (of 8) | 0.00 (0.00-0.00) | 7.00 (7.00-7.00) |
| Contradictions: right only (of 8) | 8.00 (8.00-8.00) | 1.00 (1.00-1.00) |
| Contradictions: wrong only (of 8) | 0.00 (0.00-0.00) | 0.00 (0.00-0.00) |
| Contradictions: dropped (of 8) | 0.00 (0.00-0.00) | 0.00 (0.00-0.00) |
| Time per run (all weeks) | 390.85 (327.10-454.60)s | 237.53 (219.90-263.10)s |

Pipeline only:

| Metric | Value |
|---|---|
| Claims verified against their citations | 95% (92%-96%) |
| Claims re-attributed to another statement (topic fallback) | 1% (1%-1%) |
| Claims withheld as unsupported | 4% (2%-6%) |
| Citation precision | 100% (100%-100%) |
| Citation recall (share of a fact's writers cited) | 99% (98%-99%) |
| Planted contradictions detected by NLI | 25% (25%-25%) |
| Flagged disagreements that are planted ones | 9% (9%-9%) |
| Disagreements flagged in total | 44.00 (44.00-44.00) |

Failed runs:

- week 3 run 1 baseline: RuntimeError: DeepSeek gave no usable JSON (invalid JSON)

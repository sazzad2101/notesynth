# Evaluation corpus v1 - FROZEN 15 October 2026

Machine Learning, weeks 1-4. 72 gold facts, 6 simulated students per week,
3 planted gaps and 2 planted contradictions per week (12 gaps, 8 contradictions in total).

Built by eval/build_corpus_v1.py from eval/corpus_v1_data.py (synthetic, AI-assisted,
checked by the student).

Rule (IR Table 3.4): this corpus is never edited in response to results. Any change
means a new version (v2), and results are reported against the version they used.
Check integrity with:  cd eval/corpus/v1 && shasum -a 256 -c MANIFEST.sha256

# Evaluation corpus v3 (HELD-OUT) - FROZEN 17 October 2026

New module (Computer Networks), 8 students, 4 weeks: 76 facts, 12 subtle contradictions
(one where more students wrote the wrong version), 12 gaps, 26 personal remarks in new forms, plus
filter traps and context lines. Built by eval/build_corpus_v3.py from eval/corpus_v3_data.py.

Held-out: built AFTER the pipeline design was frozen (Experiment 5, 17 Oct 2026). Nothing in the
pipeline may be changed in response to results on v3; a change means a new held-out set (v4).
Rule: never edited in response to results.
Check: cd eval/corpus/v3 && shasum -a 256 -c MANIFEST.sha256

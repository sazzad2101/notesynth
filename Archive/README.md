# Archive

Things NoteSynth no longer needs to run, kept because they are the evidence and history for the FYP report.
Moved here on 8 Nov 2026 (nothing was deleted). The app, its tests, data and launchers stay in the main folder.

| Folder | What it is | Report use |
|---|---|---|
| `research/spikes/` | The 15 Oct 2026 spikes: GPU, NLI, embeddings, forced citations, OCR bake-off, model comparison, DeepSeek direct - scripts and their saved results (`SPIKE-RESULTS.md`, `MODEL-COMPARISON.md`, `OCR-BAKEOFF.md` ...) | Ch 3/4: technology choices |
| `research/eval/` | The evaluation corpora (v1, v2, v3 held-out), Experiments 1-5 and the final evaluation, with every run's output in `eval/runs/` | Ch 4.5: model evaluation |
| `launchers/` | The double-click launchers for the above (RUN-SPIKES, RUN-EXPERIMENT-1..5, RUN-FINAL-EVALUATION, COMPARE-MODELS, OCR-BAKEOFF, DEBUG-OCR, SETUP-DEEPSEEK) and the old design switcher (DESIGN-NEW / DESIGN-ORIGINAL) | - |
| `old/e2e-test-run-2026-10-18/` | The first browser click-through test run (18 Oct) | Ch 5: testing history |
| `old/old-v1-schema/` | The first database schema and demo script (before the 13 Oct restart) | - |

These launchers and scripts expect to sit in the main folder, so they don't run from here. To re-run one, move
it (and its `eval/` or `spikes/` folder) back next to START-NOTESYNTH first. The detailed write-ups are in
`docs/RESEARCH-LOG.md`.

Old database backups (before the ERP notes, the HCI class, the rename) are in `data/backups/` - not here, because
`data/` never goes to GitHub.

**10 Nov 2026:** `design-before-liquid-glass-2026-11-10/ui-and-look.zip` - the whole interface (notesynth/ui, design.py,
design.toml, launchers) exactly as it was before the liquid glass design (app45). Normally not needed: SWITCH-DESIGN
-> 2 brings that look back without unzipping anything.

# NoteSynth

LLM-based multi-document synthesis for collaborative student note sharing.

APU Final Year Project — Sazzad Bin Azhar (TP080218)
Supervisor: Ts. Dr. Maythem Kamal Abbas Al-Adilee

## Status

Sprint 0 — environment, schema and evaluation corpus.

## Getting started

See `SETUP.md`. Every working session starts with:

```bash
cd ~/A/Study/"FYP System Development"/notesynth
source .venv/bin/activate
```

## Layout

```
notesynth/pipeline/   the AI pipeline. Imports nothing from api/ or ui/.
notesynth/api/        FastAPI. Thin - calls pipeline, persists results.
notesynth/ui/         Streamlit. Talks to api/ over HTTP only.
notesynth/adapters/   the only files that name an external provider.
eval/                 evaluation harness. Imports pipeline/ directly.
eval/corpus/          the frozen evaluation corpus. Do not edit after tagging.
spikes/               one-off scripts that test technical assumptions.
tests/                pytest.
```

The rule that matters: `eval/` never imports the web layer. If evaluation can only
run through the UI, it stops being run.

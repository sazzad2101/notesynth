#!/bin/bash
# Double-click. Experiment 1: plain API vs the NoteSynth pipeline on the frozen test set.
# 4 weeks x 3 runs x 2 systems, each graded against the answer key. About 20-40 minutes.
# Results: eval/runs/E1-<date>/RESULTS.md
cd "$(dirname "$0")" || exit 1
clear
echo "Experiment 1: baseline vs pipeline"
echo "=================================="
echo "This takes 20-40 minutes. Leave this window open (the Mac is kept awake meanwhile)."
caffeinate -i .venv/bin/python eval/experiment_1.py
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

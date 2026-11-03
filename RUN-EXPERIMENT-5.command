#!/bin/bash
# Double-click. (~3-8 min, under $0.05)
# Experiment 5: subtle-edit stress test - 40 small edits of real facts, NLI vs DeepSeek check.
cd "$(dirname "$0")" || exit 1
clear
echo "Experiment 5: subtle-edit stress test"; echo "====================================="; echo "Leave this window open."; echo
caffeinate -i .venv/bin/python eval/experiment_5.py --e1 eval/runs/E1-20261015-2152 --e3 eval/runs/E3-20261015-2304
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

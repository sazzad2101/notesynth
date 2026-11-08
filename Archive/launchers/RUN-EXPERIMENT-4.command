#!/bin/bash
# Double-click. (~3-8 min, under $0.10)
# Experiment 4: fact-checker round 2 - DeepSeek second opinion on the 333 sentences from Experiment 3.
cd "$(dirname "$0")" || exit 1
clear
echo "Experiment 4: fact-checker round 2"; echo "=================================="; echo "Leave this window open."; echo
caffeinate -i .venv/bin/python eval/experiment_4.py --e1 eval/runs/E1-20261015-2152 --e3 eval/runs/E3-20261015-2304
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

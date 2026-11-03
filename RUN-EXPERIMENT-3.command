#!/bin/bash
# Double-click. (~5-10 min, a few cents)
#  1. Experiment 2 again, now also measuring the wider disagreement detector
#  2. Experiment 3: fact-checker stress test with planted made-up sentences (no AI calls)
cd "$(dirname "$0")" || exit 1
clear
E1=eval/runs/E1-20261015-2152
echo "Experiments 2 (again) and 3"; echo "==========================="; echo "Leave this window open."; echo
echo "STEP 1/2  Experiment 2 with the wider disagreement detector"
caffeinate -i .venv/bin/python eval/experiment_2.py --e1 $E1
echo; echo "STEP 2/2  Experiment 3: fact-checker stress test"
caffeinate -i .venv/bin/python eval/experiment_3.py --e1 $E1
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

#!/bin/bash
# Double-click. Experiment 2: are the fixes working?  (~15-25 min, ~$0.30-0.50)
#  1-2. re-grade Experiment 1's saved outputs with the corrected judge (thinking high, then low)
#  3.   check whether the cheaper low-thinking judge agrees with high; pick one
#  4.   Experiment 2: new fact-checker + new disagreement detector on E1's own outputs
cd "$(dirname "$0")" || exit 1
clear
E1=eval/runs/E1-20261015-2152
echo "Experiment 2"; echo "============"; echo "Leave this window open (the Mac is kept awake)."; echo
echo "STEP 1/4  Re-grading Experiment 1 (judge thinking: high)"
caffeinate -i .venv/bin/python eval/regrade.py $E1 --effort high
echo; echo "STEP 2/4  Re-grading Experiment 1 (judge thinking: low)"
caffeinate -i .venv/bin/python eval/regrade.py $E1 --effort low
echo; echo "STEP 3/4  Do the two judges agree?"
.venv/bin/python eval/regrade.py $E1 --agreement
echo; echo "STEP 4/4  Experiment 2"
caffeinate -i .venv/bin/python eval/experiment_2.py --e1 $E1
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

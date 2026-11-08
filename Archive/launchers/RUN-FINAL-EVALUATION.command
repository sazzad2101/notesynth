#!/bin/bash
# Double-click. (~15-30 min, roughly $0.40-0.80)
# FINAL evaluation: plain DeepSeek vs the frozen NoteSynth pipeline on held-out corpus v3 (Computer Networks, 8 students).
cd "$(dirname "$0")" || exit 1
clear
echo "FINAL evaluation on held-out corpus v3"; echo "======================================"
echo "Leave this window open (the Mac is kept awake). Results appear at the end."; echo
caffeinate -i .venv/bin/python eval/final_eval.py --corpus v3 --runs 3
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

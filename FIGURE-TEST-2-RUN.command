#!/bin/bash
# Figure test, step 2: asks DeepSeek to find the figures on the test pages (using your key from .env), cuts them out,
# and scores the result. About 3-6 minutes, well under $0.20. Nothing in NoteSynth changes.
cd "$(dirname "$0")" || exit 1
clear
mkdir -p data/figure-test/results
echo "Figure test - step 2: finding figures"; echo "====================================="
{ .venv/bin/python scripts/figure_test_run.py && echo && .venv/bin/python scripts/figure_test_score.py | head -8; } 2>&1 \
  | tee data/figure-test/results/run.log
echo
read -n 1 -s -r -p "Done. Tell Claude it's finished, then press any key to close this window."

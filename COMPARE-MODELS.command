#!/bin/bash
# Double-click: runs the citation test on DeepSeek, Qwen, Kimi and Gemini via OpenRouter.
cd "$(dirname "$0")" || exit 1
clear
echo "Comparing models (a few minutes)"
echo "================================"
.venv/bin/python spikes/spike_06_compare_models.py
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

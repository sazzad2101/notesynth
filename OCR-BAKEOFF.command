#!/bin/bash
# Double-click. DeepSeek reading your handwriting (spikes/hw1, hw2). Gemini: add 'gemini' after 'deepseek' below.
# A few minutes. Results: spikes/OCR-BAKEOFF.md
cd "$(dirname "$0")" || exit 1
clear
echo "OCR bake-off: DeepSeek"
echo "================================"
.venv/bin/python spikes/spike_08_ocr_bakeoff.py deepseek-none deepseek-low deepseek
echo; echo "Results: spikes/OCR-BAKEOFF.md"
read -n 1 -s -r -p "Done. Press any key to close this window."

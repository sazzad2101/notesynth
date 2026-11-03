#!/bin/bash
# Double-click: diagnoses DeepSeek's empty replies on hw1 (5 quick variants, ~1-2 min).
cd "$(dirname "$0")" || exit 1
clear
echo "DeepSeek OCR diagnosis"; echo "======================"
.venv/bin/python spikes/debug_deepseek_ocr.py
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

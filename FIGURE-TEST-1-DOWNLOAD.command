#!/bin/bash
# Figure test, step 1: downloads openly licensed test images from Wikimedia Commons into data/figure-test/.
# Takes a minute or two. Nothing in NoteSynth changes.
cd "$(dirname "$0")" || exit 1
clear
echo "Figure test - step 1: downloading test images"; echo "============================================"
.venv/bin/python scripts/figure_test_fetch.py || { read -n 1 -s -r -p "Something went wrong. Press any key."; exit 1; }
echo
read -n 1 -s -r -p "Done. Tell Claude it's finished, then press any key to close this window."

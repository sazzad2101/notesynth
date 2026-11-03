#!/bin/bash
# Double-click: downloads the latest world list of universities and their email domains (needs internet).
# NoteSynth uses it to put a new student in their university automatically (e.g. name@du.ac.bd -> University of Dhaka).
# Universities already on NoteSynth are not changed. Restart NoteSynth afterwards to use the new list.
cd "$(dirname "$0")" || exit 1
clear
echo "Refresh the world list of universities"; echo "======================================"
.venv/bin/python scripts/refresh_universities.py || { read -n 1 -s -r -p "Refresh failed - the old list is kept. Press any key."; exit 1; }
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

#!/bin/bash
# Double-click: adds the test class "Enterprise Resource Planning" (10 weeks) to your NoteSynth database and shows
# its join code. Safe to run again - it then only shows the code. NoteSynth can be running or not.
cd "$(dirname "$0")" || exit 1
clear
echo "Add the ERP test class"; echo "======================"
export DATABASE_URL="${NOTESYNTH_DATABASE_URL:-sqlite:///$PWD/data/notesynth.db}"
.venv/bin/python scripts/add_erp_class.py || { read -n 1 -s -r -p "Something went wrong. Press any key."; exit 1; }
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

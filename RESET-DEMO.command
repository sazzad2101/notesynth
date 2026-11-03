#!/bin/bash
# Double-click to wipe the local NoteSynth database and recreate the demo class.
cd "$(dirname "$0")" || exit 1
clear
read -p "This deletes everything in the local NoteSynth database. Type yes to continue: " ok
if [ "$ok" = "yes" ]; then
  export DATABASE_URL="sqlite:///$PWD/data/notesynth.db"
  .venv/bin/python scripts/seed_demo.py --reset
fi
read -n 1 -s -r -p "Press any key to close."

#!/bin/bash
# Double-click: switch NoteSynth to the NEW design (Graphite, Quintessential, pure-black dark mode).
cd "$(dirname "$0")" || exit 1
sed -i '' 's/^preset = .*/preset = "new"/' design.toml
cp notesynth/ui/themes/streamlit-new.toml .streamlit/config.toml
echo "NoteSynth now uses the NEW design. Restart NoteSynth (close its window, double-click START-NOTESYNTH)."
read -n 1 -s -r -p "Press any key to close."

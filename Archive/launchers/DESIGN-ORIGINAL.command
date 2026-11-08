#!/bin/bash
# Double-click: switch NoteSynth back to the ORIGINAL design (how it looked before the redesign).
cd "$(dirname "$0")" || exit 1
sed -i '' 's/^preset = .*/preset = "original"/' design.toml
cp notesynth/ui/themes/streamlit-original.toml .streamlit/config.toml
echo "NoteSynth now uses the ORIGINAL design. Restart NoteSynth (close its window, double-click START-NOTESYNTH)."
read -n 1 -s -r -p "Press any key to close."

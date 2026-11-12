#!/bin/bash
# Double-click: choose how NoteSynth looks. Nothing is deleted - you can switch back and forth any time.
#   1  Liquid glass   (10 Nov 2026: glass panes over a background, own icons)          <- the current design
#   2  Flat           (the Graphite look used before liquid glass: flat colours, same pages)
#   3  Original       (how NoteSynth looked before any redesign)
cd "$(dirname "$0")" || exit 1
clear
NOW=$(grep -E '^preset *= *"' design.toml 2>/dev/null | sed -E 's/.*"(.*)".*/\1/')
echo "NoteSynth design"; echo "================"
echo "Now: ${NOW:-glass}"
echo
echo "  1  Liquid glass"
echo "  2  Flat (the look before liquid glass)"
echo "  3  Original"
echo
read -r -p "Type 1, 2 or 3 and press Enter: " A
case "$A" in
  1) P=glass ;;
  2) P=new ;;
  3) P=original ;;
  *) echo "Nothing changed."; read -n 1 -s -r -p "Press any key to close."; exit 0 ;;
esac
if grep -qE '^preset *=' design.toml 2>/dev/null; then
  sed -i '' "s/^preset *=.*/preset = \"$P\"/" design.toml
else
  echo "preset = \"$P\"" >> design.toml
fi
cp "notesynth/ui/themes/streamlit-$P.toml" .streamlit/config.toml
echo
echo "Done: NoteSynth now uses the \"$P\" design."
echo "Restart NoteSynth to see it (close its window, then double-click START-NOTESYNTH)."
read -n 1 -s -r -p "Press any key to close."

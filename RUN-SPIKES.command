#!/bin/bash
# Double-click this file in Finder. It runs every spike and writes spikes/SPIKE-RESULTS.md
cd "$(dirname "$0")" || exit 1
clear
echo "NoteSynth spikes"
echo "================"

if [ ! -x .venv/bin/python ]; then
  echo "The Python environment (.venv) is missing. Tell Claude."; read -n 1 -s -r -p "Press any key to close"; exit 1
fi
[ -f .env ] || cp .env.example .env

if ! grep -qE '^GEMINI_API_KEY=.+' .env; then
  echo
  echo "You need a Gemini API key (free):"
  echo "  1. Open https://aistudio.google.com/apikey"
  echo "  2. Click 'Create API key' and copy it"
  echo
  read -r -s -p "Paste the key here and press Enter (it won't show): " KEY; echo
  if [ -n "$KEY" ]; then
    KEY="$KEY" .venv/bin/python - <<'EOF'
import os, pathlib
p = pathlib.Path(".env"); key = os.environ["KEY"].strip()
lines = p.read_text().splitlines()
lines = [f"GEMINI_API_KEY={key}" if l.startswith("GEMINI_API_KEY=") else l for l in lines]
if not any(l.startswith("GEMINI_API_KEY=") for l in lines): lines.append(f"GEMINI_API_KEY={key}")
p.write_text("\n".join(lines) + "\n")
print("Key saved to .env")
EOF
  else
    echo "No key entered: the Gemini spike will be skipped."
  fi
fi

if ! .venv/bin/python -c "import sentencepiece, google.protobuf" 2>/dev/null; then
  echo "Installing two small libraries the handwriting model needs..."
  .venv/bin/pip install -q sentencepiece protobuf
fi

echo
echo "First run downloads about 2 GB of models. Leave this window open."
echo
.venv/bin/python spikes/run_all.py
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

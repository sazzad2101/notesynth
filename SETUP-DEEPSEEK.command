#!/bin/bash
# Double-click: saves your DeepSeek key (first time only), then tests DeepSeek directly.
cd "$(dirname "$0")" || exit 1
clear
echo "DeepSeek (direct) setup and test"
echo "================================"
[ -f .env ] || cp .env.example .env
if ! grep -qE '^DEEPSEEK_API_KEY=.+' .env; then
  echo
  echo "You need a DeepSeek API key:"
  echo "  1. Sign up at https://platform.deepseek.com"
  echo "  2. Top up a small balance (Top up / Billing). The API does not work on a zero balance."
  echo "  3. API keys > Create new API key, and copy it"
  echo
  read -r -s -p "Paste the key here and press Enter (it won't show): " KEY; echo
  [ -z "$KEY" ] && { echo "No key entered."; read -n 1 -s -r -p "Press any key to close"; exit 1; }
  KEY="$KEY" .venv/bin/python - <<'EOF'
import os, pathlib
p = pathlib.Path(".env"); key = os.environ["KEY"].strip()
lines = [l for l in p.read_text().splitlines() if not l.startswith("DEEPSEEK_API_KEY=")]
lines.append(f"DEEPSEEK_API_KEY={key}")
p.write_text("\n".join(lines) + "\n"); print("Key saved to .env")
EOF
fi
echo
.venv/bin/python spikes/spike_07_deepseek_direct.py 2>&1 | tee spikes/DEEPSEEK-DIRECT.txt
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

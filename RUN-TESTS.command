#!/bin/bash
# Double-click: runs every automated test (no AI calls, free, ~1 minute).
cd "$(dirname "$0")" || exit 1
clear
echo "NoteSynth automated tests"; echo "========================="
# one-time: libraries for passkeys and the authenticator QR code
if ! .venv/bin/python -c "import webauthn, segno" 2>/dev/null; then
  echo "Installing the security libraries (one time, needs internet)..."
  .venv/bin/pip install -q "webauthn==3.0.1" "segno==1.6.6" || { read -n 1 -s -r -p "Install failed. Press any key."; exit 1; }
fi
.venv/bin/python -m pytest -q tests/
echo
read -n 1 -s -r -p "Done. Press any key to close this window."

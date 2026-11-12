#!/bin/bash
# Double-click to run NoteSynth on this Mac. Opens in your browser.
# First run: creates the database with the demo class (Computer Networks, 8 students).
# Close this window (or press Ctrl+C) to stop NoteSynth.
cd "$(dirname "$0")" || exit 1
clear
echo "NoteSynth"; echo "========="
# one-time: libraries for passkeys and the authenticator QR code
if ! .venv/bin/python -c "import webauthn, segno" 2>/dev/null; then
  echo "Installing the security libraries (one time, needs internet)..."
  .venv/bin/pip install -q "webauthn==3.0.1" "segno==1.6.6" || { read -n 1 -s -r -p "Install failed. Press any key."; exit 1; }
fi
# one-time: the library that sends "live questions started" notifications (29 Oct)
if ! .venv/bin/python -c "import pywebpush" 2>/dev/null; then
  echo "Installing the notifications library (one time, needs internet)..."
  .venv/bin/pip install -q "pywebpush==2.5.0" || { read -n 1 -s -r -p "Install failed. Press any key."; exit 1; }
fi
# one-time: the library that writes Word files for the Download Centre (11 Nov)
if ! .venv/bin/python -c "import docx" 2>/dev/null; then
  echo "Installing the Word-file library (one time, needs internet)..."
  .venv/bin/pip install -q "python-docx==1.2.0" || { read -n 1 -s -r -p "Install failed. Press any key."; exit 1; }
fi
# a private signing key for logins, made once and kept in .env
if ! grep -q "^JWT_SECRET=..*" .env 2>/dev/null || grep -q "^JWT_SECRET=change-me" .env; then
  sed -i '' '/^JWT_SECRET=/d' .env 2>/dev/null
  echo "JWT_SECRET=$(.venv/bin/python -c 'import secrets;print(secrets.token_urlsafe(48))')" >> .env
fi
# the look: design.toml says "glass", "new" or "original"; use the matching Streamlit settings
PRESET=$(grep -E '^preset *= *"(glass|new|original)"' design.toml 2>/dev/null | sed -E 's/.*"(.*)".*/\1/')
cp "notesynth/ui/themes/streamlit-${PRESET:-glass}.toml" .streamlit/config.toml
# local runs use the SQLite file in data/ (the web deployment sets DATABASE_URL to PostgreSQL)
export DATABASE_URL="${NOTESYNTH_DATABASE_URL:-sqlite:///$PWD/data/notesynth.db}"
if [ ! -f data/notesynth.db ]; then
  echo "First run: creating the demo class..."
  .venv/bin/python scripts/seed_demo.py || { read -n 1 -s -r -p "Setup failed. Press any key."; exit 1; }
fi
mkdir -p data
echo "Starting the server (the AI models load the first time notes are combined)..."
# no email server on this Mac: emails are saved in data/outbox, and the app also shows their links so you can
# test "confirm your email" and "forgot password". Only for this computer - SHARE-WITH-A-FRIEND switches it off.
export NOTESYNTH_DEV_EMAIL_LINKS=1
.venv/bin/uvicorn notesynth.api.main:app --host 127.0.0.1 --port 8000 --log-level warning > data/api.log 2>&1 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null; exit' INT TERM EXIT
for i in $(seq 1 30); do curl -s localhost:8000/health >/dev/null && break; sleep 1; done
echo
echo "  Lecturer:  lecturer@apu.edu.my"
echo "  Students:  sazzad@mail.apu.edu.my  (class rep), jason.tan@siswa.um.edu.my  (other university), ..."
echo "  Password:  notesynth123"
echo
echo "Opening http://localhost:8501 ... (keep this window open; close it to stop)"
(sleep 4; open "http://localhost:8501") &
caffeinate -i .venv/bin/streamlit run notesynth/ui/app.py --server.port 8501 --server.address 127.0.0.1 --server.headless true

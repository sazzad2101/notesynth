#!/bin/bash
# Double-click to let friends use NoteSynth from anywhere, through a temporary web address.
# Your Mac is the server: keep this window open, the Mac plugged in and the lid open.
# Close this window (or press Ctrl+C) to stop sharing - the address stops working straight away.
# Uses a free Cloudflare "quick tunnel" (no account). A new random address is made every time.
cd "$(dirname "$0")" || exit 1
clear
echo "NoteSynth - share with a friend"; echo "==============================="
fail() { echo; echo "$1"; read -n 1 -s -r -p "Press any key to close."; exit 1; }

# stop a NoteSynth that is already running (START-NOTESYNTH uses the same ports)
for p in 8000 8501; do lsof -ti tcp:$p | xargs kill 2>/dev/null; done
sleep 1

# one time: the tunnel program (Cloudflare's cloudflared, kept in tools/)
mkdir -p tools data
if [ ! -x tools/cloudflared ]; then
  echo "Downloading the tunnel program (one time, ~20 MB)..."
  ARCH=$(uname -m); [ "$ARCH" = "arm64" ] || ARCH=amd64
  curl -fsSL "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-$ARCH.tgz" -o tools/cf.tgz \
    && tar -xzf tools/cf.tgz -C tools && rm -f tools/cf.tgz && chmod +x tools/cloudflared \
    || fail "Couldn't download the tunnel program. Check the internet connection and try again."
fi

# the same set-up as START-NOTESYNTH
if ! .venv/bin/python -c "import webauthn, segno" 2>/dev/null; then
  echo "Installing the security libraries (one time)..."
  .venv/bin/pip install -q "webauthn==3.0.1" "segno==1.6.6" || fail "Install failed."
fi
# one-time: the library that sends "live questions started" notifications (29 Oct)
if ! .venv/bin/python -c "import pywebpush" 2>/dev/null; then
  echo "Installing the notifications library (one time, needs internet)..."
  .venv/bin/pip install -q "pywebpush==2.5.0" || fail "Install failed."
fi
# one-time: the library that writes Word files for the Download Centre (11 Nov)
if ! .venv/bin/python -c "import docx" 2>/dev/null; then
  echo "Installing the Word-file library (one time, needs internet)..."
  .venv/bin/pip install -q "python-docx==1.2.0" || fail "Install failed."
fi
if ! grep -q "^JWT_SECRET=..*" .env 2>/dev/null || grep -q "^JWT_SECRET=change-me" .env; then
  sed -i '' '/^JWT_SECRET=/d' .env 2>/dev/null
  echo "JWT_SECRET=$(.venv/bin/python -c 'import secrets;print(secrets.token_urlsafe(48))')" >> .env
fi
PRESET=$(grep -E '^preset *= *"(glass|new|original)"' design.toml 2>/dev/null | sed -E 's/.*"(.*)".*/\1/')
cp "notesynth/ui/themes/streamlit-${PRESET:-glass}.toml" .streamlit/config.toml
export DATABASE_URL="${NOTESYNTH_DATABASE_URL:-sqlite:///$PWD/data/notesynth.db}"
if [ ! -f data/notesynth.db ]; then
  echo "First run: creating the demo class..."
  .venv/bin/python scripts/seed_demo.py || fail "Setup failed."
fi

# two tunnels: one for the app, one for the small pages the API serves (passkeys, projector code)
echo "Opening the tunnels (about 10 seconds)..."
tools/cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8501 > data/tunnel-app.log 2>&1 &
T1=$!
tools/cloudflared tunnel --no-autoupdate --url http://127.0.0.1:8000 > data/tunnel-api.log 2>&1 &
T2=$!
API_PID=""
trap 'kill $T1 $T2 $API_PID 2>/dev/null; exit' INT TERM EXIT
# a quick-tunnel address always has hyphens (e.g. https://brave-ocean-tree-lamp.trycloudflare.com);
# requiring one skips cloudflared's own api.trycloudflare.com, which also appears in the log
url_of() { grep -oE "https://[a-z0-9]+(-[a-z0-9]+)+\.trycloudflare\.com" "$1" | head -1; }
for i in $(seq 1 45); do
  APP=$(url_of data/tunnel-app.log); PAGES=$(url_of data/tunnel-api.log)
  [ -n "$APP" ] && [ -n "$PAGES" ] && break
  sleep 1
done
[ -n "$APP" ] && [ -n "$PAGES" ] || fail "The tunnel didn't open (details in data/tunnel-app.log). Some university or office Wi-Fi blocks it - try a phone hotspot."

# tell NoteSynth its public addresses (links, passkeys, the projector page)
export UI_URL="$APP" PUBLIC_API_URL="$PAGES" PASSKEY_RP_ID="${PAGES#https://}" PASSKEY_ORIGINS="$PAGES"
# never show email links on the page while others can reach it (anyone could reset anyone's password).
# Emails your friend triggers are saved in data/outbox on this Mac - forward a link to them if they need it.
export NOTESYNTH_DEV_EMAIL_LINKS=0
.venv/bin/uvicorn notesynth.api.main:app --host 127.0.0.1 --port 8000 --log-level warning > data/api.log 2>&1 &
API_PID=$!
for i in $(seq 1 30); do curl -s localhost:8000/health >/dev/null && break; sleep 1; done

printf "%s" "$APP" | pbcopy
echo
echo "  Send your friend this address (already copied - just paste it):"
echo
echo "      $APP"
echo
echo "  Demo logins (password for all: notesynth123)"
echo "    Lecturer:  lecturer@apu.edu.my      Admin: admin@apu.edu.my"
echo "    Students:  sazzad@mail.apu.edu.my (class rep), daniel@mail.apu.edu.my, arjun@mail.apu.edu.my, ..."
echo "  Friends with an APU email can also create their own account."
echo
echo "  Anyone with the address can open the sign-in page, so share it only with people you trust."
echo "  It can take up to a minute before the address works. Keep this window open; close it to stop."
(sleep 8; open "$APP") &
caffeinate -i .venv/bin/streamlit run notesynth/ui/app.py --server.port 8501 --server.address 127.0.0.1 --server.headless true

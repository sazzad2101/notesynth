#!/bin/bash
cd /home/claude/ns
export REQUIRE_EMAIL_VERIFICATION=${REQ:-false} NOTESYNTH_DEV_EMAIL_LINKS=1 MAIL_OUTBOX=/tmp/claude-0/-home-claude/404025e6-42e9-5b04-9ac8-8e77f4b90374/scratchpad/outbox
export DATABASE_URL=sqlite:////tmp/claude-0/-home-claude/404025e6-42e9-5b04-9ac8-8e77f4b90374/scratchpad/dev.db
rm -f /tmp/claude-0/-home-claude/404025e6-42e9-5b04-9ac8-8e77f4b90374/scratchpad/dev.db /tmp/claude-0/-home-claude/404025e6-42e9-5b04-9ac8-8e77f4b90374/scratchpad/E2E/results.json; rm -rf data/uploads_e2e
python scripts/seed_demo.py >/dev/null
(nohup python /tmp/claude-0/-home-claude/404025e6-42e9-5b04-9ac8-8e77f4b90374/scratchpad/dev_api.py > /tmp/claude-0/-home-claude/404025e6-42e9-5b04-9ac8-8e77f4b90374/scratchpad/api.log 2>&1 &)
(nohup streamlit run notesynth/ui/app.py --server.headless true --server.port 8501 > /tmp/claude-0/-home-claude/404025e6-42e9-5b04-9ac8-8e77f4b90374/scratchpad/ui.log 2>&1 &)
sleep 7; curl -s localhost:8000/health

#!/bin/bash
cd "$(dirname "$0")"
pkill -f "[s]treamlit run" ; pkill -f "[d]ev_api.py"; sleep 1
./restart.sh > /dev/null
for s in "$@"; do echo "=== $s"; timeout 600 python $s 2>&1 | grep -E "PASS|FAIL|Error|Timeout|line [0-9]+, in main"; done
echo "=== DONE"

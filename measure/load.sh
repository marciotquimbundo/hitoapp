#!/bin/bash
# load.sh PATH... : every variant on this runner, interleaved
set -euo pipefail
cd "$(dirname "$0")/.."; . measure/server.sh; docker volume create music >/dev/null
echo "runner cpus $(nproc) mem $(free -m | awk '/Mem/{print $2}') MB, albums $ALBUMS"
S='{'; p=18100
for v in ${LOADV:-base:base:0 head:head:0}; do IFS=: read n i c <<<"$v"; prepare $n $c; up $n $i $p; docker pause $n >/dev/null; S="$S\"$n\":$p,"; p=$((p+1)); done; S="${S%,}}"
P=$(python3 -c "import json,sys;print(json.dumps(sys.argv[1:]))" "$@")
taskset -c 3 node measure/cells.mjs "{\"servers\":$S,\"paths\":$P,\"conc\":[1,5,20,50],\"rounds\":3,\"secs\":3,\"probe\":\"me\"}"
for n in base head; do docker unpause $n >/dev/null 2>&1 || true; docker logs $n 2>&1 | grep -iE 'error|panic' | tail -3 || true; done

#!/bin/bash
# One case per job: CASE = real50 | wav1000 | tiny | slow | first | safety. Base and head share the runner.
set -euo pipefail
cd "$(dirname "$0")/.."; mkdir -p results
export W=/mnt/hito-lab; sudo mkdir -p $W; sudo chown "$USER" $W
df -h / $W | tail -2; nproc
python3 measure/rescan.py "$CASE" 2>&1 | tee "results/$CASE.txt"

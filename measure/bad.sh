#!/bin/bash
# bad.sh CASE VARIANTS_JSON
set -euo pipefail
cd "$(dirname "$0")/.."; export TOK=$(python3 -c "import secrets;print(secrets.token_hex(32))"); docker volume create music >/dev/null
if [ "$1" = scan ]; then A=$ALBUMS; mkdir -p seed; chmod 777 seed
  docker run --rm --entrypoint sh -v $PWD/seed:/s hito-lab:base -c "ffmpeg -loglevel error -y -f lavfi -i anoisesrc=d=$((A*11)):c=pink:r=22050:a=0.5:seed=7 -ac 1 -c:a libmp3lame -b:a 8k -reservoir 0 -write_xing 0 -id3v2_version 0 /s/noise.mp3"
  docker run --rm -v $PWD:/w:ro -v music:/music node:22-bookworm-slim sh -c "mkdir -p /music/Big && node /w/rig/gen.mjs /music/Big /w/seed/noise.mp3 $A && echo '{\"version\":1,\"directories\":[{\"id\":\"big\",\"name\":\"Big\",\"root\":\"/music/Big\"}]}' > /music/storage.json && chmod -R a+rX /music"; export MANIFEST=1; fi
echo "runner cpus $(nproc) mem $(free -m | awk '/Mem/{print $2}') MB, albums $ALBUMS, case $1"
taskset -c 3 node measure/bad.mjs "$1" "$2"

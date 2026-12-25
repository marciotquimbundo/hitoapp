#!/bin/bash
# Starts base (18080) and, if built, head (18081) on the same synthetic library, then runs measure/<name>.sh
set -euo pipefail
cd "$(dirname "$0")/.."; mkdir -p results; M=$(jq -r .measure request.json); A=${ALBUMS:-$(jq -r .albums request.json)}; export A; [ "${MODE:-}" = heavy ] && cp rig/gen-heavy.mjs rig/gen.mjs
docker volume create music >/dev/null; mkdir -p seed; chmod 777 seed
docker run --rm --entrypoint sh -v $PWD/seed:/s hito-lab:base -c "ffmpeg -loglevel error -y -f lavfi -i anoisesrc=d=$((A*11)):c=pink:r=22050:a=0.5:seed=7 -ac 1 -c:a libmp3lame -b:a 8k -reservoir 0 -write_xing 0 -id3v2_version 0 /s/noise.mp3"
docker run --rm -v $PWD:/w:ro -v music:/music node:22-bookworm-slim sh -c "mkdir -p /music/Big && node /w/rig/gen.mjs /music/Big /w/seed/noise.mp3 $A && echo '{\"version\":1,\"directories\":[{\"id\":\"big\",\"name\":\"Big\",\"root\":\"/music/Big\"}]}' > /music/storage.json && chmod -R a+rX /music"
export VARIANTS=base; docker image inspect hito-lab:head >/dev/null 2>&1 && VARIANTS="base head"
start() { docker run -d --name $1 --cpus 4 --memory 4g --dns 127.0.0.1 -p 127.0.0.1:$2:8080 -v $1-data:/data -v music:/music:ro -e HITO_PUBLIC_ORIGIN=http://localhost:$2 -e HITO_STORAGE_MANIFEST=/music/storage.json -e RUST_LOG=info ${EXTRA:-} hito-lab:$1 >/dev/null; for i in $(seq 60); do curl -sf localhost:$2/health >/dev/null && return; sleep 1; done; docker logs $1; exit 1; }
export -f start
bash measure/$M.sh 2>&1 | tee results/$M.txt

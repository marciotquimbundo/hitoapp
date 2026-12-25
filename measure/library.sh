#!/bin/bash
# library.sh ALBUMS OUT : scan a synthetic library with the base build and save a quiet copy of its database
set -euo pipefail
cd "$(dirname "$0")/.."; A=$1; O=$2; mkdir -p "$O" seed; chmod 777 seed
gunzip -c images/image-base/image.tar.gz | docker load >/dev/null
docker volume create music >/dev/null
docker run --rm --entrypoint sh -v $PWD/seed:/s hito-lab:base -c "ffmpeg -loglevel error -y -f lavfi -i anoisesrc=d=$((A*11)):c=pink:r=22050:a=0.5:seed=7 -ac 1 -c:a libmp3lame -b:a 8k -reservoir 0 -write_xing 0 -id3v2_version 0 /s/noise.mp3"
docker run --rm -v $PWD:/w:ro -v music:/music node:22-bookworm-slim sh -c "mkdir -p /music/Big && node /w/rig/gen.mjs /music/Big /w/seed/noise.mp3 $A && echo '{\"version\":1,\"directories\":[{\"id\":\"big\",\"name\":\"Big\",\"root\":\"/music/Big\"}]}' > /music/storage.json && chmod -R a+rX /music"
docker run -d --name lib --dns 127.0.0.1 -p 127.0.0.1:18080:8080 -v lib-data:/data -v music:/music:ro -e HITO_PUBLIC_ORIGIN=http://localhost:18080 -e HITO_STORAGE_MANIFEST=/music/storage.json -e RUST_LOG=info hito-lab:base >/dev/null
for i in $(seq 60); do curl -sf localhost:18080/health >/dev/null && break; sleep 1; done
(cd rig && python3 setup.py >/dev/null && python3 - $((A*10)) <<'P'
import sys, time
from h import H
h = H(); want = int(sys.argv[1]); t = time.time(); shown = 0
l = h.get('/api/v1/libraries')[0]['id']
while time.time() - t < 3000:
    f = h.get(f'/api/v1/libraries/{l}/folders'); f = f if isinstance(f, list) else f.get('items', f); j = f[0].get('latest_job') or {}
    n = h.get('/api/v1/recordings?limit=1')['total']
    if time.time() - shown > 60: shown = time.time(); print(round(time.time() - t), 's', n, j.get('state'), j.get('progress'), flush=True)
    if n >= want and j.get('state') not in ('running', 'queued', 'pending'): print('done', n, j.get('state'), round(time.time() - t), 's'); break
    time.sleep(5)
P
)
sleep 20; docker stop -t 20 lib >/dev/null
docker run --rm -v lib-data:/d -v "$O":/o node:22-bookworm-slim sh -c 'cp -a /d/. /o/; chmod -R a+rwX /o'
python3 measure/prep.py "$O/hito.db"; ls -la "$O"

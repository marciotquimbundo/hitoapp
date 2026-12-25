set -euo pipefail
ORIGIN=http://localhost:19000; IMG=mcr.microsoft.com/playwright:v1.56.1-noble
serve() { docker run -d --name $1 --cpus 2 --memory 2g --dns 127.0.0.1 -p 127.0.0.1:$3:8080 -v $4:/data -v music:/music:ro ${5:+-v $5:/app/web:ro} -e HITO_PUBLIC_ORIGIN=$ORIGIN -e HITO_STORAGE_MANIFEST=/music/storage.json -e RUST_LOG=warn hito-lab:$2 >/dev/null; for i in $(seq 60); do curl -sf localhost:$3/health >/dev/null && return; sleep 1; done; docker logs $1; exit 1; }
for v in base head; do
  id=$(docker create hito-lab:$v); docker cp -q $id:/app/web web-$v-b; docker rm $id >/dev/null; chmod -R a+rwX web-$v-b
  printf '\n;window.__release="b";\n' >> web-$v-b/assets/app.js; printf '\n/* release b */\n' >> web-$v-b/assets/app.css; touch -d '1 hour ago' web-$v-b/assets/*
done
serve seed base 18080 seed-data; python3 rig/setup.py | cut -c1-120
python3 - <<'P'
import sys,time; sys.path.insert(0,'rig')
from h import H
h=H(); last=None; same=0
while same<4:
    n=h.get('/api/v1/recordings?limit=1').get('total'); same=same+1 if n==last and n else 0; last=n; time.sleep(3)
print('tracks', last)
P
docker stop seed >/dev/null; docker rm seed >/dev/null
for d in base-a base-b head-a head-b; do docker volume create $d >/dev/null; docker run --rm -v seed-data:/s:ro -v $d:/d debian:bookworm-slim cp -a /s/. /d/; done
serve base-a base 18080 base-a; serve head-a head 18081 head-a; serve base-b base 18082 base-b $PWD/web-base-b; serve head-b head 18083 head-b $PWD/web-head-b
for p in 18081 18082 18083; do cp rig/.session-18080 rig/.session-$p; done
chrome() { docker run --rm --network host --ipc=host -v $PWD:/w -w /w $IMG node measure/asset-cache.mjs "$@"; }
if [ "$CASE" = checks ]; then python3 measure/asset-cache-headers.py || FAILED=1; chrome checks || FAILED=1; [ -z "${FAILED:-}" ]; else chrome time $CASE; python3 measure/asset-cache-summary.py results/*.jsonl; fi

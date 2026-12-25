set -euo pipefail
read -r KIND P <<< "$SHARD"
start base 18080; (cd rig && python3 ../measure/bulk-prep.py $P)
docker rm -f base >/dev/null
docker run --rm -u 0 --entrypoint sh -v base-data:/a:ro -v head-data:/b hito-lab:base -c 'cp -a /a/. /b/ && chown hito:hito /b'
if [ $KIND = drop ]; then
  p=18080; for v in base head; do docker run -d --name $v --cpus 2 --memory 4g --dns 127.0.0.1 -p 127.0.0.1:$((p+10000)):8080 -v $v-data:/data -v music:/music:ro -e HITO_PUBLIC_ORIGIN=http://localhost:$p -e HITO_STORAGE_MANIFEST=/music/storage.json hito-lab:$v >/dev/null; p=$((p+1)); done; sleep 6
else start base 18080; start head 18081; fi
mkdir -p /tmp/pw; cp measure/bulk.mjs /tmp/pw/; cp rig/cookie /tmp/pw/; cd /tmp/pw; npm init -y >/dev/null; npm i --silent playwright@1.56.1 >/dev/null; npx playwright install --with-deps chromium >/tmp/pw/install.log 2>&1 || { tail -5 /tmp/pw/install.log; exit 1; }
KIND=$KIND P=$P node bulk.mjs; cp samples.jsonl $OLDPWD/results/samples-$KIND-$P.jsonl

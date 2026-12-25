# Artist page: base against head on one runner. CLONES copies of the scanned 5,000 track library are added in SQL, then Hito derives the account rows itself.
set -euo pipefail
export PYTHONPATH=$PWD/rig
again() { docker start base >/dev/null; for i in $(seq 120); do curl -sf localhost:18080/health >/dev/null && return; sleep 1; done; docker logs --tail 40 base; exit 1; }
start base 18080; python3 rig/setup.py | cut -c1-200
python3 measure/artist_page.py scan 18080 $((A*10))
docker stop base >/dev/null; V=$(docker volume inspect -f '{{.Mountpoint}}' base-data)
sudo python3 measure/artist_page_clone.py "$V/hito.db" $CLONES
again; python3 measure/artist_page.py provision 18080
docker stop base >/dev/null; docker volume create head-data >/dev/null; docker run --rm -v base-data:/a:ro -v head-data:/b --entrypoint sh --user 0 hito-lab:base -c 'cp -a /a/. /b/'
again; start head 18081; python3 measure/artist_page.py measure

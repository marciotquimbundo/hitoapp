# Home and artist list: base against head on one runner, first with no artist linked, then with 80% of artist names linked in SQL.
set -euo pipefail
export PYTHONPATH=$PWD/rig
again() { docker start $1 >/dev/null; for i in $(seq 240); do curl -sf localhost:$2/health >/dev/null && return; sleep .5; done; docker logs --tail 40 $1; exit 1; }
twin() { docker rm -f head >/dev/null 2>&1 || true; docker volume rm head-data >/dev/null 2>&1 || true; docker volume create head-data >/dev/null; docker run --rm -v base-data:/a:ro -v head-data:/b --entrypoint sh --user 0 hito-lab:base -c 'cp -a /a/. /b/'; }
start base 18080; python3 rig/setup.py | cut -c1-200
python3 measure/home_artists.py scan 18080 $((A*10))
docker stop base >/dev/null; V=$(docker volume inspect -f '{{.Mountpoint}}' base-data)
sudo python3 measure/clone.py "$V/hito.db" $CLONES
again base 18080; python3 measure/home_artists.py provision 18080
docker stop base >/dev/null; twin; again base 18080; start head 18081; python3 measure/home_artists.py unlinked
docker stop base head >/dev/null; sudo python3 measure/link.py "$V/hito.db" 0.8; twin
again base 18080; start head 18081; python3 measure/home_artists.py linked

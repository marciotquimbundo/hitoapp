# sourced: up NAME IMAGE PORT [docker args]; the server gets cores 0-2 and the client core 3
export TOK=${TOK:-$(python3 -c "import secrets;print(secrets.token_hex(32))")}
prepare() { # NAME CACHE_PAGES
  sudo rm -rf d/$1; mkdir -p d; cp -a lib d/$1; mkdir -p d/$1/hito.downloads
  python3 - d/$1/hito.db $2 <<'P'
import sqlite3, hashlib, os, struct, sys
c = sqlite3.connect(sys.argv[1]); u = c.execute('select id from users limit 1').fetchone()[0]
c.execute("insert into sessions values(?,?,unixepoch()+86400*30,unixepoch(),unixepoch(),'bench')", (hashlib.sha256(os.environ['TOK'].encode()).hexdigest(), u)); c.commit()
c.execute('pragma wal_checkpoint(truncate)'); c.close()
f = open(sys.argv[1], 'r+b'); f.seek(48); f.write(struct.pack('>I', int(sys.argv[2]))); f.close()
P
  rm -f d/$1/hito.db-wal d/$1/hito.db-shm; chmod 700 d/$1/hito.downloads; chmod 600 d/$1/*key* 2>/dev/null || true; sudo chown -R 10001:10001 d/$1; }
up() { # NAME IMAGE PORT [docker args]
  local n=$1 i=$2 p=$3; shift 3
  docker run -d --name $n ${LIMITS:---cpuset-cpus 0-2 --memory 4g} --dns 127.0.0.1 -p 127.0.0.1:$p:8080 -v $PWD/d/$n:/data -v music:/music -e HITO_PUBLIC_ORIGIN=http://localhost:$p -e HITO_FOLDER_WATCH=off ${MANIFEST:+-e HITO_STORAGE_MANIFEST=/music/storage.json} -e RUST_LOG=${LOG:-warn} "$@" hito-lab:$i >/dev/null
  for x in $(seq 150); do curl -sf localhost:$p/health >/dev/null && return; sleep .2; done; docker logs $n | tail -20; exit 1; }

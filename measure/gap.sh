#!/bin/bash
# gap.sh : which statements one track list request runs, which files it reads, and how 3.46.0 plans them
set -euo pipefail
cd "$(dirname "$0")/.."; . measure/server.sh; docker volume create music >/dev/null; sudo apt-get install -y -q strace >/dev/null 2>&1 || true
prepare trace 0; LOG=warn,sqlx=debug up trace base 18100 -e HITO_LOG_FORMAT=json
get() { curl -s -o /dev/null -w "$1 %{http_code} %{size_download} bytes %{time_total}s\n" -H "Cookie: hito_session=$TOK" -H 'X-Hito-Request: 1' "localhost:18100/api/v1/$1"; }
for i in 1 2 3 4 5 6; do get 'recordings?limit=50'; done; sleep 1; docker logs trace > results/before.log 2>&1; get 'recordings?limit=50'; sleep 1; docker logs trace > results/after.log 2>&1
tail -n +$(($(wc -l < results/before.log)+1)) results/after.log > results/one-request.jsonl; wc -l results/one-request.jsonl
python3 measure/statements.py results/one-request.jsonl
PID=$(docker inspect -f '{{.State.Pid}}' trace)
for r in 'recordings?limit=50' home 'artists?limit=20'; do sudo timeout -s INT 6 strace -f -y -e trace=pread64,read -o results/strace.txt -p $PID & sleep 1.5; get "$r"; wait || true; echo "reads by file for one $r"; sudo grep -oE '(pread64|read)\([0-9]+<[^>]*>' results/strace.txt | sed 's/([0-9]*</ /' | sort | uniq -c | sort -rn | head -6; sudo grep -oE 'pread64\([0-9]+</data/hito.db>.*' results/strace.txt | awk -F, '{print $NF}' | sort | uniq -c | sort -rn | awk '{n++; t+=$1} END{print "distinct pages", n, "page reads", t}'; done
sudo rm -f results/strace.txt; docker stop trace >/dev/null
mkdir -p src && cd src && cargo init -q --name x . && cargo add -q libsqlite3-sys@=0.30.1 && cargo fetch -q; cd ..
C=$(ls -d ~/.cargo/registry/src/*/libsqlite3-sys-0.30.1/sqlite3)
F="-O3 -shared -fPIC -DSQLITE_CORE -DSQLITE_DEFAULT_FOREIGN_KEYS=1 -DSQLITE_ENABLE_API_ARMOR -DSQLITE_ENABLE_COLUMN_METADATA -DSQLITE_ENABLE_DBSTAT_VTAB -DSQLITE_ENABLE_FTS3 -DSQLITE_ENABLE_FTS3_PARENTHESIS -DSQLITE_ENABLE_FTS5 -DSQLITE_ENABLE_JSON1 -DSQLITE_ENABLE_LOAD_EXTENSION=1 -DSQLITE_ENABLE_RTREE -DSQLITE_ENABLE_STAT4 -DSQLITE_SOUNDEX -DSQLITE_THREADSAFE=1 -DSQLITE_USE_URI -DHAVE_USLEEP=1 -DHAVE_ISNAN -D_POSIX_THREAD_SAFE_FUNCTIONS -DHAVE_LOCALTIME_R"
gcc $F -DSQLITE_ENABLE_MEMORY_MANAGEMENT "$C/sqlite3.c" -o on.so -lm -lpthread -ldl & gcc $F "$C/sqlite3.c" -o off.so -lm -lpthread -ldl; wait
sudo chmod -R a+rwX d/trace
for l in on off; do python3 measure/sqlite_ab.py ./$l.so results/statements.json d/trace/hito.db; done
python3 -c "import sqlite3;print('host',sqlite3.sqlite_version)"; node -p "'node '+process.version+' sqlite '+process.versions.sqlite"

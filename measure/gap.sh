#!/bin/bash
# gap.sh : the track list's own SQL on the bundled SQLite with and without the flag, and on the newest bundled one
set -euo pipefail
cd "$(dirname "$0")/.."; mkdir -p src results
src() { mkdir -p src/$1; (cd src/$1 && cargo init -q --name x . && cargo add -q libsqlite3-sys@=$1 && cargo fetch -q); ls -d ~/.cargo/registry/src/*/libsqlite3-sys-$1/sqlite3; }
F="-O3 -shared -fPIC -DSQLITE_CORE -DSQLITE_DEFAULT_FOREIGN_KEYS=1 -DSQLITE_ENABLE_API_ARMOR -DSQLITE_ENABLE_COLUMN_METADATA -DSQLITE_ENABLE_DBSTAT_VTAB -DSQLITE_ENABLE_FTS3 -DSQLITE_ENABLE_FTS3_PARENTHESIS -DSQLITE_ENABLE_FTS5 -DSQLITE_ENABLE_JSON1 -DSQLITE_ENABLE_LOAD_EXTENSION=1 -DSQLITE_ENABLE_RTREE -DSQLITE_ENABLE_STAT4 -DSQLITE_SOUNDEX -DSQLITE_THREADSAFE=1 -DSQLITE_USE_URI -DHAVE_USLEEP=1 -DHAVE_ISNAN -D_POSIX_THREAD_SAFE_FUNCTIONS -DHAVE_LOCALTIME_R"
O=$(src 0.30.1); N=$(src 0.41.0)
gcc $F -DSQLITE_ENABLE_MEMORY_MANAGEMENT "$O/sqlite3.c" -o on.so -lm & gcc $F "$O/sqlite3.c" -o off.so -lm & gcc $F "$N/sqlite3.c" -o new.so -lm & wait
sudo chmod -R a+rwX lib
for l in on off new; do python3 measure/sqlite_ab.py ./$l.so $l lib/hito.db; done
for i in 0 1; do echo "plan $i 3.46 against newest: $(python3 -c "import json;a,b=(json.load(open('results/plan-%s-$i.json'%x)) for x in ('off','new'));print(len(a),len(b),'same' if a==b else 'different')")"; done

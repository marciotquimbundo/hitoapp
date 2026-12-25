# sqlite_ab.py LIB LABEL DB : the track list's count and page statements on one SQLite build, with page counters, plan and pool rotation
import ctypes as C, json, re, sqlite3, sys, time, threading
V = C.c_void_p; L = C.CDLL(sys.argv[1]); label = sys.argv[2]; db = sys.argv[3]
for n, a in {'open_v2': [C.c_char_p, C.POINTER(V), C.c_int, C.c_char_p], 'prepare_v2': [V, C.c_char_p, C.c_int, C.POINTER(V), V], 'step': [V], 'finalize': [V], 'exec': [V, C.c_char_p, V, V, V], 'errmsg': [V], 'column_text': [V, C.c_int], 'close': [V], 'db_status': [V, C.c_int, C.POINTER(C.c_int), C.POINTER(C.c_int), C.c_int]}.items(): getattr(L, 'sqlite3_' + n).argtypes = a
L.sqlite3_errmsg.restype = L.sqlite3_column_text.restype = L.sqlite3_libversion.restype = C.c_char_p
c = sqlite3.connect(db); u = c.execute('select id from users limit 1').fetchone()[0]
if label == 'on': print('tables', {t: c.execute(f'select count(*) from {t}').fetchone()[0] for t in ('recordings', 'personal_recording_metadata', 'recording_group_members', 'likes', 'library_members', 'account_releases', 'listening_history')}, 'pages', c.execute('pragma page_count').fetchone()[0], 'stat tables', c.execute("select count(*) from sqlite_schema where name like 'sqlite_stat%'").fetchone()[0])
if label == 'on': print('index and table pages', c.execute("select name,count(*) n from dbstat group by 1 order by 2 desc limit 12").fetchall())
c.close(); host = open(db.replace('hito.db', 'hito.device-id')).read().strip(); val = {'u': f"'{u}'", 'h': f"'{host}'", 'unk': "'Unknown album'", 'limit': '50', 'offset': '0'}
S = [re.sub(r':(unk|limit|offset|u|h)\b', lambda m: val[m[1]], q) for q in json.load(open('measure/list-sql.json'))]
def run(d, q):
    s = V(); assert L.sqlite3_prepare_v2(d, q.encode(), -1, C.byref(s), None) == 0, L.sqlite3_errmsg(d); rows = []; explain = q.startswith('explain')
    while True:
        r = L.sqlite3_step(s)
        if r != 100: assert r == 101, L.sqlite3_errmsg(d); break
        rows.append(L.sqlite3_column_text(s, 3 if explain else 0))
    L.sqlite3_finalize(s); return rows
def counters(d):
    o = []
    for op in (7, 8): a, b = C.c_int(), C.c_int(); L.sqlite3_db_status(d, op, C.byref(a), C.byref(b), 1); o.append(a.value)
    return o
def conn(pages):
    d = V(); assert L.sqlite3_open_v2(db.encode(), C.byref(d), 1 | 0x8000, None) == 0
    if pages: L.sqlite3_exec(d, f'pragma cache_size={pages}'.encode(), None, None, None)
    return d
ver = L.sqlite3_libversion().decode()
for pages in (0, 1000, 2000, 4000, 16000):
    d = conn(pages)
    for i, q in enumerate(S):
        run(d, q); counters(d); t = time.perf_counter(); n = 3
        for _ in range(n): r = run(d, q)
        ms = (time.perf_counter() - t) / n * 1000; h, m = counters(d); print(f"{label} {ver} one connection, cache {pages or 'default'}: {'count' if i == 0 else 'page'} {ms:.1f} ms, page requests {(h + m) // n}, misses {m // n}, result {len(r)} {r[0].decode()[:8]}", flush=True)
    if not pages:
        for i, q in enumerate(S): json.dump([x.decode() for x in run(d, 'explain query plan ' + q)], open(f'results/plan-{label}-{i}.json', 'w'), indent=0)
    L.sqlite3_close(d)
for pages in (0, 2000, 4000, 16000):
    D = [conn(pages) for _ in range(5)]
    for _ in range(2):
        for d in D: run(d, S[0]); run(d, S[1])
    [counters(d) for d in D]; t = time.perf_counter(); k = 0
    for i in range(20): run(D[k % 5], S[0]); k += 1; run(D[k % 5], S[1]); k += 1
    ms = (time.perf_counter() - t) / 20 * 1000; z = [counters(d) for d in D]; out = [f"one client over 5 connections {ms:.1f} ms, misses {sum(x[1] for x in z) // 20}"]
    for w in (1, 3):
        n = [0] * w; end = time.perf_counter() + 3
        def go(i):
            while time.perf_counter() < end: run(D[i], S[0]); run(D[i], S[1]); n[i] += 1
        T = [threading.Thread(target=go, args=(i,)) for i in range(w)]; t = time.perf_counter(); [x.start() for x in T]; [x.join() for x in T]; out.append(f"{w} threads {sum(n) / (time.perf_counter() - t):.1f}/s")
    print(f"{label} {ver} cache {pages or 'default'}: " + ', '.join(out), flush=True); [L.sqlite3_close(d) for d in D]

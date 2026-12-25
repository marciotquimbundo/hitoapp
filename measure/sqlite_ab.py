# sqlite_ab.py LIB STATEMENTS DB : the server's own two list statements on the bundled SQLite, with page counters and the plan
import ctypes as C, json, re, sqlite3, sys, time
V = C.c_void_p; L = C.CDLL(sys.argv[1])
for n, a in {'open_v2': [C.c_char_p, C.POINTER(V), C.c_int, C.c_char_p], 'prepare_v2': [V, C.c_char_p, C.c_int, C.POINTER(V), V], 'step': [V], 'reset': [V], 'finalize': [V], 'exec': [V, C.c_char_p, V, V, V], 'errmsg': [V], 'bind_text': [V, C.c_int, C.c_char_p, C.c_int, V], 'bind_int64': [V, C.c_int, C.c_int64], 'column_text': [V, C.c_int], 'db_status': [V, C.c_int, C.POINTER(C.c_int), C.POINTER(C.c_int), C.c_int]}.items(): getattr(L, 'sqlite3_' + n).argtypes = a
L.sqlite3_errmsg.restype = L.sqlite3_column_text.restype = L.sqlite3_libversion.restype = C.c_char_p
db = sys.argv[3]; c = sqlite3.connect(db); u = c.execute('select id from users limit 1').fetchone()[0]; c.close()
host = open(db.replace('hito.db', 'hito.device-id')).read().strip()
S = [s for s in json.load(open(sys.argv[2])) if s['sql'] and 'FROM recordings r' in s['sql']]
def values(q):
    out = []
    for m in re.finditer(r'\?', q):
        before = q[max(0, m.start() - 60):m.start()]
        out.append(50 if re.search(r'LIMIT\s*$', before) else 0 if re.search(r'OFFSET\s*$', before) else 'Unknown album' if re.search(r'a\.title = $', before) else host if re.search(r'(host|device)\w* = $', before) else u)
    return out
def run(d, q, explain=False):
    s = V(); assert L.sqlite3_prepare_v2(d, (('explain query plan ' if explain else '') + q).encode(), -1, C.byref(s), None) == 0, L.sqlite3_errmsg(d)
    for i, v in enumerate(values(q), 1): L.sqlite3_bind_int64(s, i, v) if isinstance(v, int) else L.sqlite3_bind_text(s, i, v.encode(), -1, V(-1))
    rows = []
    while True:
        r = L.sqlite3_step(s)
        if r != 100: assert r == 101, L.sqlite3_errmsg(d); break
        rows.append(L.sqlite3_column_text(s, 3 if explain else 0))
    L.sqlite3_finalize(s); return rows
def counters(d):
    o = []
    for op in (7, 8): a, b = C.c_int(), C.c_int(); L.sqlite3_db_status(d, op, C.byref(a), C.byref(b), 1); o.append(a.value)
    return o
for pages in (0, 1000, 2000, 4000, 16000):
    d = V(); assert L.sqlite3_open_v2(db.encode(), C.byref(d), 1 | 0x8000, None) == 0
    if pages: L.sqlite3_exec(d, f'pragma cache_size={pages}'.encode(), None, None, None)
    for i, s in enumerate(S):
        run(d, s['sql']); counters(d); t = time.perf_counter(); n = 3
        for _ in range(n): r = run(d, s['sql'])
        ms = (time.perf_counter() - t) / n * 1000; h, m = counters(d); print(f"{sys.argv[1]} {L.sqlite3_libversion().decode()} cache_pages={pages or 'default'} statement {i} {ms:.1f} ms rows {len(r)} first {r[0] if r else None} page hits {h // n} misses {m // n}", flush=True)
    if not pages and 'on.so' in sys.argv[1]:
        for i, s in enumerate(S): json.dump([x.decode() for x in run(d, s['sql'], True)], open(f'results/plan-{i}.json', 'w'), indent=0)

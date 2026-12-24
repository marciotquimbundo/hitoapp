"""Shared client for the isolated 10WH test server. Usage: from h import H; h=H(); h.get('/api/v1/home')"""
import json, os, secrets, sys, time, http.client, statistics, pathlib
D = pathlib.Path(__file__).parent
CRED = D / 'cred.json'
class H:
    def __init__(s, port=18080, login=True):
        s.port = port; s.cookie = None; s.c = http.client.HTTPConnection('localhost', port, timeout=300)
        if login: s.login()
    def req(s, m, p, body=None, headers=None):
        h = {'X-Hito-Request': '1'}
        if s.cookie: h['Cookie'] = s.cookie
        if body is not None: h['Content-Type'] = 'application/json'; body = json.dumps(body)
        h.update(headers or {})
        t = time.perf_counter(); s.c.request(m, p, body, h); r = s.c.getresponse(); d = r.read(); ms = (time.perf_counter() - t) * 1000
        for k, v in r.getheaders():
            if k.lower() == 'set-cookie' and 'hito_session' in v: s.cookie = v.split(';')[0]
        s.last = (r.status, ms, len(d), dict(r.getheaders()))
        try: return json.loads(d)
        except Exception: return d
    def get(s, p, **k): return s.req('GET', p, **k)
    def post(s, p, b=None, **k): return s.req('POST', p, b, **k)
    def login(s):
        # Reuse one saved session per port: sign-in is rate limited and every agent shares it.
        f = D / f'.session-{s.port}'
        for attempt in range(40):
            if f.exists():
                s.cookie = f.read_text(); s.get('/api/v1/me')
                if s.last[0] == 200: return
                s.cookie = None
            s.post('/api/v1/login', json.loads(CRED.read_text()))
            if s.last[0] == 200:
                t = f.with_name(f'{f.name}.{os.getpid()}'); t.touch(0o600); t.write_text(s.cookie); os.replace(t, f); return
            assert s.last[0] == 429, s.last[0]
            time.sleep(5)
        raise RuntimeError('sign-in still rate limited')
    def bench(s, p, n=15, m='GET', body=None):
        ts = []
        for _ in range(n): s.req(m, p, body); ts.append(s.last[1])
        ts.sort(); return {'path': p, 'status': s.last[0], 'bytes': s.last[2], 'p50': round(statistics.median(ts), 1), 'p95': round(ts[min(n - 1, int(n * .95))], 1), 'min': round(ts[0], 1), 'max': round(ts[-1], 1)}

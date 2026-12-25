import hashlib, re, statistics, sys, time
sys.path.insert(0, 'rig')
from h import H
S = {n: H(p) for n, p in [('base-a', 18080), ('head-a', 18081), ('base-b', 18082), ('head-b', 18083)]}
raw, ver = {}, {}
def get(n, path, method='GET', headers=None):
    h = S[n]; h.c.request(method, path, headers={'Cookie': h.cookie, **(headers or {})}); r = h.c.getresponse(); b = r.read(); return r.status, {k.lower(): v for k, v in r.getheaders()}, b
for n in S:
    html = get(n, '/home')[2].decode(); ver[n] = re.search(r'"version":"([^"]+)"', html).group(1); raw[n] = html
    print(n, 'version', ver[n][:12], 'links', [re.sub(r'(v=.{8}).*', r'\1', x) for x in re.findall(r'(?:href|src)="(/assets/[^"]+)"', html)])
names = re.findall(r'[\w-]+-[\w-]{8}\.(?:js|woff2|svg)', get('head-a', '/assets/app.js')[2].decode() + get('head-a', '/assets/app.css')[2].decode())
chunk = next(x for x in names if x.endswith('.js')); font = next(x for x in names if x.endswith('.woff2')); logo = next(x for x in names if x.endswith('.svg'))
rec = S['base-a'].get('/api/v1/recordings?limit=1')['items'][0]['id']
A, C = '/assets/app.js', '/assets/app.css'
for n in ('base-a', 'head-a'):
    v, o = ver[n], ver[n[:-1] + 'b']; print('== headers', n)
    for m, p, h in [('GET', '/', {}), ('GET', '/home', {}), ('GET', A, {}), ('GET', C, {}), ('GET', f'{A}?v={v}', {}), ('HEAD', f'{A}?v={v}', {}), ('GET', f'{C}?v={v}', {}), ('GET', f'{A}?v={o}', {}), ('GET', f'{A}?v={v}', {'Range': 'bytes=1000000-'}), ('GET', f'{A}?v={o}', {'Range': 'bytes=1000000-'}), ('GET', A, {'Range': 'bytes=1000000-'}), ('GET', f'{A}?v={v}', {'If-Modified-Since': 'Fri, 01 Jan 2100 00:00:00 GMT'}), ('GET', '/assets/' + chunk, {}), ('GET', '/assets/' + font, {}), ('GET', '/assets/' + logo, {}), ('GET', '/assets/Dialog-Bq7Zx0Lw.js', {}), ('GET', '/sw.js', {}), ('GET', '/api/v1/me', {}), ('GET', f'/api/v1/recordings/{rec}/artwork', {})]:
        s, hd, b = get(n, p, m, h); print(f"{m:4} {p.replace(v, '<current>').replace(o, '<other>')[:58]:58} {(list(h)[0] if h else '-'):17} {s} {len(b):8} {hd.get('cache-control')}")
q = lambda n: f'?v={ver[n]}' if n[:4] == 'head' else ''
for f in ['app.js', 'app.css', chunk]:
    x = [hashlib.sha256(get(n, f'/assets/{f}' + (q(n) if f[:4] == 'app.' else ''))[2]).hexdigest() for n in ('base-a', 'head-a')]; print('same bytes', f, x[0] == x[1])
norm = lambda n: re.sub(r'\?v=[0-9a-zV]+', '', raw[n].replace(ver[n], 'V')); print('home page same apart from the version', norm('base-a') == norm('head-a'))
print('== server time per request, loopback, interleaved'); T = {}
for i in range(500):
    for n in ('base-a', 'head-a'):
        for p in (A + q(n), C + q(n), '/assets/' + chunk, '/'):
            for m in ('GET', 'HEAD'):
                t = time.perf_counter(); get(n, p, m); T.setdefault((m, p.split('?')[0], n), []).append((time.perf_counter() - t) * 1000)
for (m, p, n), t in sorted(T.items()): t.sort(); print(f'{m:4} {p:28} {n} n={len(t)} p50={statistics.median(t):.3f} p95={t[int(len(t)*.95)]:.3f} ms')

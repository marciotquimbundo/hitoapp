import hashlib, http.client, json, os, random, socket, statistics, subprocess, sys, threading, time, urllib.parse
from h import H, CRED
MEMBER = {'username': 'member', 'password': json.loads(CRED.read_text())['password']} if CRED.exists() else None
codes = {}
def statuses(): print('  answers', {f'{n} {s}': len(v) for (n, s), v in sorted(codes.items())}); codes.clear()
def cpu(name): return int(subprocess.check_output(['docker', 'exec', name, 'cat', '/sys/fs/cgroup/cpu.stat']).split()[1]) / 1000
def settle(name, limit=600):
    quiet = 0; t = time.time()
    while quiet < 4 and time.time() - t < limit:
        a = cpu(name); time.sleep(2); quiet = quiet + 1 if cpu(name) - a < 60 else 0
    print(name, 'settled after', round(time.time() - t), 's')
class C:
    def __init__(s, name, port, cookie): s.name, s.port, s.cookie = name, port, cookie; s.c = http.client.HTTPConnection('localhost', port, timeout=600)
    def raw(s, p):
        t = time.perf_counter(); r = s.ask(p); d = r.read(); assert r.status == 200, (s.name, p, r.status, d[:200]); return (time.perf_counter() - t) * 1000, d
    def tolerant(s, p): t = time.perf_counter(); r = s.ask(p); r.read(); codes.setdefault((s.name, r.status), []).append(1); return (time.perf_counter() - t) * 1000
    def ask(s, p):
        for again in (True, False):
            try: s.c.request('GET', p, None, {'Cookie': s.cookie, 'X-Hito-Request': '1'}); return s.c.getresponse()
            except (http.client.HTTPException, ConnectionError):
                s.c.close()
                if not again: raise
    def twin(s): return C(s.name, s.port, s.cookie)
def member(port):
    h = H(port, login=False); h.post('/api/v1/login', MEMBER); assert h.last[0] == 200, h.last[0]; return h.cookie
def line(label, b, h, size=None):
    q = lambda v, f: sorted(v)[min(len(v) - 1, int(len(v) * f))]
    print(f"{label:<52} n={len(b):<3} base p50 {statistics.median(b):9.1f} p95 {q(b,.95):9.1f} | head p50 {statistics.median(h):7.1f} p95 {q(h,.95):7.1f} | {statistics.median(b)/statistics.median(h):7.1f}x" + (f" | {size} B" if size else ''), flush=True)
import re
MODE = os.environ.get('MODE', '')
def props(c, p):
    s = json.loads(c.page(p)); return s['props']
def home(c):
    p = props(c, '/'); return p['home'], p['artists']['items']
def page(s, p):
    s.c.request('GET', p, None, {'Cookie': s.cookie, 'X-Hito-Request': '1', 'X-Inertia': 'true'}); r = s.c.getresponse(); d = r.read(); assert r.status == 200, (s.name, p, r.status, d[:200]); return d
C.page = page
def compare(label, pair, path, n, same=True):
    t = {c.name: [] for c in pair}
    for c in pair: c.raw(path)
    for i in range(n):
        out = {}
        for c in (pair if i % 2 else pair[::-1]): ms, out[c.name] = c.raw(path); t[c.name].append(ms)
        if same: assert out['base'] == out['head'], ('bodies differ', path)
    line(label, t['base'], t['head'], len(out['head']))
def drop(): subprocess.run(['sudo', 'sh', '-c', 'sync; echo 3 > /proc/sys/vm/drop_caches'], check=True)
def restart(c):
    subprocess.run(['docker', 'stop', c.name], check=True, stdout=subprocess.DEVNULL); drop(); subprocess.run(['docker', 'start', c.name], check=True, stdout=subprocess.DEVNULL)
    for _ in range(240):
        try:
            h = http.client.HTTPConnection('localhost', c.port, timeout=5); h.request('GET', '/health'); r = h.getresponse(); r.read()
            if r.status == 200: break
        except OSError: pass
        time.sleep(.5)
    c.c.close()
API, PHONE = '/api/v1/artists?limit=20', '/api/v1/artists?offset=0&limit=60'
def main():
    mode = sys.argv[1]
    if mode == 'scan':
        h = H(int(sys.argv[2])); want = int(sys.argv[3]); t = time.time()
        while h.get('/api/v1/recordings?limit=1')['total'] < want: assert time.time() - t < 2400; time.sleep(5)
        print('scanned', want, 'in', round(time.time() - t), 's'); settle('base'); return
    if mode == 'provision':
        h = H(int(sys.argv[2])); me = h.get('/api/v1/me'); own = me.get('id') or me['user']['id']; lib = h.get('/api/v1/libraries')[0]['id']; t = time.time()
        r = h.post('/api/v1/users', MEMBER); print('member', h.last[0]); other = r['id']
        for m, l, u in (('DELETE', lib, own), ('PUT', lib, own), ('PUT', 'extra', own), ('PUT', 'extra', other)): h.req(m, f'/api/v1/libraries/{l}/members/{u}'); assert h.last[0] < 300, (m, l, h.last)
        print('provisioned in', round(time.time() - t), 's'); settle('base'); return
    owner = [C(n, p, H(p).cookie) for n, p in (('base', 18080), ('head', 18081))]; guest = [C(c.name, c.port, member(c.port)) for c in owner]
    for c in owner: settle(c.name)
    get = lambda c, p: json.loads(c.raw(p)[1]); heavy = MODE == 'heavy' and mode == 'linked'
    print(f"=== {mode}: tracks owner", get(owner[0], '/api/v1/recordings?limit=1')['total'], 'member', get(guest[0], '/api/v1/recordings?limit=1')['total'], '| artists listed', get(owner[1], API)['total'], '| load', os.getloadavg(), flush=True)
    n = 3 if heavy else 21
    a, b = map(home, owner); assert a == b, 'home differs'; assert b[1] == get(owner[0], API)['items'], 'home artists differ from the API page'; print('home shows', len(b[1]), 'artists, same summary and artists on both')
    compare('Home page (HTML)', owner, '/', n, same=False); compare('artist list, 20', owner, API, n)
    if not heavy: compare('artist list, 60 (phone Home)', owner, PHONE, n); compare('artist list, newest first', owner, '/api/v1/artists?limit=60&sort=recent', n); compare('artist search', owner, '/api/v1/artists?limit=8&q=velvet', n); compare('search page (HTML)', owner, '/search?q=velvet', n, same=False)
    compare('member: Home page (HTML)', guest, '/', n, same=False); compare('member: artist list, 20', guest, API, n)
    for label, p, k in (('5 Homes at once', '/', 1), ) if heavy else (('5 Homes at once', '/', 6), ('5 artist lists at once', API, 6)):
        res = {'base': [], 'head': []}
        for i in range(k):
            for c in (owner if i % 2 else owner[::-1]):
                ts = [threading.Thread(target=lambda: res[c.name].append(c.twin().tolerant(p))) for _ in range(5)]; [t.start() for t in ts]; [t.join() for t in ts]
        line(label, res['base'], res['head']); statuses()
    if not heavy:
        for label, p in (('first Home after a restart, cold disk', '/'), ('first artist list after a restart, cold disk', API)):
            res = {'base': [], 'head': []}
            for i in range(5):
                for c in (owner if i % 2 else owner[::-1]): restart(c); res[c.name].append(c.twin().tolerant(p))
            line(label, res['base'], res['head']); statuses()
        for c in owner: settle(c.name)
    same = 0; digest = hashlib.sha256(); lib = [l['id'] for l in get(owner[0], '/api/v1/libraries')]; seen = {}
    for who, pair in (('owner', owner), ('member', guest)):
        a, b = map(home, pair); assert a == b, (who, 'home differs'); same += 1
        total = get(pair[1], API)['total']; seen[who] = total; step = 200
        paths = [f'/api/v1/artists?limit={step}&offset={o}{s}' for s in ('', '&sort=recent') for o in range(0, total + 1, step)]
        if heavy: paths = paths[:1]
        elif len(paths) > 24: paths = paths[:8] + random.Random(3).sample(paths[8:], 16)
        paths += [f'/api/v1/artists?library={l}&limit=200' for l in lib] + [f'/api/v1/artists?q={q}&limit=200' for q in ('amber', 'feat', 'nothing', '7')][:1 if heavy else 4]
        for p in paths:
            b, h = (c.raw(p)[1] for c in pair); assert b == h, ('bodies differ', p); same += 1; digest.update(h)
    print('identical bodies:', same, 'requests, listed', seen, 'sha256', digest.hexdigest()[:16], '| load', os.getloadavg(), flush=True)
main()

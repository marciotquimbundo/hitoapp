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
def compare(label, pair, path, n):
    t = {c.name: [] for c in pair}; pair = list(pair)
    for c in pair: c.raw(path)
    for i in range(n):
        out = {}
        for c in (pair if i % 2 else pair[::-1]): ms, out[c.name] = c.raw(path); t[c.name].append(ms)
        assert out['base'] == out['head'], ('bodies differ', path)
    line(label, t['base'], t['head'], len(out['head']))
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
    get = lambda c, p: json.loads(c.raw(p)[1])
    def artists(c): n = get(c, '/api/v1/artists?limit=1')['total']; return [a for o in range(0, n, 200) for a in get(c, f'/api/v1/artists?limit=200&offset={o}')['items']]
    print('tracks: owner', get(owner[0], '/api/v1/recordings?limit=1')['total'], 'member', get(guest[0], '/api/v1/recordings?limit=1')['total'], '| load', os.getloadavg())
    rnd = random.Random(5); everyone = artists(owner[0]); names = {a['name']: a for a in everyone}
    small = [a for a in everyone if 15 <= a['recording_count'] <= 22 and a['release_count'] == 2]; ordinary = rnd.sample(small, 3)
    page = lambda a: '/api/v1/artists/' + a['id']
    for a in ordinary: compare(f"artist, {a['recording_count']} tracks", owner, page(a), 15)
    for n, k in (('100', 11), ('300', 9), ('1000', 5)): compare(f"artist, {names['Prolific ' + n]['recording_count']} tracks", owner, page(names['Prolific ' + n]), k)
    theirs = artists(guest[0]); mine = {a['name']: a for a in theirs}; few = [a for a in theirs if 15 <= a['recording_count'] <= 22][0]
    for a, k in ((few, 15), (mine['Prolific 100 (x)'], 11), (mine['Prolific 300 (x)'], 9)): compare(f"member of one library, {a['recording_count']} tracks", guest, page(a), k)
    lib = ordinary[0]['library_id']
    compare('artist with a library filter, ' + str(ordinary[0]['recording_count']) + ' tracks', owner, page(ordinary[0]) + '?library=' + lib, 9)
    word = 'velvet'
    for label, p, k in (('track list', '/api/v1/recordings?limit=60', 15), ('track list by artist', '/api/v1/recordings?limit=60&sort=artist', 9), ('search', f'/api/v1/recordings?limit=60&q={word}', 15), ('liked tracks', '/api/v1/recordings?limit=60&liked=true', 15), ('album list', '/api/v1/releases?limit=60', 15), ('artist list', '/api/v1/artists?limit=60', 9), ('albums of an artist', '/api/v1/releases?artist=' + ordinary[0]['id'], 15), ('search inside an artist', f"/api/v1/recordings?artist={ordinary[0]['id']}&q={word}", 9)): compare(label, owner, p, k)
    same = 0; digest = hashlib.sha256()
    few_picks = 8 if os.environ['CLONES'] == '0' else 5
    picks = [(owner, a) for a in rnd.sample(small, few_picks) + rnd.sample(everyone, few_picks) + [names['Prolific 100']]] + [(guest, a) for a in rnd.sample(theirs, few_picks)]
    for pair, a in picks:
        i = a['id']
        for p in (page(a), page(a) + '?limit=7&offset=1&recording_offset=5&featured_offset=1', page(a) + '?sort=recent', f'/api/v1/recordings?artist={i}&sort=recent&limit=9&offset=3', f'/api/v1/recordings?artist={i}&sort=album', f'/api/v1/recordings?artist={i}&q=amber', f'/api/v1/recordings?artist={i}&liked=true', f'/api/v1/recordings?artist={i}&availability=no_source', f'/api/v1/recordings?artist={i}&availability=available_or_service&sort=duration', f'/api/v1/releases?artist={i}&sort=year', f'/api/v1/releases?artist={i}&q=amber'):
            b, h = (c.raw(p)[1] for c in pair); assert b == h, ('bodies differ', p); same += 1; digest.update(h)
    print('identical bodies:', same, 'requests, sha256', digest.hexdigest()[:16], flush=True)
    for label, a, rounds in ((f"5 at once, {ordinary[1]['recording_count']} tracks", ordinary[1], 5), ('5 at once, 300 tracks', names['Prolific 300'], 3)):
        res = {'base': [], 'head': []}; probe = {'base': [], 'head': []}
        for _ in range(rounds):
            for c in owner:
                def one(): res[c.name].append(c.twin().tolerant(page(a)))
                ts = [threading.Thread(target=one) for _ in range(5)]; [t.start() for t in ts]; time.sleep(.005); probe[c.name].append(c.twin().tolerant('/api/v1/libraries')); [t.join() for t in ts]
        line(label, res['base'], res['head']); line('  library list asked meanwhile', probe['base'], probe['head']); statuses()
    big = names['Prolific 1000']; after = {'base': [], 'head': []}; burn = {'base': [], 'head': []}
    for _ in range(2):
        for c in owner:
            before = cpu(c.name); socks = []
            for _ in range(5): s = socket.create_connection(('localhost', c.port)); s.sendall(f'GET {page(big)} HTTP/1.1\r\nHost: localhost\r\nCookie: {c.cookie}\r\nX-Hito-Request: 1\r\n\r\n'.encode()); socks.append(s)
            time.sleep(.1); [s.close() for s in socks]; t = c.twin().tolerant('/api/v1/libraries'); after[c.name].append(t); settled = 0; last = cpu(c.name)
            while settled < 3: time.sleep(.5); now = cpu(c.name); settled = settled + 1 if now - last < 40 else 0; last = now
            burn[c.name].append(last - before)
    statuses(); line('library list after 5 dropped requests (1000 tracks)', after['base'], after['head']); line('server CPU ms spent on those 5 dropped requests', burn['base'], burn['head']); idle = cpu('base'); [cpu('base') for _ in range(4)]; print('CPU ms added by five readings of the counter itself', round(cpu('base') - idle)); print('load', os.getloadavg())
main()

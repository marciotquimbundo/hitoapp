"""Playlist download membership scan: base against head on one runner, from clones of one prepared database."""
import datetime, hashlib, json, os, pathlib, random, shutil, sqlite3, statistics, subprocess, sys, threading, time, uuid
ROOT = pathlib.Path(__file__).resolve().parent.parent; RIG = ROOT / 'rig'; sys.path.insert(0, str(RIG))
VOL = pathlib.Path('/var/lib/docker/volumes'); RES = ROOT / 'results'; V = os.environ['VARIANTS'].split()
SMOKE = os.environ.get('SMOKE') == '1'
LOCK = threading.Lock(); T0 = time.time()
def say(*a):
    with LOCK: print(f'[{time.time()-T0:6.0f}s]', *a, flush=True)
def sh(*a, check=True): return subprocess.run([str(x) for x in a], check=check, capture_output=True, text=True).stdout.strip()
def ts(s): return datetime.datetime.fromisoformat(s[:26].rstrip('Z') + '+00:00').timestamp()
def op(**a): return {'id': str(uuid.uuid4()), 'action': a}
def pct(x):
    x = sorted(x); n = len(x)
    return {'n': n, 'p50': round(statistics.median(x), 2), 'p95': round(x[min(n - 1, int(n * .95))], 2), 'p99': round(x[min(n - 1, int(n * .99))], 2), 'max': round(x[-1], 2)} if x else {'n': 0}
class Srv:
    def __init__(s, name, variant, port, volume, extra=()):
        s.name, s.variant, s.port, s.volume, s.extra = name, variant, port, volume, list(extra); s.steps = []; s.first = {}; s.lines = 0; s.run(); s.tail()
    def run(s):
        sh('docker', 'run', '-d', '--name', s.name, '--dns', '127.0.0.1', '-p', f'127.0.0.1:{s.port}:8080', '-v', f'{s.volume}:/data', '-v', 'music:/music:ro', '-e', f'HITO_PUBLIC_ORIGIN=http://localhost:{s.port}', '-e', 'HITO_STORAGE_MANIFEST=/music/storage.json', '-e', 'HITO_LOG_FORMAT=json', '-e', 'RUST_LOG=info,hito_core::downloads=debug', *s.extra, f'hito-lab:{s.variant}'); s.up()
    def up(s):
        for _ in range(240):
            if subprocess.run(['curl', '-sf', '-o', '/dev/null', f'localhost:{s.port}/health']).returncode == 0: return
            time.sleep(.5)
        raise RuntimeError(sh('docker', 'logs', '--tail', '40', s.name))
    def tail(s, since=None):
        p = subprocess.Popen(['docker', 'logs', '-f', *(['--since', since] if since else []), s.name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True); threading.Thread(target=s.read, args=(p,), daemon=True).start()
    def read(s, p):
        for l in p.stdout:
            if not l.startswith('{'): continue
            try: j = json.loads(l)
            except ValueError: continue
            f = j.get('fields', {}); m = f.get('message', '')
            if m == 'Playlist download membership reconciled': s.steps.append({'t': ts(j['timestamp']), 'root': f['retention_id'], 'rev': f['revision'], 'rows': f['item_count'], 'done': f['complete']})
            elif m == 'Playlist download reconciliation checked' and s.steps and 'ms' not in s.steps[-1]: s.steps[-1]['ms'] = f['elapsed_ms']
            elif m == 'Playlist download admission checked' and f['outcome'] != 'awaiting_revision': s.first.setdefault(f['entry_id'], (ts(j['timestamp']), f['outcome']))
    def client(s):
        from h import H
        f = RIG / f'.session-{s.port}'
        if not f.exists(): shutil.copy(RIG / '.session-18080', f)
        return H(port=s.port)
    def stop(s): sh('docker', 'rm', '-f', s.name, check=False)
def db(volume): return VOL / volume / '_data' / 'hito.db'
def clone(src, dst):
    sh('docker', 'volume', 'create', dst); sh('cp', '-a', f'{VOL/src/"_data"}/.', f'{VOL/dst/"_data"}/')
def push(h, ops):
    for i in range(0, len(ops), 100):
        r = h.post('/api/v1/sync', {'device_id': 'bench-device', 'operations': ops[i:i+100]}); assert h.last[0] == 200, (h.last[0], r)
class Run:
    def __init__(s, srv, st, seed): s.srv = srv; s.h = srv.client(); s.st = st; s.rnd = random.Random(seed); s.n = 0
    def add(s, pl, worst):
        s.n += 1; e = f'ffffffff-ffff-4fff-bfff-{s.n:012x}' if worst else str(uuid.UUID(int=s.rnd.getrandbits(128), version=4))
        t = time.time(); push(s.h, [op(kind='entry_insert', playlist_id=pl, entry_id=e, recording_id=s.st['recs'][s.rnd.randrange(len(s.st['recs']))], position=1950000000000 + s.n)]); return e, t
    def considered(s, e, t, limit=1500):
        while time.time() - t < limit:
            if e in s.srv.first: return round(s.srv.first[e][0] - t, 2)
            time.sleep(.1)
        return None
    def settle(s, pl, limit=1800):
        t = time.time()
        while time.time() - t < limit:
            d = s.h.get(f'/api/v1/playlists/{pl}/download?limit=1')
            if s.h.last[0] == 200 and d['desired_revision'] == d['reconciled_revision']: return d
            time.sleep(1)
        raise RuntimeError('not reconciled')
    def digest(s, pls):
        x = hashlib.sha256(); n = 0
        for pl in pls:
            cur = ''
            while True:
                d = s.h.get(f'/api/v1/playlists/{pl}/download?limit=100{cur}'); assert s.h.last[0] == 200, d
                for i in d['entries']['items']: x.update(json.dumps([i['entry_id'], i.get('recording_id'), i['status'], i.get('error')]).encode()); n += 1
                x.update(str([d['desired_revision'], d['reconciled_revision']]).encode())
                if not d['entries'].get('next_cursor'): break
                cur = '&cursor=' + d['entries']['next_cursor']
        return {'entries': n, 'sha': x.hexdigest()[:16]}
OUT = {}
def put(chain, variant, key, value):
    with LOCK: OUT.setdefault(chain, {}).setdefault(variant, {})[key] = value; (RES / 'playlist_scan.json').write_text(json.dumps(OUT, indent=1))
    say(chain, variant, key, value)
def adds(r, pl, worst, k):
    out = []
    for _ in range(k): e, t = r.add(pl, worst); out.append(r.considered(e, t)); r.settle(pl)
    return out
def small(r, put):
    for name, k in (('100', 8), ('641', 5), ('1000', 5)):
        for worst in (True, False):
            pl = r.st['pl'][name]; n0 = len(r.srv.steps); x = adds(r, pl, worst, 1 if SMOKE else k)
            put(f'{name} {"worst" if worst else "random"} s', x); put(f'{name} {"worst" if worst else "random"} steps per edit', (len(r.srv.steps) - n0) / len(x))
    put('digest', r.digest([r.st['pl'][n] for n in ('100', '641', '1000')]))
def big(r, put):
    pl = r.st['pl']['10000']
    for worst in ((True,) if SMOKE else (True, False)):
        n0 = len(r.srv.steps); x = adds(r, pl, worst, 1); put(f'10000 {"worst" if worst else "random"} s', x); put(f'10000 {"worst" if worst else "random"} steps', len(r.srv.steps) - n0)
    put('digest', r.digest([pl]))
def repeated(r, put):
    for name, k in (('1000', 12), ('10000', 12)):
        pl = r.st['pl'][name]; songs = []
        for _ in range(k): songs.append(r.add(pl, False)); time.sleep(5)
        last = songs[-1][1]; got = [r.considered(e, t) for e, t in songs]; r.settle(pl)
        put(f'{name}: an edit every 5 s x{k}, wait per song s', got); put(f'{name}: songs considered before the last edit', sum(1 for (e, t), g in zip(songs, got) if g is not None and t + g < last))
        put(f'{name}: all considered after the last edit s', round(max(t + g for (e, t), g in zip(songs, got)) - last, 1))
        if SMOKE: break
    put('digest', r.digest([r.st['pl']['1000'], r.st['pl']['10000']]))
def pair(r, put):
    a, b, c = r.st['pl']['10000'], r.st['pl']['10000b'], r.st['pl']['100']
    x = r.add(a, True); y = r.add(b, True); time.sleep(3); z = r.add(c, True)
    put('100-entry edit while two 10000 scans run s', r.considered(*z)); put('two 10000 playlists at once s', [r.considered(*x), r.considered(*y)])
    for p in (a, b, c): r.settle(p)
    put('digest', r.digest([a, b, c]))
def restart(r, put):
    pl = r.st['pl']['10000']; e, t = r.add(pl, True); wait = 5 if r.srv.variant == 'head' else 60; time.sleep(wait)
    since = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'); time.sleep(1); before = list(r.srv.steps); sh('docker', 'restart', '-t', '20', r.srv.name); r.srv.up(); r.srv.tail(since); down = round(time.time() - t - wait - 1, 1)
    r.h.c.close(); got = r.considered(e, t); d = r.settle(pl); seen = {}
    for x in r.srv.steps:
        if x['rev'] == d['desired_revision'] and x['root'] == d['retention_id']: seen[x['t']] = x['rows']
    put('restart mid-scan', {'rows before': sum(x['rows'] for x in before if x['rev'] == d['desired_revision']), 'rows in all': sum(seen.values()), 'considered s': got, 'restart took s': down})
    for i in range(1 if SMOKE else 3):
        p = r.st['fresh'][i]; r.h.post(f'/api/v1/playlists/{p}/download', {'request_id': str(uuid.uuid4())}); assert r.h.last[0] == 202, r.h.last[0]
        e, t = r.add(p, True); put(f'new 641 download, song added at once s #{i}', r.considered(e, t)); r.settle(p)
    put('digest', r.digest([pl]))
def replaced(r, put):
    pl = r.st['pl']['10000']; n0 = len(r.srv.steps); e, t = r.add(pl, True); got = r.considered(e, t); r.settle(pl); x = r.srv.steps[n0:]
    put('every recording replaced', {'steps': len(x), 'considered s': got, 'scan step ms': pct([y['ms'] for y in x if y['rows'] and 'ms' in y]), 'rows max': max(y['rows'] for y in x)}); put('digest', r.digest([pl]))
def replace_all(volume, st):
    c = sqlite3.connect(db(volume), isolation_level=None); c.execute('pragma foreign_keys=off'); pl = st['pl']['10000']; c.execute('begin immediate')
    host = c.execute('select host_device from download_retentions limit 1').fetchone()[0]
    c.execute("""insert or ignore into download_intents(id,account_id,recording_id,library_id,access_grant_id,host_device,state,provider_source_id,binding_id,binding_revision,remote_source_id,installation_id,installation_revision,service_id,service_revision,credential_digest,audio_generation,error)
        select 'bench-'||r.id,p.user_id,r.id,r.library_id,g.id,?,'failed','x','x',1,'x','x',1,'x',1,printf('%064d',0),0,'transfer_failed' from (select distinct recording_id from playlist_entries where playlist_id=?) e
        join recordings r on r.id=e.recording_id join playlists p on p.id=? join library_access_grants g on g.library_id=r.library_id and g.user_id=p.user_id""", (host, pl, pl))
    n = c.execute("select count(*) from download_intents where id like 'bench-%'").fetchone()[0]
    c.execute("update download_retentions set state='removed' where playlist_id!=?", (pl,))
    c.execute('update playlist_entries set recording_id=(select e.recording_id from playlist_entries e where e.playlist_id=? order by e.id limit 1) where playlist_id=?', (st['pl']['100'], pl)); c.execute('commit'); c.execute('pragma wal_checkpoint(truncate)'); c.close(); say('replaced', n, 'recordings with a kept transfer in', volume)
CHAINS = {'small': (small, 1), 'big': (big, 1 if SMOKE else 3), 'repeated': (repeated, 1), 'pair': (pair, 1), 'restart': (restart, 1), 'replaced': (replaced, 1)}
def prepare():
    s = Srv('prep', V[-1], 18080, 'prep-data'); print(subprocess.run([sys.executable, str(RIG / 'setup.py')], cwd=RIG, capture_output=True, text=True).stdout[-300:]); h = s.client(); want = json.loads((ROOT / 'request.json').read_text())['albums'] * 10; t = time.time()
    while h.get('/api/v1/recordings?limit=1')['total'] < want:
        assert time.time() - t < 1500, 'library scan too slow'; time.sleep(5)
    say('library', want, 'recordings in', round(time.time() - t), 's')
    c = sqlite3.connect(f'file:{db("prep-data")}?mode=ro', uri=True); recs = [x[0] for x in c.execute('select id from recordings order by title,id')]; c.close(); rnd = random.Random(11)
    st = {'recs': recs, 'pl': {}, 'fresh': []}
    for name, n in (('100', 100), ('641', 641), ('1000', 1000), ('10000', 10000), ('10000b', 10000), ('fresh0', 640), ('fresh1', 640), ('fresh2', 640)):
        p = str(uuid.UUID(int=rnd.getrandbits(128), version=4)); push(h, [op(kind='playlist_create', playlist_id=p, name=name)]); order = rnd.sample(recs, len(recs)) if n > 100 else recs
        push(h, [op(kind='entry_insert', playlist_id=p, entry_id=str(uuid.UUID(int=rnd.getrandbits(128), version=4)), recording_id=order[i % len(order)], position=1700000000000 + i) for i in range(n)])
        if name.startswith('fresh'): st['fresh'].append(p); continue
        st['pl'][name] = p; h.post(f'/api/v1/playlists/{p}/download', {'request_id': str(uuid.uuid4())}); assert h.last[0] == 202, h.last[0]
    r = Run(s, st, 1)
    for p in st['pl'].values(): r.settle(p)
    sh('docker', 'stop', '-t', '20', 'prep'); s.stop(); c = sqlite3.connect(db('prep-data'), isolation_level=None)
    c.execute('update download_playlist_members set next_attempt_at=null'); c.execute('delete from download_playlist_retry_work'); c.execute('pragma wal_checkpoint(truncate)')
    say('prepared', dict(c.execute('select (select name from playlists p join download_retentions d on d.playlist_id=p.id where d.id=m.retention_id),count(*) from download_playlist_members m group by m.retention_id')), 'db MB', round(db('prep-data').stat().st_size / 1e6)); c.close(); return st
def run_chains(st):
    ts_, port = [], 18100
    for name, (fn, copies) in CHAINS.items():
        for i in range(copies):
            for v in V:
                port += 1
                def go(name=name, fn=fn, i=i, v=v, port=port):
                    n = f'{name}{i}-{v}'
                    try:
                        clone('prep-data', n)
                        if name == 'replaced': replace_all(n, st)
                        s = Srv(n, v, port, n); time.sleep(5); fn(Run(s, st, 100 + i), lambda k, x: put(f'{name}{i}', v, k, x))
                        ms = {}
                        for x in s.steps:
                            if 'ms' in x and x['rows']: ms.setdefault('full' if x['rows'] in (32, 1000) else 'part', []).append(x['ms'])
                        put(f'{name}{i}', v, 'step ms', {k: pct(x) for k, x in ms.items()})
                    except Exception as e: put(f'{name}{i}', v, 'FAILED', repr(e)[:600])
                    finally: sh('docker', 'logs', '--tail', '5', n, check=False); sh('docker', 'rm', '-f', n, check=False)
                ts_.append(threading.Thread(target=go))
    for t in ts_: t.start(); time.sleep(1)
    while any(t.is_alive() for t in ts_): say('load', os.getloadavg()); time.sleep(120)
    for name, (fn, copies) in CHAINS.items():
        for i in range(copies):
            d = [OUT.get(f'{name}{i}', {}).get(v, {}).get('digest') for v in V]; say('same final state', f'{name}{i}', len(set(map(str, d))) == 1 and d[0] is not None, d)
def disk():
    d = os.stat('/var/lib/docker').st_dev; p = pathlib.Path(f'/sys/dev/block/{os.major(d)}:{os.minor(d)}').resolve()
    return '/dev/' + (p.parent if (p / 'partition').exists() else p).name
def likes(st):
    dev = disk(); slow = ['--cpu-period', '10000', '--cpu-quota', '2500', '--device-write-bps', f'{dev}:10mb', '--device-write-iops', f'{dev}:200']; say('slow machine flags', slow); port = 18200
    for speed, extra, gap, secs in (('fast', [], .02, 45), ('slow', slow, .1, 60)):
        srv = {}
        for v in V:
            port += 1; n = f'likes-{speed}-{v}'; clone('prep-data', n); srv[v] = Run(Srv(n, v, port, n, extra), st, 7); srv[v].lat = {'idle': [], 'scan': []}
        time.sleep(15)
        for v in V: sh('docker', 'pause', srv[v].srv.name)
        for mode in ('idle', 'scan'):
            for rnd in range(1 if SMOKE else 4):
                for v in (V if rnd % 2 == 0 else V[::-1]):
                    r = srv[v]; pl = st['pl']['10000']; sh('docker', 'unpause', r.srv.name); time.sleep(3); end = time.time() + (10 if SMOKE else secs); k = 0; t = 0; n0 = len(r.srv.steps)
                    while time.time() < end:
                        if mode == 'scan' and (t == 0 or r.srv.steps and r.srv.steps[-1]['done'] and r.srv.steps[-1]['t'] > t): _, t = r.add(pl, True)
                        r.h.post('/api/v1/sync', {'device_id': 'bench-device', 'operations': [op(kind='like_set', recording_id=st['recs'][k % 500], liked=(k // 500) % 2 == 0)]}); assert r.h.last[0] == 200, r.h.last[0]
                        r.lat[mode].append(r.h.last[1]); k += 1; time.sleep(gap)
                    say('likes', speed, mode, v, f'round {rnd}', pct(r.lat[mode][-k:]), 'scan steps meanwhile', len(r.srv.steps) - n0); sh('docker', 'pause', r.srv.name)
        for v in V:
            r = srv[v]; put(f'likes-{speed}', v, 'idle ms', pct(r.lat['idle'])); put(f'likes-{speed}', v, 'during a 10000 scan ms', pct(r.lat['scan'])); put(f'likes-{speed}', v, 'full scan step ms', pct([x['ms'] for x in r.srv.steps if 'ms' in x and x['rows'] in (32, 1000)])); sh('docker', 'unpause', r.srv.name); r.srv.stop()
RES.mkdir(exist_ok=True); say('cpus', os.cpu_count(), 'kernel', os.uname().release); st = prepare(); run_chains(st); likes(st)

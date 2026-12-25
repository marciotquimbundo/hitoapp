import json, os, pathlib, re, sqlite3, statistics, subprocess, sys, threading, time, uuid
from datetime import datetime
sys.path.insert(0, 'rig')
import h as HH
W = pathlib.Path(os.environ['W']); CASE = sys.argv[1]; PORT = {'base': 18080, 'head': 18081}; ROW = []
def sh(c, **k): return subprocess.run(c, shell=True, check=True, text=True, capture_output=True, **k).stdout.strip()
def root(c): return sh(f"sudo sh -c '{c}'")
if not HH.CRED.exists(): HH.CRED.write_text(json.dumps({'username': 'bench', 'password': uuid.uuid4().hex})); HH.CRED.chmod(0o600)

class S:
    def __init__(s, v, music, extra='', port=None): s.v, s.music, s.extra, s.port = v, pathlib.Path(music), extra, port or PORT[v]; s.name = f'{v}-{s.port}'; s.data = f'{s.name}-data'
    def start(s):
        sh(f"docker run -d --name {s.name} --cpus 4 --memory 4g --dns 127.0.0.1 -p 127.0.0.1:{s.port}:8080 -v {s.data}:/data -v {s.music}:/music -e HITO_PUBLIC_ORIGIN=http://localhost:{s.port} -e HITO_STORAGE_MANIFEST=/music/storage.json -e RUST_LOG=info {s.extra} hito-lab:{s.v}")
        for _ in range(240):
            try:
                if HH.H(s.port, login=False).req('GET', '/health') is not None: break
            except Exception: time.sleep(.25)
        s.pid = sh(f"docker inspect -f '{{{{.State.Pid}}}}' {s.name}"); return s
    def stop(s): sh(f'docker rm -f {s.name}')
    def setup(s):
        h = HH.H(s.port, login=False); h.post('/api/v1/setup', json.loads(HH.CRED.read_text())); s.login()
        m = s.h.get('/api/v1/metadata/settings'); s.h.req('PUT', '/api/v1/metadata/settings', {'revision': m.get('revision'), 'enabled': False, 'providers': []})
        l = s.h.get('/api/v1/libraries'); s.lib = (l if isinstance(l, list) else l['items'])[0]['id']; return s
    def login(s):
        (HH.D / f'.session-{s.port}').unlink(missing_ok=True); s.h = HH.H(s.port)
        l = s.h.get('/api/v1/libraries'); s.lib = (l if isinstance(l, list) else l['items'])[0]['id']; return s
    def connect(s): s.h.post(f'/api/v1/libraries/{s.lib}/folders', {'directory': {'directory_id': 'big', 'components': []}, 'name': 'Big'}); assert s.h.last[0] < 300, s.h.last
    def folder(s): f = s.h.get(f'/api/v1/libraries/{s.lib}/folders'); return (f if isinstance(f, list) else f.get('items', f))[0]
    def job(s): return (s.folder().get('latest_job') or {})
    def io(s): return {k.strip(':'): int(v) for k, v in (l.split() for l in root(f'cat /proc/{s.pid}/io').splitlines())}
    def done(s, before=None, limit=3000):
        t = time.time()
        while time.time() - t < limit:
            j = s.job()
            if j and j['id'] != before and j['state'] in ('complete', 'failed'): assert j['state'] == 'complete', j; return j
            time.sleep(.05)
        raise SystemExit(f'{s.v}: scan did not finish')
    def span(s):
        lines = re.sub(r'\x1b\[[0-9;]*m', '', sh(f"docker logs --timestamps {s.name} 2>&1 | grep -E 'Scan (lease acquired|inspected|completed)' | tail -20")).splitlines(); at = lambda w: [l for l in lines if w in l][-1]
        ts = lambda l: datetime.fromisoformat(l.split()[0][:26] + '+00:00').timestamp(); i = at('Scan inspected')
        n = lambda k: int((re.search(k + r'=(\d+)', i) or [0, -1])[1])
        return ts(at('Scan completed')) - ts(at('Scan lease acquired')), n('files_read'), n('files_unchanged')
    def measured(s, what, act, appear=None):
        j = s.job().get('id'); a = s.io(); t = time.time(); act(); seen = None
        while appear:
            if appear(): seen = time.time() - t; break
            time.sleep(.03)
        s.done(j); b = s.io(); sec, read, same = s.span()
        ROW.append(dict(case=CASE, v=s.v, what=what, scan_s=round(sec, 3), appear_s=seen and round(seen, 2), mb=round((b['rchar'] - a['rchar']) / 1e6, 2), disk_mb=round((b['read_bytes'] - a['read_bytes']) / 1e6, 2), read=read, unchanged=same)); print(json.dumps(ROW[-1]), flush=True)
    def nothing(s): p = s.music / 'Big/zz-touch.mp3'; p.write_bytes(b'x'); time.sleep(.2); p.unlink()
    def manual(s): s.h.post(f"/api/v1/folders/{s.folder()['id']}/scan"); assert s.h.last[0] < 300
    def has(s, title): r = s.h.get(f'/api/v1/recordings?q={title}&limit=5'); return any(i['title'] == title and i['available'] for i in r['items'])
    def rows(s):
        d = W / f'dump-{s.name}'; d.mkdir(exist_ok=True)
        for f in ('hito.db', 'hito.db-wal'): sh(f'docker cp {s.name}:/data/{f} {d}/{f}')
        c = sqlite3.connect(d / 'hito.db'); r = c.execute('SELECT f.relative_path, s.ready, f.size_bytes, f.file_checksum, f.audio_digest, f.inspection_scheme, m.title, m.artist, m.duration_ms FROM local_files f JOIN sources s ON s.id=f.source_id JOIN source_metadata m ON m.source_id=s.id ORDER BY 1').fetchall(); c.close(); return r

def manifest(m): (m / 'storage.json').write_text(json.dumps({'version': 1, 'directories': [{'id': 'big', 'name': 'Big', 'root': '/music/Big'}]})); root(f'chmod -R a+rwX {m}')
def twin(a, b): sh(f'cp -al {a} {b}')
def ff(args): sh(f'ffmpeg -nostdin -v error -y {args}')
def real(m, n):
    jobs = []
    for i in range(1, n + 1):
        d = m / f'Big/Artist {i//10}/Album {i//10}'; d.mkdir(parents=True, exist_ok=True); dur = 180 + (i * 7) % 60; flac = i % 4 == 0
        c = '-c:a flac -sample_fmt s16' if flac else '-c:a libmp3lame -b:a 256k'
        jobs.append(f'ffmpeg -nostdin -v error -y -f lavfi -i "anoisesrc=c=pink:r=44100:a=0.25:seed={i}:d={dur}" -ac 2 {c} -metadata title="Track{i:04d}" -metadata artist="Artist {i//10}" -metadata album="Album {i//10}" "{d}/{i:03d}.{"flac" if flac else "mp3"}"')
    subprocess.run(['xargs', '-P4', '-I{}', '-d', '\n', 'sh', '-c', '{}'], input='\n'.join(jobs), text=True, check=True)
def wavs(m, n, mb=9):
    ff(f'-f lavfi -i anoisesrc=c=pink:r=44100:a=0.25:seed=5:d={mb*1e6/176400:.2f} -ac 2 -c:a pcm_s16le {W}/one.wav'); one = bytearray((W / 'one.wav').read_bytes())
    for i in range(n):
        d = m / f'Big/A{i//10:03d}'; d.mkdir(parents=True, exist_ok=True); one[2000:2008] = i.to_bytes(8, 'little'); (d / f'Song{i:05d}.wav').write_bytes(one)
def tiny(m, albums):
    (m / 'Big').mkdir(parents=True, exist_ok=True); ff(f'-f lavfi -i anoisesrc=d={albums*11}:c=pink:r=22050:a=0.5:seed=7 -ac 1 -c:a libmp3lame -b:a 8k -reservoir 0 -write_xing 0 -id3v2_version 0 {W}/noise.mp3'); print(sh(f'node rig/gen.mjs {m}/Big {W}/noise.mp3 {albums}'))
def newfile(ext, title, seed, secs): p = W / f'new-{title}.{ext}'; ff(f'-f lavfi -i "anoisesrc=c=pink:r=44100:a=0.25:seed={seed}:d={secs}" -ac 2 -metadata title={title} {"-b:a 256k" if ext == "mp3" else ""} {p}'); return p
def summary():
    print('\n== medians (min to max)'); k = lambda r: (r['what'], r['v'])
    for key in sorted({k(r) for r in ROW}):
        g = [r for r in ROW if k(r) == key]; f = lambda c: [r[c] for r in g if r[c] is not None]; m = lambda c: f'{statistics.median(f(c)):.3f} ({min(f(c)):.3f} to {max(f(c)):.3f})' if f(c) else '-'
        print(f'{key[0]:>14} {key[1]}: n={len(g)} scan_s={m("scan_s")} appear_s={m("appear_s")} mb={m("mb")} disk_mb={m("disk_mb")} read={g[-1]["read"]} unchanged={g[-1]["unchanged"]}')
    pathlib.Path(f'results/{CASE}.json').write_text(json.dumps(ROW, indent=1))
def same(a, b): x, y = ([r for r in s.rows() if r[1]] for s in (a, b)); print(f'== same library in both: {x == y} ({len(x)} files, {sum(r[1] for r in x)} ready)'); assert x == y
def cold(): root('sync; echo 3 > /proc/sys/vm/drop_caches')
def pair(build, extra=''):
    m = W / 'base'; build(m); manifest(m); twin(m, W / 'head'); time.sleep(62)
    b = S('base', m, extra).start().setup(); b.connect(); b.done(); sec, *_ = b.span(); print(f'first scan on base: {sec:.1f} s'); b.stop()
    hd = S('head', W / 'head', extra); sh(f'docker volume create {hd.data}; docker run --rm --user 0 --entrypoint cp -v {b.data}:/a -v {hd.data}:/b hito-lab:base -a /a/. /b/')
    b.start().login(); hd.start().login(); return b, hd
def rounds(b, hd, n, ext, secs, before=lambda: None):
    before(); hd.measured('upgrade', hd.nothing); before(); b.measured('upgrade', b.nothing)
    for i in range(n):
        for s in ((b, hd) if i % 2 else (hd, b)):
            t = f'New{i}x{uuid.uuid4().hex[:6]}'; r = f'Ret{i}x{uuid.uuid4().hex[:6]}'; f = newfile(ext, t, 900 + i, secs); dst = s.music / f'Big/{t}.{ext}'
            before(); s.measured('unchanged', s.nothing)
            before(); s.measured('add one', lambda: os.replace(f, dst), lambda: s.has(t))
            if s is hd and i < 2: before(); s.measured('next scan', s.nothing)
            time.sleep(2.5); ff(f'-i {dst} -c copy -metadata title={r} {W}/re.{ext}'); before(); s.measured('retag one', lambda: os.replace(W / f're.{ext}', dst), lambda: s.has(r))
            before(); s.measured('delete one', dst.unlink, lambda: not s.has(r))
            if i < 2: before(); s.measured('scan by hand', s.manual)

if CASE == 'real50':
    b, hd = pair(lambda m: real(m, 50)); print(sh(f'du -sm {W}/base')); rounds(b, hd, 5, 'mp3', 210); summary(); same(b, hd)
elif CASE == 'wav1000':
    b, hd = pair(lambda m: wavs(m, 1000)); print(sh(f'du -sm {W}/base')); rounds(b, hd, 3, 'wav', 51); summary(); same(b, hd)
elif CASE == 'slow':
    dev = '/dev/' + sh(f'lsblk -no pkname $(findmnt -no SOURCE -T {W}) | head -1'); print('25 MB/s read limit on', dev)
    b, hd = pair(lambda m: real(m, 50), f'--device-read-bps {dev}:25mb'); rounds(b, hd, 2, 'mp3', 210, cold); summary(); same(b, hd)
elif CASE == 'tiny':
    b, hd = pair(lambda m: tiny(m, 2000)); ids = [i['id'] for i in b.h.get('/api/v1/recordings?limit=100')['items']]
    def likes(s, what, act):
        ts, stop = [], threading.Event(); c = HH.H(s.port)
        def go():
            i = 0
            while not stop.is_set():
                c.post('/api/v1/sync', {'device_id': 'lab', 'operations': [{'id': str(uuid.uuid4()), 'action': {'kind': 'like_set', 'recording_id': ids[i % len(ids)], 'liked': i % 2 == 0}}]}); assert c.last[0] == 200, c.last; ts.append(c.last[1]); i += 1; time.sleep(.03)
        t = threading.Thread(target=go); t.start(); act(); stop.set(); t.join(); ts.sort(); print(json.dumps(dict(likes=what, v=s.v, n=len(ts), p50=round(statistics.median(ts), 2), p95=round(ts[int(len(ts) * .95)], 2), max=round(ts[-1], 2))), flush=True)
    rounds(b, hd, 3, 'mp3', 5)
    for s in (hd, b): likes(s, 'idle', lambda: time.sleep(6))
    for s in (hd, b): likes(s, 'during a rescan', lambda: s.measured('with likes', s.nothing))
    summary(); same(b, hd)
elif CASE == 'first':
    for name, build, n in (('2000 tiny', lambda m: tiny(m, 200), 5), ('50 real', lambda m: real(m, 50), 3)):
        m = W / name.replace(' ', '-'); build(m); manifest(m); time.sleep(62)
        for i in range(n):
            for v in (('base', 'head') if i % 2 else ('head', 'base')):
                s = S(v, m).start().setup(); a = s.io(); s.connect(); s.done(); e = s.io(); sec, read, u = s.span()
                ROW.append(dict(case=CASE, v=v, what=f'first {name}', scan_s=round(sec, 3), appear_s=None, mb=round((e['rchar'] - a['rchar']) / 1e6, 2), disk_mb=0, read=read, unchanged=u)); print(json.dumps(ROW[-1]), flush=True); s.stop(); sh(f'docker volume rm {s.data}')
    summary()
elif CASE == 'safety':
    def files(m, n=12): root(f'chmod 777 {m}'); (m / 'Big').mkdir(parents=True, exist_ok=True); [ff(f'-f lavfi -i "anoisesrc=c=pink:r=44100:a=0.25:seed={i}:d=3" -ac 2 -metadata title=Old{i:02d} {m}/Big/{i:02d}.wav') for i in range(n)]; manifest(m)
    def quiet_retag(p, old, new): st = p.stat(); d = p.read_bytes(); assert d.count(old) == 1; f = open(p, 'r+b'); f.write(d.replace(old, new)); f.close(); os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns)); e = p.stat(); assert (e.st_size, e.st_mtime_ns) == (st.st_size, st.st_mtime_ns)
    def check(ok, what): print(('PASS ' if ok else 'FAIL ') + what, flush=True); ROW.append(dict(ok=ok, what=what))
    def mapped(kind, m):
        import mmap
        p = m / 'map.bin'; p.write_bytes(bytes(4096)); f = open(p, 'r+b'); os.fsync(f.fileno()); v = mmap.mmap(f.fileno(), 4096); time.sleep(.1); start = time.time(); v[0] = 1; first = os.stat(p).st_ctime_ns; moved = {}
        for wait in (3, 62): time.sleep(max(0, start + wait - time.time())); v[0] = wait; moved[wait] = os.stat(p).st_ctime_ns != first
        v.close(); f.close(); p.unlink(); check(moved[62], f'{kind}: a second write through a memory map moved the change time after 3 s: {moved[3]}, after 62 s: {moved[62]}')
    print('dirty page settings', {n: open(f'/proc/sys/vm/{n}').read().strip() for n in ('dirty_expire_centisecs', 'dirty_writeback_centisecs')})
    env = '-e HITO_FOLDER_WATCH_POLL_SECONDS=5'; me = f'uid={os.getuid()},gid={os.getgid()},umask=000'
    def volume(kind, i):
        m = W / f'vol-{kind}'; m.mkdir(); img = W / f'{kind}.img'
        if kind in ('ext4', 'xfs', 'btrfs'): sh(f'truncate -s 400M {img}; mkfs.{kind} -q {img}'); root(f'mount -o loop {img} {m}')
        elif kind == 'vfat': sh(f'truncate -s 400M {img}; mkfs.vfat {img}'); root(f'mount -o loop,{me} {img} {m}')
        elif kind == 'nfs': src = W / 'export'; src.mkdir(); root(f'chmod 777 {src}; echo "{src} 127.0.0.1(rw,sync,no_subtree_check,no_root_squash,insecure)" >> /etc/exports; exportfs -ra; mount -t nfs 127.0.0.1:{src} {m}')
        elif kind == 'fuse': src = W / 'behind'; src.mkdir(); src.chmod(0o777); root(f'bindfs --force-user={os.getuid()} --create-with-perms=a+rwX -o allow_other {src} {m}')
        root(f'chmod 777 {m}'); files(m); mapped(kind, m) if kind in ('ext4', 'xfs', 'btrfs') else time.sleep(62); return m
    for i, (kind, trusted) in enumerate((('ext4', True), ('xfs', True), ('btrfs', True), ('vfat', False), ('nfs', False), ('fuse', False))):
        try: m = volume(kind, i)
        except subprocess.CalledProcessError as e: print('SKIP', kind, e.stderr[-300:]); continue
        s = S('head', m, env, 18090 + i).start().setup(); s.connect(); s.done(); time.sleep(3)
        extra = newfile('wav', f'Add{kind}', 70, 2); s.measured(f'{kind} add', lambda: sh(f'cp {extra} {m}/Big/{extra.name}'), lambda: s.has(f'Add{kind}')); r = ROW[-1]
        check((r['read'], r['unchanged']) == ((1, 12) if trusted else (13, 0)), f'{kind}: rescan after adding one file read {r["read"]} and skipped {r["unchanged"]}')
        quiet_retag(m / 'Big/03.wav', b'Old03', b'Now03'); second = newfile('wav', f'Two{kind}', 71, 2)
        s.measured(f'{kind} quiet retag', lambda: sh(f'cp {second} {m}/Big/{second.name}'), lambda: s.has('Now03')); check(s.has('Now03') and not s.has('Old03'), f'{kind}: a retag that kept size and modified time was found')
        check(all(x[1] == 1 for x in s.rows()), f'{kind}: every file is still ready')
        if kind == 'ext4':
            time.sleep(62); s.measured('settled', s.nothing); r = ROW[-1]; check((r['read'], r['unchanged']) == (3, 11), f'ext4: files changed in the last minute were read once more: read {r["read"]}, skipped {r["unchanged"]}'); s.measured('settled', s.nothing); r = ROW[-1]; check((r['read'], r['unchanged']) == (0, 14), f'ext4: and then skipped: read {r["read"]}, skipped {r["unchanged"]}')
            s.stop(); before = os.stat(m).st_dev; root(f'umount {m}; losetup -f --show {W}/xfs-dummy.img 2>/dev/null || (truncate -s 1M {W}/xfs-dummy.img; losetup -f --show {W}/xfs-dummy.img)'); root(f'mount -o loop {W}/ext4.img {m}'); after = os.stat(m).st_dev
            s.start().login(); time.sleep(3); s.measured('remount', s.nothing); r = ROW[-1]; check(before != after and r['read'] == 0 and r['unchanged'] == 14, f'remounted with device {before} then {after}: read {r["read"]}, skipped {r["unchanged"]}')
        s.stop()
    bad = [r['what'] for r in ROW if r.get('ok') is False]; print('failed checks:', bad); sys.exit(bool(bad))

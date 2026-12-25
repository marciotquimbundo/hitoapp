import sys, json, uuid, time, pathlib, os
R = pathlib.Path(__file__).parent.parent; sys.path.insert(0, str(R / 'rig'))
import setup
h = setup.h; want = int(sys.argv[1])
while True:
    f = h.get(f'/api/v1/libraries/{setup.lib}/folders'); f = f if isinstance(f, list) else f.get('items', f)
    j = f[0].get('latest_job') or {}
    if j.get('state') in ('complete', 'failed'): break
    time.sleep(1)
ops = [{'id': str(uuid.uuid4()), 'action': {'kind': 'playlist_create', 'playlist_id': str(uuid.uuid4()), 'name': 'A target list' if i == 0 else f'Synthetic mix {i:03d}'}} for i in range(want)]
for i in range(0, want, 100):
    h.post('/api/v1/sync', {'device_id': 'bench-device', 'operations': ops[i:i+100]}); assert h.last[0] == 200, h.last[0]
p = h.get('/api/v1/playlists'); t = h.get('/api/v1/recordings?limit=1')
print('playlists', len(p), 'bytes', h.last[2], 'tracks', t['total'], 'scan', j.get('state'))
(R / 'rig' / 'cookie').write_text(h.cookie)

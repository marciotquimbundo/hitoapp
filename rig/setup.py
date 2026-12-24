import json, os, secrets
from h import H, CRED
if not CRED.exists():
    CRED.write_text(json.dumps({'username': 'bench', 'password': secrets.token_hex(16)})); os.chmod(CRED, 0o600)
h = H(login=False); h.post('/api/v1/setup', json.loads(CRED.read_text())); print('setup', h.last[0])
h.login(); s = h.get('/api/v1/metadata/settings'); print(json.dumps(s))
r = h.req('PUT', '/api/v1/metadata/settings', {'revision': s.get('revision'), 'enabled': False, 'providers': []}); print('meta', h.last[0], str(r)[:300])
libs = h.get('/api/v1/libraries'); print(json.dumps(libs)[:400])
lib = (libs if isinstance(libs, list) else libs['items'])[0]['id']
r = h.post(f'/api/v1/libraries/{lib}/folders', {'directory': {'directory_id': 'big', 'components': []}, 'name': 'Big'}); print('folder', h.last[0], json.dumps(r)[:500])

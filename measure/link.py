"""Links artists the way artist matching stores it, for every account, with a share of merged, split, retired, cleared and unlinked rows."""
import json, os, random, sqlite3, sys, uuid
db, share = sys.argv[1], float(sys.argv[2]); st = os.stat(db); d = sqlite3.connect(db); X = d.execute; X('pragma foreign_keys=off'); random.seed(5)
uid = lambda: str(uuid.UUID(bytes=random.randbytes(16), version=4)); odd = {}
def note(k): odd[k] = odd.get(k, 0) + 1
scope, = X("select sql from sqlite_master where name='recording_artist_association_scope'").fetchone(); X('drop trigger recording_artist_association_scope')
for (u,) in X('select id from users').fetchall():
    receipt = X("insert into artist_identity_choice_receipts(user_id,request_id,request_digest,receipt) values(?,?,'lab','{}')", (u, uid())).lastrowid
    groups, G, A, K, L = {}, [], [], [], []
    def group(key):
        if key not in groups: i = uid(); groups[key] = (i, uid()); G.append((i, u, 'builtin_musicbrainz', groups[key][1]))
        return groups[key]
    fate = {}
    rows = X('''select r.id,r.library_id,c.artist_id,a.name,r.metadata_source_id,r.metadata_observation_id,p.artist_operation_id from recordings r join account_recording_credits c on c.recording_id=r.id and c.user_id=?1
        join account_artists a on a.user_id=c.user_id and a.id=c.artist_id left join personal_recording_metadata p on p.user_id=?1 and p.recording_id=r.id where r.metadata_observation_id is not null order by r.rowid''', (u,)).fetchall()
    for r, lib, a, name, src, ob, op in rows:
        base = name.split(' feat. ')[0]
        if base not in fate: fate[base] = random.random() < share, random.random()
        linked, z = fate[base]
        if not linked: continue
        key = base
        if z < .03: key = 'merged ' + str(int(z * 1000)); note('merged')
        elif z < .06 and random.random() < .5: key = base + ' split'; note('split')
        g, mb = group(key); k = uid(); y = random.random() if z > .95 else 1
        A.append((k, u, lib, r, a, src, ob, 'recording_artist', 'builtin_musicbrainz', mb, 'user_confirmed'))
        if y < .04: K.append((u, r, 2, None, None, None, None, None, None, 0)); note('cleared'); continue
        if y < .08: note('retired')
        if .08 <= y < .12: L.append((u, r, 1, k, 0)); note('unlinked')
        K.append((u, r, 1, k, g, a, op, ob, receipt, int(y < .08)))
    d.executemany('insert into account_artist_identity_groups(id,user_id,provider_kind,provider_artist_id) values(?,?,?,?)', G)
    d.executemany('insert into recording_artist_associations(id,user_id,library_id,recording_id,artist_id,source_id,observation_id,role,provider_kind,provider_artist_id,evidence) values(?,?,?,?,?,?,?,?,?,?,?)', A)
    d.executemany('insert into recording_artist_identity_choices(user_id,recording_id,revision,association_id,group_id,artist_id,artist_operation_id,observation_id,selection_order,retired) values(?,?,?,?,?,?,?,?,?,?)', K)
    d.executemany('insert into recording_artist_association_changes(user_id,recording_id,revision,association_id,linked) values(?,?,?,?,?)', L)
    top = X('select count(*) n from account_recording_credits where user_id=? group by artist_id order by n desc limit 3', (u,)).fetchall()
    print('account', u[:4], 'credits', len(rows), 'linked', len(K), 'artist names', len(fate), 'identities', len(G), 'account artists', X('select count(*) from account_artists where user_id=?', (u,)).fetchone()[0], 'most tracks', [t for t, in top])
X(scope); d.commit(); print('odd rows', odd, 'fk', X('select count(*) from pragma_foreign_key_check').fetchone()); d.close()
for f in (db, db + '-wal', db + '-shm'):
    if os.path.exists(f): os.chown(f, st.st_uid, st.st_gid)

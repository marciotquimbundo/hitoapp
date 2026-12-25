import os, sqlite3, sys
db, clones = sys.argv[1], int(sys.argv[2]); st = os.stat(db); d = sqlite3.connect(db); X = d.execute; X('pragma foreign_keys=off')
main, = X("select id from libraries where owner_id is null").fetchone(); X("insert into libraries(id,name) values('extra','Extra')")
X("create temp table feat as select r.id, r.metadata_observation_id o, substr(r.artist,1,instr(r.artist,' feat. ')-1) a, substr(r.artist,instr(r.artist,' feat. ')+7) b from recordings r where r.artist like '% feat. %'")
X("insert or ignore into recording_credit_observations select o,id,a,lower(a) from feat")
X("insert or ignore into recording_credited_artist_observations(observation_id,position,recording_id,name,role) select o,0,id,a,'main' from feat union all select o,1,id,b,'featured' from feat")
X("create temp table src as select id from recordings"); X("create temp table srcrel as select distinct release_id id from recordings")
def cols(t): return [r[1] for r in X(f'pragma table_info({t})') if r[1] != 'sequence']
def clone(k, lib, where, relwhere):
    s = f"'-{k}'"; name = f"' ({k})'"
    ids = {'id', 'recording_id', 'release_id', 'source_id', 'observation_id', 'metadata_source_id', 'metadata_observation_id', 'initial_file_checksum', 'file_checksum', 'identity_key', 'provider_id', 'audio_digest'}
    def copy(t, cond):
        c = cols(t)
        def e(x):
            if x in ids: return f'{x}||{s}'
            if x == 'library_id': return f"'{lib}'"
            if x == 'relative_path': return f"json_quote(json_extract(relative_path,'$')||{s})"
            if x in ('artist', 'album_artist', 'credit_label') or (x == 'name' and 'credited' in t): return f'{x}||{name}'
            if x == 'credit_key': return f'{x}||lower({name})'
            return x
        X(f"insert into {t}({','.join(c)}) select {','.join(map(e, c))} from {t} where {cond}")
    rec = f'(select id from recordings where id in (select id from src) and {where})'; src = f'(select id from sources where recording_id in {rec})'
    copy('releases', f'id in (select id from srcrel) and {relwhere}'); copy('recordings', f'id in {rec}'); copy('sources', f'recording_id in {rec}'); copy('metadata_observations', f'recording_id in {rec}')
    copy('source_metadata', f'source_id in {src}'); copy('local_files', f'source_id in {src}'); copy('source_genres', f'source_id in {src}'); copy('recording_credit_observations', f'recording_id in {rec}'); copy('recording_credited_artist_observations', f'recording_id in {rec}')
for k in range(1, clones + 1): clone(f'c{k}', main, '1', '1')
some = "select id from releases where artist in ('Prolific 100','Prolific 300') or artist like '%7'"
clone('x', 'extra', f'release_id in ({some})', f'id in ({some})')
d.commit(); print('recordings', X('select library_id,count(*) from recordings group by 1').fetchall()); print('fk', X('select count(*) from pragma_foreign_key_check').fetchone())
d.close()
for f in (db, db + '-wal', db + '-shm'):
    if os.path.exists(f): os.chown(f, st.st_uid, st.st_gid)

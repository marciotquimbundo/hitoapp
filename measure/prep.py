import sqlite3, sys
c = sqlite3.connect(sys.argv[1]); u = c.execute('select id from users limit 1').fetchone()[0]
c.execute('delete from sessions')
print('jobs', c.execute('select state,count(*) from jobs group by 1').fetchall())
c.execute("update jobs set state='complete',lease_until=null,lease_token=null where state!='complete'")
rec = [r[0] for r in c.execute('select id from recordings order by id limit 3000')]
c.executemany('insert or ignore into listening_history values(?,?,unixepoch()-?,1)', [(u, r, i * 600) for i, r in enumerate(rec)])
c.executemany('insert or ignore into likes values(?,?,1)', [(u, r) for r in rec[:300]])
c.commit(); print(c.execute('select (select count(*) from recordings),(select count(*) from listening_history),(select count(*) from likes)').fetchone())
c.execute('pragma wal_checkpoint(truncate)'); c.close()

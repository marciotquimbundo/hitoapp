import sys
B = 'crates/core/src/library_storage/'; ST = B + 'inspection/snapshot/file_stamp.rs'
M = {
 'settle-two-seconds': ('crates/core/src/context.rs', 'Duration::from_secs(60)', 'Duration::from_secs(2)'),
 'files-not-marked-seen': (B + 'scanner.rs', '        self.mark_seen(lease, &mut seen).await?;\n        let elapsed', '        let elapsed'),
 'no-change-time': (ST, '            metadata.ctime(),\n            metadata.ctime_nsec(),\n            metadata.ino()', '            0,\n            0,\n            metadata.ino()'),
 'no-inode': (ST, '            metadata.ino()\n', '            0\n'),
 'no-settling': (ST, '(settled && records_every_change(file))', '((settled || true) && records_every_change(file))'),
 'every-volume-trusted': (ST, 'matches!(volume, EXT', 'volume != 1 || matches!(volume, EXT'),
 'not-ready-skipped': (B + 'inspection/cache.rs', 'self.ready && self.metadata_current()', 'self.metadata_current()'),
 'old-inspection-skipped': (B + 'inspection/cache.rs', 'self.ready && self.metadata_current()', 'self.ready'),
 'scan-by-hand-skips': (B + 'scanner.rs', 'Some(cached) if lease.changes_only =>', 'Some(cached) =>'),
 'scan-by-hand-joins-automatic': (B + 'service.rs', 'DO UPDATE SET kind = excluded.kind', 'DO UPDATE SET kind = kind'),
 'running-scan-not-widened': (B + 'worker.rs', 'let widened = lease.changes_only', 'let widened = false && lease.changes_only'),
}
if sys.argv[1] == 'list': import json; print(json.dumps(list(M)))
else:
    p, a, b = M[sys.argv[1]]; s = open(p).read(); assert s.count(a) == 1, s.count(a); open(p, 'w').write(s.replace(a, b))

import json, statistics, sys, collections
R = collections.defaultdict(list)
for f in sys.argv[1:]:
    for l in open(f): r = json.loads(l); R[(r['net'], r['cpu'], r['page'], r['phase'], r['variant'])].append(r)
q = lambda x, f: sorted(x)[min(len(x) - 1, int(len(x) * f))]
print('| net | cpu | page | visit | n | base p50 / p95 ms | head p50 / p95 ms | ratio | base bytes | head bytes |\n|---|---|---|---|---|---|---|---|---|---|')
for net, cpu in [('none', 1), ('none', 6), ('lte', 1), ('f3g', 1), ('slow', 1)]:
    for page in ('signin', 'home'):
        for phase in ('first', 'repeat', 'deploy', 'rollback', 'dropped'):
            c = {v: R.get((net, cpu, page, phase, v), []) for v in ('base', 'head')}
            if not all(c.values()): continue
            t = {v: [r['usable'] for r in c[v] if r['usable']] for v in c}; b = {v: statistics.median(r['bytes'] for r in c[v]) for v in c}
            lost = {v: len(c[v]) - len(t[v]) for v in c}
            if not all(t.values()): print('NEVER USABLE', net, cpu, page, phase, lost); continue
            m = {v: statistics.median(t[v]) for v in t}
            print(f"| {net} | {cpu}x | {page} | {phase} | {len(t['base'])}/{len(t['head'])}{' LOST ' + str(lost) if any(lost.values()) else ''} | {m['base']:.0f} / {q(t['base'], .95):.0f} | {m['head']:.0f} / {q(t['head'], .95):.0f} | {m['base'] / m['head']:.1f}x | {b['base']:,.0f} | {b['head']:,.0f} |")
for k, rs in sorted(R.items()):
    if k[3] == 'dropped' and 'cutAt' in rs[0]: print('cut', *k, 'app.js bytes before the cut', [r['cutAt'] for r in rs], 'after the reload', [r['appAfter'] for r in rs])

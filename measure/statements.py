import json, sys
out = []
for l in open(sys.argv[1]):
    try: d = json.loads(l)
    except Exception: continue
    f = d.get('fields', d)
    if 'sqlx' not in json.dumps(d.get('target', '')): continue
    s = f.get('db.statement') or f.get('summary') or ''
    out.append({'sql': s.strip().strip('"') or f.get('summary'), 'summary': f.get('summary'), 'rows': f.get('rows_returned'), 'ms': round(f.get('elapsed_secs', 0) * 1000, 2)})
if not out: print(open(sys.argv[1]).read()[:1500])
for o in out: print(o['ms'], 'ms rows', o['rows'], '|', (o['summary'] or '')[:90], '| len', len(o['sql'] or ''))
json.dump(out, open('results/statements.json', 'w'))

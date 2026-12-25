import { chromium } from 'playwright'; import { readFileSync, appendFileSync } from 'node:fs'; import net from 'node:net'; import { randomUUID } from 'node:crypto';
const { KIND, P } = process.env, cookie = readFileSync('cookie', 'utf8').trim(), ports = { base: 18080, head: 18081 };
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const slow = !['fast', 'real'].includes(KIND), RATE = 1.6e6 / 8, RTT = 150;
const api = async (v, path, body) => { const r = await fetch(`http://localhost:${ports[v]}/api/v1${path}`, { method: body ? 'POST' : 'GET', headers: { cookie, 'x-hito-request': '1', ...(body ? { 'content-type': 'application/json' } : {}) }, body: body && JSON.stringify(body) }); if (!r.ok) throw new Error(`${path} ${r.status} ${(await r.text()).slice(0, 200)}`); return r.json(); };
const push = async (v, actions) => { for (let i = 0; i < actions.length; i += 100) await api(v, '/sync', { device_id: 'bench-device', operations: actions.slice(i, i + 100).map((action) => ({ id: randomUUID(), action })) }); };
const proxies = {};
if (KIND === 'drop') for (const v of ['base', 'head']) { const open = new Set(); const p = proxies[v] = { down: false, cut() { p.down = true; for (const s of open) s.destroy(); open.clear(); } };
  net.createServer((a) => { if (p.down) return a.destroy(); const b = net.connect(ports[v] + 10000, '127.0.0.1'); open.add(a).add(b); let sync = false; for (const [x, y] of [[a, b], [b, a]]) { x.on('error', () => {}); x.on('close', () => { y.destroy(); open.delete(x); }); }
    a.on('data', (d) => { if (/^(GET|POST) /.test(d.toString('latin1', 0, 5))) sync = d.includes('POST /api/v1/sync'); if (p.lose && d.toString('latin1').toLowerCase().includes('x-inertia-partial-data: playlists')) { const f = p.lose; p.lose = undefined; f(); return; } b.write(d); }); b.on('data', (d) => { if (sync && p.reply) { const f = p.reply; p.reply = undefined; f(); return; } a.write(d); }); }).listen(ports[v], '127.0.0.1'); }
await sleep(300);
const target = (await api('base', '/playlists')).find((p) => p.kind === 'local' && p.name.startsWith('A target list')).id;
const tracks = (await api('base', '/recordings?limit=200')).items.map((t) => t.id);
const browser = await chromium.launch({ args: ['--no-sandbox'] }); console.log('chromium', browser.version(), 'node', process.version);
const [cn, cv] = cookie.split('=');
const inPage = ({ go, seen, gap, next, done, vanish, real }) => new Promise((resolve) => {
  const out = { long: 0, longest: 0 }, t0 = performance.now(); out.t0 = performance.timeOrigin + t0;
  const po = new PerformanceObserver((l) => l.getEntries().forEach((e) => { out.long += Math.max(0, e.duration - 50); out.longest = Math.max(out.longest, e.duration); })); po.observe({ type: 'longtask' }); window.__out = out;
  const find = (s) => (s.text ? [...document.querySelectorAll(s.css)].find((e) => e.textContent.trim().startsWith(s.text)) : document.querySelector(s.css));
  const when = (check, then) => { if (check()) return then(); const mo = new MutationObserver(() => { if (check()) { mo.disconnect(); then(); } }); mo.observe(document.documentElement, { subtree: true, childList: true, attributes: true, characterData: true }); };
  const now = () => performance.now() - t0;
  find(go).click();
  when(() => (vanish ? !find(seen) : !!find(seen)), () => { out.seen = now(); if (!next) return resolve(out);
    if (real) { const el = find(next), box = el.getBoundingClientRect(), like = el.getAttribute('aria-label') ?? ''; let prev = performance.now(); out.frozen = 0; const tick = (t) => { const n = performance.now(); out.frozen = Math.max(out.frozen, n - prev); prev = n; if (!out.stop) requestAnimationFrame(tick); }; requestAnimationFrame(tick);
      addEventListener('click', (e) => { out.handled = performance.timeOrigin + performance.now(); out.hit = !!e.target.closest(next.css) || e.target.closest('button')?.getAttribute('aria-label')?.slice(-8) === like.slice(-8); }, { capture: true, once: true });
      when(() => (done.path ? location.pathname === done.path && !!document.querySelector(done.css) : !!document.querySelector(`button[aria-label=${CSS.escape('Unl' + like.slice(1))}]`)), () => { out.doneAt = performance.timeOrigin + performance.now(); out.stop = true; resolve(out); });
      window.pageSeen({ x: box.x + box.width / 2, y: box.y + box.height / 2 }); return; }
    setTimeout(() => { const el = find(next); out.next = now(); const like = el.getAttribute('aria-label') ?? ''; el.click();
      when(() => (done.path ? location.pathname === done.path && !!document.querySelector(done.css) : !!document.querySelector(`button[aria-label=${CSS.escape('Unl' + like.slice(1))}]`)), () => { out.done = now(); resolve(out); }); }, gap); });
});
async function sample(v, { action, n, gap = 0, cpu = 1, cut }) {
  const base = `http://localhost:${ports[v]}`; if (proxies[v]) Object.assign(proxies[v], { down: false, reply: undefined, lose: undefined });
  const old = (await api(v, `/playlists/${target}`)).entries; if (old.length) await push(v, old.map((e) => ({ kind: 'entry_remove', playlist_id: target, entry_id: e.entry_id })));
  const edit = action === 'edit'; if (edit) await push(v, tracks.slice(0, n + 5).map((r, i) => ({ kind: 'entry_insert', playlist_id: target, entry_id: randomUUID(), recording_id: r, position: 1e12 + i })));
  if (action === 'like') await push(v, tracks.map((r) => ({ kind: 'like_set', recording_id: r, liked: false })));
  const name = 'A target list'; if (cut) await push(v, [{ kind: 'playlist_rename', playlist_id: target, name }]);
  const context = await browser.newContext({ viewport: { width: 1400, height: 1000 } }); await context.addCookies([{ name: cn, value: cv, url: base, httpOnly: true, sameSite: 'Strict' }]);
  const page = await context.newPage(), cdp = await context.newCDPSession(page), reqs = new Map(); let last = Date.now();
  cdp.on('Network.requestWillBeSent', (e) => { last = Date.now(); const h = Object.entries(e.request.headers).find(([k]) => k.toLowerCase() === 'x-inertia-partial-data')?.[1]; reqs.set(e.requestId, { path: e.request.url.replace(base, ''), method: e.request.method, only: h, sent: e.wallTime * 1e3, off: (e.wallTime - e.timestamp) * 1e3 }); });
  cdp.on('Network.loadingFinished', (e) => { last = Date.now(); const r = reqs.get(e.requestId); if (r) { r.done = e.timestamp * 1e3 + r.off; r.bytes = e.encodedDataLength; if (r.path === '/api/v1/sync' && r.method === 'POST') onSync?.(); } });
  cdp.on('Network.loadingFailed', (e) => { last = Date.now(); const r = reqs.get(e.requestId); if (r) { r.failed = e.canceled ? 'cancelled' : e.errorText; r.done = e.timestamp * 1e3 + r.off; } });
  let onSync, clickAt; await cdp.send('Network.enable'); await cdp.send('Performance.enable');
  const busyTime = async () => (await cdp.send('Performance.getMetrics')).metrics.find((m) => m.name === 'TaskDuration').value * 1e3;
  if (KIND === 'real') await page.exposeFunction('pageSeen', async ({ x, y }) => { await sleep(gap); clickAt = Date.now(); const m = { x, y, button: 'left', clickCount: 1 }; await Promise.all([cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', ...m }), cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', ...m })]); });
  try {
    await page.goto(base + (edit ? `/playlists/${target}` : '/library')); await page.waitForSelector(edit ? 'table tbody tr' : 'tbody input[type=checkbox]'); await sleep(900);
    let go, seen, vanish = false;
    if (edit) {
      await page.getByRole('button', { name: 'Edit', exact: true }).click(); await page.waitForSelector('.done-editing');
      if (cut) await page.locator('.playlist-name-field input').fill(name + ' renamed');
      await page.evaluate(async (k) => { for (let i = 0; i < k; i++) { document.querySelector('button[aria-label^="Remove "][aria-label$=" from playlist"]').click(); await new Promise((r) => setTimeout(r)); } }, cut ? n - 1 : n);
      go = seen = { css: '.done-editing' }; vanish = true;
    } else {
      await page.evaluate(async (k) => { const all = [...document.querySelectorAll('tbody input[type=checkbox]')]; for (const c of all.slice(0, k)) { c.click(); await new Promise((r) => setTimeout(r)); } }, n);
      const count = await page.textContent('.selection-count'); if (!count.startsWith(`${n} `)) throw new Error('selected ' + count);
      await page.getByRole('button', { name: 'Add to playlist', exact: true }).first().click(); await page.waitForSelector('[role=menuitem]');
      go = { css: '[role=menuitem]', text: name }; seen = { css: '.notice', text: `Added ${n} to` };
    }
    await sleep(300);
    if (slow) await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: RTT, downloadThroughput: RATE, uploadThroughput: 750e3 / 8 });
    if (cpu > 1) await cdp.send('Emulation.setCPUThrottlingRate', { rate: cpu });
    if (cut) { const drop = async () => { proxies[v].cut(); cutAt = Date.now(); await sleep(3000); proxies[v].down = false; upAt = Date.now(); }; var cutAt, upAt;
      proxies[v][cut === 'reply' ? 'reply' : 'lose'] = drop; }
    const next = action === 'like' ? { css: 'tbody button[aria-label^="Like "]' } : action === 'open' ? { css: `.sidebar a[href="/playlists/${target}"]` } : undefined;
    const busy0 = await busyTime();
    const run = page.evaluate(inPage, { real: KIND === 'real', go, seen, vanish, gap, next, done: action === 'open' ? { path: `/playlists/${target}`, css: '[aria-label="Playlist entries"] tbody tr' } : {} }).catch((e) => ({ error: String(e).slice(0, 120) }));
    const out = cut ? {} : await Promise.race([run, sleep(90000).then(() => ({ error: 'timeout' }))]);
    if (cut) { const t = Date.now(); let ok = null; while (Date.now() - t < 45000) { await sleep(100); if (!upAt) continue; const want = (await api(v, '/playlists')).find((p) => p.id === target).name; const shown = await page.evaluate((id) => document.querySelector(`.sidebar a[href="/playlists/${id}"] .sidebar-row-text span`)?.textContent, target); if (want === shown) { ok = Date.now() - upAt; out.name = want; break; } } out.right_after_ms = ok; }
    if (!cut && (!next || KIND === 'real')) while (Date.now() - last < 900 || [...reqs.values()].some((r) => !r.done && !r.path.includes('/changes/events'))) await sleep(100);
    if (cut) await sleep(1500);
    const t0 = out.t0 ?? 0, after = [...reqs.values()].filter((r) => r.only === 'playlists'), fin = after.filter((r) => r.done && !r.failed);
    const likePost = [...reqs.values()].filter((r) => r.method === 'POST' && r.path === '/api/v1/sync')[1];
    const longs = cut ? {} : await page.evaluate(() => ({ long: window.__out.long, longest: window.__out.longest })).catch(() => ({}));
    const row = { v, kind: KIND, p: +P, action, n, gap, cpu, cut, reloads: after.length, failed: after.filter((r) => r.failed).length, bytes: fin.reduce((s, r) => s + r.bytes, 0), settled: fin.length && t0 ? Math.max(...fin.map((r) => r.done)) - t0 : null, seen: out.seen, wait: out.done - out.next, late: out.next - out.seen - gap, saved: likePost?.done ? likePost.done - t0 - out.next : null, error: out.error, right_after_ms: out.right_after_ms, name: out.name, ...longs, busy: cut ? null : (await busyTime()) - busy0, handled: out.handled - clickAt, felt: out.doneAt - clickAt, frozen: out.frozen, hit: out.hit };
    appendFileSync('samples.jsonl', JSON.stringify(row) + '\n'); return row;
  } finally { await context.close(); if (proxies[v]) proxies[v].down = false; }
}
const cells = { fast: [...[1, 10, 100].map((n) => ({ action: 'settle', n })), { action: 'settle', n: 100, cpu: 4 }, { action: 'edit', n: 10 }, { action: 'edit', n: 100 }, ...[1, 100].flatMap((n) => [{ action: 'open', n }, { action: 'like', n }]), { action: 'like', n: 100, gap: 500 }, { action: 'open', n: 100, gap: 500 }, { action: 'open', n: 100, cpu: 4 }, { action: 'like', n: 100, cpu: 4 }] };
cells.slow = cells.fast.filter((c) => !c.cpu); cells.drop = ['reply', 'reloads'].map((cut) => ({ action: 'edit', n: 100, cut }));
cells.real = [{ action: 'settle', n: 1 }, { action: 'settle', n: 10 }, { action: 'settle', n: 100 }, ...['open', 'like'].flatMap((action) => [{ action, n: 1, gap: 500 }, { action, n: 10, gap: 500 }, { action, n: 100, gap: 500 }, { action, n: 100, gap: 0 }, { action, n: 100, gap: 500, cpu: 4 }])];
const samples = KIND === 'real' ? 12 : KIND === 'fast' ? 12 : KIND === 'slow' ? 7 : 6;
const q = (a, f) => { const s = a.filter((x) => Number.isFinite(x)).sort((x, y) => x - y); return s.length ? Math.round(s[Math.min(s.length - 1, Math.floor(s.length * f))]) : '-'; };
await sample('base', { action: 'settle', n: 1 }).catch(() => {}); await sample('head', { action: 'settle', n: 1 }).catch(() => {});
console.log('cell | v | n | reloads | bytes | settled p50/p95 | seen p50/p95 | wait p50/p95 | saved p50/p95 | long p50 | right_after p50/max | errors | busy p50 | click handled p50/p95 | click felt p50/p95 | longest frame p50 | hits');
for (const c of cells[KIND]) { const rows = [], bad = [];
  for (let i = 0; i < samples; i++) for (const v of i % 2 ? ['head', 'base'] : ['base', 'head']) try { rows.push(await sample(v, c)); } catch (e) { bad.push(v + ' ' + String(e.message).slice(0, 160).replace(/\n/g, ' ')); }
  for (const v of ['base', 'head']) { const r = rows.filter((x) => x.v === v), g = (k) => r.map((x) => x[k]); console.log([`${c.action} n=${c.n}${c.gap ? ' gap=' + c.gap : ''}${c.cpu ? ' cpu/' + c.cpu : ''}${c.cut ? ' cut-' + c.cut : ''}`, v, r.length, `${q(g('reloads'), .5)} (failed ${q(g('failed'), .5)})`, q(g('bytes'), .5), `${q(g('settled'), .5)}/${q(g('settled'), .95)}`, `${q(g('seen'), .5)}/${q(g('seen'), .95)}`, `${q(g('wait'), .5)}/${q(g('wait'), .95)}`, `${q(g('saved'), .5)}/${q(g('saved'), .95)}`, q(g('long'), .5), `${q(g('right_after_ms'), .5)}/${q(g('right_after_ms'), 1)}`, r.filter((x) => x.error).length, q(g('busy'), .5), `${q(g('handled'), .5)}/${q(g('handled'), .95)}`, `${q(g('felt'), .5)}/${q(g('felt'), .95)}`, q(g('frozen'), .5), r.filter((x) => x.hit).length].join(' | ')); }
  if (bad.length) console.log('BAD', bad.length, bad[0]); }
await browser.close(); process.exit(0);

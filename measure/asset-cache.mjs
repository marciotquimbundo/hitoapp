import { spawn } from 'node:child_process'; import fs from 'node:fs'; import net from 'node:net'; import http from 'node:http'; import path from 'node:path'; import os from 'node:os';
const [, , mode, netName, cpuS, samplesS, pagesS, only] = process.argv; const sleep = ms => new Promise(r => setTimeout(r, ms));
const ORIGIN = 'http://localhost:19000', PORT = { base: { a: 18080, b: 18082 }, head: { a: 18081, b: 18083 } };
const NETS = { none: { downKbps: 0, upKbps: 0, rtt: 0 }, lte: { downKbps: 9000, upKbps: 5000, rtt: 60 }, f3g: { downKbps: 1600, upKbps: 750, rtt: 150 }, slow: { downKbps: 400, upKbps: 400, rtt: 400 } };
const cookie = fs.readFileSync('rig/.session-18080', 'utf8').trim(); const APP_JS = fs.statSync('web-base-b/assets/app.js').size;
function shaper(port) {
  const cfg = { target: 0, ...NETS.none }, stats = { down: 0, app: 0 }, free = { down: 0, up: 0 }, socks = new Set(); let blocked = false;
  const pipe = (src, dst, dir, first, conn) => {
    const q = []; let busy = false, ended = false; const t0 = performance.now() + (first ? cfg.rtt : 0);
    const pump = async () => {
      if (busy) return; busy = true;
      while (q.length) { const { b, at } = q.shift(); const kbps = cfg[dir + 'Kbps'], rtt = cfg.rtt;
        for (let o = 0; o < b.length; o += 1400) { const p = b.subarray(o, o + 1400); let when = Math.max(at, performance.now());
          if (kbps) { const s = Math.max(free[dir], at - rtt / 2, performance.now() - rtt / 2); free[dir] = s + p.length * 8 / kbps; when = free[dir] + rtt / 2; }
          const w = when - performance.now(); if (w > 1) await sleep(w); if (dst.destroyed) return; dst.write(p); if (dir === 'down') { stats.down += p.length; if (conn.app) stats.app += p.length; } } }
      busy = false; if (ended) dst.end(); src.resume(); };
    src.on('data', b => { if (dir === 'up' && b.toString('latin1', 0, 4) === 'GET ') conn.app = b.toString('latin1', 4, 18) === '/assets/app.js'; q.push({ b, at: Math.max(performance.now(), t0) + cfg.rtt / 2 }); if (q.length > 64) src.pause(); pump(); });
    src.on('end', () => { ended = true; if (!busy) dst.end(); }); };
  const srv = net.createServer({ allowHalfOpen: true }, c => { if (blocked) return void c.destroy(); const u = net.connect(cfg.target, '127.0.0.1'); c.setNoDelay(true); u.setNoDelay(true); socks.add(c); socks.add(u); const conn = { app: false }; pipe(c, u, 'up', true, conn); pipe(u, c, 'down', false, conn);
    let done = false; const kill = () => { if (done) return; done = true; socks.delete(c); socks.delete(u); c.destroy(); u.destroy(); }; c.on('error', kill); u.on('error', kill); c.on('close', kill); u.on('close', () => setTimeout(kill, cfg.rtt + 200)); });
  const drop = async () => { blocked = true; for (const s of [...socks]) s.destroy(); await sleep(50); blocked = false; free.down = free.up = 0; };
  return new Promise(r => srv.listen(port, '127.0.0.1', () => r({ cfg, stats, drop })));
}
const root = '/ms-playwright', dir = fs.readdirSync(root).find(d => /^chromium-\d+$/.test(d)), bin = fs.readdirSync(path.join(root, dir)).find(d => /^chrome-linux/.test(d)), CHROME = path.join(root, dir, bin, 'chrome');
async function launch() {
  const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'prof-'));
  const p = spawn(CHROME, ['--headless=new', '--no-sandbox', `--user-data-dir=${prof}`, '--remote-debugging-port=0', '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-component-update', '--disable-background-networking', '--disable-sync', '--mute-audio', '--window-size=1280,900', '--password-store=basic', 'about:blank'], { stdio: 'ignore' });
  let f = []; for (let i = 0; i < 200; i++) { try { f = fs.readFileSync(path.join(prof, 'DevToolsActivePort'), 'utf8').split('\n'); if (f[1]) break; } catch {} await sleep(50); }
  const ws = new WebSocket(`ws://127.0.0.1:${f[0]}${f[1]}`); await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; }); let id = 0; const wait = new Map(), subs = new Set();
  ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id) { const w = wait.get(d.id); wait.delete(d.id); d.error ? w[1](new Error(JSON.stringify(d.error))) : w[0](d.result); } else for (const s of subs) s(d); };
  const send = (method, params = {}, sessionId) => new Promise((r, j) => { const i = ++id; wait.set(i, [r, j]); ws.send(JSON.stringify({ id: i, method, params, sessionId })); });
  return { send, on: f => { subs.add(f); return () => subs.delete(f); }, async close() { try { await send('Browser.close'); } catch {} await sleep(200); p.kill('SIGKILL'); await sleep(100); fs.rmSync(prof, { recursive: true, force: true, maxRetries: 5, retryDelay: 100 }); } };
}
async function tab(b, { cpu = 1, selector, signedIn, origin = ORIGIN }) {
  const { targetId } = await b.send('Target.createTarget', { url: 'about:blank' }); const { sessionId: S } = await b.send('Target.attachToTarget', { targetId, flatten: true }); const s = (m, p) => b.send(m, p, S);
  await s('Page.enable'); await s('Network.enable'); await s('Runtime.enable'); if (signedIn) { const [name, value] = cookie.split('='); await s('Network.setCookie', { name, value, url: origin + '/', httpOnly: true }); }
  if (cpu > 1) await s('Emulation.setCPUThrottlingRate', { rate: cpu });
  await s('Page.addScriptToEvaluateOnNewDocument', { source: `(()=>{const f=()=>{if(document.querySelector(${JSON.stringify(selector)}))requestAnimationFrame(()=>setTimeout(()=>{window.__usable=performance.now()},0));else setTimeout(f,10)};f()})()` });
  const reqs = new Map(), scripts = []; const off = b.on(d => { if (d.sessionId !== S) return; const p = d.params; if (d.method === 'Debugger.scriptParsed' && p.url.includes('/assets/')) scripts.push(p.url.replace(origin, ''));
    if (d.method === 'Network.requestWillBeSent') reqs.set(p.requestId, { url: p.request.url.replace(origin, ''), got: 0 }); const r = p && reqs.get(p.requestId); if (!r) return;
    if (d.method === 'Network.responseReceived') r.from = p.response.fromServiceWorker ? 'sw' : p.response.fromDiskCache ? 'disk' : r.from || 'net'; if (d.method === 'Network.requestServedFromCache') r.from = 'cache'; if (d.method === 'Network.dataReceived') r.got += p.dataLength; if (d.method === 'Network.loadingFinished') { r.end = 1; r.wire = p.encodedDataLength; } if (d.method === 'Network.loadingFailed') { r.end = 1; r.fail = p.errorText; } });
  const ev = async e => (await s('Runtime.evaluate', { expression: e, awaitPromise: true, returnByValue: true })).result.value;
  const usable = async (limit = 120000) => { const t = performance.now(); while (performance.now() - t < limit) { let v; try { v = await ev('window.__usable'); } catch {} if (v) return Math.round(v); await sleep(25); } return null; };
  return { s, ev, reqs, scripts, usable, start: url => { reqs.clear(); return s('Page.navigate', { url: origin + url }); }, reload: () => { reqs.clear(); return s('Page.reload'); },
    async idle(ms = 500, max = 90000) { const t = performance.now(); let last = -1, since = t; while (performance.now() - t < max) { const n = [...reqs.values()].filter(r => !r.end && !/events/.test(r.url)).length * 1e6 + reqs.size; if (n !== last) { last = n; since = performance.now(); } else if (n < 1e6 && performance.now() - since > ms) return; await sleep(25); } },
    async close() { off(); await b.send('Target.closeTarget', { targetId }); } };
}
const PAGES = { signin: { url: '/', selector: 'input[type=password]' }, home: { url: '/home', selector: '#app h1', signedIn: true } };
if (mode === 'time') {
  const sh = await shaper(19000), cpu = Number(cpuS), pages = pagesS.split('.'), out = fs.createWriteStream(`results/${netName}-${cpu}x-${pagesS}${only ? '-' + only : ''}.jsonl`); const shape = n => Object.assign(sh.cfg, NETS[n]);
  for (let i = 0; i < Number(samplesS); i++) for (const page of pages) for (const variant of i % 2 ? ['head', 'base'] : ['base', 'head']) {
    const P = PAGES[page]; const row = (phase, usable, bytes, t, extra = {}) => out.write(JSON.stringify({ ...extra, net: netName, cpu, page, phase, variant, i, usable, bytes, load: +os.loadavg()[0].toFixed(1), app: [...t.reqs.values()].filter(r => r.url.startsWith('/assets/')).map(r => [r.url.split('?')[0].slice(8), r.from, r.wire, r.fail].join(':')) }) + '\n');
    let b; sh.cfg.target = PORT[variant].a;
    if (only !== 'dropped') {
    b = await launch();
    const visit = async (phase, network, throttle) => { shape(network); const t = await tab(b, { ...P, cpu: throttle }); const d0 = sh.stats.down; await t.start(P.url); const u = await t.usable(); const bytes = sh.stats.down - d0; if (phase) row(phase, u, bytes, t); shape('none'); await t.idle(); await t.close(); };
    await visit('first', netName, cpu); await visit(null, 'none', 1); await visit('repeat', netName, cpu);
    sh.cfg.target = PORT[variant].b; await sh.drop(); await visit('deploy', netName, cpu);
    sh.cfg.target = PORT[variant].a; await sh.drop(); await visit('rollback', netName, cpu); await b.close();
    }
    b = await launch(); shape(netName); const t = await tab(b, { ...P, cpu }); sh.stats.app = 0; await t.start(P.url); const w0 = performance.now(); while (sh.stats.app < APP_JS / 2 && performance.now() - w0 < 120000) await sleep(1); const cutAt = sh.stats.app; await sh.drop(); await sleep(200); const d0 = sh.stats.down; sh.stats.app = 0; await t.reload(); const u = await t.usable(); row('dropped', u, sh.stats.down - d0, t, { cutAt, appAfter: sh.stats.app }); shape('none'); await b.close();
  }
  await new Promise(r => out.end(r)); console.log('timed', netName, cpu + 'x', samplesS, 'load', os.loadavg()[0].toFixed(1)); process.exit(0);
}
const sh = await shaper(19000); const short = x => x.replace(/v=([0-9a-f]{6})[0-9a-f]+/, 'v=$1'); const uniq = a => Object.entries(a.map(short).reduce((o, x) => (o[x] = (o[x] || 0) + 1, o), {})).map(([k, v]) => `${k} x${v}`).join(', ') || 'none';
const link = p => `[...document.querySelectorAll('a')].find(a=>new URL(a.href).pathname==='${p}')`;
for (const variant of ['base', 'head']) {
  sh.cfg.target = PORT[variant].a; let b = await launch(); let t = await tab(b, PAGES.home); await t.s('Debugger.enable'); await t.start('/home'); await t.usable(); await t.idle();
  console.log(`== ${variant}: app code run by one page load, then while moving through the app`); console.log(' /home', uniq(t.scripts));
  for (const p of ['/library', '/search', '/playlists', '/settings', '/home']) { const had = t.scripts.length; const found = await t.ev(`(()=>{const a=${link(p)};a&&a.click();return !!a})()`); await sleep(400); await t.idle(); console.log(` ${p} link ${found ? 'found' : 'missing'}, at ${await t.ev('location.pathname')}, new app scripts ${t.scripts.length - had}`); }
  await t.ev('window.__tab="old"'); sh.cfg.target = PORT[variant].b; await sh.drop(); await sleep(1500); const had = t.scripts.length; await t.ev(`${link('/library')}.click()`); await sleep(1500); await t.idle();
  console.log(' tab left open over a deploy, next link: reloaded', (await t.ev('window.__tab')) !== 'old', '| ran release', await t.ev('window.__release||"a"'), '| app scripts', uniq(t.scripts.slice(had)), '| at', await t.ev('location.pathname')); await b.close();
  let split = null, seen = []; const proxy = http.createServer((q, r) => { const port = (split === 'b' || split === 'b-page-a') && /^\/assets\/app\./.test(q.url) ? PORT[variant].b : PORT[variant].a; const range = q.headers.range; const u = http.request({ host: '127.0.0.1', port, path: q.url, method: q.method, headers: { ...q.headers, host: 'localhost:19000' }, agent: false }, a => { if (/app\.js/.test(q.url)) seen.push(`${port === PORT[variant].b ? 'B' : 'A'}${range ? ' ' + range : ''} -> ${a.statusCode} ${a.headers['cache-control']}`); r.writeHead(a.statusCode, a.headers); if (split === 'half' && /app\.js/.test(q.url)) { let n = 0; a.on('data', d => { if (r.destroyed) return; n += d.length; if (n > APP_JS / 2) { setTimeout(() => { a.destroy(); r.destroy(); }, 200); a.pause(); } else r.write(d); }); } else a.pipe(r); }); u.on('error', () => r.destroy()); q.pipe(u); });
  await new Promise(r => proxy.listen(19001, '127.0.0.1', r)); const go = async (b, s) => { split = s; seen = []; const t = await tab(b, { ...PAGES.signin, origin: 'http://localhost:19001' }); await t.start('/'); const u = await t.usable(s === 'half' ? 4000 : 15000); await t.idle(300, 5000); const release = u ? await t.ev('window.__release||"a"') : 'nothing'; await t.close(); return `${release} [${seen.join('; ') || 'app.js not requested'}]`; };
  b = await launch(); console.log(`== ${variant}: rolling restart, page from A while the app files come from B`); console.log(' mixed visit ran', await go(b, 'b')); console.log(' next visit, all from A, ran', await go(b, null)); console.log(' one more, all from A, ran', await go(b, null)); await b.close();
  b = await launch(); console.log(`== ${variant}: cut halfway through app.js, then all from A`); console.log(' cut visit ran', await go(b, 'half')); console.log(' next visit ran', await go(b, null)); await b.close();
  b = await launch(); console.log(`== ${variant}: cut halfway through app.js from A, then a mixed visit, then all from A`); console.log(' cut visit ran', await go(b, 'half')); console.log(' mixed visit ran', await go(b, 'b')); console.log(' all from A ran', await go(b, null)); await b.close(); proxy.closeAllConnections(); proxy.close();
}
process.exit(0);

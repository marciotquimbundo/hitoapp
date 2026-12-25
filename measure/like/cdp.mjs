import { spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, existsSync } from 'node:fs';
import http from 'node:http';
import path from 'node:path';
const D = path.dirname(new URL(import.meta.url).pathname);
export const ORIGIN = 'http://localhost:18155';
export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
export const median = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor((s.length - 1) / 2)] : NaN; };
export const p95 = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.min(s.length - 1, Math.ceil(s.length * .95) - 1)] : NaN; };
const INSTRUMENT = `(() => {
  const w = window; w.__m = { commits: 0, rendered: 0, long: [], events: [], names: {} };
  try { new PerformanceObserver((l) => l.getEntries().forEach((e) => w.__m.long.push([Math.round(e.startTime), Math.round(e.duration)]))).observe({ type: 'longtask', buffered: true }); } catch {}
  try { new PerformanceObserver((l) => l.getEntries().forEach((e) => w.__m.events.push({ n: e.name, d: e.duration, id: e.interactionId, ps: e.processingEnd - e.processingStart, s: e.startTime }))).observe({ type: 'event', buffered: true, durationThreshold: 16 }); } catch {}
  let nextId = 1;
  const walk = (root) => {
    let n = 0, total = 0; const names = w.__m.countNames ? {} : null;
    const stack = [root];
    while (stack.length) {
      const f = stack.pop(); if (!f) continue; total++;
      const comp = f.tag === 0 || f.tag === 1 || f.tag === 11 || f.tag === 14 || f.tag === 15;
      const did = comp && (f.flags & 1) && (f.alternate === null || f.alternate.memoizedProps !== f.memoizedProps || f.alternate.memoizedState !== f.memoizedState || (f.flags & 1));
      if (did) { n++; if (names) { const t = f.type?.type ?? f.type?.render ?? f.type; const k = t?.displayName || t?.name || '?'; names[k] = (names[k] ?? 0) + 1; } }
      if (f.sibling) stack.push(f.sibling);
      if (f.child && (f.alternate === null || f.alternate.child !== f.child)) stack.push(f.child);
    }
    return { n, total, names };
  };
  w.__REACT_DEVTOOLS_GLOBAL_HOOK__ = { renderers: new Map(), supportsFiber: true, isDisabled: false, inject: () => nextId++, checkDCE() {}, onCommitFiberUnmount() {}, onPostCommitFiberRoot() {}, onScheduleFiberRoot() {},
    onCommitFiberRoot(id, root) { w.__m.commits++; if (w.__m.walk) { const r = walk(root.current); w.__m.rendered += r.n; if (r.names) for (const k in r.names) w.__m.names[k] = (w.__m.names[k] ?? 0) + r.names[k]; } } };
  const js = w.JSON.stringify; w.__json = { n: 0, ms: 0, chars: 0 };
  if (w.__countJson !== false) w.JSON.stringify = function (...a) { const t = performance.now(); const r = js.apply(this, a); w.__json.ms += performance.now() - t; w.__json.n++; w.__json.chars += r ? r.length : 0; return r; };
  const si = Storage.prototype.setItem; w.__ls = { n: 0, chars: 0, ms: 0 };
  Storage.prototype.setItem = function (k, v) { const t = performance.now(); si.call(this, k, v); w.__ls.ms += performance.now() - t; w.__ls.n++; w.__ls.chars += String(v).length; };
  w.__hist = { n: 0, ms: 0, bytes: 0 };
  for (const m of ['pushState', 'replaceState']) { const o = History.prototype[m]; History.prototype[m] = function (s, ...r) { const t = performance.now(); const v = o.call(this, s, ...r); w.__hist.ms += performance.now() - t; w.__hist.n++; const b = s && s.page instanceof ArrayBuffer ? s.page.byteLength : 0; w.__hist.bytes += b; return v; }; }
  if (w.crypto?.subtle) { const e = w.crypto.subtle.encrypt.bind(w.crypto.subtle); w.__enc = { n: 0, bytes: 0 }; w.crypto.subtle.encrypt = (a, k, d) => { w.__enc.n++; w.__enc.bytes += d.byteLength; return e(a, k, d); }; }
})();`;
export async function launch({ width = 1440, height = 900, mobile = false, cpu = 1, args = [] } = {}) {
  const dir = mkdtempSync(path.join(D, 'prof-'));
  const chrome = spawn(process.env.CHROME ?? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', ['--headless=new', '--autoplay-policy=no-user-gesture-required', '--no-sandbox', '--remote-debugging-port=0', `--user-data-dir=${dir}`, '--no-first-run', '--no-default-browser-check', '--disable-background-networking', '--disable-component-update', '--disable-sync', '--disable-extensions', '--mute-audio', '--autoplay-policy=no-user-gesture-required', '--enable-precise-memory-info', `--window-size=${width},${height}`, ...args, 'about:blank'], { stdio: 'ignore' });
  const pf = path.join(dir, 'DevToolsActivePort');
  for (let i = 0; i < 1200 && !(existsSync(pf) && readFileSync(pf, 'utf8').includes('\n')); i++) await sleep(50);
  await sleep(300);
  const port = readFileSync(pf, 'utf8').split('\n')[0];
  let list; for (let i = 0; !list?.some((t) => t.type === 'page') && i < 50; i++) { try { list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); } catch { await sleep(200); } }
  const ws = new WebSocket(list.find((t) => t.type === 'page').webSocketDebuggerUrl);
  await new Promise((r, j) => { ws.onopen = r; ws.onerror = j; });
  let id = 0; const wait = new Map(); const subs = new Map();
  ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id) { const p = wait.get(m.id); wait.delete(m.id); m.error ? p.j(new Error(m.error.message)) : p.r(m.result); } else (subs.get(m.method) ?? []).forEach((f) => f(m.params)); };
  const send = (method, params = {}) => new Promise((r, j) => { const i = ++id; wait.set(i, { r, j }); ws.send(JSON.stringify({ id: i, method, params })); });
  const on = (m, f) => { subs.set(m, [...(subs.get(m) ?? []), f]); };
  await send('Page.enable'); await send('Network.enable'); await send('Runtime.enable'); await send('Performance.enable', { timeDomain: process.env.DOMAIN_T ?? 'threadTicks' });
  await send('Network.setBypassServiceWorker', { bypass: true });
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: mobile ? 3 : 1, mobile });
  if (mobile) await send('Emulation.setTouchEmulationEnabled', { enabled: true });
  await send('Emulation.setCPUThrottlingRate', { rate: cpu });
  await send('Page.addScriptToEvaluateOnNewDocument', { source: INSTRUMENT });
  const reqs = []; on('Network.requestWillBeSent', (p) => reqs.push({ id: p.requestId, url: p.request.url, method: p.request.method, t: p.timestamp, type: p.type }));
  on('Network.loadingFinished', (p) => { const r = reqs.findLast((x) => x.id === p.requestId); if (r) { r.bytes = p.encodedDataLength; r.end = p.timestamp; } });
  const errors = []; on('Runtime.exceptionThrown', (p) => errors.push(p.exceptionDetails.exception?.description ?? p.exceptionDetails.text));
  const ev = async (expression, awaitPromise = true) => { const r = await send('Runtime.evaluate', { expression, awaitPromise, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description ?? r.exceptionDetails.text); return r.result.value; };
  const metrics = async () => Object.fromEntries((await send('Performance.getMetrics')).metrics.map((m) => [m.name, m.value]));
  const routes = []; let fetchOn = false;
  const route = async (match, handler) => { routes.push([match, handler]); if (!fetchOn) { fetchOn = true; on('Fetch.requestPaused', async (p) => { const r = routes.find(([m]) => m(p.request.url, p.request)); try { if (!r) return await send('Fetch.continueRequest', { requestId: p.requestId }); const a = await r[1](p.request); if (!a) return await send('Fetch.continueRequest', { requestId: p.requestId }); await send('Fetch.fulfillRequest', { requestId: p.requestId, responseCode: a.status ?? 200, responseHeaders: Object.entries({ 'content-type': 'application/json', ...a.headers }).map(([name, value]) => ({ name, value: String(value) })), body: Buffer.from(a.body ?? '').toString('base64') }); } catch (e) { if (!/Invalid InterceptionId|not found/i.test(String(e))) errors.push('route ' + e); } }); await send('Fetch.enable', { patterns: [{ urlPattern: ORIGIN + '/*' }] }); } };
  const until = async (expr, timeout = 120000, step = 30) => { const t = Date.now(); while (Date.now() - t < timeout) { if (await ev(expr).catch(() => false)) return Date.now() - t; await sleep(step); } throw new Error('timeout ' + expr); };
  // time from input to the paint after `done` first holds, measured inside the page
  const settle = () => ev('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>setTimeout(()=>r(performance.now()),0))))');
  const click = async (x, y) => { await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y }); await send('Input.dispatchMouseEvent', { type: 'mousePressed', x, y, button: 'left', clickCount: 1 }); await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x, y, button: 'left', clickCount: 1 }); };
  const box = (sel) => ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return null;const r=e.getBoundingClientRect();return{x:r.x+r.width/2,y:r.y+r.height/2,w:r.width,h:r.height}})()`);
  const goto = async (p) => { await send('Page.navigate', { url: /^(http|about)/.test(p) ? p : ORIGIN + p }); };
  const reset = () => ev('(()=>{const m=window.__m;m.commits=0;m.rendered=0;m.long=[];m.events=[];m.names={};window.__json={n:0,ms:0,chars:0};window.__ls={n:0,chars:0,ms:0};window.__hist={n:0,ms:0,bytes:0};if(window.__enc)window.__enc={n:0,bytes:0};return performance.now()})()');
  const read = () => ev('(()=>({now:performance.now(),commits:__m.commits,rendered:__m.rendered,names:__m.names,long:__m.long,events:__m.events,json:__json,ls:__ls,hist:__hist,enc:window.__enc,nodes:document.getElementsByTagName("*").length}))()');
  const close = async () => { try { ws.close(); } catch {} chrome.kill('SIGKILL'); await new Promise((r) => (chrome.exitCode !== null || chrome.signalCode ? r() : chrome.on('exit', r))); await sleep(200); rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); };
  return { send, on, ev, metrics, route, until, settle, click, box, goto, reset, read, close, reqs, errors };
}
export const diff = (a, b) => ({ task: Math.round((b.TaskDuration - a.TaskDuration) * 1000), script: Math.round((b.ScriptDuration - a.ScriptDuration) * 1000), layout: Math.round((b.LayoutDuration - a.LayoutDuration) * 1000), style: Math.round((b.RecalcStyleDuration - a.RecalcStyleDuration) * 1000), layouts: b.LayoutCount - a.LayoutCount, nodes: b.Nodes, heapMB: +(b.JSHeapUsedSize / 1e6).toFixed(1) });

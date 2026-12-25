import { sleep } from './cdp.mjs';
export const SHEET = '.np-like';
export async function openSheet(b) {
  await b.ev(`[...document.querySelectorAll('#main button, main button')].find((e) => /^Play/.test(e.textContent.trim()) && !e.disabled).click()`);
  await b.until(`!!document.querySelector('footer.player button[aria-label="Expand player"]:not([disabled])') && !!document.querySelector('footer.player .player-link')`, 60000, 50);
  await b.until(`[...document.querySelectorAll('audio')].some((a) => a.currentTime > 0.1)`, 60000, 50);
  await b.ev(`document.querySelectorAll('footer.player button[aria-label^="Pause"]')[0]?.click()`);
  await b.ev(`document.querySelector('footer.player button[aria-label="Expand player"]').click()`);
  await b.until(`(() => { const e = document.querySelector('${SHEET}'); return !!e && e.getBoundingClientRect().width > 0; })()`, 60000, 50);
  await sleep(1500);
}

import { chromium } from 'playwright';
const base = 'http://127.0.0.1:8100';
const pages = [['aakanksha-gagrani','first'],['charuni-verma','mid']];
const widths = [390, 320];
const b = await chromium.launch();
for (const w of widths) {
  const p = await b.newPage({ viewport: { width: w, height: 900 }, deviceScaleFactor: 2 });
  for (const [slug, tag] of pages) {
    await p.goto(`${base}/noida/2005/persons/${slug}/`, { waitUntil: 'load' });
    await p.waitForTimeout(250);
    const m = await p.evaluate(() => {
      const bar = document.querySelector('.person-actions');
      const kids = [...bar.children].flatMap(c => c.tagName === 'NAV' ? [...c.children] : [c]);
      const r = kids.map(k => { const b = k.getBoundingClientRect(); const cs = getComputedStyle(k); return { t: (k.textContent||k.getAttribute('aria-label')||'').trim().slice(0,14), x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height), rad: cs.borderTopLeftRadius, pad: cs.padding, deco: cs.textDecorationLine }; });
      const bb = bar.getBoundingClientRect();
      return { rowW: Math.round(bb.width), rowH: Math.round(bb.height), rowX: Math.round(bb.x), wrap: new Set(kids.map(k=>Math.round(k.getBoundingClientRect().y))).size > 1, scrollW: document.documentElement.scrollWidth, innerW: window.innerWidth, kids: r };
    });
    console.log(JSON.stringify({ w, slug, ...m }));
    const bar = await p.$('.person-actions');
    const bb = await bar.boundingBox();
    await p.screenshot({ path: `/downloads/bar-${w}-${tag}.png`, clip: { x: 0, y: Math.max(0, bb.y - 74), width: w, height: bb.height + 96 } });
  }
  await p.close();
}
await b.close();

import { chromium } from 'playwright';
const b = await chromium.launch();
const cases = [[390,'charuni-verma','mid'],[390,'aakanksha-gagrani','first'],[320,'charuni-verma','mid'],[320,'aakanksha-gagrani','first'],[900,'charuni-verma','wide']];
for (const [w, slug, tag] of cases) {
  const p = await b.newPage({ viewport: { width: w, height: 900 }, deviceScaleFactor: 2 });
  await p.goto(`http://127.0.0.1:8100/noida/2005/persons/${slug}/`, { waitUntil: 'load' });
  await p.waitForTimeout(250);
  const m = await p.evaluate(() => {
    const bar = document.querySelector('.person-actions');
    const kids = [...bar.children].flatMap(c => c.tagName === 'NAV' ? [...c.children] : [c]);
    const bb = bar.getBoundingClientRect();
    return { rowW: Math.round(bb.width), rowH: Math.round(bb.height), wrap: new Set(kids.map(k=>Math.round(k.getBoundingClientRect().y))).size>1,
      kids: kids.map(k => { const r = k.getBoundingClientRect(); const cs = getComputedStyle(k); return { label: (k.getAttribute('aria-label')||k.textContent||'').trim().slice(0,20), x: Math.round(r.x), w: Math.round(r.width), h: Math.round(r.height), rad: cs.borderTopLeftRadius, gap: Math.round(r.x) }; }) };
  });
  console.log(JSON.stringify({ w, slug, ...m }));
  const bar = await p.$('.person-actions'); const bb = await bar.boundingBox();
  await p.screenshot({ path: `/downloads/bar-${w}-${tag}.png`, clip: { x: 0, y: Math.max(0, bb.y - 88), width: w, height: bb.height + 110 } });
  await p.close();
}
await b.close();

import { chromium } from 'playwright';
const b = await chromium.launch();
for (const w of [430, 414, 390, 375, 360, 320]) {
  const p = await b.newPage({ viewport: { width: w, height: 900 } });
  await p.goto('http://127.0.0.1:8100/noida/2005/persons/charuni-verma/', { waitUntil: 'load' });
  await p.addStyleTag({ content: '.person-actions .share { width: auto !important; padding: 0 0.6rem !important; } .person-actions .share > span { position: static !important; width: auto !important; height: auto !important; clip: auto !important; clip-path: none !important; overflow: visible !important; margin: 0 !important; }' });
  await p.waitForTimeout(200);
  const m = await p.evaluate(() => {
    const bar = document.querySelector('.person-actions');
    const kids = [...bar.children].flatMap(c => c.tagName === 'NAV' ? [...c.children] : [c]);
    const ws = kids.map(k => Math.round(k.getBoundingClientRect().width));
    const need = ws.reduce((a,b)=>a+b,0) + 6*(kids.length-1);
    return { avail: Math.round(bar.getBoundingClientRect().width), need, ws, wrap: new Set(kids.map(k=>Math.round(k.getBoundingClientRect().y))).size>1 };
  });
  console.log(JSON.stringify({ w, ...m }));
  await p.close();
}
await b.close();

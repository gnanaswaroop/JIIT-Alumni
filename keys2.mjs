import { chromium } from 'playwright';
const B='http://127.0.0.1:8100';
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 390, height: 900 } });
const out = {};
// A: arrived by direct navigation (no referrer) -> left follows the built prev link
await p.goto(`${B}/noida/2005/persons/charuni-verma/`, { waitUntil: 'load' });
await p.keyboard.press('ArrowLeft'); await p.waitForTimeout(900);
out.noReferrer = p.url().replace(B,'');
// B: arrived by clicking Next on a profile -> left goes back through history
await p.goto(`${B}/noida/2005/persons/charuni-verma/`, { waitUntil: 'load' });
const nextHref = await p.getAttribute('a[data-nav-next]','href');
await p.click('a[data-nav-next]'); await p.waitForTimeout(900);
out.afterClickNext = p.url().replace(B,'');
await p.keyboard.press('ArrowLeft'); await p.waitForTimeout(900);
out.leftFromProfile = p.url().replace(B,'');
// C: right arrow moves forward
await p.keyboard.press('ArrowRight'); await p.waitForTimeout(900);
out.right = p.url().replace(B,'');
console.log(JSON.stringify({ ...out, nextHref }, null, 1));
await b.close();

import { chromium } from 'playwright';
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 390, height: 800 } });
await p.goto('http://127.0.0.1:8099/noida/2005/', { waitUntil: 'load' });
await p.selectOption('#branch-filter', 'Electronics and Electrical');
await p.waitForTimeout(400);
const t = await p.evaluate(() => {
  const el = document.getElementById('list-total') || document.getElementById('review-count');
  return { text: el && el.textContent.trim(), visible: document.querySelectorAll('li.list-row:not([hidden])').length, all: document.querySelectorAll('li.list-row').length };
});
console.log(JSON.stringify(t));
await b.close();

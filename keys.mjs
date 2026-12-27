import { chromium } from 'playwright';
const B='http://127.0.0.1:8100';
const b = await chromium.launch();
const out = {};

// 1. stylesheet restored
{
  const p = await b.newPage({ viewport: { width: 390, height: 900 } });
  await p.goto(`${B}/noida/2005/persons/charuni-verma/`, { waitUntil: 'load' });
  out.css = await p.evaluate(() => {
    let shareRule = null, dropped = 0;
    for (const sh of document.styleSheets) {
      let rules; try { rules = sh.cssRules; } catch (e) { continue; }
      for (const r of rules) { if (r.selectorText === '.share') shareRule = r.style.cssText.slice(0, 60); }
    }
    const btn = document.querySelector('.person-actions .share');
    const cs = getComputedStyle(btn);
    const kids = [...document.querySelector('.person-actions').children].flatMap(c => c.tagName==='NAV'?[...c.children]:[c]);
    return { shareRule, height: cs.height, radius: cs.borderTopLeftRadius, border: cs.borderTopWidth + ' ' + cs.borderTopColor, barKids: kids.length, deco: getComputedStyle(document.querySelector('.person-actions a.share')).textDecorationLine };
  });
  await p.close();
}

// 2. arrow keys on a person page
{
  const p = await b.newPage({ viewport: { width: 390, height: 900 } });
  await p.goto(`${B}/noida/2005/`, { waitUntil: 'load' });
  await p.goto(`${B}/noida/2005/persons/charuni-verma/`, { waitUntil: 'load' });
  const prevHref = await p.getAttribute('a[data-nav-prev]', 'href');
  await p.keyboard.press('ArrowLeft');
  await p.waitForTimeout(700);
  out.leftFromList = { went: p.url().replace(B,''), expected: prevHref };
  // now the referrer is a persons page: left should go back through history
  await p.keyboard.press('ArrowLeft');
  await p.waitForTimeout(700);
  out.leftFromProfile = { went: p.url().replace(B,''), expectedBack: '/noida/2005/persons/charuni-verma/' };
  await p.keyboard.press('ArrowRight');
  await p.waitForTimeout(700);
  out.right = { went: p.url().replace(B,'') };
  await p.close();
}

// 3. card open on the list page: arrows must not leave the list
{
  const p = await b.newPage({ viewport: { width: 390, height: 900 } });
  await p.goto(`${B}/noida/2005/`, { waitUntil: 'load' });
  const link = await p.$('#list a.person-link, #list a[href*="/persons/"]');
  if (link) { await link.click(); await p.waitForTimeout(1200); }
  const before = p.url();
  const openBefore = await p.evaluate(() => document.documentElement.classList.contains('card-open'));
  await p.keyboard.press('ArrowRight');
  await p.waitForTimeout(900);
  out.card = { openBefore, urlSame: p.url() === before, stillOpen: await p.evaluate(() => document.documentElement.classList.contains('card-open')), url: p.url().replace(B,'') };
  await p.close();
}
console.log(JSON.stringify(out, null, 1));
await b.close();

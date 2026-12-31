// What the page head asks the browser for, in each theme case.
//
// A batch page preloads the map's land from an inline script that picks the file the saved
// theme needs, with a noscript block naming both files for a visitor with scripts off. These
// run in a real browser because the question is what gets fetched, not what the HTML says:
// exactly one land file in every case, and the one the page draws.
//
// Two media-scoped links in the head were tried and measured fetching two files when the
// saved theme disagreed with the device, so the script-driven form is the one kept.
const { test, expect } = require('@playwright/test');

const LAND = /\/map\/land-(light|dark)\.([0-9a-f]+)\.svg/;

const CASES = [
  { name: 'device light, saved dark', scheme: 'light', saved: 'dark', draws: 'dark' },
  { name: 'device dark, saved light', scheme: 'dark', saved: 'light', draws: 'light' },
  { name: 'device light, saved light', scheme: 'light', saved: 'light', draws: 'light' },
  { name: 'device dark, saved dark', scheme: 'dark', saved: 'dark', draws: 'dark' },
  { name: 'device light, no saved theme', scheme: 'light', saved: null, draws: 'light' },
  { name: 'device dark, no saved theme', scheme: 'dark', saved: null, draws: 'dark' },
  { name: 'device light, scripts off', scheme: 'light', saved: null, draws: 'light', js: false },
  { name: 'device dark, scripts off', scheme: 'dark', saved: null, draws: 'dark', js: false },
];

for (const c of CASES) {
  test(`land preloads: ${c.name}`, async ({ browser }) => {
    const ctx = await browser.newContext({
      colorScheme: c.scheme,
      viewport: { width: 390, height: 844 },
      hasTouch: true,
      isMobile: true,
      javaScriptEnabled: c.js !== false,
    });
    if (c.saved) {
      await ctx.addInitScript((theme) => {
        try { localStorage.setItem('jiit-theme', theme); } catch (e) { /* storage off */ }
      }, c.saved);
    }
    const page = await ctx.newPage();
    const fetched = [];
    page.on('requestfinished', (r) => {
      const m = LAND.exec(r.url());
      if (m) fetched.push(m[1]);
    });
    await page.goto('/noida/2005/', { waitUntil: 'load' });
    await page.waitForTimeout(800);

    const drawn = await page.evaluate(() => {
      const map = document.querySelector('.map');
      const bg = map ? getComputedStyle(map).backgroundImage : '';
      return bg.replace(/^url\(["']?/, '').replace(/["']?\)$/, '');
    });

    expect(drawn, 'the page draws the land file of its colour scheme').toMatch(
      new RegExp(`land-${c.draws}\\.[0-9a-f]+\\.svg$`),
    );
    expect(fetched, 'exactly one land file is fetched').toEqual([c.draws]);
    await ctx.close();
  });
}

// What the page head asks the browser for, in each theme case.
//
// A batch page preloads the map's land: one link for the device's light colour scheme and
// one for its dark scheme, each scoped by media, and a script that keeps the one the saved
// theme needs. These run in a real browser because the question is what gets fetched, not
// what the HTML says.
//
// When the saved theme agrees with the device, or there is no saved theme, exactly one land
// file is fetched. When the two disagree the device's file has already started by the time
// the script removes its link, so two are fetched and the page draws the saved theme's one.
// The tests below pin that: the file the page draws is always fetched, and one file is
// fetched whenever the saved and device themes agree.
const { test, expect } = require('@playwright/test');

const LAND = /\/map\/land-(light|dark)\.([0-9a-f]+)\.svg/;

const CASES = [
  { name: 'device light, saved dark', scheme: 'light', saved: 'dark', oneFile: false },
  { name: 'device dark, saved light', scheme: 'dark', saved: 'light', oneFile: false },
  { name: 'device light, saved light', scheme: 'light', saved: 'light', oneFile: true },
  { name: 'device dark, saved dark', scheme: 'dark', saved: 'dark', oneFile: true },
  { name: 'device light, no saved theme', scheme: 'light', saved: null, oneFile: true },
  { name: 'device dark, no saved theme', scheme: 'dark', saved: null, oneFile: true },
];

for (const c of CASES) {
  test(`land preloads: ${c.name}`, async ({ browser }) => {
    const ctx = await browser.newContext({
      colorScheme: c.scheme,
      viewport: { width: 390, height: 844 },
      hasTouch: true,
      isMobile: true,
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

    // the colour scheme the page settled on, and the land file it actually draws
    const theme = c.saved || c.scheme;
    const drawn = await page.evaluate(() => {
      const map = document.querySelector('.map');
      const bg = map ? getComputedStyle(map).backgroundImage : '';
      return bg.replace(/^url\(["']?/, '').replace(/["']?\)$/, '');
    });

    expect(drawn, 'the page draws the land file of its colour scheme').toMatch(
      new RegExp(`land-${theme}\\.[0-9a-f]+\\.svg$`),
    );
    expect(fetched, 'the file the page draws was fetched').toContain(theme);
    if (c.oneFile) {
      expect(fetched, 'one land file is fetched when the saved and device themes agree')
        .toHaveLength(1);
    } else {
      // the device's file starts before the script can drop its link; at most one extra
      expect(fetched.length, 'no more than one file beyond the one drawn').toBeLessThanOrEqual(2);
    }
    await ctx.close();
  });
}

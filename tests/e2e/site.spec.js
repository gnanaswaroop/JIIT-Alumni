const { test, expect } = require('@playwright/test');

// Records what went wrong on the page: uncaught script errors and any resource
// that failed to load. A missing favicon is ignored, since browsers ask for one
// on every page.
function trackProblems(page) {
  const problems = [];
  page.on('pageerror', (err) => problems.push(`script error: ${err.message}`));
  page.on('response', (res) => {
    if (res.status() >= 400 && !res.url().endsWith('/favicon.ico')) {
      problems.push(`${res.status()} ${res.url()}`);
    }
  });
  return problems;
}

test('the home page loads and links to the 2005 batch', async ({ page }) => {
  const problems = trackProblems(page);
  const response = await page.goto('/');
  expect(response.status()).toBe(200);
  await expect(page).toHaveTitle(/JIIT/);
  await expect(page.locator('a[href$="/noida/2005/"]').first()).toBeVisible();
  expect(problems).toEqual([]);
});

test('the 2005 batch lists its people', async ({ page }) => {
  const problems = trackProblems(page);
  await page.goto('/noida/2005/');
  const rows = page.locator('.row');
  await expect(rows.first()).toBeVisible();
  expect(await rows.count()).toBeGreaterThan(150);
  expect(problems).toEqual([]);
});

test('a person page shows the name and career', async ({ page }) => {
  const problems = trackProblems(page);
  await page.goto('/noida/2005/');
  const href = await page.locator('.row-more').first().getAttribute('href');
  await page.goto(href);
  await expect(page.locator('h1')).not.toBeEmpty();
  await expect(page.locator('.career, .career-empty').first()).toBeVisible();
  expect(problems).toEqual([]);
});

test('the map shows pins for alumni', async ({ page }) => {
  const problems = trackProblems(page);
  await page.goto('/noida/2005/');
  await expect(page.locator('.map-block')).toBeVisible();
  expect(await page.locator('.pins circle').count()).toBeGreaterThan(50);
  expect(problems).toEqual([]);
});

test('dark mode follows the device setting', async ({ page }) => {
  await page.goto('/noida/2005/');
  await page.emulateMedia({ colorScheme: 'light' });
  const light = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  await page.emulateMedia({ colorScheme: 'dark' });
  const dark = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
  expect(dark).not.toBe(light);
});

test('the batch and a person page fit a phone without sideways scrolling', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/noida/2005/');
  const sideways = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(await sideways()).toBeLessThanOrEqual(1);
  const href = await page.locator('.row-more').first().getAttribute('href');
  await page.goto(href);
  expect(await sideways()).toBeLessThanOrEqual(1);
});

test('a profile opened from the full screen map can be used and closed', async ({ page }) => {
  const problems = trackProblems(page);
  await page.goto('/noida/2005/');
  await page.locator('[data-map-full]').click();
  await page.locator('.map-pin').first().waitFor();
  const link = page.locator('.map-card a[href*="persons/"]').first();
  const pins = page.locator('.map-pin');
  for (let i = 0; i < (await pins.count()) && !(await link.isVisible()); i++) {
    await pins.nth(i).click({ force: true });
  }
  await link.click();
  const card = page.locator('#person-card');
  await expect(card.locator('.person')).toBeVisible();
  // The card draws the same header as the page, so it carries no eyebrow line either.
  await expect(card.locator('.person-head .kicker')).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(card).toBeHidden();
  await expect(link).toBeFocused();
  await link.click();
  await card.locator('[data-card-close]').click({ timeout: 3000 });
  await expect(card).toBeHidden();
  expect(problems).toEqual([]);
});

// The close button sat in the bar as a circle, filled and ringed, because opening the card
// put focus on it. Beside the share and edit buttons, which are rounded squares, it read as
// pressed. It now keeps their shape and their resting fill, and the card takes the focus.
test('the close button matches the bar controls and takes no focus when the card opens', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/noida/2005/');
  await page.locator('#list .person-link').first().click();
  const card = page.locator('#person-card');
  await expect(card.locator('.person')).toBeVisible();
  const close = card.locator('[data-card-close]');
  await expect(card.locator('.person-card-panel')).toBeFocused();
  await expect(close).not.toBeFocused();
  const share = card.locator('.person-bar .share').first();
  await expect(close).toHaveCSS('border-top-left-radius', '8px');
  const backgrounds = await Promise.all([
    close.evaluate((el) => getComputedStyle(el).backgroundColor),
    share.evaluate((el) => getComputedStyle(el).backgroundColor),
  ]);
  expect(backgrounds[0]).toBe(backgrounds[1]);
  // A keyboard reader still gets a ring on the X.
  for (let i = 0; i < 8 && !(await close.evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press('Tab');
  }
  await expect(close).toBeFocused();
  const outline = await close.evaluate((el) => {
    const cs = getComputedStyle(el);
    return cs.outlineStyle + ' ' + cs.outlineWidth;
  });
  expect(outline).toBe('solid 2px');
});

test('control transitions respect reduced motion', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'no-preference' });
  await page.goto('/noida/2005/');
  const menu = page.locator('.menu-toggle');
  await expect(menu).toHaveCSS('transition-duration', '0.12s, 0.12s, 0.12s');
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await expect(menu).toHaveCSS('transition-duration', '0s');
});

test('the narrow profile card has a 44px close button', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 810 });
  await page.goto('/noida/2005/');
  await page.locator('#list .person-link').first().click();
  const close = page.locator('#person-card [data-card-close]');
  await expect(close).toHaveCSS('width', '44px');
  await expect(close).toHaveCSS('height', '44px');
  await close.click();
  await expect(page.locator('#person-card')).toBeHidden();
});

test('the profile header keeps the identity together and changes photo size at 640px', async ({ page }) => {
  await page.setViewportSize({ width: 640, height: 800 });
  await page.goto('/noida/2005/persons/aakanksha-gagrani/');
  const head = page.locator('.person-head');
  const photo = head.locator('.identity-row .person-photo');
  await expect(head.locator('.identity-row h1')).toBeVisible();
  await expect(head.locator(':scope > .meta-block .branch')).toBeVisible();
  await expect(photo).toHaveCSS('width', '48px');
  await page.setViewportSize({ width: 641, height: 800 });
  await expect(photo).toHaveCSS('width', '76px');
});

// The controls that act on a profile used to sit inside the card, after the identity
// block, so a long career list pushed them down and a reader had to scroll back up to
// reach them. They now live in one bar above the identity block that pins to the top.
test('the profile navigation holds one place on a long profile and a short one', async ({ page }) => {
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 820 });
    const tops = [];
    for (const slug of ['anurag-banerjee', 'gourav-agarwal']) {
      await page.goto(`/noida/2005/persons/${slug}/`);
      const bar = page.locator('.person-bar');
      await expect(bar).toBeVisible();
      // Back, Edit and the two steps between profiles are in the bar.
      await expect(bar.locator('[data-card-close]')).toBeVisible();
      await expect(bar.locator('.editprofile')).toBeVisible();
      await expect(bar.locator('[data-nav-prev], [data-nav-prev-disabled]')).toHaveCount(1);
      await expect(bar.locator('[data-nav-next], [data-nav-next-disabled]')).toHaveCount(1);
      // LinkedIn and Share act on the person, so they sit with Edit profile in the bar.
      await expect(bar.locator('[data-share]')).toBeVisible();
      await expect(bar.locator('.linkedin')).toBeVisible();
      // The bar sits above the identity block and does not cover it.
      const barBox = await bar.boundingBox();
      const headBox = await page.locator('.person-head').boundingBox();
      expect(barBox.y + barBox.height).toBeLessThanOrEqual(headBox.y + 1);
      // It is opaque, so a career entry cannot show through it once it pins.
      const alpha = await bar.evaluate((el) => {
        const bg = getComputedStyle(el).backgroundColor;
        const m = bg.match(/rgba?\(([^)]+)\)/);
        return m ? (m[1].split(',')[3] === undefined ? 1 : Number(m[1].split(',')[3])) : 0;
      });
      expect(alpha).toBe(1);
      tops.push(Math.round(barBox.y));
      // It stays where it is while the career list scrolls under it.
      await page.evaluate(() => window.scrollTo(0, 900));
      await expect.poll(async () => Math.round((await bar.boundingBox()).y)).toBe(0);
      await expect(bar.locator('[data-nav-next], [data-nav-next-disabled]')).toBeInViewport();
      await page.evaluate(() => window.scrollTo(0, 0));
    }
    // The same y on a thirteen-stop profile and a short one, so the reader can click the
    // same place twice.
    expect(Math.abs(tops[0] - tops[1])).toBeLessThanOrEqual(1);
  }
});

test('the profile card keeps the navigation in reach while its list scrolls', async ({ page }) => {
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 700 });
    await page.goto('/noida/2005/');
    await page.locator('#list .person-link').first().click();
    const card = page.locator('#person-card');
    await expect(card).toBeVisible();
    const bar = card.locator('.person-bar');
    await expect(bar.locator('.editprofile')).toBeVisible();
    await card.evaluate((el) => { el.scrollTop = 600; });
    // The bar pins to the top of the card, with nothing of the profile showing above it.
    await expect.poll(async () => Math.round((await bar.boundingBox()).y)).toBe(0);
    await expect(bar.locator('.editprofile')).toBeInViewport();
    await expect(card.locator('[data-card-close]')).toBeInViewport();
    await page.keyboard.press('Escape');
  }
});

// The bar names the person once their identity block has scrolled away, so a reader deep
// in a long career list knows whose list it is without scrolling back up.
test('the bar names the person once the identity block has scrolled away', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 700 });
  await page.goto('/noida/2005/persons/anurag-banerjee/');
  const bar = page.locator('.person-bar');
  const name = bar.locator('.person-bar-name');
  await expect(name).toBeHidden();
  const restHeight = await bar.evaluate((el) => Math.round(el.getBoundingClientRect().height));
  // The name line leaving the screen is enough: the bar is not empty through the first
  // screenful of scrolling while the rest of the identity block is still in view.
  await page.evaluate(() => window.scrollTo(0, 320));
  await expect(name).toBeVisible();
  await page.evaluate(() => window.scrollTo(0, 0));
  await expect(name).toBeHidden();
  await page.evaluate(() => window.scrollTo(0, 700));
  await expect(name).toBeVisible();
  await expect(name).toHaveText('Anurag Banerjee');
  // The line is drawn under the bar, so the bar keeps its height and nothing jumps
  // under the reader while the list scrolls.
  expect(await bar.evaluate((el) => Math.round(el.getBoundingClientRect().height))).toBe(restHeight);
  await expect.poll(async () => Math.round((await bar.boundingBox()).y)).toBe(0);
  // A long name is cut with an ellipsis rather than wrapped or shrunk.
  await expect(name).toHaveCSS('text-overflow', 'ellipsis');
  await expect(name).toHaveCSS('white-space', 'nowrap');
  // Coming back to the top puts it away again.
  await page.evaluate(() => window.scrollTo(0, 0));
  await expect(name).toBeHidden();
});

// The home map used to disappear on a phone, taking the one thing that shows the batch is
// spread across the world. It is back as a strip the width of the screen, with the coverage
// number as its caption.
test('the home map stays on a phone as a strip with its caption under it', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  const atlas = page.locator('.hero figure.atlas');
  await expect(atlas).toBeVisible();
  const box = await atlas.boundingBox();
  expect(box.height).toBeGreaterThan(120);
  expect(box.height).toBeLessThan(240);
  // It is on the first screen, not below the campus tiles.
  expect(box.y + box.height).toBeLessThan(844);
  const note = page.locator('.atlas-note');
  await expect(note).toBeVisible();
  const noteBox = await note.boundingBox();
  expect(noteBox.y - (box.y + box.height)).toBeLessThan(40);
  // The pins are drawn large enough to see at this width, though they are not controls.
  const pin = await page.locator('.atlas .map .pin').first().boundingBox();
  expect(pin.width).toBeGreaterThan(3);
  // Turned sideways the strip is capped and centred rather than running the full width.
  await page.setViewportSize({ width: 844, height: 390 });
  const side = await atlas.boundingBox();
  expect(side.width).toBeLessThanOrEqual(340);
  expect(side.y + side.height).toBeLessThan(390);
  // A wide screen keeps the full block, and the strip's caption stays out of the way.
  await page.setViewportSize({ width: 1280, height: 900 });
  const wide = await atlas.boundingBox();
  expect(wide.height).toBeGreaterThan(300);
  await expect(page.locator('.atlas-note')).toBeHidden();
});

// The branch is shown as its code, the way the batch names it, and the full name stays
// reachable in the title so nothing is lost for a screen reader or a hover.
test('the identity block shows the branch as its code', async ({ page }) => {
  const people = [
    ['aarti-panwar', 'ECE', 'Electronics and Communication'],
    ['aakanksha-gagrani', 'CSE', 'Computer Science'],
    ['abhishek-asthana', 'IT', 'Information Technology'],
  ];
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    for (const [slug, code, full] of people) {
      await page.goto(`/noida/2005/persons/${slug}/`);
      const abbr = page.locator('.branch-value abbr');
      await expect(abbr).toHaveText(code);
      await expect(abbr).toHaveAttribute('title', full);
    }
  }
});

// The stamp is short enough to sit on one line, and the month is still spelled out for a
// screen reader, which would otherwise get a clipped word.
test('the updated stamp abbreviates the month and spells it out for a screen reader', async ({ page }) => {
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/noida/2005/persons/bhavana-tripathi/');
    const stamp = page.locator('p.updated');
    await expect(stamp.locator('time > span[aria-hidden="true"]')).toHaveText(/^\d{1,2} [A-Z][a-z]{2} \d{4}, \d{1,2}:\d{2} [AP]M$/);
    await expect(stamp.locator('time > .visually-hidden')).toHaveText(/^\d{1,2} [A-Z][a-z]{2,8} \d{4}, \d{1,2}:\d{2} [AP]M$/);
    await expect(stamp).toContainText('updated');
  }
});

// The identity block on a phone was tall enough that the career started 62 per cent down
// the screen. It is tightened now, and the first career stop has to land on the first screen.
test('the phone identity block leaves the career on the first screen', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/noida/2005/persons/anurag-banerjee/');
  const career = await page.locator('.career-block').boundingBox();
  expect(career.y).toBeLessThan(500);
  const first = await page.locator('.career-stop').first().boundingBox();
  expect(first.y + first.height).toBeLessThan(844);
  // Nothing was dropped from the block to get there apart from the eyebrow line, which
  // repeated the campus and batch the crumb trail above the block already shows.
  await expect(page.locator('.person-head .kicker')).toHaveCount(0);
  await expect(page.locator('nav.crumbs')).toContainText('JIIT Noida');
  await expect(page.locator('.identity-row h1')).toBeVisible();
  await expect(page.locator('.meta-block .branch')).toBeVisible();
  await expect(page.locator('.person-head .detail').first()).toBeVisible();
  await expect(page.locator('.person-head .status')).toBeVisible();
});

// Crumbs, the footer link and the skip link are inline text, so their tap targets were only
// as tall as a line. Each is at least 24px now.
test('the crumbs, the footer link and the skip link are 24px tall', async ({ page }) => {
  for (const width of [1280, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/noida/2005/persons/anurag-banerjee/');
    for (const link of await page.locator('.crumbs a').all()) {
      const box = await link.boundingBox();
      expect(box.height).toBeGreaterThanOrEqual(24);
    }
    const foot = await page.locator('.foot-link').boundingBox();
    expect(foot.height).toBeGreaterThanOrEqual(24);
    await page.keyboard.press('Tab');
    const skip = await page.evaluate(() => {
      const el = document.activeElement;
      const b = el.getBoundingClientRect();
      return { h: Math.round(b.height), text: el.textContent.trim() };
    });
    expect(skip.text).toMatch(/skip/i);
    expect(skip.h).toBeGreaterThanOrEqual(24);
  }
});

// The Verified chip carried the same muted grey as the date beside it. It carries the
// accent now, in both themes, so the status reads apart from the timestamp. Contrast was
// measured in the pull request: 10.18 to 1 in light and 9.12 to 1 in dark.
test('the verified chip carries the accent in both themes', async ({ page }) => {
  await page.goto('/noida/2005/persons/anurag-banerjee/');
  const chip = page.locator('.person-head .status');
  await expect(chip).toHaveText(/Verified/);
  const read = async () => page.evaluate(() => {
    const el = document.querySelector('.person-head .status');
    const date = document.querySelector('.person-head .detail.updated');
    const accent = getComputedStyle(document.documentElement).getPropertyValue('--accent').trim();
    const probe = document.createElement('span');
    probe.style.color = accent;
    document.body.appendChild(probe);
    const accentRgb = getComputedStyle(probe).color;
    probe.remove();
    return {
      chip: getComputedStyle(el).color,
      accentRgb,
      weight: getComputedStyle(el).fontWeight,
      dateColor: getComputedStyle(date).color,
    };
  });
  const light = await read();
  expect(light.chip).toBe(light.accentRgb);
  expect(light.chip).not.toBe(light.dateColor);
  expect(Number(light.weight)).toBeGreaterThanOrEqual(600);
  await page.emulateMedia({ colorScheme: 'dark' });
  const dark = await read();
  expect(dark.chip).toBe(dark.accentRgb);
  expect(dark.chip).not.toBe(light.chip);
});

// A browser behind India, so a date taken from the visitor's clock would fail.
test.describe('events', () => {
  test.use({ timezoneId: 'America/Los_Angeles' });

  test('the Events menu link opens the list, and each event carries its date', async ({ page }) => {
    await page.clock.setFixedTime(new Date('2026-12-31T20:00:00Z'));
    await page.goto('/');
    await page.locator('.menu-toggle').click();
    await page.getByRole('link', { name: 'Events', exact: true }).click();
    await expect(page.getByRole('heading', { name: 'Alumni events' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Upcoming events' })).toBeVisible();
    await expect(page.getByRole('heading', { name: 'Past events' })).toBeVisible();
    // The list is the page: no month grid, and the date sits in the row itself.
    await expect(page.locator('.events-calendar')).toHaveCount(0);
    const past = page.locator('[data-events-list="past"] li').first();
    await expect(past).toBeVisible();
    await expect(past.locator('.events-date')).toHaveText(/\d{1,2} [A-Z][a-z]+ \d{4}/);
  });

  // Nobody touches the tab here: only the midnight timer can move the event.
  test('a page left open in the foreground catches up when midnight passes', async ({ page }) => {
    await page.clock.install({ time: new Date('2026-12-19T18:28:00Z') }); // 23:58 in India, on the event's day
    await page.goto('/events');
    const upcoming = page.locator('[data-events-list="upcoming"]');
    const past = page.locator('[data-events-list="past"]');
    await expect(upcoming.locator('li')).toHaveCount(1);
    await expect(past).toBeHidden();

    await page.clock.fastForward('03:00'); // 00:01 on 20 December in India

    await expect(past.locator('li')).toHaveCount(1);
    await expect(upcoming).toBeHidden();
    await expect(page.locator('[data-events-list="all"]')).toBeHidden();
  });

  test('a tab that comes back after midnight catches up too', async ({ page }) => {
    await page.clock.install({ time: new Date('2026-12-19T18:28:00Z') });
    await page.goto('/events');
    const upcoming = page.locator('[data-events-list="upcoming"]');
    const past = page.locator('[data-events-list="past"]');
    await expect(upcoming.locator('li')).toHaveCount(1);

    // A background tab has its timers slowed, so the clock moves without them firing.
    await page.clock.setSystemTime(new Date('2026-12-20T04:00:00Z'));
    await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));

    await expect(past.locator('li')).toHaveCount(1);
    await expect(upcoming).toBeHidden();
  });
});

// A dot separator that lands at the start or the end of a line reads as a bullet
// or a full stop. This walks every character of every paragraph carrying one and
// reports the lines where it is stranded.
async function strandedDots(page) {
  return page.evaluate(() => {
    const found = [];
    document.querySelectorAll('p').forEach((el) => {
      if (!el.textContent.includes('\u00b7')) return;
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      const chars = [];
      let node;
      while ((node = walker.nextNode())) {
        for (let i = 0; i < node.nodeValue.length; i++) {
          const range = document.createRange();
          range.setStart(node, i);
          range.setEnd(node, i + 1);
          const rect = range.getClientRects()[0];
          if (rect) chars.push({ ch: node.nodeValue[i], top: Math.round(rect.top) });
        }
      }
      const lines = [];
      chars.forEach((c) => {
        const line = lines.find((l) => Math.abs(l.top - c.top) <= 2);
        if (line) line.chars.push(c);
        else lines.push({ top: c.top, chars: [c] });
      });
      lines.forEach((line) => {
        const visible = line.chars.filter((c) => c.ch.trim());
        if (!visible.length) return;
        if (visible[0].ch === '\u00b7' || visible[visible.length - 1].ch === '\u00b7') {
          found.push(el.textContent.trim().slice(0, 60));
        }
      });
    });
    return found;
  });
}

test('the role and the company never share a line through a dot on a phone', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto('/noida/2005/');
  expect(await strandedDots(page), 'the batch page').toEqual([]);
  await page.goto('/noida/');
  expect(await strandedDots(page), 'the campus page').toEqual([]);
  const href = await page.goto('/noida/2005/').then(() => page.locator('.row-more').first().getAttribute('href'));
  await page.goto(href);
  const header = await page.locator('.person-head .detail').evaluateAll((els) =>
    els.slice(0, 2).map((el) => el.textContent.trim()));
  expect(header.join(' ')).not.toContain('\u00b7');
  expect(await strandedDots(page), 'the profile header').toEqual([]);
});

test('an inline pin click filters the directory and opens no card', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto('/noida/2005/');
  const pin = page.locator('circle.pin').first();
  await pin.scrollIntoViewIfNeeded();
  await pin.click({ force: true });
  // Inline the click narrows the list and leaves the map card alone; the card
  // belongs to the full screen map, where there is no list behind it.
  await expect(page.locator('.map-card')).toBeHidden();
  const chip = (await page.locator('#place-chip-label').textContent()).trim();
  const people = chip.match(/(\d+) (?:person|people)$/);
  expect(people, chip).not.toBeNull();
  const shown = (await page.locator('#shown').textContent()).trim();
  expect(shown).not.toBe('227');
  expect(Number(shown.split(' of ')[0]), shown).toBe(Number(people[1]));
});

test('the map card gives the role and the company a line each', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 800 });
  await page.goto('/noida/2005/');
  await page.locator('[data-map-full]').click();
  const pin = page.locator('.map-pin').first();
  await pin.waitFor();
  await pin.click({ force: true });
  await page.locator('.map-card:not([hidden])').waitFor();
  const lines = await page.locator('.map-card:not([hidden]) .map-card-row').first().evaluate((row) =>
    Array.from(row.querySelectorAll('.map-card-line'), (line) => line.textContent.trim()));
  expect(lines.join(' ')).not.toContain('\u00b7');
  expect(await strandedDots(page), 'the map card').toEqual([]);
});

// The directory's edit panel and the correction mail. Both were reported from a
// window around 800px wide on a machine with no mail app, so the panel has to
// hold its own space in the list and the message has to be reachable without one.
test('the correction message is reachable without a mail app, from the card and its form', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/noida/2005/');
  const row = page.locator('#list .row:visible').first();
  await row.scrollIntoViewIfNeeded();
  const spot = row.locator('.row-career .detail, .row-place .detail').first();
  if (await spot.isVisible().catch(() => false)) await spot.click();
  else await row.locator('.branch, .branch-short').first().click();
  const card = page.locator('#person-card:not([hidden])');
  await expect(card).toBeVisible();
  // The card is the person's article, so its Edit control has to lead to their page.
  await card.locator('.editprofile').click();
  await expect(page).toHaveURL(/\/persons\/[^/]+\/\?edit=1/);
  await expect(page.locator('#person-edit .edit-form')).toBeVisible();
  const fix = page.locator('#person-edit .edit-or [data-fix-info]').first();
  await expect(fix).toBeVisible();
  const href = await fix.getAttribute('href');
  const address = href.match(/^mailto:([^?]+)/)[1];
  const name = (await fix.getAttribute('data-fix-name')).trim();
  // Nothing takes a mailto: in this browser, so the page has to show the message.
  await fix.click();
  const fallback = page.locator('.fix-fallback');
  await expect(fallback).toBeVisible({ timeout: 8000 });
  await expect(fallback).toContainText(address);
  const composed = await fallback.locator('.fix-fallback-text').inputValue();
  expect(composed).toContain('Row: ' + name);
  expect(composed).toContain('Should say:');
  expect(composed).toContain(address);
  await expect(fallback.locator('.fix-copy')).toBeVisible();
});

test('the copy fallback can be asked for without waiting on the detection', async ({ page }) => {
  await page.goto('/noida/2005/');
  const href = await page.locator('.row-more').first().getAttribute('href');
  await page.goto(href + '?edit=1');
  const fix = page.locator('#person-edit .edit-or [data-fix-info]').first();
  const address = (await fix.getAttribute('href')).match(/^mailto:([^?]+)/)[1];
  // The control is only there once the correction link has been used.
  await fix.click();
  await expect(page.locator('.fix-help').first()).toBeVisible();
  await page.locator('.fix-help').first().click();
  const fallback = page.locator('.fix-fallback').first();
  await expect(fallback).toBeVisible();
  await expect(fallback.locator('.fix-fallback-address')).toHaveText(address);
  expect(await fallback.locator('.fix-fallback-text').inputValue()).toContain('Should say:');
});

test('nothing about a failed mail app shows before anyone asks to correct', async ({ page }) => {
  for (const width of [1440, 360]) {
    await page.setViewportSize({ width, height: 900 });
    const href = await page.goto('/noida/2005/').then(() => page.locator('.row-more').first().getAttribute('href'));
    await page.goto(href);
    // On a profile nobody has clicked: no line, no control, no block.
    await expect(page.locator('.fix-help')).toBeHidden();
    await expect(page.locator('.fix-fallback')).toHaveCount(0);
    await expect(page.getByText("Didn't open your mail app?")).toBeHidden();
    // The review page builds its form on demand, so it must be quiet too.
    await page.goto('/noida/2005/review/');
    await expect(page.locator('.fix-help')).toBeHidden();
    await expect(page.getByText("Didn't open your mail app?")).toBeHidden();
  }
});

// The directory's Edit control is a link now: the correction is made on the
// person's own page, with the fields already open.
test('Edit on a row opens that person page with the fields ready', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/noida/2005/');
  const row = page.locator('#list .row:has(.edit-open)').first();
  await row.scrollIntoViewIfNeeded();
  const name = (await row.locator('.name').innerText()).split('\n')[0].trim();
  // Nothing is edited inside the list any more.
  await expect(page.locator('#list .edit-form')).toHaveCount(0);
  await row.locator('.edit-open').click();
  await expect(page).toHaveURL(/\?edit=1$/);
  await expect(page.locator('#person-edit .edit-form')).toBeVisible();
  await expect(page.locator('h1')).toContainText(name.split(' ')[0]);
  const focused = await page.evaluate(() => document.activeElement && document.activeElement.getAttribute('data-key'));
  expect(focused, 'the profile field comes first and has the focus').toBe('Profile');
});

for (const width of [1440, 360]) {
  test(`the person page edit fields overlap nothing at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/noida/2005/');
    const href = await page.locator('#list .row:has(.edit-open)').first().locator('.edit-open').getAttribute('href');
    await page.goto(href);
    const form = page.locator('#person-edit .edit-form');
    await expect(form).toBeVisible();
    const m = await form.evaluate((el) => {
      const box = (n) => n.getBoundingClientRect();
      const f = box(el);
      const others = [...document.querySelectorAll('.person-head, .person-bar, .career, h1, .crumbs')]
        .filter((n) => n.offsetParent !== null).map(box);
      const hits = others.filter((b) => b.width > 0 && !(f.bottom <= b.top + 1 || f.top >= b.bottom - 1 ||
        f.right <= b.left + 1 || f.left >= b.right - 1));
      return { hits: hits.length, left: Math.round(f.left), width: Math.round(f.width),
               pageLeft: Math.round(box(document.querySelector('article.person')).left) };
    });
    expect(m.hits, 'the fields overlap the page').toBe(0);
    expect(m.left, 'the fields sit inside the page gutters').toBeGreaterThanOrEqual(m.pageLeft);
    const role = form.locator('[data-key="Role"]');
    await role.fill('Edit check');
    await expect(role).toHaveValue('Edit check');
  });
}

test('Open email on a person page falls back to a copy field', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/noida/2005/');
  const href = await page.locator('#list .row:has(.edit-open)').first().locator('.edit-open').getAttribute('href');
  await page.goto(href);
  const form = page.locator('#person-edit .edit-form');
  await expect(form).toBeVisible();
  await form.locator('[data-key="Role"]').fill('Fallback check');
  await form.getByRole('button', { name: 'Open email' }).click();
  const fallback = form.locator('.fix-fallback');
  await expect(fallback).toBeVisible({ timeout: 8000 });
  const text = await fallback.locator('.fix-fallback-text').inputValue();
  expect(text).toContain('Role: Fallback check');
  const to = text.split('\n')[0];
  expect(to).toMatch(/^To: \S+@\S+\.\S+$/);
  await expect(fallback).toContainText(to.slice(4));
});

test('a long correction is shown to copy, and a bad profile never is', async ({ page }) => {
  await page.goto('/noida/2005/');
  await page.goto((await page.locator('#list .row-edit a.edit-open').first().getAttribute('href')));
  const form = page.locator('#person-edit form');
  await form.locator('[data-key="Note"]').fill('é'.repeat(500));
  await form.getByRole('button', { name: 'Open email' }).click();
  await expect(form.locator('.fix-fallback')).toBeVisible();
  await expect(form.locator('.edit-status')).toContainText('too long');
  await form.locator('[data-key="Profile"]').fill('my profile');
  await form.locator('.fix-help').click();
  await expect(form.locator('.fix-fallback')).toHaveCount(0);
  await expect(form.locator('.edit-status')).toContainText('linkedin.com/in');
});

test('a malformed LinkedIn address is refused on the person page', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/noida/2005/');
  const href = await page.locator('#list .row:has(.edit-open)').first().locator('.edit-open').getAttribute('href');
  await page.goto(href);
  const form = page.locator('#person-edit .edit-form');
  await expect(form).toBeVisible();
  // A percent sign that is not an escape is not an address.
  await form.locator('[data-key="Profile"]').fill('linkedin.com/in/50%off');
  await form.getByRole('button', { name: 'Open email' }).click();
  await expect(form.locator('.edit-status')).toContainText('linkedin.com/in address');
  await expect(form.locator('.fix-fallback')).toHaveCount(0);
});

test('leaving a half-typed correction on a person page asks first', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/noida/2005/');
  const href = await page.locator('#list .row:has(.edit-open)').first().locator('.edit-open').getAttribute('href');
  await page.goto(href);
  const form = page.locator('#person-edit .edit-form');
  await expect(form).toBeVisible();
  await form.locator('[data-key="Role"]').fill('Unsaved check');
  let asked = false;
  page.on('dialog', async (dialog) => { asked = true; await dialog.dismiss(); });
  await page.goto('/noida/2005/').catch(() => {});
  expect(asked, 'the browser was asked before leaving').toBe(true);
});

// The home page at a phone width and at a desktop width, read from the rendered page so a
// media query that stops applying fails here instead of only showing up in a screenshot.
test('the home page gives a phone the map strip and the tile, and a desktop the full map', async ({ page }) => {
  // A phone: the map stays, as a strip, and the tile is still on the first screen under it.
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');

  await expect(page.locator('.hero figure.atlas')).toBeVisible();
  const tile = page.locator('.tile').first();
  await expect(tile).toBeVisible();
  const tileBox = await tile.boundingBox();
  expect(tileBox.y + tileBox.height).toBeLessThanOrEqual(844);

  // The strip carries no head or foot, so the coverage number is its caption underneath.
  const note = page.locator('.atlas-note');
  await expect(note).toHaveCount(1);
  await expect(note).toBeVisible();
  await expect(note).toHaveText(/\d+ of \d+, mapped from public profiles/);

  // One way into the batch on a phone: the tile's. The strip is not a control.
  const visibleBrowse = page.locator('a:visible').filter({ hasText: /^\s*Browse/ });
  await expect(visibleBrowse).toHaveCount(1);
  await expect(visibleBrowse.first()).toHaveAttribute('href', /\/noida\/2005\/$/);

  // The source claim the cut paragraph used to make now sits in the disclaimer.
  await expect(page.locator('p.notice')).toHaveText(/built from public profiles/);

  // A desktop: the map card is back with its own caption and its own count, the coverage
  // line stays out of the way so the number is not said twice, and both the card's Browse
  // link and the tile's are visible, which is the desktop design.
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto('/');
  const map = page.locator('.hero figure.atlas');
  await expect(map).toBeVisible();
  await expect(map.locator('.atlas-head')).toContainText('Where people are');
  await expect(map.locator('.atlas-head')).toHaveText(/\d+ of \d+ people/);
  await expect(page.locator('.atlas-note')).toHaveCount(1);
  await expect(page.locator('.atlas-note')).toBeHidden();
  await expect(page.locator('a:visible').filter({ hasText: /^\s*Browse/ })).toHaveCount(2);
  await expect(page.locator('p.notice')).toHaveText(/built from public profiles/);
});

// The filter is a code, because a code is what a row carries and what the branch page's
// address is. The words for it live in the campus and year's meta.
test('the branch filter lists the codes the batch uses', async ({ page }) => {
  await page.goto('/noida/2005/btech/');
  await expect(page.locator('#branch-filter option')).toHaveText(['All branches', 'CSE', 'ECE', 'IT']);
  await page.selectOption('#branch-filter', 'CSE');
  const visible = page.locator('.row:visible');
  await expect(visible.first()).toBeVisible();
  const codes = await visible.evaluateAll((rows) => [...new Set(rows.map((r) => r.getAttribute('data-branch')))]);
  expect(codes).toEqual(['CSE']);
});

// A branch page's address is its code, and every other name the branch has carried is
// published as a redirect to it, so a link saved under the old words still lands.
test('an old branch address lands on the branch page', async ({ page }) => {
  const cases = [
    ['/noida/2005/btech/electronics-and-electrical/', '/noida/2005/btech/ece/', 'Electronics and Communication'],
    ['/noida/2005/btech/computer-science/', '/noida/2005/btech/cse/', 'Computer Science'],
    ['/noida/2005/btech/information-technology/', '/noida/2005/btech/it/', 'Information Technology'],
  ];
  for (const [from, to, label] of cases) {
    await page.goto(from);
    await expect(page).toHaveURL(new RegExp(`${to}$`));
    await expect(page).toHaveTitle(new RegExp(label));
  }
});

// A link saved while the filter carried words names the branch in words. It is translated
// to its code in the browser, the address is rewritten, and the other parameters stay.
test('a saved filter link in words becomes the code, and keeps the search', async ({ page }) => {
  await page.goto('/noida/2005/btech/?branch=Computer%20Science&q=manager');
  await expect(page).toHaveURL(/branch=CSE/);
  await expect(page).toHaveURL(/q=manager/);
  await expect(page.locator('#branch-filter')).toHaveValue('CSE');
  await expect(page.locator('#search')).toHaveValue('manager');
  const codes = await page.locator('.row:visible').evaluateAll((rows) => [...new Set(rows.map((r) => r.getAttribute('data-branch')))]);
  expect(codes).toEqual(['CSE']);

  await page.goto('/noida/2005/btech/?branch=Electronics%20and%20Electrical');
  await expect(page).toHaveURL(/branch=ECE/);
  await expect(page.locator('#branch-filter')).toHaveValue('ECE');
});

// The words a branch has been called are indexed for search and never displayed, so a
// partial name still finds its people: "Electrical" finds the 94 ECE rows, while the
// branch line on every row still reads the code.
test('a branch wording finds its people, and the row still shows the code', async ({ page }) => {
  await page.goto('/noida/2005/btech/');
  await expect(page.locator('#branch-filter option')).toHaveText(['All branches', 'CSE', 'ECE', 'IT']);
  const cases = [
    ['Electrical', '94 of 225', 'ECE'],
    ['Electronics and Electrical', '94 of 225', 'ECE'],
    ['Computer Science', '53 of 225', 'CSE'],
    ['CSE', '53 of 225', 'CSE'],
  ];
  for (const [query, shown, code] of cases) {
    await page.fill('#search', query);
    await expect(page.locator('#shown')).toHaveText(shown);
    const codes = await page.locator('.row:not([hidden])').evaluateAll((rows) => [...new Set(rows.map((r) => r.getAttribute('data-branch')))]);
    expect(codes).toEqual([code]);
  }
  const lines = await page.locator('.row:not([hidden]) .branch').evaluateAll((els) => [...new Set(els.map((e) => e.innerText.trim()))]);
  expect(lines).toEqual(['CSE']);
  await page.fill('#search', 'Electrical');
  const ece = await page.locator('.row:not([hidden]) .branch').evaluateAll((els) => [...new Set(els.map((e) => e.innerText.trim()))]);
  expect(ece).toEqual(['ECE']);
});

// The find page searches every name a branch has been called, so "Electrical" still
// finds the 94 ECE people, and none of those words is printed on the page.
test('the find page matches a branch wording, and prints none of them', async ({ page }) => {
  await page.goto('/404.html');
  const cases = [['Electrical', 94], ['Electronics and Communication', 94], ['Computer Science', 53], ['CSE', 53]];
  for (const [query, count] of cases) {
    await page.fill('#find-person', query);
    await expect(page.locator('.find-item:visible')).toHaveCount(count);
  }
  expect(await page.locator('#find-list').innerText()).not.toMatch(/Electrical/i);
});

// The row that left carried a name people search for, so the name it used is a variant on the
// kept row: both spellings find the one row, and the row still shows the profile's own name.
test('the name the removed row carried still finds the kept row', async ({ page }) => {
  await page.goto('/noida/2005/btech/');
  for (const q of ['Amit Sinha', 'Amit Kumar Sinha']) {
    await page.fill('#search', q);
    await expect(page.locator('#shown')).toHaveText('1 of 225');
    await expect(page.locator('.row:not([hidden]) .name')).toContainText('Amit Kumar Sinha');
  }
});

// Each old profile address lands on the row it belongs to, not merely on some page, and
// the query and the anchor a shared link carried survive the move.
test('an old profile address lands on the row it belongs to, keeping the query and the anchor', async ({ page }) => {
  const cases = [
    ['/noida/2005/persons/c-ravi-kiran/?from=share#career', '/noida/2005/persons/ravikiran-chittum/', 'Ravikiran Chittum'],
    ['/noida/2005/persons/charuni-srivastava/?from=share#career', '/noida/2005/persons/charuni-verma/', 'Charuni Verma'],
    ['/noida/2005/persons/swaroop-t-g/?from=share#career', '/noida/2005/persons/swaroop-tg/', 'Swaroop T.G.'],
    ['/noida/2005/persons/amit-sinha/?from=share#career', '/noida/2005/persons/amit-kumar-sinha/', 'Amit Kumar Sinha'],
  ];
  for (const [from, to, name] of cases) {
    await page.goto(from);
    await expect(page).toHaveURL(new RegExp(`${to}\\?from=share#career$`));
    await expect(page.locator('h1')).toContainText(name);
    await expect(page.locator('link[rel="canonical"]')).toHaveAttribute('href', new RegExp(`${to}$`));
  }
});

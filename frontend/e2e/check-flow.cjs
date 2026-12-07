// End-to-end check of the main flow, run against the dev server (localhost:5173) and API (8000).
// Usage: node e2e/check-flow.cjs <playwright-core folder> <screenshot folder>
// Playwright isn't a project dependency; point at any installed copy of playwright-core. It drives the
// installed Chrome (CHROME_PATH to override), so no browser download is needed. Exit 0 = every check passed.
const [, , corePath, outDir] = process.argv;
const { chromium } = require(corePath);
const path = require('path');

const CHROME = process.env.CHROME_PATH || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';

const BASE = 'http://localhost:5173/';
const DRUGS = [['warfarin', 'pg_000472'], ['aspirin', 'pg_000702'], ['daunorubicin', 'pg_000483']];
const results = [];
const check = (name, ok, detail = '') => {
  results.push({ name, ok, detail });
  if (!ok) console.error(`FAIL ${name} ${detail}`);
};
const shot = (page, file, target) => (target ? page.locator(target).first() : page)
  .screenshot({ path: path.join(outDir, file) });

(async () => {
  const browser = await chromium.launch({ executablePath: CHROME });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));

  // 1. Landing: hero molecule renders.
  await page.goto(BASE);
  const canvas = await page.waitForSelector('.hero-molecule canvas', { timeout: 30000 }).catch(() => null);
  check('hero 3D molecule renders', Boolean(canvas));
  await page.waitForTimeout(1500);
  await shot(page, '01-landing.png');

  // 2. Search and pick three drugs in the landing quick check.
  const box = page.getByRole('combobox', { name: 'Add a drug' });
  await box.scrollIntoViewIfNeeded();
  for (const [query, id] of DRUGS) {
    await box.fill(query);
    const option = page.locator(`#opt-${id}`);
    await option.waitFor({ timeout: 15000 });
    if (id === 'pg_000702') await shot(page, '02-search.png', '.try-panel');
    await option.click();
  }
  const listed = await page.locator('[aria-label="Drugs to check"] li').allTextContents();
  check('three drugs selected', ['Warfarin', 'Acetylsalicylic acid', 'Daunorubicin'].every((n) => listed.some((t) => t.includes(n))), listed.join(' | '));
  await shot(page, '03-selection.png', '.try-panel');

  // 3. Check: both sections render, prediction kept apart.
  await page.getByRole('button', { name: 'Check 3 pairs' }).click();
  await page.getByText('Predicted by the model').first().waitFor({ timeout: 30000 });
  const documented = await page.locator('ol.notes > li.note:not(.note-predicted) .note-pair').allTextContents();
  check('documented section lists warfarin + aspirin', documented.some((t) => t.includes('Warfarin') && t.includes('Acetylsalicylic')), documented.join(' | '));
  const predicted = await page.locator('li.prediction .note-pair').allTextContents();
  check('one prediction: warfarin + daunorubicin', predicted.length === 1 && predicted[0].includes('Warfarin') && predicted[0].includes('Daunorubicin'), predicted.join(' | '));
  check('prediction has no severity mark', (await page.locator('li.prediction .grade').count()) === 0);
  check('score meter and neighbourhood graph drawn', (await page.locator('li.prediction .score-meter').count()) === 1 && (await page.locator('li.prediction svg.prediction-graph').count()) === 1);
  check('disclaimer shown', await page.getByText('Decision support only. Not a substitute').first().isVisible());
  await shot(page, '04-documented.png', '.notes');
  await page.locator('.how-sure summary').click();
  await shot(page, '05-predicted.png', 'div.predicted');

  // 4. Limitations page carries the model's limits.
  await page.goto(`${BASE}#/about/limitations`);
  const limits = await page.getByText('How good the model is, and where it is weak')
    .waitFor({ timeout: 10000 }).then(() => true, () => false);
  check('limitations page lists model weaknesses', limits);
  await page.waitForTimeout(1200); // page fade-in
  await shot(page, '06-limitations.png');

  // 5. Phone width: no sideways page scroll.
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(BASE);
  check('no horizontal overflow at 390 px', await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  await shot(page, '07-landing-phone.png');

  const unexpected = errors.filter((e) => !e.includes('401'));
  check('no console errors apart from the signed-out 401', unexpected.length === 0, unexpected.join(' | '));
  await browser.close();
  console.log(JSON.stringify(results, null, 2));
  process.exit(results.every((r) => r.ok) ? 0 : 1);
})().catch((error) => {
  console.error(error);
  process.exit(2);
});

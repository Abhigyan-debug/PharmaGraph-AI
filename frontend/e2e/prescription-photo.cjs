// Uploads e2e/rx-sample.png (a printed prescription) in the landing quick check and checks that the
// four drugs on it are found and can be added. Run against `npm run dev` or `vite preview` (pass the URL).
// Usage: node e2e/prescription-photo.cjs <playwright-core folder> [base URL]   (Exit 0 = passed.)
const [, , corePath, base = 'http://localhost:5173/'] = process.argv;
const { chromium } = require(corePath);
const path = require('path');

const CHROME = process.env.CHROME_PATH || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const EXPECTED = ['Warfarin', 'Omeprazole', 'Metformin', 'Clopidogrel'];

(async () => {
  const browser = await chromium.launch({ executablePath: CHROME });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on('console', (m) => m.type() === 'error' && !m.text().includes('401') && errors.push(m.text().slice(0, 300)));
  page.on('pageerror', (e) => errors.push(e.message.slice(0, 300)));

  await page.goto(base);
  const panel = page.locator('.try-panel');
  await panel.locator('input[type=file]').setInputFiles(path.join(__dirname, 'rx-sample.png'));
  await panel.getByText(/^Found \d+ drugs?|No drug from our list|could not/).waitFor({ timeout: 120000 });

  const found = await panel.locator('.rx-found li .line-name').evaluateAll((items) =>
    items.map((item) => item.firstChild.textContent));
  for (const button of await panel.locator('.rx-found button').all()) await button.click();
  const added = await panel.locator('[aria-label="Drugs to check"] li .line-name').evaluateAll((items) =>
    items.map((item) => item.firstChild?.textContent).filter(Boolean));

  const ok = JSON.stringify(found) === JSON.stringify(EXPECTED) && EXPECTED.every((name) => added.includes(name))
    && errors.length === 0;
  console.log(JSON.stringify({ ok, found, added, errors }, null, 2));
  await browser.close();
  process.exit(ok ? 0 : 1);
})().catch((error) => {
  console.error(error);
  process.exit(2);
});

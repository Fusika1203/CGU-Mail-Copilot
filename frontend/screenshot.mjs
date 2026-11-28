import puppeteer from 'puppeteer-core';
import { mkdir } from 'fs/promises';

const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const BASE = 'http://localhost:5173';
const OUT = './screenshots';

await mkdir(OUT, { recursive: true });

const browser = await puppeteer.launch({
  executablePath: CHROME,
  headless: true,
  args: ['--no-sandbox', '--disable-setuid-sandbox', '--window-size=1440,900'],
  defaultViewport: { width: 1440, height: 900 },
});

const page = await browser.newPage();
const errors = [];
page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
page.on('pageerror', err => errors.push(err.message));

async function clickTabByText(text) {
  await page.evaluate((txt) => {
    const buttons = Array.from(document.querySelectorAll('button'));
    const btn = buttons.find(b => b.textContent.trim().includes(txt));
    if (btn) btn.click();
  }, text);
  await new Promise(r => setTimeout(r, 800));
}

// 1. Inbox tab
await page.goto(BASE, { waitUntil: 'networkidle0', timeout: 15000 });
await new Promise(r => setTimeout(r, 1500));
if (errors.length > 0) { console.log('ERRORS:', errors); }
await page.screenshot({ path: `${OUT}/01_inbox.png` });
console.log('✓ Screenshot 1: Inbox');

// 2. Click first data row (the one with cursor:pointer in the table)
await page.evaluate(() => {
  const allDivs = document.querySelectorAll('div');
  for (const div of allDivs) {
    const st = div.style;
    if (st.cursor === 'pointer' && st.display === 'grid' && st.gridTemplateColumns.includes('36px')) {
      div.click();
      return;
    }
  }
});
await new Promise(r => setTimeout(r, 800));
await page.screenshot({ path: `${OUT}/02_email_detail.png`, fullPage: true });
console.log('✓ Screenshot 2: Email detail');

// 3. Ask AI tab
await clickTabByText('Ask AI');
await page.screenshot({ path: `${OUT}/03_ask_ai.png` });
console.log('✓ Screenshot 3: Ask AI');

// 4. Digest tab
await clickTabByText('Digest');
await page.screenshot({ path: `${OUT}/04_digest.png` });
console.log('✓ Screenshot 4: Digest');

// 5. Fetch tab
await clickTabByText('Fetch');
await page.screenshot({ path: `${OUT}/05_fetch.png` });
console.log('✓ Screenshot 5: Fetch');

await browser.close();
console.log('\nDone! Screenshots saved to ./screenshots/');

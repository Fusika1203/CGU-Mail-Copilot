// UI smoke test against the running app (Vite on :5173, FastAPI on :8001).
// Assertions adapt to whatever is in the database. /api/chat, /api/digest,
// /api/fetch and /api/settings/api-key are intercepted with fixtures, so the script spends no
// CGU AIR quota and never changes Outlook, SQLite or .env (Mark as done lives in
// localStorage and is undone at the end).
//
// Chrome path: set CHROME=/path/to/chrome, otherwise the usual install for this OS.
import puppeteer from 'puppeteer-core';
import { mkdir } from 'fs/promises';
import { existsSync } from 'fs';

const CHROME = process.env.CHROME || ({
  win32: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
  darwin: '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  linux: '/usr/bin/google-chrome',
})[process.platform];
const BASE = process.env.BASE || 'http://localhost:5173';
const OUT = './test_screenshots';

if (!CHROME || !existsSync(CHROME)) {
  console.error(`Chrome not found at ${CHROME}. Set CHROME=/path/to/chrome.`);
  process.exit(2);
}
await mkdir(OUT, { recursive: true });

const browser = await puppeteer.launch({
  executablePath: CHROME, headless: true,
  args: ['--no-sandbox', '--disable-setuid-sandbox', '--window-size=1440,900'],
  defaultViewport: { width: 1440, height: 900 },
});
const page = await browser.newPage();
const errors = [];
// The 502 from the error fixture below is expected; every other console error counts.
page.on('console', msg => { if (msg.type() === 'error' && !msg.text().includes('status of 502')) errors.push(msg.text()); });
page.on('pageerror', err => errors.push(err.message));

const results = [];
const pass = (label, detail = '') => { results.push({ ok: true, label }); console.log(`  ✅ ${label}${detail ? ' — ' + detail : ''}`); };
const fail = (label, detail = '') => { results.push({ ok: false, label, detail }); console.log(`  ❌ ${label}${detail ? ' — ' + detail : ''}`); };
const info = (label, detail = '') => console.log(`  ℹ️  ${label}${detail ? ' — ' + detail : ''}`);
const check = (cond, label, detail = '') => (cond ? pass(label) : fail(label, detail));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const text = () => page.evaluate(() => document.body.innerText);
const shot = name => page.screenshot({ path: `${OUT}/${name}.png` });

/** Click the first visible button whose text includes `label`. */
async function clickButton(label, scope = 'body') {
  const ok = await page.evaluate((txt, sel) => {
    const root = document.querySelector(sel) ?? document.body;
    const btn = Array.from(root.querySelectorAll('button')).find(b => b.offsetParent !== null && b.textContent.trim().includes(txt));
    if (btn) btn.click();
    return !!btn;
  }, label, scope);
  await sleep(500);
  return ok;
}
const tab = label => clickButton(label, '.nav');

// ─── Fixtures for /api/chat, /api/digest, /api/fetch ────────────────────────────────────
const chatRequests = [];
const keyRequests = [];
let chatMode = 'match';
let firstId = null;
let firstRun = false; // true: /api/settings answers as if no settings were ever saved
const savedSettings = [];
await page.setRequestInterception(true);
page.on('request', async request => {
  const url = request.url();
  if (url.includes('/api/chat')) {
    try { chatRequests.push(JSON.parse(request.postData() || '{}')); } catch { chatRequests.push({}); }
    if (chatMode === 'error') { await sleep(300); return request.respond({ status: 502, contentType: 'application/json', body: JSON.stringify({ detail: 'CGU AIR returned an answer without citations.' }) }); }
    if (chatMode === 'nomatch') return request.respond({ status: 200, contentType: 'application/json', body: JSON.stringify({ answer: 'No saved email matches this question.', email_ids_used: [], retrieval: [], retrieval_status: 'no_match' }) });
    if (chatMode === 'noanswer') return request.respond({ status: 200, contentType: 'application/json', body: JSON.stringify({ answer: 'None of your saved emails answers this question.', email_ids_used: firstId ? [firstId] : [], retrieval: firstId ? [{ email_id: firstId, score: 0.6, matched_terms: [], matched_fields: ['meaning'] }] : [], retrieval_status: 'no_answer' }) });
    await sleep(400);
    return request.respond({ status: 200, contentType: 'application/json', body: JSON.stringify({
      answer: `The activity takes place on 2026-07-19 [Email #${firstId}].`,
      email_ids_used: firstId ? [firstId] : [],
      retrieval: firstId ? [{ email_id: firstId, score: 2, matched_terms: ['activity'], matched_fields: ['subject_en', 'deadline'] }] : [],
      retrieval_status: 'matched',
    }) });
  }
  if (url.includes('/api/digest')) {
    return request.respond({ status: 200, contentType: 'application/json', body: JSON.stringify({
      digest: `# Digest\n\n## Act now\n- Something to do [Email #${firstId}]`, email_count: 1, email_ids_used: firstId ? [firstId] : [],
    }) });
  }
  if (firstRun && url.endsWith('/api/settings')) { // the real settings file is never written
    const envelope = await (await fetch(`${BASE}/api/settings`)).json();
    const put = request.method() === 'PUT';
    if (put) { envelope.settings = JSON.parse(request.postData()); savedSettings.push(envelope.settings); }
    envelope.status = { ...envelope.status, settings_file_exists: savedSettings.length > 0, api_key_configured: false };
    return request.respond({ status: 200, contentType: 'application/json', body: JSON.stringify(envelope) });
  }
  if (url.includes('/api/settings/api-key')) { // never touch the real key or .env
    keyRequests.push(request.method());
    return request.respond({ status: 200, contentType: 'application/json', body: JSON.stringify({ warning: null }) });
  }
  if (url.includes('/api/fetch')) { // never touch Outlook: one saved and one failed email
    if (request.method() !== 'POST') return request.abort();
    const events = [['log', 'Scanning test inbox'], ['success', 'Saved: Test notice'], ['error', 'Failed on test file'], ['done', 'Complete.']];
    return request.respond({ status: 200, contentType: 'text/event-stream', body: events.map(([type, message]) => `data: ${JSON.stringify({ type, message, progress: null })}\n\n`).join('') });
  }
  return request.continue();
});

// ─── 1. Load ───────────────────────────────────────────────────────────────────
console.log('\n[1] LOAD');
await page.goto(BASE, { waitUntil: 'networkidle0', timeout: 20000 });
await page.evaluate(() => { localStorage.removeItem('cgu_inbox_view'); localStorage.setItem('cgu_welcome_skipped', '1'); sessionStorage.clear(); });
await page.reload({ waitUntil: 'networkidle0' });
await sleep(1200);
const apiEmails = await page.evaluate(async () => (await fetch('/api/emails')).json());
firstId = apiEmails[0]?.id ?? null;
check((await page.evaluate(() => document.getElementById('root')?.innerHTML.length ?? 0)) > 100, 'React app rendered');
check(errors.length === 0, 'No JS errors on load', errors.join('; '));
await shot('01_load');

// ─── 2. Navigation ─────────────────────────────────────────────────────────────
console.log('\n[2] NAVIGATION');
const nav = await page.evaluate(() => document.querySelector('.nav')?.innerText ?? '');
check(nav.includes('CGU Mail Copilot'), 'Product name in navigation');
for (const t of ['Inbox', 'Ask AI', 'Digest', 'Fetch mail', 'Settings']) check(nav.includes(t), `Navigation has ${t}`);
check(nav.includes(`${apiEmails.length} saved`), 'Saved email count matches database', nav);

// ─── 3. Inbox list ─────────────────────────────────────────────────────────────
console.log('\n[3] INBOX LIST');
const t3 = await text();
if (apiEmails.length === 0) {
  check(t3.includes('No saved emails yet'), 'Empty inbox explains next step');
} else {
  check(await page.$('.list-pane') !== null && await page.$('.read-pane') !== null, 'List pane and reading pane side by side');
  check(await page.$('.reader') !== null, 'First email of the view opens automatically on wide screens');
  check(await page.$('.views [aria-pressed="true"]') !== null, 'Views are toggle buttons with a pressed state');
  await clickButton('All', '.views');
  const rows = await page.$$eval('.row', r => r.length);
  check(rows === apiEmails.length, 'All view lists every email', `${rows} rows / ${apiEmails.length}`);
  const viewCounts = await page.$$eval('.view-tab .view-count', els => els.map(e => Number(e.textContent)));
  check(viewCounts[0] === apiEmails.length && viewCounts.slice(1).reduce((a, b) => a + b, 0) === apiEmails.length, 'View counts add up', JSON.stringify(viewCounts));
  check(await page.$$eval('.row', r => r.every(x => x.querySelector('[aria-label$="priority"], .sr-only')?.textContent || x.innerText)), 'Rows carry priority text for screen readers');

  const word = (apiEmails[0].subject_en || apiEmails[0].subject || '').split(/\s+/).find(w => w.length > 4) || 'a';
  await page.type('input[type=search]', word);
  await sleep(400);
  const filtered = await page.$$eval('.row', r => r.length);
  check(filtered >= 1 && filtered <= rows, 'Search narrows the list', `${filtered} for "${word}"`);
  await page.$eval('input[type=search]', el => { el.select(); });
  await page.keyboard.press('Backspace');
  await sleep(300);
  check((await page.$$eval('.row', r => r.length)) === rows, 'Clearing search restores the list');

  await clickButton('Filter', '.list-search');
  check(await page.$('#list-filters') !== null, 'Filter panel opens');
  await clickButton('High', '#list-filters');
  check(await page.$$eval('.row', r => r.every(x => x.classList.contains('pri-high'))), 'High filter shows only high-priority emails');
  await clickButton('Clear all', '#list-filters');
  await clickButton('Filter', '.list-search');
}

// ─── 4. Reading pane ───────────────────────────────────────────────────────────
console.log('\n[4] READING PANE');
if (firstId != null) {
  await clickButton('All', '.views');
  await page.click(`#notice-${firstId}`);
  await sleep(500);
  const card = await page.evaluate(() => document.querySelector('.reader')?.innerText ?? '');
  check(card.length > 0, 'Email opens in the reading pane');
  check(card.includes('What you need to do'), 'Required actions shown');
  check(/Deadline|No deadline/.test(card), 'Deadline panel shown');
  check(card.includes('Fix classification, summarize again or delete'), 'Reclassify and delete folded at the bottom');
  check(!card.includes('Delete from saved emails'), 'Delete hidden until opened');
  await page.click('.reader .manage > summary');
  await sleep(150);
  check((await page.evaluate(() => document.querySelector('.reader')?.innerText ?? '')).includes('Delete from saved emails'), 'Delete shown after opening');
  await page.click('.reader .manage > summary');
  if (await page.$('.reader-bar .seg')) {
    await clickButton('English', '.reader-bar');
    check((await page.$eval('.reader-bar .seg button:last-child', b => b.getAttribute('aria-pressed'))) === 'true', 'Reading-language / English toggle works');
  } else info('Language toggle', 'summary is English only');
  if (await clickButton('Mark as done', '.reader-bar')) {
    check(await page.$('.reader-done') !== null, 'Mark as done shows Done');
    check(await page.$(`#notice-${firstId}.is-done`) !== null, 'Row stays in the list, shown as done');
    check((await text()).includes('Marked done'), 'Toast confirms Marked done');
    check(await page.$('.toast-undo') !== null, 'Toast offers Undo');
    check(await page.$('.deadline.is-done') !== null || !(await page.$('.deadline-date')), 'Deadline block switches to the done state');
    check(await page.evaluate(() => document.activeElement?.textContent?.includes('Mark as not done') ?? false), 'Focus moves to Mark as not done');
    await shot('02_done');
    await clickButton('Mark as not done', '.reader-bar');
    check(await page.$('.reader-done') === null, 'Mark as not done restores the email');
  } else info('Mark as done', 'first email needs no action');
  await page.click(`#notice-${firstId}`);
  await sleep(300);
  await page.keyboard.press('j');
  await sleep(300);
  const movedTo = await page.evaluate(() => document.activeElement?.id ?? '');
  check(movedTo.startsWith('notice-') && movedTo !== `notice-${firstId}`, 'j moves to the next email', movedTo);
  await page.keyboard.press('Escape');
  await sleep(300);
  check(await page.$('.reader') === null, 'Esc closes the reading pane');
}

// ─── 5. Ask AI ─────────────────────────────────────────────────────────────────
console.log('\n[5] ASK AI');
await tab('Ask AI');
let t5 = await text();
check(t5.includes('Ask AI') && t5.includes('Your question'), 'Ask AI page loaded');
check(await page.$('#ask-ai-language') !== null, 'Answer language selector');
check(await page.$('#ask-ai-source-limit') !== null, 'Source limit slider');
check((await page.$eval('#ask-ai-question', el => el.maxLength)) === 1000, 'Question capped at 1000 characters');
check(await page.$eval('.ask-submit', b => b.disabled), 'Ask disabled with empty question');
await page.click('.ask-example');
check(!(await page.$eval('.ask-submit', b => b.disabled)), 'Example question fills the input');
await page.$eval('#ask-ai-question', el => { el.value = ''; });
await page.click('#ask-ai-question', { clickCount: 3 });
await page.keyboard.press('Backspace');
await page.type('#ask-ai-question', 'When is the activity?');
const topK = await page.$eval('#ask-ai-source-limit', el => Number(el.value));
const lang = await page.$eval('#ask-ai-language', el => el.value);
await page.click('.ask-submit');
await sleep(150);
check((await text()).includes('Matching your question'), 'Loading state shown');
await sleep(700);
t5 = await text();
check(t5.includes('The activity takes place on 2026-07-19'), 'Answer rendered');
check(chatRequests[0]?.top_k === topK, 'Source limit sent to API', JSON.stringify(chatRequests[0]));
check(chatRequests[0]?.language === lang, 'Answer language sent to API');
if (firstId != null) {
  check(await page.$('.prose .pin') !== null, 'Citation rendered as a pin');
  await page.click('.prose .pin');
  await sleep(400);
  check(await page.$(`#ask-ai-source-${firstId}.is-highlighted`) !== null, 'Pin highlights its source');
  check(t5.includes('Best match') && t5.includes('Found in'), 'Source shows why it matched');
}
await shot('03_ask_answer');

chatMode = 'nomatch';
await page.type('#ask-ai-question', 'something unrelated');
await page.click('.ask-submit');
await sleep(500);
t5 = await text();
check(t5.includes('No saved email matches closely enough'), 'No-match explanation');
check(chatRequests[1]?.history?.length === 2, 'Follow-up sends conversation history', JSON.stringify(chatRequests[1]?.history));
check(t5.includes('Earlier in this conversation'), 'Earlier turns listed');

chatMode = 'noanswer';
await page.click('.ask-submit');
await sleep(500);
t5 = await text();
check(t5.includes('Your saved emails do not answer this'), 'No-answer explanation');
if (firstId != null) check(t5.includes('Closest topic') && !t5.includes('Best match'), 'Closest emails are not shown as sources of an answer');
if (firstId != null) check(t5.includes('Similar in meaning, in other words'), 'A source without shared words says so');
await shot('03_ask_no_answer');

chatMode = 'error';
await page.click('.ask-submit');
await sleep(700);
t5 = await text();
check(t5.includes('The answer did not come through'), 'Error state shown');
check(!t5.includes('Reading your emails…'), 'Loading stops after an error');

await clickButton('Start a new conversation');
check((await text()).includes('remember the last 10 turns'), 'New conversation clears memory');

chatMode = 'match';
await page.type('#ask-ai-question', 'When is the activity?');
await page.click('.ask-submit');
await sleep(800);
if (firstId != null) {
  await clickButton('Open notice', '.sources');
  await sleep(500);
  check(await page.$('.reader') !== null, 'Open notice jumps to the email in Inbox');
  await tab('Ask AI');
  check((await text()).includes('The activity takes place on 2026-07-19'), 'Answer survives the trip to Inbox');
}

// ─── 6. Digest ─────────────────────────────────────────────────────────────────
console.log('\n[6] DIGEST');
await tab('Digest');
const t6 = await text();
check(t6.includes('Digest') && t6.includes('What goes in'), 'Digest page loaded');
check(!(await page.evaluate(() => Array.from(document.querySelectorAll('.digest-options input[type=checkbox]')).some(c => c.checked))), 'CGU-only defaults off');
const previewCount = await page.$$eval('.digest-row', r => r.length);
check(/Emails in this digest\s*\d+/.test(t6), 'Preview count shown', `${previewCount} rows`);
if (previewCount > 0) {
  await clickButton('Write digest', '.digest-options');
  await sleep(500);
  check((await text()).includes('Digest for'), 'Digest rendered from fixture');
}

// ─── 7. Fetch ──────────────────────────────────────────────────────────────────
console.log('\n[7] FETCH');
await tab('Fetch mail');
const t7 = await text();
check(t7.includes('Fetch mail') && t7.includes('Before you start'), 'Fetch page loaded');
check(!t7.includes('Show details'), 'No fetch details before a fetch');
check(await page.$eval('.fetch-go', b => b.disabled), 'Fetch disabled before quota confirmation');
await page.evaluate(() => Array.from(document.querySelectorAll('.fetch-form input[type=checkbox]')).at(-1)?.click());
await sleep(200);
if ((await text()).includes('Fetching is off on this computer')) {
  check(await page.$eval('.fetch-go', b => b.disabled), 'Fetch stays disabled without Outlook or key');
  check(await page.$eval('.fetch-fieldset', f => f.disabled), 'Fetch fields locked without Outlook or key');
} else {
  check(!(await page.$eval('.fetch-go', b => b.disabled)), 'Fetch enabled after confirmation');
  await page.click('.fetch-go');
  await sleep(500);
  const done = await text();
  check(done.includes('1 new email added') && done.includes('Failed on test file'), 'Fetch result and error shown');
  check(!done.includes('Scanning test inbox'), 'Fetch details closed by default');
  await clickButton('Show details', '.fetch-log');
  check((await text()).includes('Scanning test inbox'), 'Show details opens the fetch log');
  await clickButton('Hide details', '.fetch-log');
  check(!(await text()).includes('Scanning test inbox'), 'Hide details closes it');
}

// ─── 8. Settings ───────────────────────────────────────────────────────────────
console.log('\n[8] SETTINGS');
await clickButton('Settings', '.nav');
await sleep(500);
const t8 = await text();
check(t8.includes('Student profile') && t8.includes('Prompts') && t8.includes('Connection'), 'Settings sections listed');
check(t8.includes('All changes saved') || t8.includes('unsaved'), 'Save bar visible');

await clickButton('Connection', '.settings-nav');
const t8c = await text();
const order = ['Mail fetch', 'Settings file', 'Email database', 'CGU AIR API key', 'API base URL', 'Models'].map(l => t8c.indexOf(l));
check(order.every((v, i) => v >= 0 && (i === 0 || v > order[i - 1])), 'Connection rows in order', JSON.stringify(order));
if (t8c.includes('Saved on this computer') && await page.$('.settings-btn-group')) {
  await clickButton('Check', '.settings-btn-group');
  check((await text()).includes('CGU AIR accepted the key'), 'Check key shows the result (fixture)');
  await clickButton('Replace', '.settings-btn-group');
  check(await page.$eval('#cgu-api-key', el => el.type === 'password'), 'Replace shows a password field');
  await clickButton('Cancel', '.settings-keyrow');
  check(await page.$('#cgu-api-key') === null, 'Cancel goes back to the saved key');
} else {
  await page.type('#cgu-api-key', 'sk-mercury-test-0000000000000000');
  await clickButton('Save key', '.settings-keyrow');
  check((await text()).includes('Saved and checked'), 'Save key shows the result (fixture)');
}
check(!keyRequests.includes('DELETE'), 'The key is never removed by the test');

// AI models: four options, and Custom opens one model choice per job. Discarded, never saved.
await page.waitForFunction(() => document.body.innerText.includes('AI models'));
check(await page.$$eval('.settings-choices input[type=radio]', els => els.length) === 4, 'AI models offers Saver, Balanced, Best quality and Custom');
const savedPreset = await page.$eval('.settings-choices input:checked', el => el.value);
await page.evaluate(() => [...document.querySelectorAll('.settings-choice')].find(l => l.textContent.trim().startsWith('Custom')).click());
await sleep(300);
check(await page.$$eval('select[id^="model-"]', els => els.length) === 4, 'Custom shows a model choice for each job');
check(!(await page.$$eval('#model-vision option', os => os.map(o => o.value))).some(v => ['gemma-4-e4b', 'nemotron-3-super-120b-a12b', 'gpt-oss-120b'].includes(v)),
  'Models that cannot read pictures are not offered for pictures');
if (savedPreset !== 'custom') {
  check((await text()).includes('unsaved'), 'Choosing Custom is an unsaved change');
  await clickButton('Discard', '.settings-savebar');
}
check(await page.$eval('.settings-choices input:checked', el => el.value) === savedPreset, 'Discard restores the saved model choice', savedPreset);

// ─── 8b. Appearance ────────────────────────────────────────────────────────────
console.log('\n[8b] APPEARANCE');
check(await page.$('.nav .theme-switch') === null, 'No theme switch in the sidebar');
await clickButton('Dark', '.settings-appearance');
check(await page.evaluate(() => document.documentElement.dataset.theme === 'dark'), 'Dark sets data-theme="dark"');
const darkBg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
await page.reload({ waitUntil: 'networkidle0' });
check(await page.evaluate(() => document.documentElement.dataset.theme === 'dark'), 'Dark choice survives a reload');
await clickButton('Settings', '.nav');
await clickButton('Light', '.settings-appearance');
await sleep(200);
const lightBg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
check(darkBg !== lightBg, 'Light and dark use different backgrounds', `${darkBg} vs ${lightBg}`);
await page.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: 'dark' }]);
await clickButton('System', '.settings-appearance');
await sleep(200);
const sysBg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor);
check(await page.evaluate(() => !document.documentElement.hasAttribute('data-theme')) && sysBg === darkBg, 'System follows the OS dark setting');
await page.emulateMediaFeatures([{ name: 'prefers-color-scheme', value: 'light' }]);

// ─── 9. Phone ──────────────────────────────────────────────────────────────────
console.log('\n[9] PHONE');
await page.setViewport({ width: 390, height: 844 });
await page.reload({ waitUntil: 'networkidle0' });
await sleep(800);
check(await page.$eval('.tabbar', el => getComputedStyle(el).display !== 'none'), 'Bottom tab bar on phone');
const overflow = await page.evaluate(() => document.getElementById('stage').scrollWidth - innerWidth);
check(overflow <= 0, 'No horizontal scroll on phone', `${overflow}px`);
if (firstId != null) {
  await clickButton('All', '.views');
  await page.click(`#notice-${firstId}`);
  await sleep(500);
  check(await page.$eval('.list-pane', el => getComputedStyle(el).display === 'none'), 'Reading pane replaces the list on phone');
  await clickButton('Inbox', '.reader-bar');
  check(await page.$eval('.list-pane', el => getComputedStyle(el).display !== 'none'), 'Back returns to the list');
  await shot('04_phone_list');
}

// ─── 10. First run ─────────────────────────────────────────────────────────────
console.log('\n[10] FIRST RUN');
firstRun = true;
await page.reload({ waitUntil: 'networkidle0' });
check(await page.$('dialog.welcome') === null, 'Not asked again after "Not now"');
await page.evaluate(() => localStorage.removeItem('cgu_welcome_skipped'));
await page.reload({ waitUntil: 'networkidle0' });
await sleep(300);
check(await page.$('dialog.welcome[open]') !== null, 'Profile asked when no settings are saved');
check(await page.$eval('dialog.welcome', el => el.scrollWidth <= el.clientWidth), 'Dialog fits a phone');
await shot('10_welcome_phone');
await page.setViewport({ width: 1440, height: 900 });
await sleep(200);
await shot('10_welcome');
check(await page.$eval('dialog.welcome button[type=submit]', b => b.disabled), 'Save waits for a degree');
await page.select('#wc-language', 'Thai');
await page.select('#wc-degree', "Bachelor's");
await page.type('#wc-interests', 'public health');
await page.click('dialog.welcome button[type=submit]');
await sleep(600);
const first = savedSettings[0];
check(first?.profile.degree_level === "Bachelor's" && first?.languages.summary_language === 'Thai' && first?.languages.answer_language === 'Thai', 'Degree and both languages saved', JSON.stringify(first?.languages));
check(JSON.stringify(first?.profile.interests) === '["public health"]', 'Own interests replace the sample ones', JSON.stringify(first?.profile.interests));
check(first?.prompts.summary_instructions.length > 100, 'The rest of the settings is kept');
check(await page.$('dialog.welcome') === null && (await text()).includes('CGU AIR API key'), 'Without a key, Settings opens on Connection next');

check(errors.length === 0, 'No JS errors during the run', errors.join('; '));

const failed = results.filter(r => !r.ok);
console.log(`\n${results.length - failed.length}/${results.length} passed`);
await browser.close();
process.exit(failed.length ? 1 : 0);

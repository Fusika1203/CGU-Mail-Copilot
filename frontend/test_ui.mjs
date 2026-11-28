// UI smoke test against the REAL backend (no mock data — the app now always talks
// to the live FastAPI server + SQLite database). Assertions are written to work
// with whatever data is actually in the database, instead of assuming a fixed
// mock dataset (the old version hardcoded "9 emails", which broke once the real
// database grew to 145+ emails).
//
// Deliberately does NOT call real Digest/Ask AI/Fetch endpoints. Ask AI requests
// are intercepted below and answered with deterministic fixtures, while Digest
// and Fetch buttons are not clicked. The script never spends CGU AIR quota or
// mutates Outlook/SQLite.
import puppeteer from 'puppeteer-core';
import { mkdir } from 'fs/promises';

const CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const BASE = 'http://localhost:5173';
const OUT = './test_screenshots';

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

const results = [];
function pass(label, detail='') { results.push({ ok: true, label, detail }); console.log(`  ✅ ${label}${detail ? ' — ' + detail : ''}`); }
function fail(label, detail='') { results.push({ ok: false, label, detail }); console.log(`  ❌ ${label}${detail ? ' — ' + detail : ''}`); }
function info(label, detail='') { console.log(`  ℹ️  ${label}${detail ? ' — ' + detail : ''}`); }

async function clickTab(text) {
  await page.evaluate((txt) => {
    const btn = Array.from(document.querySelectorAll('button')).find(b => b.textContent.trim().includes(txt));
    if (btn) btn.click();
  }, text);
  await new Promise(r => setTimeout(r, 700));
}

async function shot(name) {
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: false });
}

// ─── LOAD ────────────────────────────────────────────────────────────────────
console.log('\n[1] PAGE LOAD');
await page.goto(BASE, { waitUntil: 'networkidle0', timeout: 15000 });
await new Promise(r => setTimeout(r, 1500));

const rootHTML = await page.evaluate(() => document.getElementById('root')?.innerHTML?.length ?? 0);
rootHTML > 100 ? pass('React app rendered', `${rootHTML} chars in #root`) : fail('React app rendered', 'root is empty');
errors.length === 0 ? pass('No JS errors on load') : fail('JS errors on load', errors.join('; '));
await shot('01_load');

// ─── SIDEBAR ─────────────────────────────────────────────────────────────────
console.log('\n[2] SIDEBAR');
const sidebarText = await page.evaluate(() => document.querySelector('aside')?.textContent ?? '');
sidebarText.includes('CGU Mail Copilot') ? pass('Sidebar logo title') : fail('Sidebar logo title');
sidebarText.includes('FILTERS') ? pass('Sidebar filters section') : fail('Sidebar filters section');
sidebarText.includes('Keyword Search') ? pass('Keyword Search input') : fail('Keyword Search input');
sidebarText.includes('Priority Level') ? pass('Priority Level dropdown') : fail('Priority Level dropdown');
sidebarText.includes('Multilingual Copilot') ? pass('Multilingual Copilot card') : fail('Multilingual Copilot card');

// Read the REAL total email count from the DB instead of assuming a fixed number.
const totalEmailCount = await page.evaluate(() => {
  const spans = Array.from(document.querySelectorAll('aside span'));
  const label = spans.find(s => s.textContent.trim() === 'Total emails:');
  const value = label?.nextElementSibling?.textContent?.trim();
  return value ? Number(value) : null;
});
Number.isInteger(totalEmailCount)
  ? pass('Total emails count is a number', `${totalEmailCount} emails in database`)
  : fail('Could not read total emails count from sidebar');
if (totalEmailCount === 0) {
  info('Database is empty — data-dependent checks below will be skipped or lenient.');
}

// ─── INBOX ───────────────────────────────────────────────────────────────────
console.log('\n[3] INBOX TAB');
const heroText = await page.evaluate(() => document.body.innerText);
heroText.includes('CGU Mail Copilot') ? pass('Hero banner rendered') : fail('Hero banner missing');
// The alert bar shows one of two valid states depending on real data — both are correct.
(heroText.includes('Action Required') || heroText.includes('All clear'))
  ? pass('Alert bar shown (urgent-items or all-clear state)')
  : fail('Alert bar missing (neither urgent nor all-clear state found)');
const inboxTitleTypography = await page.evaluate(() => {
  const title = Array.from(document.querySelectorAll('h1')).find(h => h.textContent.trim() === 'CGU Mail Copilot');
  if (!title) return null;
  const style = getComputedStyle(title);
  return { size: style.fontSize, weight: style.fontWeight };
});
inboxTitleTypography?.size === '25px' && inboxTitleTypography.weight === '800'
  ? pass('Inbox page title typography is 25px/800')
  : fail('Inbox page title typography mismatch', JSON.stringify(inboxTitleTypography));

const metricValues = await page.evaluate(() =>
  Array.from(document.querySelectorAll('div')).filter(d => d.style.fontSize === '32px').map(d => d.textContent.trim())
);
metricValues.length >= 5 ? pass('5 metric cards rendered', `values: ${metricValues.join(', ')}`) : fail('Metric cards', `found ${metricValues.length}`);

const tableRows = await page.evaluate(() =>
  Array.from(document.querySelectorAll('div')).filter(d => d.style.cursor === 'pointer' && d.style.display === 'grid').length
);
if (totalEmailCount > 0) {
  tableRows > 0 ? pass(`Inbox table rows rendered: ${tableRows}`) : fail('Inbox table rows', 'expected at least 1 row with a non-empty database');
} else {
  tableRows === 0 ? pass('Inbox table empty (matches empty database)') : fail('Inbox table', `expected 0 rows, found ${tableRows}`);
}
await shot('03_inbox');

// ─── KEYWORD FILTER ───────────────────────────────────────────────────────────
if (tableRows > 0) {
  console.log('\n[4] SIDEBAR FILTER — keyword');
  await page.type('input[placeholder="Search keyword..."]', 'thesis');
  await new Promise(r => setTimeout(r, 500));
  const filteredRows = await page.evaluate(() =>
    Array.from(document.querySelectorAll('div')).filter(d => d.style.cursor === 'pointer' && d.style.display === 'grid').length
  );
  filteredRows <= tableRows
    ? pass(`Keyword filter narrows or keeps row count: ${tableRows} → ${filteredRows} rows`)
    : fail('Keyword filter increased row count unexpectedly', `${tableRows} → ${filteredRows}`);
  await shot('04_filter_thesis');

  // clear filter
  await page.evaluate(() => {
    const inp = document.querySelector('input[placeholder="Search keyword..."]');
    if (inp) { inp.value = ''; inp.dispatchEvent(new Event('input', { bubbles: true })); }
  });
  await new Promise(r => setTimeout(r, 400));
} else {
  console.log('\n[4] SIDEBAR FILTER — keyword (skipped, no rows to filter)');
}

// ─── EMAIL DETAIL ─────────────────────────────────────────────────────────────
if (tableRows > 0) {
  console.log('\n[5] EMAIL DETAIL');
  await page.evaluate(() => {
    const rows = Array.from(document.querySelectorAll('div')).filter(d => d.style.cursor === 'pointer' && d.style.display === 'grid');
    if (rows[0]) rows[0].click();
  });
  await new Promise(r => setTimeout(r, 700));

  const detailText = await page.evaluate(() => document.body.innerText);
  // Always-rendered sections (unconditional in EmailDetail.tsx).
  detailText.includes('BILINGUAL COPILOT SUMMARY') ? pass('Bilingual summary section') : fail('Bilingual summary missing');
  detailText.includes('CLASSIFICATION') ? pass('Classification panel') : fail('Classification panel missing');
  detailText.includes('ACTION NEEDED CHECKLIST') ? pass('Action checklist') : fail('Action checklist missing');
  // Conditionally-rendered sections — depend on the specific email's real data, so
  // they're informational rather than pass/fail (the first row may or may not have
  // a deadline / suggested next step / non-empty analysis fields).
  info('Deadline section present', detailText.includes('CALENDAR DEADLINE') ? 'yes' : 'no (email has no deadline)');
  info('Suggested next step present', detailText.includes('SUGGESTED NEXT STEP') ? 'yes' : 'no (email has no next step)');
  await shot('05_email_detail');

  // Toggle language EN
  await page.evaluate(() => {
    const buttons = Array.from(document.querySelectorAll('button'));
    const enBtn = buttons.find(b => b.textContent.includes('English (EN)'));
    if (enBtn) enBtn.click();
  });
  await new Promise(r => setTimeout(r, 400));
  const afterToggle = await page.evaluate(() => document.body.innerText);
  afterToggle.includes('English (EN)') ? pass('Summary language toggle works') : fail('Summary language toggle failed');
  await shot('05b_lang_toggle');

  // Mark action done — only meaningful if this email actually has a required action.
  const hasAction = await page.evaluate(() => {
    const buttons = Array.from(document.querySelectorAll('button'));
    return !!buttons.find(b => b.textContent.trim() === '✓ Mark as Done');
  });
  if (hasAction) {
    await page.evaluate(() => {
      const buttons = Array.from(document.querySelectorAll('button'));
      const markBtn = buttons.find(b => b.textContent.trim() === '✓ Mark as Done');
      if (markBtn) markBtn.click();
    });
    await new Promise(r => setTimeout(r, 400));
    const afterMark = await page.evaluate(() => document.body.innerText);
    afterMark.includes('No Action Required / Finished') ? pass('"Mark as Done" button works') : fail('"Mark as Done" did not toggle');
    await shot('05c_mark_done');
  } else {
    info('"Mark as Done" skipped', 'first email has no required action');
  }
} else {
  console.log('\n[5] EMAIL DETAIL (skipped, no rows to select)');
}

// ─── ASK AI ───────────────────────────────────────────────────────────────────
// Ask requests are intercepted and mocked so success, no-match, history, source
// evidence and timeout UX can be exercised without calling CGU AIR.
console.log('\n[6] ASK AI TAB');
await clickTab('Ask AI');
const askText = await page.evaluate(() => document.body.innerText);
askText.includes('Ask CGU Mail Copilot') ? pass('Ask AI page loaded') : fail('Ask AI page missing');
askText.includes('ANSWER LANGUAGE') ? pass('Answer language selector') : fail('Answer language selector missing');
askText.includes('MAXIMUM SOURCES') ? pass('Maximum sources slider') : fail('Maximum sources slider missing');
const sourceLimitSettings = await page.evaluate(() => ({
  value: document.querySelector('#ask-ai-source-limit')?.value,
  hasGuidance: document.body.innerText.includes('More sources can improve context'),
}));
sourceLimitSettings.value === '10' && sourceLimitSettings.hasGuidance
  ? pass('Ask AI defaults to 10 sources with token guidance')
  : fail('Ask AI source default or token guidance mismatch', JSON.stringify(sourceLimitSettings));
askText.includes('Conversation Context') ? pass('Context info card') : fail('Context card missing');
const askQuestionLimit = await page.evaluate(() => document.querySelector('#ask-ai-question')?.maxLength);
askQuestionLimit === 1000 ? pass('Ask AI question input is capped at 1000 characters') : fail('Ask AI question input limit mismatch', String(askQuestionLimit));
const askTitleTypography = await page.evaluate(() => {
  const title = Array.from(document.querySelectorAll('h2')).find(h => h.textContent.includes('Ask CGU Mail Copilot'));
  if (!title) return null;
  const style = getComputedStyle(title);
  return { size: style.fontSize, weight: style.fontWeight };
});
askTitleTypography?.size === '25px' && askTitleTypography.weight === '800'
  ? pass('Ask AI page title typography is 25px/800')
  : fail('Ask AI page title typography mismatch', JSON.stringify(askTitleTypography));
const askFormTypography = await page.evaluate(() => {
  const language = document.querySelector('#ask-ai-language');
  const suggestion = document.querySelector('#ask-ai-suggestions');
  const prompt = document.querySelector('.ask-ai-quick-prompts button');
  const question = document.querySelector('textarea');
  if (!language || !suggestion || !prompt || !question) return null;
  return {
    language: getComputedStyle(language).fontSize,
    suggestion: getComputedStyle(suggestion).fontSize,
    prompt: getComputedStyle(prompt).fontSize,
    question: getComputedStyle(question).fontSize,
  };
});
JSON.stringify(askFormTypography) === JSON.stringify({ language: '14px', suggestion: '14px', prompt: '11px', question: '14px' })
  ? pass('Ask AI desktop form typography matches hierarchy')
  : fail('Ask AI desktop form typography mismatch', JSON.stringify(askFormTypography));
askText.includes(`${totalEmailCount} emails available`)
  ? pass('Email count in context card matches database', `${totalEmailCount} emails available`)
  : fail('Email count in context card does not match database total');

const btnDisabledBeforeTyping = await page.evaluate(() => {
  const btns = Array.from(document.querySelectorAll('button'));
  const askBtn = btns.find(b => b.textContent.includes('Ask CGU Mail Copilot'));
  return askBtn ? askBtn.disabled : null;
});
btnDisabledBeforeTyping === true ? pass('Ask button disabled with empty question') : fail('Ask button not disabled when empty', `disabled=${btnDisabledBeforeTyping}`);

await page.type('textarea', 'Are there any emails with a deadline this week?');
await new Promise(r => setTimeout(r, 300));
const btnEnabled = await page.evaluate(() => {
  const btns = Array.from(document.querySelectorAll('button'));
  const askBtn = btns.find(b => b.textContent.includes('Ask CGU Mail Copilot'));
  return askBtn ? !askBtn.disabled : false;
});
btnEnabled ? pass('Ask button enabled when question typed') : fail('Ask button still disabled');

const apiEmails = await page.evaluate(async () => {
  const response = await fetch('/api/emails');
  return response.ok ? response.json() : [];
});
const mockSourceId = apiEmails.find(e => e.id === 158)?.id ?? apiEmails[0]?.id;
let chatMockMode = 'success';
const chatRequests = [];
await page.setRequestInterception(true);
page.on('request', async request => {
  if (!request.url().includes('/api/chat')) {
    await request.continue();
    return;
  }
  try { chatRequests.push(JSON.parse(request.postData() || '{}')); } catch { chatRequests.push({}); }
  await new Promise(resolve => setTimeout(resolve, 180));
  if (chatMockMode === 'timeout') {
    await request.respond({
      status: 504,
      contentType: 'application/json',
      body: JSON.stringify({ detail: 'CGU AIR timed out while answering. Please retry.' }),
    });
    return;
  }
  if (chatMockMode === 'no_match') {
    await request.respond({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify({
        answer: 'No sufficiently relevant saved email was found.',
        email_ids_used: [],
        retrieval_status: 'no_match',
        retrieval: [],
      }),
    });
    return;
  }
  await request.respond({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({
      answer: `The activity takes place on 2026-07-19. [Email #${mockSourceId}]`,
      email_ids_used: mockSourceId ? [mockSourceId] : [],
      retrieval_status: 'matched',
      retrieval: mockSourceId ? [{
        email_id: mockSourceId,
        score: 42.5,
        matched_terms: ['07-19', 'campus', 'disinfection'],
        matched_fields: ['subject_en', 'deadline'],
      }] : [],
    }),
  });
});

// Success + visible loading state.
await page.evaluate(() => {
  const button = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('Ask CGU Mail Copilot'));
  button?.click();
});
await new Promise(resolve => setTimeout(resolve, 40));
const loadingShown = await page.evaluate(() => document.body.innerText.includes('Finding grounded sources'));
loadingShown ? pass('Ask AI loading state') : fail('Ask AI loading state missing');
await page.waitForFunction(() => document.body.innerText.includes('Copilot Solution Answer'), { timeout: 5000 });
const askSuccessText = await page.evaluate(() => document.body.innerText);
askSuccessText.includes('The activity takes place on 2026-07-19') ? pass('Ask AI success answer') : fail('Ask AI success answer missing');
askSuccessText.includes('processed by CGU AIR') ? pass('Matched response status') : fail('Matched response status missing');
chatRequests[0]?.top_k === 10 ? pass('Context size submitted to API') : fail('Wrong context size submitted', JSON.stringify(chatRequests[0]));
// The page starts with the default answer language from Settings.
const expectedLanguage = await page.evaluate(async () => (await (await fetch('/api/settings')).json()).settings.languages.answer_language);
chatRequests[0]?.language === expectedLanguage ? pass('Answer language submitted to API') : fail('Wrong answer language submitted', `${chatRequests[0]?.language} != ${expectedLanguage}`);
if (mockSourceId) {
  askSuccessText.includes('WHY THIS MATCHED') ? pass('Retrieved source table rendered') : fail('Retrieved source table missing');
  askSuccessText.includes('Primary match') ? pass('Human-readable relevance rendered') : fail('Human-readable relevance missing');
  askSuccessText.includes('English subject · Important date') ? pass('Why matched fields rendered') : fail('Why matched fields missing');
  await page.click('.ask-ai-citation');
  const citationHighlight = await page.evaluate(() => document.querySelector('.ask-ai-source-highlighted')?.id === `ask-ai-source-${window.__mockSourceId ?? ''}` || !!document.querySelector('.ask-ai-source-highlighted'));
  citationHighlight ? pass('Citation jumps to highlighted source') : fail('Citation did not highlight source');
} else {
  info('Source-card assertions skipped', 'database has no source email to map');
}
await shot('06a_ask_ai_mock_success');

// No-match response, and verify the previous turn is sent as bounded history.
chatMockMode = 'no_match';
await page.click('textarea');
await page.keyboard.type('zzzxxyy completely unknown topic');
await page.evaluate(() => {
  const button = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('Ask CGU Mail Copilot'));
  button?.click();
});
await page.waitForFunction(() => document.body.innerText.includes('No sufficiently relevant saved email'), { timeout: 5000 });
const noMatchText = await page.evaluate(() => document.body.innerText);
noMatchText.includes('No sufficiently relevant saved email was found.')
  ? pass('No-match explanation rendered')
  : fail('No-match explanation missing');
chatRequests[1]?.history?.length === 2 ? pass('Conversation history sent on follow-up') : fail('Conversation history missing', JSON.stringify(chatRequests[1]));
noMatchText.includes('Earlier conversation') ? pass('Conversation timeline rendered') : fail('Conversation timeline missing');

// Timeout error is distinct from no-match and never leaves loading stuck.
chatMockMode = 'timeout';
await page.click('textarea');
await page.keyboard.down('Control');
await page.keyboard.press('A');
await page.keyboard.up('Control');
await page.keyboard.type('retry this question');
await page.evaluate(() => {
  const button = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('Ask CGU Mail Copilot'));
  button?.click();
});
await page.waitForFunction(() => document.body.innerText.includes('CGU AIR timed out while answering'), { timeout: 5000 });
const timeoutText = await page.evaluate(() => document.body.innerText);
timeoutText.includes('We could not complete this request') ? pass('Timeout/error status rendered') : fail('Timeout/error status missing');
timeoutText.includes('Finding grounded sources') ? fail('Loading stuck after timeout') : pass('Loading stops after timeout');

// Clear conversation resets remembered successful/no-match turns.
await page.evaluate(() => {
  const button = Array.from(document.querySelectorAll('button')).find(b => b.textContent.trim() === 'Clear');
  button?.click();
});
const clearedText = await page.evaluate(() => document.body.innerText);
clearedText.includes('0 turns remembered') ? pass('Clear conversation resets history') : fail('Clear conversation did not reset history');
await shot('06b_ask_ai_mock_states');

// Ask AI switches to a single-column layout when the available desktop window is narrow.
await page.setViewport({ width: 900, height: 900 });
await new Promise(resolve => setTimeout(resolve, 300));
const responsiveLayout = await page.evaluate(() => {
  const [composer, context] = Array.from(document.querySelectorAll('.ask-ai-layout > *'));
  if (!composer || !context) return false;
  return context.getBoundingClientRect().top > composer.getBoundingClientRect().top;
});
responsiveLayout ? pass('Ask AI responsive single-column layout') : fail('Ask AI did not stack on narrow desktop window');
await shot('06c_ask_ai_narrow');
await page.setViewport({ width: 1440, height: 900 });
await new Promise(resolve => setTimeout(resolve, 200));

// At a half-width desktop window, the app shell is still desktop-sized but the
// Ask AI content pane is compact. Controls must use the compact typography
// without relying on the global viewport breakpoint.
await page.setViewport({ width: 1040, height: 900 });
await new Promise(resolve => setTimeout(resolve, 200));
const compactAskTypography = await page.evaluate(() => {
  const select = document.querySelector('#ask-ai-language');
  const prompt = document.querySelector('.ask-ai-quick-prompts button');
  const settings = document.querySelector('.ask-ai-settings');
  if (!select || !prompt || !settings) return null;
  return {
    selectSize: getComputedStyle(select).fontSize,
    promptSize: getComputedStyle(prompt).fontSize,
    settingsOverflow: settings.scrollWidth > settings.clientWidth,
  };
});
compactAskTypography?.selectSize === '12px' && compactAskTypography.promptSize === '9px' && !compactAskTypography.settingsOverflow
  ? pass('Ask AI compact-pane typography and controls')
  : fail('Ask AI compact-pane typography or controls mismatch', JSON.stringify(compactAskTypography));
await shot('06d_ask_ai_compact_pane');
await page.setViewport({ width: 1440, height: 900 });
await new Promise(resolve => setTimeout(resolve, 200));

// Source cards can take the user directly to the selected Inbox email.
chatMockMode = 'success';
await page.evaluate(() => {
  const textarea = document.querySelector('textarea');
  textarea?.focus();
});
await page.keyboard.down('Control');
await page.keyboard.press('A');
await page.keyboard.up('Control');
await page.keyboard.type('open a matched source');
await page.evaluate(() => {
  const button = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('Ask CGU Mail Copilot'));
  button?.click();
});
await page.waitForFunction(() => document.body.innerText.includes('Open in Inbox'), { timeout: 5000 });
await page.evaluate(() => {
  const button = Array.from(document.querySelectorAll('button')).find(b => b.textContent.trim() === 'Open in Inbox');
  button?.click();
});
await page.waitForFunction(() => document.body.innerText.includes('BILINGUAL COPILOT SUMMARY'), { timeout: 5000 });
const openedFromSource = await page.evaluate(() => document.body.innerText.includes('BILINGUAL COPILOT SUMMARY'));
openedFromSource ? pass('Source card opens the selected Inbox email') : fail('Source card did not open Inbox detail');
await clickTab('Ask AI');
const retainedAnswer = await page.evaluate(() => document.body.innerText.includes('The activity takes place on 2026-07-19'));
retainedAnswer ? pass('Ask AI answer persists after opening a source in Inbox') : fail('Ask AI answer was lost after opening a source in Inbox');
const retainedQuestion = await page.evaluate(() => document.querySelector('.ask-ai-question-recap')?.textContent?.includes('open a matched source'));
retainedQuestion ? pass('Ask AI result identifies the question after returning from Inbox') : fail('Ask AI result question was not retained after opening a source');
await page.evaluate(() => {
  const button = Array.from(document.querySelectorAll('button')).find(b => b.textContent.trim() === 'Ask another question');
  button?.click();
});
const anotherQuestionReady = await page.evaluate(() => document.activeElement?.id === 'ask-ai-question' && document.querySelector('textarea')?.value === '');
anotherQuestionReady ? pass('Ask another question keeps evidence and focuses a fresh input') : fail('Ask another question did not prepare a fresh input');

// ─── DIGEST ───────────────────────────────────────────────────────────────────
// Note: does NOT click "Generate Digest" — that would fire a real CGU AIR LLM
// call. Only verifies the filter UI renders and reflects real data counts.
console.log('\n[7] DIGEST TAB');
await clickTab('Digest');
const digestText = await page.evaluate(() => document.body.innerText);
digestText.includes('Digest Compiler') ? pass('Digest page loaded') : fail('Digest page missing');
const digestTitleTypography = await page.evaluate(() => {
  const title = Array.from(document.querySelectorAll('h2')).find(h => h.textContent.includes('Digest Compiler'));
  if (!title) return null;
  const style = getComputedStyle(title);
  return { size: style.fontSize, weight: style.fontWeight };
});
digestTitleTypography?.size === '25px' && digestTitleTypography.weight === '800'
  ? pass('Digest page title typography is 25px/800')
  : fail('Digest page title typography mismatch', JSON.stringify(digestTitleTypography));
digestText.includes('DIGEST COMPILATION FILTER SETTINGS') ? pass('Filter settings section') : fail('Filter settings missing');
const digestCguUnchecked = await page.evaluate(() => {
  const checkbox = Array.from(document.querySelectorAll('input[type="checkbox"]'))
    .find(input => input.closest('label')?.textContent?.toLowerCase().includes('cgu only'));
  return checkbox ? !checkbox.checked : null;
});
digestCguUnchecked === true ? pass('Digest CGU-only filter defaults off') : fail('Digest CGU-only filter default is not off');
digestText.includes('PREVIEW EMAIL LIST') ? pass('Preview collapsible') : fail('Preview collapsible missing');
/\(\d+ ITEMS TO BE PROCESSED\)/.test(digestText)
  ? pass('Preview item count rendered', digestText.match(/\(\d+ ITEMS TO BE PROCESSED\)/)[0])
  : fail('Preview item count missing or malformed');
await shot('07_digest_filters');

// ─── FETCH ────────────────────────────────────────────────────────────────────
// Note: does NOT click "Fetch new emails" — that would call live Outlook + the
// real CGU AIR API and write new rows into the real database. Only verifies the
// static UI and the confirmation-checkbox gating logic.
console.log('\n[8] FETCH TAB');
await clickTab('Fetch');
const fetchText = await page.evaluate(() => document.body.innerText);
fetchText.includes('Sync Incoming Emails') ? pass('Fetch page loaded') : fail('Fetch page missing');
const fetchTitleTypography = await page.evaluate(() => {
  const title = Array.from(document.querySelectorAll('h2')).find(h => h.textContent.includes('Sync Incoming Emails'));
  if (!title) return null;
  const style = getComputedStyle(title);
  return { size: style.fontSize, weight: style.fontWeight };
});
fetchTitleTypography?.size === '25px' && fetchTitleTypography.weight === '800'
  ? pass('Fetch page title typography is 25px/800')
  : fail('Fetch page title typography mismatch', JSON.stringify(fetchTitleTypography));
fetchText.includes('API Gateway Notice') ? pass('API warning shown') : fail('API warning missing');
fetchText.includes('LIVE SYNCHRONIZATION LOGS') ? pass('Terminal log panel') : fail('Terminal log missing');
fetchText.includes('Logs are currently empty') ? pass('Logs empty on init') : fail('Unexpected log state');
const fetchCguUnchecked = await page.evaluate(() => {
  const checkbox = Array.from(document.querySelectorAll('input[type="checkbox"]'))
    .find(input => input.closest('label')?.textContent?.toLowerCase().includes('cgu domains only'));
  return checkbox ? !checkbox.checked : null;
});
fetchCguUnchecked === true ? pass('Fetch CGU-domain filter defaults off') : fail('Fetch CGU-domain filter default is not off');

const fetchBtnDisabled = await page.evaluate(() => {
  const btn = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('Fetch new emails'));
  return btn ? btn.disabled : null;
});
fetchBtnDisabled === true ? pass('Fetch button disabled before confirmation') : fail('Fetch button not disabled', `disabled=${fetchBtnDisabled}`);
await shot('08a_fetch_before_confirm');

// Check the confirmation checkbox
await page.evaluate(() => {
  const checkboxes = document.querySelectorAll('input[type="checkbox"]');
  for (const cb of checkboxes) {
    if (cb.closest('label')?.textContent.includes('Confirmation')) { cb.click(); return; }
  }
});
await new Promise(r => setTimeout(r, 300));

const fetchBtnAfter = await page.evaluate(() => {
  const btn = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('Fetch new emails'));
  return btn ? btn.disabled : null;
});
fetchBtnAfter === false ? pass('Fetch button enabled after confirmation') : fail('Fetch button still disabled after confirm', `disabled=${fetchBtnAfter}`);
await shot('08b_fetch_confirmed');

// ─── SUMMARY ─────────────────────────────────────────────────────────────────
await browser.close();

console.log('\n═'.repeat(46));
console.log(' FRONTEND TEST SUMMARY');
console.log('═'.repeat(46));
const passed = results.filter(r => r.ok).length;
const failed = results.filter(r => !r.ok).length;
results.forEach(r => console.log(`  ${r.ok ? '✅' : '❌'} ${r.label}${r.detail ? ' — ' + r.detail : ''}`));
console.log(`\n  PASSED: ${passed}  |  FAILED: ${failed}  |  TOTAL: ${results.length}`);
if (failed === 0) console.log('  🎉 ALL CHECKS PASSED');
process.exit(failed === 0 ? 0 : 1);

// Shared helpers for the notice-board UI: priority and type metadata, deadline
// parsing into board lanes, and small text utilities used by several pages.
import type { DeadlineCheck, Email, EmailType, Priority } from '../types';

export const PRIORITIES: Priority[] = ['High', 'Medium', 'Low'];

export const PRIORITY_META: Record<Priority, { label: string; hint: string }> = {
  High:   { label: 'High',   hint: 'Act on this soon' },
  Medium: { label: 'Medium', hint: 'Worth a look this week' },
  Low:    { label: 'Low',    hint: 'For reference' },
};

export type TypeGroup = 'academic' | 'money' | 'admin' | 'career' | 'other';

export const TYPE_META: Record<EmailType, { label: string; group: TypeGroup }> = {
  course:       { label: 'Course',      group: 'academic' },
  thesis:       { label: 'Thesis',      group: 'academic' },
  research:     { label: 'Research',    group: 'academic' },
  lab:          { label: 'Lab',         group: 'academic' },
  scholarship:  { label: 'Scholarship', group: 'money' },
  awards:       { label: 'Awards',      group: 'money' },
  admin:        { label: 'Admin',       group: 'admin' },
  'visa-arc':   { label: 'Visa / ARC',  group: 'admin' },
  internship:   { label: 'Internship',  group: 'career' },
  event:        { label: 'Event',       group: 'career' },
  other:        { label: 'Other',       group: 'other' },
};

export const EMAIL_TYPES = Object.keys(TYPE_META) as EmailType[];

/** Convert Chinese-style dates to YYYY-MM-DD: ROC years (115年12月15日, 民國115年…) get +1911,
 *  4-digit years (2026年12月15日) are already Gregorian. The lookbehind stops a 4-digit year
 *  from being read as its last 3 digits (2026年 used to become 21937). */
export function convertRoc(text: string): string {
  return text.replace(/(?<!\d)(\d{2,4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日/g, (_, y: string, m: string, d: string) => {
    const year = y.length === 4 ? parseInt(y) : parseInt(y) + 1911;
    return `${year}-${m.padStart(2, '0')}-${d.padStart(2, '0')}`;
  });
}

/** One item per line; strips leading "- " / "• " bullets. */
export function splitItems(text: string): string[] {
  return text.split('\n').map(line => line.replace(/^\s*[-•]\s*/, '').trim()).filter(Boolean);
}

export function cleanSenderEmail(raw: string): string {
  const match = raw.match(/[\w.+%-]+@[\w.-]+\.[a-z]{2,}/i);
  return match ? match[0] : '';
}

// The prompt asks for the English phrase, but older summaries (and a model that ignores
// the rule) may write it in the reading language. Mirror of NO_ACTION in backend/routers/digest.py.
const NO_ACTION = new Set([
  'no action required', 'no action needed',
  '不需要採取行動', '不需要採取任何行動', '無需採取行動', '無需採取任何行動', '無需行動', '不需採取行動',
  'không cần hành động', 'không yêu cầu hành động',
  'ไม่ต้องดำเนินการ', 'ไม่ต้องดำเนินการใดๆ', 'ไม่จำเป็นต้องดำเนินการ',
]);
const normalize = (v: string) => v.trim().toLowerCase().replace(/[.。!！]+$/, '').trim();

/** True for an empty value or any spelling of "No action required". */
export function isNoAction(v: string | null | undefined): boolean {
  const n = normalize(v ?? '');
  return n === '' || NO_ACTION.has(n);
}

// The model also writes "nothing to do" as a sentence ("No required action. Registration is
// optional.", "No mandatory action; if interested, ...", "No action required because ...", "Optional: register ..."). Only the to-do check
// matches how the text starts: isEmptyValue must keep showing a next step like "Optional: ...".
// Mirror of NO_ACTION_START in backend/routers/digest.py.
const NO_ACTION_START = /^(no (required |mandatory )?actions?\b|none\b|n\/a\b|not specified\b|optional\b)/i;

/** Whether the email asks the student to do something. Reads the English copy first. */
export function requiresAction(email: Pick<Email, 'requiredActions' | 'requiredActionsEN'>): boolean {
  const v = (email.requiredActionsEN || email.requiredActions || '').trim();
  return !isNoAction(v) && !NO_ACTION_START.test(v);
}

const EMPTY_VALUES = new Set(['', 'not specified', 'none', 'n/a']);
export function isEmptyValue(v: string | null | undefined): boolean {
  return !v || EMPTY_VALUES.has(v.trim().toLowerCase()) || isNoAction(v);
}

// ── Dates ─────────────────────────────────────────────────────────────────────

const DAY = 86_400_000;

function startOfDay(d: Date): number {
  return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
}

function parseYmd(s: string): number {
  const [y, m, d] = s.split('-').map(Number);
  return new Date(y, m - 1, d).getTime();
}

export interface Due {
  /** YYYY-MM-DD of the date that matters now. */
  iso: string;
  /** Whole days from today; negative when past. */
  days: number;
  /** How many dates the notice mentions. */
  count: number;
}

/** The deadline text that is current: a later correction's date replaces this email's own. */
export function currentDeadline(email: Email): string | null {
  return email.supersededBy != null && !isEmptyValue(email.latestDeadline) ? email.latestDeadline : email.deadline;
}

/** The date that matters on a notice: the first one still ahead in the order written, else the
 *  last one passed. Written order, not earliest: the summary puts the main date first, and a side
 *  date ("link sent on 2026-12-13" for a 2026-12-14 event) must not become the badge. */
export function dueOf(email: Email, today = new Date()): Due | null {
  const deadline = currentDeadline(email);
  if (isEmptyValue(deadline)) return null;
  const dates = [...new Set(convertRoc(deadline ?? '').match(/\d{4}-\d{2}-\d{2}/g) ?? [])];
  if (dates.length === 0) return null;
  const t0 = startOfDay(today);
  const upcoming = dates.find(d => parseYmd(d) >= t0);
  const iso = upcoming ?? dates.reduce((a, b) => (a > b ? a : b));
  return { iso, days: Math.round((parseYmd(iso) - t0) / DAY), count: dates.length };
}

/** The check of the date on the card. None for an older email, and none when a later email
 *  changed the deadline: that date comes from the other email, whose own card shows its check. */
export function checkOf(email: Pick<Email, 'deadlineCheck' | 'supersededBy'>, due: Due | null): DeadlineCheck | null {
  if (!due || email.supersededBy != null) return null;
  return email.deadlineCheck.find(c => c.date === due.iso) ?? null;
}

export function dueLabel(due: Due): string {
  if (due.days === 0) return 'Today';
  if (due.days === 1) return 'Tomorrow';
  if (due.days > 1) return `in ${due.days} days`;
  if (due.days === -1) return 'Yesterday';
  return `${-due.days} days ago`;
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

/** "Dec 15" plus weekday, for the removal slip. */
export function shortDate(iso: string): { day: string; weekday: string; year: string } {
  const t = new Date(parseYmd(iso));
  return { day: `${MONTHS[t.getMonth()]} ${t.getDate()}`, weekday: WEEKDAYS[t.getDay()], year: String(t.getFullYear()) };
}

/** Received time as "Nov 27, 09:12"; falls back to the raw string. */
export function receivedLabel(ts: string): string {
  const d = new Date(ts.replace(' ', 'T').replace(/(\.\d{3})\d+/, '$1'));
  if (isNaN(d.getTime())) return ts.slice(0, 16);
  return `${MONTHS[d.getMonth()]} ${d.getDate()}, ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

export function receivedIso(ts: string): string {
  const d = new Date(ts.replace(' ', 'T').replace(/(\.\d{3})\d+/, '$1'));
  if (isNaN(d.getTime())) return ts.slice(0, 16);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
}

// ── Lanes ─────────────────────────────────────────────────────────────────────

export type LaneId = 'week' | 'missed' | 'later' | 'done';

export const LANES: { id: LaneId; title: string; empty: string }[] = [
  { id: 'week',    title: 'This week', empty: 'Nothing to start this week.' },
  { id: 'missed',  title: 'Missed',    empty: 'No missed deadlines.' },
  { id: 'later',   title: 'Later',     empty: 'Nothing later or undated.' },
  { id: 'done',    title: 'Done',      empty: 'Emails you mark done appear here.' },
];

/** Days before a deadline an email joins "This week": High-priority steps (letters,
 *  documents) take longer to gather, so they surface three weeks ahead. */
export function startWithin(email: Email): number {
  return email.priority === 'High' ? 21 : 7;
}

/** Days an urgent email without a date stays in "This week". It can never become overdue, so
 *  without a limit every old one would stay there until marked done. */
const UNDATED_DAYS = 14;

function receivedWithin(email: Email, days: number, today: Date): boolean {
  const t = new Date(email.receivedTime.replace(' ', 'T').replace(/(\.\d{3})\d+/, '$1'));
  return !isNaN(t.getTime()) && Math.round((startOfDay(today) - startOfDay(t)) / DAY) <= days;
}

const PRIORITY_RANK: Record<Priority, number> = { High: 0, Medium: 1, Low: 2 };

export function laneOf(email: Email, done: boolean, today = new Date()): LaneId {
  if (done) return 'done';
  const due = dueOf(email, today);
  // For-information emails sit with "Later": "This week" and the badge only count things
  // the student can act on and mark done.
  if (!requiresAction(email)) return 'later';
  // An urgent task without a date must be seen while it is new, then it moves to "Later".
  if (!due) return email.priority === 'High' && receivedWithin(email, UNDATED_DAYS, today) ? 'week' : 'later';
  // A passed deadline that still asks for action is "Missed": its own calm place with a
  // recovery path, so "This week" only holds things that can still be done on time.
  if (due.days < 0) return 'missed';
  return due.days <= startWithin(email) ? 'week' : 'later';
}

/** Latest received first; emails without a received time go last. */
export function sortByNewest(a: Email, b: Email): number {
  return b.receivedTime.localeCompare(a.receivedTime) || b.id - a.id;
}

/** What can still be done first: dates ahead (soonest first), then undated emails, then passed
 *  dates (most recent first), so a deadline from months ago never sits on top. */
export function sortByDue(a: Email, b: Email, today = new Date()): number {
  const da = dueOf(a, today)?.days;
  const db = dueOf(b, today)?.days;
  const group = (d: number | undefined) => (d === undefined ? 1 : d >= 0 ? 0 : 2);
  const g = group(da) - group(db);
  if (g) return g;
  const days = da === undefined || db === undefined ? 0 : da >= 0 ? da - db : db - da;
  return days || PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority] || sortByNewest(a, b);
}

// ── Text ──────────────────────────────────────────────────────────────────────

/** Split text into plain strings and URLs so links can be rendered as anchors. */
export function linkParts(text: string): { text: string; href?: string }[] {
  const parts: { text: string; href?: string }[] = [];
  const re = /https?:\/\/[^\s)）,，。]+/g;
  let last = 0;
  for (const m of text.matchAll(re)) {
    if (m.index! > last) parts.push({ text: text.slice(last, m.index) });
    parts.push({ text: m[0], href: m[0] });
    last = m.index! + m[0].length;
  }
  if (last < text.length) parts.push({ text: text.slice(last) });
  return parts;
}

export const LANGUAGE_OPTIONS: { label: string; api: string; code: string }[] = [
  { label: 'Tiếng Việt', api: 'Vietnamese', code: 'VI' },
  { label: 'English', api: 'English', code: 'EN' },
  { label: '中文（繁體）', api: 'Traditional Chinese', code: 'ZH' },
  { label: '日本語', api: 'Japanese', code: 'JA' },
  { label: '한국어', api: 'Korean', code: 'KO' },
  { label: 'ภาษาไทย', api: 'Thai', code: 'TH' },
  { label: 'Bahasa Indonesia', api: 'Indonesian', code: 'ID' },
  { label: 'Français', api: 'French', code: 'FR' },
  { label: 'Deutsch', api: 'German', code: 'DE' },
  { label: 'हिन्दी', api: 'Hindi', code: 'HI' },
];

export function languageLabel(api: string): string {
  return LANGUAGE_OPTIONS.find(l => l.api === api)?.label ?? api;
}

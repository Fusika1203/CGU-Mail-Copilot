// Digest email selection — the frontend mirror of backend/routers/digest.py
// `_select_emails`. Preview and the request must select the SAME emails in the
// SAME order as the backend, so this logic is kept pure and separate (and unit-
// testable) rather than inlined in the component.
import type { Email, Priority, EmailType } from '../types';

// Rolling window length in days per range label (null = no date filter).
// Must match RANGE_DAYS in backend/routers/digest.py.
export const RANGE_DAYS: Record<string, number | null> = {
  Today: 1,
  'Last 3 days': 3,
  'Last 7 days': 7,
  'Last 30 days': 30,
  All: null,
};

// Hard cap on emails per digest — must match DIGEST_MAX_EMAILS in the backend.
export const DIGEST_CAP = 20;

const PRIORITY_RANK: Record<string, number> = { high: 0, medium: 1, low: 2, unknown: 3 };
const CGU_KEYWORDS = ['cgu.edu.tw', 'chang gung', '長庚'];

/** Parse an Outlook received_time string to epoch ms, tolerant of the real
 *  SQLite format (`2026-06-26 18:33:43.674000+00:00`), a trailing Z, and
 *  6-digit microseconds that JS Date does not accept natively. Returns null
 *  when unparseable. */
export function parseReceived(s: string): number | null {
  if (!s) return null;
  // space→T, and trim sub-millisecond digits (JS only understands milliseconds)
  const iso = s.trim().replace(' ', 'T').replace(/(\.\d{3})\d+/, '$1');
  const ms = Date.parse(iso);
  return Number.isNaN(ms) ? null : ms;
}

export interface DigestSelectionOptions {
  rangeApi: string;                 // backend range label, e.g. "Last 7 days" | "All"
  cguOnly: boolean;
  priorities: Priority[];
  emailTypes: EmailType[];
  includeLowPriority: boolean;
  maxEmails: number;
  now?: number;                     // epoch ms, injectable for tests
}

/** Emails passing every filter EXCEPT the priority sort and the cap — i.e. the
 *  "how many match" set. Order is preserved from the input (newest-first). */
export function matchEmails(emails: Email[], opts: DigestSelectionOptions): Email[] {
  const now = opts.now ?? Date.now();
  const days = RANGE_DAYS[opts.rangeApi] ?? null;
  const priSet = new Set(opts.priorities);
  const typeSet = new Set(opts.emailTypes);

  return emails.filter(e => {
    // date range — exclude (not silently keep) when a bounded range can't verify the date
    if (days !== null) {
      const ms = parseReceived(e.receivedTime);
      if (ms === null || (now - ms) > days * 86400000) return false;
    }
    if (opts.cguOnly) {
      const combined = [e.senderEmail, e.senderName, e.subject, e.originalBody].join(' ').toLowerCase();
      if (!CGU_KEYWORDS.some(k => combined.includes(k))) return false;
    }
    if (priSet.size > 0) {
      if (!priSet.has(e.priority)) return false;
    } else if (!opts.includeLowPriority && e.priority === 'Low') {
      return false;
    }
    if (typeSet.size > 0 && !typeSet.has(e.emailType)) return false;
    return true;
  });
}

/** The exact ordered, capped list the backend will process: matched emails
 *  sorted High→Medium→Low (stable, so newest-first within a priority is kept
 *  from the newest-first input) then capped at min(maxEmails, DIGEST_CAP). */
export function selectForDigest(emails: Email[], opts: DigestSelectionOptions): Email[] {
  const matched = matchEmails(emails, opts);
  const sorted = [...matched].sort(
    (a, b) => (PRIORITY_RANK[a.priority.toLowerCase()] ?? 3) - (PRIORITY_RANK[b.priority.toLowerCase()] ?? 3)
  );
  const limit = Math.min(opts.maxEmails, DIGEST_CAP);
  return sorted.slice(0, limit);
}

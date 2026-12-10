// Parser for the "Label: value" summary text. Mirrors backend/deps.py (extract_field).

export const SUMMARY_LABELS = [
  'Priority', 'Email type', 'Language detected', 'Summary language',
  'English subject',
  'One-sentence summary', 'Detailed summary',
  'Short English summary', 'Required actions',
  'Required actions (English)',
  'Deadline or important date', 'Deadline sources', 'Deadline conflict',
  'People, office, or department to contact',
  'Links, forms, or document numbers', 'Attachment summary',
  'Suggested next step',
  'Suggested next step (English)',
] as const;

// Summaries saved before the reading language became a setting used these labels
// and were always in Vietnamese.
const LEGACY_LABELS: Record<string, string> = {
  'One-sentence summary': 'One-sentence Vietnamese summary',
  'Detailed summary': 'Detailed Vietnamese summary',
};

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const LABEL_PATTERN = [...SUMMARY_LABELS, ...Object.values(LEGACY_LABELS)].map(escape).join('|');

function match(summary: string, field: string): string | null {
  const re = new RegExp(`${escape(field)}:\\s*([\\s\\S]*?)(?=\\n(?:${LABEL_PATTERN}):|$)`, 'i');
  const m = summary.match(re);
  return m ? m[1].trim() : null;
}

export function parseField(summary: string, field: string): string {
  if (!summary) return '';
  return match(summary, field) ?? (LEGACY_LABELS[field] ? match(summary, LEGACY_LABELS[field]) : null) ?? '';
}

/** Short toggle label for a summary language, e.g. "Tiếng Việt (VI)". */
export const SHORT_LANGUAGE_LABEL: Record<string, string> = {
  English: 'English (EN)',
  Vietnamese: 'Tiếng Việt (VI)',
  'Traditional Chinese': '中文 (ZH)',
  Thai: 'ไทย (TH)',
  Indonesian: 'Indonesia (ID)',
  Japanese: '日本語 (JA)',
  Korean: '한국어 (KO)',
  French: 'Français (FR)',
  German: 'Deutsch (DE)',
  Hindi: 'हिन्दी (HI)',
};

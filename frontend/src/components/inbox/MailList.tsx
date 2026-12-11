import { Check, History, Paperclip, TriangleAlert } from 'lucide-react';
import type { Email } from '../../types';
import { TYPE_META, dueLabel, dueOf, isEmptyValue, requiresAction, shortDate, splitItems, type Due } from '../../lib/notice';
import Seal from './Seal';
import NoBreakDates from '../NoBreakDates';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const CJK = /[㐀-鿿豈-﫿]/;

/** Mail-list time: HH:MM today, otherwise "Nov 27". */
function listTime(ts: string): string {
  const d = new Date(ts.replace(' ', 'T').replace(/(\.\d{3})\d+/, '$1'));
  if (isNaN(d.getTime())) return ts.slice(0, 10);
  const now = new Date();
  if (d.toDateString() === now.toDateString()) return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  return `${MONTHS[d.getMonth()]} ${d.getDate()}`;
}

export function DueBadge({ due }: { due: Due | null }) {
  if (!due) return <span className="due-badge is-none">No date</span>;
  const tone = due.days < 0 ? 'is-overdue' : due.days <= 3 ? 'is-soon' : '';
  return (
    <span className={`due-badge num ${tone}`}>
      {due.days < 0 ? 'Overdue' : 'Due'} {shortDate(due.iso).day}
      <span className="due-badge-rel">· {dueLabel(due)}</span>
    </span>
  );
}

/** What the row leads with: what the email is about, in the student's reading language.
 *  The same sentence opens the email card, so the row and the card always match. */
function rowHeadline(e: Email): string {
  return e.oneLineSummary || e.summaryEN || e.subjectEN || e.subject;
}

/** The first thing to do, shown under the headline as "Next: ...". */
function rowNext(e: Email): string {
  return requiresAction(e) ? splitItems(e.requiredActions)[0] ?? '' : '';
}

interface MailListProps {
  emails: Email[];
  doneIds: Set<number>;
  selectedId: number | null;
  onOpen: (id: number) => void;
}

export default function MailList({ emails, doneIds, selectedId, onOpen }: MailListProps) {
  return (
    <ul className="rows" role="list">
      {emails.map(e => {
        const type = TYPE_META[e.emailType] ?? TYPE_META.other;
        const due = dueOf(e);
        const done = doneIds.has(e.id);
        const subject = e.subjectEN || e.subject;
        const headline = rowHeadline(e);
        const next = rowNext(e);
        const dateNote = e.supersededBy != null ? ' Deadline changed by a later email.' : !isEmptyValue(e.deadlineConflict) ? ' Dates differ between email and attachment.' : '';
        const label = `${headline}. ${done ? 'Done' : due ? `${due.days < 0 ? 'Overdue' : 'Due'} ${shortDate(due.iso).day}, ${dueLabel(due)}` : 'No date'}.${dateNote} ${e.priority} priority. ${subject}`;
        return (
          <li key={e.id}>
            <button
              type="button"
              id={`notice-${e.id}`}
              className={`row pri-${e.priority.toLowerCase()} ${done ? 'is-done' : ''}`}
              aria-current={e.id === selectedId ? 'true' : undefined}
              aria-label={label}
              onClick={() => onOpen(e.id)}
            >
              <span className="row-mark"><Seal priority={e.priority} size="sm" /></span>
              <span className="row-main">
                <span className="row-top">
                  {done ? <span className="done-badge"><Check size={13} aria-hidden="true" /> Done</span> : <DueBadge due={due} />}
                  <span className="row-time num">{listTime(e.receivedTime)}</span>
                </span>
                <span className="row-subject"><NoBreakDates text={headline} /></span>
                {next && !done
                  ? <span className="row-preview row-next"><span className="row-next-label">Next:</span> <NoBreakDates text={next} /></span>
                  : subject && subject !== headline && <span className="row-preview"><NoBreakDates text={subject} /></span>}
                <span className="row-tags">
                  <span className="row-from" lang={CJK.test(e.senderName) ? 'zh-Hant' : undefined}>{e.senderName}</span>
                  <span className={`type-chip g-${type.group}`}>{type.label}</span>
                  {e.supersededBy != null && (
                    <span className="row-changed" title={`Deadline changed by email #${e.supersededBy}`}>
                      <History size={12} aria-hidden="true" />Date changed
                    </span>
                  )}
                  {e.supersededBy == null && !isEmptyValue(e.deadlineConflict) && (
                    <span className="row-changed" title="The email and its attachments give different dates">
                      <TriangleAlert size={12} aria-hidden="true" />Dates differ
                    </span>
                  )}
                  {e.attachments.length > 0 && (
                    <span className="row-clip" title={`${e.attachments.length} attachment${e.attachments.length === 1 ? '' : 's'}`}>
                      <Paperclip size={13} aria-hidden="true" />{e.attachments.length}
                    </span>
                  )}
                </span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

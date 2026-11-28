import { Check, Paperclip } from 'lucide-react';
import type { Email } from '../../types';
import { TYPE_META, dueLabel, dueOf, shortDate, type Due } from '../../lib/notice';
import Seal from './Seal';
import NoBreakDates from '../NoBreakDates';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** Mail-list time: HH:MM today, otherwise "Nov 27". */
function listTime(ts: string): string {
  const d = new Date(ts.replace(' ', 'T').replace(/(\.\d{3})\d+/, '$1'));
  if (isNaN(d.getTime())) return ts.slice(0, 10);
  const now = new Date();
  if (d.toDateString() === now.toDateString()) return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  return `${MONTHS[d.getMonth()]} ${d.getDate()}`;
}

export function DueBadge({ due }: { due: Due | null }) {
  if (!due) return null;
  const tone = due.days < 0 ? 'is-overdue' : due.days <= 3 ? 'is-soon' : '';
  return (
    <span className={`due-badge num ${tone}`}>
      {due.days < 0 ? 'Overdue' : 'Due'} {shortDate(due.iso).day}
      <span className="due-badge-rel">· {dueLabel(due)}</span>
    </span>
  );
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
        const title = e.subjectEN || e.summaryEN || e.subject;
        return (
          <li key={e.id}>
            <button
              type="button"
              id={`notice-${e.id}`}
              className={`row pri-${e.priority.toLowerCase()} ${done ? 'is-done' : ''}`}
              aria-current={e.id === selectedId ? 'true' : undefined}
              onClick={() => onOpen(e.id)}
            >
              <span className="row-mark"><Seal priority={e.priority} size="sm" /></span>
              <span className="row-main">
                <span className="row-top">
                  <span className="row-from">{e.senderName}</span>
                  <span className="row-time num">{listTime(e.receivedTime)}</span>
                </span>
                <span className="row-subject"><NoBreakDates text={title} /></span>
                {(e.oneLineSummary || e.summaryEN) && <span className="row-preview">{e.oneLineSummary || e.summaryEN}</span>}
                <span className="row-tags">
                  {done ? <span className="done-badge"><Check size={13} aria-hidden="true" /> Done</span> : <DueBadge due={due} />}
                  <span className={`type-chip g-${type.group}`}>{type.label}</span>
                  {e.attachments.length > 0 && (
                    <span className="row-clip" title={`${e.attachments.length} attachment${e.attachments.length === 1 ? '' : 's'}`}>
                      <Paperclip size={13} aria-hidden="true" />{e.attachments.length}
                    </span>
                  )}
                  <span className="sr-only">{e.priority} priority</span>
                </span>
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

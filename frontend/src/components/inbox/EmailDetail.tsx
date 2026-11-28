import { useState } from 'react';
import {
  ArrowLeft, CalendarClock, Check, File, FileImage, FileSpreadsheet, FileText, Lightbulb, RotateCcw, Trash2, X,
} from 'lucide-react';
import type { Attachment, Email, EmailType, Priority } from '../../types';
import { parseField, SHORT_LANGUAGE_LABEL } from '../../lib/summaryFields';
import {
  EMAIL_TYPES, PRIORITIES, TYPE_META, cleanSenderEmail, convertRoc, dueLabel, dueOf, isEmptyValue,
  linkParts, receivedLabel, requiresAction, shortDate, splitItems,
} from '../../lib/notice';
import Seal from './Seal';
import NoBreakDates from '../NoBreakDates';

interface EmailDetailProps {
  email: Email;
  onClose: () => void;
  /** Narrow layouts show a Back button instead of a close cross. */
  stacked: boolean;
  actionDone: boolean;
  onActionChange: (done: boolean) => void;
  onReclassify: (patch: { priority?: Priority; emailType?: EmailType }) => Promise<boolean>;
  onDelete: () => Promise<boolean>;
}

const FILE_ICON: Record<Attachment['type'], typeof File> = {
  pdf: FileText, docx: FileText, xlsx: FileSpreadsheet, jpg: FileImage, png: FileImage, other: File,
};

function Linked({ text }: { text: string }) {
  return <>{linkParts(text).map((p, i) => p.href
    ? <a key={i} href={p.href} target="_blank" rel="noreferrer noopener">{p.text}</a>
    : <span key={i}>{p.text}</span>)}</>;
}

function Lines({ text }: { text: string }) {
  const items = splitItems(text);
  if (items.length <= 1) return <p><Linked text={items[0] ?? text} /></p>;
  return <ul className="fact-list">{items.map((it, i) => <li key={i}><Linked text={it} /></li>)}</ul>;
}

/** The reading pane: one email turned into an action card. */
export default function EmailDetail({ email, onClose, stacked, actionDone, onActionChange, onReclassify, onDelete }: EmailDetailProps) {
  // Reading language first: it is what the student reads to understand. English is one click away.
  const hasLocal = email.summaryLanguage !== 'English' && !!email.detailedSummary;
  const [lang, setLang] = useState<'local' | 'en'>('local');
  const shown = hasLocal ? lang : 'en';

  const [draftPriority, setDraftPriority] = useState<Priority>(email.priority);
  const [draftType, setDraftType] = useState<EmailType>(email.emailType);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);

  // Reset drafts when the email is reclassified elsewhere (the parent remounts on a new email).
  const resetKey = `${email.priority}|${email.emailType}`;
  const [prevResetKey, setPrevResetKey] = useState(resetKey);
  if (resetKey !== prevResetKey) {
    setPrevResetKey(resetKey);
    setDraftPriority(email.priority);
    setDraftType(email.emailType);
    setSaveError('');
  }

  const dirty = draftPriority !== email.priority || draftType !== email.emailType;
  const save = async () => {
    setSaving(true); setSaveError('');
    const ok = await onReclassify({
      priority: draftPriority !== email.priority ? draftPriority : undefined,
      emailType: draftType !== email.emailType ? draftType : undefined,
    });
    setSaving(false);
    if (!ok) setSaveError('Could not save. Check that the backend is running, then try again.');
  };

  const type = TYPE_META[email.emailType] ?? TYPE_META.other;
  const title = email.subjectEN || email.summaryEN || email.subject;
  const sender = cleanSenderEmail(email.senderEmail);
  const due = dueOf(email);
  const deadlineText = email.deadline && !isEmptyValue(email.deadline) ? convertRoc(email.deadline) : '';
  const deadlineLines = splitItems(deadlineText);
  const needsAction = requiresAction(email);
  const actions = convertRoc(shown === 'en' && email.requiredActionsEN ? email.requiredActionsEN : email.requiredActions);
  const nextStep = convertRoc(shown === 'en' && email.suggestedNextStepEN ? email.suggestedNextStepEN : email.suggestedNextStep);
  const summary = shown === 'en' ? email.summaryEN : email.detailedSummary;
  const localLabel = SHORT_LANGUAGE_LABEL[email.summaryLanguage]?.replace(/\s*\(.+\)$/, '') ?? email.summaryLanguage;

  const facts = [
    { label: 'Contact', value: parseField(email.originalBody, 'People, office, or department to contact') },
    { label: 'Links and forms', value: parseField(email.originalBody, 'Links, forms, or document numbers') },
    { label: 'Attachment summary', value: parseField(email.originalBody, 'Attachment summary') },
    { label: 'Original language', value: parseField(email.originalBody, 'Language detected') },
  ].map(f => ({ ...f, value: convertRoc(f.value) })).filter(f => !isEmptyValue(f.value));

  return (
    <article className="reader" aria-labelledby="reader-title">
      <div className="reader-bar">
        {stacked && (
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose}>
            <ArrowLeft size={16} aria-hidden="true" /> Inbox
          </button>
        )}
        {needsAction && (actionDone ? (
          <span className="reader-done">
            <span className="done-badge"><Check size={14} aria-hidden="true" /> Done</span>
            <button type="button" className="btn btn-sm" onClick={() => onActionChange(false)}>
              <RotateCcw size={14} aria-hidden="true" /> Mark as not done
            </button>
          </span>
        ) : (
          <button type="button" className="btn btn-primary btn-sm" onClick={() => onActionChange(true)}>
            <Check size={15} aria-hidden="true" /> Mark as done
          </button>
        ))}
        <span className="reader-bar-end">
          {hasLocal && (
            <span className="seg" role="group" aria-label="Summary language">
              <button type="button" aria-pressed={shown === 'local'} onClick={() => setLang('local')}>{localLabel}</button>
              <button type="button" aria-pressed={shown === 'en'} onClick={() => setLang('en')}>English</button>
            </span>
          )}
          {!stacked && (
            <button type="button" className="icon-btn" onClick={onClose} aria-label="Close email" title="Close">
              <X size={18} aria-hidden="true" />
            </button>
          )}
        </span>
      </div>

      <div className="reader-body">
        <header className="reader-head">
          <h1 id="reader-title" className="reader-title"><NoBreakDates text={title} /></h1>
          {email.subject && email.subject !== title && <p className="reader-original" lang="zh-Hant">{email.subject}</p>}
          <div className="reader-meta">
            <Seal priority={email.priority} withLabel />
            <span className={`type-chip g-${type.group}`}>{type.label}</span>
            <span className="reader-from">{email.senderName}{sender ? <span className="reader-addr"> &lt;{sender}&gt;</span> : null}</span>
            <span className="reader-received num">{receivedLabel(email.receivedTime)}</span>
          </div>
        </header>

        <section className={`deadline ${due && due.days < 0 ? 'is-overdue' : ''} ${due && due.days >= 0 && due.days <= 3 ? 'is-soon' : ''}`} aria-label="Deadline">
          <CalendarClock size={20} aria-hidden="true" />
          <div className="deadline-main">
            {due ? (
              <>
                <span className="deadline-label">{due.days < 0 ? 'Deadline passed' : 'Deadline'}</span>
                <span className="deadline-date num">{shortDate(due.iso).weekday}, {shortDate(due.iso).day}, {shortDate(due.iso).year}</span>
              </>
            ) : (
              <>
                <span className="deadline-label">No deadline</span>
                <span className="deadline-none">This email does not name a date.</span>
              </>
            )}
            {(deadlineLines.length > 1 || (deadlineLines.length === 1 && deadlineLines[0] !== due?.iso)) && (
              <ul className="deadline-all num">{deadlineLines.map((l, i) => <li key={i}>{l}</li>)}</ul>
            )}
          </div>
          {due && <span className="deadline-rel num">{dueLabel(due)}</span>}
        </section>

        <section className="reader-section" aria-labelledby="todo-title">
          <h2 id="todo-title" className="reader-h2">What you need to do</h2>
          {needsAction ? (
            <ol className={`steps ${actionDone ? 'is-done' : ''}`}>
              {splitItems(actions).map((step, i) => <li key={i}><Linked text={step} /></li>)}
            </ol>
          ) : (
            <p className="reader-text">Nothing. This email is for your information.</p>
          )}
        </section>

        {!isEmptyValue(nextStep) && (
          <aside className="callout callout-info next-step" aria-label="Suggested next step">
            <Lightbulb size={17} aria-hidden="true" />
            <div><strong>Suggested next step</strong><p><Linked text={nextStep} /></p></div>
          </aside>
        )}

        {summary && (
          <section className="reader-section">
            <h2 className="reader-h2">Summary</h2>
            <p className="reader-text reader-summary">{summary}</p>
          </section>
        )}

        {(facts.length > 0 || email.attachments.length > 0) && (
          <section className="reader-section">
            <h2 className="reader-h2">Details</h2>
            <dl className="facts">
              {email.attachments.length > 0 && (
                <div>
                  <dt>Attachments</dt>
                  <dd>
                    <ul className="files">
                      {email.attachments.map((a, i) => {
                        const Icon = FILE_ICON[a.type] ?? File;
                        return <li key={i}><Icon size={16} aria-hidden="true" /><span>{a.name}</span></li>;
                      })}
                    </ul>
                  </dd>
                </div>
              )}
              {facts.map(f => <div key={f.label}><dt>{f.label}</dt><dd><Lines text={f.value} /></dd></div>)}
            </dl>
          </section>
        )}

        <section className="reader-section manage" aria-labelledby="manage-title">
          <h2 id="manage-title" className="reader-h2">Classification</h2>
          <p className="hint" style={{ marginTop: -4, marginBottom: 12 }}>Correct the priority or type if the AI got it wrong. Changes save to this email.</p>
          <div className="manage-row">
            <div>
              <span className="label" id="pri-label">Priority</span>
              <div className="seg" role="group" aria-labelledby="pri-label">
                {PRIORITIES.map(p => (
                  <button key={p} type="button" aria-pressed={draftPriority === p} onClick={() => setDraftPriority(p)}>
                    <Seal priority={p} size="sm" /> {p}
                  </button>
                ))}
              </div>
            </div>
            <div style={{ minWidth: 180, flex: '1 1 180px', maxWidth: 260 }}>
              <label className="label" htmlFor="type-select">Type</label>
              <select id="type-select" className="select" value={draftType} onChange={e => setDraftType(e.target.value as EmailType)}>
                {EMAIL_TYPES.map(t => <option key={t} value={t}>{TYPE_META[t].label}</option>)}
              </select>
            </div>
          </div>
          {(dirty || saveError) && (
            <div className="manage-actions">
              <button type="button" className="btn btn-primary btn-sm" onClick={() => void save()} disabled={!dirty || saving}>{saving ? 'Saving…' : 'Save'}</button>
              <button type="button" className="btn btn-ghost btn-sm" disabled={saving}
                onClick={() => { setDraftPriority(email.priority); setDraftType(email.emailType); setSaveError(''); }}>Cancel</button>
              {saveError && <span className="manage-error" role="alert">{saveError}</span>}
            </div>
          )}

          <div className="danger-zone">
            {confirmDelete ? (
              <div className="callout callout-danger" role="alert">
                <Trash2 size={17} aria-hidden="true" />
                <div style={{ flex: 1 }}>
                  <strong>Delete email #{email.id} from saved emails?</strong>
                  <p style={{ marginTop: 2 }}>It comes back the next time you fetch mail.</p>
                  <div style={{ display: 'flex', gap: 8, marginTop: 10, flexWrap: 'wrap' }}>
                    <button type="button" className="btn btn-sm btn-danger-solid" disabled={deleting}
                      onClick={async () => { setDeleting(true); const ok = await onDelete(); setDeleting(false); if (!ok) setSaveError('Could not delete. Check that the backend is running.'); setConfirmDelete(false); }}>
                      {deleting ? 'Deleting…' : 'Delete'}
                    </button>
                    <button type="button" className="btn btn-sm" onClick={() => setConfirmDelete(false)}>Cancel</button>
                  </div>
                </div>
              </div>
            ) : (
              <button type="button" className="btn btn-danger btn-sm" onClick={() => setConfirmDelete(true)}>
                <Trash2 size={15} aria-hidden="true" /> Delete from saved emails
              </button>
            )}
          </div>
        </section>
      </div>
    </article>
  );
}

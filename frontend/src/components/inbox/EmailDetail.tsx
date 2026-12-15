import { useEffect, useRef, useState } from 'react';
import {
  ArrowLeft, CalendarClock, History, Mail, Check, File, FileImage, FileSpreadsheet, FileText, Lightbulb, RefreshCw, RotateCcw, Trash2,
  SearchAlert, ShieldCheck, TriangleAlert, X,
} from 'lucide-react';
import type { Attachment, DeadlineCheck, Email, EmailType, Priority } from '../../types';
import { parseField, SHORT_LANGUAGE_LABEL } from '../../lib/summaryFields';
import {
  EMAIL_TYPES, LANGUAGE_OPTIONS, PRIORITIES, TYPE_META, checkOf, cleanSenderEmail, convertRoc, currentDeadline, dueLabel, dueOf, isEmptyValue,
  linkParts, receivedLabel, requiresAction, shortDate, splitItems,
} from '../../lib/notice';
import Seal from './Seal';
import NoBreakDates from '../NoBreakDates';

interface EmailDetailProps {
  email: Email;
  onClose: () => void;
  /** Narrow layouts show a Back button instead of a close cross. */
  stacked: boolean;
  /** Move focus to the title when opened by the student (not when auto-opened). */
  focusOnOpen?: boolean;
  actionDone: boolean;
  onActionChange: (done: boolean) => void;
  onReclassify: (patch: { priority?: Priority; emailType?: EmailType }) => Promise<boolean>;
  onDelete: () => Promise<boolean>;
  /** Summarize again with the current prompt and settings; resolves to an error message or null. */
  onResummarize: () => Promise<string | null>;
  /** Open another saved email, used by the deadline-change notices. */
  onOpenEmail?: (id: number) => void;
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

const SOURCE_LABEL: Record<string, string> = { body: 'the email body', subject: 'the subject' };

/** Says whether the date is written in the original, and shows that sentence to compare. */
function DateCheck({ check }: { check: DeadlineCheck }) {
  if (check.status === 'verified') {
    return (
      <div className="date-check is-verified">
        <span className="date-check-label"><ShieldCheck size={15} aria-hidden="true" /> Verified</span>
        <span className="date-check-text">This date is written in {SOURCE_LABEL[check.source] ?? check.source}:</span>
        <blockquote className="date-check-quote">{check.quote}</blockquote>
      </div>
    );
  }
  return (
    <div className="date-check">
      <span className="date-check-label"><SearchAlert size={15} aria-hidden="true" /> Check original</span>
      <span className="date-check-text">
        {check.status === 'image'
          ? <>AI read this date from a picture or scan in {check.source}. Compare it with the file.</>
          : <>This date was not found in the text of the email or its attachments.</>}
      </span>
    </div>
  );
}

/** The reading pane: one email turned into an action card. */
export default function EmailDetail({ email, onClose, stacked, focusOnOpen = false, actionDone, onActionChange, onReclassify, onDelete, onResummarize, onOpenEmail }: EmailDetailProps) {
  const titleRef = useRef<HTMLHeadingElement>(null);
  const undoneRef = useRef<HTMLButtonElement>(null);
  const [toggled, setToggled] = useState(false);
  useEffect(() => { if (focusOnOpen) titleRef.current?.focus(); }, [focusOnOpen]);
  useEffect(() => { if (toggled && actionDone) undoneRef.current?.focus(); }, [toggled, actionDone]);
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
  const [resummarizing, setResummarizing] = useState(false);
  const [resummarizeError, setResummarizeError] = useState('');
  const resummarize = async () => {
    setResummarizing(true); setResummarizeError('');
    const error = await onResummarize();
    setResummarizing(false);
    if (error) setResummarizeError(error);
  };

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
  const dateCheck = checkOf(email, due);
  const current = currentDeadline(email);
  const deadlineText = current && !isEmptyValue(current) ? convertRoc(current) : '';
  const superseded = email.supersededBy != null;
  const oldDeadline = superseded && email.deadline && !isEmptyValue(email.deadline) ? convertRoc(email.deadline) : '';
  const conflict = isEmptyValue(email.deadlineConflict) ? '' : convertRoc(email.deadlineConflict);
  const deadlineLines = splitItems(deadlineText);
  const needsAction = requiresAction(email);
  const actions = convertRoc(shown === 'en' && email.requiredActionsEN ? email.requiredActionsEN : email.requiredActions);
  const nextStep = convertRoc(shown === 'en' && email.suggestedNextStepEN ? email.suggestedNextStepEN : email.suggestedNextStep);
  const summary = shown === 'en' ? email.summaryEN : email.detailedSummary;
  // The heading follows the language switch and matches the list row; the English
  // subject and the Chinese original stay underneath as reference.
  const heading = shown === 'local' && email.oneLineSummary ? email.oneLineSummary : title;
  const lede = shown === 'en' ? email.summaryEN : '';
  const localLabel = SHORT_LANGUAGE_LABEL[email.summaryLanguage]?.replace(/\s*\(.+\)$/, '') ?? email.summaryLanguage;

  // An open email whose deadline has passed needs a way forward, not a "done" button.
  const overdueOpen = !!due && due.days < 0 && needsAction && !actionDone;
  const contactText = convertRoc(parseField(email.originalBody, 'People, office, or department to contact'));
  const contactEmail = cleanSenderEmail(contactText) || sender;
  const contactWho = (isEmptyValue(contactText) ? email.senderName : contactText.split(/[,，(（]/)[0].trim()) || 'the office';

  const facts = [
    { label: 'Date sources', value: email.deadlineSources },
    { label: 'Contact', value: parseField(email.originalBody, 'People, office, or department to contact') },
    { label: 'Links and forms', value: parseField(email.originalBody, 'Links, forms, or document numbers') },
    { label: 'Attachment summary', value: parseField(email.originalBody, 'Attachment summary') },
    { label: 'Original language', value: parseField(email.originalBody, 'Language detected') },
  ].map(f => ({ ...f, value: convertRoc(f.value) })).filter(f => !isEmptyValue(f.value));

  return (
    <article className="reader" aria-labelledby="reader-title">
      <div className="reader-bar">
        {stacked && (
          <button type="button" className="btn btn-ghost btn-sm" onClick={onClose} aria-label="Back to Inbox">
            <ArrowLeft size={16} aria-hidden="true" /><span className="bar-long"> Inbox</span>
          </button>
        )}
        {actionDone ? (
          <span className="reader-done">
            <span className="done-badge"><Check size={14} aria-hidden="true" /> Done</span>
            <button ref={undoneRef} type="button" className="btn btn-sm" onClick={() => { setToggled(false); onActionChange(false); }}>
              <RotateCcw size={14} aria-hidden="true" /> Mark as not done
            </button>
          </span>
        ) : overdueOpen ? (
          <>
            {contactEmail && (
              <a className="btn btn-primary btn-sm" href={`mailto:${contactEmail}?subject=${encodeURIComponent(`About: ${title}`)}`}>
                <Mail size={15} aria-hidden="true" /> <span className="bar-long">Contact the office</span><span className="bar-short">Contact office</span>
              </a>
            )}
            <button type="button" className={`btn btn-sm ${contactEmail ? '' : 'btn-primary'}`} onClick={() => { setToggled(true); onActionChange(true); }}>
              <Check size={15} aria-hidden="true" /> <span className="bar-long">I've handled it</span><span className="bar-short">Handled</span>
            </button>
          </>
        ) : (
          <button type="button" className="btn btn-primary btn-sm" onClick={() => { setToggled(true); onActionChange(true); }}>
            <Check size={15} aria-hidden="true" /> {needsAction ? 'Mark as done' : 'Got it'}
          </button>
        )}
        <span className="reader-bar-end">
          {!stacked && (
            <button type="button" className="icon-btn" onClick={onClose} aria-label="Close email" title="Close">
              <X size={18} aria-hidden="true" />
            </button>
          )}
        </span>
      </div>

      <div className="reader-body">
        <header className="reader-head">
          <div className="reader-head-top">
            <h1 id="reader-title" ref={titleRef} tabIndex={-1} className="reader-title"><NoBreakDates text={heading} /></h1>
            {hasLocal && (
              <span className="seg reader-lang" role="group" aria-label="Summary language">
                <button type="button" aria-pressed={shown === 'local'} aria-label={localLabel} onClick={() => setLang('local')}>
                  <span className="lbl-long">{localLabel}</span><span className="lbl-short">{LANGUAGE_OPTIONS.find(l => l.api === email.summaryLanguage)?.code ?? localLabel}</span>
                </button>
                <button type="button" aria-pressed={shown === 'en'} aria-label="English" onClick={() => setLang('en')}>
                  <span className="lbl-long">English</span><span className="lbl-short">EN</span>
                </button>
              </span>
            )}
          </div>
          {lede && <p className="reader-lede"><NoBreakDates text={lede} /></p>}
          {heading !== title && <p className="reader-original"><NoBreakDates text={title} /></p>}
          {email.subject && email.subject !== title && <p className="reader-original" lang="zh-Hant">{email.subject}</p>}
          <div className="reader-meta">
            <Seal priority={email.priority} withLabel />
            <span className={`type-chip g-${type.group}`}>{type.label}</span>
            <span className="reader-from">{email.senderName}{sender ? <span className="reader-addr"> &lt;{sender}&gt;</span> : null}</span>
            <span className="reader-received num">{receivedLabel(email.receivedTime)}</span>
          </div>
        </header>

        <section className={`deadline ${actionDone && needsAction ? 'is-done' : due && due.days < 0 ? 'is-overdue' : due && due.days >= 0 && due.days <= 3 ? 'is-soon' : ''}`} aria-label="Deadline">
          <CalendarClock size={20} aria-hidden="true" />
          <div className="deadline-main">
            {due ? (
              <>
                <span className="deadline-label">{actionDone && needsAction ? 'Done · was due' : due.days < 0 ? 'Deadline passed' : superseded ? 'New deadline' : 'Deadline'}</span>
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
            {dateCheck && <DateCheck check={dateCheck} />}
          </div>
          {due && !(actionDone && needsAction) && <span className="deadline-rel num">{dueLabel(due)}</span>}
          {overdueOpen && (
            <p className="deadline-missed">
              Missed it? Late submissions are often refused, so contact {contactWho}{contactEmail ? <> at <a href={`mailto:${contactEmail}`}>{contactEmail}</a></> : null} today and ask about your options.
            </p>
          )}
        </section>

        {superseded && (
          <aside className="callout callout-warn deadline-note" aria-label="Deadline changed">
            <History size={17} aria-hidden="true" />
            <div>
              <strong>The deadline changed after this email.</strong>
              <p>
                A later email (#{email.supersededBy}) replaced {oldDeadline ? <span className="num">{oldDeadline}</span> : 'this date'} with{' '}
                <span className="num">{convertRoc(email.latestDeadline)}</span>. Follow the newer email.
              </p>
              {onOpenEmail && email.supersededBy != null && (
                <button type="button" className="btn btn-sm deadline-note-btn" onClick={() => onOpenEmail(email.supersededBy as number)}>
                  Open the newer email
                </button>
              )}
            </div>
          </aside>
        )}

        {email.updatesIds.length > 0 && (
          <aside className="callout callout-info deadline-note" aria-label="Updates an earlier email">
            <History size={17} aria-hidden="true" />
            <div>
              <strong>This email changes an earlier deadline.</strong>
              <p>It replaces the date in {email.updatesIds.map(id => `#${id}`).join(', ')}. The Inbox now shows this date on both.</p>
              {onOpenEmail && (
                <span className="deadline-note-links">
                  {email.updatesIds.map(id => (
                    <button key={id} type="button" className="btn btn-sm deadline-note-btn" onClick={() => onOpenEmail(id)}>
                      Open earlier email #{id}
                    </button>
                  ))}
                </span>
              )}
            </div>
          </aside>
        )}

        {conflict && (
          <aside className="callout callout-warn deadline-note" aria-label="Dates disagree">
            <TriangleAlert size={17} aria-hidden="true" />
            <div>
              <strong>The email and its attachments give different dates.</strong>
              <p>{conflict}</p>
              <p>
                Plan for the earlier date and confirm with {contactWho}
                {contactEmail ? <> at <a href={`mailto:${contactEmail}?subject=${encodeURIComponent(`Which deadline is correct? ${title}`)}`}>{contactEmail}</a></> : null}.
              </p>
            </div>
          </aside>
        )}

        <section className="reader-section" aria-labelledby="todo-title">
          <h2 id="todo-title" className="reader-h2">What you need to do</h2>
          {needsAction ? (
            <>
              {overdueOpen && <p className="hint" style={{ marginTop: -4, marginBottom: 10 }}>These were the steps before the deadline passed.</p>}
              {superseded && !overdueOpen && <p className="hint" style={{ marginTop: -4, marginBottom: 10 }}>These steps quote the original date. Use the new deadline above.</p>}
              <ol className={`steps ${actionDone ? 'is-done' : ''}`}>
                {splitItems(actions).map((step, i) => <li key={i}><Linked text={step} /></li>)}
              </ol>
            </>
          ) : (
            <p className="reader-text">Nothing. This email is for your information.</p>
          )}
        </section>

        {!isEmptyValue(nextStep) && (
          <aside className="callout callout-info next-step" aria-label="Suggested next step">
            <Lightbulb size={17} aria-hidden="true" />
            <div>
              <strong>Suggested next step</strong>
              {splitItems(nextStep).length > 1
                ? <ul>{splitItems(nextStep).map((step, i) => <li key={i}><Linked text={step} /></li>)}</ul>
                : <p><Linked text={nextStep} /></p>}
            </div>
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

        <details className="reader-section manage">
          <summary>Fix classification, summarize again or delete</summary>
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

          <div className="manage-actions">
            <button type="button" className="btn btn-sm" onClick={() => void resummarize()} disabled={resummarizing}>
              <RefreshCw size={15} aria-hidden="true" /> {resummarizing ? 'Summarizing…' : 'Re-summarize'}
            </button>
            <span className="hint" role={resummarizeError ? undefined : 'status'}>
              {resummarizing ? 'Reading the email again from your mailbox. This can take a minute.'
                : 'Reads the email again and rewrites this card with the current prompt and language (one AI call).'}
            </span>
            {resummarizeError && <span className="manage-error" role="alert">{resummarizeError}</span>}
          </div>

          <div className="danger-zone">
            {confirmDelete ? (
              <div className="callout callout-danger" role="alert" tabIndex={-1} ref={el => el?.focus()}>
                <Trash2 size={17} aria-hidden="true" />
                <div style={{ flex: 1 }}>
                  <strong>Delete email #{email.id} from saved emails?</strong>
                  <p style={{ marginTop: 2 }}>Fetching it again brings it back.</p>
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
        </details>
      </div>
    </article>
  );
}

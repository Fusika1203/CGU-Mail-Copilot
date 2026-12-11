import { useMemo, useState } from 'react';

// After writing, bring the result (or the error) into view and move focus to it:
// on a projector or phone the result sits below the options and would otherwise go unseen.
function revealResult(id: string) {
  window.requestAnimationFrame(() => {
    const el = document.getElementById(id);
    el?.focus({ preventScroll: true });
    (el?.closest('.bulletin') ?? el)?.scrollIntoView({ block: 'start' });
  });
}
import { ChevronDown, CircleAlert, Download, Loader2, Newspaper, XCircle } from 'lucide-react';
import type { Email, EmailType, Priority } from '../types';
import { matchEmails, selectForDigest, DIGEST_CAP, type DigestSelectionOptions } from '../lib/digestSelection';
import type { AppSettings } from '../lib/settings';
import { useDefaultState } from '../lib/useDefaultState';
import { EMAIL_TYPES, LANGUAGE_OPTIONS, PRIORITIES, TYPE_META, dueOf, receivedLabel } from '../lib/notice';
import { renderMarkdown } from '../lib/markdown';
import Seal from '../components/inbox/Seal';
import NoBreakDates from '../components/NoBreakDates';
import './digest.css';

// Values are the backend range labels (backend/routers/digest.py RANGE_DAYS).
const RANGES: { api: string; label: string }[] = [
  { api: 'Today', label: 'Today' },
  { api: 'Last 3 days', label: '3 days' },
  { api: 'Last 7 days', label: '7 days' },
  { api: 'Last 30 days', label: '30 days' },
  { api: 'All', label: 'All saved' },
];
const RANGE_PHRASE: Record<string, string> = {
  Today: 'today', 'Last 3 days': 'the last 3 days', 'Last 7 days': 'the last 7 days', 'Last 30 days': 'the last 30 days', All: 'all saved emails',
};

interface DigestPageProps {
  emails: Email[];
  onOpenEmail: (emailId: number) => void;
  /** Starting filters from Settings. */
  defaults: AppSettings['digest'];
  /** API language name from Settings, e.g. 'English'. */
  defaultLanguage: string;
}

interface ResultMeta { lang: string; range: string; count: number; ids: number[]; writtenAt: number }

export default function DigestPage({ emails, onOpenEmail, defaults, defaultLanguage }: DigestPageProps) {
  const [digestRange, setDigestRange] = useDefaultState<string>(RANGES.some(r => r.api === defaults.default_range) ? defaults.default_range : 'Last 7 days');
  const [digestLang, setDigestLang] = useDefaultState(defaultLanguage || 'English');
  const [cguOnly, setCguOnly] = useDefaultState(defaults.cgu_only);
  // Empty selection means every priority; without Low it starts as High + Medium.
  const startPriorities = (includeLow: boolean): Priority[] => (includeLow ? [] : ['High', 'Medium']);
  const [selectedPriorities, setSelectedPriorities] = useState<Priority[]>(() => startPriorities(defaults.include_low_priority));
  const [prevIncludeLow, setPrevIncludeLow] = useState(defaults.include_low_priority);
  if (prevIncludeLow !== defaults.include_low_priority) {
    setPrevIncludeLow(defaults.include_low_priority);
    setSelectedPriorities(startPriorities(defaults.include_low_priority));
  }
  const [selectedTypes, setSelectedTypes] = useState<EmailType[]>([]);
  const [maxEmails, setMaxEmails] = useState(DIGEST_CAP);
  const [showPreview, setShowPreview] = useState(true);
  const [digest, setDigest] = useState('');
  const [resultMeta, setResultMeta] = useState<ResultMeta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [highlightedSourceId, setHighlightedSourceId] = useState<number | null>(null);

  const includeLowPriority = selectedPriorities.length === 0 || selectedPriorities.includes('Low');

  // Shared by "how many match" and "what gets sent" so both agree with the backend.
  const selectionOpts: DigestSelectionOptions = useMemo(() => ({
    rangeApi: digestRange, cguOnly, priorities: selectedPriorities, emailTypes: selectedTypes, includeLowPriority, maxEmails,
  }), [digestRange, cguOnly, selectedPriorities, selectedTypes, includeLowPriority, maxEmails]);

  const matchingCount = useMemo(() => matchEmails(emails, selectionOpts).length, [emails, selectionOpts]);
  const previewEmails = useMemo(() => selectForDigest(emails, selectionOpts), [emails, selectionOpts]);

  // selectForDigest() appends newer deadline notices after the capped selection; label those rows.
  const selectedCount = Math.min(matchingCount, maxEmails, DIGEST_CAP);
  const hasAdded = previewEmails.length > selectedCount;

  const capped = matchingCount > DIGEST_CAP;
  const sliderMax = Math.max(1, Math.min(matchingCount, DIGEST_CAP));
  const [prevSliderMax, setPrevSliderMax] = useState(sliderMax);
  if (prevSliderMax !== sliderMax) { setPrevSliderMax(sliderMax); setMaxEmails(sliderMax); }
  const using = Math.min(maxEmails, sliderMax);

  const togglePriority = (p: Priority) => setSelectedPriorities(prev => prev.includes(p) ? prev.filter(x => x !== p) : [...prev, p]);
  const toggleType = (t: EmailType) => setSelectedTypes(prev => prev.includes(t) ? prev.filter(x => x !== t) : [...prev, t]);

  // A citation pin highlights its row in the list below; opening the Inbox is a separate, explicit button.
  const showSource = (emailId: number) => {
    if (!previewEmails.some(e => e.id === emailId)) return;
    setHighlightedSourceId(emailId);
    setShowPreview(true);
    window.setTimeout(() => {
      const el = document.getElementById(`digest-source-${emailId}`);
      el?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      el?.focus({ preventScroll: true });
    }, 0);
  };

  const downloadMarkdown = () => {
    if (!digest) return;
    const url = URL.createObjectURL(new Blob([digest], { type: 'text/markdown;charset=utf-8;' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `CGU_Email_Digest_${new Date().toISOString().split('T')[0]}.md`;
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleGenerate = async () => {
    setLoading(true);
    setError(null);
    // The previous digest stays visible during a retry; it is replaced only on success.
    try {
      const res = await fetch('/api/digest', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          digest_range: selectionOpts.rangeApi, language: digestLang, cgu_only: cguOnly,
          include_low_priority: includeLowPriority, max_emails: maxEmails, priorities: selectedPriorities, email_types: selectedTypes,
        }),
      });
      if (!res.ok) {
        let detail = `The digest request failed (HTTP ${res.status}).`;
        try { const j = await res.json(); if (j?.detail) detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail); } catch { /* non-JSON */ }
        setError(detail);
        revealResult('digest-error');
        return;
      }
      const data = await res.json();
      setDigest(data.digest || '');
      revealResult('bulletin-title');
      setResultMeta({
        lang: digestLang, range: digestRange, count: data.email_count ?? previewEmails.length,
        ids: Array.isArray(data.email_ids_used) ? data.email_ids_used : [],
        writtenAt: Date.now(),
      });
    } catch {
      setError('Could not reach the backend. Check that it is running on port 8001, then try again.');
      revealResult('digest-error');
    } finally {
      setLoading(false);
    }
  };

  const langLabel = (api: string) => LANGUAGE_OPTIONS.find(l => l.api === api)?.label ?? api;

  return (
    <div className="page digest">
      <div className="page-head">
        <div>
          <h1 className="page-title">Digest</h1>
          <p className="page-lede">One page that sums up many notices: what is urgent, what is coming, and what you can ignore. Every line is pinned to its email.</p>
        </div>
      </div>

      <div className="digest-layout">
        <section className="surface surface-pad digest-options" aria-label="Digest options">
          <h2 className="surface-title">What goes in</h2>

          <div className="digest-field">
            <span className="label" id="range-label">Period</span>
            <div className="seg digest-range" role="group" aria-labelledby="range-label">
              {RANGES.map(r => <button key={r.api} type="button" aria-pressed={digestRange === r.api} onClick={() => setDigestRange(r.api)}>{r.label}</button>)}
            </div>
            <p className="hint">Emails received in this period, anything due in it, and overdue emails that still need action.</p>
          </div>

          <div className="digest-field">
            <span className="label" id="dp-label">Priority <span className="digest-any">{selectedPriorities.length === 0 ? '(any)' : ''}</span></span>
            <div className="digest-chips" role="group" aria-labelledby="dp-label">
              {PRIORITIES.map(p => (
                <button key={p} type="button" className="chip" aria-pressed={selectedPriorities.includes(p)} onClick={() => togglePriority(p)}>
                  <Seal priority={p} size="sm" /> {p}
                </button>
              ))}
            </div>
          </div>

          <div className="digest-field">
            <span className="label" id="dt-label">Type <span className="digest-any">{selectedTypes.length === 0 ? '(any)' : ''}</span></span>
            <div className="digest-chips" role="group" aria-labelledby="dt-label">
              {EMAIL_TYPES.map(t => (
                <button key={t} type="button" className={`chip g-${TYPE_META[t].group}`} aria-pressed={selectedTypes.includes(t)} onClick={() => toggleType(t)}>
                  {TYPE_META[t].label}
                </button>
              ))}
            </div>
            {selectedTypes.length > 0 && <button type="button" className="btn btn-ghost btn-sm digest-clear" onClick={() => setSelectedTypes([])}>Any type</button>}
          </div>

          <label className="check digest-field">
            <input type="checkbox" checked={cguOnly} onChange={e => setCguOnly(e.target.checked)} />
            <span>Only emails from CGU addresses</span>
          </label>

          <hr className="rule" />

          <div className="digest-field">
            <label className="label" htmlFor="digest-max">
              Use <span className="num">{using}</span> of <span className="num">{matchingCount}</span> matching {matchingCount === 1 ? 'email' : 'emails'}
            </label>
            <input id="digest-max" className="range" type="range" min={1} max={sliderMax} value={using} disabled={matchingCount <= 1}
              onChange={e => setMaxEmails(Number(e.target.value))} />
            {capped && (
              <div className="callout callout-warn" style={{ marginTop: 10 }}>
                <CircleAlert size={17} aria-hidden="true" />
                <span>A digest reads at most <strong className="num">{DIGEST_CAP}</strong> emails, highest priority first, plus any newer email that changes one of their deadlines. Narrow the range or filters to choose which.</span>
              </div>
            )}
          </div>

          <div className="digest-field">
            <label className="label" htmlFor="digest-lang">Write it in</label>
            <select id="digest-lang" className="select" value={digestLang} onChange={e => setDigestLang(e.target.value)}>
              {LANGUAGE_OPTIONS.map(l => <option key={l.api} value={l.api}>{l.label}</option>)}
            </select>
          </div>

          <button type="button" className="btn btn-primary btn-block digest-go" onClick={() => void handleGenerate()} disabled={loading || matchingCount === 0}>
            {loading ? <><Loader2 size={18} className="spin" aria-hidden="true" /> Writing the digest…</> : <><Newspaper size={18} aria-hidden="true" /> {digest ? 'Write a new digest' : 'Write digest'}</>}
          </button>
          {matchingCount === 0 && <p className="hint" style={{ textAlign: 'center' }}>No emails match. Widen the date range or clear a filter.</p>}
        </section>

        <div className="digest-main">
          {error && !loading && (
            <div className="callout callout-danger surface-callout" role="alert" id="digest-error" tabIndex={-1}>
              <XCircle size={18} aria-hidden="true" />
              <div><strong>The digest did not come through</strong><p style={{ marginTop: 2 }}>{error}</p></div>
            </div>
          )}

          {loading && !digest && (
            <section className="surface surface-pad bulletin" role="status" aria-label="Writing the digest">
              <p className="hint" style={{ marginTop: 0 }}>Reading {using} {using === 1 ? 'email' : 'emails'} and writing in {langLabel(digestLang)}. Large digests can take a minute.</p>
              <div className="skeleton" style={{ marginTop: 18 }}><i /><i /><i /><i /><i /><i /></div>
            </section>
          )}

          {digest && resultMeta ? (
            <article className={`surface bulletin ${loading ? 'is-stale' : ''}`} aria-labelledby="bulletin-title">
              <header className="bulletin-head">
                <div>
                  <h2 id="bulletin-title" className="bulletin-title" tabIndex={-1}>Digest for {RANGE_PHRASE[resultMeta.range] ?? resultMeta.range}</h2>
                  <p className="bulletin-meta num">{resultMeta.count} {resultMeta.count === 1 ? 'email' : 'emails'} · {langLabel(resultMeta.lang)} · written {new Date(resultMeta.writtenAt).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}</p>
                </div>
                <button type="button" className="btn btn-sm" onClick={downloadMarkdown}><Download size={15} aria-hidden="true" /> Download .md</button>
              </header>
              <div className="prose bulletin-body">{renderMarkdown(digest, showSource)}</div>
            </article>
          ) : !loading && (
            <section className="surface surface-pad bulletin-empty">
              <Newspaper size={26} aria-hidden="true" />
              <div>
                <h2 className="surface-title">Your digest appears here</h2>
                <p className="surface-note" style={{ fontSize: 15 }}>
                  {matchingCount > 0
                    ? <>It will cover the <span className="num">{previewEmails.length}</span> {previewEmails.length === 1 ? 'email' : 'emails'} listed below, in {langLabel(digestLang)}.</>
                    : 'Pick a range and filters that match at least one email.'}
                </p>
              </div>
            </section>
          )}

          <section className="digest-list" aria-labelledby="digest-list-title">
            <button type="button" className="digest-list-toggle" aria-expanded={showPreview} onClick={() => setShowPreview(v => !v)}>
              <h2 id="digest-list-title">Emails in this digest <span className="num">{previewEmails.length}</span></h2>
              <ChevronDown size={18} aria-hidden="true" style={{ transform: showPreview ? 'rotate(180deg)' : 'none', transition: 'transform 200ms var(--ease-out)' }} />
            </button>
            {showPreview && (previewEmails.length === 0 ? (
              <p className="digest-list-empty">No emails match the current options.</p>
            ) : (
              <>
                <p className="digest-list-note">Highest priority first, newest within each priority.{hasAdded ? ' Newer emails that change a deadline are added at the end.' : ''} This is exactly what is sent, in this order.{resultMeta ? ' Emails the digest does not mention are marked Not cited.' : ''}</p>
                <ol className="digest-rows">
                  {previewEmails.map((e, i) => {
                    const used = resultMeta ? resultMeta.ids.includes(e.id) : null;
                    const due = dueOf(e);
                    const type = TYPE_META[e.emailType] ?? TYPE_META.other;
                    return (
                      <li key={e.id} id={`digest-source-${e.id}`} tabIndex={-1}
                        className={`digest-row surface g-${type.group} ${highlightedSourceId === e.id ? 'is-highlighted' : ''} ${used === false ? 'is-unused' : ''}`}>
                        <span className="num digest-row-id">#{e.id}</span>
                        <Seal priority={e.priority} size="sm" />
                        <span className="digest-row-main">
                          <span className="digest-row-title"><NoBreakDates text={e.subjectEN || e.subject} /></span>
                          <span className="digest-row-sub num">{i >= selectedCount && <span className="added-newer">Added: newer deadline</span>}{used === false && <span className="not-cited">Not cited</span>}<span className="band-type">{type.label}</span> · received {receivedLabel(e.receivedTime)}{due ? ` · due ${due.iso}` : ''}</span>
                        </span>
                        <button type="button" className="btn btn-sm btn-ghost" onClick={() => onOpenEmail(e.id)}>Open</button>
                      </li>
                    );
                  })}
                </ol>
              </>
            ))}
          </section>
        </div>
      </div>
    </div>
  );
}

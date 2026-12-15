import { useEffect, useRef, useState } from 'react';
import { CheckCircle2, ChevronDown, CircleAlert, CloudDownload, Loader2, XCircle } from 'lucide-react';
import type { AppSettings } from '../lib/settings';
import { Toggle } from '../components/settings/ui';
import { useDefaultState } from '../lib/useDefaultState';
import './fetch.css';

interface FetchPageProps {
  onFetchComplete?: () => void;
  /** Starting values from Settings. */
  defaults: AppSettings['fetch'];
  /** From /api/settings status: null when no mail app works here, undefined while unknown. */
  mailSource: 'Outlook' | 'Apple Mail' | null | undefined;
  /** From /api/settings status; null while unknown. */
  apiKeyConfigured: boolean | null;
  /** Saves Settings > Fetch > auto_fetch; undefined until settings have loaded. */
  onAutoFetchChange?: (on: boolean) => Promise<void>;
}

type Log = { type: 'info' | 'success' | 'error'; msg: string; at: string };

export default function FetchPage({ onFetchComplete, defaults, mailSource, apiKeyConfigured, onAutoFetchChange }: FetchPageProps) {
  const [autoError, setAutoError] = useState<string | null>(null);
  const toggleAutoFetch = async (on: boolean) => {
    setAutoError(null);
    try { await onAutoFetchChange?.(on); } catch (e) { setAutoError(e instanceof Error ? e.message : 'Could not save.'); }
  };
  const [scanLimit, setScanLimit] = useDefaultState(defaults.scan_limit);
  const [maxSummarize, setMaxSummarize] = useDefaultState(defaults.max_to_process);
  const [cguOnly, setCguOnly] = useDefaultState(defaults.cgu_only);
  const [confirmed, setConfirmed] = useState(false);
  // Every progress line of the last fetch. The newest one is always visible while fetching, errors
  // are listed under the result, and the full log opens on request.
  const [logs, setLogs] = useState<Log[]>([]);
  const [showLog, setShowLog] = useState(false);
  const errors = logs.filter(l => l.type === 'error');
  const [fetching, setFetching] = useState(false);
  const [report, setReport] = useState<{ successful: number; failed: number } | null>(null);
  const [counts, setCounts] = useState({ ok: 0, failed: 0 });

  // Last background run, from /api/fetch/auto, refreshed every minute while auto-fetch is on.
  const [autoLast, setAutoLast] = useState<{ at?: string; result?: string }>({});
  useEffect(() => {
    if (!defaults.auto_fetch) return;
    const load = async () => {
      try {
        const res = await fetch('/api/fetch/auto');
        if (res.ok) setAutoLast(await res.json());
      } catch { /* backend not running */ }
    };
    void (async () => { await load(); })();
    const id = window.setInterval(() => { void load(); }, 60_000);
    return () => window.clearInterval(id);
  }, [defaults.auto_fetch]);

  const successRef = useRef(0);
  const failRef = useRef(0);
  const push = (type: Log['type'], msg: string) => setLogs(prev => [...prev, { type, msg, at: new Date().toTimeString().slice(0, 8) }]);

  const handleFetch = async () => {
    if (!confirmed) return;
    setFetching(true);
    setReport(null);
    setLogs([]);
    successRef.current = 0;
    failRef.current = 0;
    setCounts({ ok: 0, failed: 0 });

    try {
      const res = await fetch('/api/fetch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scan_limit: scanLimit, max_to_process: maxSummarize, cgu_only: cguOnly }),
      });
      if (!res.ok) { push('error', `Backend error: ${await res.text()}`); return; }
      if (!res.body) throw new Error('No response body from server');

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() ?? '';
        for (const line of lines) {
          const trimmed = line.trim();
          if (!trimmed.startsWith('data: ')) continue;
          try {
            const event = JSON.parse(trimmed.slice(6)) as { type: string; message: string; progress: number | null };
            if (event.type === 'success') successRef.current++;
            if (event.type === 'error') failRef.current++;
            push(event.type === 'error' ? 'error' : event.type === 'success' || event.type === 'done' ? 'success' : 'info', event.message);
            setCounts({ ok: successRef.current, failed: failRef.current });
            if (event.type === 'done') {
              setReport({ successful: successRef.current, failed: failRef.current });
              onFetchComplete?.();
            }
          } catch (e) {
            console.warn('SSE parse error:', e, trimmed);
          }
        }
      }
    } catch (err) {
      push('error', `Connection failed: ${err}`);
    } finally {
      // Clear "fetching" even if the stream ended without a "done" event.
      setFetching(false);
    }
  };

  // Without a mail app or a key, a fetch can only fail: lock the form and say what still works.
  const blocked = mailSource === null || apiKeyConfigured === false;
  const clamp = (v: string, lo: number, hi: number) => { const n = Number(v); return Number.isFinite(n) ? Math.min(hi, Math.max(lo, Math.round(n))) : lo; };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h1 className="page-title">Fetch mail</h1>
          <p className="page-lede">Reads your newest messages from {mailSource ?? 'your mail app'}, skips anything already saved (forwards included), and turns each new one into an action card in your inbox.</p>
          {onAutoFetchChange && (
            <Toggle label="Fetch automatically"
              description={defaults.auto_fetch
                ? `On: every ${defaults.auto_interval_minutes} min, up to ${defaults.max_to_process} new emails, using CGU AIR quota without asking. ${autoLast.at ? `Last run ${autoLast.at.slice(11, 16)}: ${autoLast.result}` : 'First run within a minute.'}`
                : `Off. When on, summarizes up to ${defaults.max_to_process} new emails every ${defaults.auto_interval_minutes} min while the backend runs. Interval and limits: Settings > Defaults > Fetch.`}
              checked={defaults.auto_fetch} onChange={v => { void toggleAutoFetch(v); }} />
          )}
          {autoError && <p className="hint" role="alert">Auto-fetch not saved: {autoError}</p>}
        </div>
      </div>

      <div className="fetch-layout">
        <section className="surface surface-pad fetch-form" aria-label="Fetch settings">
          <h2 className="surface-title">Before you start</h2>
          <ul className="readiness">
            <li className={mailSource ? 'is-ok' : ''}>
              {mailSource ? <CheckCircle2 size={18} aria-hidden="true" /> : <CircleAlert size={18} aria-hidden="true" />}
              <span>
                <strong>{mailSource === null ? 'No supported mail app on this computer' : mailSource === 'Apple Mail' ? 'Reads mail from Apple Mail' : mailSource ? 'Reads mail from classic Outlook' : 'Mail app must be open and signed in'}</strong>
                {mailSource === null && <small>Fetching needs Outlook on Windows or Apple Mail on a Mac; the inbox still works from saved emails.</small>}
                {mailSource === 'Outlook' && <small>Keep Outlook open and signed in to your CGU account. The new Outlook app cannot be read.</small>}
                {mailSource === 'Apple Mail' && <small>Reads the Inbox of the Apple Mail account with a cgu.edu.tw address. Add it in System Settings &gt; Internet Accounts &gt; Microsoft Exchange.</small>}
              </span>
            </li>
            <li className={apiKeyConfigured ? 'is-ok' : apiKeyConfigured === false ? 'is-bad' : ''}>
              {apiKeyConfigured ? <CheckCircle2 size={18} aria-hidden="true" /> : <CircleAlert size={18} aria-hidden="true" />}
              <span>
                <strong>{apiKeyConfigured === false ? 'CGU AIR key is missing' : 'CGU AIR key is set'}</strong>
                {apiKeyConfigured === false && <small>Add your key in Settings &gt; Connection. It takes a minute and no restart.</small>}
              </span>
            </li>
          </ul>

          <hr className="rule" />

          <fieldset className="fetch-fieldset" disabled={blocked}>
          <div className="fetch-fields">
            <div>
              <label className="label" htmlFor="scan-limit">Recent emails to scan</label>
              <input id="scan-limit" className="input num" type="number" min={5} max={100} value={scanLimit}
                onChange={e => setScanLimit(clamp(e.target.value, 5, 100))} />
              <p className="hint">5 to 100, newest first.</p>
            </div>
            <div>
              <label className="label" htmlFor="max-new">New emails to summarize</label>
              <input id="max-new" className="input num" type="number" min={1} max={50} value={maxSummarize}
                onChange={e => setMaxSummarize(clamp(e.target.value, 1, 50))} />
              <p className="hint">Each one costs 1 CGU AIR call, plus 1 for each picture or scanned PDF page (at most 4 per PDF).</p>
            </div>
          </div>
          <label className="check" style={{ marginTop: 16 }}>
            <input type="checkbox" checked={cguOnly} onChange={e => setCguOnly(e.target.checked)} />
            <span>Only emails from CGU addresses</span>
          </label>

          <div className="callout callout-warn" style={{ marginTop: 20 }}>
            <CircleAlert size={18} aria-hidden="true" />
            <div>
              <label className="check">
                <input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />
                <span>I understand this uses my CGU AIR quota for up to <strong className="num">{maxSummarize}</strong> new {maxSummarize === 1 ? 'email' : 'emails'}.</span>
              </label>
            </div>
          </div>
          </fieldset>

          {fetching && (
            <div className="fetch-progress" role="status">
              <div className="fetch-progress-line"><Loader2 size={17} className="spin" aria-hidden="true" />
                <span className="num">Working… {counts.ok} saved{counts.failed ? `, ${counts.failed} failed` : ''}</span>
              </div>
              <div className="fetch-bar"><i /></div>
              <p className="fetch-current">{logs.at(-1)?.msg ?? 'Connecting…'}</p>
              <p className="hint">Emails with attachments take longer. You can switch tabs; the fetch keeps going.</p>
            </div>
          )}

          {report && (
            <div className={`callout ${report.failed === 0 ? 'callout-ok' : 'callout-danger'}`} style={{ marginTop: 18 }} role="status">
              {report.failed === 0 ? <CheckCircle2 size={18} aria-hidden="true" /> : <XCircle size={18} aria-hidden="true" />}
              <span className="num"><strong>{report.successful} new {report.successful === 1 ? 'email' : 'emails'} added to your inbox</strong>{report.failed > 0 ? `, ${report.failed} failed.` : '.'}</span>
            </div>
          )}

          {errors.length > 0 && (
            <ul className="fetch-errors" role="alert">
              {errors.map((l, i) => <li key={i}>{l.msg}</li>)}
            </ul>
          )}

          {logs.length > 0 && (
            <div className="fetch-log">
              <button type="button" className="btn btn-sm btn-ghost" aria-expanded={showLog} aria-controls="fetch-log" onClick={() => setShowLog(v => !v)}>
                <ChevronDown size={15} aria-hidden="true" style={{ transform: showLog ? 'rotate(180deg)' : 'none' }} /> {showLog ? 'Hide details' : 'Show details'}
              </button>
              {showLog && (
                <div id="fetch-log" className="fetch-log-body" role="region" aria-label="Fetch details" tabIndex={0}>
                  <div>
                    {logs.map((l, i) => <p key={i} className={`log-${l.type}`}><time className="num">{l.at}</time><span>{l.msg}</span></p>)}
                  </div>
                </div>
              )}
            </div>
          )}

          <button type="button" className="btn btn-primary btn-block fetch-go" onClick={() => void handleFetch()} disabled={blocked || !confirmed || fetching}>
            {fetching ? <><Loader2 size={18} className="spin" aria-hidden="true" /> Fetching…</> : <><CloudDownload size={18} aria-hidden="true" /> Fetch and summarize new mail</>}
          </button>
          {blocked
            ? <p className="hint" style={{ textAlign: 'center' }}>Fetching is off on this computer. Inbox, Ask AI and Digest work from saved emails.</p>
            : !confirmed && !fetching && <p className="hint" style={{ textAlign: 'center' }}>Tick the quota box above to enable fetching.</p>}
        </section>

      </div>
    </div>
  );
}

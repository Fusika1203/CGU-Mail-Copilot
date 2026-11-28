import { useState, useRef } from 'react';
import type { AppSettings } from '../lib/settings';
import { useDefaultState } from '../lib/useDefaultState';
import { CloudDownload, AlertTriangle, Terminal, CheckCircle, XCircle, Loader2 } from 'lucide-react';

interface FetchPageProps {
  onFetchComplete?: () => void;
  /** Starting values from Settings. */
  defaults: AppSettings['fetch'];
}

export default function FetchPage({ onFetchComplete, defaults }: FetchPageProps) {
  const [scanLimit, setScanLimit] = useDefaultState(defaults.scan_limit);
  const [maxSummarize, setMaxSummarize] = useDefaultState(defaults.max_to_process);
  const [cguOnly, setCguOnly] = useDefaultState(defaults.cgu_only);
  const [confirmed, setConfirmed] = useState(false);
  const [logs, setLogs] = useState<{ type: 'info' | 'success' | 'error'; msg: string }[]>([]);
  const [fetching, setFetching] = useState(false);
  const [report, setReport] = useState<{ successful: number; failed: number } | null>(null);

  const successRef = useRef(0);
  const failRef = useRef(0);

  const handleFetch = async () => {
    if (!confirmed) return;
    setFetching(true);
    setReport(null);
    setLogs([{ type: 'info', msg: 'Connecting to backend...' }]);
    successRef.current = 0;
    failRef.current = 0;

    try {
      const res = await fetch('/api/fetch', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          scan_limit: scanLimit,
          max_to_process: maxSummarize,
          cgu_only: cguOnly,
        }),
      });

      if (!res.ok) {
        const err = await res.text();
        setLogs(prev => [...prev, { type: 'error', msg: `Backend error: ${err}` }]);
        return;
      }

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
            const logType: 'info' | 'success' | 'error' =
              event.type === 'error' ? 'error' : event.type === 'success' || event.type === 'done' ? 'success' : 'info';
            if (event.type === 'success') successRef.current++;
            if (event.type === 'error') failRef.current++;
            setLogs(prev => [...prev, { type: logType, msg: event.message }]);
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
      setLogs(prev => [...prev, { type: 'error', msg: `Connection failed: ${err}` }]);
    } finally {
      // Always clear the "fetching" state once the stream ends, even if the
      // backend closed the connection without sending a "done" event (e.g. an
      // unexpected crash) — otherwise the UI would stay stuck on "Fetching…" forever.
      setFetching(false);
    }
  };

  return (
    <div style={{ padding: 28 }}>
      <div style={{ marginBottom: 24 }}>
        <h2 style={{ fontSize: 25, fontWeight: 800, color: '#1a1a2e', margin: '0 0 4px', display: 'flex', alignItems: 'center', gap: 8 }}>
          <CloudDownload size={20} color="#667eea" /> Sync Incoming Emails
        </h2>
        <p style={{ color: '#9ca3af', fontSize: 13 }}>Bridge your CGU email inbox directly with the AI copilot directory, scanning unread messages and processing multilingual summaries on the fly.</p>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 300px', gap: 20 }}>
        {/* Left form */}
        <div style={{ background: 'white', borderRadius: 14, border: '1px solid #e8eaf0', padding: 24, boxShadow: '0 2px 8px rgba(0,0,0,0.04)' }}>
          {/* Inputs row */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 20, marginBottom: 20 }}>
            <div>
              <label style={{ fontSize: 10, fontWeight: 700, color: '#9ca3af', letterSpacing: '0.08em', display: 'block', marginBottom: 6 }}>RECENT EMAILS TO SCAN</label>
              <input type="number" value={scanLimit} onChange={e => { const n = Number(e.target.value); setScanLimit(Number.isFinite(n) ? Math.min(100, Math.max(5, n)) : 5); }} min={5} max={100}
                style={{ width: '100%', padding: '10px 12px', border: '1px solid #e8eaf0', borderRadius: 8, fontSize: 13, fontWeight: 600, color: '#1a1a2e', outline: 'none' }} />
              <div style={{ fontSize: 10, color: '#9ca3af', marginTop: 4 }}>Scans newest mail server folders</div>
            </div>
            <div>
              <label style={{ fontSize: 10, fontWeight: 700, color: '#9ca3af', letterSpacing: '0.08em', display: 'block', marginBottom: 6 }}>MAX NEW TO SUMMARIZE</label>
              <input type="number" value={maxSummarize} onChange={e => { const n = Number(e.target.value); setMaxSummarize(Number.isFinite(n) ? Math.min(50, Math.max(1, n)) : 1); }} min={1} max={50}
                style={{ width: '100%', padding: '10px 12px', border: '1px solid #e8eaf0', borderRadius: 8, fontSize: 13, fontWeight: 600, color: '#1a1a2e', outline: 'none' }} />
              <div style={{ fontSize: 10, color: '#9ca3af', marginTop: 4 }}>Restricts concurrent API usage</div>
            </div>
            <div style={{ display: 'flex', alignItems: 'center' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer', fontSize: 10, letterSpacing: '0.06em', color: '#374151', fontWeight: 700 }}>
                <input type="checkbox" checked={cguOnly} onChange={e => setCguOnly(e.target.checked)} style={{ width: 16, height: 16, accentColor: '#667eea' }} />
                CGU DOMAINS ONLY
              </label>
            </div>
          </div>

          {/* Outlook reminder */}
          <div style={{ background: '#eff6ff', border: '1px solid #93c5fd', borderRadius: 10, padding: '12px 16px', marginBottom: 12, display: 'flex', alignItems: 'flex-start', gap: 10 }}>
            <AlertTriangle size={15} color="#2563eb" style={{ marginTop: 1, flexShrink: 0 }} />
            <div style={{ fontSize: 12, color: '#1e40af', lineHeight: 1.5 }}>
              <span style={{ fontWeight: 700 }}>Reminder:</span> Please make sure Microsoft Outlook is open and signed in before starting the fetch. The copilot reads your inbox via the Outlook desktop app.
            </div>
          </div>

          {/* API notice */}
          <div style={{ background: '#fffbeb', border: '1px solid #fcd34d', borderRadius: 10, padding: '12px 16px', marginBottom: 20, display: 'flex', alignItems: 'flex-start', gap: 10 }}>
            <AlertTriangle size={15} color="#d97706" style={{ marginTop: 1, flexShrink: 0 }} />
            <div>
              <div style={{ fontSize: 13, fontWeight: 700, color: '#92400e', marginBottom: 3 }}>API Gateway Notice</div>
              <div style={{ fontSize: 12, color: '#b45309', lineHeight: 1.5 }}>
                Synchronizing or summarizing university documents requires calling the CGU AIR API systems. Standard tokens apply based on your local key allocations. Each email uses ~1 API call (image PDFs may use 2).
              </div>
            </div>
          </div>

          {/* Confirmation */}
          <label style={{ display: 'flex', alignItems: 'flex-start', gap: 10, cursor: 'pointer', marginBottom: 20, padding: '12px 14px', background: '#f8f9fc', borderRadius: 10, border: '1px solid #e8eaf0' }}>
            <input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} style={{ width: 16, height: 16, marginTop: 1, accentColor: '#667eea' }} />
            <div>
              <div style={{ fontSize: 13, fontWeight: 600, color: '#374151' }}>Confirmation Checkbox</div>
              <div style={{ fontSize: 12, color: '#667eea', marginTop: 2 }}>I understand this command may invoke the CGU AIR API to digest new unparsed mail files.</div>
            </div>
          </label>

          {/* Processing indicator — animated spinner + indeterminate bar */}
          {fetching && (
            <div style={{ marginBottom: 16 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                <Loader2 size={16} color="#2563eb" style={{ animation: 'spin 1s linear infinite' }} />
                <span style={{ fontSize: 12, fontWeight: 600, color: '#2563eb' }}>
                  Processing… ({successRef.current} done{failRef.current ? `, ${failRef.current} failed` : ''})
                </span>
              </div>
              <div style={{ position: 'relative', height: 4, background: '#e8eaf0', borderRadius: 3, overflow: 'hidden' }}>
                <div style={{ position: 'absolute', top: 0, bottom: 0, background: 'linear-gradient(90deg,#3b82f6,#2563eb)', borderRadius: 3, animation: 'indeterminate 1.3s ease-in-out infinite' }} />
              </div>
              <div style={{ fontSize: 10, color: '#9ca3af', marginTop: 6 }}>
                This may take a while for emails with attachments. You can switch tabs; the fetch keeps running.
              </div>
            </div>
          )}

          {/* Result */}
          {report && (
            <div style={{ marginBottom: 16, padding: '12px 16px', background: report.failed === 0 ? '#f0fff4' : '#fff5f5', border: `1px solid ${report.failed === 0 ? '#c6f6d5' : '#fed7d7'}`, borderRadius: 10, display: 'flex', alignItems: 'center', gap: 10 }}>
              {report.failed === 0
                ? <CheckCircle size={16} color="#00b894" />
                : <XCircle size={16} color="#ff4b4b" />}
              <span style={{ fontSize: 13, fontWeight: 600, color: report.failed === 0 ? '#276749' : '#c53030' }}>
                {report.successful} emails processed successfully, {report.failed} failed.
              </span>
            </div>
          )}

          {/* Fetch button */}
          <button
            onClick={handleFetch}
            disabled={!confirmed || fetching}
            style={{ width: '100%', padding: '13px', background: confirmed && !fetching ? 'linear-gradient(135deg,#667eea,#764ba2)' : '#e8eaf0', color: confirmed && !fetching ? 'white' : '#9ca3af', border: 'none', borderRadius: 10, fontSize: 13, fontWeight: 700, cursor: confirmed && !fetching ? 'pointer' : 'not-allowed', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8, boxShadow: confirmed && !fetching ? '0 4px 14px rgba(102,126,234,0.4)' : 'none', transition: 'all 0.2s' }}
          >
            <CloudDownload size={16} />
            {fetching ? 'Fetching emails...' : 'Fetch new emails and update dashboard'}
          </button>
        </div>

        {/* Right — logs terminal */}
        <div style={{ background: '#1a1a2e', borderRadius: 14, padding: 20, fontFamily: 'monospace' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 14 }}>
            <Terminal size={14} color="#a78bfa" />
            <span style={{ fontSize: 10, fontWeight: 700, color: '#a78bfa', letterSpacing: '0.08em' }}>LIVE SYNCHRONIZATION LOGS</span>
          </div>
          <div style={{ minHeight: 200, maxHeight: 320, overflowY: 'auto' }}>
            {logs.length === 0 ? (
              <div style={{ color: 'rgba(255,255,255,0.25)', fontSize: 11 }}>Logs are currently empty. Await sync activation...</div>
            ) : (
              logs.map((log, i) => (
                <div key={i} style={{ fontSize: 11, lineHeight: 1.8, color: log.type === 'success' ? '#00b894' : log.type === 'error' ? '#ff4b4b' : 'rgba(255,255,255,0.65)' }}>
                  <span style={{ color: 'rgba(255,255,255,0.25)', marginRight: 8 }}>&gt;</span>{log.msg}
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

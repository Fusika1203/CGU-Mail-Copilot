import { useState, type FormEvent, type ReactNode } from 'react';
import { RefreshCw, CheckCircle2, XCircle, ExternalLink, KeyRound, Loader2, ShieldCheck, Pencil, Trash2 } from 'lucide-react';
import { readError, type SettingsStatus } from '../../lib/settings';
import { Button, Card } from './ui';
import { C } from './theme';

// Where a student gets their own key. Sign in with the CGU Microsoft 365 account, then "Copy the key".
const KEY_PAGE = 'https://air.cgu.edu.tw/mercuryapi/me';

/** `ok` is a check result: tick or cross. null means there is nothing to check, so no icon. */
function Row({ label, ok, value, hint }: { label: string; ok: boolean | null; value: ReactNode; hint?: ReactNode }) {
  const Icon = ok ? CheckCircle2 : XCircle;
  return (
    <div className="settings-status-row">
      <span style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, fontWeight: 600, color: C.text }}>
        {ok === null ? <span style={{ width: 16 }} /> : <Icon size={16} color={ok ? C.success : C.danger} aria-hidden="true" />} {label}
      </span>
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: 13, color: C.ink, overflowWrap: 'anywhere' }}>{value}</div>
        {hint && <div style={{ fontSize: 12, color: C.muted, marginTop: 3, lineHeight: 1.5 }}>{hint}</div>}
      </div>
    </div>
  );
}

type Note = { tone: 'ok' | 'warn' | 'bad'; text: string } | null;

/** Enter, check, replace or remove the CGU AIR key. The key goes to the backend once and is never sent back. */
function ApiKeyField({ configured, onChanged }: { configured: boolean; onChanged: () => Promise<void> }) {
  const [editing, setEditing] = useState(false);
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState<'save' | 'check' | 'remove' | null>(null);
  const [note, setNote] = useState<Note>(null);
  const showForm = !configured || editing;

  const call = async (what: 'save' | 'check' | 'remove', init: RequestInit, path = '/api/settings/api-key') => {
    setBusy(what); setNote(null);
    try {
      const res = await fetch(path, { headers: { 'Content-Type': 'application/json' }, ...init });
      if (!res.ok) { setNote({ tone: 'bad', text: await readError(res) }); return null; }
      return await res.json() as { warning?: string | null };
    } catch {
      setNote({ tone: 'bad', text: 'The backend is not running. Start the app again and retry.' });
      return null;
    } finally {
      setBusy(null);
    }
  };

  const save = async (e: FormEvent) => {
    e.preventDefault();
    const body = await call('save', { method: 'PUT', body: JSON.stringify({ api_key: key }) });
    if (!body) return;
    setKey(''); setEditing(false);
    setNote(body.warning ? { tone: 'warn', text: `Saved. ${body.warning}` } : { tone: 'ok', text: 'Saved and checked. Summaries, Ask AI and Digest are ready to use.' });
    await onChanged();
  };

  const check = async () => {
    const body = await call('check', { method: 'POST' }, '/api/settings/api-key/check');
    if (body) setNote(body.warning ? { tone: 'warn', text: body.warning } : { tone: 'ok', text: 'CGU AIR accepted the key.' });
  };

  const remove = async () => {
    if (!window.confirm('Remove the CGU AIR key from this computer? Summaries, Ask AI and Digest stop working until you add a key again.')) return;
    if (await call('remove', { method: 'DELETE' })) { setNote({ tone: 'ok', text: 'Key removed from this computer.' }); await onChanged(); }
  };

  const noteColor = note?.tone === 'ok' ? C.success : note?.tone === 'warn' ? C.warn : C.danger;
  // A status line first, in the same style as the other rows ("Available via Outlook").
  const status = !configured ? 'Not added yet' : editing ? 'Paste a new key to replace the saved one' : 'Saved on this computer';
  return (
    <>
      <div>{status}</div>
      {showForm ? (
        <form onSubmit={e => void save(e)} className="settings-keyrow" style={{ marginTop: 8 }}>
          <label htmlFor="cgu-api-key" className="sr-only">CGU AIR API key</label>
          <input id="cgu-api-key" type="password" className="settings-input" value={key} onChange={e => setKey(e.target.value)}
            placeholder="Paste your key (sk-mercury-…)" autoComplete="off" spellCheck={false} disabled={busy !== null}
            style={{ fontFamily: 'ui-monospace, Consolas, monospace' }} />
          <Button variant="primary" type="submit" disabled={busy !== null || key.trim().length === 0}>
            {busy === 'save' ? <Loader2 size={14} className="settings-spin" aria-hidden="true" /> : <KeyRound size={14} aria-hidden="true" />}
            {busy === 'save' ? 'Checking…' : 'Save key'}
          </Button>
          {configured && <Button variant="secondary" onClick={() => { setEditing(false); setKey(''); setNote(null); }} disabled={busy !== null}>Cancel</Button>}
        </form>
      ) : (
        <div className="settings-keyrow" style={{ marginTop: 8 }}>
          {/* Dots only: the browser never receives any part of the key. */}
          <div className="settings-keybox">
            <KeyRound size={15} aria-hidden="true" />
            <span className="settings-keybox-dots" aria-label="Key hidden">••••••••••••••••</span>
          </div>
          <div className="settings-btn-group" role="group" aria-label="CGU AIR key actions">
            <Button variant="secondary" onClick={() => void check()} disabled={busy !== null}>
              {busy === 'check' ? <Loader2 size={14} className="settings-spin" aria-hidden="true" /> : <ShieldCheck size={14} aria-hidden="true" />} Check
            </Button>
            <Button variant="secondary" onClick={() => { setEditing(true); setNote(null); }} disabled={busy !== null}>
              <Pencil size={14} aria-hidden="true" /> Replace
            </Button>
            <Button variant="secondary" className="settings-btn-danger" onClick={() => void remove()} disabled={busy !== null}>
              {busy === 'remove' ? <Loader2 size={14} className="settings-spin" aria-hidden="true" /> : <Trash2 size={14} aria-hidden="true" />} Remove
            </Button>
          </div>
        </div>
      )}
      {note && <p role={note.tone === 'bad' ? 'alert' : 'status'} style={{ fontSize: 12, color: noteColor, marginTop: 6, lineHeight: 1.5 }}>{note.text}</p>}
    </>
  );
}

export default function ConnectionSection({ status, onRefresh, refreshing }: {
  status: SettingsStatus; onRefresh: () => Promise<void>; refreshing: boolean;
}) {
  return (
    <Card
      title="Connection and data"
      description="How this computer reads your mail, where your data is kept, and how the app reaches CGU AIR. Everything stays on this computer."
      action={<Button variant="ghost" onClick={() => void onRefresh()} disabled={refreshing}><RefreshCw size={14} className={refreshing ? 'settings-spin' : ''} aria-hidden="true" /> Refresh</Button>}
    >
      <Row label="Mail fetch" ok={status.mail_source !== null}
        value={status.mail_source ? `Available via ${status.mail_source}` : 'Not available on this computer'}
        hint={status.mail_source === 'Apple Mail' ? 'Reads the Inbox of the Apple Mail account with a cgu.edu.tw address.' : status.mail_source ? 'Open Outlook and sign in before you fetch.' : 'Fetching real mail needs classic Outlook on Windows, or Apple Mail on a Mac. Inbox, Ask AI and Digest still work from saved emails.'} />
      <Row label="Settings file" ok={status.settings_file_exists || null}
        value={<code className="settings-code">{status.settings_file}</code>}
        hint={status.settings_file_exists ? 'Saved on this computer. Git ignores it, so it is never uploaded.' : 'Not saved yet: the app uses the defaults until you save a change.'} />
      <Row label="Email database" ok={status.email_count > 0}
        value={<><code className="settings-code">{status.db_file}</code> · {status.email_count} email(s)</>}
        hint={status.email_count === 0 ? <>No emails yet. Use Fetch mail, or load the 12 demo emails with <code className="settings-code">python scripts/seed_demo_db.py</code>.</> : 'Saved on this computer. Git ignores it, so it is never uploaded.'} />
      <Row label="CGU AIR API key" ok={status.api_key_configured}
        value={<ApiKeyField configured={status.api_key_configured} onChanged={onRefresh} />}
        hint={<>
          {!status.api_key_configured && <>Each student uses their own key and weekly quota. Sign in at{' '}
            <a href={KEY_PAGE} target="_blank" rel="noreferrer" style={{ color: C.accent, display: 'inline-flex', alignItems: 'center', gap: 3 }}>
              air.cgu.edu.tw/mercuryapi/me <ExternalLink size={11} aria-hidden="true" />
            </a>{' '}with your CGU Microsoft 365 account, click <strong>Copy the key</strong>, and paste it here. </>}
          The key is saved only in the <code className="settings-code">.env</code> file on this computer, which Git ignores. It is never shown again or sent anywhere except CGU AIR.
        </>} />
      <Row label="API base URL" ok={null} value={<code className="settings-code">{status.base_url}</code>}
        hint={<>Advanced: change <code className="settings-code">CGU_BASE_URL</code> in <code className="settings-code">.env</code>, then restart the backend.</>} />
      <Row label="Models" ok={null}
        value={<>Summaries: <code className="settings-code">{status.models.summary}</code> · Pictures: <code className="settings-code">{status.models.vision}</code> · Ask AI: <code className="settings-code">{status.models.ask_ai}</code> · Digest: <code className="settings-code">{status.models.digest}</code></>}
        hint="The saved choice. Change it under AI models below." />
    </Card>
  );
}

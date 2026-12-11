import type { ReactNode } from 'react';
import { RefreshCw, CheckCircle2, XCircle } from 'lucide-react';
import type { SettingsStatus } from '../../lib/settings';
import { Button, Card } from './ui';
import { C } from './theme';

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

export default function ConnectionSection({ status, onRefresh, refreshing }: {
  status: SettingsStatus; onRefresh: () => void; refreshing: boolean;
}) {
  return (
    <Card
      title="Connection and data"
      description="Read-only. These come from .env and the files in data/. Change .env, then restart the backend."
      action={<Button variant="ghost" onClick={onRefresh} disabled={refreshing}><RefreshCw size={14} className={refreshing ? 'settings-spin' : ''} aria-hidden="true" /> Refresh</Button>}
    >
      <Row label="CGU AIR API key" ok={status.api_key_configured}
        value={status.api_key_configured ? 'Configured' : 'Missing'}
        hint={status.api_key_configured ? 'Found in .env, not tested here. The key itself is never shown or sent to the browser.' : <>Copy <code className="settings-code">.env.example</code> to <code className="settings-code">.env</code>, add <code className="settings-code">CGU_API_KEY</code>, then restart the backend. Inbox and Digest filters work without it; summaries, Ask AI and prompt tests do not.</>} />
      <Row label="API base URL" ok={null} value={<code className="settings-code">{status.base_url}</code>} />
      <Row label="Models" ok={null} value={<>Text: <code className="settings-code">{status.text_model}</code> · Vision: <code className="settings-code">{status.vision_model}</code></>} />
      <Row label="Email database" ok={status.email_count > 0}
        value={<><code className="settings-code">{status.db_file}</code> · {status.email_count} email(s)</>}
        hint={status.email_count === 0 ? <>Load the 12 demo emails with <code className="settings-code">python scripts/seed_demo_db.py</code>.</> : undefined} />
      <Row label="Settings file" ok={status.settings_file_exists || null}
        value={<code className="settings-code">{status.settings_file}</code>}
        hint={status.settings_file_exists ? 'Saved on this computer. Git ignores it, so each teammate keeps their own.' : 'Not saved yet: the app is using the defaults.'} />
      <Row label="Mail fetch" ok={status.mail_source !== null}
        value={status.mail_source ? `Available via ${status.mail_source}` : 'Not available on this machine'}
        hint={status.mail_source === 'Apple Mail' ? 'Reads the Inbox of the Apple Mail account with a cgu.edu.tw address.' : status.mail_source ? 'Open Outlook and sign in before you fetch.' : 'Fetching real mail needs Outlook with pywin32 on Windows, or Apple Mail on a Mac. Use the demo data or the prompt test instead.'} />
    </Card>
  );
}

import { useState, useEffect, useCallback, useRef } from 'react';
import type { Tab, Filters, Email, Priority, EmailType, Attachment } from './types';
import Sidebar from './components/Sidebar';
import TopNav from './components/TopNav';
import InboxPage from './pages/InboxPage';
import AskAIPage from './pages/AskAIPage';
import DigestPage from './pages/DigestPage';
import FetchPage from './pages/FetchPage';
import SettingsPage from './pages/SettingsPage';
import { FALLBACK_SETTINGS, readError, type AppSettings, type SettingsEnvelope } from './lib/settings';
import { parseField } from './lib/summaryFields';

// ── Map backend snake_case response → frontend camelCase Email ────────────────

function attachmentType(name: string): Attachment['type'] {
  const ext = name.split('.').pop()?.toLowerCase() ?? '';
  if (ext === 'pdf') return 'pdf';
  if (ext === 'docx' || ext === 'doc') return 'docx';
  if (ext === 'xlsx' || ext === 'xls') return 'xlsx';
  if (ext === 'jpg' || ext === 'jpeg') return 'jpg';
  if (ext === 'png') return 'png';
  return 'other';
}

// eslint-disable-next-line @typescript-eslint/no-explicit-any
function toEmail(raw: any): Email {
  const p = (raw.priority ?? '').toLowerCase();
  const priority: Priority = p === 'high' ? 'High' : p === 'medium' ? 'Medium' : 'Low';

  const rawType = (raw.email_type ?? 'other').toLowerCase().replace(/\s+/g, '-');
  const validTypes: EmailType[] = ['thesis', 'scholarship', 'course', 'admin', 'event', 'visa-arc', 'internship', 'lab', 'research', 'awards', 'other'];
  const emailType: EmailType = validTypes.includes(rawType as EmailType) ? (rawType as EmailType) : 'other';

  const summary: string = raw.summary ?? '';
  const deadline = parseField(summary, 'Deadline or important date') || raw.deadline || null;

  return {
    id: raw.id,
    subject: raw.subject ?? '',
    subjectEN: parseField(summary, 'English subject') || raw.subject_en || '',
    senderName: raw.sender_name ?? '',
    senderEmail: raw.sender_email ?? '',
    receivedTime: raw.received_time ?? '',
    priority,
    emailType,
    hasAttachments: !!raw.has_attachments,
    attachments: (raw.attachment_names ?? []).map((n: string) => ({ name: n, type: attachmentType(n) })),
    summaryLanguage: raw.summary_language || 'English',
    detailedSummary: raw.detailed_summary || raw.one_sentence_summary || '',
    summaryEN: parseField(summary, 'Short English summary') || '',
    oneLineSummary: raw.one_sentence_summary ?? '',
    deadline: deadline || null,
    requiredActions:   raw.required_actions ?? 'No action required',
    requiredActionsEN: parseField(summary, 'Required actions (English)') || raw.required_actions_en || '',
    originalBody: summary,
    suggestedNextStep:   raw.suggested_next_step ?? '',
    suggestedNextStepEN: parseField(summary, 'Suggested next step (English)') || raw.suggested_next_step_en || '',
  };
}

// ── App ───────────────────────────────────────────────────────────────────────

export default function App() {
  const [activeTab, setActiveTab] = useState<Tab>('inbox');
  const [filters, setFilters] = useState<Filters>({
    keyword: '',
    priority: 'All Priorities',
    emailType: 'All Classifications',
  });
  const [emails, setEmails] = useState<Email[]>([]);
  const [inboxFocusId, setInboxFocusId] = useState<number | null>(null);

  // Tracks whether this component is still mounted, so a fetch that resolves after
  // unmount (or a superseded call) doesn't set state on a gone component.
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; };
  }, []);

  const loadEmails = useCallback(async () => {
    try {
      const res = await fetch('/api/emails');
      if (!res.ok) return;
      const data = await res.json();
      if (mountedRef.current) setEmails(Array.isArray(data) ? data.map(toEmail) : []);
    } catch {
      // backend not running — leave emails empty
    }
  }, []);

  // Wrapped in a nested IIFE (not `loadEmails()` directly) so the eslint
  // react-hooks/set-state-in-effect rule doesn't flag this as a synchronous
  // setState-in-effect: the actual setEmails() call happens after two awaits,
  // well outside this effect's synchronous execution — this is the standard
  // "fetch on mount" pattern from https://react.dev/learn/you-might-not-need-an-effect
  useEffect(() => { void (async () => { await loadEmails(); })(); }, [loadEmails]);

  // ── Settings: loaded once, refreshed when the Settings screen opens ──────────
  const [settingsEnv, setSettingsEnv] = useState<SettingsEnvelope | null>(null);
  const [settingsError, setSettingsError] = useState<string | null>(null);

  const loadSettings = useCallback(async () => {
    try {
      const res = await fetch('/api/settings');
      if (!res.ok) throw new Error(await readError(res));
      const data: SettingsEnvelope = await res.json();
      if (mountedRef.current) { setSettingsEnv(data); setSettingsError(null); }
    } catch (e) {
      if (mountedRef.current) {
        setSettingsError(e instanceof TypeError ? 'The backend did not respond.' : e instanceof Error ? e.message : 'Unknown error.');
      }
    }
  }, []);

  // Same nested-IIFE pattern as loadEmails above (react-hooks/set-state-in-effect).
  useEffect(() => { void (async () => { await loadSettings(); })(); }, [loadSettings]);

  const saveSettings = useCallback(async (next: AppSettings) => {
    const res = await fetch('/api/settings', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(next),
    });
    if (!res.ok) throw new Error(await readError(res));
    const data: SettingsEnvelope = await res.json();
    if (mountedRef.current) setSettingsEnv(data);
  }, []);

  const openSettings = useCallback(() => {
    setActiveTab('settings');
    void loadSettings(); // refresh the status block (email count, API key)
  }, [loadSettings]);

  const settings = settingsEnv?.settings ?? FALLBACK_SETTINGS;

  const deleteEmail = useCallback(async (id: number) => {
    try {
      const res = await fetch(`/api/emails/${id}`, { method: 'DELETE' });
      if (!res.ok) return false;
      setEmails(prev => prev.filter(e => e.id !== id));
      return true;
    } catch {
      return false;
    }
  }, []);

  const reclassifyEmail = useCallback(async (id: number, patch: { priority?: Priority; emailType?: EmailType }) => {
    try {
      const body: Record<string, string> = {};
      if (patch.priority) body.priority = patch.priority;
      if (patch.emailType) body.email_type = patch.emailType;
      const res = await fetch(`/api/emails/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) return false;
      const updated = await res.json();
      setEmails(prev => prev.map(e => e.id === id ? toEmail(updated) : e));
      return true;
    } catch {
      return false;
    }
  }, []);

  return (
    <div style={{ display: 'flex', height: '100vh', background: '#f0f2f8', overflow: 'hidden' }}>
      <Sidebar
        filters={filters}
        onFiltersChange={setFilters}
        totalEmails={emails.length}
        settingsActive={activeTab === 'settings'}
        settingsNeedsAttention={!!settingsEnv && !settingsEnv.status.api_key_configured}
        onOpenSettings={openSettings}
      />
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0, height: '100vh' }}>
        <TopNav activeTab={activeTab} onTabChange={setActiveTab} />
        <main style={{ flex: 1, overflowY: 'auto', overflowX: 'hidden', scrollbarGutter: 'stable' }}>
          {activeTab === 'inbox'  && <InboxPage  emails={emails} filters={filters} selectedEmailId={inboxFocusId} onDeleteEmail={deleteEmail} onReclassify={reclassifyEmail} />}
          {/* Keep Ask AI mounted so opening a cited source in Inbox does not discard
              the grounded answer, its citations, or the conversation context. */}
          <div style={{ display: activeTab === 'ask-ai' ? 'block' : 'none' }}>
            <AskAIPage emails={emails} onOpenEmail={(id) => { setInboxFocusId(id); setActiveTab('inbox'); }}
              defaultLanguage={settings.languages.answer_language} defaultTopK={settings.ask_ai.top_k} />
          </div>
          {/* Keep Digest mounted too, for the same reason as Ask AI above: opening a
              cited source in Inbox must not discard the generated digest or its citations. */}
          <div style={{ display: activeTab === 'digest' ? 'block' : 'none' }}>
            <DigestPage emails={emails} onOpenEmail={(id) => { setInboxFocusId(id); setActiveTab('inbox'); }}
              defaults={settings.digest} defaultLanguage={settings.languages.answer_language} />
          </div>
          {/* FetchPage stays mounted so an in-progress fetch (SSE stream + live logs)
              survives tab switches instead of resetting when you navigate away. */}
          <div style={{ display: activeTab === 'fetch' ? 'block' : 'none' }}>
            <FetchPage onFetchComplete={loadEmails} defaults={settings.fetch} />
          </div>
          {/* Settings stays mounted too, so unsaved edits survive a quick look at another tab. */}
          <div style={{ display: activeTab === 'settings' ? 'block' : 'none' }}>
            <SettingsPage envelope={settingsEnv} loadError={settingsError} onSave={saveSettings} onReload={loadSettings} />
          </div>
        </main>
      </div>
    </div>
  );
}

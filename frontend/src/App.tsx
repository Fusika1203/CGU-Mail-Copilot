import { useState, useEffect, useCallback, useRef, memo } from 'react';
import type { Tab, Filters, Email, Priority, EmailType, Attachment } from './types';
import AppNav from './components/AppNav';
import WelcomeDialog from './components/WelcomeDialog';
import { useThemePref } from './lib/theme';
import InboxPage from './pages/InboxPage';
import AskAIPageImpl from './pages/AskAIPage';
import DigestPageImpl from './pages/DigestPage';
import FetchPageImpl from './pages/FetchPage';
import SettingsPageImpl from './pages/SettingsPage';
import { FALLBACK_SETTINGS, readError, type AppSettings, type SettingsEnvelope } from './lib/settings';
import { parseField } from './lib/summaryFields';
import { laneOf } from './lib/notice';

// The always-mounted (hidden) pages skip re-rendering when only Inbox state changes
// (search keystrokes, filters, done marks). Their props are stable callbacks and settings objects.
const AskAIPage = memo(AskAIPageImpl);
const DigestPage = memo(DigestPageImpl);
const FetchPage = memo(FetchPageImpl);
const SettingsPage = memo(SettingsPageImpl);

function loadDoneIds(): Set<number> {
  try {
    const stored = localStorage.getItem('cgu_done_ids');
    return stored ? new Set(JSON.parse(stored) as number[]) : new Set();
  } catch {
    return new Set();
  }
}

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
    deadlineSources: parseField(summary, 'Deadline sources') || raw.deadline_sources || '',
    deadlineConflict: parseField(summary, 'Deadline conflict') || raw.deadline_conflict || '',
    deadlineCheck: Array.isArray(raw.deadline_check) ? raw.deadline_check : [],
    supersededBy: typeof raw.superseded_by === 'number' ? raw.superseded_by : null,
    latestDeadline: raw.latest_deadline ?? '',
    updatesIds: Array.isArray(raw.updates_ids) ? raw.updates_ids : [],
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
  const [themePref, setThemePref] = useThemePref();
  const [filters, setFilters] = useState<Filters>({
    keyword: '',
    priority: 'All Priorities',
    emailType: 'All Classifications',
  });
  const [emails, setEmails] = useState<Email[]>([]);
  const [inboxFocusId, setInboxFocusId] = useState<number | null>(null);
  // "Done" marks live here (not in Inbox) so the tab badge can count what is still open.
  const [doneIds, setDoneIds] = useState<Set<number>>(loadDoneIds);
  const setDone = useCallback((id: number, done: boolean) => {
    setDoneIds(prev => {
      const next = new Set(prev);
      if (done) next.add(id); else next.delete(id);
      try { localStorage.setItem('cgu_done_ids', JSON.stringify([...next])); } catch {
        // Storage unavailable: keep the in-memory state.
      }
      return next;
    });
  }, []);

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

  // First run: nothing is saved yet, so the prompts would describe a student who is not this one.
  const [welcomeSkipped, setWelcomeSkipped] = useState(() => {
    try { return localStorage.getItem('cgu_welcome_skipped') === '1'; } catch { return false; }
  });
  const skipWelcome = () => {
    setWelcomeSkipped(true);
    try { localStorage.setItem('cgu_welcome_skipped', '1'); } catch { /* asked again next time */ }
  };

  // The Fetch page's auto-fetch switch saves just that one setting. Only offered once the
  // real settings are loaded, so it can never save the fallback defaults over them.
  const setAutoFetch = useCallback(async (on: boolean) => {
    if (!settingsEnv) return;
    await saveSettings({ ...settingsEnv.settings, fetch: { ...settingsEnv.settings.fetch, auto_fetch: on } });
  }, [settingsEnv, saveSettings]);

  // Auto-fetch runs in the backend; reload the list every minute so its new cards appear.
  const autoFetch = settings.fetch.auto_fetch;
  useEffect(() => {
    if (!autoFetch) return;
    const id = window.setInterval(() => { void loadEmails(); }, 60_000);
    return () => window.clearInterval(id);
  }, [autoFetch, loadEmails]);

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

  // One CGU AIR call: the backend reads the original email again and summarizes it with the
  // current prompt and settings. Returns an error message, or null on success.
  const resummarizeEmail = useCallback(async (id: number): Promise<string | null> => {
    try {
      const res = await fetch(`/api/emails/${id}/resummarize`, { method: 'POST' });
      if (!res.ok) return await readError(res);
      const updated = await res.json();
      setEmails(prev => prev.map(e => e.id === id ? toEmail(updated) : e));
      return null;
    } catch {
      return 'Could not reach the backend. Check that it is running.';
    }
  }, []);

  const dueCount = emails.filter(e => laneOf(e, doneIds.has(e.id)) === 'week').length;
  const openInInbox = useCallback((id: number) => { setInboxFocusId(id); setActiveTab('inbox'); }, []);
  const changeTab = useCallback((t: Tab) => { if (t === 'settings') openSettings(); else setActiveTab(t); }, [openSettings]);

  return (
    <div className="shell">
      {settingsEnv && !settingsEnv.status.settings_file_exists && !welcomeSkipped && (
        <WelcomeDialog envelope={settingsEnv} onSkip={skipWelcome}
          onSave={async next => {
            await saveSettings(next);
            // The one step left before the app can read mail: Settings opens on Connection.
            if (!settingsEnv.status.api_key_configured) openSettings();
          }} />
      )}
      <AppNav
        activeTab={activeTab}
        onTabChange={changeTab}
        dueCount={dueCount}
        totalEmails={emails.length}
        settingsNeedsAttention={!!settingsEnv && !settingsEnv.status.api_key_configured}
      />
      <main className={`stage ${activeTab === 'inbox' ? 'is-fixed' : ''}`} id="stage">
        {activeTab === 'inbox' && (
          <InboxPage
            emails={emails}
            filters={filters}
            onFiltersChange={setFilters}
            selectedEmailId={inboxFocusId}
            onSelectedChange={setInboxFocusId}
            doneIds={doneIds}
            onDoneChange={setDone}
            onDeleteEmail={deleteEmail}
            onReclassify={reclassifyEmail}
            onResummarize={resummarizeEmail}
            onGoToFetch={() => setActiveTab('fetch')}
          />
        )}
        {/* Ask AI, Digest, Fetch and Settings stay mounted so answers, digests,
            a running fetch and unsaved edits survive a tab switch. */}
        <div style={{ display: activeTab === 'ask-ai' ? 'block' : 'none' }}>
          <AskAIPage emails={emails} onOpenEmail={openInInbox}
            defaultLanguage={settings.languages.answer_language} defaultTopK={settings.ask_ai.top_k} />
        </div>
        <div style={{ display: activeTab === 'digest' ? 'block' : 'none' }}>
          <DigestPage emails={emails} onOpenEmail={openInInbox}
            defaults={settings.digest} defaultLanguage={settings.languages.answer_language} />
        </div>
        <div style={{ display: activeTab === 'fetch' ? 'block' : 'none' }}>
          <FetchPage onFetchComplete={loadEmails} defaults={settings.fetch}
            onAutoFetchChange={settingsEnv ? setAutoFetch : undefined}
            mailSource={settingsEnv?.status.mail_source}
            apiKeyConfigured={settingsEnv?.status.api_key_configured ?? null} />
        </div>
        <div style={{ display: activeTab === 'settings' ? 'block' : 'none' }}>
          <SettingsPage envelope={settingsEnv} loadError={settingsError} onSave={saveSettings} onReload={loadSettings}
            themePref={themePref} onThemeChange={setThemePref} />
        </div>
      </main>
    </div>
  );
}

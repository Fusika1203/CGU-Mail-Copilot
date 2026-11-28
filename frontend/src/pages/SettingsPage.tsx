import { useEffect, useState } from 'react';
import { CheckCircle2, Loader2, MessageSquareText, PlugZap, Save, Settings, SlidersHorizontal, TriangleAlert, UserRound } from 'lucide-react';
import { sameSettings, type AppSettings, type SettingsEnvelope } from '../lib/settings';
import ProfileSection from '../components/settings/ProfileSection';
import PromptsSection from '../components/settings/PromptsSection';
import DefaultsSection from '../components/settings/DefaultsSection';
import ConnectionSection from '../components/settings/ConnectionSection';
import { Button } from '../components/settings/ui';
import { C } from '../components/settings/theme';

type Section = 'profile' | 'prompts' | 'defaults' | 'connection';

const SECTIONS: { id: Section; label: string; hint: string; icon: typeof UserRound }[] = [
  { id: 'profile', label: 'Student profile', hint: 'Who the assistant works for', icon: UserRound },
  { id: 'prompts', label: 'Prompts', hint: 'Edit, preview and test', icon: MessageSquareText },
  { id: 'defaults', label: 'Defaults', hint: 'Ask AI, Digest, Fetch', icon: SlidersHorizontal },
  { id: 'connection', label: 'Connection', hint: 'API key, models, data', icon: PlugZap },
];

interface SettingsPageProps {
  envelope: SettingsEnvelope | null;
  loadError: string | null;
  onSave: (settings: AppSettings) => Promise<void>;
  onReload: () => Promise<void>;
}

export default function SettingsPage({ envelope, loadError, onSave, onReload }: SettingsPageProps) {
  const [section, setSection] = useState<Section>('profile');
  const [draft, setDraft] = useState<AppSettings | null>(envelope?.settings ?? null);
  const [saveState, setSaveState] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle');
  const [saveError, setSaveError] = useState('');
  const [refreshing, setRefreshing] = useState(false);

  const saved = envelope?.settings ?? null;
  const dirty = !!draft && !!saved && !sameSettings(draft, saved);

  // When fresh settings arrive (first load, a save, a refresh), adopt them unless the
  // user has unsaved edits, which must never be overwritten silently.
  const [prevEnvelope, setPrevEnvelope] = useState(envelope);
  if (envelope !== prevEnvelope) {
    const hadEdits = !!draft && !!prevEnvelope && !sameSettings(draft, prevEnvelope.settings);
    setPrevEnvelope(envelope);
    if (envelope && (!draft || !hadEdits)) setDraft(envelope.settings);
  }

  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);

  if (!envelope || !draft) {
    return (
      <div style={{ padding: 28 }}>
        <div style={{ background: 'white', border: `1px solid ${C.border}`, borderRadius: 14, padding: 24, maxWidth: 560 }}>
          {loadError ? (
            <>
              <p style={{ display: 'flex', gap: 8, alignItems: 'center', fontWeight: 700, color: C.danger, fontSize: 14 }}>
                <TriangleAlert size={16} aria-hidden="true" /> Could not load settings
              </p>
              <p style={{ fontSize: 13, color: C.muted, margin: '8px 0 14px', lineHeight: 1.55 }}>{loadError} Check that the backend is running on port 8001.</p>
              <Button variant="primary" onClick={() => void onReload()}>Try again</Button>
            </>
          ) : (
            <p style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 13, color: C.muted }}>
              <Loader2 size={16} className="settings-spin" aria-hidden="true" /> Loading settings…
            </p>
          )}
        </div>
        <SettingsStyles />
      </div>
    );
  }

  const defaults = envelope.defaults;
  const changed: Record<Section, boolean> = {
    profile: !sameSettings({ ...saved!, profile: draft.profile }, saved),
    prompts: JSON.stringify(draft.prompts) !== JSON.stringify(saved!.prompts),
    defaults: ['languages', 'ask_ai', 'digest', 'fetch'].some(k => JSON.stringify(draft[k as keyof AppSettings]) !== JSON.stringify(saved![k as keyof AppSettings])),
    connection: false,
  };

  const save = async () => {
    setSaveState('saving'); setSaveError('');
    try {
      await onSave(draft);
      setSaveState('saved');
      window.setTimeout(() => setSaveState(s => (s === 'saved' ? 'idle' : s)), 2500);
    } catch (e) {
      setSaveState('error');
      setSaveError(e instanceof Error ? e.message : 'Could not save settings.');
    }
  };

  const refresh = async () => {
    setRefreshing(true);
    try { await onReload(); } finally { setRefreshing(false); }
  };

  return (
    <div className="settings-page">
      <header style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 20 }}>
        <div style={{ width: 40, height: 40, borderRadius: 10, background: 'linear-gradient(135deg, #667eea, #764ba2)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <Settings size={20} color="white" aria-hidden="true" />
        </div>
        <div>
          <h1 style={{ fontSize: 20, fontWeight: 800, color: C.ink }}>Settings</h1>
          <p style={{ fontSize: 13, color: C.muted, marginTop: 2 }}>Your profile, prompts and default options. Saved on this computer only.</p>
        </div>
      </header>

      <div className="settings-layout">
        <nav aria-label="Settings sections" className="settings-nav">
          {SECTIONS.map(s => {
            const Icon = s.icon;
            const active = section === s.id;
            return (
              <button key={s.id} type="button" aria-current={active ? 'page' : undefined}
                className={`settings-nav-btn ${active ? 'is-active' : ''}`} onClick={() => setSection(s.id)}>
                <Icon size={17} aria-hidden="true" />
                <span style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', minWidth: 0 }}>
                  <span style={{ fontSize: 13, fontWeight: 700 }}>{s.label}</span>
                  <span className="settings-nav-hint">{s.hint}</span>
                </span>
                {changed[s.id] && <span className="settings-dot" title="Unsaved changes" style={{ marginLeft: 'auto' }} />}
                {s.id === 'connection' && !envelope.status.api_key_configured && (
                  <TriangleAlert size={14} color={C.warn} aria-label="API key missing" style={{ marginLeft: 'auto' }} />
                )}
              </button>
            );
          })}
        </nav>

        <div style={{ minWidth: 0 }}>
          {section === 'profile' && (
            <ProfileSection profile={draft.profile}
              onChange={profile => setDraft({ ...draft, profile })}
              onReset={() => setDraft({ ...draft, profile: defaults.profile })} />
          )}
          {section === 'prompts' && (
            <PromptsSection draft={draft} defaults={defaults} meta={envelope.prompt_meta}
              apiKeyConfigured={envelope.status.api_key_configured}
              onChange={prompts => setDraft({ ...draft, prompts })} />
          )}
          {section === 'defaults' && (
            <DefaultsSection draft={draft}
              onChange={patch => setDraft({ ...draft, ...patch })}
              onReset={() => setDraft({ ...draft, languages: defaults.languages, ask_ai: defaults.ask_ai, digest: defaults.digest, fetch: defaults.fetch })} />
          )}
          {section === 'connection' && (
            <ConnectionSection status={envelope.status} refreshing={refreshing} onRefresh={() => void refresh()} />
          )}
        </div>
      </div>

      <div className="settings-savebar" role="region" aria-label="Save settings">
        <div role="status" aria-live="polite" style={{ fontSize: 13, display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
          {saveState === 'saving' && <><Loader2 size={15} className="settings-spin" aria-hidden="true" /> Saving…</>}
          {saveState === 'saved' && <span style={{ color: C.success, display: 'flex', alignItems: 'center', gap: 6 }}><CheckCircle2 size={15} aria-hidden="true" /> Saved. New emails, Ask AI and Digest use these settings now.</span>}
          {saveState === 'error' && <span style={{ color: C.danger, display: 'flex', alignItems: 'center', gap: 6 }}><TriangleAlert size={15} aria-hidden="true" /> {saveError}</span>}
          {saveState === 'idle' && (dirty
            ? <span style={{ color: C.warn, fontWeight: 600 }}>You have unsaved changes.</span>
            : <span style={{ color: C.faint }}>All changes saved.</span>)}
        </div>
        <div style={{ display: 'flex', gap: 8, flexShrink: 0 }}>
          <Button onClick={() => { setDraft(saved); setSaveState('idle'); }} disabled={!dirty || saveState === 'saving'}>Discard</Button>
          <Button variant="primary" onClick={() => void save()} disabled={!dirty || saveState === 'saving'}>
            <Save size={14} aria-hidden="true" /> Save changes
          </Button>
        </div>
      </div>

      <SettingsStyles />
    </div>
  );
}

function SettingsStyles() {
  return (
    <style>{`
      /* 60px = TopNav height: the page fills the viewport so the save bar always sits at the bottom. */
      .settings-page { padding: 24px 28px 0; max-width: 1180px; margin: 0 auto; min-height: calc(100vh - 60px); display: flex; flex-direction: column; }
      .settings-layout { flex: 1; display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 24px; align-items: start; }
      .settings-nav { position: sticky; top: 16px; display: flex; flex-direction: column; gap: 4px; }
      .settings-nav-btn { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 52px; padding: 8px 12px; border: 1px solid transparent; border-radius: 10px; background: transparent; color: ${C.text}; cursor: pointer; text-align: left; transition: background 150ms ease-out, border-color 150ms ease-out; }
      .settings-nav-btn:hover { background: #e9ecf6; }
      .settings-nav-btn.is-active { background: white; border-color: ${C.border}; color: ${C.accentDark}; box-shadow: 0 1px 3px rgba(26,26,46,0.06); }
      .settings-nav-hint { font-size: 12px; color: ${C.faint}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 150px; }
      .settings-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px 20px; }
      .settings-input { width: 100%; padding: 9px 12px; border: 1px solid ${C.inputBorder}; border-radius: 8px; font-size: 13px; color: ${C.ink}; background: white; font-family: inherit; transition: border-color 150ms ease-out, box-shadow 150ms ease-out; }
      .settings-input::placeholder { color: ${C.faint}; }
      .settings-input:focus-visible, .settings-tags:focus-within { outline: none; border-color: ${C.accent}; box-shadow: 0 0 0 3px rgba(102,126,234,0.2); }
      .settings-mono { font-family: ui-monospace, 'Cascadia Code', Consolas, monospace; font-size: 12.5px; line-height: 1.6; resize: vertical; tab-size: 2; }
      .settings-tags { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; min-height: 40px; padding: 5px 8px; border: 1px solid ${C.inputBorder}; border-radius: 8px; background: white; transition: border-color 150ms ease-out, box-shadow 150ms ease-out; }
      .settings-chip-x { display: inline-flex; align-items: center; justify-content: center; width: 20px; height: 20px; border-radius: 50%; border: none; background: transparent; color: inherit; cursor: pointer; }
      .settings-chip-x:hover { background: rgba(90,103,216,0.15); }
      .settings-btn { display: inline-flex; align-items: center; gap: 6px; min-height: 36px; padding: 0 14px; border-radius: 8px; font-size: 13px; font-weight: 600; cursor: pointer; white-space: nowrap; transition: background 150ms ease-out, border-color 150ms ease-out, opacity 150ms; }
      .settings-btn:disabled { opacity: 0.45; cursor: not-allowed; }
      .settings-btn-primary { background: ${C.accent}; color: white; border: 1px solid ${C.accent}; }
      .settings-btn-primary:hover:not(:disabled) { background: ${C.accentDark}; }
      .settings-btn-secondary { background: white; color: ${C.text}; border: 1px solid ${C.inputBorder}; }
      .settings-btn-secondary:hover:not(:disabled) { background: ${C.subtle}; }
      .settings-btn-ghost { background: transparent; color: ${C.accentDark}; border: 1px solid transparent; padding: 0 10px; }
      .settings-btn-ghost:hover:not(:disabled) { background: ${C.accentSoft}; }
      .settings-btn:focus-visible, .settings-nav-btn:focus-visible, .settings-segment:focus-visible, .settings-var:focus-visible, .settings-switch:focus-visible, .settings-chip-x:focus-visible, .settings-details summary:focus-visible { outline: 2px solid ${C.accent}; outline-offset: 2px; }
      .settings-segmented { display: inline-flex; gap: 4px; padding: 4px; background: #e6e9f3; border-radius: 10px; margin-bottom: 16px; }
      .settings-segment { display: inline-flex; align-items: center; gap: 6px; min-height: 34px; padding: 0 16px; border: none; border-radius: 7px; background: transparent; color: ${C.muted}; font-size: 13px; font-weight: 600; cursor: pointer; }
      .settings-segment.is-active { background: white; color: ${C.accentDark}; box-shadow: 0 1px 3px rgba(0,0,0,0.08); }
      .settings-dot { width: 7px; height: 7px; border-radius: 50%; background: ${C.warn}; flex-shrink: 0; }
      .settings-var { font-family: ui-monospace, Consolas, monospace; font-size: 12px; padding: 5px 9px; border-radius: 6px; border: 1px dashed ${C.accent}; background: ${C.accentSoft}; color: ${C.accentDark}; cursor: pointer; }
      .settings-var:hover { background: #e2e6fc; }
      .settings-details { margin-top: 14px; border-top: 1px solid ${C.border}; padding-top: 10px; }
      .settings-details summary { display: flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 600; color: ${C.text}; cursor: pointer; list-style: none; padding: 4px 0; }
      .settings-details summary::-webkit-details-marker { display: none; }
      .settings-details summary::before { content: '▸'; color: ${C.faint}; transition: transform 150ms; }
      .settings-details[open] summary::before { transform: rotate(90deg); }
      .settings-pre { white-space: pre-wrap; word-break: break-word; font-family: ui-monospace, Consolas, monospace; font-size: 12px; line-height: 1.6; color: ${C.text}; background: ${C.subtle}; border: 1px solid ${C.border}; border-radius: 10px; padding: 12px 14px; max-height: 360px; overflow: auto; }
      .settings-code { font-family: ui-monospace, Consolas, monospace; font-size: 12px; background: ${C.subtle}; border: 1px solid ${C.border}; border-radius: 4px; padding: 0 4px; margin: 0 2px; }
      .settings-result-row { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 12px; padding: 9px 12px; }
      .settings-status-row { display: grid; grid-template-columns: 190px minmax(0, 1fr); gap: 12px; padding: 12px 0; border-bottom: 1px solid ${C.border}; }
      .settings-status-row:last-child { border-bottom: none; }
      .settings-savebar { position: sticky; bottom: 0; z-index: 5; display: flex; align-items: center; justify-content: space-between; gap: 16px; margin: 8px -28px 0; padding: 12px 28px; background: rgba(255,255,255,0.96); backdrop-filter: blur(6px); border-top: 1px solid ${C.border}; }
      .settings-spin { animation: spin 0.9s linear infinite; }
      .sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0,0,0,0); white-space: nowrap; border: 0; }
      @media (max-width: 980px) {
        .settings-layout { grid-template-columns: minmax(0, 1fr); }
        .settings-nav { position: static; flex-direction: row; overflow-x: auto; }
        .settings-nav-btn { width: auto; flex-shrink: 0; }
        .settings-nav-hint { display: none; }
      }
      @media (max-width: 760px) {
        .settings-grid, .settings-result-row, .settings-status-row { grid-template-columns: minmax(0, 1fr); }
      }
      @media (prefers-reduced-motion: reduce) {
        .settings-spin { animation: none; }
        .settings-page * { transition: none !important; }
      }
    `}</style>
  );
}

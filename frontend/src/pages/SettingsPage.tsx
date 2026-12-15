import { useEffect, useState } from 'react';
import { CheckCircle2, Loader2, MessageSquareText, PlugZap, Save, SlidersHorizontal, TriangleAlert, UserRound } from 'lucide-react';
import { sameSettings, type AppSettings, type SettingsEnvelope } from '../lib/settings';
import type { ThemePref } from '../lib/theme';
import ThemeSwitch from '../components/ThemeSwitch';
import ProfileSection from '../components/settings/ProfileSection';
import PromptsSection from '../components/settings/PromptsSection';
import DefaultsSection from '../components/settings/DefaultsSection';
import ConnectionSection from '../components/settings/ConnectionSection';
import ModelsSection from '../components/settings/ModelsSection';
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
  themePref: ThemePref;
  onThemeChange: (p: ThemePref) => void;
}

export default function SettingsPage({ envelope, loadError, onSave, onReload, themePref, onThemeChange }: SettingsPageProps) {
  // Opens on Connection until a CGU AIR key is saved, so a new student starts with the one required step.
  const [pickedSection, setSection] = useState<Section | null>(null);
  const section: Section = pickedSection ?? (envelope && !envelope.status.api_key_configured ? 'connection' : 'profile');
  const [draft, setDraft] = useState<AppSettings | null>(envelope?.settings ?? null);
  const [saveState, setSaveState] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle');
  const [saveError, setSaveError] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  // Bumped by Discard: clears the Write-my-prompt message about the old draft
  const [resetCount, setResetCount] = useState(0);
  // Save and Discard wait while the AI writes the prompt, so its reply cannot land on a reset draft
  const [promptWriting, setPromptWriting] = useState(false);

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
      <div className="page">
        <div className="surface surface-pad" style={{ maxWidth: 560 }}>
          {loadError ? (
            <>
              <p style={{ display: 'flex', gap: 8, alignItems: 'center', fontWeight: 650, color: C.danger, fontSize: 14 }}>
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
    connection: JSON.stringify(draft.models) !== JSON.stringify(saved!.models),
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
    <div className="page settings-page">
      <div className="page-head">
        <div>
          <h1 className="page-title">Settings</h1>
          <p className="page-lede">Who the assistant works for, how it writes, and what each page starts with. Saved on this computer only.</p>
        </div>
        <div className="settings-appearance">
          <span className="label" style={{ marginBottom: 0 }}>Appearance</span>
          <ThemeSwitch value={themePref} onChange={onThemeChange} />
        </div>
      </div>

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
                  <span style={{ fontSize: 13.5, fontWeight: 650 }}>{s.label}</span>
                  <span className="settings-nav-hint">{s.hint}</span>
                </span>
                {changed[s.id] && <span className="settings-dot" title="Unsaved changes" style={{ marginLeft: 'auto' }} />}
                {s.id === 'connection' && !envelope.status.api_key_configured && (
                  <span className="attention-dot" role="img" aria-label="API key missing" style={{ marginLeft: 'auto' }} />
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
          {/* Stays mounted so a running "Write my prompt" call survives a section switch */}
          <div hidden={section !== 'prompts'}>
            <PromptsSection draft={draft} defaults={defaults} meta={envelope.prompt_meta}
              apiKeyConfigured={envelope.status.api_key_configured} resetCount={resetCount}
              onWritingChange={setPromptWriting}
              onChange={patch => setDraft(d => d && { ...d, prompts: { ...d.prompts, ...patch } })} />
          </div>
          {section === 'defaults' && (
            <DefaultsSection draft={draft}
              onChange={patch => setDraft({ ...draft, ...patch })}
              onReset={() => setDraft({ ...draft, languages: defaults.languages, ask_ai: defaults.ask_ai, digest: defaults.digest, fetch: defaults.fetch })} />
          )}
          {section === 'connection' && (
            <>
              <ConnectionSection status={envelope.status} refreshing={refreshing} onRefresh={refresh} />
              <ModelsSection models={draft.models} meta={envelope.model_meta} apiKeyConfigured={envelope.status.api_key_configured}
                onChange={models => setDraft({ ...draft, models })} />
            </>
          )}
        </div>
      </div>

      <div className="settings-savebar" role="region" aria-label="Save settings">
        <div role="status" aria-live="polite" style={{ fontSize: 13, display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
          {saveState === 'saving' && <><Loader2 size={15} className="settings-spin" aria-hidden="true" /> Saving…</>}
          {saveState === 'saved' && <span style={{ color: 'var(--ok)', display: 'flex', alignItems: 'center', gap: 6 }}><CheckCircle2 size={15} aria-hidden="true" /> Saved. New emails, Ask AI and Digest use these settings now.</span>}
          {saveState === 'error' && <span style={{ color: 'var(--danger)', display: 'flex', alignItems: 'center', gap: 6 }}><TriangleAlert size={15} aria-hidden="true" /> {saveError}</span>}
          {saveState === 'idle' && (dirty
            ? <span style={{ color: 'var(--warn)', fontWeight: 600 }}>You have unsaved changes.</span>
            : <span style={{ color: 'var(--ink-3)' }}>All changes saved.</span>)}
        </div>
        <div style={{ display: 'flex', gap: 8, flexShrink: 0 }}>
          <Button onClick={() => { setDraft(saved); setSaveState('idle'); setResetCount(n => n + 1); }} disabled={!dirty || saveState === 'saving' || promptWriting}>Discard</Button>
          <Button variant="primary" onClick={() => void save()} disabled={!dirty || saveState === 'saving' || promptWriting}>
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
      /* The page fills the viewport so the save bar always sits at the bottom. */
      .settings-page { max-width: 1240px; padding-bottom: 0; min-height: calc(100dvh - var(--header-h) - var(--tabbar-h)); display: flex; flex-direction: column; }
      .settings-layout { flex: 1; display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 24px; align-items: start; }
      .settings-nav { position: sticky; top: 16px; display: flex; flex-direction: column; gap: 4px; }
      .settings-nav-btn { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 48px; padding: 6px 10px; border: 1px solid transparent; border-radius: var(--r-control); background: transparent; color: var(--ink); cursor: pointer; text-align: left; transition: background 150ms ease-out, border-color 150ms ease-out; }
      .settings-nav-btn:hover { background: var(--surface-3); }
      .settings-nav-btn.is-active { background: var(--accent-soft); color: var(--accent-ink); }
      .settings-nav-btn.is-active .settings-nav-hint { color: var(--ink-3); }
      .settings-nav-hint { font-size: 12.5px; color: var(--ink-3); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 150px; }
      .settings-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px 20px; }
      .settings-input { width: 100%; min-height: 36px; padding: 7px 11px; border: 1px solid ${C.inputBorder}; border-radius: var(--r-control); font-size: 14.5px; color: ${C.ink}; background: var(--surface); font-family: inherit; transition: border-color 150ms ease-out, box-shadow 150ms ease-out; }
       select.settings-input { appearance: none; padding-right: 36px; background: var(--surface) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' fill='none' stroke='%23868e99' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M1 1.5 6 6.5l5-5'/%3E%3C/svg%3E") no-repeat right 13px center; }
      .settings-input::placeholder, .settings-tags input::placeholder { color: var(--placeholder); }
      .settings-input:focus-visible, .settings-tags:focus-within { outline: none; border-color: ${C.accent}; box-shadow: 0 0 0 3px var(--focus-ring); }
      .settings-mono { font-family: ui-monospace, 'Cascadia Code', Consolas, monospace; font-size: 12.5px; line-height: 1.6; resize: vertical; tab-size: 2; }
      .settings-tags { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; min-height: 36px; padding: 4px 8px; border: 1px solid ${C.inputBorder}; border-radius: var(--r-control); background: var(--surface); transition: border-color 150ms ease-out, box-shadow 150ms ease-out; }
      .settings-chip-x { display: inline-flex; align-items: center; justify-content: center; width: 20px; height: 20px; border-radius: 50%; border: none; background: transparent; color: inherit; cursor: pointer; }
      .settings-chip-x:hover { background: var(--accent-soft-hover); }
      .settings-btn { display: inline-flex; align-items: center; gap: 7px; min-height: 34px; padding: 0 13px; border-radius: var(--r-control); font-size: 14px; font-weight: 600; cursor: pointer; white-space: nowrap; transition: background 150ms ease-out, border-color 150ms ease-out, opacity 150ms; }
      .settings-btn:disabled { opacity: 0.45; cursor: not-allowed; }
      .settings-btn-primary { background: ${C.accent}; color: var(--on-accent); border: 1px solid ${C.accent}; }
      .settings-btn-primary:hover:not(:disabled) { filter: brightness(0.92); }
      .settings-btn-secondary { background: var(--surface); color: ${C.text}; border: 1px solid ${C.inputBorder}; }
      .settings-btn-secondary:hover:not(:disabled) { background: ${C.subtle}; }
      .settings-btn-ghost { background: transparent; color: ${C.accentDark}; border: 1px solid transparent; padding: 0 10px; }
      .settings-btn-ghost:hover:not(:disabled) { background: ${C.accentSoft}; }
      /* CGU AIR key: the saved key and the input share one shape, actions sit in one joined group */
      .settings-keyrow { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
      .settings-keyrow > .settings-input, .settings-keybox { flex: 1 1 240px; max-width: 400px; }
      .settings-keybox { display: flex; align-items: center; gap: 9px; min-height: 36px; padding: 0 11px; border: 1px solid ${C.inputBorder}; border-radius: var(--r-control); background: ${C.subtle}; color: ${C.muted}; }
      .settings-keybox-dots { font-family: ui-monospace, Consolas, monospace; letter-spacing: 2px; color: ${C.text}; }
      .settings-btn-group { display: inline-flex; }
      .settings-btn-group .settings-btn { border-radius: 0; }
      .settings-btn-group .settings-btn + .settings-btn { margin-left: -1px; }
      .settings-btn-group .settings-btn:first-child { border-radius: var(--r-control) 0 0 var(--r-control); }
      .settings-btn-group .settings-btn:last-child { border-radius: 0 var(--r-control) var(--r-control) 0; }
      .settings-btn-group .settings-btn:focus-visible { position: relative; z-index: 1; }
      .settings-btn-danger { color: ${C.danger}; }
      .settings-btn:focus-visible, .settings-nav-btn:focus-visible, .settings-segment:focus-visible, .settings-var:focus-visible, .settings-switch:focus-visible, .settings-chip-x:focus-visible, .settings-details summary:focus-visible { outline: 2px solid ${C.accent}; outline-offset: 2px; }
      .settings-segmented { display: inline-flex; gap: 2px; padding: 2px; background: var(--surface-3); border-radius: 7px; margin-bottom: 16px; }
      .settings-segment { display: inline-flex; align-items: center; gap: 6px; min-height: 30px; padding: 0 12px; border: none; border-radius: 5px; background: transparent; color: var(--ink-2); font-size: 14px; font-weight: 600; cursor: pointer; }
      .settings-segment.is-active { background: var(--surface); color: var(--ink); box-shadow: var(--shadow-sm); }
      /* AI models: one card per preset, the chosen one highlighted */
      .settings-choices { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
      .settings-choice { display: flex; align-items: flex-start; gap: 10px; padding: 12px 14px; border: 1px solid ${C.inputBorder}; border-radius: var(--r-card); background: var(--surface); cursor: pointer; transition: border-color 150ms ease-out, background 150ms ease-out; }
      .settings-choice:hover { border-color: ${C.accent}; }
      .settings-choice.is-active { border-color: ${C.accent}; background: ${C.accentSoft}; }
      .settings-choice input { margin-top: 3px; accent-color: ${C.accent}; flex-shrink: 0; }
      .settings-choice:has(input:focus-visible) { outline: 2px solid ${C.accent}; outline-offset: 2px; }
      .settings-choice-badge { font-size: 11px; font-weight: 650; padding: 1px 7px; border-radius: 999px; background: ${C.accent}; color: var(--on-accent); }
      .settings-choice-models { display: flex; flex-wrap: wrap; gap: 2px 10px; margin-top: 6px; font-size: 12px; color: ${C.muted}; }
      .settings-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--medium); flex-shrink: 0; }
      .settings-var { font-family: inherit; font-size: 13px; padding: 5px 9px; border-radius: 6px; border: 1px dashed ${C.accent}; background: ${C.accentSoft}; color: ${C.accentDark}; cursor: pointer; }
      .settings-var:hover { background: var(--accent-soft-hover); }
      .settings-details { margin-top: 14px; border-top: 1px solid ${C.border}; padding-top: 10px; }
      .settings-details summary { display: flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 600; color: ${C.text}; cursor: pointer; list-style: none; padding: 4px 0; }
      .settings-details summary::-webkit-details-marker { display: none; }
      .settings-details summary::before { content: ''; width: 6px; height: 6px; margin: 0 4px 0 2px; border-right: 1.5px solid ${C.faint}; border-bottom: 1.5px solid ${C.faint}; transform: rotate(-45deg); transition: transform 150ms; }
      .settings-details[open] summary::before { transform: rotate(45deg); }
      .settings-pre { white-space: pre-wrap; word-break: break-word; font-family: ui-monospace, Consolas, monospace; font-size: 12px; line-height: 1.6; color: ${C.text}; background: ${C.subtle}; border: 1px solid ${C.border}; border-radius: var(--r-card); padding: 12px 14px; max-height: 360px; overflow: auto; }
      .settings-code { font-family: ui-monospace, Consolas, monospace; font-size: 12px; background: ${C.subtle}; border: 1px solid ${C.border}; border-radius: 4px; padding: 0 4px; margin: 0 2px; }
      .settings-result-row { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 12px; padding: 9px 12px; }
      .settings-status-row { display: grid; grid-template-columns: 190px minmax(0, 1fr); gap: 12px; padding: 12px 0; border-bottom: 1px solid ${C.border}; }
      .settings-status-row:last-child { border-bottom: none; }
      .settings-savebar { position: sticky; bottom: 0; z-index: 5; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px 16px; margin: 8px -32px 0; padding: 12px 32px; background: var(--surface); color: var(--ink); border-top: 1px solid var(--line); }
      @media (max-width: 860px) { .settings-savebar { margin: 8px -16px 0; padding: 10px 16px; } }
      .settings-spin { animation: spin 0.9s linear infinite; }
      @media (max-width: 980px) {
        .settings-layout { grid-template-columns: minmax(0, 1fr); }
        .settings-nav { position: static; flex-direction: row; flex-wrap: wrap; }
        .settings-nav-btn { width: auto; flex: 1 1 calc(50% - 4px); min-height: 46px; }
        .settings-nav-hint { display: none; }
      }
      @media (max-width: 760px) {
        .settings-grid, .settings-result-row, .settings-status-row, .settings-choices { grid-template-columns: minmax(0, 1fr); }
      }
      @media (prefers-reduced-motion: reduce) {
        .settings-spin { animation: none; }
        .settings-page * { transition: none !important; }
      }
    `}</style>
  );
}

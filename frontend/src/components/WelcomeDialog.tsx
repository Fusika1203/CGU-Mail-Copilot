import { useEffect, useRef, useState } from 'react';
import { Loader2 } from 'lucide-react';
import {
  CHINESE_OPTIONS, DEGREE_OPTIONS, LANGUAGE_OPTIONS, STAGE_OPTIONS,
  type ApiLanguage, type AppSettings, type DegreeLevel, type SettingsEnvelope,
} from '../lib/settings';
import { Button, Field, Grid, Select, TagInput, TextInput, Toggle } from './settings/ui';

const BROWSER_LANGUAGES: Record<string, ApiLanguage> = {
  vi: 'Vietnamese', zh: 'Traditional Chinese', ja: 'Japanese', ko: 'Korean', th: 'Thai',
  id: 'Indonesian', fr: 'French', de: 'German', hi: 'Hindi',
};

/** Asked once, before any setting is saved (PERS-2). The sample profile is a master's student
    interested in AI, so without this every new student gets priorities meant for someone else. */
export default function WelcomeDialog({ envelope, onSave, onSkip }: {
  envelope: SettingsEnvelope;
  onSave: (settings: AppSettings) => Promise<void>;
  onSkip: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [language, setLanguage] = useState<ApiLanguage>(() => BROWSER_LANGUAGES[navigator.language.slice(0, 2).toLowerCase()] ?? 'English');
  // No degree is picked in advance: a wrong one that is easy to miss is worse than one more click.
  const [degree, setDegree] = useState<DegreeLevel | ''>('');
  const [profile, setProfile] = useState({ ...envelope.settings.profile, interests: [] as string[] });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => { if (!ref.current?.open) ref.current?.showModal(); }, []);

  const save = async () => {
    if (!degree || saving) return;
    setSaving(true);
    setError('');
    try {
      await onSave({
        ...envelope.settings,
        profile: { ...profile, degree_level: degree },
        languages: { summary_language: language, answer_language: language },
      });
    } catch (e) {
      setError(e instanceof TypeError ? 'The backend did not respond. Check that it is running, then try again.' : e instanceof Error ? e.message : 'Could not save.');
      setSaving(false);
    }
  };

  const emails = envelope.status.email_count;
  return (
    <dialog ref={ref} className="welcome" aria-labelledby="welcome-title" onCancel={e => { e.preventDefault(); if (!saving) onSkip(); }}>
      <form onSubmit={e => { e.preventDefault(); void save(); }}>
        <h1 id="welcome-title" className="welcome-title">Welcome to CGU Mail Copilot</h1>
        <p className="welcome-lede">Tell it who you are, so it can decide which emails matter to you. You can change all of this later in Settings.</p>

        <Grid>
          <Field label="Read summaries in" htmlFor="wc-language"
            helper={emails > 0 ? `For new emails. Your ${emails} saved ${emails === 1 ? 'email keeps its' : 'emails keep their'} language until you summarize again.` : 'An English version is always kept too.'}>
            <Select id="wc-language" value={language} options={LANGUAGE_OPTIONS.map(l => ({ value: l.api, label: l.label }))} onChange={setLanguage} />
          </Field>
          <Field label="Degree" htmlFor="wc-degree">
            <Select id="wc-degree" value={degree} options={[{ value: '' as const, label: 'Choose…' }, ...DEGREE_OPTIONS]} onChange={setDegree} />
          </Field>
          <Field label="Study stage" htmlFor="wc-stage">
            <Select id="wc-stage" value={profile.study_stage} options={STAGE_OPTIONS} onChange={v => setProfile({ ...profile, study_stage: v })} />
          </Field>
          <Field label="Traditional Chinese reading level" htmlFor="wc-chinese">
            <Select id="wc-chinese" value={profile.chinese_level} options={CHINESE_OPTIONS} onChange={v => setProfile({ ...profile, chinese_level: v })} />
          </Field>
          <Field label="Department or program (optional)" htmlFor="wc-program" full>
            <TextInput id="wc-program" value={profile.program} maxLength={120} placeholder="e.g. Department of Nursing"
              onChange={e => setProfile({ ...profile, program: e.target.value })} />
          </Field>
          <Field label="Interests (optional)" htmlFor="wc-interests" full helper="Talks, workshops and internships on these topics are ranked higher. Press Enter after each one.">
            <TagInput id="wc-interests" values={profile.interests} onChange={v => setProfile({ ...profile, interests: v })} placeholder="e.g. public health" />
          </Field>
        </Grid>

        <div className="welcome-toggles">
          <Toggle label="International student with an ARC" checked={profile.international_student} onChange={v => setProfile({ ...profile, international_student: v })} />
          <Toggle label="I live in a campus dormitory" checked={profile.lives_in_dorm} onChange={v => setProfile({ ...profile, lives_in_dorm: v })} />
        </div>

        <p className="welcome-privacy">Saved only on this computer, and sent to CGU AIR with each prompt. Leave out student IDs and phone numbers.</p>
        {error && <p role="alert" className="welcome-error">{error}</p>}
        <div className="welcome-actions">
          <Button variant="ghost" onClick={onSkip} disabled={saving}>Not now</Button>
          <Button type="submit" variant="primary" disabled={!degree || saving}>
            {saving && <Loader2 size={15} className="spin" aria-hidden="true" />} Save and start
          </Button>
        </div>
      </form>
    </dialog>
  );
}

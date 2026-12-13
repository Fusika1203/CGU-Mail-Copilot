import { useEffect, useState } from 'react';
import { ExternalLink, RotateCcw, TriangleAlert } from 'lucide-react';
import {
  modelsFor, readError,
  type ModelInfo, type ModelMeta, type ModelPreset, type ModelSettings, type ModelTask,
} from '../../lib/settings';
import { Button, Card, Field, Grid, Select } from './ui';
import { C } from './theme';

const QUOTA_PAGE = 'https://air.cgu.edu.tw/mercuryapi/me';

const PRESET_TEXT: Record<ModelPreset, { title: string; text: string; badge?: string }> = {
  saver: {
    title: 'Saver',
    text: 'One low-cost model for every job. Uses the least quota, but summaries miss more details and get more dates wrong.',
  },
  balanced: {
    title: 'Balanced',
    badge: 'Recommended',
    text: 'The most accurate model reads each new email and its pictures once. The low-cost model answers Ask AI and writes the Digest.',
  },
  quality: {
    title: 'Best quality',
    text: 'The most accurate model for every job. Ask AI and Digest then use much more quota.',
  },
  custom: {
    title: 'Custom',
    text: 'Choose the model for each job yourself.',
  },
};

const SHORT_TASK: Record<ModelTask, string> = { summary: 'Summaries', vision: 'Pictures', ask_ai: 'Ask AI', digest: 'Digest' };

type ModelList = { models: ModelInfo[]; error: string | null } | null;

/** Which CGU AIR model does each job. A preset for most students, one model per job for the rest. */
export default function ModelsSection({ models, meta, apiKeyConfigured, onChange }: {
  models: ModelSettings; meta: ModelMeta; apiKeyConfigured: boolean; onChange: (models: ModelSettings) => void;
}) {
  // The models this key can use. Listing them is free (no AI call, no quota).
  const [list, setList] = useState<ModelList>(null);
  useEffect(() => {
    void (async () => {
      try {
        const res = await fetch('/api/settings/models');
        setList(res.ok ? await res.json() : { models: [], error: await readError(res) });
      } catch {
        setList({ models: [], error: 'The backend is not running, so the model list could not load.' });
      }
    })();
  }, [apiKeyConfigured]);

  const current = modelsFor(models, meta);
  const known = new Map((list?.models ?? []).map(m => [m.id, m]));
  // Only warn when the list loaded: without it we cannot tell what the key allows.
  const unavailable = known.size > 0 ? [...new Set(Object.values(current))].filter(id => !known.has(id)) : [];

  const pick = (preset: ModelPreset) => {
    // Custom starts from the models in use now, so nothing changes until a job is changed.
    onChange(preset === 'custom' ? { preset, ...current } : { ...models, preset, summary: '', vision: '', ask_ai: '', digest: '' });
  };

  const optionsFor = (task: ModelTask) => {
    const ids = list?.models.length
      ? list.models.filter(m => task !== 'vision' || m.pictures).map(m => m.id)
      : [...new Set(Object.values(meta.presets).flatMap(p => Object.values(p)))];
    if (!ids.includes(current[task])) ids.unshift(current[task]);
    return ids.map(id => ({ value: id, label: known.size > 0 && !known.has(id) ? `${id} (not available with your key)` : id }));
  };

  return (
    <Card
      title="AI models"
      description={<>
        Which CGU AIR model does each job. A stronger model reads emails more accurately but uses more of your weekly quota.
        Changes apply to the next email or question after you save. See how much quota you have used at{' '}
        <a href={QUOTA_PAGE} target="_blank" rel="noreferrer" style={{ color: C.accent, display: 'inline-flex', alignItems: 'center', gap: 3 }}>
          air.cgu.edu.tw/mercuryapi/me <ExternalLink size={11} aria-hidden="true" />
        </a>.
      </>}
      action={models.preset !== meta.default_preset && (
        <Button variant="ghost" onClick={() => pick(meta.default_preset)}><RotateCcw size={14} aria-hidden="true" /> Use recommended</Button>
      )}
    >
      <div role="radiogroup" aria-label="AI model choice" className="settings-choices">
        {(Object.keys(PRESET_TEXT) as ModelPreset[]).map(preset => {
          const info = PRESET_TEXT[preset];
          const uses = preset === 'custom' ? null : meta.presets[preset];
          return (
            <label key={preset} className={`settings-choice ${models.preset === preset ? 'is-active' : ''}`}>
              <input type="radio" name="model-preset" value={preset} checked={models.preset === preset} onChange={() => pick(preset)} />
              <span style={{ minWidth: 0 }}>
                <span style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 14, fontWeight: 650, color: C.ink }}>
                  {info.title}
                  {info.badge && <span className="settings-choice-badge">{info.badge}</span>}
                </span>
                <span style={{ display: 'block', fontSize: 13, color: C.muted, marginTop: 3, lineHeight: 1.5 }}>{info.text}</span>
                {uses && (
                  <span className="settings-choice-models">
                    {(Object.keys(SHORT_TASK) as ModelTask[]).map(t => <span key={t}>{SHORT_TASK[t]}: <code className="settings-code">{uses[t]}</code></span>)}
                  </span>
                )}
              </span>
            </label>
          );
        })}
      </div>

      {models.preset === 'custom' && (
        <div style={{ marginTop: 16 }}>
          <Grid>
            {meta.tasks.map(task => (
              <Field key={task.id} label={task.label} htmlFor={`model-${task.id}`}
                helper={<>{task.description} {known.get(current[task.id])?.note}</>}>
                <Select id={`model-${task.id}`} value={current[task.id]} options={optionsFor(task.id)}
                  onChange={v => onChange({ ...models, preset: 'custom', ...current, [task.id]: v })} />
              </Field>
            ))}
          </Grid>
          {list?.error && <p style={{ fontSize: 12, color: C.muted, marginTop: 10, lineHeight: 1.5 }}>{list.error} Until then, only the recommended models are listed.</p>}
          {known.size > 0 && <p style={{ fontSize: 12, color: C.muted, marginTop: 10, lineHeight: 1.5 }}>Models that cannot read pictures are left out of the pictures list.</p>}
        </div>
      )}

      {unavailable.length > 0 && (
        <p role="alert" style={{ display: 'flex', gap: 6, alignItems: 'flex-start', fontSize: 13, color: C.danger, marginTop: 12, lineHeight: 1.5 }}>
          <TriangleAlert size={15} aria-hidden="true" style={{ flexShrink: 0, marginTop: 2 }} />
          Your key cannot use {unavailable.join(', ')}. Choose another option, or the jobs that use it will fail.
        </p>
      )}
    </Card>
  );
}

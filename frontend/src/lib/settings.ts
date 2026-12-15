// Types and helpers for /api/settings. Mirrors backend/services/settings_store.py.

export type DegreeLevel = "Bachelor's" | "Master's" | 'PhD' | 'Exchange / visiting';
export type StudyStage = 'Coursework' | 'Thesis / research' | 'Graduating this semester';
export type ChineseLevel = 'None' | 'Basic' | 'Intermediate' | 'Fluent';
export type ApiLanguage =
  | 'Vietnamese' | 'English' | 'Traditional Chinese' | 'Japanese' | 'Korean'
  | 'Thai' | 'Indonesian' | 'French' | 'German' | 'Hindi';
export type DigestRangeApi = 'Today' | 'Last 3 days' | 'Last 7 days' | 'Last 30 days' | 'All';
/** Jobs that each use one CGU AIR model (backend/services/model_routing.py). */
export type ModelTask = 'summary' | 'vision' | 'ask_ai' | 'digest';
export type ModelPreset = 'saver' | 'balanced' | 'quality' | 'custom';
/** The four ids are read only when the preset is "custom"; empty means the balanced model. */
export type ModelSettings = { preset: ModelPreset } & Record<ModelTask, string>;

export interface StudentProfile {
  degree_level: DegreeLevel;
  program: string;
  study_stage: StudyStage;
  chinese_level: ChineseLevel;
  international_student: boolean;
  lives_in_dorm: boolean;
  interests: string[];
  priority_contacts: string[];
  low_priority_topics: string[];
  notes: string;
}

export interface AppSettings {
  version: number;
  profile: StudentProfile;
  prompts: { summary_instructions: string; summary_description: string; ask_ai_extra: string; digest_extra: string };
  languages: { summary_language: ApiLanguage; answer_language: ApiLanguage };
  ask_ai: { top_k: number };
  digest: { default_range: DigestRangeApi; include_low_priority: boolean; cgu_only: boolean };
  fetch: { scan_limit: number; max_to_process: number; cgu_only: boolean; auto_fetch: boolean; auto_interval_minutes: number };
  models: ModelSettings;
}

export interface SettingsStatus {
  api_key_configured: boolean;
  base_url: string;
  /** The model each job uses now, from the saved settings. */
  models: Record<ModelTask, string>;
  db_file: string;
  email_count: number;
  settings_file: string;
  settings_file_exists: boolean;
  /** Where Fetch reads mail on this machine; null when fetching cannot work here. */
  mail_source: 'Outlook' | 'Apple Mail' | null;
}

export interface PromptMeta {
  variables: { name: string; description: string }[];
  locked_safety_rule: string;
  locked_output_contract: string;
  max_prompt_chars: number;
  max_extra_chars: number;
  max_description_chars: number;
}

export interface ModelMeta {
  tasks: { id: ModelTask; label: string; description: string }[];
  presets: Record<Exclude<ModelPreset, 'custom'>, Record<ModelTask, string>>;
  default_preset: Exclude<ModelPreset, 'custom'>;
}

/** One entry of GET /api/settings/models: a chat model this key can use. */
export interface ModelInfo {
  id: string;
  pictures: boolean;
  note: string;
}

export interface SettingsEnvelope {
  settings: AppSettings;
  defaults: AppSettings;
  status: SettingsStatus;
  prompt_meta: PromptMeta;
  model_meta: ModelMeta;
}

/** Mirror of model_routing.models_for(): the model each job uses with these settings. */
export function modelsFor(models: ModelSettings, meta: ModelMeta): Record<ModelTask, string> {
  if (models.preset !== 'custom') return { ...meta.presets[models.preset] };
  const fallback = meta.presets[meta.default_preset];
  return {
    summary: models.summary || fallback.summary,
    vision: models.vision || fallback.vision,
    ask_ai: models.ask_ai || fallback.ask_ai,
    digest: models.digest || fallback.digest,
  };
}

// Used only until /api/settings answers (or if the backend is down), so the pages
// still have sensible defaults. The real defaults live in the backend.
export const FALLBACK_SETTINGS: AppSettings = {
  version: 1,
  profile: {
    degree_level: "Master's", program: '', study_stage: 'Coursework', chinese_level: 'Basic',
    international_student: true, lives_in_dorm: false,
    interests: [], priority_contacts: [], low_priority_topics: [], notes: '',
  },
  prompts: { summary_instructions: '', summary_description: '', ask_ai_extra: '', digest_extra: '' },
  languages: { summary_language: 'English', answer_language: 'English' },
  ask_ai: { top_k: 10 },
  digest: { default_range: 'Last 7 days', include_low_priority: true, cgu_only: false },
  fetch: { scan_limit: 20, max_to_process: 10, cgu_only: false, auto_fetch: false, auto_interval_minutes: 30 },
  models: { preset: 'balanced', summary: '', vision: '', ask_ai: '', digest: '' },
};

export const LANGUAGE_OPTIONS: { api: ApiLanguage; label: string }[] = [
  { api: 'English', label: 'English' },
  { api: 'Vietnamese', label: 'Tiếng Việt (Vietnamese)' },
  { api: 'Traditional Chinese', label: '中文繁體 (Traditional Chinese)' },
  { api: 'Thai', label: 'ภาษาไทย (Thai)' },
  { api: 'Indonesian', label: 'Bahasa Indonesia' },
  { api: 'Japanese', label: '日本語 (Japanese)' },
  { api: 'Korean', label: '한국어 (Korean)' },
  { api: 'French', label: 'Français (French)' },
  { api: 'German', label: 'Deutsch (German)' },
  { api: 'Hindi', label: 'हिन्दी (Hindi)' },
];

export const DEGREE_OPTIONS: { value: DegreeLevel; label: string }[] = [
  { value: "Bachelor's", label: "Bachelor's" },
  { value: "Master's", label: "Master's" },
  { value: 'PhD', label: 'PhD' },
  { value: 'Exchange / visiting', label: 'Exchange / visiting' },
];
export const STAGE_OPTIONS: { value: StudyStage; label: string }[] = [
  { value: 'Coursework', label: 'Coursework' },
  { value: 'Thesis / research', label: 'Thesis / research' },
  { value: 'Graduating this semester', label: 'Graduating this semester' },
];
export const CHINESE_OPTIONS: { value: ChineseLevel; label: string }[] = [
  { value: 'None', label: 'None' },
  { value: 'Basic', label: 'Basic' },
  { value: 'Intermediate', label: 'Intermediate' },
  { value: 'Fluent', label: 'Fluent' },
];

export const RANGE_OPTIONS: { api: DigestRangeApi; label: string }[] = [
  { api: 'Today', label: 'Today' },
  { api: 'Last 3 days', label: 'Past 3 days' },
  { api: 'Last 7 days', label: 'Past week' },
  { api: 'Last 30 days', label: 'Past 30 days' },
  { api: 'All', label: 'All saved emails' },
];

/** Reverse-look up a page's display label for an API value; falls back to `fallback`. */
export function labelFor(map: Record<string, string>, apiValue: string, fallback: string): string {
  return Object.keys(map).find(label => map[label] === apiValue) ?? fallback;
}

export function sameSettings(a: AppSettings | null | undefined, b: AppSettings | null | undefined): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

/** FastAPI errors: a string `detail`, or a list of pydantic errors. */
export async function readError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === 'string') return body.detail;
    if (Array.isArray(body?.detail)) {
      return body.detail
        .map((d: { loc?: (string | number)[]; msg?: string }) =>
          `${(d.loc ?? []).filter(p => p !== 'body').join(' › ')}: ${d.msg ?? 'invalid value'}`)
        .join('; ');
    }
  } catch {
    // not JSON
  }
  return `Request failed (HTTP ${res.status}).`;
}

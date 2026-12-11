import { RotateCcw } from 'lucide-react';
import { LANGUAGE_OPTIONS, RANGE_OPTIONS, type AppSettings } from '../../lib/settings';
import { Button, Card, Field, Grid, NumberInput, Select, Toggle } from './ui';

type DefaultsPart = Pick<AppSettings, 'languages' | 'ask_ai' | 'digest' | 'fetch'>;

export default function DefaultsSection({ draft, onChange, onReset }: {
  draft: AppSettings;
  onChange: (patch: Partial<DefaultsPart>) => void;
  onReset: () => void;
}) {
  const { languages, ask_ai, digest, fetch } = draft;
  return (
    <>
      <Card
        title="Languages"
        description="Each new email gets its student-facing summary in the reading language, plus an English version. Emails already saved keep the language they were summarized in."
        action={<Button variant="ghost" onClick={onReset}><RotateCcw size={14} aria-hidden="true" /> Reset all defaults</Button>}
      >
        <Grid>
          <Field label="Inbox summary language" htmlFor="df-summary-lang"
            helper="Used for the summary, required actions and next step of each newly fetched email.">
            <Select id="df-summary-lang" value={languages.summary_language}
              options={LANGUAGE_OPTIONS.map(o => ({ value: o.api, label: o.label }))}
              onChange={v => onChange({ languages: { ...languages, summary_language: v } })} />
          </Field>
          <Field label="Default answer language" htmlFor="df-lang"
            helper="Ask AI and Digest open with this language; you can switch it on each page.">
            <Select id="df-lang" value={languages.answer_language}
              options={LANGUAGE_OPTIONS.map(o => ({ value: o.api, label: o.label }))}
              onChange={v => onChange({ languages: { ...languages, answer_language: v } })} />
          </Field>
        </Grid>
      </Card>

      <Card title="Ask AI" description="How many saved emails Ask AI reads before answering. More context finds more, but answers take longer.">
        <Grid>
          <Field label="Emails per question (1–10)" htmlFor="df-topk">
            <NumberInput id="df-topk" value={ask_ai.top_k} min={1} max={10} onChange={v => onChange({ ask_ai: { top_k: v } })} />
          </Field>
        </Grid>
      </Card>

      <Card title="Digest" description="Starting filters when the Digest page opens.">
        <Grid>
          <Field label="Default date range" htmlFor="df-range">
            <Select id="df-range" value={digest.default_range}
              options={RANGE_OPTIONS.map(o => ({ value: o.api, label: o.label }))}
              onChange={v => onChange({ digest: { ...digest, default_range: v } })} />
          </Field>
        </Grid>
        <div style={{ marginTop: 8 }}>
          <Toggle label="Include Low priority emails" description="Off starts the digest with High and Medium only."
            checked={digest.include_low_priority} onChange={v => onChange({ digest: { ...digest, include_low_priority: v } })} />
          <Toggle label="CGU emails only" description="Skip newsletters and mail from outside the university."
            checked={digest.cgu_only} onChange={v => onChange({ digest: { ...digest, cgu_only: v } })} />
        </div>
      </Card>

      <Card title="Fetch" description="Starting values on the Fetch page, also used by auto-fetch. Each new email costs at least one CGU AIR call, more with attachments.">
        <Grid>
          <Field label="Emails to scan (1–100)" htmlFor="df-scan" helper="Most recent Inbox items to look at.">
            <NumberInput id="df-scan" value={fetch.scan_limit} min={1} max={100} onChange={v => onChange({ fetch: { ...fetch, scan_limit: v } })} />
          </Field>
          <Field label="Maximum to summarize (1–50)" htmlFor="df-max" helper="New emails summarized per run; the rest wait for the next run.">
            <NumberInput id="df-max" value={fetch.max_to_process} min={1} max={50} onChange={v => onChange({ fetch: { ...fetch, max_to_process: v } })} />
          </Field>
        </Grid>
        <div style={{ marginTop: 8 }}>
          <Toggle label="CGU emails only" description="Only summarize mail from cgu.edu.tw or mentioning Chang Gung."
            checked={fetch.cgu_only} onChange={v => onChange({ fetch: { ...fetch, cgu_only: v } })} />
        </div>
        <div style={{ marginTop: 8 }}>
          <Toggle label="Fetch automatically"
            description={`While the backend runs, summarize up to ${fetch.max_to_process} new emails every ${fetch.auto_interval_minutes} minutes. Uses CGU AIR quota without asking each time.`}
            checked={fetch.auto_fetch} onChange={v => onChange({ fetch: { ...fetch, auto_fetch: v } })} />
        </div>
        {fetch.auto_fetch && (
          <Grid>
            <Field label="Check every (10–720 minutes)" htmlFor="df-auto-interval">
              <NumberInput id="df-auto-interval" value={fetch.auto_interval_minutes} min={10} max={720}
                onChange={v => onChange({ fetch: { ...fetch, auto_interval_minutes: v } })} />
            </Field>
          </Grid>
        )}
      </Card>
    </>
  );
}

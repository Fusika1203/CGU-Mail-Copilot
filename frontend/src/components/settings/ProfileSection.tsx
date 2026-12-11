import { useState } from 'react';
import { RotateCcw, ShieldAlert } from 'lucide-react';
import type { StudentProfile, DegreeLevel, StudyStage, ChineseLevel } from '../../lib/settings';
import { Button, Card, Field, Grid, Select, TagInput, TextInput, Toggle } from './ui';
import { C } from './theme';

const DEGREES: { value: DegreeLevel; label: string }[] = [
  { value: "Bachelor's", label: "Bachelor's" },
  { value: "Master's", label: "Master's" },
  { value: 'PhD', label: 'PhD' },
  { value: 'Exchange / visiting', label: 'Exchange / visiting' },
];
const STAGES: { value: StudyStage; label: string }[] = [
  { value: 'Coursework', label: 'Coursework' },
  { value: 'Thesis / research', label: 'Thesis / research' },
  { value: 'Graduating this semester', label: 'Graduating this semester' },
];
const CHINESE: { value: ChineseLevel; label: string }[] = [
  { value: 'None', label: 'None' },
  { value: 'Basic', label: 'Basic' },
  { value: 'Intermediate', label: 'Intermediate' },
  { value: 'Fluent', label: 'Fluent' },
];

export default function ProfileSection({ profile, onChange, onReset }: {
  profile: StudentProfile;
  onChange: (p: StudentProfile) => void;
  onReset: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const set = <K extends keyof StudentProfile>(key: K, value: StudentProfile[K]) => onChange({ ...profile, [key]: value });

  return (
    <>
      <Card
        title="Student profile"
        description={<>The model reads this through <code className="settings-code">{'{{student_profile}}'}</code> to decide whether an email applies to you, for example a dormitory notice when you do not live in a dorm.</>}
        action={confirming ? (
          <span role="group" aria-label="Confirm profile reset" style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
            <span style={{ fontSize: 12.5, color: C.muted }}>Reset to defaults?</span>
            <Button variant="primary" autoFocus onClick={() => { onReset(); setConfirming(false); }}>Confirm</Button>
            <Button variant="ghost" onClick={() => setConfirming(false)}>Cancel</Button>
          </span>
        ) : (
          <Button variant="ghost" onClick={() => setConfirming(true)}><RotateCcw size={14} aria-hidden="true" /> Reset profile</Button>
        )}
      >
        <Grid>
          <Field label="Degree" htmlFor="pf-degree">
            <Select id="pf-degree" value={profile.degree_level} options={DEGREES} onChange={v => set('degree_level', v)} />
          </Field>
          <Field label="Study stage" htmlFor="pf-stage" helper="Thesis stage makes advisor and defense emails weigh more.">
            <Select id="pf-stage" value={profile.study_stage} options={STAGES} onChange={v => set('study_stage', v)} />
          </Field>
          <Field label="Department or program" htmlFor="pf-program">
            <TextInput id="pf-program" value={profile.program} maxLength={120} placeholder="e.g. Department of Artificial Intelligence"
              onChange={e => set('program', e.target.value)} />
          </Field>
          <Field label="Traditional Chinese reading level" htmlFor="pf-chinese">
            <Select id="pf-chinese" value={profile.chinese_level} options={CHINESE} onChange={v => set('chinese_level', v)} />
          </Field>
        </Grid>

        <div style={{ borderTop: `1px solid ${C.border}`, marginTop: 18, paddingTop: 6 }}>
          <Toggle label="International student with an ARC" description="Visa, ARC and health-insurance notices then count as personal."
            checked={profile.international_student} onChange={v => set('international_student', v)} />
          <Toggle label="I live in a campus dormitory" description="When off, notices for dorm residents only are treated as not applying to you."
            checked={profile.lives_in_dorm} onChange={v => set('lives_in_dorm', v)} />
        </div>
      </Card>

      <Card title="What matters to you" description="Press Enter or a comma after each item. Up to 20 items per list.">
        <Grid>
          <Field label="Interests" htmlFor="pf-interests" full helper="Talks, workshops and internships on these topics become Medium instead of Low.">
            <TagInput id="pf-interests" values={profile.interests} onChange={v => set('interests', v)} placeholder="e.g. machine learning" />
          </Field>
          <Field label="Priority contacts" htmlFor="pf-contacts" full helper="Your advisor, lab or offices whose emails always matter.">
            <TagInput id="pf-contacts" values={profile.priority_contacts} onChange={v => set('priority_contacts', v)} placeholder="e.g. your advisor's name, your lab" />
          </Field>
          <Field label="Less relevant topics" htmlFor="pf-low" full helper="Treated as Low unless the email gives you a personal deadline.">
            <TagInput id="pf-low" values={profile.low_priority_topics} onChange={v => set('low_priority_topics', v)} placeholder="e.g. sports events" />
          </Field>
          <Field label="Other notes for the assistant" htmlFor="pf-notes" full
            helper={`${profile.notes.length} / 500 characters`}>
            <textarea id="pf-notes" className="settings-input" rows={3} maxLength={500} value={profile.notes}
              placeholder="e.g. I prefer short summaries. I am a teaching assistant for one course."
              onChange={e => set('notes', e.target.value)} style={{ resize: 'vertical', lineHeight: 1.5 }} />
          </Field>
        </Grid>
        <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start', background: C.subtle, borderRadius: 10, padding: '10px 12px', marginTop: 16 }}>
          <ShieldAlert size={16} color={C.muted} aria-hidden="true" style={{ flexShrink: 0, marginTop: 1 }} />
          <p style={{ fontSize: 12, color: C.muted, lineHeight: 1.55 }}>
            The profile is saved only on this computer (<code className="settings-code">data/settings.json</code>, never committed),
            but it is sent to CGU AIR inside every prompt. Avoid student IDs, phone numbers or anything you would not put in an email.
          </p>
        </div>
      </Card>
    </>
  );
}

import { useState } from 'react';
import { Calendar, Paperclip, CheckCircle, RotateCcw, X, ChevronDown, ChevronUp, Pencil } from 'lucide-react';
import type { Email, Priority, EmailType } from '../../types';
import TypeBadge from './TypeBadge';
import { parseField, SHORT_LANGUAGE_LABEL } from '../../lib/summaryFields';

interface EmailDetailProps {
  email: Email;
  onClose: () => void;
  actionDone: boolean;
  onActionChange: (done: boolean) => void;
  onReclassify: (patch: { priority?: Priority; emailType?: EmailType }) => Promise<boolean>;
}

const PRIORITY_BADGE: Record<string, { bg: string; color: string }> = {
  High:   { bg: '#ff4b4b', color: 'white' },
  Medium: { bg: '#ff8c00', color: 'white' },
  Low:    { bg: '#00b894', color: 'white' },
};

const PRIORITY_OPTIONS: Priority[] = ['High', 'Medium', 'Low'];
const TYPE_OPTIONS: { value: EmailType; label: string }[] = [
  { value: 'thesis', label: 'Thesis' }, { value: 'scholarship', label: 'Scholarship' },
  { value: 'course', label: 'Course' }, { value: 'admin', label: 'Admin' },
  { value: 'event', label: 'Events' }, { value: 'visa-arc', label: 'Visa/ARC' },
  { value: 'internship', label: 'Internship' }, { value: 'lab', label: 'Lab' },
  { value: 'research', label: 'Research' }, { value: 'awards', label: 'Awards' },
  { value: 'other', label: 'Other' },
];

const FILE_ICON: Record<string, string> = {
  pdf: '📄', docx: '📝', xlsx: '📊', jpg: '🖼️', png: '🖼️', other: '📎',
};

// ── Helpers ───────────────────────────────────────────────────────────────────

function fmtDateTime(ts: string): string {
  const d = new Date(ts);
  if (isNaN(d.getTime())) return ts.slice(0, 16);
  return d.toISOString().slice(0, 16).replace('T', ' ') + ' UTC';
}

function cleanSenderEmail(raw: string): string {
  const match = raw.match(/[\w.+%-]+@[\w.-]+\.[a-z]{2,}/i);
  return match ? match[0] : '';
}

function convertRoc(text: string): string {
  return text.replace(/(\d{2,3})年(\d{1,2})月(\d{1,2})日/g, (_, y, m, d) =>
    `${parseInt(y) + 1911}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`
  );
}

const ANALYSIS_FIELDS = [
  'Language detected',
  'People, office, or department to contact',
  'Links, forms, or document numbers',
  'Attachment summary',
];

/** Split a field value into individual items for bullet rendering.
 *  New emails: the LLM writes one item per line, each starting with "- ".
 *  Old emails: everything is on one line — falls back to a single item. */
function splitItems(text: string): string[] {
  return text
    .split('\n')
    .map(line => line.replace(/^\s*[-•]\s*/, '').trim())
    .filter(Boolean);
}

/** Render a field value as a clean bullet list (one row per item). */
function Bullets({ text, color, fontSize = 11 }: { text: string; color: string; fontSize?: number }) {
  const items = splitItems(text);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
      {items.map((it, i) => (
        <div key={i} style={{ display: 'flex', gap: 6, fontSize, color, lineHeight: 1.5 }}>
          {items.length > 1 && <span style={{ opacity: 0.55, flexShrink: 0 }}>•</span>}
          <span>{it}</span>
        </div>
      ))}
    </div>
  );
}

// ── Component ─────────────────────────────────────────────────────────────────

export default function EmailDetail({ email, onClose, actionDone, onActionChange, onReclassify }: EmailDetailProps) {
  // 'local' = the email's summary language (Settings > Defaults when it was fetched).
  const [lang, setLang] = useState<'local' | 'en'>('en');
  const hasLocal = email.summaryLanguage !== 'English' && !!email.detailedSummary;
  const shown = hasLocal ? lang : 'en';
  const [showAnalysis, setShowAnalysis] = useState(true);
  const pb = PRIORITY_BADGE[email.priority] ?? { bg: '#9ca3af', color: 'white' };

  // Manual re-classification (priority / type override)
  const [editing, setEditing] = useState(false);
  const [draftPriority, setDraftPriority] = useState<Priority>(email.priority);
  const [draftType, setDraftType] = useState<EmailType>(email.emailType);
  const [saving, setSaving] = useState(false);

  // Reset the draft whenever a different email is selected or its priority/type change
  // (e.g. reclassified elsewhere). Adjusted during render, not in an Effect, per
  // https://react.dev/learn/you-might-not-need-an-effect — avoids an extra render pass.
  const resetKey = `${email.id}|${email.priority}|${email.emailType}`;
  const [prevResetKey, setPrevResetKey] = useState(resetKey);
  if (resetKey !== prevResetKey) {
    setPrevResetKey(resetKey);
    setDraftPriority(email.priority);
    setDraftType(email.emailType);
    setEditing(false);
  }

  const dirty = draftPriority !== email.priority || draftType !== email.emailType;

  const handleSave = async () => {
    if (!dirty) { setEditing(false); return; }
    setSaving(true);
    const ok = await onReclassify({
      priority: draftPriority !== email.priority ? draftPriority : undefined,
      emailType: draftType !== email.emailType ? draftType : undefined,
    });
    setSaving(false);
    if (ok) setEditing(false);
    else window.alert('Could not save the change. Is the backend running?');
  };

  const handleCancel = () => {
    setDraftPriority(email.priority);
    setDraftType(email.emailType);
    setEditing(false);
  };

  const selectStyle = { width: '100%', padding: '6px 8px', border: '1px solid #e8eaf0', borderRadius: 7, fontSize: 12, color: '#374151', outline: 'none', cursor: 'pointer', background: 'white' } as const;

  const displaySubject = email.subjectEN || email.summaryEN || email.subject;
  const cleanEmail = cleanSenderEmail(email.senderEmail);
  const deadline = email.deadline ? convertRoc(email.deadline) : null;
  const requiredActions = convertRoc(
    shown === 'en' && email.requiredActionsEN ? email.requiredActionsEN : email.requiredActions
  );
  const suggestedNextStep = convertRoc(
    shown === 'en' && email.suggestedNextStepEN ? email.suggestedNextStepEN : email.suggestedNextStep
  );

  const analysisFields = ANALYSIS_FIELDS
    .map(f => ({ label: f, value: convertRoc(parseField(email.originalBody, f)) }))
    .filter(f => f.value && f.value !== 'Not specified' && f.value !== 'None' && f.value !== 'N/A' && f.value !== 'No action required');

  return (
    <div style={{ background: 'white', borderRadius: 16, border: '1px solid #e8eaf0', padding: 28, boxShadow: '0 4px 16px rgba(0,0,0,0.06)', display: 'grid', gridTemplateColumns: '1fr 220px', gap: 28 }}>

      {/* ── Left: main content ── */}
      <div>
        {/* Header */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 4 }}>
          <h2 style={{ fontWeight: 700, fontSize: 17, color: '#1a1a2e', lineHeight: 1.4, margin: 0, flex: 1, paddingRight: 12 }}>
            {displaySubject}
          </h2>
          <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#9ca3af', padding: 4 }}>
            <X size={16} />
          </button>
        </div>

        {/* Original subject (if different from English) */}
        {email.subjectEN && email.subject !== email.subjectEN && (
          <p style={{ fontSize: 11, color: '#b0b7c3', marginBottom: 8, fontStyle: 'italic' }}>
            Original: {email.subject}
          </p>
        )}

        {/* From / date */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginBottom: 20 }}>
          <span style={{ fontSize: 12, color: '#9ca3af' }}>From:</span>
          <strong style={{ fontSize: 12, color: '#374151' }}>{email.senderName}</strong>
          {cleanEmail && (
            <span style={{ fontSize: 11, color: '#9ca3af' }}>{'<'}{cleanEmail}{'>'}</span>
          )}
          <span style={{ color: '#e8eaf0' }}>·</span>
          <span style={{ fontSize: 11, color: '#9ca3af' }}>📅 {fmtDateTime(email.receivedTime)}</span>
        </div>

        {/* Bilingual summary */}
        <div style={{ background: '#fafbfc', border: '1px solid #e8eaf0', borderRadius: 12, padding: 18, marginBottom: 16 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              <span style={{ fontSize: 13 }}>🌐</span>
              <span style={{ fontSize: 11, fontWeight: 700, color: '#667eea', letterSpacing: '0.06em' }}>COPILOT SUMMARY</span>
            </div>
            {hasLocal && (
              <div role="group" aria-label="Summary language" style={{ display: 'flex', gap: 4, background: '#e8eaf0', borderRadius: 8, padding: 3 }}>
                {(['en', 'local'] as const).map(l => (
                  <button
                    key={l}
                    type="button"
                    aria-pressed={shown === l}
                    onClick={() => setLang(l)}
                    style={{ padding: '4px 10px', borderRadius: 6, border: 'none', cursor: 'pointer', fontSize: 11, fontWeight: 600, background: shown === l ? 'white' : 'transparent', color: shown === l ? '#667eea' : '#9ca3af', boxShadow: shown === l ? '0 1px 3px rgba(0,0,0,0.1)' : 'none', transition: 'all 0.12s' }}
                  >
                    {l === 'en' ? 'English (EN)' : SHORT_LANGUAGE_LABEL[email.summaryLanguage] ?? email.summaryLanguage}
                  </button>
                ))}
              </div>
            )}
          </div>
          <p style={{ fontSize: 12, color: '#374151', lineHeight: 1.7, whiteSpace: 'pre-line', margin: 0 }}>
            {shown === 'en' ? email.summaryEN : email.detailedSummary}
          </p>
        </div>

        {/* Analysis details — collapsible */}
        {analysisFields.length > 0 && (
          <div style={{ border: '1px solid #e8eaf0', borderRadius: 12, overflow: 'hidden', marginBottom: 4 }}>
            <button
              onClick={() => setShowAnalysis(v => !v)}
              style={{ width: '100%', padding: '11px 16px', background: '#fafbfc', border: 'none', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <span style={{ fontSize: 11 }}>📋</span>
                <span style={{ fontSize: 11, fontWeight: 700, color: '#9ca3af', letterSpacing: '0.06em' }}>ANALYSIS DETAILS</span>
              </div>
              {showAnalysis ? <ChevronUp size={14} color="#9ca3af" /> : <ChevronDown size={14} color="#9ca3af" />}
            </button>
            {showAnalysis && (
              <div style={{ padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 10 }}>
                {analysisFields.map(({ label, value }) => (
                  <div key={label}>
                    <div style={{ fontSize: 10, fontWeight: 700, color: '#9ca3af', letterSpacing: '0.06em', marginBottom: 3 }}>{label.toUpperCase()}</div>
                    <Bullets text={value} color="#374151" fontSize={12} />
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* ── Right: sidebar ── */}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>

        {/* Classification */}
        <div>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
            <span style={{ fontSize: 10, fontWeight: 700, color: '#9ca3af', letterSpacing: '0.08em' }}>CLASSIFICATION</span>
            {!editing && (
              <button
                onClick={() => setEditing(true)}
                title="Re-classify priority and type"
                style={{ display: 'flex', alignItems: 'center', gap: 3, background: 'none', border: 'none', cursor: 'pointer', color: '#667eea', fontSize: 10, fontWeight: 700, padding: 0 }}
              >
                <Pencil size={11} /> EDIT
              </button>
            )}
          </div>

          {editing ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div>
                <div style={{ fontSize: 9, fontWeight: 700, color: '#b0b7c3', letterSpacing: '0.06em', marginBottom: 3 }}>PRIORITY</div>
                <select value={draftPriority} onChange={e => setDraftPriority(e.target.value as Priority)} style={selectStyle}>
                  {PRIORITY_OPTIONS.map(p => <option key={p} value={p}>{p}</option>)}
                </select>
              </div>
              <div>
                <div style={{ fontSize: 9, fontWeight: 700, color: '#b0b7c3', letterSpacing: '0.06em', marginBottom: 3 }}>EMAIL TYPE</div>
                <select value={draftType} onChange={e => setDraftType(e.target.value as EmailType)} style={selectStyle}>
                  {TYPE_OPTIONS.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
                </select>
              </div>
              <div style={{ display: 'flex', gap: 6, marginTop: 2 }}>
                <button
                  onClick={handleSave}
                  disabled={saving || !dirty}
                  style={{ flex: 1, padding: '6px', background: saving || !dirty ? '#e8eaf0' : '#667eea', color: saving || !dirty ? '#9ca3af' : 'white', border: 'none', borderRadius: 7, fontSize: 11, fontWeight: 700, cursor: saving || !dirty ? 'not-allowed' : 'pointer' }}
                >
                  {saving ? 'Saving…' : 'Save'}
                </button>
                <button
                  onClick={handleCancel}
                  disabled={saving}
                  style={{ flex: 1, padding: '6px', background: 'white', color: '#6b7280', border: '1px solid #e8eaf0', borderRadius: 7, fontSize: 11, fontWeight: 600, cursor: saving ? 'not-allowed' : 'pointer' }}
                >
                  Cancel
                </button>
              </div>
            </div>
          ) : (
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              <TypeBadge type={email.emailType} />
              <span style={{ display: 'inline-block', background: pb.bg, color: pb.color, fontSize: 10, fontWeight: 700, padding: '3px 10px', borderRadius: 6 }}>
                • {email.priority.toUpperCase()}
              </span>
            </div>
          )}
        </div>

        {/* Attachments */}
        {email.attachments.length > 0 && (
          <div>
            <div style={{ fontSize: 10, fontWeight: 700, color: '#9ca3af', letterSpacing: '0.08em', marginBottom: 8 }}>
              <Paperclip size={11} style={{ display: 'inline', marginRight: 4 }} />
              ATTACHMENTS ({email.attachments.length})
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
              {email.attachments.map((att, i) => (
                <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 6, background: '#f8f9fc', border: '1px solid #e8eaf0', borderRadius: 7, padding: '6px 10px' }}>
                  <span style={{ fontSize: 13 }}>{FILE_ICON[att.type] ?? '📎'}</span>
                  <span style={{ fontSize: 11, color: '#374151', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{att.name}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Calendar deadline */}
        {deadline && deadline !== 'Not specified' && (
          <div>
            <div style={{ fontSize: 10, fontWeight: 700, color: '#9ca3af', letterSpacing: '0.08em', marginBottom: 8 }}>CALENDAR DEADLINE</div>
            <div style={{ display: 'flex', alignItems: 'flex-start', gap: 6, background: '#fff5f5', border: '1px solid #fed7d7', borderRadius: 8, padding: '8px 12px' }}>
              <Calendar size={14} color="#ff4b4b" style={{ flexShrink: 0, marginTop: 2 }} />
              <div style={{ fontWeight: 700 }}>
                <Bullets text={deadline} color="#ff4b4b" fontSize={13} />
              </div>
            </div>
          </div>
        )}

        {/* Action checklist */}
        <div>
          <div style={{ fontSize: 10, fontWeight: 700, color: '#9ca3af', letterSpacing: '0.08em', marginBottom: 8 }}>ACTION NEEDED CHECKLIST</div>
          {actionDone || requiredActions === 'No action required' ? (
            <div style={{ background: '#f0fff4', border: '1px solid #c6f6d5', borderRadius: 10, padding: '12px 14px' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 4 }}>
                <CheckCircle size={14} color="#00b894" />
                <span style={{ fontSize: 12, fontWeight: 700, color: '#276749' }}>No Action Required / Finished</span>
              </div>
              <p style={{ fontSize: 11, color: '#48bb78', lineHeight: 1.5, marginBottom: actionDone ? 10 : 0 }}>
                {actionDone ? 'You have marked this action as completed!' : 'This email is informational only.'}
              </p>
              {actionDone && (
                <button onClick={() => onActionChange(false)} style={{ width: '100%', padding: '6px', background: 'white', border: '1px solid #c6f6d5', borderRadius: 7, fontSize: 11, color: '#276749', fontWeight: 600, cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 4 }}>
                  <RotateCcw size={11} /> Restore to Pending
                </button>
              )}
            </div>
          ) : (
            <div style={{ background: '#fff5f5', border: '1px solid #fed7d7', borderRadius: 10, padding: '12px 14px' }}>
              <div style={{ marginBottom: 10 }}>
                <Bullets text={requiredActions} color="#c53030" fontSize={11} />
              </div>
              <button onClick={() => onActionChange(true)} style={{ width: '100%', padding: '6px', background: '#ff4b4b', border: 'none', borderRadius: 7, fontSize: 11, color: 'white', fontWeight: 600, cursor: 'pointer' }}>
                ✓ Mark as Done
              </button>
            </div>
          )}
        </div>

        {/* Suggested next step */}
        {suggestedNextStep && (
          <div style={{ background: '#f5f3ff', border: '1px solid #ddd6fe', borderRadius: 10, padding: '10px 12px' }}>
            <div style={{ fontSize: 10, fontWeight: 700, color: '#7c3aed', marginBottom: 4 }}>💡 SUGGESTED NEXT STEP</div>
            <Bullets text={suggestedNextStep} color="#5b21b6" fontSize={11} />
          </div>
        )}
      </div>
    </div>
  );
}

import type { EmailType } from '../../types';

const TYPE_STYLES: Record<EmailType, { bg: string; color: string; label: string }> = {
  thesis:       { bg: '#ede9fe', color: '#7c3aed', label: 'THESIS' },
  scholarship:  { bg: '#d1fae5', color: '#065f46', label: 'SCHOLARSHIP' },
  course:       { bg: '#dbeafe', color: '#1d4ed8', label: 'COURSE' },
  admin:        { bg: '#f3f4f6', color: '#374151', label: 'ADMIN' },
  event:        { bg: '#fef3c7', color: '#92400e', label: 'EVENT' },
  'visa-arc':   { bg: '#d1fae5', color: '#059669', label: 'VISA/ARC' },
  internship:   { bg: '#e0e7ff', color: '#4338ca', label: 'INTERNSHIP' },
  lab:          { bg: '#e0f2fe', color: '#0369a1', label: 'LAB' },
  research:     { bg: '#fce7f3', color: '#9d174d', label: 'RESEARCH' },
  awards:       { bg: '#fff7ed', color: '#c2410c', label: 'AWARDS' },
  other:        { bg: '#f9fafb', color: '#6b7280', label: 'OTHER' },
};

export default function TypeBadge({ type }: { type: EmailType }) {
  const s = TYPE_STYLES[type] ?? TYPE_STYLES.other;
  return (
    <span style={{ display: 'inline-block', background: s.bg, color: s.color, fontSize: 10, fontWeight: 700, letterSpacing: '0.06em', padding: '3px 8px', borderRadius: 6 }}>
      {s.label}
    </span>
  );
}

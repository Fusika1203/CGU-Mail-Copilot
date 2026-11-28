import { useState, useEffect } from 'react';
import { Paperclip, Trash2, ArrowUpDown, FileText, ChevronLeft, ChevronRight, Pencil } from 'lucide-react';
import type { Email, Priority, EmailType } from '../../types';
import TypeBadge from './TypeBadge';

interface InboxTableProps {
  emails: Email[];
  selectedId: number | null;
  onSelect: (id: number) => void;
  onDelete: (id: number) => void;
  onReclassify: (id: number, patch: { priority?: Priority; emailType?: EmailType }) => Promise<boolean>;
}

function fmtDate(ts: string): string {
  const d = new Date(ts);
  if (isNaN(d.getTime())) return ts.slice(0, 16);
  return d.toISOString().slice(0, 16).replace('T', ' ');
}

const PRIORITY_DOT: Record<string, string> = {
  High: '#ff4b4b',
  Medium: '#ff8c00',
  Low: '#00b894',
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

const GRID_COLS = '36px 110px 100px 1fr 2fr 72px';

export default function InboxTable({ emails, selectedId, onSelect, onDelete, onReclassify }: InboxTableProps) {
  const [sortBy, setSortBy] = useState<'date' | 'priority'>('date');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  // Inline reclassify popover: which row is open + where to anchor the popover.
  const [editing, setEditing] = useState<{ id: number; top: number; right: number; flip: boolean } | null>(null);
  const [saving, setSaving] = useState(false);

  // Reset to page 1 whenever the email list or sort mode changes.
  // Adjusted during render (not in an Effect) per https://react.dev/learn/you-might-not-need-an-effect
  // — avoids the extra "render with stale page, then re-render on page 1" cascade an Effect would cause.
  const resetKey = `${emails.length}|${sortBy}`;
  const [prevResetKey, setPrevResetKey] = useState(resetKey);
  if (resetKey !== prevResetKey) {
    setPrevResetKey(resetKey);
    setPage(1);
  }

  // Close the popover on Escape.
  useEffect(() => {
    if (!editing) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setEditing(null); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [editing]);

  const openEditor = (id: number, btn: HTMLElement) => {
    const rect = btn.getBoundingClientRect();
    const flip = rect.bottom + 250 > window.innerHeight;
    setEditing({
      id,
      top: flip ? rect.top - 6 : rect.bottom + 6,
      right: window.innerWidth - rect.right,
      flip,
    });
  };

  const applyPatch = async (patch: { priority?: Priority; emailType?: EmailType }) => {
    if (!editing) return;
    setSaving(true);
    const ok = await onReclassify(editing.id, patch);
    setSaving(false);
    if (!ok) window.alert('Could not save the change. Is the backend running?');
  };

  const editingEmail = editing ? emails.find(e => e.id === editing.id) ?? null : null;

  const downloadCSV = () => {
    if (emails.length === 0) return;
    const headers = ['ID', 'Priority', 'Received', 'Type', 'Subject', 'Sender', 'Deadline', 'Has Attachments', 'Summary language', 'Summary', 'English summary'];
    const rows = emails.map(e => [
      e.id,
      e.priority,
      e.receivedTime,
      e.emailType,
      `"${e.subject.replace(/"/g, '""')}"`,
      `"${e.senderName} <${e.senderEmail}>"`,
      e.deadline ?? '',
      e.hasAttachments ? 'TRUE' : 'FALSE',
      e.summaryLanguage,
      `"${e.oneLineSummary.replace(/"/g, '""')}"`,
      `"${e.summaryEN.replace(/"/g, '""')}"`,
    ]);
    const csv = '﻿' + [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `CGU_Mail_Copilot_${new Date().toISOString().split('T')[0]}.csv`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const sorted = [...emails].sort((a, b) => {
    if (sortBy === 'priority') {
      const order = { High: 0, Medium: 1, Low: 2 };
      return (order[a.priority] ?? 3) - (order[b.priority] ?? 3);
    }
    return b.receivedTime.localeCompare(a.receivedTime);
  });

  const totalPages = Math.max(1, Math.ceil(sorted.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pageStart = (safePage - 1) * pageSize;
  const pageEnd = Math.min(pageStart + pageSize, sorted.length);
  const paginated = sorted.slice(pageStart, pageEnd);

  // Build page number list: always show first, last, and a window around current
  const pageNumbers = (): (number | '...')[] => {
    if (totalPages <= 7) return Array.from({ length: totalPages }, (_, i) => i + 1);
    const result: (number | '...')[] = [];
    const addPage = (n: number) => { if (!result.includes(n)) result.push(n); };
    addPage(1);
    if (safePage > 3) result.push('...');
    for (let i = Math.max(2, safePage - 1); i <= Math.min(totalPages - 1, safePage + 1); i++) addPage(i);
    if (safePage < totalPages - 2) result.push('...');
    addPage(totalPages);
    return result;
  };

  const btnBase: React.CSSProperties = {
    minWidth: 30, height: 30, border: '1px solid #e8eaf0', borderRadius: 7,
    background: 'white', fontSize: 12, fontWeight: 500, cursor: 'pointer',
    display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#374151',
    transition: 'all 0.12s',
  };

  return (
    <>
    <div style={{ background: 'white', borderRadius: 14, border: '1px solid #e8eaf0', overflow: 'hidden', boxShadow: '0 2px 8px rgba(0,0,0,0.04)', marginBottom: 24 }}>
      {/* Table header row */}
      <div style={{ padding: '14px 20px', borderBottom: '1px solid #f0f2f8', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <h3 style={{ fontWeight: 700, fontSize: 13, color: '#1a1a2e', margin: 0 }}>Email List</h3>
        <div style={{ display: 'flex', gap: 8 }}>
          {(['date', 'priority'] as const).map(s => (
            <button
              key={s}
              onClick={() => setSortBy(s)}
              style={{ display: 'flex', alignItems: 'center', gap: 4, padding: '5px 10px', borderRadius: 7, border: '1px solid #e8eaf0', background: sortBy === s ? '#f0eeff' : 'white', color: sortBy === s ? '#667eea' : '#6b7280', fontSize: 12, fontWeight: 500, cursor: 'pointer' }}
            >
              <ArrowUpDown size={12} />
              Sort {s}
            </button>
          ))}
        </div>
      </div>

      {/* Column headers */}
      <div style={{ display: 'grid', gridTemplateColumns: GRID_COLS, gap: 0, padding: '8px 20px', borderBottom: '1px solid #f0f2f8', background: '#fafbfc' }}>
        {['PRI', 'RECEIVED', 'TYPE', 'SUBJECT (EN)', 'SUMMARY', 'ACTIONS'].map(col => (
          <span key={col} style={{ fontSize: 10, fontWeight: 700, color: '#9ca3af', letterSpacing: '0.06em' }}>{col}</span>
        ))}
      </div>

      {/* Rows */}
      {paginated.map(email => {
        const isSelected = email.id === selectedId;
        return (
          <div
            key={email.id}
            onClick={() => onSelect(email.id)}
            style={{
              display: 'grid', gridTemplateColumns: GRID_COLS, gap: 0,
              padding: '12px 20px', borderBottom: '1px solid #f8f9fc', cursor: 'pointer', alignItems: 'center',
              background: isSelected ? '#f5f3ff' : 'white',
              transition: 'background 0.12s',
            }}
            onMouseEnter={e => { if (!isSelected) (e.currentTarget as HTMLElement).style.background = '#fafbfc'; }}
            onMouseLeave={e => { if (!isSelected) (e.currentTarget as HTMLElement).style.background = 'white'; }}
          >
            <div style={{ display: 'flex', alignItems: 'center' }}>
              <div style={{ width: 10, height: 10, borderRadius: '50%', background: PRIORITY_DOT[email.priority] ?? '#ccc', boxShadow: `0 0 0 3px ${PRIORITY_DOT[email.priority] ?? '#ccc'}22` }} />
            </div>
            <span style={{ fontSize: 11, color: '#6b7280', fontFamily: 'monospace' }}>{fmtDate(email.receivedTime)}</span>
            <div><TypeBadge type={email.emailType} /></div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              {email.hasAttachments && <Paperclip size={11} color="#9ca3af" />}
              <span style={{ fontSize: 12, color: '#1a1a2e', fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{email.subjectEN || email.summaryEN || email.subject}</span>
            </div>
            <span style={{ fontSize: 11, color: '#6b7280', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', paddingRight: 8 }}>{email.summaryEN || email.oneLineSummary}</span>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: 2 }}>
              <button
                onClick={e => { e.stopPropagation(); openEditor(email.id, e.currentTarget); }}
                title="Reclassify priority / type"
                style={{ background: editing?.id === email.id ? '#f0eeff' : 'none', border: 'none', cursor: 'pointer', padding: 4, borderRadius: 6, color: editing?.id === email.id ? '#667eea' : '#d1d5db', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                onMouseEnter={e => { (e.currentTarget as HTMLElement).style.color = '#667eea'; (e.currentTarget as HTMLElement).style.background = '#f0eeff'; }}
                onMouseLeave={e => { if (editing?.id !== email.id) { (e.currentTarget as HTMLElement).style.color = '#d1d5db'; (e.currentTarget as HTMLElement).style.background = 'transparent'; } }}
              >
                <Pencil size={14} />
              </button>
              <button
                onClick={e => { e.stopPropagation(); onDelete(email.id); }}
                title="Delete from database (will re-fetch next time)"
                style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 4, borderRadius: 6, color: '#d1d5db', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                onMouseEnter={e => { (e.currentTarget as HTMLElement).style.color = '#ff4b4b'; (e.currentTarget as HTMLElement).style.background = '#fff5f5'; }}
                onMouseLeave={e => { (e.currentTarget as HTMLElement).style.color = '#d1d5db'; (e.currentTarget as HTMLElement).style.background = 'transparent'; }}
              >
                <Trash2 size={14} />
              </button>
            </div>
          </div>
        );
      })}

      {/* Footer */}
      <div style={{ padding: '10px 20px', borderTop: '1px solid #f0f2f8', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, flexWrap: 'wrap' }}>
        {/* Left: count + page size */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span style={{ fontSize: 11, color: '#9ca3af' }}>
            Showing {sorted.length === 0 ? 0 : pageStart + 1}–{pageEnd} of {sorted.length} emails
          </span>
          <div style={{ display: 'flex', gap: 4 }}>
            {([10, 20] as const).map(n => (
              <button
                key={n}
                onClick={() => { setPageSize(n); setPage(1); }}
                style={{ ...btnBase, minWidth: 36, background: pageSize === n ? '#f0eeff' : 'white', color: pageSize === n ? '#667eea' : '#9ca3af', fontWeight: pageSize === n ? 700 : 500, borderColor: pageSize === n ? '#c4b5fd' : '#e8eaf0' }}
              >
                {n}
              </button>
            ))}
          </div>
        </div>

        {/* Center: page buttons */}
        {totalPages > 1 && (
          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            <button
              onClick={() => setPage(p => Math.max(1, p - 1))}
              disabled={safePage === 1}
              style={{ ...btnBase, color: safePage === 1 ? '#d1d5db' : '#374151', cursor: safePage === 1 ? 'default' : 'pointer' }}
            >
              <ChevronLeft size={14} />
            </button>
            {pageNumbers().map((n, i) =>
              n === '...'
                ? <span key={`dots-${i}`} style={{ fontSize: 12, color: '#9ca3af', padding: '0 2px' }}>…</span>
                : <button
                    key={n}
                    onClick={() => setPage(n)}
                    style={{ ...btnBase, background: safePage === n ? '#667eea' : 'white', color: safePage === n ? 'white' : '#374151', borderColor: safePage === n ? '#667eea' : '#e8eaf0', fontWeight: safePage === n ? 700 : 500 }}
                  >
                    {n}
                  </button>
            )}
            <button
              onClick={() => setPage(p => Math.min(totalPages, p + 1))}
              disabled={safePage === totalPages}
              style={{ ...btnBase, color: safePage === totalPages ? '#d1d5db' : '#374151', cursor: safePage === totalPages ? 'default' : 'pointer' }}
            >
              <ChevronRight size={14} />
            </button>
          </div>
        )}

        {/* Right: CSV download */}
        <button
          onClick={downloadCSV}
          disabled={emails.length === 0}
          style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '7px 16px', background: emails.length > 0 ? 'linear-gradient(135deg,#667eea,#764ba2)' : '#e8eaf0', color: emails.length > 0 ? 'white' : '#9ca3af', border: 'none', borderRadius: 8, fontSize: 13, fontWeight: 600, cursor: emails.length > 0 ? 'pointer' : 'not-allowed', boxShadow: emails.length > 0 ? '0 2px 8px rgba(102,126,234,0.35)' : 'none' }}
        >
          <FileText size={13} /> Download CSV Data Sheet
        </button>
      </div>
    </div>

    {/* Inline reclassify popover */}
    {editing && editingEmail && (
      <>
        {/* Backdrop — click anywhere to close */}
        <div
          onClick={() => setEditing(null)}
          style={{ position: 'fixed', inset: 0, zIndex: 1000, background: 'transparent' }}
        />
        <div
          style={{
            position: 'fixed', zIndex: 1001, width: 240,
            right: editing.right,
            ...(editing.flip ? { bottom: window.innerHeight - editing.top } : { top: editing.top }),
            background: 'white', borderRadius: 12, border: '1px solid #e8eaf0',
            boxShadow: '0 8px 28px rgba(0,0,0,0.16)', padding: 14,
            opacity: saving ? 0.6 : 1, pointerEvents: saving ? 'none' : 'auto',
          }}
        >
          <div style={{ fontSize: 10, fontWeight: 700, color: '#9ca3af', letterSpacing: '0.06em', marginBottom: 8 }}>
            RECLASSIFY
            <span style={{ color: '#c4b5fd', fontWeight: 600, marginLeft: 6, textTransform: 'none', letterSpacing: 0 }}>#{editingEmail.id}</span>
          </div>

          {/* Priority pills */}
          <div style={{ fontSize: 9, fontWeight: 700, color: '#b0b7c3', letterSpacing: '0.06em', marginBottom: 4 }}>PRIORITY</div>
          <div style={{ display: 'flex', gap: 6, marginBottom: 12 }}>
            {PRIORITY_OPTIONS.map(p => {
              const active = editingEmail.priority === p;
              return (
                <button
                  key={p}
                  onClick={() => { if (!active) applyPatch({ priority: p }); }}
                  style={{
                    flex: 1, padding: '6px 0', borderRadius: 7, fontSize: 11, fontWeight: 700, cursor: active ? 'default' : 'pointer',
                    border: `1px solid ${active ? PRIORITY_DOT[p] : '#e8eaf0'}`,
                    background: active ? PRIORITY_DOT[p] : 'white',
                    color: active ? 'white' : '#6b7280',
                  }}
                >
                  {p}
                </button>
              );
            })}
          </div>

          {/* Type dropdown */}
          <div style={{ fontSize: 9, fontWeight: 700, color: '#b0b7c3', letterSpacing: '0.06em', marginBottom: 4 }}>EMAIL TYPE</div>
          <select
            value={editingEmail.emailType}
            onChange={e => applyPatch({ emailType: e.target.value as EmailType })}
            style={{ width: '100%', padding: '7px 8px', border: '1px solid #e8eaf0', borderRadius: 7, fontSize: 12, color: '#374151', outline: 'none', cursor: 'pointer', background: 'white' }}
          >
            {TYPE_OPTIONS.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
          </select>

          <div style={{ fontSize: 10, color: '#9ca3af', marginTop: 10, textAlign: 'center' }}>
            {saving ? 'Saving…' : 'Changes save instantly · Esc to close'}
          </div>
        </div>
      </>
    )}
    </>
  );
}

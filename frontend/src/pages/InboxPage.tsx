import { useCallback, useState, useSyncExternalStore } from 'react';
import { CloudDownload, Download, Inbox, ListFilter, Search, X } from 'lucide-react';
import type { Email, EmailType, Filters, Priority } from '../types';
import { EMAIL_TYPES, PRIORITIES, TYPE_META, dueOf, laneOf, requiresAction, sortForLane, type LaneId } from '../lib/notice';
import MailList from '../components/inbox/MailList';
import EmailDetail from '../components/inbox/EmailDetail';
import '../components/inbox/inbox.css';

interface InboxPageProps {
  emails: Email[];
  filters: Filters;
  onFiltersChange: (f: Filters) => void;
  selectedEmailId: number | null;
  onSelectedChange: (id: number | null) => void;
  doneIds: Set<number>;
  onDoneChange: (id: number, done: boolean) => void;
  onDeleteEmail: (id: number) => Promise<boolean>;
  onReclassify: (id: number, patch: { priority?: Priority; emailType?: EmailType }) => Promise<boolean>;
  onGoToFetch: () => void;
}

// Below this width the list and the reading pane take turns instead of sitting side by side.
const NARROW = '(max-width: 960px)';
function subscribeNarrow(cb: () => void) {
  const m = window.matchMedia(NARROW);
  m.addEventListener('change', cb);
  return () => m.removeEventListener('change', cb);
}
function useNarrow(): boolean {
  return useSyncExternalStore(subscribeNarrow, () => window.matchMedia(NARROW).matches);
}

type View = LaneId | 'all';
const VIEWS: { id: View; label: string; empty: string }[] = [
  { id: 'week',    label: 'This week', empty: 'Nothing is due in the next 7 days.' },
  { id: 'later',   label: 'Upcoming',  empty: 'No later deadlines.' },
  { id: 'undated', label: 'No date',   empty: 'Every email names a date.' },
  { id: 'done',    label: 'Done',      empty: 'Emails you mark done appear here.' },
  { id: 'all',     label: 'All',       empty: 'No saved emails.' },
];

function downloadCSV(emails: Email[]) {
  if (emails.length === 0) return;
  const q = (s: string) => `"${s.replace(/"/g, '""')}"`;
  const headers = ['ID', 'Priority', 'Received', 'Type', 'Subject', 'English subject', 'Sender', 'Deadline', 'Has attachments', 'Summary language', 'Summary', 'English summary'];
  const rows = emails.map(e => [
    e.id, e.priority, e.receivedTime, e.emailType, q(e.subject), q(e.subjectEN), q(`${e.senderName} <${e.senderEmail}>`),
    q(e.deadline ?? ''), e.hasAttachments ? 'TRUE' : 'FALSE', e.summaryLanguage, q(e.oneLineSummary), q(e.summaryEN),
  ]);
  const csv = '﻿' + [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8;' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = `CGU_Mail_Copilot_${new Date().toISOString().split('T')[0]}.csv`;
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export default function InboxPage({
  emails, filters, onFiltersChange, selectedEmailId, onSelectedChange, doneIds, onDoneChange, onDeleteEmail, onReclassify, onGoToFetch,
}: InboxPageProps) {
  const narrow = useNarrow();
  const [needsActionOnly, setNeedsActionOnly] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);

  const kw = filters.keyword.trim().toLowerCase();
  const filtered = emails.filter(e => {
    if (kw && ![e.subject, e.subjectEN, e.senderName, e.summaryEN, e.oneLineSummary].some(v => v.toLowerCase().includes(kw))) return false;
    if (filters.emailType !== 'All Classifications' && e.emailType !== filters.emailType) return false;
    if (filters.priority !== 'All Priorities' && e.priority !== filters.priority) return false;
    if (needsActionOnly && (doneIds.has(e.id) || !requiresAction(e))) return false;
    return true;
  });
  const filterCount = (filters.emailType !== 'All Classifications' ? 1 : 0) + (filters.priority !== 'All Priorities' ? 1 : 0) + (needsActionOnly ? 1 : 0);
  const clearFilters = () => { onFiltersChange({ keyword: '', priority: 'All Priorities', emailType: 'All Classifications' }); setNeedsActionOnly(false); };

  const counts = new Map<View, number>(VIEWS.map(v => [v.id, 0]));
  for (const e of filtered) {
    const lane = laneOf(e, doneIds.has(e.id));
    counts.set(lane, (counts.get(lane) ?? 0) + 1);
  }
  counts.set('all', filtered.length);

  // Start on "This week" when anything is due; once the student picks a view, keep it.
  const [pickedView, setView] = useState<View | null>(null);
  const view: View = pickedView ?? ((counts.get('week') ?? 0) > 0 ? 'week' : 'all');
  const shown = (view === 'all'
    // "All" is still sorted by what is due: dated emails by date, then undated ones newest first.
    ? [...filtered].sort((a, b) => {
        const da = dueOf(a)?.iso, db = dueOf(b)?.iso;
        if (da && db) return da.localeCompare(db);
        if (da || db) return da ? -1 : 1;
        return b.receivedTime.localeCompare(a.receivedTime);
      })
    : filtered.filter(e => laneOf(e, doneIds.has(e.id)) === view).sort((a, b) => sortForLane(a, b)));

  const selected = emails.find(e => e.id === selectedEmailId) ?? null;
  const reading = narrow && !!selected;
  // The seeded demo uses fictional senders; say so on screen so nobody mistakes them for real notices.
  const isDemo = emails.some(e => /@(demo\.cgu\.edu\.tw|example\.com)\b/i.test(e.senderEmail));

  const close = useCallback(() => {
    const id = selectedEmailId;
    onSelectedChange(null);
    if (id != null) window.requestAnimationFrame(() => {
      const el = document.getElementById(`notice-${id}`);
      el?.scrollIntoView({ block: 'nearest' });
      el?.focus({ preventScroll: true });
    });
  }, [selectedEmailId, onSelectedChange]);

  if (emails.length === 0) {
    return (
      <div className="page">
        <div className="surface surface-pad empty-inbox">
          <Inbox size={28} aria-hidden="true" />
          <h1 className="surface-title" style={{ fontSize: 18, marginTop: 10 }}>No saved emails yet</h1>
          <p className="surface-note" style={{ maxWidth: '58ch' }}>
            Fetch mail from Outlook on Windows, or load the 10 demo emails with <code>python scripts/seed_demo_db.py</code> and reload this page.
          </p>
          <button type="button" className="btn btn-primary" style={{ marginTop: 16 }} onClick={onGoToFetch}>
            <CloudDownload size={16} aria-hidden="true" /> Fetch mail
          </button>
        </div>
      </div>
    );
  }

  const current = VIEWS.find(v => v.id === view)!;

  return (
    <div className={`inbox ${reading ? 'is-reading' : ''}`}>
      <section className="list-pane" aria-label="Email list">
        <header className="list-head">
          <div className="list-title-row">
            <h1 className="list-title">Inbox</h1>
            {isDemo && <span className="demo-tag" title="Seeded demo data from sample_data/demo_emails.json">Demo data</span>}
            <button type="button" className="icon-btn" style={{ marginLeft: 'auto' }} onClick={() => downloadCSV(shown)} disabled={shown.length === 0}
              aria-label="Download this list as CSV" title="Download this list as CSV">
              <Download size={17} aria-hidden="true" />
            </button>
          </div>
          <div className="list-search" role="search">
            <label className="search">
              <Search size={16} aria-hidden="true" />
              <span className="sr-only">Search emails</span>
              <input className="input" type="search" placeholder="Search emails"
                value={filters.keyword} onChange={e => onFiltersChange({ ...filters, keyword: e.target.value })} />
            </label>
            <button type="button" className={`btn ${filterCount ? 'is-active' : ''}`} aria-expanded={filtersOpen} aria-controls="list-filters" onClick={() => setFiltersOpen(v => !v)}>
              <ListFilter size={16} aria-hidden="true" /> Filter{filterCount ? <span className="filter-count num">{filterCount}</span> : null}
            </button>
          </div>
          {filtersOpen && (
            <div className="list-filters" id="list-filters">
              <div className="seg" role="group" aria-label="Priority">
                {(['All Priorities', ...PRIORITIES] as const).map(p => (
                  <button key={p} type="button" aria-pressed={filters.priority === p} onClick={() => onFiltersChange({ ...filters, priority: p })}>
                    {p === 'All Priorities' ? 'Any priority' : p}
                  </button>
                ))}
              </div>
              <label className="sr-only" htmlFor="type-filter">Type</label>
              <select id="type-filter" className="select" value={filters.emailType} onChange={e => onFiltersChange({ ...filters, emailType: e.target.value })}>
                <option value="All Classifications">Any type</option>
                {EMAIL_TYPES.map(t => <option key={t} value={t}>{TYPE_META[t].label}</option>)}
              </select>
              <label className="check" style={{ fontSize: 14 }}>
                <input type="checkbox" checked={needsActionOnly} onChange={e => setNeedsActionOnly(e.target.checked)} />
                <span>Needs action only</span>
              </label>
              {(filterCount > 0 || kw) && <button type="button" className="btn btn-sm btn-ghost" onClick={clearFilters}><X size={15} aria-hidden="true" /> Clear all</button>}
            </div>
          )}
          <div className="views" role="tablist" aria-label="Views">
            {VIEWS.map(v => (
              <button key={v.id} type="button" role="tab" aria-selected={view === v.id} className="view-tab" onClick={() => setView(v.id)}>
                {v.label}<span className="view-count num">{counts.get(v.id)}</span>
              </button>
            ))}
          </div>
        </header>

        <div className="list-body">
          {shown.length === 0 ? (
            <div className="list-empty">
              <p>{filterCount || kw ? 'No emails match these filters.' : current.empty}</p>
              {(filterCount > 0 || kw) && <button type="button" className="btn btn-sm" onClick={clearFilters}>Clear filters</button>}
            </div>
          ) : (
            <MailList emails={shown} doneIds={doneIds} selectedId={selectedEmailId} onOpen={onSelectedChange} />
          )}
        </div>
      </section>

      <section className="read-pane" aria-label="Reading pane">
        {selected ? (
          <EmailDetail
            key={selected.id}
            email={selected}
            stacked={narrow}
            onClose={close}
            actionDone={doneIds.has(selected.id)}
            onActionChange={done => onDoneChange(selected.id, done)}
            onReclassify={patch => onReclassify(selected.id, patch)}
            onDelete={async () => {
              const ok = await onDeleteEmail(selected.id);
              if (ok) onSelectedChange(null);
              return ok;
            }}
          />
        ) : (
          <div className="read-empty">
            <Inbox size={32} aria-hidden="true" />
            <p className="read-empty-title">Select an email to see what to do</p>
            <p className="read-empty-note num">{counts.get('week') ?? 0} due this week · {counts.get('later') ?? 0} upcoming · {counts.get('done') ?? 0} done</p>
          </div>
        )}
      </section>
    </div>
  );
}

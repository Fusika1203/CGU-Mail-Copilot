import { useEffect, useRef, useState, useSyncExternalStore } from 'react';
import { CloudDownload, Download, Inbox, ListFilter, Search, Undo2, X } from 'lucide-react';
import type { Email, EmailType, Filters, Priority } from '../types';
import { EMAIL_TYPES, PRIORITIES, TYPE_META, laneOf, requiresAction, sortByDue, sortByNewest, type LaneId } from '../lib/notice';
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
  onResummarize: (id: number) => Promise<string | null>;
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
  { id: 'all',     label: 'All',       empty: 'No saved emails.' },
  { id: 'week',    label: 'This week', empty: 'Nothing to start this week.' },
  { id: 'missed',  label: 'Missed',    empty: 'No missed deadlines.' },
  { id: 'later',   label: 'Later',     empty: 'Nothing later or undated.' },
  { id: 'done',    label: 'Done',      empty: 'Emails you mark done appear here.' },
];

type Sort = 'newest' | 'due';
const SORTS: { id: Sort; label: string }[] = [
  { id: 'newest', label: 'Newest first' },
  { id: 'due',    label: 'Due soonest' },
];
// "All" reads like a mailbox; the other views are to-do lists.
const DEFAULT_SORT: Record<View, Sort> = { all: 'newest', week: 'due', missed: 'due', later: 'due', done: 'due' };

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
  emails, filters, onFiltersChange, selectedEmailId, onSelectedChange, doneIds, onDoneChange, onDeleteEmail, onReclassify, onResummarize, onGoToFetch,
}: InboxPageProps) {
  const narrow = useNarrow();
  const [needsActionOnly, setNeedsActionOnly] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(false);

  const kw = filters.keyword.trim().toLowerCase();
  const filtered = emails.filter(e => {
    if (kw && ![e.subject, e.subjectEN, e.senderName, e.summaryEN, e.oneLineSummary, e.requiredActions, e.requiredActionsEN, e.deadline ?? ''].some(v => v.toLowerCase().includes(kw))) return false;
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

  // Start on "All"; once the student picks a view, keep it.
  const [pickedView, setPickedView] = useState<View | null>(null);
  const view: View = pickedView ?? 'all';
  // Emails marked done here stay visible (shown as done) until the student changes view,
  // so the row does not vanish under the cursor.
  const [stickyIds, setStickyIds] = useState<Set<number>>(() => new Set());
  const [closedByUser, setClosedByUser] = useState(false);
  const [focusReader, setFocusReader] = useState(false);
  const [toast, setToast] = useState<{ id: number; text: string } | null>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const setView = (v: View) => { setPickedView(v); setStickyIds(new Set()); setFocusReader(false); };
  const [sorts, setSorts] = useState(DEFAULT_SORT);
  const shown = filtered
    .filter(e => view === 'all' || laneOf(e, doneIds.has(e.id)) === view || stickyIds.has(e.id))
    .sort((a, b) => (sorts[view] === 'newest' ? sortByNewest(a, b) : sortByDue(a, b)));

  // On wide screens the reading pane is never empty: the first email of the view opens by itself
  // (until the student closes it), so the first thing on screen is an action card.
  const effectiveId = selectedEmailId ?? (!narrow && !closedByUser ? shown[0]?.id ?? null : null);
  const selected = emails.find(e => e.id === effectiveId) ?? null;
  const reading = narrow && !!selected;
  // The seeded demo uses fictional senders; say so on screen so nobody mistakes them for real notices.
  const isDemo = emails.some(e => /@(demo\.cgu\.edu\.tw|example\.com)\b/i.test(e.senderEmail));

  const open = (id: number, fromKeyboardNav = false) => {
    onSelectedChange(id);
    setClosedByUser(false);
    setFocusReader(!fromKeyboardNav);
  };

  const markDone = (id: number, done: boolean) => {
    onDoneChange(id, done);
    if (done) {
      setStickyIds(prev => new Set(prev).add(id));
      const wasWeek = laneOf(emails.find(e => e.id === id)!, false) === 'week';
      const left = Math.max(0, (counts.get('week') ?? 0) - (wasWeek ? 1 : 0));
      setToast({ id, text: `Marked done. ${left === 0 ? 'Nothing else to do this week.' : `${left} left to do this week.`}` });
    } else {
      setToast(null);
    }
  };

  useEffect(() => {
    if (!toast) return;
    const t = window.setTimeout(() => setToast(null), 7000);
    return () => window.clearTimeout(t);
  }, [toast]);

  const close = () => {
    const id = effectiveId;
    setClosedByUser(true);
    onSelectedChange(null);
    if (id != null) window.requestAnimationFrame(() => {
      const el = document.getElementById(`notice-${id}`);
      el?.scrollIntoView({ block: 'nearest' });
      el?.focus({ preventScroll: true });
    });
  };

  // Keyboard triage: j / k (or arrows inside the list) move, e marks done, / searches, Esc closes.
  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => {
      if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
      const t = ev.target as HTMLElement | null;
      const typing = !!t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable);
      if (ev.key === 'Escape') {
        if (typing && t === searchRef.current) { searchRef.current?.blur(); return; }
        if (!typing && effectiveId != null) { ev.preventDefault(); close(); }
        return;
      }
      if (typing) return;
      const inList = !!t?.closest('.rows');
      const idx = shown.findIndex(e => e.id === effectiveId);
      const move = (d: number) => {
        const next = shown[Math.min(shown.length - 1, Math.max(0, (idx < 0 ? -1 : idx) + d))];
        if (!next) return;
        ev.preventDefault();
        open(next.id, true);
        window.requestAnimationFrame(() => document.getElementById(`notice-${next.id}`)?.focus());
      };
      if (ev.key === 'j' || (ev.key === 'ArrowDown' && inList)) move(1);
      else if (ev.key === 'k' || (ev.key === 'ArrowUp' && inList)) move(-1);
      else if (ev.key === '/') { ev.preventDefault(); searchRef.current?.focus(); }
      else if (ev.key === 'e' && selected) { ev.preventDefault(); markDone(selected.id, !doneIds.has(selected.id)); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  if (emails.length === 0) {
    return (
      <div className="page">
        <div className="surface surface-pad empty-inbox">
          <Inbox size={28} aria-hidden="true" />
          <h1 className="surface-title" style={{ fontSize: 18, marginTop: 10 }}>No saved emails yet</h1>
          <p className="surface-note" style={{ maxWidth: '58ch' }}>
            Fetch your university emails to start using CGU Mail Copilot. It reads them from classic Outlook on Windows or Apple Mail on a Mac, and needs your CGU AIR key in Settings &gt; Connection.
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
              <input ref={searchRef} className="input" type="search" placeholder="Search emails"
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
              <label className="sr-only" htmlFor="sort-order">Sort this view</label>
              <select id="sort-order" className="select" value={sorts[view]} onChange={e => setSorts({ ...sorts, [view]: e.target.value as Sort })}>
                {SORTS.map(s => <option key={s.id} value={s.id}>Sort: {s.label}</option>)}
              </select>
              <label className="check" style={{ fontSize: 14 }}>
                <input type="checkbox" checked={needsActionOnly} onChange={e => setNeedsActionOnly(e.target.checked)} />
                <span>Needs action only</span>
              </label>
              {(filterCount > 0 || kw) && <button type="button" className="btn btn-sm btn-ghost" onClick={clearFilters}><X size={15} aria-hidden="true" /> Clear all</button>}
            </div>
          )}
          <div className="views" role="group" aria-label="Views">
            {VIEWS.map(v => (
              <button key={v.id} type="button" aria-pressed={view === v.id} className="view-tab" onClick={() => setView(v.id)}>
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
            <MailList emails={shown} doneIds={doneIds} selectedId={effectiveId} onOpen={id => open(id)} />
          )}
        </div>
        <p className="list-keys" aria-hidden="true"><kbd>j</kbd> next · <kbd>k</kbd> previous · <kbd>e</kbd> mark done · <kbd>/</kbd> search · <kbd>Esc</kbd> close</p>
      </section>

      <section className="read-pane" aria-label="Reading pane">
        {selected ? (
          <EmailDetail
            key={selected.id}
            email={selected}
            stacked={narrow}
            focusOnOpen={focusReader}
            onClose={close}
            actionDone={doneIds.has(selected.id)}
            onActionChange={done => markDone(selected.id, done)}
            onReclassify={patch => onReclassify(selected.id, patch)}
            onResummarize={() => onResummarize(selected.id)}
            onOpenEmail={id => open(id)}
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
            <p className="read-empty-note num">{counts.get('week') ?? 0} to do this week · {counts.get('missed') ?? 0} missed · {counts.get('later') ?? 0} later · {counts.get('done') ?? 0} done</p>
          </div>
        )}
      </section>

      <div className="toast-region" role="status" aria-live="polite">
        {toast && (
          <div className="toast" key={toast.id}>
            <span>{toast.text}</span>
            <button type="button" className="btn btn-sm toast-undo" onClick={() => markDone(toast.id, false)}>
              <Undo2 size={15} aria-hidden="true" /> Undo
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

import { useState, useCallback } from 'react';
import type { Email, Filters, Priority, EmailType } from '../types';
import HeroBanner from '../components/inbox/HeroBanner';
import MetricsRow, { type CardFilter } from '../components/inbox/MetricsRow';
import InboxTable from '../components/inbox/InboxTable';
import EmailDetail from '../components/inbox/EmailDetail';

interface InboxPageProps {
  emails: Email[];
  filters: Filters;
  selectedEmailId?: number | null;
  onDeleteEmail: (id: number) => Promise<boolean>;
  onReclassify: (id: number, patch: { priority?: Priority; emailType?: EmailType }) => Promise<boolean>;
}

function loadSet(key: string): Set<number> {
  try {
    const stored = localStorage.getItem(key);
    return stored ? new Set(JSON.parse(stored) as number[]) : new Set();
  } catch {
    return new Set();
  }
}

function saveSet(key: string, s: Set<number>) {
  try { localStorage.setItem(key, JSON.stringify([...s])); } catch {
    // Ignore storage failures and keep the in-memory state usable.
  }
}

function requiresAction(email: Email): boolean {
  return email.requiredActions.trim().toLowerCase() !== 'no action required';
}

export default function InboxPage({ emails, filters, selectedEmailId, onDeleteEmail, onReclassify }: InboxPageProps) {
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [cardFilter, setCardFilter] = useState<CardFilter>(null);
  const [urgentOnly, setUrgentOnly] = useState(false);
  const [doneIds,   setDoneIds]   = useState<Set<number>>(() => loadSet('cgu_done_ids'));
  const [hiddenIds, setHiddenIds] = useState<Set<number>>(() => loadSet('cgu_hidden_ids'));

  // A citation from Ask AI can open a specific email directly in the Inbox.
  // Adjusting this state during render mirrors the existing reset-key pattern
  // below and avoids a one-frame render with the previously selected email.
  const [previousExternalSelectedId, setPreviousExternalSelectedId] = useState<number | null | undefined>(undefined);
  if (selectedEmailId !== previousExternalSelectedId) {
    setPreviousExternalSelectedId(selectedEmailId);
    if (selectedEmailId != null) setSelectedId(selectedEmailId);
  }

  const baseFiltered = emails.filter(e => {
    if (hiddenIds.has(e.id)) return false;
    const kw = filters.keyword.toLowerCase();
    if (kw
      && !e.subject.toLowerCase().includes(kw)
      && !e.subjectEN.toLowerCase().includes(kw)
      && !e.senderName.toLowerCase().includes(kw)
      && !e.summaryEN.toLowerCase().includes(kw)
    ) return false;
    if (filters.emailType !== 'All Classifications' && e.emailType !== filters.emailType) return false;
    if (cardFilter === 'files') return e.hasAttachments;
    const activePriority = urgentOnly ? 'All Priorities' : cardFilter ?? filters.priority;
    if (activePriority !== 'All Priorities' && e.priority !== activePriority) return false;
    return true;
  });

  const urgentHighEmails = baseFiltered.filter(
    e => e.priority === 'High' && !doneIds.has(e.id) && requiresAction(e)
  );
  const filtered = urgentOnly ? urgentHighEmails : baseFiltered;
  const highCount = urgentHighEmails.length;

  const selectedEmail = emails.find(e => e.id === selectedId) ?? null;

  const handleUrgentClick = useCallback(() => {
    setCardFilter(null);
    setUrgentOnly(prev => !prev);
    setSelectedId(null);
  }, []);

  const handleActionChange = useCallback((id: number, done: boolean) => {
    setDoneIds(prev => {
      const next = new Set(prev);
      if (done) next.add(id); else next.delete(id);
      saveSet('cgu_done_ids', next);
      return next;
    });
  }, []);

  const handleDelete = useCallback(async (id: number) => {
    if (!window.confirm('Delete this email from the database? It will be re-fetched on the next Fetch.')) return;
    const ok = await onDeleteEmail(id);
    if (ok) {
      setHiddenIds(prev => {
        const next = new Set(prev);
        next.delete(id);
        saveSet('cgu_hidden_ids', next);
        return next;
      });
      setSelectedId(prev => prev === id ? null : prev);
    }
  }, [onDeleteEmail]);

  return (
    <div style={{ padding: 28 }}>
      <HeroBanner highCount={highCount} urgentOnly={urgentOnly} onUrgentClick={handleUrgentClick} />
      <MetricsRow
        emails={emails}
        activeCard={urgentOnly ? null : cardFilter}
        onCardClick={(filter) => {
          setUrgentOnly(false);
          setCardFilter(filter);
        }}
      />
      <InboxTable emails={filtered} selectedId={selectedId} onSelect={setSelectedId} onDelete={handleDelete} onReclassify={onReclassify} />
      {selectedEmail && (
        <EmailDetail
          email={selectedEmail}
          onClose={() => setSelectedId(null)}
          actionDone={doneIds.has(selectedEmail.id)}
          onActionChange={(done) => handleActionChange(selectedEmail.id, done)}
          onReclassify={(patch) => onReclassify(selectedEmail.id, patch)}
        />
      )}
    </div>
  );
}

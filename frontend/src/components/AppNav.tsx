import { CloudDownload, FileText, Inbox, Mail, MessageSquareText, Settings } from 'lucide-react';
import type { Tab } from '../types';

interface AppNavProps {
  activeTab: Tab;
  onTabChange: (t: Tab) => void;
  /** Open emails due within 7 days, shown on Inbox. */
  dueCount: number;
  totalEmails: number;
  /** True when something in Settings needs a look, e.g. a missing API key. */
  settingsNeedsAttention: boolean;
}

const ITEMS: { id: Tab; label: string; short: string; Icon: typeof Inbox }[] = [
  { id: 'inbox',  label: 'Inbox',      short: 'Inbox',  Icon: Inbox },
  { id: 'ask-ai', label: 'Ask AI',     short: 'Ask AI', Icon: MessageSquareText },
  { id: 'digest', label: 'Digest',     short: 'Digest', Icon: FileText },
  { id: 'fetch',  label: 'Fetch mail', short: 'Fetch',  Icon: CloudDownload },
];

/** Left navigation on desktop, bottom tab bar on phones. */
export default function AppNav({ activeTab, onTabChange, dueCount, totalEmails, settingsNeedsAttention }: AppNavProps) {
  const current = (id: Tab) => (activeTab === id ? 'page' : undefined);
  return (
    <>
      <aside className="nav" aria-label="Main">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true"><Mail size={17} /></span>
          <span>
            <span className="brand-name" style={{ display: 'block' }}>CGU Mail Copilot</span>
            <span className="brand-sub" style={{ display: 'block' }}>Chang Gung University</span>
          </span>
        </div>
        <nav className="nav-list">
          {ITEMS.map(({ id, label, Icon }) => (
            <button key={id} type="button" className="nav-item" aria-current={current(id)} onClick={() => onTabChange(id)}>
              <Icon size={17} aria-hidden="true" />
              <span>{label}</span>
              {id === 'inbox' && dueCount > 0 && (
                <span className="nav-count is-due" title={`${dueCount} due within 7 days`}>
                  {dueCount}<span className="sr-only"> due this week</span>
                </span>
              )}
            </button>
          ))}
        </nav>
        <div className="nav-foot">
          <span className="nav-meta">{totalEmails} saved {totalEmails === 1 ? 'email' : 'emails'}</span>
          <button type="button" className="nav-item" aria-current={current('settings')} onClick={() => onTabChange('settings')}>
            <Settings size={17} aria-hidden="true" />
            <span>Settings</span>
            {settingsNeedsAttention && <span className="attention-dot" role="img" aria-label="API key missing" title="CGU_API_KEY is missing" />}
          </button>
        </div>
      </aside>

      <nav className="tabbar" aria-label="Main">
        {[...ITEMS, { id: 'settings' as Tab, label: 'Settings', short: 'Settings', Icon: Settings }].map(({ id, short, Icon }) => (
          <button key={id} type="button" className="tabbar-item" aria-current={current(id)} onClick={() => onTabChange(id)}>
            <Icon size={20} aria-hidden="true" />
            <span>{short}</span>
            {id === 'inbox' && dueCount > 0 && <span className="tabbar-badge" aria-label={`${dueCount} due this week`}>{dueCount}</span>}
            {id === 'settings' && settingsNeedsAttention && <span className="tabbar-dot" role="img" aria-label="API key missing" />}
          </button>
        ))}
      </nav>
    </>
  );
}

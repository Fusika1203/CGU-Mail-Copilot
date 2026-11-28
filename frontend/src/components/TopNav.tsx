import { Inbox, BotMessageSquare, BookText, Zap, Mail } from 'lucide-react';
import type { Tab } from '../types';

interface TopNavProps {
  activeTab: Tab;
  onTabChange: (t: Tab) => void;
}

const TABS: { id: Tab; label: string; icon: React.ReactNode }[] = [
  { id: 'inbox', label: 'Inbox', icon: <Inbox size={14} /> },
  { id: 'ask-ai', label: 'Ask AI', icon: <BotMessageSquare size={14} /> },
  { id: 'digest', label: 'Digest', icon: <BookText size={14} /> },
  { id: 'fetch', label: 'Fetch New Emails', icon: <Zap size={14} /> },
];

export default function TopNav({ activeTab, onTabChange }: TopNavProps) {
  return (
    <header style={{ background: 'white', borderBottom: '1px solid #e8eaf0', padding: '0 28px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', height: 60, position: 'sticky', top: 0, zIndex: 10 }}>
      {/* Title */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexShrink: 0 }}>
        <Mail size={18} color="#667eea" />
        <div>
          <div style={{ fontWeight: 700, fontSize: 15, color: '#1a1a2e' }}>CGU Mail Workspace</div>
          <div style={{ fontSize: 11, color: '#9ca3af', marginTop: 1 }}>Academic Portfolio</div>
        </div>
      </div>

      {/* Tabs — icon-only once the window is too narrow to fit icon + label
          without the label wrapping onto multiple lines. The Sidebar is a
          fixed width, so this squeeze tracks overall window width directly. */}
      <nav className="topnav-tabs" style={{ display: 'flex', gap: 4, background: '#f4f6fb', padding: '4px', borderRadius: 10 }}>
        {TABS.map(tab => {
          const isActive = activeTab === tab.id;
          return (
            <button
              key={tab.id}
              className="topnav-tab"
              onClick={() => onTabChange(tab.id)}
              title={tab.label}
              aria-label={tab.label}
              style={{
                display: 'flex', alignItems: 'center', gap: 6,
                padding: '6px 14px', borderRadius: 7, border: 'none', cursor: 'pointer',
                fontSize: 13, fontWeight: isActive ? 600 : 500,
                background: isActive ? 'white' : 'transparent',
                color: isActive ? '#667eea' : '#6b7280',
                boxShadow: isActive ? '0 1px 4px rgba(0,0,0,0.1)' : 'none',
                transition: 'all 0.15s ease',
                whiteSpace: 'nowrap',
              }}
            >
              {tab.icon}
              <span className="topnav-tab-label">{tab.label}</span>
            </button>
          );
        })}
      </nav>

      <style>{`
        @media (max-width: 900px) {
          .topnav-tab-label { display: none; }
          .topnav-tab { padding: 8px !important; }
        }
      `}</style>
    </header>
  );
}

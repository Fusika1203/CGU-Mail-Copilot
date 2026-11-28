import { Search, Database, Mail, SlidersHorizontal, Settings, ChevronRight } from 'lucide-react';
import type { Filters } from '../types';

interface SidebarProps {
  filters: Filters;
  onFiltersChange: (f: Filters) => void;
  totalEmails: number;
  settingsActive: boolean;
  /** True when something in Settings needs a look, e.g. a missing API key. */
  settingsNeedsAttention: boolean;
  onOpenSettings: () => void;
}

const PRIORITY_OPTIONS = ['All Priorities', 'High', 'Medium', 'Low'];
const TYPE_OPTIONS = [
  'All Classifications',
  'thesis', 'scholarship', 'course', 'admin',
  'event', 'visa-arc', 'internship', 'lab', 'research', 'awards', 'other',
];

export default function Sidebar({ filters, onFiltersChange, totalEmails, settingsActive, settingsNeedsAttention, onOpenSettings }: SidebarProps) {
  return (
    <aside style={{ width: 272, minWidth: 272, background: 'linear-gradient(180deg, #1a1a2e 0%, #16213e 100%)', display: 'flex', flexDirection: 'column', height: '100vh', position: 'sticky', top: 0 }}>
      {/* Logo */}
      <div style={{ padding: '24px 20px 20px', borderBottom: '1px solid rgba(255,255,255,0.08)' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div style={{ width: 40, height: 40, borderRadius: 10, background: 'linear-gradient(135deg, #667eea, #764ba2)', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
            <Mail size={20} color="white" />
          </div>
          <div>
            <div style={{ color: 'white', fontWeight: 700, fontSize: 15, lineHeight: 1.2 }}>CGU Mail Copilot</div>
            <div style={{ color: 'rgba(255,255,255,0.5)', fontSize: 11, marginTop: 2 }}>Chang Gung University</div>
          </div>
        </div>
      </div>

      {/* Filters */}
      <div style={{ padding: '20px 20px 0', flex: 1, overflowY: 'auto' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 18 }}>
          <SlidersHorizontal size={14} color="#a78bfa" />
          <span style={{ color: '#a78bfa', fontSize: 11, fontWeight: 700, letterSpacing: '0.08em' }}>FILTERS</span>
        </div>

        {/* Keyword Search */}
        <div style={{ marginBottom: 16 }}>
          <label style={{ color: 'rgba(255,255,255,0.6)', fontSize: 11, fontWeight: 600, display: 'block', marginBottom: 6 }}>Keyword Search</label>
          <div style={{ position: 'relative' }}>
            <Search size={13} color="#6b7280" style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)' }} />
            <input
              type="text"
              placeholder="Search keyword..."
              value={filters.keyword}
              onChange={e => onFiltersChange({ ...filters, keyword: e.target.value })}
              style={{ width: '100%', padding: '8px 10px 8px 30px', background: 'rgba(255,255,255,0.07)', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 8, color: 'white', fontSize: 12, outline: 'none' }}
            />
          </div>
        </div>

        {/* Priority */}
        <div style={{ marginBottom: 16 }}>
          <label style={{ color: 'rgba(255,255,255,0.6)', fontSize: 11, fontWeight: 600, display: 'block', marginBottom: 6 }}>Priority Level</label>
          <select
            value={filters.priority}
            onChange={e => onFiltersChange({ ...filters, priority: e.target.value })}
            style={{ width: '100%', padding: '8px 10px', background: 'rgba(255,255,255,0.07)', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 8, color: 'white', fontSize: 12, outline: 'none', cursor: 'pointer' }}
          >
            {PRIORITY_OPTIONS.map(o => <option key={o} value={o} style={{ background: '#1a1a2e' }}>{o}</option>)}
          </select>
        </div>

        {/* Email Type */}
        <div style={{ marginBottom: 20 }}>
          <label style={{ color: 'rgba(255,255,255,0.6)', fontSize: 11, fontWeight: 600, display: 'block', marginBottom: 6 }}>Email Classification</label>
          <select
            value={filters.emailType}
            onChange={e => onFiltersChange({ ...filters, emailType: e.target.value })}
            style={{ width: '100%', padding: '8px 10px', background: 'rgba(255,255,255,0.07)', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 8, color: 'white', fontSize: 12, outline: 'none', cursor: 'pointer' }}
          >
            {TYPE_OPTIONS.map(o => <option key={o} value={o} style={{ background: '#1a1a2e' }}>{o}</option>)}
          </select>
        </div>
      </div>

      {/* Bilingual Copilot Card */}
      <div style={{ margin: '0 14px 14px', background: 'rgba(102,126,234,0.15)', border: '1px solid rgba(102,126,234,0.25)', borderRadius: 12, padding: '14px' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
          <div style={{ width: 24, height: 24, borderRadius: 6, background: 'linear-gradient(135deg,#667eea,#764ba2)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 12 }}>✨</div>
          <span style={{ color: 'white', fontWeight: 600, fontSize: 12 }}>Multilingual Copilot</span>
        </div>
        <p style={{ color: 'rgba(255,255,255,0.55)', fontSize: 11, lineHeight: 1.5 }}>
          Translates Chinese university emails and generates summaries in 10 languages for international students at CGU.
        </p>
      </div>

      {/* Footer: data summary, then Settings in the bottom-left corner */}
      <div style={{ padding: '12px 14px 16px', borderTop: '1px solid rgba(255,255,255,0.08)' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '0 6px', marginBottom: 10 }}>
          <Database size={12} color="#6b7280" aria-hidden="true" />
          <span style={{ color: 'rgba(255,255,255,0.7)', fontSize: 11, fontFamily: 'monospace' }}>emails.db</span>
          <span style={{ color: 'rgba(255,255,255,0.3)', fontSize: 11 }}>·</span>
          <span style={{ color: '#a78bfa', fontSize: 11, fontWeight: 700 }}>{totalEmails}</span>
          <span style={{ color: 'rgba(255,255,255,0.4)', fontSize: 11 }}>email{totalEmails === 1 ? '' : 's'}</span>
        </div>
        <button
          type="button"
          onClick={onOpenSettings}
          aria-current={settingsActive ? 'page' : undefined}
          title="Student profile, prompts and default options"
          className={`sidebar-settings-btn ${settingsActive ? 'is-active' : ''}`}
        >
          <Settings size={17} aria-hidden="true" />
          <span style={{ fontSize: 13, fontWeight: 600 }}>Settings</span>
          {settingsNeedsAttention && (
            <span role="img" aria-label="Needs attention: API key missing" title="CGU_API_KEY is missing"
              style={{ width: 8, height: 8, borderRadius: '50%', background: '#fbbf24', marginLeft: 'auto' }} />
          )}
          <ChevronRight size={14} aria-hidden="true" style={{ marginLeft: settingsNeedsAttention ? 0 : 'auto', opacity: 0.5 }} />
        </button>
      </div>

      <style>{`
        .sidebar-settings-btn { display: flex; align-items: center; gap: 10px; width: 100%; min-height: 44px; padding: 0 12px; border-radius: 10px; border: 1px solid rgba(255,255,255,0.08); background: rgba(255,255,255,0.04); color: rgba(255,255,255,0.85); cursor: pointer; transition: background 150ms ease-out, border-color 150ms ease-out; }
        .sidebar-settings-btn:hover { background: rgba(255,255,255,0.09); color: white; }
        .sidebar-settings-btn.is-active { background: rgba(102,126,234,0.28); border-color: rgba(167,139,250,0.45); color: white; }
        .sidebar-settings-btn:focus-visible { outline: 2px solid #a78bfa; outline-offset: 2px; }
      `}</style>
    </aside>
  );
}

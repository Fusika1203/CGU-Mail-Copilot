import { useState, useMemo } from 'react';
import { Sparkles, ChevronDown, ChevronUp, Calendar, Loader2, Download, FileText, AlertTriangle, XCircle } from 'lucide-react';
import type { Email, Priority, EmailType } from '../types';
import { matchEmails, selectForDigest, DIGEST_CAP, type DigestSelectionOptions } from '../lib/digestSelection';
import { labelFor, type AppSettings } from '../lib/settings';
import { useDefaultState } from '../lib/useDefaultState';

// Same short "YYYY-MM-DD HH:MM" format used by the Email List table (InboxTable).
function fmtDate(ts: string): string {
  const d = new Date(ts);
  if (isNaN(d.getTime())) return ts.slice(0, 16);
  return d.toISOString().slice(0, 16).replace('T', ' ');
}

// ── Markdown renderer ────────────────────────────────────────────────────────
function parseInlineCode(txt: string): React.ReactNode {
  const parts = txt.split(/`([^`]+)`/g);
  if (parts.length <= 1) return txt;
  return parts.map((part, i) =>
    i % 2 === 1
      ? <code key={i} style={{ background: '#f1f5f9', border: '1px solid #e2e8f0', color: '#dc2626', fontFamily: 'monospace', fontSize: 11, padding: '0 4px', borderRadius: 4 }}>{part}</code>
      : part
  );
}
function parseInlineStyles(txt: string): React.ReactNode {
  const parts = txt.split(/\*\*([^*]+)\*\*/g);
  if (parts.length <= 1) return parseInlineCode(txt);
  return parts.map((part, i) =>
    i % 2 === 1
      ? <strong key={i} style={{ fontWeight: 700, color: '#1e1b4b', background: 'rgba(99,102,241,0.08)', padding: '0 3px', borderRadius: 3 }}>{part}</strong>
      : parseInlineCode(part)
  );
}
// Splits `[Email #ID]` citations out of inline text into clickable pills (the
// backend prompt requires the model to cite every deadline/action this way,
// mirroring /api/chat's citation contract). Non-citation text still gets the
// bold/code inline styling above.
function parseInlineCitations(txt: string, onCitation: (id: number) => void): React.ReactNode {
  const parts = txt.split(/(\[Email\s+#\d+\])/gi).filter(Boolean);
  if (parts.length <= 1) return parseInlineStyles(txt);
  return parts.map((part, i) => {
    const m = part.match(/^\[Email\s+#(\d+)\]$/i);
    if (!m) return <span key={i}>{parseInlineStyles(part)}</span>;
    const emailId = Number(m[1]);
    return (
      <button
        key={i}
        type="button"
        onClick={() => onCitation(emailId)}
        title={`Jump to Email #${emailId} in the preview list below`}
        style={{ display: 'inline-flex', alignItems: 'center', margin: '0 1px', border: '1px solid #c7d2fe', borderRadius: 5, padding: '1px 5px', background: '#eef2ff', color: '#4f46e5', fontFamily: 'inherit', fontSize: 10, fontWeight: 700, cursor: 'pointer', verticalAlign: 'baseline' }}
      >
        Email #{emailId}
      </button>
    );
  });
}
// Block-based renderer: groups consecutive bullet / numbered lines into a single
// <ul>/<ol> (instead of loose <li>), and supports #, ##, ###, #### headings.
// Only text nodes are rendered — no raw HTML is ever inserted. `onCitation` wires
// [Email #ID] citations to the Preview table (see showSource below).
function renderMarkdown(text: string, onCitation: (id: number) => void): React.ReactNode[] {
  const lines = text.split('\n');
  const blocks: React.ReactNode[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;
  let key = 0;

  const flushList = () => {
    if (!list) return;
    const items = list.items.map((it, j) => (
      <li key={j} style={{ marginBottom: 4, color: '#475569', fontSize: 12, lineHeight: 1.6 }}>{parseInlineCitations(it, onCitation)}</li>
    ));
    blocks.push(
      list.ordered
        ? <ol key={`b${key++}`} style={{ margin: '4px 0 8px', paddingLeft: 22 }}>{items}</ol>
        : <ul key={`b${key++}`} style={{ margin: '4px 0 8px', paddingLeft: 22, listStyleType: 'disc' }}>{items}</ul>
    );
    list = null;
  };

  for (const line of lines) {
    const bullet = line.match(/^\s*[-*]\s+(.*)/);
    const numbered = line.match(/^\s*\d+\.\s+(.*)/);
    if (bullet) {
      if (!list || list.ordered) { flushList(); list = { ordered: false, items: [] }; }
      list.items.push(bullet[1]);
      continue;
    }
    if (numbered) {
      if (!list || !list.ordered) { flushList(); list = { ordered: true, items: [] }; }
      list.items.push(numbered[1]);
      continue;
    }
    flushList();
    if (line.startsWith('#### '))
      blocks.push(<h5 key={`b${key++}`} style={{ fontSize: 12, fontWeight: 700, color: '#374151', margin: '10px 0 4px' }}>{line.replace('#### ', '')}</h5>);
    else if (line.startsWith('### '))
      blocks.push(<h3 key={`b${key++}`} style={{ fontSize: 13, fontWeight: 700, color: '#1e1b4b', margin: '14px 0 5px' }}>{line.replace('### ', '')}</h3>);
    else if (line.startsWith('## '))
      blocks.push(<h4 key={`b${key++}`} style={{ fontSize: 15, fontWeight: 800, color: '#0f172a', margin: '18px 0 8px', paddingBottom: 4, borderBottom: '1px solid #e0e7ff' }}>{line.replace('## ', '')}</h4>);
    else if (line.startsWith('# '))
      blocks.push(<h2 key={`b${key++}`} style={{ fontSize: 18, fontWeight: 800, color: '#1e1b4b', margin: '4px 0 12px' }}>{line.replace('# ', '')}</h2>);
    else if (/^---+$/.test(line.trim()))
      blocks.push(<hr key={`b${key++}`} style={{ margin: '12px 0', borderColor: '#e2e8f0', borderStyle: 'dashed' }} />);
    else if (line.trim() === '')
      blocks.push(<div key={`b${key++}`} style={{ height: 5 }} />);
    else
      blocks.push(<p key={`b${key++}`} style={{ color: '#475569', fontSize: 12, lineHeight: 1.65, marginBottom: 5 }}>{parseInlineCitations(line, onCitation)}</p>);
  }
  flushList();
  return blocks;
}

// ── Constants ────────────────────────────────────────────────────────────────

const RANGE_OPTIONS = ['Today', 'Past 3 Days', 'Past Week (Recommended)', 'Past 30 Days', 'All Saved Emails'];
const RANGE_API: Record<string, string> = {
  'Today': 'Today', 'Past 3 Days': 'Last 3 days',
  'Past Week (Recommended)': 'Last 7 days', 'Past 30 Days': 'Last 30 days',
  'All Saved Emails': 'All',
};

const LANGUAGES = [
  'Tiếng Việt (Vietnamese)', 'English', '中文繁體 (Traditional Chinese)',
  '日本語 (Japanese)', '한국어 (Korean)', 'ภาษาไทย (Thai)',
  'Bahasa Indonesia', 'Français (French)', 'Deutsch (German)',
  'हिन्दी (Hindi)',
];
const LANG_API: Record<string, string> = {
  'Tiếng Việt (Vietnamese)': 'Vietnamese', 'English': 'English',
  '中文繁體 (Traditional Chinese)': 'Traditional Chinese',
  '日本語 (Japanese)': 'Japanese', '한국어 (Korean)': 'Korean',
  'ภาษาไทย (Thai)': 'Thai', 'Bahasa Indonesia': 'Indonesian',
  'Français (French)': 'French', 'Deutsch (German)': 'German',
  'हिन्दी (Hindi)': 'Hindi',
};

const ALL_PRIORITIES: Priority[] = ['High', 'Medium', 'Low'];
const PRI_STYLE: Record<Priority, { bg: string; color: string }> = {
  High:   { bg: '#fff5f5', color: '#ff4b4b' },
  Medium: { bg: '#fff7ed', color: '#ff8c00' },
  Low:    { bg: '#f0fff4', color: '#00b894' },
};

const ALL_TYPES: EmailType[] = ['thesis', 'scholarship', 'course', 'admin', 'event', 'visa-arc', 'internship', 'lab', 'research', 'awards', 'other'];
const TYPE_LABEL: Record<EmailType, string> = {
  thesis: 'Thesis', scholarship: 'Scholarship', course: 'Course', admin: 'Admin',
  event: 'Events', 'visa-arc': 'Visa/ARC', internship: 'Internship', lab: 'Lab', research: 'Research',
  awards: 'Awards', other: 'Other',
};
const TYPE_STYLE: Record<EmailType, { bg: string; color: string }> = {
  thesis:       { bg: '#ede9fe', color: '#7c3aed' },
  scholarship:  { bg: '#d1fae5', color: '#065f46' },
  course:       { bg: '#dbeafe', color: '#1d4ed8' },
  admin:        { bg: '#f3f4f6', color: '#374151' },
  event:        { bg: '#fef3c7', color: '#92400e' },
  'visa-arc':   { bg: '#d1fae5', color: '#059669' },
  internship:   { bg: '#e0e7ff', color: '#4338ca' },
  lab:          { bg: '#e0f2fe', color: '#0369a1' },
  research:     { bg: '#fce7f3', color: '#9d174d' },
  awards:       { bg: '#fff7ed', color: '#c2410c' },
  other:        { bg: '#f9fafb', color: '#6b7280' },
};

// ── Component ────────────────────────────────────────────────────────────────

interface DigestPageProps {
  emails: Email[];
  onOpenEmail: (emailId: number) => void;
  /** Starting filters from Settings. */
  defaults: AppSettings['digest'];
  /** API language name from Settings, e.g. 'English'. */
  defaultLanguage: string;
}

interface ResultMeta { lang: string; range: string; count: number; ids: number[]; }

export default function DigestPage({ emails, onOpenEmail, defaults, defaultLanguage }: DigestPageProps) {
  const [digestRange, setDigestRange] = useDefaultState(labelFor(RANGE_API, defaults.default_range, 'Past Week (Recommended)'));
  const [digestLang, setDigestLang] = useDefaultState(labelFor(LANG_API, defaultLanguage, 'English'));
  // Start with the full saved mailbox. Users can opt into CGU-only filtering
  // when they specifically want to exclude external newsletters or services.
  const [cguOnly, setCguOnly] = useDefaultState(defaults.cgu_only);
  // Empty selection means every priority; without Low it starts as High + Medium.
  const startPriorities = (includeLow: boolean): Priority[] => (includeLow ? [] : ['High', 'Medium']);
  const [selectedPriorities, setSelectedPriorities] = useState<Priority[]>(() => startPriorities(defaults.include_low_priority));
  const [prevIncludeLow, setPrevIncludeLow] = useState(defaults.include_low_priority);
  if (prevIncludeLow !== defaults.include_low_priority) {
    setPrevIncludeLow(defaults.include_low_priority);
    setSelectedPriorities(startPriorities(defaults.include_low_priority));
  }
  const [selectedTypes, setSelectedTypes] = useState<EmailType[]>([]);
  const [maxEmails, setMaxEmails] = useState(DIGEST_CAP);
  const [showPreview, setShowPreview] = useState(false);
  const [digest, setDigest] = useState('');
  const [resultMeta, setResultMeta] = useState<ResultMeta | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [highlightedSourceId, setHighlightedSourceId] = useState<number | null>(null);

  const includeLowPriority = selectedPriorities.length === 0 || selectedPriorities.includes('Low');

  // Options shared by "how many match" and "what gets sent" so both agree with the backend.
  const selectionOpts: DigestSelectionOptions = useMemo(() => ({
    rangeApi: RANGE_API[digestRange] ?? digestRange,
    cguOnly,
    priorities: selectedPriorities,
    emailTypes: selectedTypes,
    includeLowPriority,
    maxEmails,
  }), [digestRange, cguOnly, selectedPriorities, selectedTypes, includeLowPriority, maxEmails]);

  // Full matching set (no cap) → the count. Uses the same filters as the backend.
  const matchingCount = useMemo(
    () => matchEmails(emails, selectionOpts).length,
    [emails, selectionOpts]
  );
  // Exact ordered + capped list the backend will process → the Preview.
  const previewEmails = useMemo(
    () => selectForDigest(emails, selectionOpts),
    [emails, selectionOpts]
  );

  const capped = matchingCount > DIGEST_CAP;
  const sliderMax = Math.max(1, Math.min(matchingCount, DIGEST_CAP));

  // Sync the slider to the (capped) max matching when filters change. Adjusted
  // during render, not in an Effect (https://react.dev/learn/you-might-not-need-an-effect).
  const [prevSliderMax, setPrevSliderMax] = useState(sliderMax);
  if (prevSliderMax !== sliderMax) {
    setPrevSliderMax(sliderMax);
    setMaxEmails(sliderMax);
  }

  const togglePriority = (p: Priority) =>
    setSelectedPriorities(prev => prev.includes(p) ? prev.filter(x => x !== p) : [...prev, p]);
  const toggleType = (t: EmailType) =>
    setSelectedTypes(prev => prev.includes(t) ? prev.filter(x => x !== t) : [...prev, t]);

  // Clicking an [Email #ID] citation in the generated digest expands the Preview
  // (if collapsed) and scrolls/highlights the matching row, mirroring Ask AI's
  // citation-to-source behavior. Jumping to Inbox itself is a separate explicit
  // action (the "Open in Inbox" button on each row) so a stray click doesn't
  // navigate away from the digest.
  const showSource = (emailId: number) => {
    if (!previewEmails.some(e => e.id === emailId)) return;
    setHighlightedSourceId(emailId);
    setShowPreview(true);
    window.setTimeout(() => {
      document.getElementById(`digest-source-${emailId}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 0);
  };

  const downloadMarkdown = () => {
    if (!digest) return;
    const blob = new Blob([digest], { type: 'text/markdown;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `CGU_Email_Digest_${new Date().toISOString().split('T')[0]}.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleGenerate = async () => {
    setLoading(true);
    setError(null);
    // Keep the previous digest/result visible during a retry; only replace on success.
    try {
      const res = await fetch('/api/digest', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          digest_range: selectionOpts.rangeApi,
          language: LANG_API[digestLang] ?? digestLang,
          cgu_only: cguOnly,
          include_low_priority: includeLowPriority,
          max_emails: maxEmails,
          priorities: selectedPriorities,
          email_types: selectedTypes,
        }),
      });
      if (!res.ok) {
        let detail = `The digest request failed (HTTP ${res.status}).`;
        try {
          const j = await res.json();
          if (j?.detail) detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail);
        } catch { /* non-JSON error body */ }
        setError(detail);
        return;
      }
      const data = await res.json();
      setDigest(data.digest || '');
      setResultMeta({
        lang: digestLang,
        range: digestRange,
        count: data.email_count ?? previewEmails.length,
        ids: Array.isArray(data.email_ids_used) ? data.email_ids_used : [],
      });
    } catch {
      setError('Connection failed. Please ensure the backend server is running on port 8001, then try again.');
    } finally {
      setLoading(false);
    }
  };

  const chipBase: React.CSSProperties = {
    display: 'inline-flex', alignItems: 'center', gap: 4,
    padding: '4px 12px', borderRadius: 8, fontSize: 11, fontWeight: 700,
    cursor: 'pointer', border: '1.5px solid', transition: 'all 0.15s',
    letterSpacing: '0.03em', userSelect: 'none',
  };

  const miniBtn: React.CSSProperties = {
    background: 'none', border: 'none', cursor: 'pointer',
    fontSize: 10, fontWeight: 600, color: '#667eea', padding: '2px 4px',
  };

  return (
    <div style={{ padding: 28 }}>
      <div style={{ marginBottom: 24 }}>
        <h2 style={{ fontSize: 25, fontWeight: 800, color: '#1a1a2e', margin: '0 0 4px', display: 'flex', alignItems: 'center', gap: 8 }}>
          <span role="img" aria-label="digest">📋</span> Digest Compiler
        </h2>
        <p style={{ color: '#9ca3af', fontSize: 13 }}>Compile multiple school emails into a clean executive digest, structured with urgent action cards and academic calendars.</p>
      </div>

      {/* ── Filter settings ─────────────────────────────────────────────────── */}
      <div style={{ background: 'white', borderRadius: 14, border: '1px solid #e8eaf0', padding: 24, marginBottom: 20, boxShadow: '0 2px 8px rgba(0,0,0,0.04)' }}>
        <div style={{ fontSize: 10, fontWeight: 700, color: '#9ca3af', letterSpacing: '0.08em', marginBottom: 18, display: 'flex', alignItems: 'center', gap: 6 }}>
          <Calendar size={12} /> DIGEST COMPILATION FILTER SETTINGS
        </div>

        {/* Row 1: Range + Language + CGU only */}
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr auto', gap: 16, marginBottom: 18, alignItems: 'end' }}>
          <div>
            <label style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.06em', color: '#374151', display: 'block', marginBottom: 6 }}>DIGEST RANGE</label>
            <select value={digestRange} onChange={e => setDigestRange(e.target.value)}
              style={{ width: '100%', padding: '9px 10px', border: '1px solid #e8eaf0', borderRadius: 8, fontSize: 13, outline: 'none', background: 'white' }}>
              {RANGE_OPTIONS.map(o => <option key={o}>{o}</option>)}
            </select>
          </div>
          <div>
            <label style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.06em', color: '#374151', display: 'block', marginBottom: 6 }}>DIGEST LANGUAGE</label>
            <select value={digestLang} onChange={e => setDigestLang(e.target.value)}
              style={{ width: '100%', padding: '9px 10px', border: '1px solid #e8eaf0', borderRadius: 8, fontSize: 13, outline: 'none', background: 'white' }}>
              {LANGUAGES.map(o => <option key={o}>{o}</option>)}
            </select>
          </div>
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer', fontSize: 10, letterSpacing: '0.06em', color: '#374151', fontWeight: 700, padding: '9px 0' }}>
            <input type="checkbox" checked={cguOnly} onChange={e => setCguOnly(e.target.checked)} style={{ width: 15, height: 15, accentColor: '#667eea' }} />
            CGU ONLY
          </label>
        </div>

        {/* Row 2: Priority chips */}
        <div style={{ marginBottom: 14 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
            <span style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.06em', color: '#374151' }}>PRIORITY</span>
            <button style={miniBtn} onClick={() => setSelectedPriorities([...ALL_PRIORITIES])}>All</button>
            <span style={{ color: '#d1d5db', fontSize: 10 }}>·</span>
            <button style={miniBtn} onClick={() => setSelectedPriorities([])}>Clear</button>
            {selectedPriorities.length === 0 && (
              <span style={{ fontSize: 10, color: '#9ca3af', fontStyle: 'italic' }}>(all included)</span>
            )}
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {ALL_PRIORITIES.map(p => {
              const active = selectedPriorities.includes(p);
              const s = PRI_STYLE[p];
              return (
                <button key={p} onClick={() => togglePriority(p)}
                  style={{
                    ...chipBase,
                    background: active ? s.bg : 'white',
                    color: active ? s.color : '#9ca3af',
                    borderColor: active ? s.color + '55' : '#e8eaf0',
                  }}>
                  {p}
                </button>
              );
            })}
          </div>
        </div>

        {/* Row 3: Type chips */}
        <div style={{ marginBottom: 18 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
            <span style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.06em', color: '#374151' }}>EMAIL TYPE</span>
            <button style={miniBtn} onClick={() => setSelectedTypes([...ALL_TYPES])}>All</button>
            <span style={{ color: '#d1d5db', fontSize: 10 }}>·</span>
            <button style={miniBtn} onClick={() => setSelectedTypes([])}>Clear</button>
            {selectedTypes.length === 0 && (
              <span style={{ fontSize: 10, color: '#9ca3af', fontStyle: 'italic' }}>(all included)</span>
            )}
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {ALL_TYPES.map(t => {
              const active = selectedTypes.includes(t);
              const s = TYPE_STYLE[t];
              return (
                <button key={t} onClick={() => toggleType(t)}
                  style={{
                    ...chipBase,
                    background: active ? s.bg : 'white',
                    color: active ? s.color : '#9ca3af',
                    borderColor: active ? s.color + '33' : '#e8eaf0',
                  }}>
                  {TYPE_LABEL[t]}
                </button>
              );
            })}
          </div>
        </div>

        {/* Row 4: Slider + Generate */}
        <div style={{ display: 'flex', alignItems: 'center', gap: 20 }}>
          <div style={{ flex: 1 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <label style={{ fontSize: 10, fontWeight: 700, letterSpacing: '0.06em', color: '#374151' }}>MAX EMAIL SUMMARIES TO USE</label>
                {!capped && maxEmails < matchingCount && (
                  <button onClick={() => setMaxEmails(sliderMax)}
                    style={{ fontSize: 10, fontWeight: 600, color: '#667eea', background: '#eef2ff', border: '1px solid #c7d2fe', borderRadius: 6, padding: '2px 8px', cursor: 'pointer' }}>
                    Use all
                  </button>
                )}
              </div>
              <span style={{ fontSize: 12, fontWeight: 700, color: maxEmails >= sliderMax ? '#00b894' : '#667eea' }}>
                {Math.min(maxEmails, sliderMax)} <span style={{ fontWeight: 400, color: '#9ca3af' }}>/ {matchingCount} matching</span>
              </span>
            </div>
            <input type="range" min={1} max={sliderMax} value={Math.min(maxEmails, sliderMax)}
              onChange={e => setMaxEmails(Number(e.target.value))}
              style={{ width: '100%', accentColor: '#667eea' }} />
            {capped && (
              <div style={{ marginTop: 10, background: '#fffbeb', border: '1px solid #fcd34d', borderRadius: 10, padding: '12px 16px', display: 'flex', alignItems: 'flex-start', gap: 10 }}>
                <AlertTriangle size={15} color="#d97706" style={{ marginTop: 1, flexShrink: 0 }} />
                <div>
                  <div style={{ fontSize: 12, fontWeight: 700, color: '#92400e', marginBottom: 3 }}>Digest Size Limit</div>
                  <div style={{ fontSize: 11, color: '#b45309', lineHeight: 1.5 }}>
                    {matchingCount} emails match your filters. To stay within the AI token limit, a digest processes at most <strong>{DIGEST_CAP}</strong> emails (highest priority first). Narrow the date range or filters to focus on specific emails.
                  </div>
                </div>
              </div>
            )}
          </div>
          <button
            onClick={handleGenerate}
            disabled={loading || matchingCount === 0}
            style={{
              display: 'flex', alignItems: 'center', gap: 8, padding: '10px 22px',
              background: loading || matchingCount === 0 ? '#e8eaf0' : 'linear-gradient(135deg,#667eea,#764ba2)',
              color: loading || matchingCount === 0 ? '#9ca3af' : 'white',
              border: 'none', borderRadius: 10, fontSize: 13, fontWeight: 700,
              cursor: loading || matchingCount === 0 ? 'not-allowed' : 'pointer',
              boxShadow: loading || matchingCount === 0 ? 'none' : '0 4px 14px rgba(102,126,234,0.4)',
              whiteSpace: 'nowrap', marginTop: 18,
            }}
          >
            {loading
              ? <><Loader2 size={14} style={{ animation: 'spin 1s linear infinite' }} /> CGU AI is building Digest...</>
              : <><Sparkles size={14} /> Generate Digest</>}
          </button>
        </div>
      </div>

      {/* ── Error banner ────────────────────────────────────────────────────── */}
      {error && !loading && (
        <div style={{ background: '#fff5f5', border: '1px solid #fed7d7', borderRadius: 12, padding: '14px 18px', marginBottom: 20, display: 'flex', alignItems: 'flex-start', gap: 10 }}>
          <XCircle size={16} color="#ff4b4b" style={{ marginTop: 1, flexShrink: 0 }} />
          <div>
            <div style={{ fontSize: 13, fontWeight: 700, color: '#c53030', marginBottom: 2 }}>Digest generation failed</div>
            <div style={{ fontSize: 12, color: '#e53e3e', lineHeight: 1.5 }}>{error}</div>
          </div>
        </div>
      )}

      {/* ── Preview section ─────────────────────────────────────────────────── */}
      <div style={{ background: 'white', borderRadius: 14, border: '1px solid #e8eaf0', overflow: 'hidden', marginBottom: 20, boxShadow: '0 2px 8px rgba(0,0,0,0.04)' }}>
        <button
          onClick={() => setShowPreview(!showPreview)}
          style={{ width: '100%', padding: '14px 20px', background: 'none', border: 'none', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 12, fontWeight: 700, color: '#374151', letterSpacing: '0.06em' }}
        >
          <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <Calendar size={13} color="#667eea" />
            PREVIEW EMAIL LIST ({previewEmails.length} ITEMS TO BE PROCESSED)
          </span>
          {showPreview ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
        </button>
        {showPreview && (
          <div style={{ borderTop: '1px solid #f0f2f8', overflow: 'auto' }}>
            <div style={{ padding: '8px 20px', fontSize: 11, color: '#9ca3af', background: '#fafbfc', borderBottom: '1px solid #f0f2f8' }}>
              Ordered by highest priority first, newest within each priority. These are the exact emails (and order) sent to the AI, and every <span style={{ color: '#4f46e5', fontWeight: 700 }}>Email #ID</span> citation in the digest below points to a row here.
            </div>
            {previewEmails.length === 0 ? (
              <div style={{ padding: 20, textAlign: 'center', color: '#9ca3af', fontSize: 12 }}>No emails match the current filters.</div>
            ) : (
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
                <thead>
                  <tr style={{ background: '#fafbfc' }}>
                    {['ID', 'Priority', 'Received', 'Type', 'Subject', 'Deadline', 'Actions'].map(h => (
                      <th key={h} style={{ padding: '8px 16px', textAlign: 'left', color: '#9ca3af', fontWeight: 700, fontSize: 10, letterSpacing: '0.06em', borderBottom: '1px solid #f0f2f8' }}>{h.toUpperCase()}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {previewEmails.map(e => {
                    const used = resultMeta ? resultMeta.ids.includes(e.id) : null;
                    const isHighlighted = highlightedSourceId === e.id;
                    return (
                      <tr
                        key={e.id}
                        id={`digest-source-${e.id}`}
                        style={{ borderBottom: '1px solid #f8f9fc', background: isHighlighted ? '#eef2ff' : used === false ? '#fafafa' : 'white', transition: 'background 0.3s' }}
                      >
                        <td style={{ padding: '8px 16px', color: '#9ca3af', fontFamily: 'monospace', fontSize: 11 }}>#{e.id}</td>
                        <td style={{ padding: '8px 16px' }}>
                          <span style={{ display: 'inline-block', padding: '2px 8px', borderRadius: 6, fontSize: 10, fontWeight: 700, background: PRI_STYLE[e.priority].bg, color: PRI_STYLE[e.priority].color }}>{e.priority}</span>
                        </td>
                        <td style={{ padding: '8px 16px', color: '#6b7280', fontFamily: 'monospace', fontSize: 11 }}>{fmtDate(e.receivedTime)}</td>
                        <td style={{ padding: '8px 16px' }}>
                          <span style={{ display: 'inline-block', padding: '2px 8px', borderRadius: 6, fontSize: 10, fontWeight: 700, background: TYPE_STYLE[e.emailType]?.bg ?? '#f9fafb', color: TYPE_STYLE[e.emailType]?.color ?? '#6b7280' }}>{TYPE_LABEL[e.emailType] ?? e.emailType}</span>
                        </td>
                        <td style={{ padding: '8px 16px', color: '#1a1a2e', maxWidth: 300, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{e.subjectEN || e.subject}</td>
                        <td style={{ padding: '8px 16px', color: e.deadline ? '#ff4b4b' : '#d1d5db', fontWeight: e.deadline ? 600 : 400, fontSize: 11 }}>{e.deadline ?? 'N/A'}</td>
                        <td style={{ padding: '8px 16px' }}>
                          <button
                            type="button"
                            onClick={() => onOpenEmail(e.id)}
                            style={{ border: 0, padding: 0, background: 'transparent', color: '#4f46e5', fontSize: 10, fontWeight: 700, cursor: 'pointer', textDecoration: 'underline', whiteSpace: 'nowrap' }}
                          >
                            Open in Inbox
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>
        )}
      </div>

      {/* ── Generated digest ────────────────────────────────────────────────── */}
      {digest && resultMeta && !loading && (
        <div style={{ background: 'white', borderRadius: 14, border: '1px solid #c7d2fe', boxShadow: '0 4px 24px rgba(99,102,241,0.07)', padding: 24 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16, paddingBottom: 14, borderBottom: '1px solid #e0e7ff' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <div style={{ background: '#eef2ff', padding: 8, borderRadius: 10, flexShrink: 0 }}>
                <FileText size={16} color="#4f46e5" />
              </div>
              <div>
                <div style={{ fontWeight: 700, fontSize: 13, color: '#1e1b4b' }}>Generated Executive Digest</div>
                <div style={{ fontSize: 10, color: '#9ca3af' }}>
                  {resultMeta.lang} · {resultMeta.range} · {resultMeta.count} email(s) processed
                </div>
              </div>
            </div>
            <button
              onClick={downloadMarkdown}
              style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '7px 14px', background: '#f1f5f9', color: '#374151', border: '1px solid #e2e8f0', borderRadius: 8, fontSize: 12, fontWeight: 600, cursor: 'pointer' }}
            >
              <Download size={13} /> Download Markdown
            </button>
          </div>
          <div style={{ background: 'rgba(239,246,255,0.5)', border: '1px solid rgba(147,197,253,0.4)', borderRadius: 10, padding: '16px 20px' }}>
            {renderMarkdown(digest, showSource)}
          </div>
          <div style={{ marginTop: 11, color: '#8491a5', fontSize: 10 }}>
            Click an <span style={{ color: '#4f46e5', fontWeight: 700 }}>Email #ID</span> citation to jump to its row in the preview list, then use <strong>Open in Inbox</strong> to read the full email.
          </div>
        </div>
      )}
      <style>{`@keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }`}</style>
    </div>
  );
}

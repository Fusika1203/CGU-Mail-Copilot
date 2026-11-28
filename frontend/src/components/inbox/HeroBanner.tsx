import { AlertTriangle, CheckCircle } from 'lucide-react';

interface HeroBannerProps {
  highCount: number;
  urgentOnly: boolean;
  onUrgentClick: () => void;
}

export default function HeroBanner({ highCount, urgentOnly, onUrgentClick }: HeroBannerProps) {
  return (
    <div style={{ marginBottom: 20 }}>
      {/* Gradient hero */}
      <div style={{ background: 'linear-gradient(135deg, #667eea 0%, #764ba2 100%)', borderRadius: 16, padding: '28px 32px', marginBottom: 14, position: 'relative', overflow: 'hidden' }}>
        <div style={{ position: 'absolute', top: -20, right: -20, width: 160, height: 160, borderRadius: '50%', background: 'rgba(255,255,255,0.06)' }} />
        <div style={{ position: 'absolute', bottom: -40, right: 60, width: 100, height: 100, borderRadius: '50%', background: 'rgba(255,255,255,0.04)' }} />
        <div style={{ position: 'relative' }}>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, background: 'rgba(255,255,255,0.2)', borderRadius: 20, padding: '4px 12px', marginBottom: 12 }}>
            <span style={{ fontSize: 12 }}>✨</span>
            <span style={{ color: 'white', fontSize: 11, fontWeight: 600, letterSpacing: '0.06em' }}>AI STUDENT ASSISTANT</span>
          </div>
          <h1 style={{ color: 'white', fontSize: 25, fontWeight: 800, margin: '0 0 8px', lineHeight: 1.2 }}>CGU Mail Copilot</h1>
          <p style={{ color: 'rgba(255,255,255,0.8)', fontSize: 13, lineHeight: 1.6, maxWidth: 620 }}>
            Reads your Chang Gung University emails and turns them into clear, prioritized, multilingual summaries, so you can ask questions, compile digests, and never miss a deadline.
          </p>
        </div>
      </div>

      {/* Alert bar */}
      {highCount > 0 ? (
        <button
          type="button"
          onClick={onUrgentClick}
          aria-pressed={urgentOnly}
          style={{
            width: '100%',
            background: urgentOnly ? '#fff1f1' : '#fff5f5',
            border: urgentOnly ? '1px solid #ff9b9b' : '1px solid #fed7d7',
            borderLeft: '4px solid #ff4b4b',
            borderRadius: 10,
            padding: '12px 16px',
            display: 'flex',
            alignItems: 'flex-start',
            gap: 10,
            textAlign: 'left',
            cursor: 'pointer',
            boxShadow: urgentOnly ? '0 4px 16px rgba(255,75,75,0.16)' : 'none',
            transition: 'all 0.15s ease',
          }}
        >
          <AlertTriangle size={16} color="#ff4b4b" style={{ marginTop: 1, flexShrink: 0 }} />
          <div>
            <div style={{ fontWeight: 700, fontSize: 13, color: '#c53030' }}>Action Required: Urgent Items Pending</div>
            <div style={{ fontSize: 12, color: '#e53e3e', marginTop: 2 }}>
              You have <strong>{highCount} high-priority email(s)</strong> awaiting your replies, submissions, or corrections. Check advisor notes and school scholarship deadlines below immediately.
            </div>
          </div>
        </button>
      ) : (
        <div style={{ background: '#f0fff4', border: '1px solid #c6f6d5', borderLeft: '4px solid #00b894', borderRadius: 10, padding: '12px 16px', display: 'flex', alignItems: 'center', gap: 10 }}>
          <CheckCircle size={16} color="#00b894" style={{ flexShrink: 0 }} />
          <div style={{ fontWeight: 600, fontSize: 13, color: '#276749' }}>All clear. No urgent actions right now.</div>
        </div>
      )}
    </div>
  );
}

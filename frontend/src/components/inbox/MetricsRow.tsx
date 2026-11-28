import type { Email } from '../../types';

export type CardFilter = 'High' | 'Medium' | 'Low' | 'files' | null;

interface MetricsRowProps {
  emails: Email[];
  activeCard: CardFilter;
  onCardClick: (filter: CardFilter) => void;
}

export default function MetricsRow({ emails, activeCard, onCardClick }: MetricsRowProps) {
  const total = emails.length;
  const high = emails.filter(e => e.priority === 'High').length;
  const medium = emails.filter(e => e.priority === 'Medium').length;
  const low = emails.filter(e => e.priority === 'Low').length;
  const withFiles = emails.filter(e => e.hasAttachments).length;

  const cards: { label: string; value: number; sub: string; color: string; dot: string | null; filter: CardFilter }[] = [
    { label: 'TOTAL EMAILS',   value: total,     sub: 'All scanned in DB',        color: '#667eea', dot: null,  filter: null },
    { label: 'HIGH PRIORITY',  value: high,      sub: 'Requires immediate view',  color: '#ff4b4b', dot: '🔴', filter: 'High' },
    { label: 'MEDIUM',         value: medium,    sub: 'Action within 7 days',     color: '#ff8c00', dot: '🟠', filter: 'Medium' },
    { label: 'LOW',            value: low,       sub: 'General campus news',      color: '#00b894', dot: '🟢', filter: 'Low' },
    { label: 'FILES ATTACHED', value: withFiles, sub: 'Syllabi / Forms attached', color: '#6c63ff', dot: '📎', filter: 'files' },
  ];

  return (
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(5, 1fr)', gap: 12, marginBottom: 24 }}>
      {cards.map(card => {
        const isActive = activeCard === card.filter;
        return (
          <div
            key={card.label}
            onClick={() => onCardClick(isActive ? null : card.filter)}
            style={{
              background: isActive ? `${card.color}10` : 'white',
              borderRadius: 14,
              padding: '18px 20px',
              border: isActive ? `2px solid ${card.color}` : '1px solid #e8eaf0',
              boxShadow: isActive ? `0 4px 16px ${card.color}30` : '0 2px 8px rgba(0,0,0,0.04)',
              cursor: 'pointer',
              transition: 'all 0.15s ease',
              userSelect: 'none',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 6 }}>
              {card.dot && <span style={{ fontSize: 12 }}>{card.dot}</span>}
              <span style={{ fontSize: 10, fontWeight: 700, color: isActive ? card.color : '#9ca3af', letterSpacing: '0.06em' }}>{card.label}</span>
            </div>
            <div style={{ fontSize: 32, fontWeight: 800, color: card.color, lineHeight: 1 }}>{card.value}</div>
            <div style={{ fontSize: 11, color: isActive ? card.color : '#9ca3af', marginTop: 4 }}>{card.sub}</div>
          </div>
        );
      })}
    </div>
  );
}

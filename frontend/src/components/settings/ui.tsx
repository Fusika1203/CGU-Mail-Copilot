import { useId, useState, type ReactNode, type KeyboardEvent } from 'react';
import { X } from 'lucide-react';
import { C } from './theme';

// ── Layout ────────────────────────────────────────────────────────────────────

export function Card({ title, description, action, children }: {
  title: string; description?: ReactNode; action?: ReactNode; children: ReactNode;
}) {
  return (
    <section style={{ background: C.surface, borderRadius: 8, padding: '20px 22px', marginBottom: 16, border: '1px solid var(--line)' }}>
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 16 }}>
        <div style={{ flex: '1 1 260px', minWidth: 0 }}>
          <h2 style={{ fontSize: 16, fontWeight: 650, color: C.ink }}>{title}</h2>
          {description && <p style={{ fontSize: 14, color: C.muted, marginTop: 4, lineHeight: 1.55, maxWidth: '72ch' }}>{description}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

export function Grid({ children }: { children: ReactNode }) {
  return <div className="settings-grid">{children}</div>;
}

// ── Field wrapper: visible label, helper text and inline message ──────────────

export function Field({ label, htmlFor, helper, message, tone = 'warn', children, full }: {
  label: string; htmlFor?: string; helper?: ReactNode; message?: ReactNode;
  tone?: 'warn' | 'danger'; children: ReactNode; full?: boolean;
}) {
  return (
    <div style={{ gridColumn: full ? '1 / -1' : undefined, minWidth: 0 }}>
      <label htmlFor={htmlFor} style={{ display: 'block', fontSize: 13, fontWeight: 600, color: C.text, marginBottom: 6 }}>{label}</label>
      {children}
      {helper && <p style={{ fontSize: 12, color: C.muted, marginTop: 6, lineHeight: 1.5, maxWidth: '72ch' }}>{helper}</p>}
      {message && (
        <p role="status" style={{ fontSize: 12, marginTop: 6, lineHeight: 1.5, color: tone === 'danger' ? C.danger : C.warn }}>{message}</p>
      )}
    </div>
  );
}

// ── Inputs ────────────────────────────────────────────────────────────────────

export function TextInput(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={`settings-input ${props.className ?? ''}`} />;
}

export function Select<T extends string>({ id, value, options, onChange }: {
  id: string; value: T; options: readonly { value: T; label: string }[]; onChange: (v: T) => void;
}) {
  return (
    <select id={id} className="settings-input" value={value} onChange={e => onChange(e.target.value as T)} style={{ cursor: 'pointer' }}>
      {options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );
}

export function NumberInput({ id, value, min, max, onChange }: {
  id: string; value: number; min: number; max: number; onChange: (v: number) => void;
}) {
  // Keep the raw text while typing so the field can be cleared; clamp on blur.
  const [text, setText] = useState(String(value));
  const [prev, setPrev] = useState(value);
  if (prev !== value) { setPrev(value); setText(String(value)); }
  const commit = () => {
    const n = Math.round(Number(text));
    const clamped = Number.isFinite(n) ? Math.min(max, Math.max(min, n)) : value;
    setText(String(clamped));
    if (clamped !== value) onChange(clamped);
  };
  return (
    <input
      id={id} type="number" inputMode="numeric" min={min} max={max} className="settings-input"
      value={text}
      onChange={e => setText(e.target.value)}
      onBlur={commit}
      onKeyDown={e => { if (e.key === 'Enter') commit(); }}
      style={{ maxWidth: 140 }}
    />
  );
}

export function Toggle({ label, description, checked, onChange }: {
  label: string; description?: string; checked: boolean; onChange: (v: boolean) => void;
}) {
  const id = useId();
  return (
    <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 16, padding: '10px 0' }}>
      <div>
        <label htmlFor={id} style={{ fontSize: 13, fontWeight: 600, color: C.text, cursor: 'pointer' }}>{label}</label>
        {description && <p style={{ fontSize: 12, color: C.muted, marginTop: 3, lineHeight: 1.5 }}>{description}</p>}
      </div>
      <button
        id={id} type="button" role="switch" aria-checked={checked}
        className="settings-switch"
        onClick={() => onChange(!checked)}
        style={{
          flexShrink: 0, width: 44, height: 26, borderRadius: 13, border: 'none', cursor: 'pointer', position: 'relative',
          background: checked ? C.accent : 'var(--line-strong)', transition: 'background 160ms ease-out',
        }}
      >
        <span style={{
          position: 'absolute', top: 3, left: checked ? 21 : 3, width: 20, height: 20, borderRadius: '50%',
          background: 'white', boxShadow: '0 1px 3px rgba(0,0,0,0.25)', transition: 'left 160ms ease-out',
        }} />
      </button>
    </div>
  );
}

/** Chips with a text box: Enter or comma adds an item, Backspace on empty removes the last one. */
export function TagInput({ id, values, onChange, placeholder, max = 20 }: {
  id: string; values: string[]; onChange: (v: string[]) => void; placeholder?: string; max?: number;
}) {
  const [draft, setDraft] = useState('');
  const add = (raw: string) => {
    const value = raw.replace(/,/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 80);
    setDraft('');
    if (!value || values.length >= max) return;
    if (values.some(v => v.toLowerCase() === value.toLowerCase())) return;
    onChange([...values, value]);
  };
  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); add(draft); }
    else if (e.key === 'Backspace' && !draft && values.length) onChange(values.slice(0, -1));
  };
  return (
    <div className="settings-tags">
      {values.map(v => (
        <span key={v} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, background: C.accentSoft, color: C.accentDark, borderRadius: 999, padding: '3px 4px 3px 10px', fontSize: 12, fontWeight: 600, maxWidth: '100%' }}>
          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{v}</span>
          <button type="button" aria-label={`Remove ${v}`} className="settings-chip-x" onClick={() => onChange(values.filter(x => x !== v))}>
            <X size={12} aria-hidden="true" />
          </button>
        </span>
      ))}
      <input
        id={id} value={draft} placeholder={values.length >= max ? `Limit of ${max} reached` : placeholder}
        disabled={values.length >= max}
        onChange={e => setDraft(e.target.value)} onKeyDown={onKeyDown} onBlur={() => draft && add(draft)}
        style={{ flex: '1 1 140px', minWidth: 120, border: 'none', outline: 'none', fontSize: 13, padding: '4px 2px', background: 'transparent', color: C.ink }}
      />
    </div>
  );
}

// ── Buttons ───────────────────────────────────────────────────────────────────

export function Button({ variant = 'secondary', children, ...rest }: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost';
}) {
  return <button type="button" {...rest} className={`settings-btn settings-btn-${variant} ${rest.className ?? ''}`}>{children}</button>;
}

export function Badge({ tone, children }: { tone: 'ok' | 'warn' | 'bad' | 'neutral'; children: ReactNode }) {
  const map = {
    ok: { bg: C.successSoft, color: C.success },
    warn: { bg: C.warnSoft, color: C.warn },
    bad: { bg: C.dangerSoft, color: C.danger },
    neutral: { bg: C.subtle, color: C.muted },
  }[tone];
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, background: map.bg, color: map.color, borderRadius: 999, padding: '3px 10px', fontSize: 12, fontWeight: 600, whiteSpace: 'nowrap' }}>
      {children}
    </span>
  );
}

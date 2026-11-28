import { Monitor, Moon, Sun } from 'lucide-react';
import type { ThemePref } from '../lib/theme';

const OPTIONS: { value: ThemePref; label: string; Icon: typeof Sun }[] = [
  { value: 'light', label: 'Light', Icon: Sun },
  { value: 'dark', label: 'Dark', Icon: Moon },
  { value: 'system', label: 'System', Icon: Monitor },
];

/** Light / Dark / System appearance switch (Settings page). */
export default function ThemeSwitch({ value, onChange }: {
  value: ThemePref; onChange: (p: ThemePref) => void;
}) {
  return (
    <div className="seg theme-switch" role="group" aria-label="Appearance">
      {OPTIONS.map(({ value: v, label, Icon }) => (
        <button key={v} type="button" aria-pressed={value === v} onClick={() => onChange(v)}>
          <Icon size={15} aria-hidden="true" />
          <span>{label}</span>
        </button>
      ))}
    </div>
  );
}

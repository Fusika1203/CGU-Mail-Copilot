// Appearance preference: light, dark, or follow the operating system.
// Stored per device in localStorage (it is a viewing preference, not student data).
// index.html applies the same key before React loads, so the page never flashes.
import { useCallback, useState } from 'react';

export type ThemePref = 'light' | 'dark' | 'system';
const KEY = 'cgu_theme';

export function readThemePref(): ThemePref {
  try {
    const v = localStorage.getItem(KEY);
    return v === 'light' || v === 'dark' ? v : 'system';
  } catch {
    return 'system';
  }
}

export function applyThemePref(pref: ThemePref) {
  const root = document.documentElement;
  if (pref === 'system') root.removeAttribute('data-theme');
  else root.setAttribute('data-theme', pref);
}

export function useThemePref(): [ThemePref, (p: ThemePref) => void] {
  const [pref, setPref] = useState<ThemePref>(readThemePref);
  const update = useCallback((p: ThemePref) => {
    setPref(p);
    applyThemePref(p);
    try {
      if (p === 'system') localStorage.removeItem(KEY); else localStorage.setItem(KEY, p);
    } catch {
      // Storage unavailable: the choice still applies for this visit.
    }
  }, []);
  return [pref, update];
}

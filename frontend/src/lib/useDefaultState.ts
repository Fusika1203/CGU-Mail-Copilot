import { useState } from 'react';

/**
 * Local state that starts from a default and follows the default when it changes
 * (for example after Settings are saved), while still letting the user change it.
 * Uses React's "adjust state while rendering" pattern instead of an effect.
 * Only for primitive defaults: objects would compare by identity on every render.
 */
export function useDefaultState<T extends string | number | boolean>(defaultValue: T) {
  const [value, setValue] = useState<T>(defaultValue);
  const [prevDefault, setPrevDefault] = useState<T>(defaultValue);
  if (!Object.is(prevDefault, defaultValue)) {
    setPrevDefault(defaultValue);
    setValue(defaultValue);
  }
  return [value, setValue] as const;
}

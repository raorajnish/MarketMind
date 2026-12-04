import { createContext, useContext, useEffect, useLayoutEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { flushSync } from 'react-dom';
import { runThemeTransition } from './themeTransition';

export type Theme = 'light' | 'dark';

const STORAGE_KEY = 'mmai-theme';

const ThemeContext = createContext<{ theme: Theme; toggle: (button: HTMLElement) => void }>({
  theme: 'dark',
  toggle: () => {},
});

function initialTheme(): Theme {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored === 'light' || stored === 'dark') return stored;
  } catch {
    /* storage unavailable — fall through */
  }
  // Respect the OS preference on first visit.
  if (
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-color-scheme: light)').matches
  ) {
    return 'light';
  }
  return 'dark';
}

/**
 * Owns the app theme. Persists the choice in localStorage; the OS color
 * scheme is honored only on first visit (no stored choice).
 */
export function ThemeProvider({ children, forceLight = false }: { children: ReactNode; forceLight?: boolean }) {
  const [preference, setPreference] = useState<Theme>(initialTheme);
  const theme = forceLight ? 'light' : preference;

  useLayoutEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
  }, [theme]);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY, preference);
    } catch {
      /* storage unavailable — theme still applies for the session */
    }
  }, [preference]);

  const toggle = (button: HTMLElement) => {
    runThemeTransition(button, () => {
      flushSync(() => setPreference((current) => current === 'dark' ? 'light' : 'dark'));
    });
  };

  return (
    <ThemeContext.Provider value={{ theme, toggle }}>
      {children}
    </ThemeContext.Provider>
  );
}

export function useTheme() {
  return useContext(ThemeContext);
}

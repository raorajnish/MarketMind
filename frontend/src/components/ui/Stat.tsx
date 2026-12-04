import { useTheme } from '../../lib/theme';
import type { ReactNode } from 'react';
import { cx } from '../../lib/cx';
import type { Tone } from './tone';

interface StatProps {
  tone?: Tone;
  label: string;
  value: ReactNode;
  hint?: string;
  className?: string;
}

export function Stat({ tone: requestedTone, label, value, hint, className }: StatProps) {
  const { theme } = useTheme();
  const tone = requestedTone ?? theme;
  return (
    <div className={className}>
      <div
        className={cx(
          'text-[11px] font-semibold uppercase tracking-wider',
          tone === 'dark' ? 'text-zinc-400' : 'text-zinc-600',
        )}
      >
        {label}
      </div>
      <div
        className={cx(
          'mt-1 text-2xl font-semibold tabular-nums',
          tone === 'dark' ? 'text-zinc-50' : 'text-zinc-900',
        )}
      >
        {value}
      </div>
      {hint && (
        <div
          className={cx(
            'mt-0.5 text-xs',
            tone === 'dark' ? 'text-zinc-400' : 'text-zinc-600',
          )}
        >
          {hint}
        </div>
      )}
    </div>
  );
}

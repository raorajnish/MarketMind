import { useTheme } from '../../lib/theme';
import type { ReactNode } from 'react';
import { cx } from '../../lib/cx';
import type { Tone } from './tone';

interface EmptyStateProps {
  tone?: Tone;
  icon?: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({
  tone: requestedTone,
  icon,
  title,
  description,
  action,
  className,
}: EmptyStateProps) {
  const { theme } = useTheme();
  const tone = requestedTone ?? theme;
  return (
    <div
      className={cx(
        'flex flex-col items-center justify-center rounded-2xl border border-dashed px-6 py-12 text-center',
        tone === 'dark' ? 'border-zinc-800' : 'border-zinc-300',
        className,
      )}
    >
      {icon && (
        <div
          className={cx(
            'mb-4 flex h-12 w-12 items-center justify-center rounded-full',
            tone === 'dark'
              ? 'bg-zinc-800 text-zinc-400'
              : 'bg-zinc-100 text-zinc-500',
          )}
        >
          {icon}
        </div>
      )}
      <h3
        className={cx(
          'text-base font-semibold',
          tone === 'dark' ? 'text-zinc-100' : 'text-zinc-900',
        )}
      >
        {title}
      </h3>
      {description && (
        <p
          className={cx(
            'mt-1.5 max-w-sm text-sm',
            tone === 'dark' ? 'text-zinc-400' : 'text-zinc-500',
          )}
        >
          {description}
        </p>
      )}
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

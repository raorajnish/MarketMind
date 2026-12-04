import { useTheme } from '../../lib/theme';
import { cx } from '../../lib/cx';
import type { Tone } from './tone';

export interface TabOption<T extends string> {
  value: T;
  label: string;
}

interface TabsProps<T extends string> {
  tone?: Tone;
  options: TabOption<T>[];
  value: T;
  onChange: (value: T) => void;
  className?: string;
  ariaLabel?: string;
}

/** Segmented control — used for the Admin/Client role toggle and region tabs. */
export function Tabs<T extends string>({
  tone: requestedTone,
  options,
  value,
  onChange,
  className,
  ariaLabel,
}: TabsProps<T>) {
  const { theme } = useTheme();
  const tone = requestedTone ?? theme;
  return (
    <div
      role="tablist"
      aria-label={ariaLabel}
      className={cx(
        'inline-flex items-center gap-0.5 rounded-full border p-1',
        tone === 'dark'
          ? 'border-zinc-800 bg-zinc-900'
          : 'border-zinc-200 bg-zinc-100',
        className,
      )}
    >
      {options.map((opt) => {
        const active = opt.value === value;
        return (
          <button
            key={opt.value}
            role="tab"
            aria-selected={active}
            onClick={() => onChange(opt.value)}
            className={cx(
              'rounded-full px-3.5 py-1.5 text-xs font-medium transition-all',
              active
                ? tone === 'dark'
                  ? 'bg-zinc-100 text-zinc-900 shadow'
                  : 'bg-white text-zinc-900 shadow-sm'
                : tone === 'dark'
                  ? 'text-zinc-400 hover:text-zinc-200'
                  : 'text-zinc-500 hover:text-zinc-800',
            )}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}

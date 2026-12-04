import { useTheme } from '../../lib/theme';
import type { ReactNode } from 'react';
import { cx } from '../../lib/cx';
import type { Tone } from './tone';

export type BadgeVariant =
  | 'neutral'
  | 'success'
  | 'warning'
  | 'danger'
  | 'info'
  | 'accent';

const styles: Record<BadgeVariant, { dark: string; light: string }> = {
  neutral: {
    dark: 'border-zinc-700 bg-zinc-800/70 text-zinc-300',
    light: 'border-zinc-200 bg-zinc-100 text-zinc-700',
  },
  success: {
    dark: 'border-sage-400/25 bg-sage-400/[0.08] text-sage-300',
    light: 'border-emerald-200 bg-emerald-50 text-emerald-700',
  },
  warning: {
    dark: 'border-amber-400/20 bg-amber-400/[0.07] text-amber-200/90',
    light: 'border-amber-200 bg-amber-50 text-amber-700',
  },
  danger: {
    dark: 'border-rose-400/25 bg-rose-400/[0.08] text-rose-200/90',
    light: 'border-rose-200 bg-rose-50 text-rose-700',
  },
  info: {
    dark: 'border-slate-400/25 bg-slate-400/[0.08] text-slate-300',
    light: 'border-sky-200 bg-sky-50 text-sky-700',
  },
  accent: {
    dark: 'border-indigo-500/30 bg-indigo-500/10 text-indigo-300',
    light: 'border-indigo-200 bg-indigo-50 text-indigo-700',
  },
};

interface BadgeProps {
  variant?: BadgeVariant;
  tone?: Tone;
  pulse?: boolean;
  className?: string;
  children: ReactNode;
}

export function Badge({
  variant = 'neutral',
  tone: requestedTone,
  pulse = false,
  className,
  children,
}: BadgeProps) {
  const { theme } = useTheme();
  const tone = requestedTone ?? theme;
  const s = styles[variant];
  return (
    <span
      className={cx(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap',
        tone === 'dark' ? s.dark : s.light,
        className,
      )}
    >
      {pulse && (
        <span className="relative flex h-1.5 w-1.5">
          <span className="animate-ping-soft absolute inline-flex h-full w-full rounded-full bg-current" />
          <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-current" />
        </span>
      )}
      {children}
    </span>
  );
}

/** Map a backend run/asset status string to a badge variant. */
export function statusBadge(status: string): BadgeVariant {
  const s = status.toLowerCase();
  if (s.includes('fail') || s.includes('error')) return 'danger';
  if (
    s.includes('complet') ||
    s.includes('done') ||
    s.includes('approv') ||
    s.includes('ready')
  )
    return 'success';
  if (
    s.includes('run') ||
    s.includes('progress') ||
    s.includes('active') ||
    s.includes('generat') ||
    s.includes('revis')
  )
    return 'info';
  if (s.includes('escalat')) return 'warning';
  return 'neutral';
}

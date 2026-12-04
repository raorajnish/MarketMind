import { useTheme } from '../../lib/theme';
import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { cx } from '../../lib/cx';
import type { Tone } from './tone';

type ButtonVariant = 'primary' | 'secondary' | 'ghost';
type ButtonSize = 'sm' | 'md' | 'lg';

const variants: Record<ButtonVariant, { dark: string; light: string }> = {
  primary: {
    dark: 'bg-sage-400 text-zinc-950 hover:bg-sage-300 focus-visible:ring-sage-400/40',
    light:
      'bg-indigo-600 text-white hover:bg-indigo-500 focus-visible:ring-indigo-500/50',
  },
  secondary: {
    dark: 'border border-zinc-700 bg-zinc-900 text-zinc-200 hover:bg-zinc-800 focus-visible:ring-zinc-500/40',
    light:
      'border border-zinc-300 bg-white text-zinc-700 hover:bg-zinc-50 focus-visible:ring-zinc-400/40',
  },
  ghost: {
    dark: 'text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800/70',
    light: 'text-zinc-500 hover:text-zinc-900 hover:bg-zinc-100',
  },
};

const sizes: Record<ButtonSize, string> = {
  sm: 'px-3 py-1.5 text-xs',
  md: 'px-4 py-2 text-sm',
  lg: 'px-6 py-3 text-base',
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  tone?: Tone;
  loading?: boolean;
  children: ReactNode;
}

export function Button({
  variant = 'primary',
  size = 'md',
  tone: requestedTone,
  loading = false,
  className,
  children,
  disabled,
  ...rest
}: ButtonProps) {
  const { theme } = useTheme();
  const tone = requestedTone ?? theme;
  const v = variants[variant];
  return (
    <button
      className={cx(
        'inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2',
        tone === 'dark'
          ? 'focus-visible:ring-offset-zinc-950'
          : 'focus-visible:ring-offset-white',
        'disabled:pointer-events-none disabled:opacity-50',
        sizes[size],
        tone === 'dark' ? v.dark : v.light,
        className,
      )}
      disabled={disabled || loading}
      {...rest}
    >
      {loading && (
        <svg
          className="h-4 w-4 animate-spin"
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden
        >
          <circle
            className="opacity-25"
            cx="12"
            cy="12"
            r="10"
            stroke="currentColor"
            strokeWidth="4"
          />
          <path
            className="opacity-90"
            fill="currentColor"
            d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z"
          />
        </svg>
      )}
      {children}
    </button>
  );
}

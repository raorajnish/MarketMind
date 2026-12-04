import { useTheme } from '../../lib/theme';
import type { ReactNode } from 'react';
import { cx } from '../../lib/cx';
import type { Tone } from './tone';

interface CardProps {
  tone?: Tone;
  className?: string;
  children: ReactNode;
}

export function Card({ tone: requestedTone, className, children }: CardProps) {
  const { theme } = useTheme();
  const tone = requestedTone ?? theme;
  return (
    <div
      className={cx(
        'rounded-2xl border',
        tone === 'dark'
          ? [
              'border-white/[0.08] bg-black/60 backdrop-blur-xl backdrop-saturate-150',
              'shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_1px_2px_rgba(0,0,0,0.4),0_12px_32px_rgba(0,0,0,0.35)]',
              'transition-[transform,box-shadow] duration-200 ease-out',
              'hover:-translate-y-0.5 hover:shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_1px_2px_rgba(0,0,0,0.4),0_18px_44px_rgba(0,0,0,0.45)]',
            ].join(' ')
          : 'border-zinc-200 bg-white shadow-[0_1px_2px_rgba(16,24,40,0.05)]',
        className,
      )}
    >
      {children}
    </div>
  );
}

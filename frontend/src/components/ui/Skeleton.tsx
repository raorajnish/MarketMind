import { useTheme } from '../../lib/theme';
import { cx } from '../../lib/cx';
import type { Tone } from './tone';

interface SkeletonProps {
  tone?: Tone;
  className?: string;
}

/** Pulsing placeholder block. Give it explicit h-/w- via className. */
export function Skeleton({ tone: requestedTone, className }: SkeletonProps) {
  const { theme } = useTheme();
  const tone = requestedTone ?? theme;
  return (
    <div
      aria-hidden
      className={cx(
        'animate-pulse rounded-lg',
        tone === 'dark' ? 'bg-zinc-800' : 'bg-zinc-200',
        className,
      )}
    />
  );
}

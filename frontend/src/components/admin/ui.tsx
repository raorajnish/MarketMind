import type { ReactNode } from 'react';
import { Card } from '../ui/Card';
import { Badge } from '../ui/Badge';

/** Consistent panel shell: dark card, uppercase section title, optional right-side controls. */
export function Panel({
  title,
  right,
  children,
  className = '',
  bodyClassName = '',
}: {
  title: string;
  right?: ReactNode;
  children: ReactNode;
  className?: string;
  bodyClassName?: string;
}) {
  return (
    <Card className={className}>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-200 dark:border-white/10 px-4 py-2.5">
        <h3 className="text-[11px] font-semibold uppercase tracking-[0.08em] text-zinc-700 dark:text-zinc-300">
          {title}
        </h3>
        {right}
      </div>
      <div className={`p-4 ${bodyClassName}`}>{children}</div>
    </Card>
  );
}

export function ModeBadge({ mode }: { mode: 'live' | 'demo' | string }) {
  if (mode === '—') {
    return <Badge variant="neutral">mode —</Badge>;
  }
  const live = mode === 'live';
  return <Badge variant={live ? 'success' : 'warning'}>{live ? '● live' : '● demo'}</Badge>;
}

export function EmptyNote({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-zinc-200 dark:border-white/10 px-4 py-10 text-center">
      <p className="text-sm font-medium text-zinc-700 dark:text-zinc-300">{title}</p>
      {hint && <p className="mt-1 max-w-sm text-xs leading-relaxed text-zinc-600 dark:text-zinc-500">{hint}</p>}
    </div>
  );
}

export function KeyValue({ k, v }: { k: string; v: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 py-1 text-xs">
      <span className="shrink-0 uppercase tracking-wider text-zinc-600 dark:text-zinc-500">{k}</span>
      <span className="text-right text-zinc-800 dark:text-zinc-200">{v}</span>
    </div>
  );
}

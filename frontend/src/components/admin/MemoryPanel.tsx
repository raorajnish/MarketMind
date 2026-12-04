import { useState } from 'react';
import type { CampaignSnapshot } from '../../api/types';
import { cx } from '../../lib/cx';
import { Panel, EmptyNote } from './ui';

interface MemoryData {
  brand_docs?: {
    title?: string;
    excerpt?: string;
    updated_at?: string;
    [k: string]: unknown;
  }[];
  critique_history?: {
    asset_id?: string;
    verdict?: string;
    feedback?: string;
    ts?: string;
    [k: string]: unknown;
  }[];
}

/** The snapshot contract doesn't guarantee a memory field yet — read it defensively. */
function readMemory(snapshot: CampaignSnapshot): MemoryData | null {
  const m = (snapshot as CampaignSnapshot & { memory?: MemoryData }).memory;
  if (!m || typeof m !== 'object') return null;
  if (!m.brand_docs?.length && !m.critique_history?.length) return null;
  return m;
}

function verdictPillClass(verdict?: string): string {
  if (verdict === 'approve') {
    return 'border-emerald-500/30 bg-emerald-500/10 text-emerald-800 dark:text-emerald-300';
  }
  if (verdict === 'revise') {
    return 'border-amber-500/30 bg-amber-500/10 text-amber-800 dark:text-amber-300';
  }
  return 'border-rose-500/30 bg-rose-500/10 text-rose-800 dark:text-rose-300';
}

export default function MemoryPanel({ snapshot }: { snapshot: CampaignSnapshot }) {
  const mem = readMemory(snapshot);
  const [filter, setFilter] = useState<'all' | 'revise' | 'approve' | 'escalate'>('all');
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const toggle = (key: string) =>
    setExpanded((prev) => ({ ...prev, [key]: !prev[key] }));

  const critiques = (mem?.critique_history ?? []).filter(
    (c) => filter === 'all' || c.verdict === filter,
  );

  return (
    <Panel
      title="Vector memory"
      right={
        <span className="font-mono text-[11px] text-zinc-600 dark:text-zinc-500">
          {mem
            ? `${mem.brand_docs?.length ?? 0} docs · ${mem.critique_history?.length ?? 0} critiques`
            : 'not attached'}
        </span>
      }
    >
      {!mem ? (
        <EmptyNote
          title="Memory space is empty for this run"
          hint="Once wired, this panel shows the vector memory the critic consults: stored brand-voice documents (so tone stays consistent across campaigns) and critique history (so past rejections inform future scores). Embeddings live in the backend vector store; this view lists entries with their retrieval scores."
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(260px,0.65fr)_minmax(0,1.35fr)]">
          <section className="min-w-0">
            <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-zinc-600 dark:text-zinc-400">
              Brand documents
            </h4>
            <div className="space-y-2">
              {(mem.brand_docs ?? []).map((d, i) => {
                const key = `doc-${i}`;
                const isOpen = !!expanded[key];
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => toggle(key)}
                    className="w-full rounded-xl border border-zinc-200 bg-zinc-50 p-3 text-left transition-colors hover:border-zinc-300 dark:border-white/10 dark:bg-white/[0.03] dark:hover:border-white/20"
                  >
                    <p className="text-xs font-semibold text-zinc-800 dark:text-zinc-100">
                      {d.title ?? `brand-doc-${i + 1}`}
                    </p>
                    {d.excerpt && (
                      <p
                        className={cx(
                          'mt-1.5 text-[11px] leading-relaxed text-zinc-600 dark:text-zinc-400',
                          !isOpen && 'line-clamp-4',
                        )}
                      >
                        {String(d.excerpt)}
                      </p>
                    )}
                    {d.updated_at && (
                      <p className="mt-1.5 font-mono text-[10px] text-zinc-500">
                        {String(d.updated_at)}
                      </p>
                    )}
                  </button>
                );
              })}
            </div>
          </section>

          <section className="min-w-0">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-[11px] font-semibold uppercase tracking-wider text-zinc-600 dark:text-zinc-400">
                Critique history
              </h4>
              <div className="flex flex-wrap gap-1" role="group" aria-label="Filter critiques">
                {(['all', 'revise', 'approve', 'escalate'] as const).map((v) => (
                  <button
                    key={v}
                    type="button"
                    onClick={() => setFilter(v)}
                    className={cx(
                      'rounded-full border px-2 py-0.5 text-[10px] font-medium capitalize transition-colors',
                      filter === v
                        ? 'border-emerald-500/40 bg-emerald-500/15 text-emerald-800 dark:text-emerald-300'
                        : 'border-zinc-200 text-zinc-600 hover:bg-zinc-100 dark:border-white/10 dark:text-zinc-400 dark:hover:bg-white/[0.05]',
                    )}
                  >
                    {v}
                  </button>
                ))}
              </div>
            </div>
            {critiques.length === 0 ? (
              <p className="rounded-xl border border-dashed border-zinc-200 p-4 text-xs text-zinc-500 dark:border-white/10 dark:text-zinc-400">
                No critiques matching "{filter}".
              </p>
            ) : (
              <div className="grid max-h-[340px] grid-cols-1 gap-2.5 overflow-y-auto pr-1 sm:grid-cols-2 [scrollbar-gutter:stable]">
                {critiques.map((c, i) => {
                  const key = `crit-${i}-${c.asset_id ?? ''}`;
                  const isOpen = !!expanded[key];
                  return (
                    <button
                      key={key}
                      type="button"
                      onClick={() => toggle(key)}
                      className="flex flex-col rounded-xl border border-zinc-200 bg-zinc-50 p-3 text-left transition-colors hover:border-zinc-300 dark:border-white/10 dark:bg-white/[0.03] dark:hover:border-white/20"
                    >
                      <div className="flex w-full items-center justify-between gap-2">
                        <span className="truncate font-mono text-[11px] font-medium text-zinc-800 dark:text-zinc-200">
                          {c.asset_id ?? `critique-${i + 1}`}
                        </span>
                        {c.verdict && (
                          <span
                            className={cx(
                              'shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold capitalize',
                              verdictPillClass(c.verdict),
                            )}
                          >
                            {c.verdict}
                          </span>
                        )}
                      </div>
                      {c.feedback && (
                        <p
                          className={cx(
                            'mt-1.5 text-[11px] leading-relaxed text-zinc-600 dark:text-zinc-400',
                            !isOpen && 'line-clamp-3',
                          )}
                        >
                          {String(c.feedback)}
                        </p>
                      )}
                    </button>
                  );
                })}
              </div>
            )}
          </section>
        </div>
      )}
    </Panel>
  );
}

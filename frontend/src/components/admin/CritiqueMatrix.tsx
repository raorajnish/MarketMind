import { assetTitle } from '../assets';
import { useMemo } from 'react';
import { Badge } from '../ui/Badge';
import type { Asset, Critique } from '../../api/types';
import RadarChart from './RadarChart';
import { Panel, EmptyNote } from './ui';

const RUBRIC: { key: string; label: string }[] = [
  { key: 'tone_compliance', label: 'Tone' },
  { key: 'claim_accuracy', label: 'Claims' },
  { key: 'cta_presence', label: 'CTA' },
  { key: 'platform_fit', label: 'Platform' },
  { key: 'voice_alignment', label: 'Voice' },
];

function scoreClass(s: number | undefined): string {
  if (s == null) return 'text-zinc-500 dark:text-zinc-500';
  if (s >= 75) return 'bg-emerald-500/15 text-emerald-800 dark:text-emerald-300';
  if (s >= 60) return 'bg-amber-500/15 text-amber-800 dark:text-amber-300';
  return 'bg-rose-500/15 text-rose-800 dark:text-rose-300';
}

function VerdictBadge({ v }: { v: Critique['verdict'] }) {
  const variant = v === 'approve' ? 'success' : v === 'revise' ? 'warning' : 'danger';
  return <Badge variant={variant}>{v === 'approve' ? 'Approved' : v === 'revise' ? 'Needs revision' : 'Needs review'}</Badge>;
}

export default function CritiqueMatrix({
  critiques,
  assets,
  onApprove,
}: {
  critiques: Critique[];
  assets: Asset[];
  onApprove?: (assetId: string) => void;
}) {
  const rows = useMemo(() => {
    const latest = new Map<string, Critique>();
    const history = new Map<string, Critique[]>();
    for (const c of critiques) {
      const cur = latest.get(c.asset_id);
      if (!cur || c.version > cur.version) latest.set(c.asset_id, c);
      const h = history.get(c.asset_id) ?? [];
      h.push(c);
      history.set(c.asset_id, h);
    }
    const assetMeta = new Map<string, Asset>();
    for (const a of assets) {
      const cur = assetMeta.get(a.id);
      if (!cur || a.version > cur.version) assetMeta.set(a.id, a);
    }
    return [...latest.values()].map((c) => ({
      critique: c,
      asset: assetMeta.get(c.asset_id),
      history: (history.get(c.asset_id) ?? [])
        .slice()
        .sort((a, b) => a.version - b.version)
        .map((h) => ({ version: h.version, scores: h.scores ?? {} })),
    }));
  }, [critiques, assets]);

  return (
    <Panel
      title="Critique matrix"
      right={
        <span className="font-mono text-[11px] text-zinc-600 dark:text-zinc-500">
          {rows.length} assets scored
        </span>
      }
      bodyClassName="p-0"
    >
      {rows.length === 0 ? (
        <div className="p-4">
          <EmptyNote
            title="No critiques yet"
            hint="The critic scores every asset on five rubric dimensions as soon as content generation finishes. Thresholds: ≥75 approve · 60–74 revise · <60 escalate."
          />
        </div>
      ) : (
        <ul className="divide-y divide-zinc-200 dark:divide-zinc-800">
          {rows.map(({ critique, asset, history }) => (
            <li key={critique.asset_id} className="min-w-0 bg-white px-3 py-2.5 dark:bg-zinc-950 sm:px-4">
              <div className="flex flex-col gap-2 md:flex-row md:items-center md:justify-between md:gap-4">
                <div className="flex min-w-0 flex-1 items-center justify-between gap-2">
                  <div className="flex min-w-0 items-baseline gap-2">
                    <h3 className="truncate text-xs font-semibold sm:text-sm">
                      {asset ? assetTitle(asset) : critique.asset_id.replace(/_/g, ' ')}
                    </h3>
                    <span className="shrink-0 font-mono text-[11px] text-zinc-500 dark:text-zinc-400">
                      v{critique.version}{asset?.region ? ' · ' + asset.region : ''}
                    </span>
                  </div>
                  <span className="flex shrink-0 items-center gap-1.5">
                    <VerdictBadge v={critique.verdict} />
                    {onApprove && asset?.status !== 'approved' && (
                      <button
                        type="button"
                        onClick={() => onApprove(critique.asset_id)}
                        className="rounded-md border border-emerald-500/35 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-semibold text-emerald-700 transition-colors hover:bg-emerald-500/20 dark:text-emerald-300"
                      >
                        Approve
                      </button>
                    )}
                  </span>
                </div>
                <dl className="grid grid-cols-5 gap-1 text-center md:w-[300px] md:shrink-0 lg:w-[360px] lg:gap-2">
                  {RUBRIC.map(({ key, label }) => {
                    const score = critique.scores?.[key];
                    return (
                      <div key={key} className="min-w-0">
                        <dt className="truncate text-[10px] font-medium text-zinc-500 dark:text-zinc-400">{label}</dt>
                        <dd className={'mt-0.5 rounded px-1 py-0.5 text-[11px] font-semibold tabular-nums ' + scoreClass(score)}>
                          {score == null ? '—' : Math.round(score)}
                        </dd>
                      </div>
                    );
                  })}
                </dl>
              </div>
              <details className="mt-1.5 text-xs">
                <summary className="cursor-pointer select-none text-[11px] font-medium text-zinc-500 hover:text-zinc-900 dark:text-zinc-400 dark:hover:text-zinc-100">
                  Scoring details
                </summary>
                <div className="mt-2 flex flex-wrap items-center gap-3 border-t border-zinc-200 pt-2 dark:border-zinc-800">
                  <RadarChart series={history} />
                  {critique.feedback && <p className="min-w-0 flex-1 whitespace-pre-wrap break-words leading-relaxed text-zinc-600 dark:text-zinc-300">{critique.feedback}</p>}
                </div>
              </details>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

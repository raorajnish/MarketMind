import { useEffect, useMemo, useState } from 'react';
import type { Asset } from '../../api/types';
import { diffLines, contentToString } from './diffUtil';
import type { DiffOp } from './diffUtil';
import { assetTitle } from '../assets';

function DiffColumn({
  title,
  ops,
  tone,
}: {
  title: string;
  ops: DiffOp[];
  tone: 'del' | 'add';
}) {
  return (
    <div className="min-w-0 flex-1">
      <div className="mb-1 font-mono text-[11px] text-zinc-600 dark:text-zinc-500">{title}</div>
      <div className="max-h-64 overflow-auto rounded-lg border border-zinc-200 bg-zinc-50 dark:border-white/10 dark:bg-zinc-950" tabIndex={0} aria-label={title}>
        {ops.map((op, i) => (
          <div
            key={i}
            className={`grid grid-cols-[2.25rem_1fr] gap-2 px-1 py-px font-mono text-[11px] leading-relaxed ${
              op.type === 'eq'
                ? 'text-zinc-600 dark:text-zinc-500'
                : tone === 'del'
                  ? 'bg-rose-500/15 text-rose-900 dark:text-rose-200'
                  : 'bg-sage-400/15 text-emerald-900 dark:text-sage-200'
            }`}
          >
            <span className="select-none text-right text-zinc-700">{i + 1}</span>
            <span className="whitespace-pre-wrap break-words">
              {op.text === '' ? ' ' : op.text}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default function DiffView({
  assets,
}: {
  assets: Asset[];
}) {
  const [selectedAssetId, setSelectedAssetId] = useState('');
  const groups = useMemo(() => {
    const m = new Map<string, Map<number, Asset>>();
    for (const a of assets) {
      const versions = m.get(a.id) ?? new Map<number, Asset>();
      versions.set(a.version, a);
      m.set(a.id, versions);
    }
    const multi: { id: string; versions: Asset[] }[] = [];
    for (const [id, versions] of m) {
      if (versions.size > 1) {
        multi.push({ id, versions: [...versions.values()].sort((x, y) => x.version - y.version) });
      }
    }
    return multi;
  }, [assets]);

  const activeId = selectedAssetId && groups.some((g) => g.id === selectedAssetId)
    ? selectedAssetId
    : (groups[0]?.id ?? null);
  const group = groups.find((g) => g.id === activeId) ?? null;
  const versions = group?.versions ?? [];

  const [beforeV, setBeforeV] = useState<number | null>(null);
  const [afterV, setAfterV] = useState<number | null>(null);

  // Reset the version pickers when switching assets — stale versions may not exist.
  useEffect(() => {
    setBeforeV(null);
    setAfterV(null);
  }, [activeId]);
  const before = versions.find((v) => v.version === (beforeV ?? versions[versions.length - 2]?.version)) ?? null;
  const after = versions.find((v) => v.version === (afterV ?? versions[versions.length - 1]?.version)) ?? null;

  const diff = useMemo(() => {
    if (!before || !after) return null;
    return diffLines(contentToString(before.content), contentToString(after.content));
  }, [before, after]);

  const changed =
    diff == null
      ? 0
      : diff.beforeOps.filter((o) => o.type !== 'eq').length +
        diff.afterOps.filter((o) => o.type !== 'eq').length;

  if (!diff || !before || !after) return null;

  return (
    <details className="rounded-xl border border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-950">
      <summary className="cursor-pointer px-4 py-2.5 text-sm font-semibold">
        Compare asset revisions <span className="ml-1 text-xs font-normal text-zinc-500 dark:text-zinc-400">({groups.length})</span>
      </summary>
      <div className="space-y-2 border-t border-zinc-200 px-3 pb-3 pt-2 dark:border-zinc-800 sm:px-4">
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={activeId ?? ''}
            onChange={(e) => setSelectedAssetId(e.target.value)}
            className="max-w-full rounded-md border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-2 py-1 font-mono text-[11px] text-zinc-700 dark:text-zinc-300 outline-none focus:border-slate-400/50"
            aria-label="Select asset"
          >
            {groups.map((g) => (
              <option key={g.id} value={g.id}>
                {assetTitle(g.versions[g.versions.length - 1])} ({g.versions.length} versions)
              </option>
            ))}
          </select>
          <select
            value={before?.version ?? ''}
            onChange={(e) => setBeforeV(Number(e.target.value))}
            className="rounded-md border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-2 py-1 font-mono text-[11px] text-zinc-700 dark:text-zinc-300 outline-none"
            aria-label="Before version"
          >
            {versions.map((v) => (
              <option key={v.version} value={v.version}>
                v{v.version}
              </option>
            ))}
          </select>
          <span className="text-zinc-600">→</span>
          <select
            value={after?.version ?? ''}
            onChange={(e) => setAfterV(Number(e.target.value))}
            className="rounded-md border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-2 py-1 font-mono text-[11px] text-zinc-700 dark:text-zinc-300 outline-none"
            aria-label="After version"
          >
            {versions.map((v) => (
              <option key={v.version} value={v.version}>
                v{v.version}
              </option>
            ))}
          </select>
        </div>
        <p className="font-mono text-[11px] text-zinc-600 dark:text-zinc-400">
          {changed} changed lines · red = removed in v{before.version} · green = added in v{after.version}
        </p>
        <div className="flex flex-col gap-3 lg:flex-row">
          <DiffColumn title={`before · v${before.version}`} ops={diff.beforeOps} tone="del" />
          <DiffColumn title={`after · v${after.version}`} ops={diff.afterOps} tone="add" />
        </div>
      </div>
    </details>
  );
}

import PublishingCalendar from '../components/PublishingCalendar';
import { memo, useCallback, useMemo, useState } from 'react';
import { api, apiBase } from '../api/client';
import { Link, Navigate, useParams } from 'react-router-dom';
import { BarList } from '@tremor/react';
import { useCampaignEvents, useCampaignSnapshot } from '../hooks/useCampaign';
import type {
  Asset,
  CampaignSnapshot,
  Critique,
  KeywordNetwork,
  RunEvent,
  TimingRow,
} from '../api/types';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Skeleton,
  Stat,
  Tabs,
  statusBadge,
} from '../components/ui';
import {
  AssetGalleryCard,
  AssetModal,
  Section,
  ToneCard,
  assetTitle,
  isBlog,
  isImage,
  isSocial,
  isSummary,
  isTone,
  isVideo,
  isWhatsApp,
  socialCreative,
  textOf,
} from '../components/assets';
import {
  ArrowRightIcon,
  CalendarIcon,
  ChartIcon,
  InboxIcon,
  MegaphoneIcon,
  CheckIcon,
} from '../components/ui/icons';
import { nodeLabel } from '../components/admin/nodes';
import { ShareButton } from '../components/ShareButton';

/* ---------- main page ---------- */

const REGION_LABELS: Record<string, string> = {
  IN: 'India',
  US: 'United States',
  UK: 'United Kingdom',
  EU: 'Europe',
  MEA: 'Middle East & Africa',
  APAC: 'APAC',
};

type Region = string;

/** Stable dedupe key for assets arriving from snapshot or live events. */
const liveAssetKey = (a: Pick<Asset, 'id' | 'version' | 'region'>) =>
  `${a.id}|${a.version ?? 1}|${a.region ?? ''}`;

export default function Client() {
  const { id } = useParams();
  return id ? <CampaignResults key={id} runId={id} /> : <Navigate to="/" replace />;
}

const GalleryCard = memo(AssetGalleryCard);

function CampaignResults({ runId }: { runId: string }) {
  const [region, setRegion] = useState<Region>('IN');
  const [openAsset, setOpenAsset] = useState<Asset | null>(null);
  const { data, loading, error, refetch } = useCampaignSnapshot(runId);

  /* ----- live subscription: assets, critiques and engine outputs stream in ----- */
  const [liveAssets, setLiveAssets] = useState<Asset[]>([]);
  const [liveCritiques, setLiveCritiques] = useState<Critique[]>([]);
  const [liveNetwork, setLiveNetwork] = useState<KeywordNetwork | undefined>();
  const [liveGrid, setLiveGrid] = useState<TimingRow[] | undefined>();
  const [liveStatus, setLiveStatus] = useState<string | null>(null);
  const [doneNodes, setDoneNodes] = useState<string[]>([]);
  const [activeNodes, setActiveNodes] = useState<string[]>([]);

  const onEvent = useCallback(
    (e: RunEvent) => {
      const d = (e.data ?? {}) as Record<string, any>;
      switch (e.type) {
        case 'artifact_written': {
          if (d.kind !== 'asset') break;
          const full = (d.asset ?? {}) as Record<string, any>;
          const asset: Asset = {
            id: String(d.id ?? full.id ?? 'unknown'),
            type: String(full.type ?? 'text'),
            version: Number(full.version ?? 1),
            content: full.content ?? null,
            status: String(full.status ?? 'draft'),
            region: full.region as string | undefined,
            source_asset_id: full.source_asset_id as string | undefined,
          };
          const key = liveAssetKey(asset);
          if (asset.content == null) break;
          setLiveAssets((prev) => {
            const index = prev.findIndex((item) => liveAssetKey(item) === key);
            if (index === -1) return [...prev, asset];
            const next = [...prev];
            next[index] = asset;
            return next;
          });
          break;
        }
        case 'critique_scored': {
          const c: Critique = {
            asset_id: String(d.asset_id ?? 'unknown'),
            version: Number(d.version ?? 1),
            scores: (d.scores ?? {}) as Record<string, number>,
            verdict: (d.verdict ?? 'approve') as Critique['verdict'],
            feedback: String(d.feedback ?? ''),
          };
          setLiveCritiques((prev) => [
            ...prev.filter(
              (p) => !(p.asset_id === c.asset_id && p.version === c.version),
            ),
            c,
          ]);
          break;
        }
        case 'deterministic_computed': {
          const node = String(d.node ?? e.node ?? '');
          if (node === 'keyword_graph_engine' && d.output) {
            setLiveNetwork(d.output as KeywordNetwork);
          } else if (node === 'timing_optimizer' && Array.isArray(d.output)) {
            setLiveGrid(d.output as TimingRow[]);
          }
          break;
        }
        case 'run_started':
          setLiveStatus('running');
          break;
        case 'node_started':
          if (e.node) {
            const node = e.node;
            setActiveNodes((prev) => prev.includes(node) ? prev : [...prev, node]);
          }
          break;
        case 'node_completed':
        case 'node_failed':
          if (e.node) {
            const node = e.node;
            setDoneNodes((prev) => prev.includes(node) ? prev : [...prev, node]);
            setActiveNodes((prev) => prev.filter((item) => item !== node));
          }
          break;
        case 'run_completed':
        case 'run_failed':
          setLiveStatus(e.type === 'run_completed' ? 'completed' : 'failed');
          setActiveNodes([]);
          refetch();
          break;
      }
    },
    [refetch],
  );

  const { connected } = useCampaignEvents(runId, onEvent);

  /* ----- merged live view: snapshot first, live events fill the gaps ----- */
  const status = liveStatus ?? data?.status ?? 'unknown';
  const isRunning = status === 'running';
  const isPending = isRunning || status === 'queued';
  const regionName = REGION_LABELS[region] ?? region;
  const regionOptions = useMemo(() => {
    const codes = new Set<string>(
      Array.isArray(data?.brief?.regions) && data.brief.regions.length > 0
        ? data.brief.regions
        : ['IN', 'US'],
    );
    for (const a of data?.assets ?? []) {
      if (a.region) codes.add(a.region);
    }
    return [...codes].map((code) => ({ value: code, label: REGION_LABELS[code] ?? code }));
  }, [data?.brief?.regions, data?.assets]);

  const approveAsset = useCallback(
    async (assetId: string) => {
      await api.updateAssetStatus(runId, assetId, 'approved');
      setOpenAsset((prev) => (prev && prev.id === assetId ? { ...prev, status: 'approved' } : prev));
      void refetch();
    },
    [runId, refetch],
  );
  const dismissAsset = useCallback(() => setOpenAsset(null), []);
  const streamLabel = isRunning
    ? connected ? 'Receiving updates' : 'Reconnecting…'
    : status === 'queued' ? 'Waiting for agents' : null;

  const assets = useMemo(() => {
    // The backend keeps one entry per asset id (latest version wins); mirror
    // that here, preferring whichever copy actually carries content. This
    // collapses content-less stubs from replayed events into the real asset.
    const richness = (a: Asset) => (a.content != null ? 100 : 0) + (a.version ?? 1);
    const byId = new Map<string, Asset>();
    for (const a of [...(data?.assets ?? []), ...liveAssets]) {
      const cur = byId.get(a.id);
      if (!cur || richness(a) > richness(cur)) byId.set(a.id, a);
    }
    return [...byId.values()];
  }, [data, liveAssets]);

  const critiques = useMemo(() => {
    const map = new Map<string, Critique>();
    for (const c of data?.critiques ?? [])
      map.set(`${c.asset_id}|${c.version}`, c);
    for (const c of liveCritiques)
      map.set(`${c.asset_id}|${c.version}`, c);
    return [...map.values()];
  }, [data, liveCritiques]);

  const keywordNetwork = isPending ? liveNetwork ?? data?.keyword_network : data?.keyword_network ?? liveNetwork;
  const timingGrid = useMemo(() => {
    const snapshotGrid = data?.timing_grid;
    return (isPending ? liveGrid ?? snapshotGrid : snapshotGrid ?? liveGrid) ?? [];
  }, [data?.timing_grid, isPending, liveGrid]);

  const galleryAssets = useMemo(() => {
    const base = assets.filter(
      (a) =>
        (isImage(a) || isVideo(a) || isSocial(a) || isWhatsApp(a) || isBlog(a)) &&
        (!a.region || a.region === region),
    );
    const attachedImageIds = new Set(
      base
        .map((a) => socialCreative(a, assets)?.id)
        .filter((id): id is string => Boolean(id)),
    );
    return base.filter((a) => !(isImage(a) && attachedImageIds.has(a.id)));
  }, [assets, region]);

  const topKeywords = useMemo(() => {
    const pr = keywordNetwork?.pagerank ?? {};
    return Object.entries(pr)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 10)
      .map(([name, value]) => ({
        name,
        value: Math.round(value * 1000) / 10,
      }));
  }, [keywordNetwork]);

  const summary = data?.package?.summary || textOf(assets.find(isSummary)?.content);
  const tone = assets.find((asset) => isTone(asset) && (!asset.region || asset.region === region));

  const exportBundle = useCallback(
    (format: 'md' | 'json') => {
      if (!data) return;
      const slug = (data.brief.product_name || 'campaign')
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-|-$/g, '') || 'campaign';
      let content = '';
      let mime = 'application/json;charset=utf-8';
      if (format === 'json') {
        content = JSON.stringify({ ...data, assets, critiques }, null, 2);
      } else {
        mime = 'text/markdown;charset=utf-8';
        const lines: string[] = [
          `# ${data.brief.product_name || 'Campaign Report'}`,
          '',
          data.brief.description || '',
          '',
          `## Assets (${assets.length})`,
        ];
        for (const a of assets) {
          lines.push('', `### ${assetTitle(a)} (${a.type}${a.region ? ` · ${a.region}` : ''} · ${a.status || 'draft'})`);
          const txt = textOf(a.content);
          if (txt) lines.push('', txt);
          else lines.push('', '```json', JSON.stringify(a.content, null, 2), '```');
        }
        if (topKeywords.length > 0) {
          lines.push('', '## Top Keywords', ...topKeywords.map((k) => `- ${k.name}: ${k.value}`));
        }
        if (summary) {
          lines.push('', '## Campaign Summary', '', summary);
        }
        content = lines.join('\n');
      }
      const url = URL.createObjectURL(new Blob([content], { type: mime }));
      const a = document.createElement('a');
      a.href = url;
      a.download = `marketmind-${slug}.${format}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1500);
    },
    [data, assets, critiques, topKeywords, summary],
  );

  return (
    <main className="flex-1 bg-zinc-50 dark:bg-zinc-950">
      <div className="mx-auto max-w-7xl px-4 pb-20 pt-5 sm:px-6 sm:pt-8">
        {loading ? (
          <div className="pt-10">
            <Skeleton className="h-10 w-2/3" />
            <Skeleton className="mt-4 h-5 w-1/2" />
            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Skeleton className="h-24" />
              <Skeleton className="h-24" />
              <Skeleton className="h-24" />
              <Skeleton className="h-24" />
            </div>
            <Skeleton className="mt-8 h-64" />
          </div>
        ) : !data ? (
          <div className="pt-10">
            <EmptyState
             
              icon={<InboxIcon className="h-6 w-6" />}
              title="Could not load this campaign"
              description={error ?? 'The backend did not return a snapshot.'}
              action={
                <Button variant="secondary" onClick={refetch}>
                  Retry
                </Button>
              }
            />
          </div>
        ) : (
          <>
            <header className="rounded-3xl border border-emerald-950/10 dark:border-emerald-400/20 bg-emerald-50/70 dark:bg-emerald-950/45 px-5 py-6 sm:p-8">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={statusBadge(status)}>
                    {status}
                  </Badge>
                  {streamLabel && (
                    <span className="inline-flex items-center gap-2 text-xs font-medium text-emerald-950/75 dark:text-emerald-300">
                      <span className={connected ? 'h-2 w-2 rounded-full bg-emerald-600' : 'h-2 w-2 rounded-full bg-amber-500'} />
                      {streamLabel}
                    </span>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-2 sm:gap-3">
                  <a
                    href={`${apiBase}/api/campaigns/${encodeURIComponent(runId)}/export.pdf`}
                    download
                    className="inline-flex h-8 items-center rounded-lg border border-zinc-200 bg-white px-3 text-xs font-medium text-zinc-800 transition-colors hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100 dark:hover:bg-zinc-800"
                  >
                    Export PDF
                  </a>
                  <Button variant="secondary" size="sm" onClick={() => exportBundle('md')}>
                    Export MD
                  </Button>
                  <Button variant="secondary" size="sm" onClick={() => exportBundle('json')}>
                    Export JSON
                  </Button>
                  <ShareButton runId={runId} />
                  <Link
                    to={`/run/${runId}/admin`}
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-emerald-950 dark:text-emerald-200 hover:underline"
                  >
                    Admin console <ArrowRightIcon className="h-3.5 w-3.5" />
                  </Link>
                </div>
              </div>
              <h1 className="mt-5 max-w-3xl text-3xl font-semibold tracking-tight text-zinc-950 dark:text-zinc-50 sm:text-4xl">
                {data.brief.product_name || 'Untitled campaign'}
              </h1>
              <p className="mt-2 max-w-2xl text-sm leading-relaxed text-zinc-700 dark:text-zinc-300 sm:text-base">
                {data.brief.description}
              </p>
              <div className="mt-4 flex flex-wrap gap-x-6 gap-y-2 text-sm text-zinc-600 dark:text-zinc-400">
                {data.brief.target_audience && <span><strong className="font-medium text-zinc-900 dark:text-zinc-100">Audience</strong> · {data.brief.target_audience}</span>}
                {data.brief.launch_window && (
                  <span>
                    <strong className="font-medium text-zinc-900 dark:text-zinc-100">Launch</strong> ·{' '}
                    {new Date(data.brief.launch_window).toLocaleDateString(undefined, {
                      year: 'numeric', month: 'long', day: 'numeric', timeZone: 'UTC',
                    })}
                  </span>
                )}
              </div>
              <div className="mt-4 grid gap-2 border-t border-emerald-950/10 pt-3 text-sm text-zinc-700 dark:border-emerald-400/20 dark:text-zinc-300 sm:grid-cols-[minmax(0,1fr)_auto]">
                <p role="status" className="min-w-0 truncate">
                  {status === 'failed' ? 'Campaign stopped. Any outputs produced so far are available below.'
                    : isPending ? (activeNodes.length ? activeNodes.map(nodeLabel).join(', ') : 'Waiting for the next update')
                    : status === 'completed' ? 'Campaign complete' : 'Campaign status unavailable'}
                </p>
                {isPending && <p className="text-xs tabular-nums text-zinc-600 dark:text-zinc-400">
                  {doneNodes.length} agent steps finished
                </p>}
              </div>
            </header>

            {error && (
              <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 dark:border-amber-400/30 bg-amber-50 dark:bg-amber-950/50 px-4 py-2 text-sm text-amber-950 dark:text-amber-200" role="alert">
                <span>Could not get the latest snapshot. Showing the available results.</span>
                <Button variant="secondary" size="sm" onClick={refetch}>Retry</Button>
              </div>
            )}

            <div className="mt-5 grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-zinc-200 dark:border-zinc-800 bg-zinc-200 dark:bg-zinc-800 sm:grid-cols-4">
              <Stat className="min-w-0 bg-white dark:bg-zinc-900 p-4" label="Assets" value={assets.length} />
              <Stat className="min-w-0 bg-white dark:bg-zinc-900 p-4" label="Markets" value={regionOptions.length} />
              <Stat className="min-w-0 bg-white dark:bg-zinc-900 p-4" label="Scheduled posts" value={timingGrid.length} />
              <Stat className="min-w-0 bg-white dark:bg-zinc-900 p-4" label="Top keyword" value={<span className="block truncate" title={topKeywords[0]?.name}>{topKeywords[0]?.name ?? '—'}</span>} />
            </div>

            <div className="mt-7 flex flex-wrap items-center justify-between gap-3">
              <span className="text-sm font-semibold text-zinc-700 dark:text-zinc-300">Market</span>
              <Tabs<Region>
                ariaLabel="Market"
                value={region}
                onChange={setRegion}
                options={regionOptions}
              />
            </div>
            <Section
              icon={<MegaphoneIcon className="h-4 w-4" />}
              title="Asset gallery"
              hint={`${galleryAssets.length} ${galleryAssets.length === 1 ? 'asset' : 'assets'} for ${regionName}`}
            >
              {galleryAssets.length > 0 ? (
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                  {galleryAssets.map((asset) => (
                    <GalleryCard key={`${asset.id}|${asset.region ?? ''}`} asset={asset} creative={socialCreative(asset, assets)} onOpen={setOpenAsset} />
                  ))}
                </div>
              ) : (
                <EmptyState
                 
                  icon={<MegaphoneIcon className="h-6 w-6" />}
                  title={isPending ? 'Waiting for the first assets' : 'No assets for this market'}
                  description={isPending ? 'Generated assets will appear here as they are ready.' : undefined}
                />
              )}
            </Section>

            {openAsset && (
              <AssetModal
                asset={openAsset}
                creative={socialCreative(openAsset, assets)}
                onClose={dismissAsset}
                onApprove={(id) => void approveAsset(id)}
              />
            )}

            {/* QUALITY SCORES */}
            {critiques.length > 0 && (
              <Section
                icon={<CheckIcon className="h-4 w-4" />}
                title="Quality scores"
                hint="The critic's verdict on every asset — five rubric dimensions, updating live"
              >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {critiques.map((c) => (
                    <CritiqueCard
                      key={`${c.asset_id}-v${c.version}`}
                      critique={c}
                      asset={assets.find((a) => a.id === c.asset_id)}
                    />
                  ))}
                </div>
              </Section>
            )}

            {/* TONE */}
            {(tone || data.brief.tone_hints) && (
              <Section icon={<CheckIcon className="h-4 w-4" />} title="Tone of voice">
                <ToneCard asset={tone} fallback={data.brief.tone_hints} />
              </Section>
            )}

            {/* KEYWORDS */}
            {topKeywords.length > 0 && (
              <Section
                icon={<ChartIcon className="h-4 w-4" />}
                title="Keyword network"
                hint="Top terms by PageRank — computed with zero LLM calls"
              >
                <Card className="p-5">
                  <BarList
                    data={topKeywords}
                    valueFormatter={(v: number) => `${v}`}
                  />
                  <p className="mt-3 text-xs text-zinc-400">
                    Scores from the deterministic keyword graph engine
                    (PageRank over keyword co-occurrence).
                  </p>
                </Card>
              </Section>
            )}

            {/* TIMING */}
            <Section icon={<CalendarIcon className="h-4 w-4" />} title={'Publishing calendar · ' + regionName}>
              <PublishingCalendar rows={timingGrid.filter((row) => row.region === region)} assets={galleryAssets} onOpen={setOpenAsset} />
            </Section>

            {summary && (
              <Section icon={<CheckIcon className="h-4 w-4" />} title="Campaign summary">
                <Card className="p-5 text-sm leading-relaxed text-zinc-700 dark:text-zinc-300">
                  {summary}
                </Card>
              </Section>
            )}
          </>
        )}
      </div>
    </main>
  );
}

/* ---------- live quality scores (light tone) ---------- */

const RUBRIC = [
  { key: 'tone_compliance', label: 'Tone' },
  { key: 'claim_accuracy', label: 'Claims' },
  { key: 'cta_presence', label: 'CTA' },
  { key: 'platform_fit', label: 'Platform' },
  { key: 'voice_alignment', label: 'Voice' },
];

const CritiqueCard = memo(function CritiqueCard({
  critique,
  asset,
}: {
  critique: Critique;
  asset?: Asset;
}) {
  const verdictVariant =
    critique.verdict === 'approve'
      ? 'success'
      : critique.verdict === 'revise'
        ? 'warning'
        : 'danger';
  return (
    <Card className="p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="truncate text-sm font-semibold text-zinc-900 dark:text-zinc-100">
          {asset ? assetTitle(asset) : critique.asset_id}
          <span className="ml-1.5 font-mono text-[11px] font-normal text-zinc-400">
            v{critique.version}
          </span>
        </span>
        <Badge variant={verdictVariant}>
          {critique.verdict}
        </Badge>
      </div>
      <div className="mt-3 space-y-1.5">
        {RUBRIC.map((r) => {
          const s = critique.scores?.[r.key];
          return (
            <div key={r.key} className="flex items-center gap-2">
              <span className="w-14 shrink-0 text-[11px] text-zinc-500 dark:text-zinc-400">
                {r.label}
              </span>
              <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-zinc-100 dark:bg-zinc-800">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${
                    s != null && s >= 75
                      ? 'bg-emerald-500'
                      : s != null && s >= 60
                        ? 'bg-amber-400'
                        : 'bg-rose-400'
                  }`}
                  style={{ width: `${Math.max(0, Math.min(100, s ?? 0))}%` }}
                />
              </div>
              <span className="w-7 shrink-0 text-right font-mono text-[11px] text-zinc-600 dark:text-zinc-400">
                {s ?? '—'}
              </span>
            </div>
          );
        })}
      </div>
      {critique.feedback && (
        <p className="mt-3 line-clamp-2 text-xs leading-relaxed text-zinc-500 dark:text-zinc-400">
          {critique.feedback}
        </p>
      )}
    </Card>
  );
});

// Re-exported for snapshot typing convenience
export type { CampaignSnapshot };

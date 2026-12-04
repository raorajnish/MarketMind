import PublishingCalendar from '../components/PublishingCalendar';
import { useEffect, useMemo, useState } from 'react';
import { Link, Navigate, useParams } from 'react-router-dom';
import { ShareNotFoundError, shareApi } from '../api/client';
import type { Asset, ShareReport } from '../api/types';
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Skeleton,
} from '../components/ui';
import {
  CalendarIcon,
  ChartIcon,
  CheckIcon,
  InboxIcon,
  MegaphoneIcon,
  SparkIcon,
} from '../components/ui/icons';
import {
  AssetGalleryCard,
  AssetModal,
  KIND_META,
  Section,
  assetKind,
  platformBadge,
  socialCreative,
  type AssetKind,
} from '../components/assets';
import { cx } from '../lib/cx';

/**
 * Minimal top bar for shared client links: the MarketMind AI brand only.
 * No settings, no admin/client tabs, no theme toggle. Always light.
 */
export function ShareTopBar() {
  return (
    <header className="sticky top-0 z-40 border-b border-zinc-200/80 bg-white/85 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-7xl items-center px-4 sm:px-6">
        <span className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600/10 text-indigo-600">
            <SparkIcon className="h-5 w-5" />
          </span>
          <span className="text-sm font-semibold tracking-tight text-zinc-900">
            MarketMind AI
          </span>
          <span className="hidden rounded-full border border-zinc-200 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-zinc-400 sm:inline">
            client preview
          </span>
        </span>
      </div>
    </header>
  );
}

const arr = (v: unknown): string[] =>
  Array.isArray(v) ? v.map(String).filter(Boolean) : [];
const str = (v: unknown): string => (typeof v === 'string' ? v : '');

function formatDate(iso: string): string {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleDateString(undefined, {
        year: 'numeric',
        month: 'long',
        day: 'numeric',
      });
}

const KIND_ORDER: AssetKind[] = [
  'video',
  'social',
  'whatsapp',
  'blog',
  'tone',
  'other',
];

function regionAssets(report: ShareReport, region: string): Asset[] {
  const list = report.assets_by_region?.[region];
  return Array.isArray(list) ? list : [];
}

export default function Share() {
  const { token } = useParams();
  const [report, setReport] = useState<ShareReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [invalid, setInvalid] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [openAsset, setOpenAsset] = useState<Asset | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setInvalid(false);
      setError(null);
      try {
        const r = await shareApi.getShare(token ?? '');
        if (!cancelled) setReport(r);
      } catch (e) {
        if (cancelled) return;
        if (e instanceof ShareNotFoundError) setInvalid(true);
        else setError(e instanceof Error ? e.message : 'Failed to load report');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token]);

  if (!token) return <Navigate to="/" replace />;

  const regions = useMemo(() => {
    if (!report) return [];
    const declared = Array.isArray(report.regions) ? report.regions : [];
    const fromAssets = Object.keys(report.assets_by_region ?? {});
    return [...new Set([...declared, ...fromAssets])];
  }, [report]);

  return (
    <main className="flex-1 bg-zinc-50">
      <div className="mx-auto max-w-7xl px-4 pb-20 sm:px-6">
        {loading ? (
          <div className="pt-10">
            <Skeleton tone="light" className="h-10 w-2/3" />
            <Skeleton tone="light" className="mt-4 h-5 w-1/2" />
            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Skeleton tone="light" className="h-24" />
              <Skeleton tone="light" className="h-24" />
              <Skeleton tone="light" className="h-24" />
              <Skeleton tone="light" className="h-24" />
            </div>
            <Skeleton tone="light" className="mt-8 h-64" />
          </div>
        ) : invalid || !report ? (
          <div className="pt-16">
            <EmptyState
              tone="light"
              icon={<InboxIcon className="h-6 w-6" />}
              title="This link is invalid or has been revoked."
              description={
                invalid
                  ? 'The person who shared this campaign may have revoked the link. Ask them for a fresh one.'
                  : (error ?? 'The backend did not return a report.')
              }
              action={
                <Link to="/">
                  <Button tone="light" variant="secondary">
                    Back to home
                  </Button>
                </Link>
              }
            />
          </div>
        ) : (
          <>
            {/* COVER */}
            <div className="border-b border-zinc-200 pb-8 pt-10">
              <div className="flex flex-wrap items-center gap-3">
                <Badge tone="light" variant="accent">
                  Client report
                </Badge>
                {regions.map((r) => (
                  <Badge key={r} tone="light" variant="neutral">
                    {r}
                  </Badge>
                ))}
              </div>
              <h1 className="mt-4 max-w-3xl text-3xl font-semibold tracking-tight text-zinc-900 sm:text-4xl">
                {report.product_name || report.brief?.product_name || 'Untitled campaign'}
              </h1>
              <p className="mt-3 max-w-2xl text-base leading-relaxed text-zinc-600">
                {str(report.brief?.description)}
              </p>
              <div className="mt-5 flex flex-wrap gap-x-6 gap-y-2 text-sm text-zinc-500">
                {report.brief?.target_audience && (
                  <span>
                    <span className="font-medium text-zinc-700">Audience · </span>
                    {report.brief.target_audience}
                  </span>
                )}
                {report.brief?.launch_window && (
                  <span>
                    <span className="font-medium text-zinc-700">Launch · </span>
                    {formatDate(report.brief.launch_window)}
                  </span>
                )}
                {report.created_at && (
                  <span>
                    <span className="font-medium text-zinc-700">Prepared · </span>
                    {formatDate(report.created_at)}
                  </span>
                )}
              </div>
            </div>

            {/* PLAN */}
            {report.plan && (
              <Section
                icon={<SparkIcon className="h-4 w-4" />}
                title="Campaign plan"
              >
                <Card tone="light" className="p-6">
                  {str(report.plan.summary) && (
                    <p className="text-[15px] leading-7 text-zinc-700">
                      {report.plan.summary}
                    </p>
                  )}
                  <div className="mt-5 grid gap-6 sm:grid-cols-2">
                    <div>
                      <div className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                        Objectives
                      </div>
                      <ul className="mt-2 space-y-1.5">
                        {arr(report.plan.objectives).map((o, i) => (
                          <li key={i} className="flex gap-2 text-sm text-zinc-700">
                            <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                            {o}
                          </li>
                        ))}
                      </ul>
                    </div>
                    <div>
                      <div className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
                        Audience
                      </div>
                      <p className="mt-2 text-sm text-zinc-700">
                        {str(report.plan.audience) || '—'}
                      </p>
                      <div className="mt-4 text-xs font-semibold uppercase tracking-wider text-zinc-400">
                        Channels
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {arr(report.plan.channels).map((c) => (
                          <Badge
                            key={c}
                            tone="light"
                            variant={platformBadge[c.toLowerCase()] ?? 'neutral'}
                          >
                            {c}
                          </Badge>
                        ))}
                      </div>
                    </div>
                  </div>
                </Card>
              </Section>
            )}

            {/* ASSETS BY REGION */}
            {regions.map((region) => {
              const assets = regionAssets(report, region);
              if (assets.length === 0) return null;
              const approved = assets.filter(
                (a) => (a.status || '').toLowerCase() === 'approved',
              ).length;
              const groups = KIND_ORDER.map((kind) => ({
                kind,
                items: assets.filter((a) => assetKind(a) === kind),
              })).filter((g) => g.items.length > 0);
              return (
                <Section
                  key={region}
                  icon={<MegaphoneIcon className="h-4 w-4" />}
                  title={
                    region === 'IN'
                      ? 'Assets — India'
                      : region === 'US'
                        ? 'Assets — United States'
                        : `Assets — ${region}`
                  }
                  hint={`${assets.length} assets for this market · ${approved} approved`}
                >
                  <div className="space-y-6">
                    {groups.map(({ kind, items }) => (
                      <div key={kind}>
                        <div className="mb-2.5 flex items-center gap-2">
                          <Badge tone="light" variant={KIND_META[kind].badge}>
                            {KIND_META[kind].label}
                          </Badge>
                          <span className="text-xs text-zinc-400">
                            {items.length}
                          </span>
                        </div>
                        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
                          {items.map((a) => (
                            <AssetGalleryCard
                              key={`${a.id}-v${a.version}`}
                              asset={a}
                              creative={socialCreative(a, assets)}
                              onOpen={setOpenAsset}
                            />
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </Section>
              );
            })}

            {openAsset && (
              <AssetModal asset={openAsset} creative={socialCreative(openAsset, Object.values(report.assets_by_region ?? {}).flat())} onClose={() => setOpenAsset(null)} />
            )}

            {/* TONE GUIDELINES */}
            {arr(report.tone_guidelines).length > 0 && (
              <Section
                icon={<CheckIcon className="h-4 w-4" />}
                title="Tone guidelines"
                hint="The voice every asset was written against"
              >
                <Card tone="light" className="p-6">
                  <ul className="space-y-2.5">
                    {arr(report.tone_guidelines).map((g, i) => (
                      <li
                        key={i}
                        className={cx(
                          'border-l-2 border-indigo-200 pl-3 text-sm leading-relaxed text-zinc-700',
                        )}
                      >
                        {g}
                      </li>
                    ))}
                  </ul>
                </Card>
              </Section>
            )}

            {/* KEYWORD HIGHLIGHTS */}
            {arr(report.keyword_highlights).length > 0 && (
              <Section
                icon={<ChartIcon className="h-4 w-4" />}
                title="Keyword highlights"
                hint="The terms this campaign leans on most"
              >
                <Card tone="light" className="p-5">
                  <div className="flex flex-wrap gap-1.5">
                    {arr(report.keyword_highlights).map((k) => (
                      <Badge key={k} tone="light" variant="info">
                        {k}
                      </Badge>
                    ))}
                  </div>
                </Card>
              </Section>
            )}

            {/* TIMING */}
            {Array.isArray(report.timing_summary) &&
              report.timing_summary.length > 0 && (
                <Section
                  icon={<CalendarIcon className="h-4 w-4" />}
                  title="Publishing schedule"
                  hint="Planned slots per market"
                >
                  <PublishingCalendar rows={report.timing_summary} />
                </Section>
              )}

            {/* FOOTER */}
            <div className="mt-12 flex items-center gap-2.5 border-t border-zinc-200 pt-6 text-xs text-zinc-400">
              <span className="flex h-6 w-6 items-center justify-center rounded-md bg-indigo-600/10 text-indigo-600">
                <SparkIcon className="h-3.5 w-3.5" />
              </span>
              Prepared with MarketMind AI · read-only shared report
            </div>
          </>
        )}
      </div>
    </main>
  );
}

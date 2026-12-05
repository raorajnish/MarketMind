import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api } from '../api/client';
import { watchRun } from '../lib/runWatcher';
import { useCampaignSnapshot, useCampaignEvents } from '../hooks/useCampaign';
import type { Critique, RunEvent, TimingRow } from '../api/types';
import { Card } from '../components/ui/Card';
import { Badge, statusBadge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Skeleton } from '../components/ui/Skeleton';
import ExecGraph from '../components/admin/ExecGraph';
import EventLog from '../components/admin/EventLog';
import AgentInspector from '../components/admin/AgentInspector';
import CritiqueMatrix from '../components/admin/CritiqueMatrix';
import DiffView from '../components/admin/DiffView';
import KeywordGraph from '../components/admin/KeywordGraph';
import PublishingCalendar from '../components/PublishingCalendar';
import MemoryPanel from '../components/admin/MemoryPanel';
import { ModeBadge } from '../components/admin/ui';
import { deriveMode, deriveNodeStates, nodeLabel } from '../components/admin/nodes';

export default function Admin() {
  const { id } = useParams<{ id: string }>();
  return <CampaignAdmin key={id} runId={id ?? ''} />;
}

function CampaignAdmin({ runId }: { runId: string }) {
  const navigate = useNavigate();
  const { data: snapshot, loading, refreshing, error, refetch } = useCampaignSnapshot(runId);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [liveCritiques, setLiveCritiques] = useState<Critique[]>([]);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [liveStatus, setLiveStatus] = useState<string>();
  const [rerunning, setRerunning] = useState(false);
  const [retryingFailed, setRetryingFailed] = useState(false);
  const [rerunError, setRerunError] = useState('');

  async function retryFailed() {
    if (retryingFailed) return;
    setRetryingFailed(true);
    setRerunError('');
    try {
      const res = await api.retryFailed(runId);
      if (Array.isArray(res.events) && res.events.length > 0) {
        setEvents((prev) => [...prev.slice(-(500 - res.events.length)), ...res.events]);
      }
      void refetch();
    } catch (err) {
      setRerunError(err instanceof Error ? err.message : 'Could not retry failed nodes.');
    } finally {
      setRetryingFailed(false);
    }
  }

  async function approveAsset(assetId: string) {
    try {
      await api.updateAssetStatus(runId, assetId, 'approved');
      void refetch();
    } catch (err) {
      setRerunError(err instanceof Error ? err.message : 'Could not approve asset.');
    }
  }

  async function rerun() {
    if (rerunning) return;
    setRerunning(true);
    setRerunError('');
    try {
      const next = await api.rerunCampaign(runId);
      watchRun(next.run_id, snapshot?.brief.product_name || 'Campaign');
      navigate(`/run/${next.run_id}/admin`);
    } catch (err) {
      setRerunError(err instanceof Error ? err.message : 'Could not rerun this campaign.');
    } finally {
      setRerunning(false);
    }
  }

  const onEvent = useCallback(
    (e: RunEvent) => {
      setEvents((prev) => [...prev.slice(-499), e]);
      const d = (e.data ?? {}) as Record<string, any>;
      if (e.type === 'critique_scored' && d) {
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
      }
      if (e.type === 'run_started') setLiveStatus('running');
      if (e.type === 'run_completed' || e.type === 'run_failed') {
        setLiveStatus(e.type === 'run_completed' ? 'completed' : 'failed');
        void refetch();
      }
    },
    [refetch],
  );

  const { connected } = useCampaignEvents(runId, onEvent);

  useEffect(() => {
    const onUpdated = (e: Event) => {
      const detail = (e as CustomEvent<{ runId?: string; events?: RunEvent[] }>).detail;
      if (detail?.runId && detail.runId !== runId) return;
      if (Array.isArray(detail?.events) && detail.events.length > 0) {
        setEvents((prev) => [...prev.slice(-(500 - detail.events!.length)), ...detail.events!]);
      }
    };
    window.addEventListener('campaign-updated', onUpdated);
    return () => window.removeEventListener('campaign-updated', onUpdated);
  }, [runId]);

  const mode = deriveMode(events);
  const status = liveStatus ?? snapshot?.status ?? 'unknown';
  const terminal = status === 'completed' || status === 'failed';
  const failedCount = Object.values(deriveNodeStates(events)).filter((state) => state === 'failed').length;
  const liveTimingGrid = useMemo(() => {
    const event = [...events].reverse().find(
      (entry) => entry.node === 'timing_optimizer' && entry.type === 'deterministic_computed',
    );
    const output = event?.data?.output;
    return Array.isArray(output) ? output as TimingRow[] : undefined;
  }, [events]);
  const critiques = useMemo(() => {
    const entries = new Map<string, Critique>();
    for (const item of [...liveCritiques, ...(snapshot?.critiques ?? [])]) {
      entries.set(`${item.asset_id}|${item.version}`, item);
    }
    return [...entries.values()];
  }, [liveCritiques, snapshot?.critiques]);

  if (!runId) {
    return (
      <div className="min-h-screen bg-zinc-50 dark:bg-zinc-950 p-6 text-zinc-900 dark:text-zinc-100">
        <Card className="p-8 text-center">
          <p className="text-sm text-zinc-600 dark:text-zinc-400">
            No run id in the URL — start a campaign from the home page first.
          </p>
        </Card>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-zinc-50 dark:bg-zinc-950 p-3 text-zinc-900 dark:text-zinc-100 md:p-5">
      <div className="mx-auto max-w-[1440px] space-y-4">
        {/* header */}
        <div className="flex flex-wrap items-center gap-3">
          <div>
            <h1 className="text-lg font-semibold tracking-tight">Mission Control</h1>
            <p className="font-mono text-[11px] text-zinc-600 dark:text-zinc-500">
              run {runId.length > 12 ? `${runId.slice(0, 12)}…` : runId}
              {snapshot?.brief?.product_name
                ? ` · ${snapshot.brief.product_name}`
                : ''}
            </p>
            {snapshot?.brief.company_profile?.name && (
              <p className="mt-1 text-xs text-zinc-600 dark:text-zinc-400">{snapshot.brief.company_profile.name}</p>
            )}
            {snapshot?.brief.rerun_of && (
              <Link to={`/run/${snapshot.brief.rerun_of}/admin`} className="text-xs text-indigo-700 hover:underline dark:text-indigo-300">
                View original run
              </Link>
            )}
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            <Badge variant={status === 'completed' && failedCount ? 'warning' : statusBadge(status)}>
              {status === 'completed' && failedCount ? `Completed with issues · ${failedCount} failed`
                : loading && status === 'unknown' ? 'loading' : status}
            </Badge>
            <ModeBadge mode={mode} />
            <span
              className="inline-flex items-center gap-1.5 rounded-full border border-zinc-200 dark:border-white/10 px-2.5 py-1 text-[11px] text-zinc-600 dark:text-zinc-400"
              title={terminal ? 'Showing run history' : connected ? 'Receiving live events' : 'Waiting for live events'}
            >
              <span
                className={`h-2 w-2 rounded-full ${terminal ? 'bg-zinc-400' : connected ? 'bg-sage-400' : 'bg-amber-400'}`}
              />
              {terminal ? 'history' : connected ? 'live' : 'connecting'}
            </span>
            <Button variant="secondary" size="sm" loading={refreshing} onClick={refetch}>
              Refresh
            </Button>
            {terminal && failedCount > 0 && (
              <Button variant="secondary" size="sm" loading={retryingFailed} onClick={() => void retryFailed()}>
                Retry failed ({failedCount})
              </Button>
            )}
            {terminal && <Button size="sm" loading={rerunning} onClick={() => void rerun()}>Rerun campaign</Button>}
          </div>
        </div>
        {rerunError && <p role="alert" className="text-sm text-rose-700 dark:text-rose-300">{rerunError}</p>}

        {loading && !snapshot && (
          <div className="space-y-4">
            <Skeleton className="h-64 w-full" />
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Skeleton className="h-96 w-full" />
              <Skeleton className="h-96 w-full" />
            </div>
          </div>
        )}

        {error && !snapshot && (
          <div role="alert">
            <Card className="border-rose-500/30 p-8 text-center">
            <p className="text-sm font-medium text-rose-800 dark:text-rose-300">Failed to load campaign</p>
            <p className="mt-1 font-mono text-xs text-zinc-600 dark:text-zinc-500">{error}</p>
            <Button variant="secondary" size="sm" className="mt-4" onClick={() => refetch()}>
              Retry
            </Button>
          </Card>
          </div>
        )}

        {snapshot && (
          <>
            {error && <p className="text-sm text-amber-800 dark:text-amber-300" role="alert">Could not refresh the snapshot. Showing the available results.</p>}
            <ExecGraph
              events={events}
              selectedNode={selectedNode}
              onSelect={setSelectedNode}
            />

            <TelemetryBar events={events} />

            <div className="grid grid-cols-1 gap-4 xl:grid-cols-5">
              <div className="xl:col-span-3">
                <EventLog events={events} runId={runId} />
              </div>
              <div className="xl:col-span-2">
                <AgentInspector nodeId={selectedNode} events={events} />
              </div>
            </div>

            <CritiqueMatrix
              critiques={critiques}
              assets={snapshot.assets ?? []}
              onApprove={(id) => void approveAsset(id)}
            />
            <DiffView assets={[...(snapshot.asset_history ?? []), ...(snapshot.assets ?? [])]} />

            <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
              <section aria-label="Publishing calendar" className="min-w-0 space-y-2">
                <h2 className="text-sm font-semibold">Publishing calendar</h2>
                <PublishingCalendar rows={liveTimingGrid ?? snapshot.timing_grid ?? []} assets={snapshot.assets ?? []} compact />
              </section>
              <KeywordGraph network={snapshot.keyword_network} />
            </div>

            <MemoryPanel snapshot={snapshot} />
          </>
        )}
      </div>
    </div>
  );
}

function TelemetryBar({ events }: { events: RunEvent[] }) {
  const stats = useMemo(() => {
    let tokensIn = 0;
    let tokensOut = 0;
    let llmCalls = 0;
    let totalLatencyMs = 0;
    let slowestNode = '';
    let slowestMs = 0;
    for (const e of events) {
      const d = (e.data ?? {}) as Record<string, unknown>;
      if (e.type === 'llm_called') {
        llmCalls += 1;
        if (typeof d.tokens_in === 'number') tokensIn += d.tokens_in;
        if (typeof d.tokens_out === 'number') tokensOut += d.tokens_out;
      }
      if (e.type === 'node_completed' && typeof d.latency_ms === 'number') {
        totalLatencyMs += d.latency_ms;
        if (d.latency_ms > slowestMs && e.node) {
          slowestMs = d.latency_ms;
          slowestNode = e.node;
        }
      }
    }
    const totalTokens = tokensIn + tokensOut;
    const estCost = (tokensIn * 0.0000008) + (tokensOut * 0.0000024);
    return { tokensIn, tokensOut, totalTokens, llmCalls, totalLatencyMs, slowestNode, slowestMs, estCost };
  }, [events]);

  if (stats.llmCalls === 0 && stats.totalLatencyMs === 0) return null;

  return (
    <div className="grid grid-cols-2 gap-2 rounded-2xl border border-zinc-200 bg-white p-3 text-xs dark:border-zinc-800 dark:bg-zinc-950 sm:grid-cols-4">
      <div className="rounded-xl bg-zinc-50 px-3 py-2 dark:bg-white/[0.03]">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500">Total tokens</div>
        <div className="mt-0.5 font-mono text-sm font-semibold text-zinc-900 dark:text-zinc-100">
          {stats.totalTokens.toLocaleString()}
          <span className="ml-1.5 text-[10px] font-normal text-zinc-500">
            ({stats.tokensIn.toLocaleString()} in · {stats.tokensOut.toLocaleString()} out)
          </span>
        </div>
      </div>
      <div className="rounded-xl bg-zinc-50 px-3 py-2 dark:bg-white/[0.03]">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500">LLM calls · Est. cost</div>
        <div className="mt-0.5 font-mono text-sm font-semibold text-zinc-900 dark:text-zinc-100">
          {stats.llmCalls} calls · ~${stats.estCost.toFixed(4)}
        </div>
      </div>
      <div className="rounded-xl bg-zinc-50 px-3 py-2 dark:bg-white/[0.03]">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500">Total node time</div>
        <div className="mt-0.5 font-mono text-sm font-semibold text-zinc-900 dark:text-zinc-100">
          {(stats.totalLatencyMs / 1000).toFixed(1)}s
        </div>
      </div>
      <div className="rounded-xl bg-zinc-50 px-3 py-2 dark:bg-white/[0.03]">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-500">Slowest node</div>
        <div className="mt-0.5 truncate font-mono text-sm font-semibold text-zinc-900 dark:text-zinc-100">
          {stats.slowestNode ? `${nodeLabel(stats.slowestNode)} (${(stats.slowestMs / 1000).toFixed(1)}s)` : '—'}
        </div>
      </div>
    </div>
  );
}

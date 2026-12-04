import { useEffect, useMemo, useRef, useState } from 'react';
import { Badge, type BadgeVariant } from '../ui/Badge';
import type { RunEvent } from '../../api/types';
import { NODES, nodeLabel } from './nodes';
import { Panel, ModeBadge } from './ui';
import { cx } from '../../lib/cx';
import { copyText } from '../../lib/copy';

const TYPE_META: Record<string, { label: string; variant: BadgeVariant }> = {
  run_started: { label: 'run started', variant: 'neutral' },
  node_started: { label: 'node started', variant: 'info' },
  agent_action: { label: 'action', variant: 'accent' },
  llm_called: { label: 'llm call', variant: 'accent' },
  node_completed: { label: 'node done', variant: 'success' },
  node_failed: { label: 'node failed', variant: 'danger' },
  artifact_written: { label: 'artifact', variant: 'info' },
  critique_scored: { label: 'critique', variant: 'warning' },
  deterministic_computed: { label: 'computed', variant: 'info' },
  run_completed: { label: 'run done', variant: 'success' },
  run_failed: { label: 'run failed', variant: 'danger' },
};

function fmtTime(ts: unknown): string {
  const d = new Date(ts as string | number);
  return Number.isNaN(d.getTime())
    ? '—'
    : d.toLocaleTimeString('en-GB', { hour12: false });
}

function summarize(e: RunEvent): string {
  const d = (e.data ?? {}) as Record<string, any>;
  switch (e.type) {
    case 'llm_called':
      return `${d.model ?? 'llm'}${d.tokens_in != null ? ` · ${d.tokens_in} in` : ''}${
        d.prompt_hash ? ` · #${String(d.prompt_hash).slice(0, 7)}` : ''
      }`;
    case 'node_completed':
      return `${d.latency_ms != null ? `${d.latency_ms}ms` : ''}${
        d.output_summary ? ` · ${String(d.output_summary).slice(0, 90)}` : ''
      }`;
    case 'artifact_written':
      return `${d.kind ?? 'artifact'} ${d.id ?? ''}`.trim();
    case 'critique_scored': {
      const scores = d.scores as Record<string, number> | undefined;
      const vals = scores ? Object.values(scores) : [];
      const avg = vals.length
        ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length)
        : null;
      return `${d.asset_id ?? ''} → ${d.verdict ?? ''}${avg != null ? ` (${avg})` : ''}`;
    }
    case 'deterministic_computed':
      return d.output_summary ? String(d.output_summary).slice(0, 90) : 'pure function';
    case 'node_failed':
    case 'run_failed':
      return d.error ? String(d.error).slice(0, 120) : 'failed';
    case 'node_started':
      return d.input_summary ? String(d.input_summary).slice(0, 90) : '';
    case 'agent_action':
      return [d.action, d.detail].filter(Boolean).map(String).join(' · ').slice(0, 120);
    default:
      return '';
  }
}

export default function EventLog({ events, runId }: { events: RunEvent[]; runId: string }) {
  const [filter, setFilter] = useState<string>('all');
  const [autoScroll, setAutoScroll] = useState(true);
  const [copyState, setCopyState] = useState<'idle' | 'ok' | 'fail'>('idle');
  const [exportOpen, setExportOpen] = useState(false);
  const copyTimer = useRef<number | null>(null);

  useEffect(
    () => () => {
      if (copyTimer.current !== null) window.clearTimeout(copyTimer.current);
    },
    [],
  );

  const boxRef = useRef<HTMLDivElement>(null);
  const atLatest = useRef(true);

  const nodesInLog = useMemo(() => {
    const set = new Set<string>();
    for (const e of events) if (e.node) set.add(e.node);
    const known = NODES.map((n) => n.id).filter((id) => set.has(id));
    const extra = [...set].filter((id) => !NODES.some((n) => n.id === id));
    return [...known, ...extra];
  }, [events]);

  const visible = useMemo(() => {
    const f = filter === 'all' ? events : events.filter((e) => e.node === filter);
    return f.slice(-300).reverse();
  }, [events, filter]);

  // Nodes whose latest lifecycle event is node_started (not yet completed).
  const activeNodes = useMemo(() => {
    const last: Record<string, string> = {};
    for (const e of events) {
      if (
        e.node &&
        (e.type === 'node_started' || e.type === 'node_completed' || e.type === 'node_failed')
      )
        last[e.node] = e.type;
    }
    return new Set(
      Object.entries(last)
        .filter(([, t]) => t === 'node_started')
        .map(([n]) => n),
    );
  }, [events]);

  useEffect(() => {
    const el = boxRef.current;
    if (autoScroll && atLatest.current && el) el.scrollTop = 0;
  }, [visible, autoScroll]);

  const copyVisible = async () => {
    const lines = visible.map((e) => {
      const summary = summarize(e);
      const node = e.node ? ` [${nodeLabel(e.node)}]` : '';
      return `${fmtTime(e.ts)}${node} ${e.type}${summary ? ` — ${summary}` : ''}`;
    });
    const ok = await copyText(lines.join('\n'));
    setCopyState(ok ? 'ok' : 'fail');
    if (copyTimer.current !== null) window.clearTimeout(copyTimer.current);
    copyTimer.current = window.setTimeout(() => setCopyState('idle'), 1500);
  };

  /** Export the currently filtered events (or all when filter is All). */
  const exportLog = (format: 'txt' | 'json') => {
    const safeFilter = filter === 'all' ? 'all' : filter.replace(/[^a-z0-9_-]/gi, '');
    const safeRun = (runId || 'run').replace(/[^a-z0-9_-]/gi, '');
    const filename = `marketmind-events-${safeRun}-${safeFilter}.${format}`;
    const content =
      format === 'txt'
        ? visible
            .map((e) => {
              const summary = summarize(e);
              const node = e.node ? ` [${nodeLabel(e.node)}]` : '';
              return `${fmtTime(e.ts)}${node} ${e.type}${summary ? ` — ${summary}` : ''}`;
            })
            .join('\n')
        : JSON.stringify(visible, null, 2);
    const blob = new Blob([content], {
      type: format === 'txt' ? 'text/plain;charset=utf-8' : 'application/json;charset=utf-8',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 2000);
    setExportOpen(false);
  };

  return (
    <Panel
      title="Event log"
      right={
        <div className="flex items-center gap-2">
          <label className="flex cursor-pointer items-center gap-1.5 text-[11px] text-zinc-600 dark:text-zinc-400">
            <input
              type="checkbox"
              checked={autoScroll}
              onChange={(e) => {
                atLatest.current = e.target.checked;
                setAutoScroll(e.target.checked);
              }}
              className="h-3 w-3 accent-sage-400"
            />
            follow
          </label>
          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="rounded-md border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 px-2 py-1 text-[11px] text-zinc-700 dark:text-zinc-300 outline-none focus:border-slate-400/50"
            aria-label="Filter by node"
          >
            <option value="all">all nodes ({events.length})</option>
            {nodesInLog.map((id) => (
              <option key={id} value={id}>
                {nodeLabel(id)}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={copyVisible}
            aria-label="Copy visible events as text"
            className="rounded-md border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-white/[0.04] px-2.5 py-1 text-[11px] font-medium text-zinc-700 dark:text-zinc-300 transition-colors hover:border-zinc-200 dark:hover:border-white/25 hover:text-zinc-900 dark:hover:text-zinc-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage-400/60"
          >
            {copyState === 'ok' ? (
              <span className="text-emerald-800 dark:text-sage-300">Copied ✓</span>
            ) : copyState === 'fail' ? (
              <span className="text-rose-800 dark:text-rose-300">Copy failed</span>
            ) : (
              'Copy'
            )}
          </button>
          <div className="relative">
            <button
              type="button"
              onClick={() => setExportOpen((o) => !o)}
              onKeyDown={(e) => e.key === 'Escape' && setExportOpen(false)}
              aria-haspopup="menu"
              aria-expanded={exportOpen}
              aria-label="Export visible events"
              className="rounded-md border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-white/[0.04] px-2.5 py-1 text-[11px] font-medium text-zinc-700 dark:text-zinc-300 transition-colors hover:border-zinc-200 dark:hover:border-white/25 hover:text-zinc-900 dark:hover:text-zinc-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage-400/60"
            >
              Export ▾
            </button>
            {exportOpen && (
              <>
                <button
                  type="button"
                  aria-hidden
                  tabIndex={-1}
                  onClick={() => setExportOpen(false)}
                  className="fixed inset-0 z-10 cursor-default"
                />
                <div
                  role="menu"
                  className="absolute right-0 z-20 mt-1 w-44 overflow-hidden rounded-lg border border-zinc-200 dark:border-white/10 bg-zinc-100 dark:bg-zinc-900 py-1 shadow-xl"
                >
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => exportLog('txt')}
                    className="block w-full px-3 py-1.5 text-left text-[11px] text-zinc-700 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-white/[0.06] hover:text-zinc-900 dark:hover:text-zinc-100"
                  >
                    Download .txt
                    <span className="block text-[10px] text-zinc-600 dark:text-zinc-500">human-readable lines</span>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => exportLog('json')}
                    className="block w-full px-3 py-1.5 text-left text-[11px] text-zinc-700 dark:text-zinc-300 hover:bg-zinc-100 dark:hover:bg-white/[0.06] hover:text-zinc-900 dark:hover:text-zinc-100"
                  >
                    Download .json
                    <span className="block text-[10px] text-zinc-600 dark:text-zinc-500">structured events</span>
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      }
      bodyClassName="p-0"
    >
      <div
        ref={boxRef}
        onScroll={(event) => {
          const el = event.currentTarget;
          atLatest.current = el.scrollTop < 32;
        }}
        className="h-[380px] overflow-y-auto overscroll-contain p-2 font-mono text-[11px] leading-relaxed"
      >
        {visible.length === 0 && (
          <p className="px-2 py-8 text-center font-sans text-xs text-zinc-600 dark:text-zinc-500">
            No events yet — start a campaign run to watch the agents work live.
          </p>
        )}
        {visible.map((e, i) => {
          const meta = TYPE_META[e.type] ?? {
            label: e.type,
            variant: 'neutral' as BadgeVariant,
          };
          const isActive = !!e.node && activeNodes.has(e.node);
          return (
            <div
              key={e.id ?? `${e.ts}-${i}`}
              className={cx(
                'flex items-start gap-2 rounded px-2 py-[3px] hover:bg-zinc-50 dark:hover:bg-white/[0.03]',
                isActive &&
                  'bg-sage-400/[0.05] shadow-[inset_2px_0_0_rgba(139,168,149,0.45)]',
              )}
            >
              <span className="shrink-0 text-zinc-600">{fmtTime(e.ts)}</span>
              <Badge variant={meta.variant} className="shrink-0">
                {meta.label}
              </Badge>
              {e.node && (
                <span className="shrink-0 text-slate-700 dark:text-slate-300/80">{nodeLabel(e.node)}</span>
              )}
              <span className="min-w-0 flex-1 truncate text-zinc-600 dark:text-zinc-400">
                {summarize(e)}
              </span>
              <span className="shrink-0">
                <ModeBadge mode={e.mode} />
              </span>
            </div>
          );
        })}
      </div>
    </Panel>
  );
}

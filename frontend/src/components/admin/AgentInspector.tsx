import PublishingCalendar from '../PublishingCalendar';
import { useMemo } from 'react';
import type { RunEvent } from '../../api/types';
import { NODE_MAP, nodeLabel, deriveNodeStates } from './nodes';
import { Panel, ModeBadge, KeyValue, EmptyNote } from './ui';
import { Badge } from '../ui/Badge';

function pretty(v: unknown, max = 4000): string {
  let s: string;
  if (typeof v === 'string') s = v;
  else {
    try {
      s = JSON.stringify(v, null, 2);
    } catch {
      s = String(v);
    }
  }
  return s.length > max ? `${s.slice(0, max)}\n… [truncated]` : s;
}

export default function AgentInspector({
  nodeId,
  events,
}: {
  nodeId: string | null;
  events: RunEvent[];
}) {
  const info = useMemo(() => {
    if (!nodeId) return null;
    const mine = events.filter((e) => e.node === nodeId);
    const latest = [...mine].reverse();
    const startIndex = latest.findIndex((event) => event.type === 'node_started');
    const attempt = startIndex < 0 ? latest : latest.slice(0, startIndex + 1);
    const last = (t: string) => attempt.find((e) => e.type === t);
    const d = (e?: RunEvent) => ((e?.data ?? {}) as Record<string, any>);
    const started = last('node_started');
    const called = last('llm_called');
    const done = last('node_completed');
    const computed = last('deterministic_computed');
    const failed = last('node_failed') ?? last('run_failed');
    const action = last('agent_action');
    const renderer = attempt.find((event) => event.type === 'agent_action' && d(event).image_provider);
    const failedPrompt = attempt.find((event) => event.type === 'agent_action' && d(event).prompt_model);
    const renderError = attempt.find((event) => event.type === 'image_generated' && d(event).error && d(event).error !== 'no_hf_key');
    const terminal = failed ?? done;
    const states = deriveNodeStates(events);
    const elapsed = started && terminal ? Date.parse(terminal.ts) - Date.parse(started.ts) : NaN;
    return {
      def: NODE_MAP[nodeId],
      state: states[nodeId],
      mode: d(called).mode ?? (called ?? terminal ?? started)?.mode,
      systemPrompt:
        d(called).system_prompt ?? d(called).prompt ?? d(started).system_prompt,
      input: d(started).input_summary ?? d(started).input ?? d(called).input,
      output: d(computed).output ?? d(done).output ?? d(done).output_summary,
      error: d(failed).error,
      action: d(action).action,
      model: d(called).model ?? d(failedPrompt).prompt_model ?? d(failed).model,
      imageRenderer: [d(renderer).image_provider, d(renderer).image_model].filter(Boolean).join(' · '),
      imageError: d(renderError).error,
      tokensIn: d(called).tokens_in,
      tokensOut: d(done).tokens_out ?? d(called).tokens_out,
      latency: d(called).latency_ms ?? d(terminal).latency_ms ?? (Number.isFinite(elapsed) && elapsed >= 0 ? elapsed : undefined),
      promptHash: d(called).prompt_hash,
      eventCount: mine.length,
    };
  }, [nodeId, events]);

  if (!info) {
    return (
      <Panel title="Agent inspector">
        <EmptyNote
          title="No node selected"
          hint="Select an agent to view its latest result, error, and available metrics."
        />
      </Panel>
    );
  }

  const { def } = info;
  const active = info.state === 'active';
  const failure = info.error ? pretty(info.error) : '';
  const knownFailure = nodeId === 'critic' && failure.includes("KeyError: 'verdict'")
    ? 'The model scored the asset but omitted its review decision (verdict).'
    : nodeId === 'social_copywriter' && failure.includes('No JSON object found')
      ? 'The model response could not be read as structured social copy.'
      : '';

  return (
    <Panel
      title={`Inspector — ${nodeLabel(nodeId!)}`}
      right={info.mode ? <ModeBadge mode={info.mode} /> : undefined}
      bodyClassName="max-h-[420px] overflow-y-auto"
    >
      <div className="mb-3 flex flex-wrap items-center gap-2 text-[11px]">
        <span className="rounded-full border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-white/[0.04] px-2 py-0.5 font-mono text-zinc-600 dark:text-zinc-400">
          {nodeId}
        </span>
        {def?.deterministic && (
          <span className="rounded-full border border-slate-400/30 bg-slate-400/10 px-2 py-0.5 text-[10px] font-bold text-slate-700 dark:text-slate-300">
            ∅ LLM · deterministic
          </span>
        )}
        <Badge variant={info.state === 'failed' ? 'danger' : info.state === 'done' ? 'success' : info.state === 'active' ? 'info' : 'neutral'}>{info.state}</Badge>
        <span className="text-zinc-600 dark:text-zinc-500">{info.eventCount} events</span>
      </div>

      <div className="space-y-4">
        {active && (
          <section className="rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-2.5 dark:border-indigo-400/25 dark:bg-indigo-400/10" aria-live="polite">
            <h4 className="text-xs font-semibold text-indigo-900 dark:text-indigo-200">In progress</h4>
            <p className="mt-1 text-sm text-indigo-950 dark:text-indigo-100">{info.action ?? 'Waiting for the next agent update.'}</p>
          </section>
        )}
        {info.error && (
          <section className="rounded-lg border border-rose-400/30 bg-rose-500/10 p-3 text-xs text-rose-800 dark:text-rose-200">
            <h4 className="mb-1 font-semibold">Failure details</h4>
            {knownFailure && <p className="mb-1">{knownFailure}</p>}
            <p className="break-words whitespace-pre-wrap">{failure}</p>
          </section>
        )}

        {info.systemPrompt && <section>
          <h4 className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-600 dark:text-zinc-400">
            System prompt
          </h4>
            <pre className="max-h-44 overflow-y-auto whitespace-pre-wrap break-words rounded-lg border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 p-3 font-mono text-[11px] leading-relaxed text-zinc-700 dark:text-zinc-300">
              {pretty(info.systemPrompt, 2500)}
            </pre>
        </section>}

        {info.input != null && <section>
          <h4 className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-600 dark:text-zinc-400">
            Input slice
            <span className="ml-2 font-normal normal-case tracking-normal text-zinc-600">
              (only what this agent was allowed to read)
            </span>
          </h4>
            <pre className="max-h-44 overflow-y-auto whitespace-pre-wrap break-words rounded-lg border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 p-3 font-mono text-[11px] leading-relaxed text-zinc-700 dark:text-zinc-300">
              {pretty(info.input)}
            </pre>
        </section>}

        <section>
          <h4 className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-600 dark:text-zinc-400">
            Latest output
          </h4>
          {nodeId === 'timing_optimizer' && Array.isArray(info.output) ? (
            <PublishingCalendar rows={info.output} compact />
          ) : info.output != null ? (
            <pre className="max-h-56 overflow-y-auto whitespace-pre-wrap break-words rounded-lg border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-zinc-950 p-3 font-mono text-[11px] leading-relaxed text-zinc-700 dark:text-zinc-300">
              {pretty(info.output)}
            </pre>
          ) : (
            <p className="text-xs text-zinc-600 dark:text-zinc-400">
              {info.state === 'failed' ? 'This attempt produced no output.'
                : info.state === 'done' ? 'No output was recorded.' : 'Output will appear here when it is available.'}
            </p>
          )}
        </section>

        {(info.imageRenderer || info.imageError || info.model || info.tokensIn != null || info.tokensOut != null || info.latency != null || info.promptHash) && <section className="rounded-lg border border-zinc-200 dark:border-white/10 bg-zinc-50 dark:bg-white/[0.02] px-3 py-1">
          {info.imageRenderer && <KeyValue k="image renderer" v={info.imageRenderer} />}
          {info.imageError && <p className="break-words py-2 text-xs text-rose-700 dark:text-rose-300">{info.imageError}</p>}
          <KeyValue k={nodeId === 'visual_designer' ? 'prompt model' : 'model'} v={<span className="font-mono">{info.model ?? '—'}</span>} />
          <KeyValue k="tokens in" v={info.tokensIn ?? '—'} />
          <KeyValue k="tokens out" v={info.tokensOut ?? '—'} />
          <KeyValue k="latency" v={info.latency != null ? `${info.latency} ms` : '—'} />
          <KeyValue
            k="prompt hash"
            v={
              <span className="font-mono">
                {info.promptHash ? `#${String(info.promptHash).slice(0, 10)}` : '—'}
              </span>
            }
          />
        </section>}
      </div>
    </Panel>
  );
}

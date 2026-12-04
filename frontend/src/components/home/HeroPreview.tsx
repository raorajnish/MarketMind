import { Fragment } from 'react';
import { cx } from '../../lib/cx';

interface MiniNode {
  label: string;
  det?: boolean;
  /** Sequential pulse delay — calm execution order across the graph. */
  pulseDelay?: string;
}

interface Lane {
  caption: string;
  nodes: MiniNode[];
}

// Mirrors the real 12-node execution graph: 10 agents + 2 deterministic engines.
const LANES: Lane[] = [
  {
    caption: 'Research',
    nodes: [
      { label: 'Market Intel', pulseDelay: '0s' },
      { label: 'Brand Architect', pulseDelay: '0.35s' },
    ],
  },
  {
    caption: 'Create',
    nodes: [
      { label: 'Video Director', pulseDelay: '0.7s' },
      { label: 'Social Copywriter', pulseDelay: '1.05s' },
      { label: 'SEO Strategist', pulseDelay: '1.4s' },
    ],
  },
  {
    caption: 'Deterministic',
    nodes: [
      { label: 'Keyword Graph', det: true, pulseDelay: '1.75s' },
      { label: 'Timing Optimizer', det: true, pulseDelay: '2.1s' },
    ],
  },
  {
    caption: 'Judge · Ship',
    nodes: [
      { label: 'Critic', pulseDelay: '2.45s' },
      { label: 'Localization', pulseDelay: '2.8s' },
      { label: 'Visual Designer', pulseDelay: '3.15s' },
      { label: 'Account Mgr', pulseDelay: '3.5s' },
    ],
  },
];

const FLOAT_CHIPS = [
  { text: '10 agents · 2 engines', className: '-top-4 right-4 sm:right-8', delay: '0s', dot: 'bg-sage-400' },
  { text: 'critic gate ≥ 75', className: '-bottom-4 left-4 sm:left-8', delay: '2s', dot: 'bg-amber-300/80' },
  { text: 'IN + US localized', className: '-bottom-4 right-4 sm:right-8', delay: '4s', dot: 'bg-slate-400' },
];

/** Sample verdicts illustrating the critic loop — the live numbers run per campaign. */
const SAMPLE_VERDICTS = [
  { asset: 'video_concept v1', verdict: 'approve', score: '88.4', good: true },
  { asset: 'whatsapp v1', verdict: 'revise', score: '61.9', good: false },
];

function Connector() {
  return (
    <div className="flex items-center justify-center" aria-hidden="true">
      <div className="h-2.5 w-px bg-gradient-to-b from-sage-400/40 to-transparent sm:h-px sm:w-4 sm:bg-gradient-to-r sm:from-sage-400/40 sm:to-transparent" />
    </div>
  );
}

function MiniNodeChip({ node }: { node: MiniNode }) {
  return (
    <div
      className={cx(
        'flex min-w-0 items-center gap-1.5 rounded-lg border border-zinc-200 dark:border-white/[0.08] bg-zinc-50 dark:bg-white/[0.04] px-2 py-1.5',
        node.pulseDelay !== undefined && 'animate-node-glow',
      )}
      style={node.pulseDelay ? { animationDelay: node.pulseDelay } : undefined}
    >
      <span
        className={cx(
          'h-1.5 w-1.5 shrink-0 rounded-full',
          node.det ? 'bg-slate-400/80' : 'bg-sage-400/80',
        )}
      />
      <span className="truncate text-[10px] font-medium text-zinc-700 dark:text-zinc-300">
        {node.label}
      </span>
      {node.det && (
        <span
          title="Zero LLM — deterministic engine"
          className="shrink-0 rounded-full border border-zinc-200 dark:border-white/10 px-1 font-mono text-[8px] leading-tight text-zinc-600 dark:text-zinc-500"
        >
          ∅
        </span>
      )}
    </div>
  );
}

export default function HeroPreview() {
  return (
    <div
      className="relative mt-2 lg:mt-0"
      aria-label="Stylized preview of the agent orchestration graph"
    >
      {FLOAT_CHIPS.map((c) => (
        <div
          key={c.text}
          className={cx('absolute z-10 hidden animate-float-soft sm:block', c.className)}
          style={{ animationDelay: c.delay }}
        >
          <div className="flex items-center gap-1.5 rounded-full border border-zinc-200 dark:border-white/10 bg-white/95 dark:bg-black/70 px-3 py-1.5 text-[11px] font-medium text-zinc-700 dark:text-zinc-300 shadow-[0_8px_24px_rgba(0,0,0,0.35)] backdrop-blur-xl backdrop-saturate-150">
            <span className={cx('h-1.5 w-1.5 rounded-full', c.dot)} />
            {c.text}
          </div>
        </div>
      ))}

      <div className="overflow-hidden rounded-2xl border border-zinc-200 dark:border-white/[0.08] bg-white/95 dark:bg-black/60 shadow-[inset_0_1px_0_rgba(255,255,255,0.08),0_1px_2px_rgba(0,0,0,0.4),0_12px_32px_rgba(0,0,0,0.35)] backdrop-blur-xl backdrop-saturate-150">
        {/* Window chrome */}
        <div className="flex items-center justify-between border-b border-zinc-200 dark:border-white/[0.06] px-4 py-3">
          <div className="flex items-center gap-2">
            <span className="flex gap-1.5" aria-hidden="true">
              <span className="h-2.5 w-2.5 rounded-full bg-zinc-200 dark:bg-zinc-700" />
              <span className="h-2.5 w-2.5 rounded-full bg-zinc-200 dark:bg-zinc-700" />
              <span className="h-2.5 w-2.5 rounded-full bg-zinc-200 dark:bg-zinc-700" />
            </span>
            <span className="ml-2 flex items-center gap-2">
              <span className="relative flex h-2 w-2">
                <span className="absolute inline-flex h-full w-full animate-ping-soft rounded-full bg-sage-400" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-sage-400" />
              </span>
              <span className="text-[11px] font-medium uppercase tracking-[0.08em] text-zinc-600 dark:text-zinc-500">
                Live orchestration
              </span>
            </span>
          </div>
          <span className="font-mono text-[10px] text-zinc-600">12 nodes</span>
        </div>

        {/* Graph lanes */}
        <div className="p-4 sm:p-5">
          <div className="flex flex-col gap-1.5 sm:flex-row sm:items-stretch sm:gap-1">
            {LANES.map((lane, i) => (
              <Fragment key={lane.caption}>
                <div className="min-w-0 flex-1">
                  <div className="mb-1.5 font-mono text-[9px] uppercase tracking-[0.14em] text-zinc-600">
                    {lane.caption}
                  </div>
                  <div className="grid grid-cols-2 content-center gap-1.5 sm:flex sm:flex-col sm:justify-center">
                    {lane.nodes.map((n) => (
                      <MiniNodeChip key={n.label} node={n} />
                    ))}
                  </div>
                </div>
                {i < LANES.length - 1 && <Connector />}
              </Fragment>
            ))}
          </div>

          {/* Sample critic verdicts */}
          <div className="mt-4 border-t border-zinc-200 dark:border-white/[0.06] pt-3">
            <div className="mb-2 font-mono text-[9px] uppercase tracking-[0.14em] text-zinc-600">
              Sample verdicts
            </div>
            <div className="flex flex-wrap gap-2">
              {SAMPLE_VERDICTS.map((v) => (
                <div
                  key={v.asset}
                  className="flex items-center gap-2 rounded-lg border border-zinc-200 dark:border-white/[0.08] bg-zinc-50 dark:bg-white/[0.03] px-2.5 py-1.5 font-mono text-[10px]"
                >
                  <span className="text-zinc-600 dark:text-zinc-400">{v.asset}</span>
                  <span
                    className={cx(
                      'rounded-full px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide',
                      v.good
                        ? 'bg-sage-400/15 text-emerald-800 dark:text-sage-300'
                        : 'bg-amber-400/15 text-amber-800 dark:text-amber-300',
                    )}
                  >
                    {v.verdict}
                  </span>
                  <span className="tabular-nums text-zinc-600 dark:text-zinc-500">{v.score}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      <p className="mt-7 text-center text-[11px] text-zinc-600">
        Stylized preview — the real graph runs live for every campaign.
      </p>
    </div>
  );
}

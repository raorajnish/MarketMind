import { useMemo } from 'react';
import type { RunEvent } from '../../api/types';
import { NODES, deriveNodeStates } from './nodes';
import type { NodeState } from './nodes';
import { Panel } from './ui';
import { useTheme } from '../../lib/theme';

const COL_W = 170;
const NODE_W = 150;
const NODE_H = 64;
const V_GAP = 14;
const PAD_X = 14;
const PAD_TOP = 30;
const PAD_BOTTOM = 12;
const LANES = [0, 1, 2, 3, 4, 5, 6];
const LANE_TITLES = ['INTEL', 'CREATE', 'OPTIMIZE', 'JUDGE', 'LOCALIZE', 'DESIGN', 'DELIVER'];

const FILL: Record<NodeState, string> = {
  queued: '#131316',
  active: '#1e3d32',
  done: 'rgba(70,100,85,0.4)',
  failed: 'rgba(127,29,29,0.55)',
};
const STROKE: Record<NodeState, string> = {
  queued: 'rgba(255,255,255,0.12)',
  active: '#8ba895',
  done: 'rgba(139,168,149,0.4)',
  failed: '#f87171',
};
const DOT: Record<NodeState, string> = {
  queued: '#52525b',
  active: '#8ba895',
  done: '#8ba895',
  failed: '#f87171',
};
const LIGHT_FILL: Record<NodeState, string> = {
  queued: '#f4f4f5',
  active: '#d1fae5',
  done: '#e8f5ee',
  failed: '#fef2f2',
};
const LIGHT_STROKE: Record<NodeState, string> = {
  queued: '#d4d4d8',
  active: '#047857',
  done: '#6da98f',
  failed: '#e57373',
};

interface Props {
  events: RunEvent[];
  selectedNode: string | null;
  onSelect: (id: string) => void;
}

export default function ExecGraph({ events, selectedNode, onSelect }: Props) {
  const { theme } = useTheme();
  const dark = theme === 'dark';
  const states = useMemo(() => deriveNodeStates(events), [events]);

  const layout = useMemo(() => {
    const maxCount = Math.max(
      ...LANES.map((l) => NODES.filter((n) => n.lane === l).length),
    );
    const colH = maxCount * NODE_H + (maxCount - 1) * V_GAP;
    const pos = new Map<string, { x: number; y: number }>();
    for (const l of LANES) {
      const ns = NODES.filter((n) => n.lane === l);
      const h = ns.length * NODE_H + (ns.length - 1) * V_GAP;
      const y0 = PAD_TOP + (colH - h) / 2;
      ns.forEach((n, i) =>
        pos.set(n.id, { x: PAD_X + l * COL_W, y: y0 + i * (NODE_H + V_GAP) }),
      );
    }
    const edges: { from: string; to: string }[] = [];
    for (let l = 0; l < LANES.length - 1; l++) {
      const a = NODES.filter((n) => n.lane === l);
      const b = NODES.filter((n) => n.lane === l + 1);
      for (const x of a) for (const y of b) edges.push({ from: x.id, to: y.id });
    }
    return {
      pos,
      edges,
      W: PAD_X * 2 + LANES.length * COL_W,
      H: PAD_TOP + colH + PAD_BOTTOM,
    };
  }, []);

  const doneCount = NODES.filter((n) => states[n.id] === 'done').length;

  return (
    <Panel
      title="Execution graph"
      right={
        <span className="font-mono text-[11px] text-zinc-600 dark:text-zinc-500">
          {doneCount}/{NODES.length} nodes done
        </span>
      }
      bodyClassName="p-2"
    >
      <div className="overflow-x-auto">
        <svg
          viewBox={`0 0 ${layout.W} ${layout.H}`}
          className="min-w-[720px]"
          role="group"
          aria-label="Agent execution graph"
        >
          <defs>
            <filter id="node-depth" x="-30%" y="-30%" width="160%" height="160%">
              <feDropShadow dx="0" dy="4" stdDeviation="6" floodColor="#000000" floodOpacity={dark ? 0.35 : 0.08} />
            </filter>
            {/* Move the gradient inside a fixed rectangle so the node's hit area stays stable. */}
            <linearGradient id="shimmer-sweep" x1="-90%" y1="0" x2="-20%" y2="35%">
              <animate attributeName="x1" values="-90%;135%" dur="3s" repeatCount="indefinite" />
              <animate attributeName="x2" values="-20%;205%" dur="3s" repeatCount="indefinite" />
              <stop offset="0" stopColor="#ffffff" stopOpacity="0" />
              <stop offset="0.42" stopColor="#ffffff" stopOpacity="0" />
              <stop offset="0.5" stopColor="#ffffff" stopOpacity="0.13" />
              <stop offset="0.58" stopColor="#ffffff" stopOpacity="0" />
              <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
            </linearGradient>
          </defs>
          {LANES.map((l) => (
            <text
              key={l}
              x={PAD_X + l * COL_W + NODE_W / 2}
              y={16}
              textAnchor="middle"
              fontSize={9}
              letterSpacing={2}
              className="fill-zinc-500"
            >
              {LANE_TITLES[l]}
            </text>
          ))}

          {layout.edges.map((e, i) => {
            const a = layout.pos.get(e.from)!;
            const b = layout.pos.get(e.to)!;
            const x1 = a.x + NODE_W;
            const y1 = a.y + NODE_H / 2;
            const x2 = b.x;
            const y2 = b.y + NODE_H / 2;
            const hot =
              states[e.from] === 'done' || states[e.from] === 'active';
            return (
              <path
                key={i}
                d={`M ${x1} ${y1} C ${x1 + 34} ${y1}, ${x2 - 34} ${y2}, ${x2} ${y2}`}
                fill="none"
                stroke={hot ? (dark ? '#557267' : '#75a991') : (dark ? '#34343a' : '#d4d4d8')}
                strokeWidth={hot ? 1.6 : 1}
              />
            );
          })}

          {NODES.map((n) => {
            const p = layout.pos.get(n.id)!;
            const st = states[n.id];
            const selected = selectedNode === n.id;
            return (
              <g
                key={n.id}
                transform={`translate(${p.x},${p.y})`}
                role="button"
                aria-label={n.label}
                aria-pressed={selected}
                tabIndex={0}
                onClick={() => onSelect(n.id)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault();
                    onSelect(n.id);
                  }
                }}
                className="group cursor-pointer focus:outline-none"
              >
                <rect x={-3} y={-3} width={NODE_W + 6} height={NODE_H + 6} rx={12}
                  fill="none" stroke="currentColor" strokeWidth={2} pointerEvents="none"
                  className="text-indigo-600 opacity-0 group-focus-visible:opacity-100 dark:text-indigo-300" />
                {st === 'active' && (
                  <rect
                    x={-5}
                    y={-5}
                    width={NODE_W + 10}
                    height={NODE_H + 10}
                    rx={14}
                    fill="none"
                    stroke="#8ba895"
                    strokeWidth={1.5}
                    opacity={0.45}
                    className="animate-pulse"
                  />
                )}
                <rect
                  width={NODE_W}
                  height={NODE_H}
                  rx={10}
                  fill={dark ? FILL[st] : LIGHT_FILL[st]}
                  stroke={selected ? (dark ? '#93a7c9' : '#436b9f') : (dark ? STROKE[st] : LIGHT_STROKE[st])}
                  strokeWidth={selected ? 2.2 : 1.25}
                  filter="url(#node-depth)"
                />
                {st === 'active' && (
                  <rect width={NODE_W} height={NODE_H} rx={10} fill="url(#shimmer-sweep)"
                    pointerEvents="none" className="node-active-shimmer" />
                )}
                {/* top-edge light for layered depth */}
                <rect
                  x={2}
                  y={1.5}
                  width={NODE_W - 4}
                  height={1.5}
                  rx={0.75}
                  fill="rgba(255,255,255,0.10)"
                />
                <circle cx={NODE_W - 13} cy={13} r={4} fill={DOT[st]}>
                  {st === 'active' && (
                    <animate attributeName="opacity" values="1;0.35;1" dur="1.2s" repeatCount="indefinite" />
                  )}
                </circle>
                <text x={12} y={25} fontSize={11.5} fontWeight={600} className="fill-zinc-900 dark:fill-zinc-100">
                  {n.label}
                </text>
                <text x={12} y={41} fontSize={9} fontFamily="ui-monospace, monospace" className="fill-zinc-500">
                  {n.id}
                </text>
                {n.deterministic && (
                  <g>
                    <rect x={12} y={46} width={54} height={13} rx={6.5} fill="rgba(148,163,184,0.10)" stroke="rgba(148,163,184,0.35)" strokeWidth={0.75} />
                    <text x={39} y={55.5} textAnchor="middle" fontSize={8} fontWeight={700} className="fill-slate-700 dark:fill-slate-300">
                      ∅ LLM
                    </text>
                  </g>
                )}
              </g>
            );
          })}
        </svg>
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 px-2 pb-1 pt-2 text-[11px] text-zinc-600 dark:text-zinc-500">
        {(['queued', 'active', 'done', 'failed'] as NodeState[]).map((s) => (
          <span key={s} className="inline-flex items-center gap-1.5">
            <span
              className="inline-block h-2 w-2 rounded-full"
              style={{ background: DOT[s] }}
            />
            {s}
          </span>
        ))}
        <span className="inline-flex items-center gap-1.5">
          <span className="rounded-full border border-slate-400/30 bg-slate-400/10 px-1.5 py-px text-[9px] font-bold text-slate-700 dark:text-slate-300">
            ∅ LLM
          </span>
          deterministic engine — zero LLM execution
        </span>
        <span className="ml-auto hidden sm:inline">click a node to inspect it ↓</span>
      </div>
    </Panel>
  );
}

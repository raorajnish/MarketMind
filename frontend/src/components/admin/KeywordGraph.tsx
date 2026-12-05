import { useMemo, useState } from 'react';
import type { KeywordNetwork } from '../../api/types';
import { useTheme } from '../../lib/theme';
import { cx } from '../../lib/cx';
import { Panel, EmptyNote } from './ui';

/* ------------------------------------------------------------------ */
/* Layout + label placement (all deterministic, no graph library).     */
/* ------------------------------------------------------------------ */

const W = 860;
const H = 420;
const CX = W / 2;
const CY = H / 2;
const MARGIN = 44;
const MAX_LABELS = 14;

interface Placed {
  x: number;
  y: number;
  r: number;
  score: number;
  degree: number;
}

interface LabelBox {
  x: number;
  y: number; // baseline
  w: number;
  fs: number;
  anchor: 'start' | 'middle' | 'end';
  text: string;
}

/** Graph colors for each workspace surface. */
const PALETTES = {
  dark: {
    label: '#d4d4d8',
    labelHalo: '#0a0a0c',
    edge: '#8ba895',
    hoverRing: '#e7efe9',
    hairline: 'rgba(255,255,255,0.16)',
    tooltip: 'border-zinc-200 bg-white/95 text-zinc-900 shadow-xl dark:border-white/15 dark:bg-zinc-900/95 dark:text-zinc-100',
  },
  light: {
    label: '#27272a',
    labelHalo: '#ffffff',
    edge: '#547c66',
    hoverRing: '#14532d',
    hairline: 'rgba(39,39,42,0.32)',
    tooltip: 'border-zinc-200 bg-white/95 text-zinc-900 shadow-xl',
  },
} as const;

function layoutGraph(
  network: KeywordNetwork,
): { pos: Map<string, Placed>; labels: Map<string, LabelBox>; max: number; maxW: number; sorted: { id: string; label: string }[] } | null {
  if (!network || network.nodes.length === 0) return null;
  const pr = network.pagerank ?? {};
  const max = Math.max(1e-9, ...network.nodes.map((n) => pr[n.id] ?? 0));
  const sorted = [...network.nodes].sort((a, b) => (pr[b.id] ?? 0) - (pr[a.id] ?? 0));

  const degree = new Map<string, number>();
  for (const e of network.edges) {
    degree.set(e.source, (degree.get(e.source) ?? 0) + 1);
    degree.set(e.target, (degree.get(e.target) ?? 0) + 1);
  }

  // Initial placement: golden-angle spiral, densest near the centre.
  const pos = new Map<string, Placed>();
  sorted.forEach((n, i) => {
    const score = pr[n.id] ?? 0;
    const rad = 64 + 195 * Math.sqrt(i / Math.max(1, sorted.length));
    const ang = i * 2.399963;
    pos.set(n.id, {
      x: CX + rad * Math.cos(ang) * 1.35,
      y: CY + rad * Math.sin(ang) * 0.85,
      r: 6 + 22 * Math.sqrt(score / max),
      score,
      degree: degree.get(n.id) ?? 0,
    });
  });

  // Relaxation: pairwise repulsion + mild gravity, clamped to the canvas.
  // Deterministic (no randomness) and cheap for the graph sizes we see.
  const arr = [...pos.entries()];
  for (let iter = 0; iter < 90; iter++) {
    for (let i = 0; i < arr.length; i++) {
      const [, a] = arr[i];
      for (let j = i + 1; j < arr.length; j++) {
        const [, b] = arr[j];
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const dist = Math.hypot(dx, dy) || 0.01;
        const minD = a.r + b.r + 24;
        if (dist < minD) {
          const push = ((minD - dist) / dist) * 0.5;
          a.x -= dx * push * 0.5;
          a.y -= dy * push * 0.5;
          b.x += dx * push * 0.5;
          b.y += dy * push * 0.5;
        }
      }
    }
    for (const [, p] of arr) {
      p.x += (CX - p.x) * 0.01;
      p.y += (CY - p.y) * 0.01;
      p.x = Math.min(W - MARGIN, Math.max(MARGIN, p.x));
      p.y = Math.min(H - MARGIN, Math.max(MARGIN, p.y));
    }
  }

  // Label placement: greedy, highest PageRank first. Eight candidate slots
  // around each node; a label is skipped entirely rather than overlapping.
  const labelCount = Math.min(sorted.length, sorted.length > 50 ? 10 : MAX_LABELS);
  const labels = new Map<string, LabelBox>();
  const placedBoxes: { x0: number; y0: number; x1: number; y1: number }[] = [];
  const overlaps = (b: { x0: number; y0: number; x1: number; y1: number }) =>
    placedBoxes.some(
      (o) => b.x0 < o.x1 + 3 && b.x1 > o.x0 - 3 && b.y0 < o.y1 + 3 && b.y1 > o.y0 - 3,
    ) ||
    arr.some(([, p]) => {
      // keep labels clear of other nodes' circles
      const nx = Math.max(b.x0, Math.min(p.x, b.x1));
      const ny = Math.max(b.y0, Math.min(p.y, b.y1));
      return Math.hypot(p.x - nx, p.y - ny) < p.r + 3;
    });

  for (let rank = 0; rank < labelCount; rank++) {
    const n = sorted[rank];
    const p = pos.get(n.id)!;
    const fs = rank < 3 ? 12 : rank < 8 ? 10.5 : 9;
    const text = (n.label || n.id).slice(0, 20);
    const w = text.length * fs * 0.58;
    const fh = fs * 1.25;
    const d = p.r + 8;
    const candidates: { dx: number; dy: number; anchor: LabelBox['anchor'] }[] = [
      { dx: 0, dy: -d, anchor: 'middle' },
      { dx: 0, dy: d + fh * 0.7, anchor: 'middle' },
      { dx: d + 3, dy: fs * 0.35, anchor: 'start' },
      { dx: -d - 3, dy: fs * 0.35, anchor: 'end' },
      { dx: d * 0.7, dy: -d * 0.7, anchor: 'start' },
      { dx: -d * 0.7, dy: -d * 0.7, anchor: 'end' },
      { dx: d * 0.7, dy: d * 0.7 + fh * 0.4, anchor: 'start' },
      { dx: -d * 0.7, dy: d * 0.7 + fh * 0.4, anchor: 'end' },
    ];
    for (const c of candidates) {
      const bx = p.x + c.dx;
      const by = p.y + c.dy;
      const x0 = c.anchor === 'middle' ? bx - w / 2 : c.anchor === 'end' ? bx - w : bx;
      const box = { x0, y0: by - fh * 0.85, x1: x0 + w, y1: by + fh * 0.3 };
      if (box.x0 < 4 || box.x1 > W - 4 || box.y0 < 4 || box.y1 > H - 4) continue;
      if (overlaps(box)) continue;
      labels.set(n.id, { x: bx, y: by, w, fs, anchor: c.anchor, text });
      placedBoxes.push(box);
      break;
    }
  }

  const weights = network.edges.map((e) => e.weight ?? 0);
  const maxW = Math.max(1e-9, ...weights);
  return { pos, labels, max, maxW, sorted };
}

/* ------------------------------------------------------------------ */

export default function KeywordGraph({ network }: { network?: KeywordNetwork }) {
  const { theme } = useTheme();
  const pal = PALETTES[theme];
  const [hover, setHover] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string | null>(null);

  const layout = useMemo(() => layoutGraph(network!), [network]);
  const activeId = hover ?? pinned;
  const connectedIds = useMemo(() => {
    const set = new Set<string>();
    if (!activeId || !network) return set;
    set.add(activeId);
    for (const e of network.edges) {
      if (e.source === activeId) set.add(e.target);
      if (e.target === activeId) set.add(e.source);
    }
    return set;
  }, [activeId, network]);
  const activePos = activeId ? layout?.pos.get(activeId) : undefined;
  const activeNode = activeId ? network?.nodes.find((n) => n.id === activeId) : undefined;
  const activeRank = activeId
    ? (layout?.sorted.findIndex((n) => n.id === activeId) ?? -1) + 1
    : 0;

  const ranked = useMemo(() => {
    if (!layout || !network) return [];
    return layout.sorted.slice(0, 10).map((n) => ({
      id: n.id,
      label: n.label || n.id,
      score: network.pagerank?.[n.id] ?? 0,
      max: layout.max,
    }));
  }, [layout, network]);

  if (!layout || !network) {
    return (
      <Panel title="Keyword network">
        <EmptyNote
          title="No keyword graph yet"
          hint="The deterministic keyword engine builds a co-occurrence graph from SEO keywords + trend terms and ranks it with PageRank — zero LLM involved."
        />
      </Panel>
    );
  }

  return (
    <Panel
      title="Keyword network"
      right={
        <span className="inline-flex items-center gap-2">
          <span className="hidden font-mono text-[11px] tabular-nums text-zinc-600 dark:text-zinc-500 sm:inline">
            {network.nodes.length} nodes · {network.edges.length} edges
          </span>
          <span className="rounded-full border border-slate-400/30 bg-slate-400/10 px-2 py-0.5 text-[10px] font-bold text-slate-700 dark:text-slate-300">
            ∅ LLM · PageRank
          </span>
        </span>
      }
    >
      <div className="relative">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="mx-auto max-h-80 w-full sm:max-h-[380px]"
          role="img"
          aria-label="Keyword PageRank network"
          onClick={(e) => {
            if (e.target === e.currentTarget) setPinned(null);
          }}
        >
          <defs>
            <radialGradient id="kw-node" cx="35%" cy="30%" r="80%">
              <stop offset="0%" stopColor="#c2d4c6" />
              <stop offset="100%" stopColor="#6f8d7b" />
            </radialGradient>
          </defs>

          {/* edges */}
          {network.edges.map((e, i) => {
            const a = layout.pos.get(e.source);
            const b = layout.pos.get(e.target);
            if (!a || !b) return null;
            const w = (e.weight ?? 0) / layout.maxW;
            const hot =
              activeId != null && (e.source === activeId || e.target === activeId);
            return (
              <line
                key={i}
                x1={a.x}
                y1={a.y}
                x2={b.x}
                y2={b.y}
                stroke={pal.edge}
                strokeWidth={0.7 + 1.8 * w + (hot ? 0.8 : 0)}
                opacity={0.1 + 0.3 * w + (hot ? 0.35 : 0)}
              />
            );
          })}

          {/* nodes */}
          {layout.sorted.map((n) => {
            const p = layout.pos.get(n.id)!;
            const isActive = activeId === n.id;
            const isConnected = connectedIds.has(n.id);
            const isTop = layout.sorted.indexOf(n) < 3;
            return (
              <g
                key={n.id}
                tabIndex={0}
                role="button"
                aria-label={`${n.label || n.id}, PageRank ${p.score.toFixed(4)}`}
                onMouseEnter={() => setHover(n.id)}
                onMouseLeave={() => setHover(null)}
                onFocus={() => setHover(n.id)}
                onBlur={() => setHover(null)}
                onClick={(e) => {
                  e.stopPropagation();
                  setPinned(pinned === n.id ? null : n.id);
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    setPinned(pinned === n.id ? null : n.id);
                  }
                }}
                className="cursor-pointer outline-none"
                style={{ opacity: activeId && !isConnected ? 0.28 : 1, transition: 'opacity 150ms ease-out' }}
              >
                {isTop && !isActive && (
                  <circle cx={p.x} cy={p.y} r={p.r + 7} fill={pal.edge} opacity={0.1} />
                )}
                <circle
                  cx={p.x}
                  cy={p.y}
                  r={p.r + (isActive ? 3 : 0)}
                  fill="url(#kw-node)"
                  fillOpacity={isActive ? 1 : 0.5 + 0.42 * (p.score / layout.max)}
                  stroke={isActive ? pal.hoverRing : pal.hairline}
                  strokeWidth={isActive ? 1.8 : 1}
                />
              </g>
            );
          })}

          {/* labels — placed to avoid overlap, haloed for legibility */}
          {[...layout.labels.entries()].map(([id, l]) => {
            const isActive = activeId === id;
            return (
              <text
                key={id}
                x={l.x}
                y={l.y}
                textAnchor={l.anchor}
                fontSize={l.fs}
                fontWeight={isActive ? 700 : l.fs >= 12 ? 600 : 500}
                fill={isActive ? '#ffffff' : pal.label}
                stroke={pal.labelHalo}
                strokeWidth={3.5}
                strokeLinejoin="round"
                paintOrder="stroke"
                opacity={activeId && !isActive ? 0.45 : 1}
                pointerEvents="none"
                style={{ transition: 'opacity 150ms ease-out' }}
              >
                {l.text}
              </text>
            );
          })}
        </svg>

        {/* floating detail tooltip near the active node */}
        {activePos && activeNode && (
          <div
            className={cx(
              'pointer-events-none absolute z-10 w-52 -translate-x-1/2 rounded-xl border px-3 py-2 backdrop-blur-xl',
              pal.tooltip,
              activePos.y < 110 ? 'translate-y-4' : '-translate-y-[calc(100%+16px)]',
            )}
            style={{
              left: `${Math.min(88, Math.max(12, (activePos.x / W) * 100))}%`,
              top: `${(activePos.y / H) * 100}%`,
            }}
            role="status"
          >
            <p className="truncate text-[13px] font-semibold text-zinc-900 dark:text-zinc-100">
              {activeNode.label || activeNode.id}
            </p>
            <p className="mt-0.5 font-mono text-[11px] tabular-nums text-zinc-600 dark:text-zinc-400">
              #{activeRank} of {network.nodes.length} · PR {activePos.score.toFixed(4)}
            </p>
            <p className="font-mono text-[11px] tabular-nums text-zinc-600 dark:text-zinc-400">
              {activePos.degree} co-occurrence {activePos.degree === 1 ? 'link' : 'links'}
              {pinned === activeId ? ' · pinned' : ''}
            </p>
          </div>
        )}
      </div>

      {/* legend */}
      <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-[10px] text-zinc-600 dark:text-zinc-500">
        <span className="inline-flex items-center gap-1.5">
          <svg width="18" height="12" aria-hidden>
            <circle cx="5" cy="6" r="3" fill="url(#kw-node)" opacity="0.7" />
            <circle cx="13" cy="6" r="5" fill="url(#kw-node)" opacity="0.9" />
          </svg>
          node size = PageRank
        </span>
        <span className="inline-flex items-center gap-1.5">
          <svg width="18" height="12" aria-hidden>
            <line x1="1" y1="6" x2="17" y2="6" stroke={pal.edge} strokeWidth="1.5" opacity="0.6" />
          </svg>
          edge = co-occurrence strength
        </span>
        <span>labels: top {Math.min(MAX_LABELS, layout.sorted.length)}, placed to avoid overlap</span>
        <span className="ml-auto hidden sm:inline">hover or Tab to inspect · click to pin</span>
      </div>

      {/* ranked list — hovering a row highlights the node above */}
      <div className="mt-3 divide-y divide-zinc-200 dark:divide-white/[0.06] border-t border-zinc-200 dark:border-white/[0.06]">
        {ranked.map((r, i) => (
          <button
            key={r.id}
            type="button"
            onMouseEnter={() => setHover(r.id)}
            onMouseLeave={() => setHover(null)}
            onFocus={() => setHover(r.id)}
            onBlur={() => setHover(null)}
            onClick={() => setPinned(pinned === r.id ? null : r.id)}
            className={cx(
              'flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-left text-[11px] transition-colors',
              'hover:bg-zinc-100/80 dark:hover:bg-white/[0.04] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400/60',
              activeId === r.id && 'bg-emerald-500/10 ring-1 ring-emerald-500/25 dark:bg-emerald-500/15',
            )}
          >
            <span className="w-5 shrink-0 font-mono tabular-nums text-zinc-500">
              {i + 1}
            </span>
            <span className="w-40 shrink-0 truncate font-mono text-zinc-700 dark:text-zinc-200 sm:w-64">
              {r.label}
            </span>
            <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-zinc-200/80 dark:bg-white/[0.08]">
              <span
                className="block h-full rounded-full bg-emerald-500/80 dark:bg-emerald-400/75"
                style={{ width: `${Math.max(4, (r.score / r.max) * 100)}%` }}
              />
            </span>
            <span className="w-16 shrink-0 text-right font-mono tabular-nums text-zinc-600 dark:text-zinc-500">
              {r.score.toFixed(4)}
            </span>
          </button>
        ))}
      </div>
    </Panel>
  );
}

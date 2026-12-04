const AXES = [
  { key: 'tone_compliance', label: 'Tone' },
  { key: 'claim_accuracy', label: 'Claims' },
  { key: 'cta_presence', label: 'CTA' },
  { key: 'platform_fit', label: 'Platform' },
  { key: 'voice_alignment', label: 'Voice' },
];

export interface RadarSeries {
  version: number;
  scores: Record<string, number>;
}

const SIZE = 116;
const CENTER = SIZE / 2;
const RADIUS = 42;

function point(value: number, index: number): [number, number] {
  const v = Math.max(0, Math.min(100, value || 0));
  const angle = -Math.PI / 2 + (index * 2 * Math.PI) / AXES.length;
  const r = (v / 100) * RADIUS;
  return [CENTER + r * Math.cos(angle), CENTER + r * Math.sin(angle)];
}

function polygonFor(scores: Record<string, number>): string {
  return AXES.map((a, i) => point(scores[a.key], i).join(',')).join(' ');
}

function ringPath(frac: number): string {
  return AXES.map((_, i) => point(frac * 100, i).join(',')).join(' ');
}

/**
 * Compact 5-axis radar of the critic's rubric scores. When an asset has
 * multiple scored versions, all are overlaid (oldest first, latest on top)
 * so v1 → v2 improvement reads at a glance.
 */
export default function RadarChart({ series }: { series: RadarSeries[] }) {
  const ordered = [...series].sort((a, b) => a.version - b.version);
  const latest = ordered[ordered.length - 1];

  return (
    <div className="flex items-center gap-2">
      <svg
        width={SIZE}
        height={SIZE}
        viewBox={`0 0 ${SIZE} ${SIZE}`}
        role="img"
        aria-label={`Rubric radar: ${AXES.map(
          (a) => `${a.label} ${Math.round(latest.scores[a.key] ?? 0)}`,
        ).join(', ')}`}
        className="shrink-0"
      >
        {/* grid rings */}
        {[0.25, 0.5, 0.75, 1].map((f) => (
          <polygon
            key={f}
            points={ringPath(f)}
            fill="none"
            stroke="currentColor"
            strokeOpacity={0.14}
            strokeWidth={1}
            className="text-zinc-600 dark:text-zinc-500"
          />
        ))}
        {/* spokes + labels */}
        {AXES.map((a, i) => {
          const [x, y] = point(100, i);
          const [lx, ly] = point(128, i);
          return (
            <g key={a.key}>
              <line
                x1={CENTER}
                y1={CENTER}
                x2={x}
                y2={y}
                stroke="currentColor"
                strokeOpacity={0.14}
                strokeWidth={1}
                className="text-zinc-600 dark:text-zinc-500"
              />
              <text
                x={lx}
                y={ly}
                textAnchor="middle"
                dominantBaseline="central"
                fontSize={7.5}
                fill="currentColor"
                className="fill-zinc-500 uppercase"
                style={{ letterSpacing: '0.04em' }}
              >
                {a.label}
              </text>
            </g>
          );
        })}
        {/* score polygons: oldest first, latest on top */}
        {ordered.map((s, si) => {
          const isLatest = si === ordered.length - 1;
          return (
            <polygon
              key={s.version}
              points={polygonFor(s.scores)}
              fill={isLatest ? '#8ba895' : '#d97706'}
              fillOpacity={isLatest ? 0.22 : 0.1}
              stroke={isLatest ? '#8ba895' : '#d97706'}
              strokeOpacity={isLatest ? 0.9 : 0.55}
              strokeWidth={isLatest ? 1.6 : 1.1}
              strokeDasharray={isLatest ? undefined : '3 2'}
            />
          );
        })}
      </svg>
      {ordered.length > 1 && (
        <div className="flex flex-col gap-1 text-[10px] text-zinc-600 dark:text-zinc-500">
          {ordered.map((s, si) => (
            <span key={s.version} className="flex items-center gap-1.5">
              <span
                className="inline-block h-2 w-2 rounded-full"
                style={{
                  backgroundColor: si === ordered.length - 1 ? '#8ba895' : '#d97706',
                }}
              />
              v{s.version}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

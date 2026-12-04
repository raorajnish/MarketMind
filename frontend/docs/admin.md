# Admin Console — panel inventory

Route: `/run/:id/admin` → `src/pages/Admin.tsx` (dark "mission control" theme, zinc-950).

## Panels (`src/components/admin/`)

| File | Panel | What it shows |
|---|---|---|
| `ExecGraph.tsx` | Execution graph | SVG DAG of the 10 pipeline nodes in 6 lanes (INTEL → CREATE → OPTIMIZE → JUDGE → LOCALIZE → DELIVER). Node state (queued/active/done/failed) derived from events; active nodes pulse; deterministic nodes carry the `∅ LLM` badge; click selects a node for the inspector. |
| `EventLog.tsx` | Event log | Auto-scrolling SSE feed (follows tail, toggleable), filterable by node, human-readable per-type summaries, timestamps, live/demo mode badges. Caps render at last 300 events. |
| `AgentInspector.tsx` | Agent inspector | For the selected node: state, system prompt (or an honest "not exposed" note), input slice summary (only what that agent was allowed to read), latest output (pretty JSON), model / tokens / latency / prompt hash, mode badge. |
| `CritiqueMatrix.tsx` | Critique matrix | Table: one row per asset (latest critique version), 5 rubric columns (Tone, Claims, CTA, Platform, Voice) color-coded ≥75 emerald / 60–74 amber / <60 rose, verdict badge column. |
| `DiffView.tsx` | Before/after diff | For assets with >1 version: asset + version-pair selectors, side-by-side line diff (vendored LCS in `diffUtil.ts`), changed lines highlighted (red removed / green added). |
| `KeywordGraph.tsx` | Keyword network | Node-link SVG of `keyword_network`; node radius ∝ √PageRank; golden-angle deterministic layout; hover readout with exact PR score; top-10 ranked list with bars. Badged `∅ LLM · PageRank`. |
| `TimingGrid.tsx` | 30-day timing grid | Region tabs (IN/US via Tabs primitive), Monday-first 30-day calendar, cells colored by platform dots, click a day for the scheduled rows (platform, asset, slot, weight bar, rationale). |
| `MemoryPanel.tsx` | Vector memory | Brand docs + critique history from `snapshot.memory` when present; otherwise an honest empty state describing what will appear. |
| `nodes.ts` | shared | `NODES` defs (pipeline order + deterministic flags), `deriveNodeStates(events)`, `deriveMode(events)`, `nodeLabel()`. |
| `diffUtil.ts` | shared | `diffLines()` (LCS line diff) + `contentToString()`. |
| `ui.tsx` | shared | `Panel` shell, `ModeBadge`, `EmptyNote`, `KeyValue`. |

## Event → UI mapping

| Backend event | UI effect |
|---|---|
| `run_started` | log row; header status via snapshot refetch |
| `node_started` / `llm_called` | graph node → active (pulsing); log row with model/tokens/prompt hash |
| `node_completed` / `deterministic_computed` / `artifact_written` | graph node → done (edge lights up); log row with latency/summary |
| `critique_scored` | **optimistically merged** into the matrix (no refetch wait) + log row; matrix shows live scores |
| `run_completed` | triggers `refetch()` of the full snapshot (assets, grids, final critiques) |
| `run_failed` | active nodes → failed; error log row |

`Admin.tsx` owns: `events` (accumulated, capped at 500), `liveCritiques` (optimistic merge), `selectedNode`, `selectedAssetId`, snapshot via `useCampaignSnapshot`, SSE via `useCampaignEvents`, header (status badge, mode badge, connected indicator, refetch).

## Contract assumptions made (verified against landed foundation)

- UI primitives are **custom, not shadcn** (verified 2026-10-05 — initial shadcn-style usage was corrected):
  - `Badge`: variants `neutral|success|warning|danger|info|accent`, plus exported `statusBadge(status)` helper used for the run-status badge.
  - `Button`: variants `primary|secondary|ghost` (used `secondary` for header actions).
  - `Tabs`: options-based segmented control — `{options: {value,label}[], value, onChange, ariaLabel}` (NOT Radix-style TabsList/Trigger).
  - `Card`/`Skeleton`: `{tone?, className?, children?}` — dark tone defaults already match the mission-control theme, so no bg/border overrides.
  - `EmptyState`/`Stat` intentionally not used (custom `EmptyNote` instead).
- `useParams<{id}>()` from `react-router-dom` provides the run id.
- `CampaignSnapshot` has no guaranteed `memory` field — read defensively via local cast; honest empty state otherwise.
- `snapshot.status` treated as an opaque string; common values mapped to badge colors.
- `RunEvent.ts` accepted as string or epoch (parsed with `new Date()`).
- Critic rubric keys assumed exactly: `tone_compliance, claim_accuracy, cta_presence, platform_fit, voice_alignment`.
- Asset versions for the diff view: same `id`, increasing `version`.
- `npm run build` / TS config owned by the foundation agent — TSX written type-clean against the contracts (`import type` throughout).

# Frontend Foundation

Owner: foundation agent (shell, design system, API layer, hooks, Home, Client preview).
The admin console (`src/pages/Admin.tsx`, `src/components/admin/`) is built by a
parallel agent against the contracts defined here.

## Component tree

```
src/
├── main.tsx                 # React root, Inter font, index.css
├── App.tsx                  # BrowserRouter + ThemeManager + Header + Routes
├── index.css                # Tailwind directives, scrollbars, wa-wallpaper, hero-grid, ping-soft
├── vite-env.d.ts
├── api/
│   ├── types.ts             # ★ CONTRACT — Brief, RunSummary, Asset, Critique,
│   │                        #   KeywordNetwork, TimingRow, CampaignSnapshot, RunEvent
│   └── client.ts            # ★ CONTRACT — api.{createCampaign, getCampaign, getHistory, eventsUrl}
├── hooks/
│   └── useCampaign.ts       # ★ CONTRACT — useCampaignSnapshot, useCampaignEvents
├── lib/
│   └── cx.ts                # classnames joiner
├── components/
│   ├── ui/                  # design-system primitives (tone-aware: dark|light)
│   │   ├── Card, Badge (+statusBadge), Button, Skeleton,
│   │   ├── EmptyState, Tabs (segmented), Stat, icons, tone
│   └── layout/
│       └── Header.tsx       # brand mark + Admin/Client role Tabs on /run/:id/*
└── pages/
    ├── Home.tsx             # hero + brief form + how-it-works + run history (dark)
    ├── Client.tsx           # ★ client preview (light)
    └── Admin.tsx            # admin console (owned by admin agent, dark)
```

## Design tokens

Dual theme, no garish gradients, Inter everywhere.

| Surface | Background | Borders | Accent |
|---|---|---|---|
| Admin / Home (dark) | `zinc-950` page, `zinc-900/80` cards | `zinc-800` | emerald-400/500 |
| Client preview (light) | `zinc-50` page, `white` cards | `zinc-200` | indigo-600 |

- `ThemeManager` (in `App.tsx`) toggles the `dark` class on `<html>` per route:
  everything is dark except `/run/:id/client`.
- Body background is set imperatively to match (`#09090b` / `#fafafa`) to avoid
  flashes during route transitions.
- Primitives take `tone?: 'dark' | 'light'` (default `'dark'`) so the admin agent
  can reuse them in the dark console.
- Responsive: `max-w-7xl` containers, grids collapse `lg → sm → base`; verified
  targets are 1440px and 390px. Tables are avoided in favor of cards/lists on
  small screens.

## Hook behavior

- `useCampaignSnapshot(id)` → `{ data, loading, error, refetch }`.
  Fetches `GET /api/campaigns/:id` on mount/id change; `refetch` re-runs it.
- `useCampaignEvents(id, onEvent)` → `{ connected }`.
  Opens `EventSource(api.eventsUrl(id))`; on error closes and retries every 3s
  (fixed backoff). `onEvent` is held in a ref so callers can pass inline
  callbacks without re-subscribing. Full cleanup on unmount/id change.
- Both hooks are used by `Client.tsx`; the admin console should reuse them
  rather than reimplementing SSE.

## API contract (backend must match)

- `POST /api/campaigns` `{product_name, description, target_audience, tone_hints, launch_window}` → `{run_id, status}`
- `GET /api/campaigns/:id/events` — SSE (`text/event-stream`), replays history on connect
- `GET /api/campaigns/:id` → `CampaignSnapshot`
- `GET /api/campaigns` → `RunSummary[]`
- Base URL from `VITE_API_URL` (default `http://localhost:8000`).
- Event envelope: `{ type, run_id, ts, node?, mode: 'live'|'demo', data }`.

## Admin-agent integration — COMPLETE

The admin console has landed (`src/pages/Admin.tsx` + `src/components/admin/*`).
`src/App.tsx` now lazy-loads it at `/run/:id/admin` with a dark skeleton
fallback; the temporary `AdminPlaceholder.tsx` has been removed.
Shared surface the admin console codes against: `api/types.ts`,
`api/client.ts`, `hooks/useCampaign.ts`, `components/ui/*` (`tone="dark"`),
`components/layout/Header.tsx` (role toggle already wired).

## Client preview notes (`Client.tsx`)

- Region tabs (`IN`/`US`) filter `timing_grid` by exact region and `assets` by
  `!asset.region || asset.region === region` (global assets show in both).
- Asset renderers are defensive: `content` is `any`, matched by lowercase
  `type` substring (`video`, `whatsapp`, `instagram|linkedin|social|post`,
  `blog|article`, `tone|guideline|voice`, `summary`).
- Missing sections after load are skipped (not crashed); a fully empty asset
  list shows an EmptyState pointing at the admin console.
- Keyword highlights use Tremor `BarList` over `keyword_network.pagerank`.
- WhatsApp preview is a phone mockup (dark wallpaper, white business bubble).

# MarketMind AI — Frontend

React + Vite + TypeScript + TailwindCSS + Tremor dashboard for the Autonomous AI
Creative, Marketing & MarketMind AI (hackathon build).

- `/` — campaign brief form + run history (dark)
- `/run/:id/admin` — observability console (dark; built by parallel agent)
- `/run/:id/client` — client-ready campaign preview (light)

## Prerequisites

- Node 20+
- Backend running (default `http://localhost:8000`, see `../backend`)

## Setup

```bash
cd frontend
npm install
```

## Configure

```bash
# .env (optional)
VITE_API_URL=http://localhost:8000
```

## Run

```bash
npm run dev      # dev server with HMR
npm run build    # typecheck + production build → dist/
npm run preview  # serve the production build locally
```

## Structure

```
src/
  api/        types + fetch client + SSE URL builder (shared contract)
  hooks/      useCampaignSnapshot / useCampaignEvents (SSE, auto-reconnect)
  components/
    ui/       Card, Badge, Button, Skeleton, EmptyState, Tabs, Stat, icons
    layout/   Header (brand + Admin/Client role toggle)
  pages/      Home, Client, AdminPlaceholder (→ replaced by Admin.tsx)
docs/
  foundation.md   component tree, design tokens, hook behavior, integration notes
```

## Notes

- Dual theme: dark mission-control for ops surfaces, clean light theme for the
  client preview. The `dark` class on `<html>` is toggled per route in `App.tsx`.
- No secrets in this repo. API keys live in the backend only.
- The admin console (`src/pages/Admin.tsx`) is lazy-loaded at `/run/:id/admin`.

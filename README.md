# MarketMind AI — Autonomous AI Creative, Marketing & Campaign Platform

A multi-agent system that turns a single product brief into a full localized
marketing campaign. **8 specialized agents** (LangGraph) — market intel, brand
architect, video director, social copywriter, SEO strategist, critic,
localization specialist, account manager — plus **2 zero-LLM deterministic
engines** (PageRank keyword network, 30-day timing optimizer) and a
**critic review loop** that rejects and rewrites weak assets automatically.

Every run is fully observable: live execution graph, streaming event log,
per-agent inspector, critique matrix, and a client-facing deliverables view.

## Prerequisites

- **Python 3.12+** (`python3 --version`)
- **Node.js 20+** and npm (`node --version`)
- No API keys required — the pipeline runs in **demo mode** on canned
  VedaGlow outputs until you add keys.

## Zero-to-running (one script each)

```bash
bash setup_backend.sh            # venv + deps + tests
bash setup_backend.sh --serve    # ...and boot the API on :8000

bash setup_frontend.sh           # npm install + production build
bash setup_frontend.sh --dev     # ...or start the dev server on :5173
```

The manual steps below are what the scripts automate.

## 1. Backend setup

```bash
cd campaign-engine

# create the virtualenv and install dependencies
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt

# sanity check — expect all green
.venv/bin/python -m pytest backend/tests/ -q
```

### Run the backend

```bash
cd campaign-engine

# IMPORTANT: sanitize no_proxy first — httpx 0.28.1 crashes on bracketed
# IPv6 entries (e.g. [::1]) with `InvalidURL: Invalid port`
export no_proxy="$(echo "$no_proxy" | tr ',' '\n' | grep -v '\[' | paste -sd,)"

.venv/bin/python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```

Health check: `curl http://127.0.0.1:8000/health` → `{"status":"ok"}`.

## 2. Frontend setup

```bash
cd campaign-engine/frontend
npm install

# dev server with hot reload (defaults to API at http://localhost:8000)
npm run dev
# → http://localhost:5173
```

If the backend runs elsewhere:

```bash
VITE_API_URL=http://<host>:8000 npm run dev
```

Production build: `npm run build` (outputs to `frontend/dist/`).

## 3. Credentials (LLM keys)

You have **two** ways to go live. Without either, every run executes in
**demo mode** — the full pipeline still runs, events are badged
`mode: "demo"`, and the deterministic engines always compute for real.

**Option A — Settings page (recommended).** Open the dashboard → **Settings**.
Add one or more providers (OpenAI/ChatGPT, Gemini, Groq): paste the API key
(masked, stored server-side in `backend/data/settings.json`, never logged),
pick a model per provider (live model list is fetched from the provider when
a key is saved), set a global default, and optionally override the model
per agent (e.g. critic on Gemini, copywriters on Groq). Use **Test connection**
to verify before launching.

**Option B — environment variables** (single provider, whole pipeline):

```bash
export LLM_API_KEY="gsk_..."
export LLM_BASE_URL="https://api.groq.com/openai/v1"   # OpenAI-compatible base
export LLM_MODEL="openai/gpt-oss-120b"
```

Notes:
- Keys are **never** committed — `backend/data/settings.json` is git-ignored
  and excluded from distributions. Copy
  `backend/data/settings.example.json` → `settings.json` as a starting template.
- The event stream records model name, latency and retries per LLM call —
  never the key.

## 4. Run a campaign

**Via the UI:** open `http://localhost:5173`, fill the brief on the home page,
hit Generate, then watch the **Admin** (mission control) view. The **Client**
view shows the finished deliverables.

**Via the API:**

```bash
# submit the VedaGlow brief
curl -s -X POST http://127.0.0.1:8000/api/campaigns \
  -H 'Content-Type: application/json' \
  -d '{"product_name":"VedaGlow Kumkumadi Face Oil",
       \"description\":\"Ayurvedic luxury kumkumadi face oil for radiant skin, D2C launch\",
       \"target_audience\":\"Women 25-44, premium skincare buyers\",
       \"tone_hints\":\"calm, ritualistic, luxurious\"}'

# watch events live (SSE)        → GET /api/campaigns/{id}/events
# full snapshot (assets, critiques, timing grid) → GET /api/campaigns/{id}
```

Or run the scripted end-to-end demo (boots server, posts brief, waits):

```bash
bash backend/scripts/run_demo.sh
```

## Project layout

```
campaign-engine/
  backend/
    api/main.py            FastAPI app, background runner, SSE streaming
    agents/                the 8 agent nodes (system prompts in prompts/)
    orchestrator/runner.py LangGraph pipeline
    deterministic/         PageRank keywords + timing optimizer (zero LLM)
    db/store.py            SQLite persistence (runs + events)
    config.py              settings store, provider registry, live-mode check
    tests/                 pytest suite (hermetic — no keys needed)
    scripts/run_demo.sh    scripted end-to-end demo
    data/                  settings.json + campaigns.db (created at runtime;
                           never shipped)
  frontend/
    src/                   React + Vite + Tailwind
    docs/apple-hig.md      Apple HIG notes the UI polish follows
  demo/                    pitch decks, poster, DEMO_RUNBOOK.md
```

## Ports

| Service  | Default               |
|----------|-----------------------|
| Backend  | `http://127.0.0.1:8000` |
| Frontend | `http://localhost:5173` |

## Troubleshooting

- **`InvalidURL: Invalid port: ':1]'` on boot** → sanitize `no_proxy` as
  shown above before launching.
- **Frontend can't reach backend** → check the backend is on `:8000`, or set
  `VITE_API_URL`.
- **429 / rate limits mid-run** → the LLM layer retries with backoff
  (2s/4s/8s, honors `Retry-After`). Spread agents across providers in
  Settings to stay under per-key limits.
- **Fresh start** → stop the backend, delete `backend/data/campaigns.db`,
  reboot. Runs and events are re-created on demand.

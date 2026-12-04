# MarketMind AI — Backend

FastAPI + SQLite backend for the Autonomous AI Creative, Marketing & Campaign
Engine hackathon project. Owns the API, event streaming, persistence,
deterministic computation engines, and tests. The agent graph/prompts live in
`agents/`, `prompts/` and `orchestrator/` (built in parallel by a second agent).

## Quickstart

```bash
cd ~/workspace/campaign-engine
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt

# run tests
backend/.venv/bin/python -m pytest backend/tests/ -q

# boot the API (from the repo root so `backend` is importable)
backend/.venv/bin/python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000

# end-to-end demo (boots server, posts VedaGlow brief, waits for completion)
bash backend/scripts/run_demo.sh
```

On Windows, use PowerShell from the project root:

```powershell
python -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend\.venv\Scripts\python.exe -m pytest backend\tests -q
.\backend\.venv\Scripts\python.exe -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000
```

Restart any running backend after updating its dependencies. The requirements
pin the OpenTelemetry logging API version used by FastAPI.

## Workspace access

The loopback development server permits local access. To deploy a shared
workspace, set `MARKETMIND_ADMIN_TOKEN` to a randomly generated secret and
serve the frontend and API over the same HTTPS origin. Set `MARKETMIND_ORIGINS`
to the permitted frontend origins, separated by commas. Build the frontend
with an empty `VITE_API_URL` for same-origin API requests. Only share links
and their published media are available without workspace sign-in.

If the workspace uses the Settings key vault, provide a separate
`MARKETMIND_VAULT_KEY` from your deployment secret manager. Generate it with
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
Keep this key outside the repository and retain it across restarts. On startup,
existing plaintext credentials in the settings file are migrated to encrypted
values. Provider credentials injected through environment variables can be
used without saving them in the vault.

Run one backend worker with a given SQLite database. On restart, it marks
unfinished runs as failed so they can be submitted again.

## Demo mode vs live mode

No LLM keys are needed to run the full pipeline. If `LLM_API_KEY` is unset,
every agent runs in **demo mode** (`"mode": "demo"` on all events) using
high-quality canned VedaGlow outputs; the deterministic engines always run
for real. Set `LLM_API_KEY` (and `LLM_BASE_URL`, `LLM_MODEL`) to go live —
the same code path calls the real OpenAI-compatible API.

Until `backend/orchestrator/runner.py` lands (built in parallel), the API
serves the clearly-labeled scaffold in `observability/demo_events.py`. The
real `run_campaign(brief)` takes precedence automatically once importable.

## API

| Method | Path | Description |
|---|---|---|
| POST | `/api/campaigns` | Submit brief → `{run_id, status}`; run starts as background task |
| GET | `/api/campaigns/{id}/events` | SSE `text/event-stream`; replays history, then live-tails |
| GET | `/api/campaigns/{id}` | Full snapshot `{brief, assets[], critiques[], keyword_network, timing_grid[], escalations[], status}` |
| GET | `/api/campaigns` | Run history |
| GET | `/health` | Liveness |

CORS is open (`*`) for the hackathon demo.

## Layout

```
backend/
  api/main.py              FastAPI app, background runner, SSE
  observability/bus.py     in-memory pub/sub (runner -> SSE clients)
  observability/demo_events.py  VedaGlow demo scaffold (temporary)
  db/store.py              SQLite: runs + events tables, snapshot reassembly
  deterministic/keywords.py  PageRank keyword network (zero LLM)
  deterministic/timing.py    30-day timing grid (zero LLM)
  tests/                   pytest suite (demo-mode, no keys needed)
  scripts/run_demo.sh      boot + VedaGlow brief + wait for completion
  ARCHITECTURE.md          full backend architecture doc
```

SQLite file: `backend/data/campaigns.db` (override with `CAMPAIGN_DB`).
No secrets are stored in the repo — keys come from env vars only.

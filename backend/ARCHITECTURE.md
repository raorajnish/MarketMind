# MarketMind AI — Backend Architecture

## 1. Overview

The backend is the execution and observability substrate of the Autonomous AI
Creative, Marketing & MarketMind AI. It owns:

- the **HTTP API** (FastAPI) — campaign intake, run control, snapshots
- the **event pipeline** — every agent action becomes a structured event,
  persisted to SQLite and streamed live to the dashboard over SSE
- the **deterministic computation layer** — pure-algorithmic keyword and
  timing engines with a hard zero-LLM guarantee
- the **test suite** that proves the above

It does **not** own the agents themselves: `agents/` (the 8 agent node
implementations + prompts), `prompts/` (versioned system prompts) and
`orchestrator/` (the LangGraph graph + `run_campaign`) are built in parallel
by a second agent — see §8 for the contract between the two halves.

```
                        ┌─────────────────────────────┐
                        │   React dashboard (other    │
                        │   agent)  ── SSE ──►        │
                        └──────────────┬──────────────┘
                                       │  REST + SSE
┌──────────────────────────────────────▼──────────────────────────────┐
│ BACKEND (this repo)                                                  │
│  api/main.py ──► background task ──► run_campaign(brief) ──► events  │
│       │                                        │                     │
│       │                              ┌─────────▼─────────┐           │
│       │                              │ orchestrator/     │ (other    │
│       │                              │ agents/ prompts/  │  agent)   │
│       │                              └─────────┬─────────┘           │
│       ▼                                        │ events              │
│  observability/bus.py ◄────────────────────────┘                     │
│       │  ┌──────────────────┐                                        │
│       └──► db/store.py      │  SQLite: runs + events                  │
│            (snapshot cache  │  snapshot = run_completed payload,      │
│             + reassembly)    │  else reassembled from event stream    │
│                                                                      │
│  deterministic/keywords.py ── PageRank keyword network (zero LLM)    │
│  deterministic/timing.py   ── 30-day timing grid (zero LLM)          │
└──────────────────────────────────────────────────────────────────────┘
```

## 2. Runtime flow of one campaign run

1. `POST /api/campaigns` validates the brief (Pydantic), inserts a `runs` row
   (`status=queued`), and fires `_execute_run` as an `asyncio` background task.
2. `_execute_run` resolves the runner via `_get_runner()`: it prefers
   `backend.orchestrator.runner.run_campaign` and falls back to the
   clearly-labeled demo scaffold (`observability/demo_events.py`) only when
   the real runner is not importable. Mode is `live` iff `LLM_API_KEY` is set,
   else `demo`.
3. Every event yielded by the runner is **backfilled** (`run_id`, `ts`, `mode`)
   if the runner omitted any field, **persisted** to the `events` table, and
   **published** on the `EventBus` under the run_id.
4. `run_completed` carries `data.snapshot` — the authoritative final state —
   which is cached in `runs.snapshot_json` and flips status to `completed`.
   Any uncaught exception synthesizes a `run_failed` event so no run hangs in
   `running` forever.
5. `GET /api/campaigns/{id}/events` (SSE) replays all persisted events in
   order, then — if the run is still active — live-tails the bus until
   `run_completed`/`run_failed`, with `: ping` keep-alives every 20s and
   proper unsubscription on client disconnect.
6. `GET /api/campaigns/{id}` returns the cached snapshot, or — for
   in-progress runs — a best-effort reassembly from the event stream
   (assets from `artifact_written`, critiques from `critique_scored`,
   keyword/timing payloads from `deterministic_computed`).

## 3. Event schema (shared contract)

```json
{"type": "node_started", "run_id": "abc123", "ts": "2026-10-05T19:00:00+00:00",
 "node": "critic", "mode": "demo", "data": {"attempt": 1}}
```

Types: `run_started`, `node_started`, `llm_called {model, prompt_hash}`,
`node_completed {output_summary, latency_ms}`, `artifact_written {kind, id}`,
`critique_scored {asset_id, version, scores, verdict}`,
`deterministic_computed {node, output_summary, output}`,
`run_completed {snapshot}`, `run_failed {error}`.

The dashboard's admin console is a pure function of this stream: the live
execution graph, event log, critique matrix, diff view and memory browser all
derive from these events. Nothing about agent internals leaks except through
events — which is what makes the "black box → glass box" story demonstrable.

## 4. Deterministic layer (the no-LLM proof)

`deterministic/` is a pure-algorithmic package. Guarantees:

- **No LLM imports**: `tests/test_no_llm_imports.py` AST-scans every module
  and fails on any import of `openai`, `anthropic`, `httpx`, `requests`,
  `aiohttp`, `urllib3`, `groq`, `cohere`, `litellm`, `langchain`, …
- **No network, no randomness**: outputs are fully reproducible from inputs.

**keywords.py — `build_keyword_network(keywords, trend_terms)`**
Token-overlap (Jaccard) similarity builds a weighted co-occurrence graph over
the deduplicated terms; isolates are attached to their best partner; then the
PageRank formula from the problem statement is applied via
`networkx.pagerank`:

    PR(u) = (1-d)/N + d * Σ PR(v)/L(v),  v ∈ B_u

Returns `{nodes[] (top-20, rank-ordered, with scores), edges[] (weighted),
pagerank{term: full-precision score}}`. Scores sum to 1.

**timing.py — `build_timing_grid(assets, regions, launch_window)`**
For each of 30 days from `launch_window`, each platform's best daypart slot
gets a weight:

    weight = base(platform, daypart) × weekend_factor × region_affinity
             × festival_boost(region, date)

Platforms: Instagram / LinkedIn / WhatsApp / Blog. Region-aware by design —
IN multiplies WhatsApp ×1.3 and boosts Diwali-window dates; US multiplies
LinkedIn ×1.15 / Blog ×1.1 and boosts the Black Friday window. Assets are
greedily assigned to their highest-weight free slot (one asset per
platform/day/region). Each row carries a human-readable `rationale` so the
dashboard can show *why* a slot was chosen — the "algorithmic, not vibes"
evidence.

## 5. Role segregation (how the backend enforces it)

The backend never sees agent internals — but the contract it offers makes
segregation checkable:

- Each agent node is invoked by the orchestrator with **only its declared
  input slice** (brief + brand doc + market snapshot + its own prior version
  + critique on redesign). The event stream records `llm_called` per node
  with a `prompt_hash`, so the dashboard can prove N distinct system prompts
  fired — not one prompt chain wearing 8 hats.
- Inter-agent "communication" is restricted to structured artifacts on the
  blackboard (`artifact_written`), never free-text agent-to-agent chat. The
  `events` table is the auditable communication log the admin console renders.

## 6. Demo mode

With no `LLM_API_KEY`, the pipeline runs end-to-end on the VedaGlow fixture
(a fictional D2C ayurvedic kumkumadi-oil brand): canned agent outputs flow
through the real graph machinery, the real event pipeline, and the REAL
deterministic engines. The demo is calibrated so the critic genuinely rejects
the v1 WhatsApp asset (flash-sale urgency vs the calm brand voice) and the
redesign loop produces an approved v2 — the observable critic loop, on demand.
Set `LLM_API_KEY`/`LLM_BASE_URL`/`LLM_MODEL` to switch the identical code path
to live LLMs.

## 7. Testing

- `test_no_llm_imports.py` — AST guardrail on `deterministic/`.
- `test_demo_run.py` — PageRank math (sums to 1, rank-ordered), timing grid
  (IN+US coverage, 30-day span, region affinity), bus pub/sub lifecycle, full
  API flow in demo mode (POST → background run → persisted events → SSE
  replay → snapshot; asserts ≥1 `revise` verdict), SSE replay correctness,
  brief validation, 404s, and — when `orchestrator/runner.py` exists — the
  real runner's event sequence.

Run: `backend/.venv/bin/python -m pytest backend/tests/ -q` (from repo root).

## 8. The other half: agents / orchestrator / prompts

Owned by the parallel agents/graph agent. Contract honored by this backend:

- `from backend.orchestrator.runner import run_campaign`
- `async def run_campaign(brief: dict) -> AsyncIterator[dict]` yielding the
  event schema from §3; the final `run_completed` event carries the full
  snapshot at `data.snapshot`.
- The graph imports `build_keyword_network` from
  `backend.deterministic.keywords` and `build_timing_grid` from
  `backend.deterministic.timing` with the exact signatures in §4.

> **Note (2026-10-05):** `docs/agents.md` (the agents/graph agent's design
> doc) had not landed when this was written. The agent roster, system prompts,
> graph edges and critic rubric it defines plug into the seams above without
> changes to this backend. If any event-shape detail differs, the API's
> defensive backfilling (§2) and snapshot reassembly (§2) tolerate it, and the
> discrepancy should be reconciled here.

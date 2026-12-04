# Demo Runbook — MarketMind AI (for 2026-10-06 showcase)

## Tonight: pre-demo setup (with Rajnish)

1. **Keys** — open the dashboard → Settings page → paste the Conduit/AgentRouter
   base URL + API key + model globally (or per-agent overrides, e.g. critic on
   Claude). Keys are masked and stored server-side. Alternative: export
   `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` in the shell before booting.
2. **Install & verify**
   ```bash
   cd ~/workspace/campaign-engine
   backend/.venv/bin/pip install -r backend/requirements.txt
   backend/.venv/bin/python -m pytest backend/tests/ -q
   ```
3. **Smoke run (live keys)** — boot backend, POST the VedaGlow brief, watch the
   admin console. Confirm the critic rejects ≥1 asset on first pass. If a live
   call fails, the run degrades gracefully — but for the demo, reliability beats
   realism: **decide tonight whether tomorrow runs live or in demo mode.**
   Recommendation: rehearse live once; demo in whichever was flawless.

## Tomorrow: boot order

```bash
# Terminal 1 — backend
cd ~/workspace/campaign-engine
backend/.venv/bin/python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — frontend (dev, with hot reload)
cd ~/workspace/campaign-engine/frontend
npm run dev        # → http://localhost:5173 (set VITE_API_URL if backend differs)
```
Open `http://localhost:5173` in a clean browser window, zoom 100%.

## Demo script (4 minutes)

**0:00–0:30 — The problem.** "Single-prompt marketing tools produce generic,
disconnected assets. This is 8 specialized agents with independent contexts,
two LLM-free deterministic engines, and a critic that rejects bad work —
all observable."

**0:30–1:00 — The brief.** Fill the VedaGlow brief on the home page, hit
Generate. Switch to the **Admin** view.

**1:00–2:00 — Watch it think.** Narrate the live execution graph: market intel
and brand architect in parallel → the three creators → the deterministic
engines (badge: zero LLM) → the critic. Read 2–3 `agent_action` lines aloud
from the event feed. This is the "black box, opened" moment.

**2:00–3:00 — The critic rejects.** Open the critique matrix. Point at the
rejected asset (WhatsApp v1): tone 42, taboo violated. Open the **diff view**:
before/after, red→green. "The system caught its own brand violation and
rewrote it — no human in the loop."

**3:00–3:40 — Deterministic proof.** Keyword graph: "PageRank, pure math, no
LLM — the import-guard test proves it." Timing grid: flip IN/US tabs —
"different festivals, different channels, different grid."

**3:40–4:00 — Client view.** Toggle to Client preview: "And this is what the
client sees — none of the machinery." Region toggle IN→US shows cultural
re-alignment, not just translation. Close on the Settings page: per-agent
models and prompt registry — "every agent is independently configured and
inspectable."

## Fallbacks (know them, hope not to need them)

- **LLM key fails mid-demo** → the pipeline keeps running; nodes are labeled
  live/demo per event. Rehearse the demo-mode run once so the narration works
  either way.
- **SSE hiccups** → the snapshot endpoint reconciles on reconnect; hit refetch.
- **Something hangs** → every run is persisted; restart the backend, history
  is intact at `/`.

## Judge Q&A cheat sheet

- *"Are the agents really separate?"* → Yes: one LangGraph node each, own
  system prompt (`prompts/*.v1.md`), own context window; they communicate only
  via typed artifacts through the orchestrator — see `docs/agents.md`.
- *"Prove the deterministic engines are LLM-free."* → Separate package +
  `tests/test_no_llm_imports.py` AST guardrail; dashboard badges them ∅ LLM.
- *"Does the critic actually reject?"* → Calibrated thresholds (≥75/60–74/<60),
  max 2 revisions then escalation; demo shows a genuine first-pass rejection.
- *"How do agents communicate?"* → Blackboard pattern: shared typed state,
  structured artifacts (BrandVoiceDoc, Asset, Critique) routed by graph edges;
  critiques staple to the asset and route back to the origin agent only.
- *Stack:* FastAPI + LangGraph + NetworkX + SQLite; React + Vite + Tailwind +
  Tremor; Tavily/pytrends for live trends; keys via env or Settings UI.

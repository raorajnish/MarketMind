# Agent Brain — Architecture Notes

> The "brain" of the Autonomous AI Creative, Marketing & MarketMind AI:
> 8 specialized LLM agents + 2 deterministic engines, orchestrated as an
> explicit LangGraph execution graph. This doc is judge-Q&A material.

## 1. The graph (orchestrator/graph.py)

```
START ─┬─► market_intel ────┐
       └─► brand_architect ──┴─► ┬─► video_director ──┐
                                 ├─► social_copywriter ┼─► keyword_graph_engine ─┐
                                 └─► seo_strategist ───┘                         ├─► critic ─┬─► redesign_router ─► fan-out to origin agent(s) ─► critic
                                                        timing_optimizer ───────┘            └─► localization_specialist ─► account_manager ─► END
```

- **Phases:** research (parallel) → brand constitution (parallel) → content (parallel)
  → deterministic layer (parallel) → critic gate → localization → packaging.
- **Critic gate:** conditional edge. Any `revise` verdict routes to `redesign_router`,
  which fans out (plain node-name routing, so the full state stays visible) to the
  **origin agent(s)** that own rejected assets, with critiques attached and
  `version+1`. Max 2 attempts per asset; a third failure becomes `escalate`
  (tier-2 path) instead of looping forever.
- After a redesign round, revised nodes route **directly** back to the critic
  (`phase == "redesign"`), skipping re-computation of the deterministic layer.

## 2. State schema (orchestrator/state.py, Pydantic)

`GraphState` is a Pydantic model with `Annotated` reducers so parallel nodes merge
cleanly: `assets` dedupes by `(id, version)` (last write wins), `critiques` appends,
`attempts` merges dicts, `redesign_targets` is last-wins. Domain objects
(`Brief`, `Asset`, `Critique`, `Scores`) are Pydantic models validated at the
boundaries; the final `run_completed` event carries a JSON snapshot of them.

## 3. Role segregation — how we prove the agents are real

The hackathon rules give **zero credit** to single-prompt chains masquerading as
multiple agents. Enforcement here is structural, not cosmetic:

1. **One node = one agent = one system prompt = one LLM call.** Each agent lives in
   `agents/<name>.py` with its versioned prompt in `prompts/<name>.v1.md`.
2. **Independent context windows.** Every module defines `build_input_<name>(state)`
   returning *only* that agent's declared slice:
   - `market_intel`, `brand_architect`: the brief, nothing else.
   - `video_director`, `social_copywriter`, `seo_strategist`: brief + brand doc + market snapshot
     (+ own prior asset version + critique, on redesign only).
   - `critic`: brand doc + draft assets only. Never agent internals.
   - `localization_specialist`: brand + approved assets only.
   - `account_manager`: finished work only (assets, critiques, network, grid).
   No agent ever sees another agent's full transcript or system prompt.
3. **Communication is structured, not chat.** Agents never talk to each other
   directly. They read/write typed artifacts (`MarketSnapshot`, `BrandVoiceDoc`,
   `Asset`, `Critique`) on the shared state blackboard; the orchestrator routes
   them via graph edges. On rejection, the `Critique` artifact is stapled to the
   asset and delivered to the origin agent alone.
4. **Observable proof.** Every node emits `llm_called {model, prompt_hash}` —
   the dashboard's agent inspector shows each agent's distinct prompt hash,
   model, input slice, and output. Different hashes = different minds.

## 4. The critic — calibration (agents/critic.py)

Rubric (weights): `overall = 0.30·tone + 0.25·claim + 0.15·cta + 0.15·platform + 0.15·voice`.
Thresholds: **≥75 approve · 60–74 revise · <60 revise-first-then-escalate.**

- **Live mode:** the LLM in `prompts/critic.v1.md` scores; any taboo violation caps
  tone_compliance at 45 by instruction.
- **Demo mode:** a genuine heuristic scorer runs the same rubric — it scans asset
  text against the brand's taboo regexes (discount-bait, anti-aging fear language,
  cure claims, fairness promises, chemophobia) and computes voice alignment from
  brand-vocabulary overlap. Nothing is hardcoded: the v1 WhatsApp notification
  ("FLASH SALE!!! … ERASE 10 YEARS…") trips two taboo categories and scores ~63
  → `revise` on the merits. Its v2 rewrite scores ~91 → `approve`.

## 5. Deterministic layer — the no-LLM proof

`keyword_graph_engine` and `timing_optimizer` are **pure functions**: no LLM client
is imported or reachable in their code path.

- Keyword engine: builds a keyword co-occurrence graph from the SEO keyword set +
  trend terms, then runs PageRank power iteration
  `PR(u) = (1-d)/N + d·Σ PR(v)/L(v)` with `d=0.85`.
- Timing optimizer: platform × daypart weight tables over a 30-day window, with
  region-aware cultural boosts (Diwali window for IN, Black Friday week for US);
  greedy max-weight slot assignment, one slot per platform-day.

The graph imports them from `backend.deterministic` (sibling agent's module);
until that lands, `orchestrator/_det_fallback.py` provides identical signatures.
Both emit `deterministic_computed` (never `llm_called`) and are badged
"deterministic · zero LLM" on the dashboard.

## 6. Per-agent LLM config (agents/llm.py)

At call time each agent resolves its config via
`backend.config.resolve_llm(agent_name)` (falls back to `LLM_BASE_URL` /
`LLM_API_KEY` / `LLM_MODEL` env when that module is absent). Different agents can
run different models (e.g. a stronger model for the critic). `llm_called` events
carry the resolved **model name only — never the key**. No key ⇒ that agent runs
in demo mode with canned outputs; the event stream stays honest via `mode`.

## 7. Observability — the event protocol (orchestrator/runner.py)

`run_campaign(brief)` is an async generator yielding, in order:
`run_started` → per node: `node_started`, 2–4 `agent_action` ("what the agent is
doing LIVE", present-tense), `llm_called`/`deterministic_computed`,
`artifact_written`, (`critique_scored` × assets for the critic), `node_completed`
→ `run_completed {snapshot}` (or `run_failed {error}` — the consumer never hangs).

Schema: `{type, run_id, ts, node?, mode: "live"|"demo", data: {...}}`.
In demo mode, `agent_action` events are paced with small sleeps so the dashboard
feed visibly animates.

## 8. Running the brain standalone

```bash
cd ~/workspace/campaign-engine
.venv/bin/python /tmp/verify_brain.py   # full demo-mode run, prints event feed + snapshot
```

Live mode: set `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` (or provide
`backend/config.py` with `resolve_llm`) and re-run — same code path, real models.

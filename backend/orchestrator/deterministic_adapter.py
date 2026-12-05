"""Deterministic graph nodes.

Imports the real engines from backend.deterministic (owned by the API/DB agent);
falls back to the pure-python implementations in _det_fallback so the brain
verifies standalone. Both paths are zero-LLM by construction.
"""
from __future__ import annotations

try:  # real engines, owned by the sibling agent
    from backend.deterministic.keywords import build_keyword_network
    from backend.deterministic.timing import build_timing_grid

    DET_SOURCE = "backend.deterministic"
except ImportError:  # pragma: no cover - until the sibling agent lands
    from backend.orchestrator._det_fallback import build_keyword_network, build_timing_grid

    DET_SOURCE = "backend.orchestrator._det_fallback"

from backend.agents import llm as _llm
from backend.agents.base import agent_action, agent_node, latest_assets


@agent_node("keyword_graph_engine", kind="deterministic")
async def keyword_graph_engine_node(state, emit):
    demo = not _llm.is_live("keyword_graph_engine")
    await agent_action(emit, "Building keyword co-occurrence graph", demo=demo)
    seo = [a for a in latest_assets(state, origin="seo_strategist")]
    keywords = (seo[0].get("content", {}).get("keywords", []) if seo else [])
    trends = (state.market_snapshot or {}).get("trending_topics", [])
    await agent_action(emit, "Running PageRank iterations (d=0.85)", demo=demo)
    network = build_keyword_network(keywords, trends)
    top = sorted(network["pagerank"].items(), key=lambda kv: -kv[1])[:3]
    top_s = ", ".join(f"{t} ({s:.3f})" for t, s in top)
    updates = {"keyword_network": network}
    meta = {
        "output_summary": f"{len(network['nodes'])} keywords ranked via PageRank; top: {top_s} [{DET_SOURCE}]",
        "latency_ms": 0,
        "artifacts": [{"kind": "keyword_network", "id": f"kw_{state.run_id}"}],
    }
    return updates, meta


@agent_node("timing_optimizer", kind="deterministic")
async def timing_optimizer_node(state, emit):
    demo = not _llm.is_live("timing_optimizer")
    await agent_action(emit, "Scoring platform × daypart weights", demo=demo)
    assets = latest_assets(state)
    await agent_action(emit, "Assigning 30-day slots per region", demo=demo)
    raw_regions = (state.brief or {}).get("regions")
    regions = [str(r).strip().upper() for r in raw_regions if str(r).strip()] if isinstance(raw_regions, list) and raw_regions else ["IN", "US"]
    grid = build_timing_grid(assets, regions, (state.brief or {}).get("launch_window", ""))
    updates = {"timing_grid": grid}
    meta = {
        "output_summary": f"30-day grid: {len(grid)} slots across {'/'.join(regions)} [{DET_SOURCE}]",
        "latency_ms": 0,
        "artifacts": [{"kind": "timing_grid", "id": f"grid_{state.run_id}"}],
    }
    return updates, meta

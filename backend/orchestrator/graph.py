"""LangGraph orchestration — the campaign execution graph.

Flow:
  START → market_intel + brand_architect (parallel)
        → video_director + social_copywriter + seo_strategist (parallel)
        → keyword_graph_engine + timing_optimizer (deterministic, parallel)
        → critic → conditional:
            revise verdicts → redesign_router → fan-out to ORIGIN agent(s) only
                             (full state visible; critique attached, version+1,
                             attempts < 2) → critic
            else → localization_specialist → visual_designer → account_manager → END
                                            ↘ video_producer ↗
           (video_producer runs in parallel with visual_designer — both only
            touch critic-approved assets; sequential video scenes take minutes,
            so they must not block the image renders)
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from backend.agents import (
    account_manager,
    brand_architect,
    critic,
    localization_specialist,
    market_intel,
    seo_strategist,
    social_copywriter,
    video_director,
    video_producer,
    visual_designer,
)
from backend.agents import llm as _llm
from backend.agents.base import agent_action, agent_node, origin_of
from backend.orchestrator.deterministic_adapter import (
    keyword_graph_engine_node,
    timing_optimizer_node,
)
from backend.orchestrator.state import GraphState


@agent_node("redesign_router")
async def redesign_router_node(state, emit):
    """Routes each rejected asset back to its ORIGIN agent only, with critique attached."""
    demo = not _llm.is_live("redesign_router")
    latest: dict[str, dict] = {}
    for c in state.critiques or []:
        latest[c["asset_id"]] = c
    plan: dict[str, list[str]] = {}
    for aid, c in latest.items():
        if c["verdict"] == "revise":
            o = origin_of(state, aid)
            if o:
                plan.setdefault(o, []).append(aid)
    n = sum(len(v) for v in plan.values())
    detail = ", ".join(f"{k}←{','.join(v)}" for k, v in plan.items())
    await agent_action(emit, f"Routing {n} asset(s) for revision", detail=detail, demo=demo)
    meta = {"output_summary": f"{n} asset(s) routed for revision: {detail}", "latency_ms": 0}
    return {
        "redesign_plan": plan,
        "redesign_targets": [aid for aids in plan.values() for aid in aids],
        "phase": "redesign",
    }, meta


def _after_content(state: GraphState):
    # After a redesign round, revised assets go straight back to the critic.
    if state.phase == "redesign":
        return "critic"
    return ["keyword_graph_engine", "timing_optimizer"]


def _route_after_critic(state: GraphState):
    latest: dict[str, dict] = {}
    for c in state.critiques or []:
        latest[c["asset_id"]] = c
    if any(c["verdict"] == "revise" for c in latest.values()):
        return "redesign_router"
    return "localization_specialist"


def _dispatch_redesign(state: GraphState):
    # Fan out to exactly the origin agents that own rejected assets.
    # Unlike Send(), plain node-name routing keeps the FULL state visible
    # to the dispatched nodes (brief, brand, prior versions, critiques).
    plan = state.redesign_plan or {}
    return list(plan.keys()) or "localization_specialist"


def build_graph():
    g = StateGraph(GraphState)
    g.add_node("market_intel", market_intel.node)
    g.add_node("brand_architect", brand_architect.node)
    g.add_node("video_director", video_director.node)
    g.add_node("social_copywriter", social_copywriter.node)
    g.add_node("seo_strategist", seo_strategist.node)
    g.add_node("keyword_graph_engine", keyword_graph_engine_node)
    g.add_node("timing_optimizer", timing_optimizer_node)
    g.add_node("critic", critic.node)
    g.add_node("redesign_router", redesign_router_node)
    g.add_node("localization_specialist", localization_specialist.node)
    # Visual Designer runs AFTER localization (so its approved outputs are not
    # duplicated into IN/US variants) and AFTER critic approval — it only ever
    # illustrates the approved set. Idempotent: skips when visuals exist.
    g.add_node("visual_designer", visual_designer.node)
    # Video Producer runs AFTER localization (like the Visual Designer — its
    # approved outputs are not duplicated into IN/US variants) and in parallel
    # with it: sequential Agnes scene renders take minutes and must not block
    # the image renders. Only films critic-approved video concepts.
    # Idempotent: skips when video assets exist. Fault-isolated like all nodes.
    g.add_node("video_producer", video_producer.node)
    g.add_node("account_manager", account_manager.node)

    g.add_edge(START, "market_intel")
    g.add_edge(START, "brand_architect")
    for src in ("market_intel", "brand_architect"):
        for dst in ("video_director", "social_copywriter", "seo_strategist"):
            g.add_edge(src, dst)
    for src in ("video_director", "social_copywriter", "seo_strategist"):
        g.add_conditional_edges(src, _after_content)
    g.add_edge("keyword_graph_engine", "critic")
    g.add_edge("timing_optimizer", "critic")
    g.add_conditional_edges("critic", _route_after_critic)
    g.add_conditional_edges("redesign_router", _dispatch_redesign)
    g.add_edge("localization_specialist", "visual_designer")
    g.add_edge("localization_specialist", "video_producer")
    g.add_edge("visual_designer", "account_manager")
    g.add_edge("video_producer", "account_manager")
    g.add_edge("account_manager", END)
    return g.compile()

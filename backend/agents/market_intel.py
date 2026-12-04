"""Market Intelligence Agent node — live market grounding for the campaign."""
from __future__ import annotations

import json
import os

from backend.agents import demo_scaffold as _scaffold
from backend.agents import llm as _llm
from backend.agents.base import agent_action, agent_node, extract_json, load_prompt, render

NODE = "market_intel"


def build_input_market_intel(state) -> dict:
    """ROLE SEGREGATION: market_intel sees ONLY the brief."""
    return {"brief": state.brief}


async def _live_context(brief: dict) -> str:
    """Best-effort live grounding. Empty string when no Tavily key (demo mode)."""
    key = os.environ.get("TAVILY_API_KEY", "")
    if not key:
        return ""
    try:
        import httpx

        q = f"{brief.get('product_name', '')} {brief.get('description', '')[:180]} market trends"
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(
                "https://api.tavily.com/search",
                json={"api_key": key, "query": q, "max_results": 5, "search_depth": "advanced"},
            )
            r.raise_for_status()
            items = r.json().get("results", [])
        lines = [f"- {it.get('title', '')}: {it.get('content', '')[:220]}" for it in items]
        return "LIVE SEARCH RESULTS (ground your answer in these):\n" + "\n".join(lines) if lines else ""
    except Exception:
        return ""


@agent_node(NODE)
async def node(state, emit):
    ctx = build_input_market_intel(state)
    demo = not _llm.is_live(NODE)
    if os.environ.get("TAVILY_API_KEY"):
        await agent_action(emit, "Searching Tavily for market context", demo=demo)
    live_ctx = await _live_context(ctx["brief"])
    if not live_ctx:
        await agent_action(emit, "Using the demo corpus" if demo else "Continuing without live web sources",
                           demo=demo)
    await agent_action(emit, "Extracting competitor angles", demo=demo)
    await agent_action(emit, "Mapping cultural moments (Diwali, holiday season)", demo=demo)
    _ver, tpl = load_prompt(NODE)
    system = render(tpl, {"BRIEF_JSON": ctx["brief"], "LIVE_CONTEXT": live_ctx})
    user = "Research the live market context for this brief. Output STRICT JSON only."
    text, info = await _llm.complete(system, user, node=NODE,
                                     canned_text=json.dumps(_scaffold.market_snapshot(ctx["brief"])))
    data = extract_json(text)
    summary = (
        f"{len(data.get('trending_topics', []))} trends, "
        f"{len(data.get('competitor_angles', []))} competitor angles, "
        f"{len(data.get('cultural_moments', []))} cultural moments"
    )
    updates = {"market_snapshot": data}
    meta = {
        "llm": info,
        "latency_ms": info["latency_ms"],
        "output_summary": summary,
        "artifacts": [{"kind": "market_snapshot", "id": f"market_{state.run_id}"}],
    }
    return updates, meta

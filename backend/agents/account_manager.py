"""Account Manager Agent node — compiles the client-ready campaign package."""
from __future__ import annotations

import httpx

from backend.agents import llm as _llm
from backend.agents.base import (
    agent_action,
    agent_node,
    extract_json,
    latest_assets,
    load_prompt,
    render,
)

NODE = "account_manager"


def build_input_account_manager(state) -> dict:
    """ROLE SEGREGATION: sees the finished work (assets, critiques, network, grid) — never agent internals."""
    assets = latest_assets(state)
    return {
        "brief": state.brief,
        "assets": assets,
        "critiques": state.critiques or [],
        "keyword_network": state.keyword_network,
        "timing_grid": state.timing_grid,
    }


@agent_node(NODE)
async def node(state, emit):
    demo = not _llm.is_live(NODE)
    ctx = build_input_account_manager(state)
    await agent_action(emit, "Compiling asset index (IN + US)", demo=demo)

    assets = ctx["assets"]
    variants = [a for a in assets if a.get("region")]
    pr = ((ctx["keyword_network"] or {}).get("pagerank")) or {}
    top_kw = sorted(pr.items(), key=lambda kv: -kv[1])[:5]

    await agent_action(emit, "Distilling tone guidelines from critique history", demo=demo)
    brand = state.brand_voice or {}
    guidelines = [f"Never: {t}" for t in brand.get("taboos", [])[:5]]
    rejected = [c for c in ctx["critiques"] if c["verdict"] in ("revise", "escalate")]
    if rejected:
        guidelines.append("Resolve flagged review items before publishing the affected assets.")
    guidelines.append("Every claim must trace to the brief; every asset must echo the brand vocabulary.")

    await agent_action(emit, "Writing client summary", demo=demo)
    name = (state.brief or {}).get("product_name", "the product")
    summary = (
        f"The {name} campaign has {len(assets) - len(variants)} core assets and "
        f"{len(variants)} regional variants. The campaign calendar contains "
        f"{len(ctx['timing_grid'] or [])} publishing slots."
    )
    package = {
        "summary": summary,
        "asset_index": {
            "IN": [a["id"] for a in variants if a.get("region") == "IN"],
            "US": [a["id"] for a in variants if a.get("region") == "US"],
        },
        "keyword_highlights": [
            f"{term} (PageRank {score:.3f}) — anchor the {term.split()[0]} conversation"
            for term, score in top_kw
        ],
        "tone_guidelines": guidelines,
        "next_steps": ["Review the campaign assets", "Confirm the publishing calendar"],
    }

    if not demo:
        _ver, tpl = load_prompt(NODE)
        brief = ctx["brief"] or {}
        summary_context = {
            "product": name,
            "description": str(brief.get("description") or "")[:600],
            "audience": str(brief.get("target_audience") or "")[:200],
            "asset_count": len(assets),
            "regional_asset_count": len(variants),
            "publishing_slot_count": len(ctx["timing_grid"] or []),
            "keywords": [term for term, _ in top_kw],
        }
        system = render(tpl, {"STATE_JSON": summary_context})
        llm_meta, latency = None, 0
        try:
            text, info = await _llm.complete(
                system, "Return JSON with summary and next_steps.", node=NODE)
            narrative = extract_json(text)
            if isinstance(narrative, dict):
                if isinstance(narrative.get("summary"), str) and narrative["summary"].strip():
                    package["summary"] = narrative["summary"]
                if isinstance(narrative.get("next_steps"), list):
                    steps = [step for step in narrative["next_steps"] if isinstance(step, str) and step.strip()]
                    if steps:
                        package["next_steps"] = steps[:4]
            llm_meta, latency = info, info["latency_ms"]
        except (httpx.HTTPError, ValueError, TypeError):
            await agent_action(emit, "Using the campaign inventory for the summary", demo=False)
    else:
        llm_meta, latency = None, 0

    updates = {"package": package}
    meta = {
        "latency_ms": latency,
        "output_summary": f"Client package compiled: {len(variants)} variants, {len(top_kw)} keyword highlights",
        "artifacts": [{"kind": "campaign_package", "id": f"package_{state.run_id}"}],
    }
    if llm_meta:
        meta["llm"] = llm_meta
    return updates, meta

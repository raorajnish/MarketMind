"""Campaign runner — THE contract the API/SSE layer consumes.

async def run_campaign(brief: dict) -> AsyncIterator[dict]

Yields event dicts in execution order; the terminal run_completed event carries
the full snapshot at data.snapshot. Event schema:
  {type, run_id, ts (ISO), node?, mode: "live"|"demo", data: {...}}
"""
from __future__ import annotations
from backend.config import live_mode_available

import asyncio
import os
import uuid
from collections.abc import AsyncIterator
from datetime import datetime, timezone

from backend.orchestrator.graph import build_graph
from backend.orchestrator.state import Brief, GraphState


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _snapshot(final, run_id: str) -> dict:
    d = final.model_dump() if hasattr(final, "model_dump") else dict(final)
    assets, latest = d.get("assets") or [], {}
    for a in assets:
        k = a["id"]
        if k not in latest or a["version"] > latest[k]["version"]:
            latest[k] = a
    critiques, clatest = d.get("critiques") or [], {}
    for c in critiques:
        k = c["asset_id"]
        if k not in clatest or c["version"] > clatest[k]["version"]:
            clatest[k] = c
    # Vector-memory space the dashboard exposes: the brand constitution the
    # critic judges against + the critique history informing future scores.
    bv = d.get("brand_voice") or {}
    _vocab = ", ".join((bv.get("vocabulary") or [])[:8])
    _persona = str(bv.get("persona") or "")
    brand_docs = [{
        "title": f"Brand voice — {(d.get('brief') or {}).get('product_name', 'campaign')}",
        "excerpt": (_persona[:180] + (" | Vocabulary: " + _vocab if _vocab else "")).strip() or None,
    }] if bv else []
    return {
        "run_id": run_id,
        "status": "completed",
        "brief": d.get("brief"),
        "brand_voice": bv,
        "market_snapshot": d.get("market_snapshot"),
        "assets": list(latest.values()),
        "asset_history": assets,  # ALL versions — powers the before/after diff
        "critiques": list(clatest.values()),
        "memory": {
            "brand_docs": brand_docs,
            "critique_history": [
                {"asset_id": c.get("asset_id"), "verdict": c.get("verdict"),
                 "feedback": c.get("feedback")}
                for c in critiques
            ],
        },
        "keyword_network": d.get("keyword_network"),
        "timing_grid": d.get("timing_grid"),
        "escalations": [c for c in clatest.values() if c["verdict"] == "escalate"],
        "package": d.get("package"),
    }


async def run_campaign(brief: dict) -> AsyncIterator[dict]:
    run_id = f"run_{uuid.uuid4().hex[:8]}"
    mode = "live" if live_mode_available() else "demo"
    q: asyncio.Queue = asyncio.Queue()
    validated = Brief(**brief)
    initial = GraphState(
        run_id=run_id, brief=validated.model_dump(),
        assets=[], critiques=[], attempts={}, phase="initial",
    )
    await q.put({
        "type": "run_started", "run_id": run_id, "ts": _now(), "mode": mode,
        "data": {"brief": validated.model_dump()},
    })

    async def _run() -> None:
        try:
            graph = build_graph()
            config = {
                "configurable": {"event_queue": q, "run_id": run_id, "mode": mode},
                "recursion_limit": 40,
            }
            final = await graph.ainvoke(initial, config)
            await q.put({
                "type": "run_completed", "run_id": run_id, "ts": _now(), "mode": mode,
                "data": {"snapshot": _snapshot(final, run_id)},
            })
        except Exception as e:  # terminal failure event — never leave the consumer hanging
            await q.put({
                "type": "run_failed", "run_id": run_id, "ts": _now(), "mode": mode,
                "data": {"error": f"{type(e).__name__}: {e}"},
            })

    task = asyncio.create_task(_run())
    try:
        while True:
            evt = await q.get()
            yield evt
            if evt["type"] in ("run_completed", "run_failed"):
                break
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)

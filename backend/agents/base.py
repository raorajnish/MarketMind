"""Shared node machinery.

- load_prompt(): versioned system prompts from prompts/<node>.vN.md (highest N wins).
- agent_node(): decorator wrapping an async node fn(state, emit) -> (updates, meta).
  It emits the lifecycle events (node_started, llm_called / deterministic_computed,
  artifact_written, critique_scored, node_completed) into the run's event queue.
- build_input_*: each agent module defines one; it returns ONLY that agent's
  declared input slice (role segregation — see docs/agents.md §3).
- latest_assets()/latest_critique(): helpers for reading the blackboard.
"""
from __future__ import annotations

import asyncio
import functools
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from string import Template

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_prompt(node_name: str) -> tuple[str, str]:
    """Return (version, template_text) for the newest prompts/<node>.vN.md."""
    cands = sorted(PROMPTS_DIR.glob(f"{node_name}.v*.md"))
    if not cands:
        raise FileNotFoundError(f"No prompt file for node '{node_name}' in {PROMPTS_DIR}")
    p = cands[-1]
    m = re.search(r"\.v(\d+)\.md$", p.name)
    return (m.group(1) if m else "1", p.read_text(encoding="utf-8"))


def render(tpl: str, ctx: dict) -> str:
    safe = {k: (v if isinstance(v, str) else json.dumps(v, indent=2, ensure_ascii=False)) for k, v in ctx.items()}
    return Template(tpl).safe_substitute(safe)


def extract_json(text: str) -> dict:
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{.*\}", t, re.S)
    if m:
        return json.loads(m.group(0))
    raise ValueError("No JSON object found in model output")


def summarize(obj: object, limit: int = 180) -> str:
    s = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= limit else s[: limit - 1] + "…"


def latest_assets(state, origin: str | None = None, status: set | None = None) -> list[dict]:
    """Latest version of each asset on the blackboard, optionally filtered."""
    by_id: dict = {}
    for a in state.assets or []:
        if origin and a.get("origin_agent") != origin:
            continue
        k = a.get("id")
        if k not in by_id or a.get("version", 0) > by_id[k].get("version", 0):
            by_id[k] = a
    out = list(by_id.values())
    if status:
        out = [a for a in out if a.get("status") in status]
    return out


def latest_critique(state, asset_id: str) -> dict | None:
    cs = [c for c in (state.critiques or []) if c.get("asset_id") == asset_id]
    return max(cs, key=lambda c: c.get("version", 0)) if cs else None


def origin_of(state, asset_id: str) -> str | None:
    for a in state.assets or []:
        if a.get("id") == asset_id:
            return a.get("origin_agent")
    return None


async def agent_action(
    emit,
    action: str,
    detail: str = "",
    demo: bool = False,
    pause: float = 0.5,
) -> None:
    """Emit a granular agent_action event so the dashboard can show what the
    agent is doing LIVE. In demo mode, pause briefly so the feed visibly animates."""
    data = {"action": action}
    if detail:
        data["detail"] = detail
    await emit("agent_action", data)
    if demo:
        await asyncio.sleep(pause)


def agent_node(node_name: str, kind: str = "agent"):
    """Decorate an async fn(state, emit) -> (updates: dict, meta: dict).

    meta keys: llm{model,prompt_hash} | deterministic{output_summary},
               output_summary, latency_ms, artifacts[{kind,id}], critiques[...]
    """

    def deco(fn):
        @functools.wraps(fn)
        async def inner(state, config):
            cfg = config.get("configurable", {}) if isinstance(config, dict) else {}
            q, run_id, mode = cfg["event_queue"], cfg["run_id"], cfg["mode"]

            async def emit(etype: str, data: dict | None = None, node: str | None = node_name):
                evt = {
                    "type": etype,
                    "run_id": run_id,
                    "ts": now_iso(),
                    "mode": mode,
                    "data": data or {},
                }
                if node:
                    evt["node"] = node
                await q.put(evt)

            await emit("node_started")
            started = time.perf_counter()
            # Fault isolation: a failing node must not kill the run. Emit
            # node_failed and return no updates so the graph CONTINUES with
            # partial state; downstream nodes degrade gracefully on the
            # missing output (each build_input_* tolerates empty input).
            try:
                updates, meta = await fn(state, emit)
            except Exception as exc:  # noqa: BLE001 — isolated per node, see above
                err = f"{type(exc).__name__}: {exc}"[:300]
                data = {"node": node_name, "error": err,
                        "latency_ms": round((time.perf_counter() - started) * 1000)}
                if isinstance(model := getattr(exc, "model", None), str):
                    data["model"] = model
                await emit("node_failed", data)
                return {}
            if kind == "agent" and "llm" in meta:
                await emit("llm_called", meta["llm"])
            if kind == "deterministic":
                det_data: dict = {
                    "node": node_name,
                    "output_summary": meta.get("output_summary", ""),
                }
                # Attach the computed output so live consumers (e.g. the
                # client page) can render it immediately — same shape the
                # demo scaffold already emits.
                det_output = updates.get("keyword_network", updates.get("timing_grid"))
                if det_output is not None:
                    det_data["output"] = det_output
                await emit("deterministic_computed", det_data)
            # Enrich asset artifacts with their full content so live consumers
            # can render them the moment they arrive — same shape the demo
            # scaffold already emits ({"kind": "asset", "id", "asset": {...}}).
            full_by_id: dict = {}
            for full in updates.get("assets", []) or []:
                if isinstance(full, dict) and full.get("id"):
                    cur = full_by_id.get(full["id"])
                    if cur is None or (full.get("version") or 1) > (cur.get("version") or 1):
                        full_by_id[full["id"]] = full
            for a in meta.get("artifacts", []):
                if (
                    isinstance(a, dict)
                    and a.get("kind") == "asset"
                    and "asset" not in a
                    and a.get("id") in full_by_id
                ):
                    a["asset"] = full_by_id[a["id"]]
                await emit("artifact_written", a)
            for c in meta.get("critiques", []):
                await emit("critique_scored", c)
            await emit(
                "node_completed",
                {
                    "output_summary": meta.get("output_summary", ""),
                    "latency_ms": meta.get("latency_ms", 0),
                },
            )
            return updates

        # LangGraph matches the `config` parameter by NAME via inspect.signature,
        # which follows functools.wraps' __wrapped__ to fn(state, emit). Force the
        # real (state, config) signature so config is actually passed.
        import inspect as _inspect

        inner.__signature__ = _inspect.Signature(
            [
                _inspect.Parameter("state", _inspect.Parameter.POSITIONAL_OR_KEYWORD),
                _inspect.Parameter("config", _inspect.Parameter.POSITIONAL_OR_KEYWORD),
            ]
        )
        inner._node_name = node_name
        return inner

    return deco

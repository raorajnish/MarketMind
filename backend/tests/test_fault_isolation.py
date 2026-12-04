"""Fault isolation tests (Workstream C).

Hermetic, no LLM: a node whose fn raises must emit node_failed (error
truncated to 300 chars) and return no updates instead of propagating, so a
LangGraph run completes with partial state rather than dying.
"""
import asyncio
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from backend.agents.base import agent_node


class _S(TypedDict, total=False):
    ok: bool


def _drain(q: asyncio.Queue) -> list[dict]:
    events = []
    while not q.empty():
        events.append(q.get_nowait())
    return events


def _config(q: asyncio.Queue) -> dict:
    return {"configurable": {"event_queue": q, "run_id": "r1", "mode": "demo"}}


def test_failing_node_emits_node_failed_not_raise():
    async def go():
        @agent_node("boom")
        async def boom(state, emit):
            raise RuntimeError("kaboom: " + "x" * 500)

        q: asyncio.Queue = asyncio.Queue()
        updates = await boom({}, _config(q))  # must not raise
        assert updates == {}

        events = _drain(q)
        types = [e["type"] for e in events]
        assert "node_started" in types
        assert "node_failed" in types
        assert "node_completed" not in types

        err = next(e for e in events
                   if e["type"] == "node_failed")["data"]["error"]
        assert err.startswith("RuntimeError: kaboom")
        assert len(err) <= 300, f"error not truncated: {len(err)}"

    asyncio.run(go())


def test_graph_continues_past_failed_node():
    async def go():
        order: list[str] = []

        @agent_node("fails")
        async def fails(state, emit):
            raise ValueError("badness in fails")

        @agent_node("succeeds", kind="deterministic")
        async def succeeds(state, emit):
            order.append("succeeds")
            return {"ok": True}, {"output_summary": "fine", "latency_ms": 0}

        g = StateGraph(_S)
        g.add_node("fails", fails)
        g.add_node("succeeds", succeeds)
        g.add_edge(START, "fails")
        g.add_edge("fails", "succeeds")
        g.add_edge("succeeds", END)
        graph = g.compile()

        q: asyncio.Queue = asyncio.Queue()
        result = await graph.ainvoke({}, _config(q))

        assert order == ["succeeds"], "downstream node must still run"
        assert result.get("ok") is True, "partial state must be preserved"
        events = _drain(q)
        failed = [e for e in events if e["type"] == "node_failed"]
        assert len(failed) == 1
        assert failed[0]["data"]["node"] == "fails"
        assert "ValueError" in failed[0]["data"]["error"]

    asyncio.run(go())


def test_successful_node_unaffected():
    """The try/except must not change the happy path event sequence."""
    async def go():
        @agent_node("fine", kind="deterministic")
        async def fine(state, emit):
            return {"ok": True}, {"output_summary": "all good",
                                  "latency_ms": 3}

        q: asyncio.Queue = asyncio.Queue()
        updates = await fine({}, _config(q))
        assert updates == {"ok": True}
        types = [e["type"] for e in _drain(q)]
        assert types == ["node_started", "deterministic_computed",
                         "node_completed"]

    asyncio.run(go())


def test_artifact_written_carries_full_asset_content():
    """Live artifact_written events must embed the full asset (same shape as
    the demo scaffold) so consumers can render assets the moment they arrive.
    """
    async def go():
        @agent_node("writer")
        async def writer(state, emit):
            assets = [
                {"id": "a1", "type": "instagram_post", "version": 1,
                 "content": {"text": "hello"}, "status": "draft"},
                {"id": "a2", "type": "blog_article", "version": 2,
                 "content": {"text": "world"}, "status": "approved"},
            ]
            meta = {"artifacts": [{"kind": "asset", "id": "a1"},
                                  {"kind": "asset", "id": "a2"},
                                  {"kind": "brand_voice", "id": "b1"}]}
            return {"assets": assets}, meta

        q: asyncio.Queue = asyncio.Queue()
        await writer({}, _config(q))
        events = _drain(q)
        written = [e for e in events if e["type"] == "artifact_written"]
        assert len(written) == 3
        by_id = {e["data"]["id"]: e["data"] for e in written}
        assert by_id["a1"]["asset"]["content"] == {"text": "hello"}
        assert by_id["a2"]["asset"]["version"] == 2
        # non-asset artifacts are untouched
        assert "asset" not in by_id["b1"]

    asyncio.run(go())


def test_deterministic_computed_carries_output():
    """Live deterministic_computed events must include the computed output
    (same shape as the demo scaffold) for live rendering."""
    async def go():
        @agent_node("keyword_graph_engine", kind="deterministic")
        async def kw(state, emit):
            network = {"nodes": [], "pagerank": {"x": 1.0}}
            return {"keyword_network": network}, {"output_summary": "s"}

        q: asyncio.Queue = asyncio.Queue()
        await kw({}, _config(q))
        events = _drain(q)
        det = next(e for e in events if e["type"] == "deterministic_computed")
        assert det["data"]["output"] == {"nodes": [], "pagerank": {"x": 1.0}}

    asyncio.run(go())

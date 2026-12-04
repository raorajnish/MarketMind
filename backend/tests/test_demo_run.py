"""End-to-end backend tests in demo mode (no LLM keys required).

Covers: deterministic engines, event bus, full API flow (POST brief ->
background run -> persisted events -> SSE replay -> snapshot), and — when
present — the real orchestrator runner.
"""
import asyncio
import json
import os
import tempfile

# Isolate test DB BEFORE importing the app (module-level Store reads env).
os.environ["CAMPAIGN_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

from backend import api as api_pkg  # noqa: E402
from backend.api import main as api_main  # noqa: E402
from backend.deterministic.keywords import build_keyword_network  # noqa: E402
from backend.deterministic.timing import build_timing_grid  # noqa: E402
from backend.observability.bus import EventBus  # noqa: E402
from backend.observability.demo_events import (  # noqa: E402
    DEMO_KEYWORDS,
    DEMO_TREND_TERMS,
    demo_run_campaign,
)

BACKEND_DIR = Path(__file__).resolve().parent.parent

BRIEF = {
    "product_name": "VedaGlow Kumkumadi Face Oil",
    "description": "Ayurvedic luxury kumkumadi face oil for radiant skin, D2C launch",
    "target_audience": "Women 25-44, premium skincare buyers",
    "tone_hints": "calm, ritualistic, luxurious",
    "launch_window": "2026-10-20",
}


def _client() -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=api_main.app), base_url="http://127.0.0.1"
    )


# ------------------------------------------------- deterministic engines
def test_keyword_network_pagerank():
    net = build_keyword_network(DEMO_KEYWORDS, DEMO_TREND_TERMS)
    assert net["nodes"], "expected keyword nodes"
    assert len(net["nodes"]) <= 20
    total = sum(net["pagerank"].values())
    assert abs(total - 1.0) < 1e-6, f"PageRank must sum to 1, got {total}"
    scores = [n["score"] for n in net["nodes"]]
    assert scores == sorted(scores, reverse=True), "nodes must be rank-ordered"
    assert net["edges"], "expected co-occurrence edges"


def test_keyword_network_empty_input():
    assert build_keyword_network([], []) == {"nodes": [], "edges": [], "pagerank": {}}


def test_keyword_network_accepts_structured_agent_terms():
    net = build_keyword_network(
        [" refill bottle ", {"keyword": "steel bottle"}, {"other": "ignored"}],
        [{"trend": "REFILL BOTTLE"}, {"topic": "replaceable lids"}, None],
    )
    assert set(net["pagerank"]) == {"refill bottle", "steel bottle", "replaceable lids"}

def test_timing_grid_regions_and_span():
    assets = [
        {"id": "asset_video_1", "type": "video_concept"},
        {"id": "asset_ig_1", "type": "instagram_post"},
        {"id": "asset_wa_1", "type": "whatsapp_notification"},
        {"id": "asset_blog_1", "type": "blog_article"},
    ]
    grid = build_timing_grid(assets, ["IN", "US"], "2026-10-20")
    regions = {r["region"] for r in grid}
    assert regions == {"IN", "US"}, f"expected IN+US coverage, got {regions}"
    dates = sorted({r["date"] for r in grid})
    assert dates[0] == "2026-10-20" and dates[-1] <= "2026-11-18"
    for row in grid:
        assert set(row) >= {"date", "region", "platform", "asset_id",
                            "slot", "weight", "rationale"}
        assert 0 < row["weight"] <= 2.0
    # region-aware: WhatsApp should skew IN, LinkedIn/US blog present
    wa_in = sum(1 for r in grid if r["platform"] == "WhatsApp" and r["region"] == "IN")
    wa_us = sum(1 for r in grid if r["platform"] == "WhatsApp" and r["region"] == "US")
    assert wa_in >= wa_us, "WhatsApp should skew toward IN"


# ---------------------------------------------------------------- bus
def test_bus_pubsub():
    async def go():
        bus = EventBus()
        received: list[dict] = []

        async def consumer():
            agen = bus.subscribe("r1")
            async for e in agen:
                received.append(e)
                break
            await agen.aclose()  # same close pattern the SSE endpoint uses

        task = asyncio.create_task(consumer())
        await asyncio.sleep(0.05)
        await bus.publish("r1", {"type": "ping"})
        await asyncio.wait_for(task, timeout=2)
        assert received and received[0]["type"] == "ping"
        assert bus.subscriber_count("r1") == 0  # cleaned up on break

    asyncio.run(go())


# ------------------------------------------------- full API flow (demo)
def _run_demo_flow() -> dict:
    async def go():
        async with _client() as client:
            resp = await client.post("/api/campaigns", json=BRIEF)
            assert resp.status_code == 200, resp.text
            run_id = resp.json()["run_id"]

            snap = None
            for _ in range(150):  # ~30s budget
                r = await client.get(f"/api/campaigns/{run_id}")
                assert r.status_code == 200
                snap = r.json()
                if snap["status"] in ("completed", "failed"):
                    break
                await asyncio.sleep(0.2)
            assert snap["status"] == "completed", f"run failed: {snap}"

            events_resp = await client.get(f"/api/campaigns/{run_id}/events")
            assert events_resp.status_code == 200
            stored = api_main.store.get_events(run_id)
            return {"run_id": run_id, "snapshot": snap, "events": stored,
                    "client": None}

    return asyncio.run(go())


def test_full_demo_flow_via_api(monkeypatch):
    monkeypatch.setattr(api_main, "_get_runner", lambda: (demo_run_campaign, True))
    result = _run_demo_flow()
    snap, events = result["snapshot"], result["events"]
    types = [e["type"] for e in events]

    assert "run_started" in types
    assert "node_started" in types
    assert "run_completed" in types
    assert all(e["mode"] == "demo" for e in events)

    critiques = [e for e in events if e["type"] == "critique_scored"]
    assert critiques, "expected critique events"
    assert any(c["data"].get("verdict") == "revise" for c in critiques), (
        "critic must reject at least one asset (verdict=revise)"
    )

    assert snap["assets"], "snapshot must carry assets"
    assert snap["keyword_network"]["nodes"], "snapshot must carry keyword network"
    grid_regions = {r["region"] for r in snap["timing_grid"]}
    assert grid_regions == {"IN", "US"}
    assert isinstance(snap["escalations"], list)


def test_sse_replay_after_completion(monkeypatch):
    monkeypatch.setattr(api_main, "_get_runner", lambda: (demo_run_campaign, True))

    async def go():
        async with _client() as client:
            run_id = (await client.post("/api/campaigns", json=BRIEF)).json()["run_id"]
            for _ in range(150):
                snap = (await client.get(f"/api/campaigns/{run_id}")).json()
                if snap["status"] == "completed":
                    break
                await asyncio.sleep(0.2)
            text = ""
            async with client.stream(
                "GET", f"/api/campaigns/{run_id}/events"
            ) as stream:
                assert stream.status_code == 200
                async for chunk in stream.aiter_text():
                    text += chunk
                    if "run_completed" in text:
                        break
            return text

    text = asyncio.run(go())
    assert '"type": "run_started"' in text
    assert '"type": "run_completed"' in text
    assert "data:" in text


def test_create_campaign_validates_brief(monkeypatch):
    monkeypatch.setattr(api_main, "_get_runner", lambda: (demo_run_campaign, True))

    async def go():
        async with _client() as client:
            r = await client.post("/api/campaigns",
                                 json={"product_name": "", "description": "x"})
            return r.status_code

    assert asyncio.run(go()) == 422


def test_unknown_run_404():
    async def go():
        async with _client() as client:
            r = await client.get("/api/campaigns/nope123")
            return r.status_code

    assert asyncio.run(go()) == 404


# ------------------------------------------------- real runner (if landed)
def test_real_runner_if_present(monkeypatch, tmp_path):
    runner_path = BACKEND_DIR / "orchestrator" / "runner.py"
    if not runner_path.exists():
        pytest.skip("real orchestrator not landed yet (other agent in progress)")

    # Isolate from any real keys in settings.json so the runner stays in demo mode
    import backend.config as cfg_mod

    fake = str(tmp_path / "settings.json")
    monkeypatch.setattr(cfg_mod, "_SETTINGS_PATH", fake)
    monkeypatch.setattr(cfg_mod, "_SETTINGS_DIR", str(tmp_path))

    import importlib

    async def go():
        mod = importlib.import_module("backend.orchestrator.runner")
        types = [e.get("type") async for e in mod.run_campaign(BRIEF)]
        assert "run_started" in types
        assert "run_completed" in types

    asyncio.run(go())

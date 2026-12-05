"""Unit tests for video_producer and new platform endpoints (retry, approve, chat history, multi-step)."""
from __future__ import annotations

import asyncio
import json

import httpx

from backend.agents import video_producer
from backend.api import main as api_main
from backend.db.store import AsyncStore, Store
from backend.orchestrator.state import GraphState


def _client():
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api_main.app),
        base_url="http://test",
    )


def test_duration_to_scenes():
    assert video_producer.duration_to_scenes(5) == 1
    assert video_producer.duration_to_scenes(10) == 2
    assert video_producer.duration_to_scenes(15) == 3
    assert video_producer.duration_to_scenes(None) == 3
    assert video_producer.duration_to_scenes(99) == 3


def test_build_scene_prompts_with_reference():
    concept = {
        "title": "Living Soil",
        "logline": "Microbes restore barren fields",
        "mood": "warm earthy",
        "shots": ["Shot 1", "Shot 2", "Shot 3", "Shot 4"],
        "vo_beats": ["Hook VO", "Showcase VO", "CTA VO"],
    }
    scenes = video_producer.build_scene_prompts(
        concept, 3, brief_notes="Slow cinematic push-in.", has_reference=True,
        brief={"product_name": "DhartiJeev", "description": "Organic bio-fertilizer"},
    )
    assert len(scenes) == 3
    assert scenes[0]["use_reference"] is False
    assert scenes[1]["use_reference"] is True
    assert scenes[2]["use_reference"] is False
    assert "do not show the product" in scenes[0]["prompt"].lower()
    assert "Locked medium shot" in scenes[1]["prompt"]


def test_build_stitch_filter_and_command():
    filt, v_lbl, a_lbl, total = video_producer.build_stitch_filter([5.0, 5.0, 5.0], xf=0.5)
    assert v_lbl == "vout"
    assert a_lbl == "aout"
    assert total == 14.0
    assert "xfade=transition=fade:duration=0.5:offset=4.5" in filt
    assert "xfade=transition=fade:duration=0.5:offset=9.0" in filt

    cmd = video_producer.build_stitch_command(["a.mp4", "b.mp4"], "out.mp4", [5.0, 5.0])
    assert cmd[0] == "ffmpeg"
    assert cmd[-1] == "out.mp4"


def test_video_producer_outage_falls_back_to_sample_for_agri_brief(tmp_path, monkeypatch):
    monkeypatch.setattr(video_producer, "ASSETS_DIR", tmp_path)
    monkeypatch.setattr(video_producer._agnes, "resolve_agnes_key", lambda: "agnes-key")

    async def fail_submit(*_args, **_kwargs):
        raise video_producer._agnes.AgnesVideoError("get_channel_failed", status=500)

    monkeypatch.setattr(video_producer, "_submit_scene_video", fail_submit)
    state = GraphState(
        run_id="rvid",
        brief={"product_name": "DhartiJeev Bio-Fertilizer", "description": "Organic soil fertilizer", "video_duration": 15},
        assets=[{
            "id": "video_concept_1",
            "type": "video_concept",
            "version": 1,
            "status": "approved",
            "origin_agent": "video_director",
            "content": {"title": "Soil", "logline": "Life returns", "shots": ["S1", "S2", "S3"], "vo_beats": ["V1", "V2", "V3"]},
        }],
        critiques=[{"asset_id": "video_concept_1", "version": 1, "verdict": "approve", "scores": {}}],
    )
    updates = asyncio.run(video_producer.node(state, {"configurable": {"event_queue": asyncio.Queue(), "run_id": "rvid", "mode": "live"}}))
    assets = updates.get("assets") or []
    assert any(a["id"] == "video_final" and a["content"]["video_mode"] == "sample" for a in assets)


def test_async_store_chat_history_retry_and_approve(tmp_path, monkeypatch):
    store = Store(tmp_path / "platform.db")
    astore = AsyncStore(store)
    monkeypatch.setattr(api_main, "store", store)
    monkeypatch.setattr(api_main, "_private_access", lambda _r: True)
    monkeypatch.setattr(api_main.llm_mod, "is_live", lambda _: False)

    async def fake_complete(system, user, *, node, canned_text=None, **kwargs):
        return canned_text or "{}", {"model": "demo", "prompt_hash": "x", "latency_ms": 1, "mode": "demo"}

    monkeypatch.setattr(api_main.llm_mod, "complete", fake_complete)

    store.create_run("rplat", {"product_name": "DhartiJeev", "description": "Bio-fertilizer"})
    store.set_status("rplat", "completed")
    store.save_snapshot("rplat", {
        "run_id": "rplat",
        "status": "completed",
        "brief": {"product_name": "DhartiJeev", "description": "Bio-fertilizer", "regions": ["IN", "US", "UK"]},
        "assets": [
            {"id": "instagram_post", "type": "instagram_post", "version": 1, "status": "escalated", "origin_agent": "social_copywriter", "content": {"text": "IG"}},
            {"id": "blog_article", "type": "blog_article", "version": 1, "status": "approved", "origin_agent": "seo_strategist", "content": {"title": "Soil", "body": "Body", "keywords": ["soil"]}},
        ],
        "critiques": [],
    })
    store.append_event("rplat", {"type": "node_failed", "node": "seo_strategist", "ts": "2026-01-01T00:00:00Z", "mode": "demo", "data": {"error": "boom"}})

    async def go():
        # AsyncStore smoke
        snap = await astore.aget_snapshot("rplat")
        assert snap is not None

        async with _client() as client:
            # Approve asset
            r_app = await client.post("/api/campaigns/rplat/assets/instagram_post/status", json={"status": "approved"})
            assert r_app.status_code == 200
            assert r_app.json()["status"] == "approved"

            # Retry failed nodes
            r_ret = await client.post("/api/campaigns/rplat/retry-failed")
            assert r_ret.status_code == 200
            assert r_ret.json()["retried_nodes"] == ["seo_strategist"]

            # Multi-step chat + persistence
            r_chat = await client.post("/api/chat", json={"message": "Rewrite instagram post and update blog seo", "run_id": "rplat"})
            assert r_chat.status_code == 200
            assert len(r_chat.json()["agents"]) >= 2

            r_hist = await client.get("/api/chat?run_id=rplat")
            assert r_hist.status_code == 200
            assert len(r_hist.json()["messages"]) == 2

    asyncio.run(go())

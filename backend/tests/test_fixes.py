"""Regression tests for SEO Strategist, Localization, Visual Designer, and Chat routing."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from backend.agents import localization_specialist, seo_strategist, visual_designer
from backend.api import main as api_main
from backend.orchestrator.state import GraphState


def _client():
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api_main.app),
        base_url="http://test",
    )


async def _noop_emit(*_args, **_kwargs):
    return None


def test_seo_strategist_revise_handles_unwrapped_blog_json(monkeypatch):
    state = GraphState(
        run_id="r1",
        brief={"product_name": "DhartiJeev", "description": "Bio-fertilizer"},
        brand_voice={"tone": "warm"},
        market_snapshot={"trends": []},
        phase="redesign",
        redesign_targets=["blog_article"],
        assets=[{
            "id": "blog_article",
            "type": "blog_article",
            "version": 3,
            "status": "draft",
            "origin_agent": "seo_strategist",
            "content": {"title": "Old", "body": "Old body", "keywords": ["soil"]},
        }],
        critiques=[{"asset_id": "blog_article", "version": 3, "verdict": "revise", "feedback": "Tighten intro"}],
    )
    monkeypatch.setattr(seo_strategist._llm, "is_live", lambda _: True)

    async def fake_complete(system, user, *, node, **kwargs):
        return json.dumps({
            "title": "New Soil Title",
            "body": "## Better Intro\n\nUpdated body.",
        }), {"model": "test", "prompt_hash": "x", "latency_ms": 1}

    monkeypatch.setattr(seo_strategist._llm, "complete", fake_complete)
    updates, _meta = asyncio.run(seo_strategist._revise(state, _noop_emit, ["blog_article"], demo=False))
    assert updates["assets"][0]["version"] == 4
    assert updates["assets"][0]["content"]["title"] == "New Soil Title"
    assert updates["assets"][0]["content"]["keywords"] == ["soil"]


def test_localization_backfills_omitted_keys_and_cleans_whatsapp(monkeypatch):
    state = GraphState(
        run_id="r2",
        brief={"product_name": "DhartiJeev"},
        brand_voice={"tone": "warm"},
        assets=[
            {
                "id": "blog_article",
                "type": "blog_article",
                "version": 1,
                "status": "approved",
                "content": {"title": "Soil", "body": "Body text", "keywords": ["soil", "microbes"]},
            },
            {
                "id": "whatsapp_notification",
                "type": "whatsapp_notification",
                "version": 1,
                "status": "approved",
                "content": {"text": "Primary", "messages": ["Alt 1", "Alt 2", "Alt 3"]},
            },
        ],
    )
    monkeypatch.setattr(localization_specialist._llm, "is_live", lambda _: True)

    async def fake_complete(system, user, *, node, **kwargs):
        # Intentionally omit `keywords` from blog_article and return only 2 whatsapp alts.
        return json.dumps({
            "variants": [
                {
                    "source_asset_id": "blog_article",
                    "region": "IN",
                    "content": {"title": "Mitti", "body": "Localized IN body"},
                },
                {
                    "source_asset_id": "whatsapp_notification",
                    "region": "US",
                    "content": {"text": "US Primary", "messages": ["US Alt 1", "US Alt 2"]},
                },
            ]
        }), {"model": "test", "prompt_hash": "x", "latency_ms": 1, "mode": "live"}

    monkeypatch.setattr(localization_specialist._llm, "complete", fake_complete)
    updates = asyncio.run(localization_specialist.node(state, {"configurable": {"event_queue": asyncio.Queue(), "run_id": "r2", "mode": "live"}}))
    by_id = {a["id"]: a for a in updates["assets"]}
    assert "blog_article_in" in by_id
    assert by_id["blog_article_in"]["content"]["keywords"] == ["soil", "microbes"]
    assert "whatsapp_notification_us" in by_id
    assert by_id["whatsapp_notification_us"]["content"]["messages"] == ["US Alt 1", "US Alt 2"]


def test_visual_designer_links_escalated_instagram_post(monkeypatch):
    state = GraphState(
        run_id="r3",
        brief={"product_name": "DhartiJeev"},
        brand_voice={"tone": "warm"},
        assets=[
            {
                "id": "instagram_post",
                "type": "instagram_post",
                "version": 5,
                "status": "escalated",
                "origin_agent": "social_copywriter",
                "content": {"text": "Soil caption"},
            },
            {
                "id": "linkedin_post",
                "type": "linkedin_post",
                "version": 3,
                "status": "approved",
                "origin_agent": "social_copywriter",
                "content": {"text": "LinkedIn caption"},
            },
        ],
    )
    monkeypatch.setattr(visual_designer, "_select_image_backend", lambda: (None, None, ""))
    monkeypatch.setattr(visual_designer._llm, "is_live", lambda _: False)
    updates = asyncio.run(visual_designer.node(state, {"configurable": {"event_queue": asyncio.Queue(), "run_id": "r3", "mode": "demo"}}))
    by_id = {a["id"]: a for a in updates["assets"]}
    assert by_id["visual_hero"]["source_asset_id"] == "instagram_post"
    assert by_id["visual_hero"]["status"] == "approved"
    assert by_id["visual_banner"]["source_asset_id"] == "linkedin_post"


def test_chat_routes_whatsapp_append_and_visual_designer(tmp_path, monkeypatch):
    from backend.db.store import Store

    store = Store(tmp_path / "chat_fixes.db")
    monkeypatch.setattr(api_main, "store", store)
    monkeypatch.setattr(api_main, "_private_access", lambda _req: True)
    store.create_run("rchat", {"product_name": "DhartiJeev", "description": "Bio-fertilizer"})
    store.set_status("rchat", "completed")
    store.save_snapshot("rchat", {
        "run_id": "rchat",
        "status": "completed",
        "brief": {"product_name": "DhartiJeev", "description": "Bio-fertilizer"},
        "assets": [
            {
                "id": "whatsapp_notification",
                "type": "whatsapp_notification",
                "version": 1,
                "status": "approved",
                "origin_agent": "social_copywriter",
                "content": {"text": "Initial msg", "messages": ["Old opt 1"]},
            },
            {
                "id": "instagram_post",
                "type": "instagram_post",
                "version": 1,
                "status": "approved",
                "origin_agent": "social_copywriter",
                "content": {"text": "IG caption"},
            },
        ],
        "critiques": [],
    })
    monkeypatch.setattr(api_main.llm_mod, "is_live", lambda _: False)
    monkeypatch.setattr(visual_designer, "_select_image_backend", lambda: (None, None, ""))

    async def fake_complete(system, user, *, node, canned_text=None, **kwargs):
        return canned_text or "{}", {"model": "demo", "prompt_hash": "x", "latency_ms": 1, "mode": "demo"}

    monkeypatch.setattr(api_main.llm_mod, "complete", fake_complete)

    async def go():
        async with _client() as client:
            r1 = await client.post("/api/chat", json={
                "message": "Generate 3 more WhatsApp messages",
                "run_id": "rchat",
            })
            assert r1.status_code == 200, r1.text
            assert r1.json()["agent"] == "social_copywriter"

            r2 = await client.post("/api/chat", json={
                "message": "Generate an Instagram image",
                "run_id": "rchat",
            })
            assert r2.status_code == 200, r2.text
            assert r2.json()["agent"] == "visual_designer"

    asyncio.run(go())
    snap = store.get_snapshot("rchat")
    by_id = {a["id"]: a for a in snap["assets"]}
    assert len(by_id["whatsapp_notification"]["content"]["messages"]) == 4
    assert "visual_hero" in by_id

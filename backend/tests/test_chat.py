"""Chat endpoint tests (Workstream B).

Hermetic: temp settings file (critic offline -> rule-based router fallback),
fresh SQLite store per test, no LLM calls. Covers answer vs route decisions,
direct agent invocation with event draining, snapshot merging, and 404s.
"""
import asyncio
import json
import os
import tempfile

# Isolate the API's DB before importing the app (module-level Store reads env).
os.environ.setdefault("CAMPAIGN_DB", os.path.join(tempfile.mkdtemp(), "test.db"))

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient, ConnectError  # noqa: E402

import backend.config as cfg  # noqa: E402
from backend.api import main as api_main  # noqa: E402
from backend.db.store import Store, utcnow  # noqa: E402

BRIEF = {
    "product_name": "VedaGlow Kumkumadi Face Oil",
    "description": "Ayurvedic luxury kumkumadi face oil",
    "target_audience": "Women 25-44",
    "tone_hints": "calm, luxurious",
    "launch_window": "2026-10-20",
}

SNAPSHOT = {
    "run_id": "chatrun1",
    "status": "completed",
    "brief": BRIEF,
    "brand_voice": {"persona": "wise vaidya", "vocabulary": ["ritual"],
                    "taboos": ["no discount-bait"]},
    "market_snapshot": {"trending_topics": ["slow beauty"]},
    "assets": [],
    "asset_history": [],
    "critiques": [],
    "keyword_network": None,
    "timing_grid": [],
    "package": None,
}


@pytest.fixture
def api_store(monkeypatch, tmp_path):
    """Fresh hermetic store + settings for each test."""
    path = str(tmp_path / "settings.json")
    monkeypatch.setattr(cfg, "_SETTINGS_PATH", path)
    monkeypatch.setattr(cfg, "_SETTINGS_DIR", str(tmp_path))
    store = Store(str(tmp_path / "chat.db"))
    monkeypatch.setattr(api_main, "store", store)
    return store


def _seed_run(store: Store, run_id: str = "chatrun1") -> None:
    store.create_run(run_id, BRIEF, "completed", utcnow())
    snap = dict(SNAPSHOT)
    snap["run_id"] = run_id
    store.save_snapshot(run_id, snap)


def _client() -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=api_main.app), base_url="http://127.0.0.1"
    )


def test_chat_answer_without_routing(api_store):
    _seed_run(api_store)

    async def go():
        async with _client() as client:
            r = await client.post("/api/chat",
                                  json={"message": "summarize the latest run"})
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["action_taken"] == "answered"
            assert body["reply"]
            assert set(body) == {"reply", "action_taken"}

    asyncio.run(go())


def test_chat_routes_to_agent_and_merges(api_store):
    _seed_run(api_store)

    async def go():
        async with _client() as client:
            r = await client.post(
                "/api/chat",
                json={"message": "rewrite the instagram caption to be punchier",
                      "run_id": "chatrun1"},
            )
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["action_taken"] == "routed"
            assert body["agent"] == "social_copywriter"
            assert body["instruction"]
            assert body["reply"]
            events = body["events"]
            assert events, "expected drained node events"
            types = [e["type"] for e in events]
            assert "node_started" in types and "node_completed" in types
            assert all(e.get("node") == "social_copywriter" for e in events
                       if e.get("node"))
            # snapshot merged: 3 fresh social assets persisted
            snap = api_store.get_snapshot("chatrun1")
            ids = {a["id"] for a in snap["assets"]}
            assert ids == {"instagram_post", "linkedin_post",
                           "whatsapp_notification"}
            assert len(snap["asset_history"]) == 3
            # routed events persisted to the run's event stream
            stored_types = [e["type"] for e in api_store.get_events("chatrun1")]
            assert "node_completed" in stored_types

    asyncio.run(go())


def test_live_chat_edit_reaches_the_agent_and_versions_the_target(api_store, monkeypatch):
    _seed_run(api_store)
    snapshot = api_store.get_snapshot("chatrun1")
    snapshot["assets"] = [
        {"id": "instagram_post", "version": 2, "content": {"text": "Previous caption"},
         "origin_agent": "social_copywriter"},
        {"id": "linkedin_post", "version": 1, "content": {"text": "Keep this"},
         "origin_agent": "social_copywriter"},
    ]
    api_store.save_snapshot("chatrun1", snapshot)
    monkeypatch.setattr(api_main.llm_mod, "is_live", lambda _: True)

    async def complete(system, user, *, node, **kwargs):
        if node == "critic":
            return json.dumps({
                "action": "route", "agent": "social_copywriter",
                "instruction": "Rewrite the caption around the refill program.",
                "target_asset_ids": ["instagram_post"],
            }), {}
        assert "Rewrite the caption around the refill program." in system
        assert "Previous caption" in system
        return json.dumps({
            "instagram_post": "Refill it. Reuse it.", "linkedin_post": "Unrequested rewrite",
            "whatsapp_notification": "Unrequested message",
        }), {"model": "test", "prompt_hash": "fixture", "latency_ms": 0}

    monkeypatch.setattr(api_main.llm_mod, "complete", complete)

    async def go():
        async with _client() as client:
            response = await client.post("/api/chat", json={
                "message": "Rewrite the Instagram caption around the refill program.",
                "run_id": "chatrun1",
            })
            assert response.status_code == 200, response.text

    asyncio.run(go())
    latest = {asset["id"]: asset for asset in api_store.get_snapshot("chatrun1")["assets"]}
    assert set(latest) == {"instagram_post", "linkedin_post"}
    assert latest["instagram_post"]["version"] == 3
    assert latest["instagram_post"]["content"]["text"] == "Refill it. Reuse it."
    assert latest["linkedin_post"]["content"]["text"] == "Keep this"


def test_chat_routing_video_keyword(api_store):
    _seed_run(api_store)

    async def go():
        async with _client() as client:
            r = await client.post("/api/chat",
                                  json={"message": "make a new video concept",
                                        "run_id": "chatrun1"})
            body = r.json()
            assert body["action_taken"] == "routed"
            assert body["agent"] == "video_director"
            snap = api_store.get_snapshot("chatrun1")
            assert {a["id"] for a in snap["assets"]} == {"video_concept_1",
                                                        "video_concept_2"}

    asyncio.run(go())


def test_chat_defaults_to_latest_run(api_store):
    _seed_run(api_store, "chatrun1")
    _seed_run(api_store, "chatrun2")  # newer -> latest

    async def go():
        async with _client() as client:
            r = await client.post("/api/chat",
                                  json={"message": "summarize the latest run"})
            assert r.status_code == 200
            assert r.json()["action_taken"] == "answered"

    asyncio.run(go())


def test_chat_unknown_run_404(api_store):
    async def go():
        async with _client() as client:
            r = await client.post("/api/chat",
                                  json={"message": "hi", "run_id": "nope"})
            assert r.status_code == 404

    asyncio.run(go())


def test_chat_no_runs_404(api_store):
    async def go():
        async with _client() as client:
            r = await client.post("/api/chat", json={"message": "hi"})
            assert r.status_code == 404

    asyncio.run(go())


def test_chat_never_exposes_keys(api_store, monkeypatch):
    _seed_run(api_store)
    cfg.create_key("Groq", "groq", "gsk-never-shown")
    cfg.update_global({"key_id": cfg.list_keys()[0]["id"]})

    # Hermetic: the live path is attempted (critic has a key) but the
    # provider call fails fast — no real network in tests.
    async def fail_fast(*a, **k):
        raise ConnectError("hermetic: no network in tests")

    monkeypatch.setattr(api_main.llm_mod, "complete", fail_fast)

    async def go():
        async with _client() as client:
            for msg, expected_status in (
                ("summarize the latest run", 200),
                ("rewrite the instagram caption", 502),
            ):
                r = await client.post("/api/chat",
                                      json={"message": msg,
                                            "run_id": "chatrun1"})
                assert r.status_code == expected_status
                assert "gsk-never-shown" not in r.text
                assert "gsk-never-shown" not in json.dumps(
                    api_store.get_events("chatrun1"))

    asyncio.run(go())


def test_chat_router_stall_falls_back_to_keywords(api_store, monkeypatch):
    """A stalled router LLM call must not hang the endpoint: it falls back
    to keyword routing within _CHAT_ROUTER_TIMEOUT_S."""
    _seed_run(api_store)
    cfg.create_key("Groq", "groq", "gsk-dummy")
    cfg.update_global({"key_id": cfg.list_keys()[0]["id"]})
    assert api_main.llm_mod.is_live("critic")

    async def stall(*a, **k):
        await asyncio.sleep(30)

    monkeypatch.setattr(api_main.llm_mod, "complete", stall)
    monkeypatch.setattr(api_main, "_CHAT_ROUTER_TIMEOUT_S", 0.2)

    async def go():
        async with _client() as client:
            r = await client.post("/api/chat",
                                  json={"message": "hello there",
                                        "run_id": "chatrun1"})
            assert r.status_code == 200
            d = r.json()
            assert d["action_taken"] == "answered"
            assert d["reply"]

    asyncio.run(go())

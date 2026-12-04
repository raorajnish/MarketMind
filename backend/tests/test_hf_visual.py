"""Hugging Face visual-designer tests (Workstream: HF image integration).

Hermetic: all HTTP is mocked, settings are isolated to a tmp file, and no
real tokens exist anywhere. Covers: HF client success, 401/403 fast-fail
(no retry), 503 cold-start retry, missing-key graceful degradation
(prompt-only, mode demo, never faked images), and the 3-image cap.
"""
import asyncio
import json
import os

import httpx
import pytest

from backend import config as cfg_mod
from backend.agents import hf_images as hf
from backend.agents import visual_designer as vd

MOCK_TOKEN = "hf_mock_token_for_tests_only"
FAKE_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 2048  # fake but well-sized bytes


# ------------------------------------------------------------- fakes
class _FakeResponse:
    def __init__(self, status=200, body=b"", ctype="image/png", json_body=None):
        self.status_code = status
        self._body = body
        self.headers = {"content-type": ctype}
        self._json = json_body
        self.text = body.decode("utf-8", "replace") if isinstance(body, bytes) else str(body)

    def json(self):
        if self._json is not None:
            return self._json
        return json.loads(self.text or "{}")

    @property
    def content(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            raise httpx.HTTPStatusError("err", request=None, response=self)


class _FakeClient:
    """Async-context-manager stub for httpx.AsyncClient. `script` is a list of
    _FakeResponse (or Exceptions) served in order; calls are recorded."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.auth_headers = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, headers=None, json=None):
        self.calls.append({"url": url, "json": json})
        self.auth_headers.append((headers or {}).get("Authorization"))
        nxt = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


def _patch_client(monkeypatch, script):
    holder = {}
    import httpx as _httpx

    shared = _FakeClient(script)
    holder["client"] = shared

    def factory(*a, **k):
        return shared

    monkeypatch.setattr(_httpx, "AsyncClient", factory)
    return holder


def _isolate_settings(monkeypatch, tmp_path):
    fake = tmp_path / "settings.json"
    fake.write_text("{}")
    monkeypatch.setattr(cfg_mod, "_SETTINGS_PATH", str(fake))
    monkeypatch.setattr(cfg_mod, "_SETTINGS_DIR", str(tmp_path))
    monkeypatch.delenv("AGNES_API_KEY", raising=False)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)


def _approved_state():
    from backend.orchestrator.state import GraphState

    assets = [{
        "id": "instagram_post", "type": "instagram_post", "version": 1,
        "content": {"text": "Glow, the ritual way."}, "status": "approved",
        "origin_agent": "social_copywriter", "region": None,
        "source_asset_id": None,
    }]
    return GraphState(
        run_id="run_testviz",
        brief={"product_name": "VedaGlow", "description": "face oil"},
        brand_voice={"persona": "calm ritual", "vocabulary": ["glow"],
                     "taboos": []},
        assets=assets,
        critiques=[],
    )


def _node_config(q):
    return {"configurable": {"event_queue": q, "run_id": "run_testviz",
                             "mode": "demo"}}


def _drain(q):
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


# ------------------------------------------------------------- hf client
def test_generate_image_success(monkeypatch):
    holder = _patch_client(monkeypatch, [_FakeResponse(200, FAKE_PNG)])

    async def go():
        data, info = await hf.generate_image("a golden drop", MOCK_TOKEN,
                                             timeout=5)
        return data, info

    data, info = asyncio.run(go())
    assert data == FAKE_PNG
    assert info["model"] == hf.HF_MODEL
    assert info["latency_ms"] >= 0
    assert info["retries"] == 0
    call = holder["client"].calls[0]
    assert call["url"] == hf.HF_ENDPOINT
    assert call["json"] == {"inputs": "a golden drop"}
    # token travels only in the Authorization header, never in url/body
    assert holder["client"].auth_headers[0] == f"Bearer {MOCK_TOKEN}"
    assert MOCK_TOKEN not in call["url"]
    assert MOCK_TOKEN not in json.dumps(call["json"])


def test_generate_image_401_fails_fast_no_retry(monkeypatch):
    holder = _patch_client(
        monkeypatch,
        [_FakeResponse(401, b'{"error":"invalid token"}',
                       ctype="application/json",
                       json_body={"error": "invalid token"})])

    async def go():
        with pytest.raises(hf.HfImageError) as ei:
            await hf.generate_image("x", "bad-token", timeout=5)
        return ei.value

    err = asyncio.run(go())
    assert err.auth is True and err.status == 401
    assert len(holder["client"].calls) == 1, "401 must not be retried"


def test_generate_image_403_gated_model_hint(monkeypatch):
    _patch_client(
        monkeypatch,
        [_FakeResponse(403, b"{}", ctype="application/json", json_body={})])

    async def go():
        with pytest.raises(hf.HfImageError) as ei:
            await hf.generate_image("x", MOCK_TOKEN, timeout=5)
        return ei.value

    err = asyncio.run(go())
    assert err.auth is True and err.status == 403
    assert "Agree and access" in str(err), \
        "403 must tell the user how to ungate FLUX.1-schnell"


def test_generate_image_503_cold_start_retries_then_succeeds(monkeypatch):
    holder = _patch_client(monkeypatch, [
        _FakeResponse(503, b"{}", ctype="application/json",
                      json_body={"error": "model loading", "estimated_time": 0.01}),
        _FakeResponse(200, FAKE_PNG),
    ])

    async def go():
        return await hf.generate_image("x", MOCK_TOKEN, timeout=5)

    data, info = asyncio.run(go())
    assert data == FAKE_PNG
    assert info["retries"] == 1
    assert len(holder["client"].calls) == 2


def test_resolve_hf_token_missing_returns_empty(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    assert hf.resolve_hf_token() == ""


def test_resolve_hf_token_from_vault(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    cfg_mod.create_key("HF test", "huggingface", MOCK_TOKEN)
    assert hf.resolve_hf_token() == MOCK_TOKEN


def test_provider_registry_has_huggingface():
    assert "huggingface" in cfg_mod.PROVIDERS
    info = cfg_mod.PROVIDERS["huggingface"]
    assert info["label"] == "Hugging Face"
    assert "router.huggingface.co" in info["base_url"]
    assert "FLUX.1-schnell" in info["models"][0]
    assert "visual_designer" in cfg_mod.AGENT_NAMES


# ------------------------------------------------------------- node behavior
def test_visual_designer_no_key_degrades_to_prompt_only(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    monkeypatch.setattr(hf, "resolve_hf_token", lambda: "")
    monkeypatch.setattr(hf, "ASSETS_DIR", tmp_path / "assets")

    async def go():
        q = asyncio.Queue()
        updates = await vd.node(_approved_state(), _node_config(q))
        return updates, _drain(q)

    updates, events = asyncio.run(go())
    assets = updates["assets"]
    assert len(assets) == 3, "must always emit the 3 visual prompts"
    for a in assets:
        assert a["type"] == "image"
        assert a["status"] == "approved"
        assert a["origin_agent"] == "visual_designer"
        c = a["content"]
        assert c["prompt"], "prompt text must always be present"
        assert c["image_mode"] == "demo"
        assert c["file"] is None and c["url"] is None, \
            "no key => no faked image bytes/paths"
        assert "Hugging Face" in (c.get("note") or "")
    img_events = [e for e in events if e["type"] == "image_generated"]
    assert len(img_events) == 3
    assert all(e["data"]["image_mode"] == "demo" for e in img_events)
    assert all(e["data"].get("error") == "no_hf_key" for e in img_events)
    # run-level fault isolation intact: node completed, never raised
    types = [e["type"] for e in events]
    assert "node_completed" in types and "node_failed" not in types


def test_visual_designer_caps_at_three_images(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    monkeypatch.setattr(hf, "resolve_hf_token", lambda: MOCK_TOKEN)
    monkeypatch.setattr(hf, "ASSETS_DIR", tmp_path / "assets")
    calls = []

    async def fake_complete(system, user, node=None, canned_text=None,
                            temperature=0.7):
        prompts = [{"id": f"visual_extra_{i}", "title": f"Extra {i}",
                    "prompt": f"prompt {i}"} for i in range(5)]
        # smuggle two valid spec ids among the five
        prompts[0]["id"] = "visual_hero"
        prompts[1]["id"] = "visual_blog"
        return json.dumps({"prompts": prompts}), {
            "model": "mock", "prompt_hash": "abc", "mode": "demo",
            "latency_ms": 1, "retries": 0}

    async def fake_generate(prompt, token, timeout=90.0):
        calls.append(prompt)
        return FAKE_PNG, {"model": hf.HF_MODEL, "latency_ms": 5, "retries": 0}

    import backend.agents.llm as llm_mod
    monkeypatch.setattr(llm_mod, "complete", fake_complete)
    monkeypatch.setattr(hf, "generate_image", fake_generate)

    async def go():
        q = asyncio.Queue()
        return await vd.node(_approved_state(), _node_config(q))

    updates = asyncio.run(go())
    assert len(calls) <= 3, f"must never render more than 3, got {len(calls)}"
    assert len(updates["assets"]) == len(calls)
    for a in updates["assets"]:
        assert a["content"]["image_mode"] == "live"
        p = tmp_path / "assets" / "run_testviz" / f"{a['id']}.png"
        assert p.is_file(), f"expected PNG on disk: {p}"
        assert a["content"]["url"] == \
            f"/api/campaigns/run_testviz/assets/{a['id']}.png"


def test_visual_designer_links_social_creatives_when_prompt_chat_fails(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    monkeypatch.setattr(hf, "ASSETS_DIR", tmp_path / "assets")
    monkeypatch.setattr(vd, "_select_image_backend", lambda: (hf, MOCK_TOKEN, hf.HF_MODEL))
    state = _approved_state()
    state.assets.append({
        **state.assets[0], "id": "linkedin_post", "type": "linkedin_post",
        "content": {"text": "Discover the story behind the launch."},
    })

    async def fail_chat(*args, **kwargs):
        request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
        raise httpx.HTTPStatusError("Rejected prompt", request=request,
                                    response=httpx.Response(400, request=request))

    async def generate(prompt, token):
        return FAKE_PNG, {"model": hf.HF_MODEL, "latency_ms": 5, "retries": 0}

    monkeypatch.setattr(vd._llm, "complete", fail_chat)
    monkeypatch.setattr(hf, "generate_image", generate)

    updates = asyncio.run(vd.node(state, _node_config(asyncio.Queue())))
    images = {asset["source_asset_id"]: asset["content"] for asset in updates["assets"]}
    assert "Glow, the ritual way." in images["instagram_post"]["prompt"]
    assert "Discover the story behind the launch." in images["linkedin_post"]["prompt"]
    assert images["instagram_post"]["url"].endswith("/visual_hero.png")
    assert images["linkedin_post"]["url"].endswith("/visual_banner.png")


def test_visual_designer_auth_failure_degrades_not_crashes(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    monkeypatch.setattr(hf, "resolve_hf_token", lambda: "bad-token")
    monkeypatch.setattr(hf, "ASSETS_DIR", tmp_path / "assets")

    async def fake_generate(prompt, token, timeout=90.0):
        raise hf.HfImageError("Hugging Face rejected the token (401).",
                              status=401)

    monkeypatch.setattr(hf, "generate_image", fake_generate)

    async def go():
        q = asyncio.Queue()
        updates = await vd.node(_approved_state(), _node_config(q))
        return updates, _drain(q)

    updates, events = asyncio.run(go())
    assert len(updates["assets"]) == 3
    for a in updates["assets"]:
        assert a["content"]["image_mode"] == "demo"
        assert a["content"]["file"] is None
        assert "401" in (a["content"].get("note") or "")
    types = [e["type"] for e in events]
    assert "node_completed" in types and "node_failed" not in types


def test_visual_designer_idempotent_skip(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    state = _approved_state()
    state.assets.append({
        "id": "visual_hero", "type": "image", "version": 1,
        "content": {"title": "x", "prompt": "y", "image_mode": "demo",
                    "file": None, "url": None},
        "status": "approved", "origin_agent": "visual_designer",
        "region": None, "source_asset_id": None,
    })

    async def go():
        q = asyncio.Queue()
        updates = await vd.node(state, _node_config(q))
        return updates, _drain(q)

    updates, events = asyncio.run(go())
    assert updates == {}, "second run must not duplicate visuals"
    assert "node_completed" in [e["type"] for e in events]

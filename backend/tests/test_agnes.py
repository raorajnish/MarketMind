"""Agnes AI provider tests (image + video client, visual_designer precedence).

Hermetic: all HTTP is mocked, settings are isolated to a tmp file, and no
real keys exist anywhere. Covers: provider registry shape, image success
(mock generation JSON + mocked file download), 401 fail-fast (no retry),
video submit returning video_id/queued, video poll returning completed with
video_url, key resolution (vault / missing), visual_designer preferring
Agnes when both keys exist, and falling back to Hugging Face otherwise.
"""
import asyncio
import json

import pytest

from backend import config as cfg_mod
from backend.agents import agnes_images as ag
from backend.agents import hf_images as hf
from backend.agents import visual_designer as vd

MOCK_KEY = "agnes_mock_key_for_tests_only"
FAKE_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 2048  # fake but well-sized bytes
FAKE_URL = "https://cdn.example.test/img/abc123.png"


# ------------------------------------------------------------- fakes
class _FakeResponse:
    def __init__(self, status=200, body=b"", ctype="application/json",
                 json_body=None):
        self.status_code = status
        self._body = body
        self.headers = {"content-type": ctype}
        self._json = json_body
        self.text = (body.decode("utf-8", "replace") if isinstance(body, bytes)
                     else str(body))

    def json(self):
        if self._json is not None:
            return self._json
        return json.loads(self.text or "{}")

    @property
    def content(self):
        return self._body


class _FakeClient:
    """Async-context-manager stub for httpx.AsyncClient. `script` is a list of
    _FakeResponse (or Exceptions) served in order across post/get; calls are
    recorded with method."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.auth_headers = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    def _next(self, method, url, headers=None, json=None, params=None):
        self.calls.append({"method": method, "url": url, "json": json,
                           "params": params})
        self.auth_headers.append((headers or {}).get("Authorization"))
        nxt = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    async def post(self, url, headers=None, json=None):
        return self._next("POST", url, headers, json)

    async def get(self, url, headers=None, params=None):
        return self._next("GET", url, headers, None, params)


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


# ------------------------------------------------------------- registry
def test_provider_registry_has_agnes():
    assert "agnes" in cfg_mod.PROVIDERS
    info = cfg_mod.PROVIDERS["agnes"]
    assert info["label"] == "Agnes AI"
    assert info["base_url"] == "https://apihub.agnes-ai.com"
    assert "agnes-image-2.1-flash" in info["models"]
    assert "agnes-video-v2.0" in info["models"]


# ------------------------------------------------------------- key resolution
def test_resolve_agnes_key_missing_returns_empty(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    assert ag.resolve_agnes_key() == ""


def test_resolve_agnes_key_from_vault(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    cfg_mod.create_key("Agnes test", "agnes", MOCK_KEY)
    assert ag.resolve_agnes_key() == MOCK_KEY


# ------------------------------------------------------------- image client
def _gen_json(url=FAKE_URL):
    return {"data": [{"url": url}], "created": 1, "task_id": "task_x"}


def test_generate_image_success(monkeypatch):
    holder = _patch_client(monkeypatch, [
        _FakeResponse(200, json_body=_gen_json()),
        _FakeResponse(200, FAKE_PNG, ctype="image/png"),
    ])

    async def go():
        return await ag.generate_image("a golden drop", MOCK_KEY, timeout=5)

    data, info = asyncio.run(go())
    assert data == FAKE_PNG
    assert info["model"] == ag.IMAGE_MODEL
    assert info["latency_ms"] >= 0
    assert info["retries"] == 0
    post, get = holder["client"].calls
    assert post["method"] == "POST"
    assert post["url"] == f"{ag.AGNES_BASE}/v1/images/generations"
    assert post["json"] == {"model": ag.IMAGE_MODEL, "prompt": "a golden drop"}
    assert get["method"] == "GET" and get["url"] == FAKE_URL
    # key travels only in the Authorization header, never in url/body
    assert holder["client"].auth_headers[0] == f"Bearer {MOCK_KEY}"
    assert MOCK_KEY not in post["url"]
    assert MOCK_KEY not in json.dumps(post["json"])
    # the output CDN URL is pre-signed: the file download must NOT send the
    # Bearer token (the CDN answers 401 when it is present — 2026-10-09)
    assert holder["client"].auth_headers[1] is None


def test_generate_image_401_fails_fast_no_retry(monkeypatch):
    holder = _patch_client(monkeypatch, [
        _FakeResponse(401, b'{"error":"bad key"}',
                      json_body={"error": "bad key"}),
    ])

    async def go():
        with pytest.raises(ag.AgnesImageError) as ei:
            await ag.generate_image("x", "bad-key", timeout=5)
        return ei.value

    err = asyncio.run(go())
    assert err.auth is True and err.status == 401
    assert "Agnes AI" in str(err)
    assert len(holder["client"].calls) == 1, "401 must not be retried"


def test_generate_image_429_retries_then_succeeds(monkeypatch):
    holder = _patch_client(monkeypatch, [
        _FakeResponse(429, b"{}", json_body={}),
        _FakeResponse(200, json_body=_gen_json()),
        _FakeResponse(200, FAKE_PNG, ctype="image/png"),
    ])

    async def go():
        return await ag.generate_image("x", MOCK_KEY, timeout=5)

    data, info = asyncio.run(go())
    assert data == FAKE_PNG
    assert info["retries"] == 1
    posts = [c for c in holder["client"].calls if c["method"] == "POST"]
    assert len(posts) == 2


def test_generate_image_unexpected_shape_raises(monkeypatch):
    _patch_client(monkeypatch, [
        _FakeResponse(200, json_body={"data": []}),
    ])

    async def go():
        with pytest.raises(ag.AgnesImageError):
            await ag.generate_image("x", MOCK_KEY, timeout=5)

    asyncio.run(go())


# ------------------------------------------------------------- video client
def test_submit_video_returns_video_id_queued(monkeypatch):
    holder = _patch_client(monkeypatch, [
        _FakeResponse(200, json_body={
            "video_id": "video_test123", "status": "queued",
            "task_id": "task_v1", "model": ag.VIDEO_MODEL}),
    ])

    async def go():
        return await ag.submit_video("farmland sunrise", MOCK_KEY, timeout=5)

    video_id, info = asyncio.run(go())
    assert video_id == "video_test123"
    assert info["status"] == "queued"
    assert info["model"] == ag.VIDEO_MODEL
    call = holder["client"].calls[0]
    assert call["url"] == f"{ag.AGNES_BASE}/v1/videos"
    assert call["json"]["model"] == ag.VIDEO_MODEL
    assert call["json"]["prompt"] == "farmland sunrise"
    assert holder["client"].auth_headers[0] == f"Bearer {MOCK_KEY}"


def test_submit_video_401_fails_fast(monkeypatch):
    _patch_client(monkeypatch, [
        _FakeResponse(401, b"{}", json_body={"error": "bad key"}),
    ])

    async def go():
        with pytest.raises(ag.AgnesVideoError) as ei:
            await ag.submit_video("x", "bad-key", timeout=5)
        return ei.value

    err = asyncio.run(go())
    assert err.auth is True and err.status == 401


def test_poll_video_completed_returns_payload(monkeypatch):
    holder = _patch_client(monkeypatch, [
        _FakeResponse(200, json_body={
            "video_id": "video_test123", "status": "completed",
            "progress": 100, "video_url": "https://cdn.example.test/v.mp4"}),
    ])

    async def go():
        return await ag.poll_video("video_test123", MOCK_KEY, timeout=5)

    payload = asyncio.run(go())
    assert payload["status"] == "completed"
    assert payload["video_url"] == "https://cdn.example.test/v.mp4"
    call = holder["client"].calls[0]
    assert call["method"] == "GET"
    assert "agnesapi" in call["url"]
    assert call["params"] == {"video_id": "video_test123"}


# ------------------------------------------------------------- node precedence
def test_visual_designer_prefers_agnes_when_both_keys(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    monkeypatch.setattr(ag, "resolve_agnes_key", lambda: MOCK_KEY)
    monkeypatch.setattr(hf, "resolve_hf_token", lambda: "hf_mock_token")
    monkeypatch.setattr(ag, "ASSETS_DIR", tmp_path / "assets")
    calls = {"agnes": 0}

    async def fake_agnes_generate(prompt, key, timeout=90.0):
        calls["agnes"] += 1
        assert key == MOCK_KEY
        return FAKE_PNG, {"model": ag.IMAGE_MODEL, "latency_ms": 5,
                          "retries": 0}

    async def boom_hf_generate(prompt, token, timeout=90.0):
        raise AssertionError("HF path must not run when Agnes key exists")

    monkeypatch.setattr(ag, "generate_image", fake_agnes_generate)
    monkeypatch.setattr(hf, "generate_image", boom_hf_generate)

    async def go():
        q = asyncio.Queue()
        updates = await vd.node(_approved_state(), _node_config(q))
        return updates, _drain(q)

    updates, events = asyncio.run(go())
    assert calls["agnes"] == 3
    for a in updates["assets"]:
        assert a["content"]["model"] == ag.IMAGE_MODEL
        assert a["content"]["image_mode"] == "live"
        p = tmp_path / "assets" / "run_testviz" / f"{a['id']}.png"
        assert p.is_file()
    img_events = [e for e in events if e["type"] == "image_generated"]
    assert all(e["data"]["model"] == ag.IMAGE_MODEL for e in img_events)


def test_visual_designer_falls_back_to_hf(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    monkeypatch.setattr(ag, "resolve_agnes_key", lambda: "")
    monkeypatch.setattr(hf, "resolve_hf_token", lambda: "hf_mock_token")
    monkeypatch.setattr(hf, "ASSETS_DIR", tmp_path / "assets")
    calls = {"hf": 0}

    async def fake_hf_generate(prompt, token, timeout=90.0):
        calls["hf"] += 1
        return FAKE_PNG, {"model": hf.HF_MODEL, "latency_ms": 5, "retries": 0}

    async def boom_agnes_generate(prompt, key, timeout=90.0):
        raise AssertionError("Agnes path must not run without an Agnes key")

    monkeypatch.setattr(hf, "generate_image", fake_hf_generate)
    monkeypatch.setattr(ag, "generate_image", boom_agnes_generate)

    async def go():
        q = asyncio.Queue()
        return await vd.node(_approved_state(), _node_config(q))

    updates = asyncio.run(go())
    assert calls["hf"] == 3
    for a in updates["assets"]:
        assert a["content"]["model"] == hf.HF_MODEL
        assert a["content"]["image_mode"] == "live"


def test_visual_designer_agnes_auth_failure_degrades(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    monkeypatch.setattr(ag, "resolve_agnes_key", lambda: "bad-key")
    monkeypatch.setattr(ag, "ASSETS_DIR", tmp_path / "assets")

    async def fake_generate(prompt, key, timeout=90.0):
        raise ag.AgnesImageError("Agnes AI rejected the key (401).",
                                 status=401)

    monkeypatch.setattr(ag, "generate_image", fake_generate)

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

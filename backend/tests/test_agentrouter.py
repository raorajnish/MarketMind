"""AgentRouter text-provider tests.

Hermetic: settings are isolated to a tmp file, all HTTP is mocked, and no
real tokens exist anywhere. Covers: registry entry shape, per-key base_url
override (custom gateway URLs), default registry base URL, per-agent
provider selection through the vault, mocked chat completion via the
AgentRouter endpoint (Bearer auth, /chat/completions), 401 fast-fail, and
GET /api/providers listing agentrouter.

AgentRouter is text chat-completions ONLY — there is deliberately no media
path: complete() must hit /chat/completions and nothing else.
"""
import asyncio
import json
import os
import tempfile

import pytest

# Isolate the API's DB before importing the app (module-level Store reads env).
os.environ.setdefault("CAMPAIGN_DB",
                      os.path.join(tempfile.mkdtemp(), "ar_test.db"))

import backend.config as cfg  # noqa: E402
from backend.agents import llm as llm_mod  # noqa: E402

MOCK_KEY = "sk-ar-test-key-0001"


# ------------------------------------------------------------- fakes
class _FakeChatResponse:
    def __init__(self, status=200, text="ok-text"):
        self.status_code = status
        self._text = text
        self.headers = {"content-type": "application/json"}

    def json(self):
        return {
            "choices": [{"message": {"content": self._text}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 4},
        }

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            raise httpx.HTTPStatusError("err", request=None, response=self)


class _FakeChatClient:
    """Async-context-manager stub for httpx.AsyncClient; records calls."""

    def __init__(self, response):
        self.response = response
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, headers=None, json=None):
        self.calls.append({"url": url,
                           "headers": dict(headers or {}),
                           "json": json})
        return self.response


@pytest.fixture
def iso_cfg(monkeypatch, tmp_path):
    """backend.config pointed at an isolated settings file."""
    path = str(tmp_path / "settings.json")
    monkeypatch.setattr(cfg, "_SETTINGS_PATH", path)
    monkeypatch.setattr(cfg, "_SETTINGS_DIR", str(tmp_path))
    return cfg


def _add_ar_key(cfgmod, base_url=None):
    entry = cfgmod.create_key("AgentRouter test", "agentrouter", MOCK_KEY,
                              base_url=base_url)
    cfgmod.update_global({"provider": "agentrouter",
                          "key_id": entry["id"],
                          "model": "claude-opus-5"})
    return entry


# ------------------------------------------------------------- registry
def test_agentrouter_registry_entry():
    info = cfg.PROVIDERS["agentrouter"]
    assert info["label"] == "AgentRouter"
    assert info["base_url"] == "https://agentrouter.org/v1"
    assert isinstance(info["models"], list) and info["models"]


@pytest.mark.parametrize(("reply", "expected_ok"), [("ok", True), ("", False)])
def test_connection_requires_reply_text(monkeypatch, reply, expected_ok):
    from backend.api import main as api_main

    monkeypatch.setattr(api_main, "resolve_llm", lambda *args, **kwargs: {
        "provider": "groq", "base_url": "https://api.groq.com/openai/v1",
        "api_key": MOCK_KEY, "model": "openai/gpt-oss-120b",
    })
    client = _patch_chat(monkeypatch, _FakeChatResponse(text=reply))["client"]
    result = asyncio.run(api_main.test_settings(api_main.SettingsTest()))
    assert result["ok"] is expected_ok
    assert client.calls[0]["json"]["max_tokens"] > 5


def test_agentrouter_accepted_as_provider(iso_cfg):
    # update_global / update_agent / create_key must all accept it.
    iso_cfg.update_global({"provider": "agentrouter"})
    assert iso_cfg.get_settings()["global"]["provider"] == "agentrouter"
    iso_cfg.create_key("AR", "agentrouter", MOCK_KEY)
    iso_cfg.update_agent("critic", {"use_global": False,
                                    "provider": "agentrouter"})


# ------------------------------------------------------------- resolution
def test_default_base_url_from_registry(iso_cfg):
    _add_ar_key(iso_cfg)
    merged = iso_cfg.resolve_llm("market_intel")
    assert merged["provider"] == "agentrouter"
    assert merged["base_url"] == "https://agentrouter.org/v1"
    assert merged["api_key"] == MOCK_KEY


def test_per_key_base_url_override_wins(iso_cfg):
    # The user runs custom gateway URLs: a base_url stored on the vault
    # key entry beats the registry default.
    _add_ar_key(iso_cfg, base_url="https://my-gateway.example/v1/")
    merged = iso_cfg.resolve_llm("market_intel")
    assert merged["base_url"] == "https://my-gateway.example/v1"


def test_per_agent_provider_selection(iso_cfg):
    entry = iso_cfg.create_key("AR critic", "agentrouter", MOCK_KEY)
    iso_cfg.update_global({"provider": "groq"})
    iso_cfg.update_agent("critic", {"use_global": False,
                                    "provider": "agentrouter",
                                    "key_id": entry["id"]})
    assert iso_cfg.resolve_llm("critic")["provider"] == "agentrouter"
    assert iso_cfg.resolve_llm("critic")["api_key"] == MOCK_KEY
    # other agents still follow global
    assert iso_cfg.resolve_llm("market_intel")["provider"] == "groq"


def test_masking_never_leaks_agentrouter_key(iso_cfg):
    _add_ar_key(iso_cfg)
    s = iso_cfg.get_settings()
    assert s["global"]["api_key"] is None
    assert s["global"]["key_set"] is True
    assert MOCK_KEY not in json.dumps(s)


# ------------------------------------------------------------- live call (mocked)
def _patch_chat(monkeypatch, response):
    holder = {}
    import httpx as _httpx

    shared = _FakeChatClient(response)
    holder["client"] = shared
    monkeypatch.setattr(_httpx, "AsyncClient",
                        lambda *a, **k: shared)
    return holder


def test_chat_completion_via_agentrouter(iso_cfg, monkeypatch):
    _add_ar_key(iso_cfg)
    holder = _patch_chat(monkeypatch, _FakeChatResponse(text="hello back"))
    text, info = asyncio.run(llm_mod.complete(
        "sys", "hi", node="social_copywriter", canned_text="canned"))
    assert text == "hello back"
    assert info["mode"] == "live"
    assert info["model"] == "claude-opus-5"
    assert info["tokens_in"] == 12
    assert info["tokens_out"] == 4
    call = holder["client"].calls[0]
    # Text-only chat path: OpenAI-compatible /chat/completions, Bearer auth.
    assert call["url"] == "https://agentrouter.org/v1/chat/completions"
    assert call["headers"]["Authorization"] == f"Bearer {MOCK_KEY}"
    assert call["json"]["model"] == "claude-opus-5"
    assert call["json"]["messages"][0]["role"] == "system"


def test_chat_completion_uses_custom_base_url(iso_cfg, monkeypatch):
    _add_ar_key(iso_cfg, base_url="https://my-gateway.example/v1")
    holder = _patch_chat(monkeypatch, _FakeChatResponse())
    asyncio.run(llm_mod.complete("sys", "hi", node="critic"))
    assert holder["client"].calls[0]["url"] == \
        "https://my-gateway.example/v1/chat/completions"


def test_401_raises_fast_without_retry(iso_cfg, monkeypatch):
    _add_ar_key(iso_cfg)
    holder = _patch_chat(monkeypatch, _FakeChatResponse(status=401))
    import httpx
    with pytest.raises(httpx.HTTPStatusError):
        asyncio.run(llm_mod.complete("sys", "hi", node="critic"))
    assert len(holder["client"].calls) == 1  # no retry on auth failure
    assert holder["client"].calls[0]["headers"]["Authorization"] == \
        f"Bearer {MOCK_KEY}"


def test_no_key_means_demo_mode(iso_cfg, monkeypatch):
    iso_cfg.update_global({"provider": "agentrouter", "model": "x"})
    holder = _patch_chat(monkeypatch, _FakeChatResponse())
    text, info = asyncio.run(llm_mod.complete(
        "sys", "hi", node="critic", canned_text="canned-fallback"))
    assert info["mode"] == "demo"
    assert text == "canned-fallback"
    assert holder["client"].calls == []  # no HTTP without a key


# ------------------------------------------------------------- API surface
def test_api_providers_lists_agentrouter():
    from fastapi.testclient import TestClient
    from backend.api import main as api_main

    client = TestClient(api_main.app, base_url="http://127.0.0.1")
    r = client.get("/api/providers")
    assert r.status_code == 200
    by_id = {p["id"]: p for p in r.json()}
    assert "agentrouter" in by_id
    assert by_id["agentrouter"]["label"] == "AgentRouter"
    assert by_id["agentrouter"]["models"]

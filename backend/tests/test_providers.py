"""Provider registry, resolution, and key-masking tests.

No LLM keys required; the settings file is redirected to a temp dir before
importing backend.config (module reads the path lazily, but we patch the
constant to be safe).
"""
import importlib
import json
import os
import sys
import tempfile

import pytest

_TMP = tempfile.mkdtemp()
os.environ["CAMPAIGN_SETTINGS_DIR"] = _TMP  # not read yet, but harmless


def _fresh_config(monkeypatch):
    """Import a fresh backend.config pointed at an isolated settings file."""
    path = os.path.join(tempfile.mkdtemp(), "settings.json")
    for mod in [m for m in list(sys.modules) if m.startswith("backend.config")]:
        del sys.modules[mod]
    import backend.config as cfg

    importlib.reload(cfg)
    monkeypatch.setattr(cfg, "_SETTINGS_PATH", path)
    monkeypatch.setattr(cfg, "_SETTINGS_DIR", os.path.dirname(path))
    return cfg


def test_providers_registry_shape():
    import backend.config as cfg

    assert set(cfg.PROVIDERS) == {"openai", "gemini", "groq", "agentrouter",
                                   "huggingface", "agnes"}
    for pid, info in cfg.PROVIDERS.items():
        assert info["label"] and info["base_url"].startswith("https://")
        assert isinstance(info["models"], list) and info["models"]
    assert cfg.DEFAULT_PROVIDER == "groq"
    # Hugging Face is image-only: routed through the HF Inference Router.
    assert "router.huggingface.co" in cfg.PROVIDERS["huggingface"]["base_url"]
    # Agnes AI is image+video: routed through the Agnes API hub.
    assert "apihub.agnes-ai.com" in cfg.PROVIDERS["agnes"]["base_url"]


def test_default_provider_is_groq(monkeypatch):
    cfg = _fresh_config(monkeypatch)
    s = cfg.get_settings()
    assert s["global"]["provider"] == "groq"
    assert s["global"]["api_key"] is None
    assert s["global"]["key_set"] is False


def test_provider_resolution_base_url(monkeypatch):
    cfg = _fresh_config(monkeypatch)
    cfg.update_global({"provider": "gemini", "api_key": "k", "model": "x"})
    merged = cfg.resolve_llm("critic")
    assert merged["provider"] == "gemini"
    assert merged["base_url"] == \
        "https://generativelanguage.googleapis.com/v1beta/openai"
    # explicit base_url wins over the registry
    with pytest.raises(ValueError, match="inline credential"):
        cfg.update_global({"base_url": "https://my.proxy/v1"})
    cfg.update_global({"base_url": "https://my.proxy/v1", "api_key": "proxy-key"})
    merged = cfg.resolve_llm("critic")
    assert merged["base_url"] == "https://my.proxy/v1"


def test_gemini_defaults_to_36_flash(monkeypatch):
    cfg = _fresh_config(monkeypatch)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    cfg.update_global({"provider": "groq", "model": "openai/gpt-oss-20b"})
    cfg.update_agent("critic", {"use_global": False, "provider": "gemini"})
    assert cfg.resolve_llm("critic")["model"] == "gemini-3.6-flash"
    assert cfg.resolve_llm(provider_override="gemini")["model"] == "gemini-3.6-flash"
    cfg.update_global({"provider": "gemini", "model": ""})
    assert cfg.resolve_llm("market_intel")["model"] == "gemini-3.6-flash"
    cfg.update_agent("critic", {"model": "gemini-3.8-flash"})
    assert cfg.resolve_llm("critic")["model"] == "gemini-3.8-flash"


def test_per_agent_provider_override(monkeypatch):
    cfg = _fresh_config(monkeypatch)
    cfg.update_global({"provider": "groq"})
    cfg.update_agent("critic", {"use_global": False, "provider": "openai"})
    assert cfg.resolve_llm("critic")["provider"] == "openai"
    assert cfg.resolve_llm("critic")["base_url"] == "https://api.openai.com/v1"
    assert cfg.resolve_llm("market_intel")["provider"] == "groq"


def _write_old_style(cfg, base_url):
    old = {
        "global": {"base_url": base_url, "api_key": None, "model": None,
                   "temperature": 0.7},
        "agents": {},
    }
    os.makedirs(os.path.dirname(cfg._SETTINGS_PATH), exist_ok=True)
    with open(cfg._SETTINGS_PATH, "w", encoding="utf-8") as fh:
        json.dump(old, fh)


def test_migration_infers_provider_from_base_url(monkeypatch):
    cfg = _fresh_config(monkeypatch)
    # Simulate old settings.json files with no provider field.
    _write_old_style(cfg, "https://api.groq.com/openai/v1")
    assert cfg.get_settings()["global"]["provider"] == "groq"
    _write_old_style(cfg, "https://api.openai.com/v1/")
    assert cfg.get_settings()["global"]["provider"] == "openai"
    _write_old_style(cfg, "https://proxy.internal/v1")
    assert cfg.get_settings()["global"]["provider"] == "custom"
    _write_old_style(cfg, None)
    assert cfg.get_settings()["global"]["provider"] == "groq"


def test_unknown_provider_rejected(monkeypatch):
    cfg = _fresh_config(monkeypatch)
    with pytest.raises(ValueError):
        cfg.update_global({"provider": "anthropic-direct"})


def test_masking_never_leaks_key(monkeypatch):
    cfg = _fresh_config(monkeypatch)
    cfg.update_global({"provider": "openai", "api_key": "sk-secret-123",
                       "model": "gpt-4o"})
    s = cfg.get_settings()
    assert s["global"]["api_key"] is None
    assert s["global"]["key_set"] is True
    assert "sk-secret-123" not in json.dumps(s)
    # empty-string key keeps the old value (no accidental wipe)
    cfg.update_global({"api_key": ""})
    assert cfg.get_settings()["global"]["key_set"] is True
    # explicit null clears the key
    cfg.update_global({"api_key": None})
    assert cfg.get_settings()["global"]["key_set"] is False


def test_llm_config_uses_registry(monkeypatch):
    _fresh_config(monkeypatch)  # isolate from any real keys in settings.json
    from backend.agents import llm as llm_mod

    base, key, model, temp = llm_mod.llm_config("seo_strategist")
    # no key configured anywhere -> still resolves a registry base URL
    assert base == "https://api.groq.com/openai/v1"
    assert model == "gpt-4o"  # fallback default

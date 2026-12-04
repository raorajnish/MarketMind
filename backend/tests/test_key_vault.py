"""Named API key vault tests (Workstream A).

Hermetic: the settings file is redirected to a temp dir per test (the
config module reads _SETTINGS_PATH lazily, so patching the constant is
enough — no module reload). Covers vault CRUD, delete-blocked-when-
referenced, legacy-file migration, and vault-aware resolution.
"""
import asyncio
import json
import os
import tempfile

# Isolate the API's DB before importing the app (module-level Store reads env).
os.environ.setdefault("CAMPAIGN_DB", os.path.join(tempfile.mkdtemp(), "test.db"))

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402

import backend.config as cfg  # noqa: E402
from backend.api import main as api_main  # noqa: E402


def _isolated_config(monkeypatch, tmp_path):
    """Point the (already-imported) config module at a temp settings file."""
    path = str(tmp_path / "settings.json")
    monkeypatch.setattr(cfg, "_SETTINGS_PATH", path)
    monkeypatch.setattr(cfg, "_SETTINGS_DIR", str(tmp_path))
    return cfg


def _write_legacy(path):
    """Legacy-format file mirroring the live setup: global groq key + four
    gemini agent overrides sharing one identical key value."""
    legacy = {
        "global": {"provider": "groq", "base_url": "", "api_key": "DUMMY-GROQ",
                   "model": "openai/gpt-oss-120b", "temperature": 0.7},
        "agents": {
            name: (
                {"use_global": False, "provider": "gemini", "base_url": None,
                 "api_key": "GEMINI-X", "model": "gemini-2.5-flash",
                 "temperature": 0.7}
                if name in ("market_intel", "critic",
                            "localization_specialist", "account_manager")
                else {"use_global": True, "provider": None, "base_url": None,
                      "api_key": None, "model": None, "temperature": None}
            )
            for name in cfg.AGENT_NAMES
        },
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(legacy, fh)
    return legacy


# ------------------------------------------------------- vault CRUD
def test_vault_crud_and_masking(monkeypatch, tmp_path):
    cfg = _isolated_config(monkeypatch, tmp_path)
    masked = cfg.create_key("Test Key", "groq", "gsk-secret-1")
    assert masked["id"]
    assert masked["name"] == "Test Key"
    assert masked["provider"] == "groq"
    assert masked["key_set"] is True
    assert masked["base_url"] is None
    assert "gsk-secret-1" not in json.dumps(masked)
    assert "api_key" not in masked  # masked entries carry no key field at all

    keys = cfg.list_keys()
    assert len(keys) == 1 and keys[0]["id"] == masked["id"]

    cfg.delete_key(masked["id"])
    assert cfg.list_keys() == []
    with pytest.raises(KeyError):
        cfg.delete_key(masked["id"])


def test_create_key_validation(monkeypatch, tmp_path):
    cfg = _isolated_config(monkeypatch, tmp_path)
    with pytest.raises(ValueError):
        cfg.create_key("", "groq", "k")
    with pytest.raises(ValueError):
        cfg.create_key("  ", "groq", "k")
    with pytest.raises(ValueError):
        cfg.create_key("X", "nope", "k")
    with pytest.raises(ValueError):
        cfg.create_key("X", "groq", "")
    with pytest.raises(ValueError):
        cfg.create_key("X", "custom", "k")  # custom needs a base_url
    ok = cfg.create_key("X", "custom", "k", "https://proxy.internal/v1")
    assert ok["base_url"] == "https://proxy.internal/v1"


def test_delete_blocked_when_referenced(monkeypatch, tmp_path):
    cfg = _isolated_config(monkeypatch, tmp_path)
    k = cfg.create_key("Groq", "groq", "gsk-x")
    cfg.update_global({"key_id": k["id"]})
    with pytest.raises(ValueError, match="[Rr]eferenced"):
        cfg.delete_key(k["id"])
    cfg.update_global({"key_id": None})  # unreference
    cfg.delete_key(k["id"])  # now allowed
    assert cfg.list_keys() == []

    k2 = cfg.create_key("Gemini", "gemini", "gem-x")
    cfg.update_agent("critic", {"use_global": False, "key_id": k2["id"]})
    with pytest.raises(ValueError, match="[Rr]eferenced"):
        cfg.delete_key(k2["id"])


def test_update_rejects_unknown_key_id(monkeypatch, tmp_path):
    cfg = _isolated_config(monkeypatch, tmp_path)
    with pytest.raises(ValueError):
        cfg.update_global({"key_id": "does-not-exist"})
    with pytest.raises(ValueError):
        cfg.update_agent("critic", {"key_id": "does-not-exist"})


def test_put_settings_accepts_key_id(monkeypatch, tmp_path):
    cfg = _isolated_config(monkeypatch, tmp_path)
    k = cfg.create_key("Groq", "groq", "gsk-x")
    s = cfg.update_global({"key_id": k["id"]})
    assert s["global"]["key_id"] == k["id"]
    assert s["global"]["key_set"] is True  # resolves through the vault
    s = cfg.update_agent("critic", {"use_global": False, "key_id": k["id"]})
    assert s["agents"]["critic"]["key_id"] == k["id"]


# ------------------------------------------------------- migration
def test_migration_from_legacy_file(monkeypatch, tmp_path):
    cfg = _isolated_config(monkeypatch, tmp_path)
    path = str(tmp_path / "settings.json")
    _write_legacy(path)

    s = cfg.get_settings()
    names = sorted(k["name"] for k in s["keys"])
    assert names == ["Gemini", "Groq"], f"expected 2 deduped keys, got {names}"
    for k in s["keys"]:
        assert k["key_set"] is True
    # masked output never carries raw key material
    blob = json.dumps(s)
    assert "DUMMY-GROQ" not in blob and "GEMINI-X" not in blob

    # byte-for-byte behavior: resolution identical to the legacy inline values
    assert cfg.resolve_llm("video_director")["api_key"] == "DUMMY-GROQ"
    assert cfg.resolve_llm("video_director")["provider"] == "groq"
    assert cfg.resolve_llm("market_intel")["api_key"] == "GEMINI-X"
    assert cfg.resolve_llm("critic")["api_key"] == "GEMINI-X"
    assert cfg.resolve_llm("localization_specialist")["api_key"] == "GEMINI-X"
    assert cfg.resolve_llm("account_manager")["api_key"] == "GEMINI-X"
    assert cfg.resolve_llm("brand_architect")["api_key"] == "DUMMY-GROQ"

    # key_ids rewritten, inline values cleared, file persisted
    disk = json.load(open(path, encoding="utf-8"))
    assert len(disk["keys"]) == 2
    assert disk["global"]["key_id"] and disk["global"]["api_key"] is None
    gem_id = next(k["id"] for k in disk["keys"] if k["name"] == "Gemini")
    for name in ("market_intel", "critic", "localization_specialist",
                 "account_manager"):
        assert disk["agents"][name]["key_id"] == gem_id
        assert disk["agents"][name]["api_key"] is None

    # idempotent: a second load does not duplicate keys
    assert len(cfg.get_settings()["keys"]) == 2
    assert cfg.live_mode_available() is True
    assert cfg.find_key_for_provider("groq") == "DUMMY-GROQ"
    assert cfg.find_key_for_provider("gemini") == "GEMINI-X"


def test_encrypted_vault_migrates_and_reloads_credentials(monkeypatch, tmp_path):
    from cryptography.fernet import Fernet

    cfg = _isolated_config(monkeypatch, tmp_path)
    key = cfg.create_key("Groq", "groq", "fixture-key")
    cfg.update_global({"key_id": key["id"]})
    monkeypatch.setenv("MARKETMIND_VAULT_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("MARKETMIND_ADMIN_TOKEN", "fixture-admin")
    assert cfg.resolve_llm("critic")["api_key"] == "fixture-key"
    assert "fixture-key" not in (tmp_path / "settings.json").read_text(encoding="utf-8")
    assert cfg.resolve_llm("critic")["api_key"] == "fixture-key"


def test_migration_skipped_when_no_inline_keys(monkeypatch, tmp_path):
    cfg = _isolated_config(monkeypatch, tmp_path)
    path = str(tmp_path / "settings.json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"global": {"provider": "groq"}, "agents": {}}, fh)
    assert cfg.get_settings()["keys"] == []
    assert cfg.live_mode_available() is False


# ------------------------------------------------------- resolution
def test_resolve_llm_uses_vault_key(monkeypatch, tmp_path):
    cfg = _isolated_config(monkeypatch, tmp_path)
    k = cfg.create_key("Proxy", "custom", "ck-1", "https://vault.example/v1")
    cfg.update_global({"provider": "custom", "key_id": k["id"],
                       "base_url": None})
    m = cfg.resolve_llm("seo_strategist")
    assert m["api_key"] == "ck-1"
    # key-level base_url is the fallback below an explicit config base_url
    assert m["base_url"] == "https://vault.example/v1"
    cfg.update_global({"base_url": "https://explicit.example/v1"})
    assert cfg.resolve_llm("seo_strategist")["base_url"] == \
        "https://explicit.example/v1"
    assert cfg.resolve_llm("seo_strategist")["api_key"] is None
    selected = cfg.resolve_llm("seo_strategist", provider_override="custom", key_id=k["id"])
    assert selected["api_key"] == "ck-1"
    assert selected["base_url"] == "https://vault.example/v1"
    # registry default still applies when neither is set
    k2 = cfg.create_key("Groq2", "groq", "gsk-2")
    cfg.update_global({"provider": "groq", "key_id": k2["id"],
                       "base_url": None})
    assert cfg.resolve_llm("seo_strategist")["base_url"] == \
        "https://api.groq.com/openai/v1"


def test_agent_key_id_overrides_global(monkeypatch, tmp_path):
    cfg = _isolated_config(monkeypatch, tmp_path)
    gk = cfg.create_key("Groq", "groq", "gsk-global")
    ak = cfg.create_key("Gemini", "gemini", "gem-agent")
    cfg.update_global({"provider": "groq", "key_id": gk["id"]})
    cfg.update_agent("critic", {"use_global": False, "provider": "gemini",
                               "key_id": ak["id"]})
    assert cfg.resolve_llm("video_director")["api_key"] == "gsk-global"
    m = cfg.resolve_llm("critic")
    assert m["api_key"] == "gem-agent" and m["provider"] == "gemini"
    assert cfg.find_key_for_provider("gemini") == "gem-agent"
    assert cfg.find_key_for_provider("groq") == "gsk-global"


# ------------------------------------------------------- HTTP endpoints
def _client() -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=api_main.app), base_url="http://127.0.0.1"
    )


def test_key_endpoints(monkeypatch, tmp_path):
    _isolated_config(monkeypatch, tmp_path)

    async def go():
        async with _client() as client:
            r = await client.get("/api/settings/keys")
            assert r.status_code == 200 and r.json() == []

            r = await client.post("/api/settings/keys",
                                  json={"name": "", "provider": "groq",
                                        "api_key": "x"})
            assert r.status_code in (400, 422)
            r = await client.post("/api/settings/keys",
                                  json={"name": "G", "provider": "nope",
                                        "api_key": "x"})
            assert r.status_code == 400

            r = await client.post("/api/settings/keys",
                                  json={"name": "Groq", "provider": "groq",
                                        "api_key": "gsk-endpoint"})
            assert r.status_code == 201, r.text
            kid = r.json()["id"]
            assert "gsk-endpoint" not in r.text  # masked in the 201 body

            # PUT /api/settings accepts key_id in patches
            r = await client.put("/api/settings",
                                 json={"scope": "global",
                                       "patch": {"key_id": kid}})
            assert r.status_code == 200
            assert r.json()["global"]["key_id"] == kid
            assert r.json()["global"]["key_set"] is True

            # delete blocked while referenced
            r = await client.delete(f"/api/settings/keys/{kid}")
            assert r.status_code == 400

            await client.put("/api/settings",
                             json={"scope": "global",
                                   "patch": {"key_id": None}})
            r = await client.delete(f"/api/settings/keys/{kid}")
            assert r.status_code == 204
            r = await client.delete(f"/api/settings/keys/{kid}")
            assert r.status_code == 404

    asyncio.run(go())


def test_settings_shape_includes_masked_keys(monkeypatch, tmp_path):
    _isolated_config(monkeypatch, tmp_path)

    async def go():
        async with _client() as client:
            await client.post("/api/settings/keys",
                              json={"name": "Groq", "provider": "groq",
                                    "api_key": "gsk-shape"})
            r = await client.get("/api/settings")
            assert r.status_code == 200
            keys = r.json()["keys"]
            assert len(keys) == 1
            assert keys[0]["key_set"] is True
            assert "gsk-shape" not in r.text

    asyncio.run(go())

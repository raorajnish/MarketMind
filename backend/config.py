"""LLM provider configuration store.

JSON file at backend/data/settings.json (created on first write).
Raw API keys live ONLY here and in env vars — never in logs, events, or API
responses. get_settings() always returns masked copies (api_key -> null plus
key_set: bool).

Shape:
  {
    "global": {"base_url": str|None, "api_key": str|None, "key_id": str|None,
               "model": str|None, "temperature": float},
    "agents": {
      "<name>": {"use_global": bool, "base_url": str|None,
                 "api_key": str|None, "key_id": str|None, "model": str|None,
                 "temperature": float|None}
    },
    "keys": [
      {"id": str, "name": str, "provider": str, "api_key": str,
       "base_url": str|None}
    ]
  }

Named key vault: global/agent configs reference a vault entry via key_id
instead of holding an inline api_key. The legacy inline api_key field stays
readable (migration fallback) but new writes go through key_id. On first
load of a legacy file (inline api_keys, no "keys" array), _load() migrates
each distinct inline key into a named vault entry, rewrites the key_ids,
and persists the migrated file — resolution afterwards is identical.
"""
from __future__ import annotations

import json
import os
import tempfile
import uuid
from copy import deepcopy
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken

AGENT_NAMES = (
    "market_intel",
    "brand_architect",
    "video_director",
    "social_copywriter",
    "seo_strategist",
    "critic",
    "localization_specialist",
    "visual_designer",
    "video_producer",
    "account_manager",
)

# Provider registry. base_url is auto-derived from the provider; a stored
# base_url always wins as an advanced manual override. "custom" means the
# user points at their own OpenAI-compatible endpoint (base_url required).
PROVIDERS: dict[str, dict] = {
    "openai": {
        "label": "ChatGPT / OpenAI",
        "base_url": "https://api.openai.com/v1",
        # Curated fallback when no key is stored; the live /models endpoint
        # is the source of truth once a key exists.
        "models": ["gpt-4o", "gpt-4o-mini", "gpt-4.1", "gpt-4.1-mini"],
    },
    "gemini": {
        "label": "Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "models": ["gemini-3.6-flash", "gemini-3.8-flash"],
    },
    "groq": {
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "models": [
            "openai/gpt-oss-20b",
            "openai/gpt-oss-120b",
        ],
    },
    "agentrouter": {
        "label": "AgentRouter",
        # OpenAI-compatible chat-completions gateway. Text only — no
        # image or video endpoints exist on this provider. The base_url
        # is overridable per vault key (custom gateway URLs supported).
        "base_url": "https://agentrouter.org/v1",
        # Curated fallback; GET /api/providers/agentrouter/models returns
        # the live list once a key is stored.
        "models": ["claude-opus-5", "claude-sonnet-4-6", "gpt-5.6-sol",
                   "deepseek-v4-flash", "glm-5.3"],
    },
    # Image generation only (no chat endpoint): the Visual Designer renders
    # campaign creatives through the HF Inference Router. Keys are resolved
    # the same way as chat keys (vault -> per-agent override -> env HF_TOKEN).
    "huggingface": {
        "label": "Hugging Face",
        "base_url": "https://router.huggingface.co/hf-inference",
        "models": ["black-forest-labs/FLUX.1-schnell"],
    },
    # Image + video generation (no chat endpoint): Agnes AI renders campaign
    # creatives through agnes-image-2.1-flash; agnes-video-v2.0 exists as a
    # client but is NOT wired into the pipeline yet. Keys resolve the same
    # way as chat keys (vault -> per-agent override -> env AGNES_API_KEY).
    "agnes": {
        "label": "Agnes AI",
        "base_url": "https://apihub.agnes-ai.com",
        "models": ["agnes-image-2.1-flash", "agnes-video-v2.0"],
    },
}

DEFAULT_PROVIDER = "groq"
_CUSTOM_PROVIDER = "custom"
_VALID_PROVIDERS = set(PROVIDERS) | {_CUSTOM_PROVIDER}

_GLOBAL_FIELDS = ("provider", "base_url", "api_key", "key_id", "model",
                  "temperature")
_AGENT_FIELDS = ("use_global", "provider", "base_url", "api_key", "key_id",
                 "model", "temperature")
_KEY_FIELDS = ("id", "name", "provider", "api_key", "base_url")

_DEFAULT_TEMPERATURE = 0.7

_SETTINGS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
_SETTINGS_PATH = os.path.join(_SETTINGS_DIR, "settings.json")


def _blank_global() -> dict:
    return {"provider": DEFAULT_PROVIDER, "base_url": None, "api_key": None,
            "key_id": None, "model": None, "temperature": _DEFAULT_TEMPERATURE}


def _blank_agent() -> dict:
    return {"use_global": True, "provider": None, "base_url": None,
            "api_key": None, "key_id": None, "model": None, "temperature": None}


def _blank_key() -> dict:
    return {"id": "", "name": "", "provider": DEFAULT_PROVIDER,
            "api_key": None, "base_url": None}


def _blank_store() -> dict:
    return {"global": _blank_global(),
            "agents": {name: _blank_agent() for name in AGENT_NAMES},
            "keys": []}


def _norm_url(u: str | None) -> str:
    return (u or "").rstrip("/")


def _infer_provider(base_url: str | None) -> str:
    """Graceful migration: guess the provider from a stored base_url."""
    norm = _norm_url(base_url)
    for pid, info in PROVIDERS.items():
        if norm == _norm_url(info["base_url"]):
            return pid
    if not norm:
        return DEFAULT_PROVIDER
    return _CUSTOM_PROVIDER


def resolve_base_url(provider: str | None,
                     explicit_base_url: str | None = None) -> str:
    """Auto-derive base_url from the provider registry.

    An explicitly stored base_url always wins (advanced manual override).
    Falls back to the OpenAI endpoint for unknown/custom providers with no
    explicit URL.
    """
    if explicit_base_url:
        return _norm_url(explicit_base_url)
    info = PROVIDERS.get(provider or DEFAULT_PROVIDER)
    if info:
        return _norm_url(info["base_url"])
    return "https://api.openai.com/v1"


def _origin(url: str) -> tuple[str, str, int] | None:
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return None
        if parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment:
            return None
        if parsed.scheme == "http" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
            return None
        return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError:
        return None


def _vault_key(store: dict, key_id: str | None) -> dict | None:
    """Look up a named vault key by id. Returns None when unknown."""
    if not key_id:
        return None
    for k in store.get("keys") or []:
        if isinstance(k, dict) and k.get("id") == key_id:
            return k
    return None


def _entry_key(entry: dict, store: dict) -> tuple[str | None, str | None]:
    """(api_key, key_base_url) for a global/agent config entry.

    A key_id reference into the named vault wins; the legacy inline api_key
    field stays readable as a fallback for unmigrated hand-edited files.
    Raw key returned here — internal use only.
    """
    k = _vault_key(store, entry.get("key_id"))
    if k and k.get("api_key"):
        return k["api_key"], k.get("base_url")
    return entry.get("api_key"), None


def _key_label(provider: str | None) -> str:
    return PROVIDERS.get(provider or "", {}).get("label") or (provider or "key")


def _migrate_legacy_keys(store: dict) -> list[dict]:
    """Move legacy inline api_keys into named vault entries (one-time).

    Creates one vault key per distinct inline key value (deduped), rewrites
    global.key_id and each overriding agent's key_id to point at them, and
    clears the inline values. Only called when the file has inline api_keys
    but no "keys" array. Key material is copied verbatim — never altered.
    Returns the created key entries.
    """
    keys: list[dict] = []
    value_to_id: dict[tuple, str] = {}

    def _add(provider: str, api_key: str, base_url: str | None) -> str:
        binding = (provider, api_key, _origin(resolve_base_url(provider, base_url)))
        if binding in value_to_id:
            return value_to_id[binding]
        name = _key_label(provider)
        taken = {k["name"] for k in keys}
        uname, n = name, 2
        while uname in taken:
            uname = f"{name} {n}"
            n += 1
        kid = uuid.uuid4().hex
        keys.append({"id": kid, "name": uname, "provider": provider,
                     "api_key": api_key, "base_url": base_url})
        value_to_id[binding] = kid
        return kid

    glob = store["global"]
    if glob.get("api_key"):
        provider = glob.get("provider") or DEFAULT_PROVIDER
        glob["key_id"] = _add(provider, glob["api_key"], glob.get("base_url"))
        glob["api_key"] = None

    for name in AGENT_NAMES:
        a = store["agents"][name]
        if not a.get("use_global", True) and a.get("api_key"):
            provider = (a.get("provider") or glob.get("provider")
                        or DEFAULT_PROVIDER)
            a["key_id"] = _add(provider, a["api_key"], a.get("base_url") or glob.get("base_url"))
            a["api_key"] = None
    return keys


def _credential_entries(store: dict):
    yield store.get("global")
    yield from (store.get("agents") or {}).values()
    yield from (store.get("keys") or [])


def _vault_cipher() -> Fernet | None:
    key = os.environ.get("MARKETMIND_VAULT_KEY")
    if not key:
        return None
    try:
        return Fernet(key.encode())
    except ValueError as exc:
        raise RuntimeError("MARKETMIND_VAULT_KEY must be a Fernet key") from exc


def _load() -> dict:
    """Load raw store (with real keys). Never expose directly."""
    store = _blank_store()
    try:
        with open(_SETTINGS_PATH, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError):
        return store
    if not isinstance(raw, dict):
        return store
    cipher = _vault_cipher()
    migrate_plaintext = False
    for entry in _credential_entries(raw):
        if not isinstance(entry, dict) or not entry.get("api_key"):
            continue
        value = entry["api_key"]
        if isinstance(value, dict) and "encrypted" in value:
            if cipher is None:
                raise RuntimeError("MARKETMIND_VAULT_KEY is required to read the encrypted vault")
            try:
                entry["api_key"] = cipher.decrypt(value["encrypted"].encode()).decode()
            except InvalidToken as exc:
                raise RuntimeError("Could not decrypt the vault with MARKETMIND_VAULT_KEY") from exc
        elif cipher is not None:
            migrate_plaintext = True
        elif os.environ.get("MARKETMIND_ADMIN_TOKEN"):
            raise RuntimeError("Configure MARKETMIND_VAULT_KEY to use stored credentials in a hosted workspace")
    g = raw.get("global") or {}
    for k in _GLOBAL_FIELDS:
        if k in g:
            store["global"][k] = g[k]
    # Graceful migration: old files have no provider — infer it so the
    # UI shows the right card instead of silently defaulting.
    if "provider" not in g:
        store["global"]["provider"] = _infer_provider(
            store["global"].get("base_url"))
    agents = raw.get("agents") or {}
    for name in AGENT_NAMES:
        a = agents.get(name) or {}
        for k in _AGENT_FIELDS:
            if k in a:
                store["agents"][name][k] = a[k]
    raw_keys = raw.get("keys")
    if isinstance(raw_keys, list):
        for rk in raw_keys:
            if isinstance(rk, dict) and rk.get("id"):
                entry = _blank_key()
                for k in _KEY_FIELDS:
                    if k in rk:
                        entry[k] = rk[k]
                store["keys"].append(entry)
    else:
        # Legacy file: inline api_keys, no vault yet — migrate once and
        # persist so every later load (and every resolver) sees key_ids.
        migrated = _migrate_legacy_keys(store)
        if migrated:
            store["keys"] = migrated
            migrate_plaintext = True
    if migrate_plaintext:
        _save(store)
    return store


def _save(store: dict) -> None:
    cipher = _vault_cipher()
    disk_store = deepcopy(store)
    for entry in _credential_entries(disk_store):
        if not entry or not entry.get("api_key"):
            continue
        if cipher:
            entry["api_key"] = {"encrypted": cipher.encrypt(entry["api_key"].encode()).decode()}
        elif os.environ.get("MARKETMIND_ADMIN_TOKEN"):
            raise ValueError("Configure MARKETMIND_VAULT_KEY before saving provider credentials")
    os.makedirs(_SETTINGS_DIR, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=_SETTINGS_DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(disk_store, fh, indent=2)
        os.replace(tmp, _SETTINGS_PATH)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _mask(entry: dict, store: dict) -> dict:
    masked = deepcopy(entry)
    key, _ = _entry_key(masked, store)  # vault via key_id, inline as fallback
    masked["api_key"] = None
    masked["key_set"] = bool(key)
    return masked


def _mask_key(entry: dict) -> dict:
    """Masked vault entry — the raw api_key never leaves the store."""
    return {
        "id": entry.get("id"),
        "name": entry.get("name"),
        "provider": entry.get("provider"),
        "key_set": bool(entry.get("api_key")),
        "base_url": entry.get("base_url"),
    }


def get_settings() -> dict:
    """Masked settings: api_key replaced by None, key_set bool added.

    Includes the masked named-key vault as "keys".
    """
    store = _load()
    return {
        "global": _mask(store["global"], store),
        "agents": {name: _mask(store["agents"][name], store)
                   for name in AGENT_NAMES},
        "agent_names": list(AGENT_NAMES),
        "keys": [_mask_key(k) for k in store.get("keys") or []],
    }


def _validate_provider(patch: dict) -> None:
    if "provider" in patch and patch["provider"] not in _VALID_PROVIDERS:
        raise ValueError(
            f"unknown provider: {patch['provider']!r} "
            f"(expected one of {sorted(_VALID_PROVIDERS)})")


def _validate_key_id(store: dict, patch: dict) -> None:
    kid = patch.get("key_id")
    if kid in (None, ""):
        return  # clearing / keep-old — handled by the caller
    if _vault_key(store, kid) is None:
        raise ValueError(f"unknown key_id: {kid!r}")


def _check_inline_credential_change(entry: dict, patch: dict) -> None:
    if patch.get("base_url") and (
        not isinstance(patch["base_url"], str) or _origin(patch["base_url"]) is None
    ):
        raise ValueError("Provider URLs require HTTPS or loopback HTTP")
    if not entry.get("api_key") or patch.get("api_key") not in (None, ""):
        return
    if "api_key" in patch and patch["api_key"] is None:
        return
    current = resolve_base_url(entry.get("provider"), entry.get("base_url"))
    updated = resolve_base_url(patch.get("provider", entry.get("provider")),
                               patch.get("base_url", entry.get("base_url")))
    if _origin(current) != _origin(updated):
        raise ValueError("Replace or clear the inline credential before changing its endpoint")


def update_global(patch: dict) -> dict:
    """Merge allowed fields into global config; empty-string api_key/key_id keeps old."""
    _validate_provider(patch)
    store = _load()
    _validate_key_id(store, patch)
    _check_inline_credential_change(store["global"], patch)
    for k in _GLOBAL_FIELDS:
        if k in patch:
            v = patch[k]
            if k in ("api_key", "key_id") and v == "":
                continue  # empty = keep existing
            store["global"][k] = v
    _save(store)
    return get_settings()


def update_agent(name: str, patch: dict) -> dict:
    """Merge allowed fields into one agent's config; empty-string api_key/key_id keeps old."""
    if name not in AGENT_NAMES:
        raise ValueError(f"unknown agent: {name}")
    _validate_provider(patch)
    store = _load()
    _validate_key_id(store, patch)
    _check_inline_credential_change(store["agents"][name], patch)
    for k in _AGENT_FIELDS:
        if k in patch:
            v = patch[k]
            if k in ("api_key", "key_id") and v == "":
                continue  # empty = keep existing
            store["agents"][name][k] = v
    _save(store)
    return get_settings()


# ------------------------------------------------------------- key vault
def list_keys() -> list[dict]:
    """Masked named-key vault entries (never the raw keys)."""
    return [_mask_key(k) for k in _load().get("keys") or []]


def create_key(name: str, provider: str, api_key: str,
               base_url: str | None = None) -> dict:
    """Add a named vault key; returns the masked entry."""
    if not (name or "").strip():
        raise ValueError("key name must be non-empty")
    if provider not in _VALID_PROVIDERS:
        raise ValueError(
            f"unknown provider: {provider!r} "
            f"(expected one of {sorted(_VALID_PROVIDERS)})")
    if not api_key:
        raise ValueError("api_key must be non-empty")
    if provider == _CUSTOM_PROVIDER and not (base_url or "").strip():
        raise ValueError("base_url is required for the 'custom' provider")
    if base_url and _origin(base_url.strip()) is None:
        raise ValueError("Provider URLs require HTTPS or loopback HTTP")
    store = _load()
    entry = {
        "id": uuid.uuid4().hex,
        "name": name.strip(),
        "provider": provider,
        "api_key": api_key,
        "base_url": _norm_url(base_url) if base_url else None,
    }
    store["keys"].append(entry)
    _save(store)
    return _mask_key(entry)


def _key_references(store: dict, key_id: str) -> list[str]:
    """Scopes (global / agent names) currently pointing at key_id."""
    refs = []
    if store["global"].get("key_id") == key_id:
        refs.append("global")
    for name in AGENT_NAMES:
        if store["agents"][name].get("key_id") == key_id:
            refs.append(name)
    return refs


def delete_key(key_id: str) -> None:
    """Delete a vault key. Refuses when still referenced (ValueError);
    raises KeyError for an unknown id."""
    store = _load()
    keys = store.get("keys") or []
    if not any(k.get("id") == key_id for k in keys):
        raise KeyError(key_id)
    refs = _key_references(store, key_id)
    if refs:
        raise ValueError(
            f"key is still referenced by: {', '.join(refs)} — "
            "point them elsewhere first")
    store["keys"] = [k for k in keys if k.get("id") != key_id]
    _save(store)


def resolve_llm(agent_name: str = "", *, provider_override: str | None = None,
                key_id: str | None = None, api_key: str | None = None) -> dict:
    """Merged {provider, base_url, api_key, model, temperature} for one agent.

    Agent override applies when its use_global is False; otherwise global.
    The api_key comes from the named vault via key_id (legacy inline api_key
    still readable as a fallback). base_url precedence: explicit stored
    override > the referenced vault key's base_url > env LLM_BASE_URL
    (legacy) > provider registry default. Unset fields fall back to env
    LLM_API_KEY / LLM_MODEL (/ LLM_PROVIDER). Temperature defaults to 0.7.
    Raw api_key is returned here (internal use only — never put it in
    events, logs, or API responses).
    """
    store = _load()
    glob = store["global"]
    agent = store["agents"].get(agent_name) or _blank_agent()

    merged: dict = {}
    for field in ("provider", "model"):
        val = None
        if not agent.get("use_global", True):
            val = agent.get(field)
        if not val:
            val = glob.get(field)
        merged[field] = val
    if not merged["provider"]:
        merged["provider"] = os.environ.get("LLM_PROVIDER") or DEFAULT_PROVIDER
    model_provider = (
        merged["provider"] if not agent.get("use_global", True) and agent.get("model")
        else glob.get("provider") if glob.get("model")
        else os.environ.get("LLM_PROVIDER") or merged["provider"]
    )
    if provider_override is not None and provider_override not in _VALID_PROVIDERS:
        raise ValueError("Unknown provider")

    # api_key via the named vault (key_id), inline field as legacy fallback.
    key_val, key_base = None, None
    key_entry = glob
    if not agent.get("use_global", True):
        key_val, key_base = _entry_key(agent, store)
        if key_val:
            key_entry = agent
    if not key_val:
        key_val, key_base = _entry_key(glob, store)
    merged["api_key"] = key_val

    # base_url precedence: explicit stored override > referenced vault key's
    # base_url > env LLM_BASE_URL (legacy) > provider registry default.
    explicit = None
    if not agent.get("use_global", True):
        explicit = agent.get("base_url")
    if not explicit:
        explicit = glob.get("base_url")
    if explicit:
        merged["base_url"] = _norm_url(explicit)
    elif key_base:
        merged["base_url"] = _norm_url(key_base)
    elif os.environ.get("LLM_BASE_URL"):
        merged["base_url"] = _norm_url(os.environ["LLM_BASE_URL"])
    else:
        merged["base_url"] = resolve_base_url(merged["provider"], None)

    temp = None
    if not agent.get("use_global", True):
        temp = agent.get("temperature")
    if temp is None:
        temp = glob.get("temperature")
    try:
        merged["temperature"] = float(temp) if temp is not None else _DEFAULT_TEMPERATURE
    except (TypeError, ValueError):
        merged["temperature"] = _DEFAULT_TEMPERATURE

    vault_entry = _vault_key(store, key_entry.get("key_id"))
    if key_val and vault_entry:
        allowed_url = resolve_base_url(vault_entry["provider"], vault_entry.get("base_url"))
    elif key_val:
        allowed_url = resolve_base_url(key_entry.get("provider"), key_entry.get("base_url"))
    else:
        allowed_url = resolve_base_url(
            os.environ.get("LLM_PROVIDER") or DEFAULT_PROVIDER, os.environ.get("LLM_BASE_URL"))

    env_map = {"api_key": "LLM_API_KEY", "model": "LLM_MODEL"}
    for field, env_key in env_map.items():
        if not merged[field]:
            merged[field] = os.environ.get(env_key)
    resolved_origin = _origin(merged["base_url"])
    if resolved_origin is None or resolved_origin != _origin(allowed_url):
        merged["api_key"] = None

    if key_id:
        selected = _vault_key(store, key_id)
        if not selected:
            raise ValueError("Unknown vault key")
        if provider_override and provider_override != selected["provider"]:
            raise ValueError("Selected vault key belongs to a different provider")
        merged["provider"] = selected["provider"]
        merged["base_url"] = resolve_base_url(selected["provider"], selected.get("base_url"))
        merged["api_key"] = selected["api_key"]
    elif provider_override and provider_override != merged["provider"]:
        merged["provider"] = provider_override
        merged["base_url"] = resolve_base_url(provider_override)
        merged["api_key"] = None
    if api_key:
        merged["api_key"] = api_key
    if merged["provider"] == "gemini" and (
        not merged["model"] or model_provider != "gemini"
    ):
        merged["model"] = PROVIDERS["gemini"]["models"][0]
    if _origin(merged["base_url"]) is None:
        merged["api_key"] = None
    return merged


def live_mode_available() -> bool:
    """True if any LLM API key is configured (vault keys via key_id,
    legacy inline keys, or env).

    Used to label run/event mode honestly: live when at least one agent
    can make real LLM calls, demo otherwise.
    """
    if os.environ.get("LLM_API_KEY"):
        return True
    store = _load()
    entries = [store["global"], *store["agents"].values()]
    return any(_entry_key(e, store)[0] for e in entries)


def find_key_for_provider(provider_id: str) -> str | None:
    """Return a stored API key usable for `provider_id`, if any.

    Checks the global config first, then per-agent overrides (use_global
    False + matching provider). Keys resolve through key_id references into
    the named vault. Internal use only — the key must never be logged or
    returned in API responses.
    """
    official_origin = _origin(resolve_base_url(provider_id))
    for name in ("", *AGENT_NAMES):
        cfg = resolve_llm(name)
        if (cfg["provider"] == provider_id and cfg.get("api_key")
                and _origin(cfg["base_url"]) == official_origin):
            return cfg["api_key"]
    return None


def find_vault_key(provider_id: str) -> str | None:
    """Return the api_key of the first named vault entry tagged with
    `provider_id`, whether or not any agent currently references it.

    Used for capability-scoped keys (e.g. Hugging Face image generation)
    where merely adding the key to the vault should light the feature up.
    Internal use only — the key must never be logged or returned in API
    responses.
    """
    for k in _load().get("keys") or []:
        if (isinstance(k, dict) and k.get("provider") == provider_id
                and k.get("api_key")
                and _origin(resolve_base_url(provider_id, k.get("base_url")))
                == _origin(resolve_base_url(provider_id))):
            return k["api_key"]
    return None

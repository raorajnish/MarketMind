"""LLM access layer — per-agent configuration.

Config resolution (at call time, per agent):
  try: from backend.config import resolve_llm; cfg = resolve_llm(agent_name)
  except ImportError: cfg = {base_url/api_key/model from env, temperature 0.7}

Requests use cfg['base_url'], cfg['api_key'], cfg['model'], cfg.get('temperature', 0.7).
Only the resolved MODEL name (never the key) is emitted in llm_called events.

Demo mode: if the resolved api_key is empty, nodes return canned outputs instead.
Every call reports mode="live"|"demo" so the dashboard can badge it honestly.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import os
import time
from urllib.parse import urlsplit

import httpx

AGENT_NAMES = (
    "market_intel", "brand_architect", "video_director", "social_copywriter",
    "seo_strategist", "critic", "localization_specialist", "visual_designer",
    "account_manager",
)


def _sanitize_proxy_env() -> None:
    """Strip bracketed IPv6 literals from NO_PROXY/no_proxy.

    httpx 0.28.x raises InvalidURL ("Invalid port: ':1]'") when a no_proxy
    entry contains brackets (e.g. "[::1]"). Bracketed entries are dropped;
    the unbracketed equivalents (e.g. "::1") still match.
    """
    for var in ("NO_PROXY", "no_proxy"):
        val = os.environ.get(var)
        if val and "[" in val:
            os.environ[var] = ",".join(
                part for part in val.split(",") if "[" not in part)


_sanitize_proxy_env()


def _registry_base_url(provider: str | None,
                       explicit: str | None = None) -> str:
    """Best-effort provider -> base_url resolution.

    Uses backend.config when importable; otherwise a minimal local copy of
    the registry so the agent layer never breaks.
    """
    try:
        from backend.config import resolve_base_url  # owned by the API/DB agent

        return resolve_base_url(provider, explicit)
    except ImportError:
        pass
    if explicit:
        return explicit.rstrip("/")
    return {
        "openai": "https://api.openai.com/v1",
        "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "groq": "https://api.groq.com/openai/v1",
        "agentrouter": "https://agentrouter.org/v1",
    }.get(provider or "groq", "https://api.openai.com/v1").rstrip("/")


def llm_config(agent_name: str = "") -> tuple[str, str, str, float]:
    """Resolve (base_url, api_key, model, temperature) for one agent."""
    try:
        from backend.config import resolve_llm  # owned by the API/DB agent

        cfg = resolve_llm(agent_name)
    except ImportError:
        cfg = {
            "provider": os.environ.get("LLM_PROVIDER"),
            "base_url": os.environ.get("LLM_BASE_URL"),
            "api_key": os.environ.get("LLM_API_KEY"),
            "model": os.environ.get("LLM_MODEL"),
            "temperature": 0.7,
        }
    base = _registry_base_url(cfg.get("provider"), cfg.get("base_url"))
    key = cfg.get("api_key") or ""
    model = cfg.get("model") or "gpt-4o"
    try:
        temp = float(cfg.get("temperature", 0.7))
    except (TypeError, ValueError):
        temp = 0.7
    return base, key, model, temp


def agent_mode(agent_name: str = "") -> str:
    """'live' if this agent has an API key, else 'demo'."""
    return "live" if llm_config(agent_name)[1] else "demo"


def is_live(agent_name: str = "") -> bool:
    return agent_mode(agent_name) == "live"


async def complete(
    system_prompt: str,
    user_prompt: str,
    *,
    node: str,
    canned_text: str | None = None,
    temperature: float = 0.7,
    json_output: bool = True,
) -> tuple[str, dict]:
    """Run one chat completion for `node`. Returns (text, info{model, prompt_hash, mode, latency_ms}).

    `model` is the resolved model name (or "demo:<node>"); the API key is never
    included in info or any event.
    """
    base, key, model, cfg_temp = llm_config(node)
    mode = "live" if key else "demo"
    prompt_hash = hashlib.sha256(system_prompt.encode("utf-8")).hexdigest()[:12]
    t0 = time.perf_counter()
    retries = 0
    usage = {}
    if mode == "demo":
        text = canned_text if canned_text is not None else ""
    else:
        # Retry transient failures (429 rate limit, 5xx) with exponential
        # backoff, honoring Retry-After when the provider sends one.
        # A single hiccup must not kill a whole campaign run.
        _log = logging.getLogger("campaign.llm")
        groq_json = json_output and urlsplit(base).hostname == "api.groq.com"
        format_retry_used = False
        text = ""
        for attempt in range(4):  # 1 initial + 3 retries
            try:
                async with httpx.AsyncClient(timeout=180) as client:
                    r = await client.post(
                        f"{base}/chat/completions",
                        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                        json={
                            "model": model,
                            "messages": [
                                {"role": "system", "content": system_prompt},
                                {"role": "user", "content": user_prompt},
                            ],
                            "temperature": cfg_temp if cfg_temp is not None else temperature,
                            **({"response_format": {"type": "json_object"}}
                               if groq_json and not format_retry_used else {}),
                        },
                    )
                    r.raise_for_status()
                    payload = r.json()
                    text = payload["choices"][0]["message"]["content"]
                    usage = payload.get("usage") or {}
                break
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code if exc.response is not None else 0
                json_failed = False
                if groq_json and status == 400 and not format_retry_used:
                    try:
                        json_failed = exc.response.json()["error"]["code"] == "json_validate_failed"
                    except (ValueError, KeyError, TypeError):
                        pass
                if (status not in (429, 500, 502, 503, 504) and not json_failed) or attempt == 3:
                    exc.model = model
                    raise
                if json_failed:
                    format_retry_used = True
                retries = attempt + 1
                wait = 2.0 * (2 ** attempt)
                ra = exc.response.headers.get("retry-after") if exc.response is not None else None
                try:
                    if ra is not None:
                        wait = max(wait, min(float(ra), 60.0))
                except (TypeError, ValueError):
                    pass
                _log.warning("llm %s %s -> %s, retry %d/3 in %.1fs",
                             node, model, status, retries, wait)
                await asyncio.sleep(wait)
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                if attempt == 3:
                    exc.model = model
                    raise
                retries = attempt + 1
                wait = 2.0 * (2 ** attempt)
                _log.warning("llm %s %s -> %s, retry %d/3 in %.1fs",
                             node, model, type(exc).__name__, retries, wait)
                await asyncio.sleep(wait)
    latency_ms = int((time.perf_counter() - t0) * 1000)
    info = {
        "model": model if mode == "live" else f"demo:{node}",
        "prompt_hash": prompt_hash,
        "mode": mode,
        "latency_ms": latency_ms,
        "retries": retries,
    }
    if isinstance(usage, dict):
        for provider_field, event_field in (("prompt_tokens", "tokens_in"),
                                             ("completion_tokens", "tokens_out")):
            if type(usage.get(provider_field)) is int:
                info[event_field] = usage[provider_field]
    return text, info

"""Hugging Face image generation client — FLUX.1-schnell via the HF Inference Router.

Token resolution (same vault mechanism as chat keys, never logged or emitted):
  1. the visual_designer agent's own config when its provider is "huggingface"
  2. any named vault key tagged with provider "huggingface"
     (config.find_vault_key)
  3. the HF_TOKEN environment variable

Events carry the model name + latency + image_mode, never the key.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path

import httpx

from backend.agents import llm as _llm  # noqa: F401  (import sanitizes proxy env)

HF_MODEL = "black-forest-labs/FLUX.1-schnell"
HF_ENDPOINT = (
    "https://router.huggingface.co/hf-inference/models/" + HF_MODEL
)

# Rendered PNGs live here: backend/data/assets/<run_id>/<asset_id>.png
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ASSETS_DIR = DATA_DIR / "assets"

_log = logging.getLogger("campaign.hf")


class HfImageError(Exception):
    """Image generation failed. `status` is the HTTP status (None on transport
    errors); `auth` is True for 401/403 — bad/expired token or a gated model
    the token hasn't been granted (no retry is attempted for these)."""

    def __init__(self, message: str, status: int | None = None,
                 retry_after: float = 0.0):
        super().__init__(message)
        self.status = status
        self.auth = status in (401, 403)
        # Suggested wait before retrying (e.g. HF cold-start estimated_time).
        self.retry_after = retry_after


def resolve_hf_token() -> str:
    """Return the configured Hugging Face token, or "" when none exists."""
    try:
        from backend.config import find_vault_key, resolve_llm
    except ImportError:
        find_vault_key = None  # type: ignore[assignment]
        resolve_llm = None  # type: ignore[assignment]
    if resolve_llm is not None:
        try:
            cfg = resolve_llm("visual_designer")
            if (cfg.get("provider") or "") == "huggingface" and cfg.get("api_key"):
                return cfg["api_key"]
        except Exception:  # noqa: BLE001 — fall through to the next source
            pass
    if find_vault_key is not None:
        try:
            key = find_vault_key("huggingface")
            if key:
                return key
        except Exception:  # noqa: BLE001 — fall through to env
            pass
    return os.environ.get("HF_TOKEN", "")


def asset_file_path(run_id: str, asset_id: str) -> Path:
    return ASSETS_DIR / run_id / f"{asset_id}.png"


def asset_url(run_id: str, asset_id: str) -> str:
    return f"/api/campaigns/{run_id}/assets/{asset_id}.png"


def save_png(run_id: str, asset_id: str, data: bytes) -> Path:
    """Persist rendered PNG bytes under the run's asset dir. Returns the path."""
    path = asset_file_path(run_id, asset_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _auth_hint(status: int, detail: str) -> str:
    if status == 401:
        return ("Hugging Face rejected the token (401). Check the key in "
                "Settings → API Keys → Hugging Face.")
    if status == 403:
        return ("Hugging Face refused access (403). FLUX.1-schnell is a gated "
                "model — while logged in, open "
                "https://huggingface.co/black-forest-labs/FLUX.1-schnell and "
                "click 'Agree and access', then retry.")
    return detail


async def generate_image(
    prompt: str,
    token: str,
    *,
    timeout: float = 90.0,
) -> tuple[bytes, dict]:
    """Render one image via FLUX.1-schnell.

    Returns (png_bytes, info{model, latency_ms, retries}). Raises HfImageError.
    Retries transient failures (429, 502/503/504) with exponential backoff,
    honoring Retry-After and HF's model-loading estimated_time; 401/403/400
    fail fast with an actionable message. The token never appears in logs.
    """
    t0 = time.perf_counter()
    retries = 0
    last_exc: Exception | None = None
    for attempt in range(4):  # 1 initial + 3 retries
        try:
            data, ctype = await _post_once(prompt, token, timeout)
        except HfImageError as exc:
            if exc.auth or exc.status == 400 or attempt == 3:
                raise
            last_exc = exc
            retries = attempt + 1
            wait = max(2.0 * (2 ** attempt), exc.retry_after)
            _log.warning("hf image %s -> %s, retry %d/3 in %.1fs",
                         HF_MODEL, exc.status, retries, wait)
            await asyncio.sleep(wait)
            continue
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            if attempt == 3:
                raise HfImageError(
                    f"image request failed: {type(exc).__name__}") from exc
            last_exc = exc
            retries = attempt + 1
            wait = 2.0 * (2 ** attempt)
            _log.warning("hf image %s -> %s, retry %d/3 in %.1fs",
                         HF_MODEL, type(exc).__name__, retries, wait)
            await asyncio.sleep(wait)
            continue
        if not ctype.startswith("image/"):
            raise HfImageError(f"unexpected content-type {ctype!r}")
        if len(data) < 1024:
            raise HfImageError("empty image response")
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return data, {"model": HF_MODEL, "latency_ms": latency_ms,
                      "retries": retries}
    raise HfImageError(
        f"image request failed after retries: {last_exc}") from last_exc


async def _post_once(prompt: str, token: str,
                     timeout: float) -> tuple[bytes, str]:
    """Single POST to the HF router. Returns (body, content_type).

    Raises HfImageError for HTTP errors (auth errors flagged, transient
    errors carrying retry_after for cold starts).
    """
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(
            HF_ENDPOINT,
            headers={"Authorization": f"Bearer {token}"},
            json={"inputs": prompt},
        )
    if r.status_code in (401, 403):
        detail = ""
        try:
            detail = str(r.json().get("error", ""))[:200]
        except Exception:  # noqa: BLE001
            pass
        raise HfImageError(_auth_hint(r.status_code, detail),
                           status=r.status_code)
    if r.status_code == 400:
        raise HfImageError(
            f"Hugging Face rejected the request (400): {r.text[:200]}",
            status=400)
    if r.status_code in (429, 502, 503, 504):
        # HF cold start: 503 "model is currently loading" carries
        # estimated_time — wait for it (capped) instead of blind backoff.
        eta = 0.0
        if r.status_code == 503:
            try:
                eta = min(float(r.json().get("estimated_time") or 0), 60.0)
            except Exception:  # noqa: BLE001
                eta = 0.0
        raise HfImageError(f"transient {r.status_code}",
                           status=r.status_code, retry_after=eta)
    if r.status_code >= 400:
        # Any other 4xx/5xx (e.g. 404) — fail fast, no retry.
        raise HfImageError(
            f"image request failed ({r.status_code}): {r.text[:200]}",
            status=r.status_code)
    return r.content, r.headers.get("content-type", "")

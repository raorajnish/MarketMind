"""Agnes AI image + video generation client.

Image:  POST {base}/v1/images/generations {"model": "agnes-image-2.1-flash",
        "prompt": ...} -> {"data": [{"url": "https://...png"}], ...};
        the URL is then downloaded (same client) and PNG bytes returned.
Video:  POST {base}/v1/videos {"model": "agnes-video-v2.0", "prompt": ...,
        "width": 1280, "height": 704, "num_frames": 121, "frame_rate": 24}
        -> {"video_id": ..., "status": "queued", ...} (async job);
        poll GET {base}/agnesapi?video_id=<id> for status / video_url.

Key resolution (same vault mechanism as chat keys, never logged or emitted):
  1. the visual_designer agent's own config when its provider is "agnes"
  2. any named vault key tagged with provider "agnes" (config.find_vault_key)
  3. the AGNES_API_KEY environment variable

Video helpers are client-ready but NOT wired into the campaign pipeline —
that needs product decisions first (async jobs, run lifecycle, storage).

Events carry the model name + latency, never the key.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
from pathlib import Path

import httpx

from backend.agents import llm as _llm  # noqa: F401  (import sanitizes proxy env)

AGNES_BASE = "https://apihub.agnes-ai.com"
IMAGE_MODEL = "agnes-image-2.1-flash"
VIDEO_MODEL = "agnes-video-v2.0"

# Rendered PNGs live here: backend/data/assets/<run_id>/<asset_id>.png
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ASSETS_DIR = DATA_DIR / "assets"

_log = logging.getLogger("campaign.agnes")


class AgnesError(Exception):
    """Base for Agnes AI failures. `status` is the HTTP status (None on
    transport errors); `auth` is True for 401/403 — bad/expired key (no retry
    is attempted for these)."""

    def __init__(self, message: str, status: int | None = None,
                 retry_after: float = 0.0):
        super().__init__(message)
        self.status = status
        self.auth = status in (401, 403)
        self.retry_after = retry_after


class AgnesImageError(AgnesError):
    """Image generation / download failed."""


class AgnesVideoError(AgnesError):
    """Video submit / poll failed."""


def resolve_agnes_key() -> str:
    """Return the configured Agnes AI key, or "" when none exists."""
    try:
        from backend.config import find_vault_key, resolve_llm
    except ImportError:
        find_vault_key = None  # type: ignore[assignment]
        resolve_llm = None  # type: ignore[assignment]
    if resolve_llm is not None:
        try:
            cfg = resolve_llm("visual_designer")
            if (cfg.get("provider") or "") == "agnes" and cfg.get("api_key"):
                return cfg["api_key"]
        except Exception:  # noqa: BLE001 — fall through to the next source
            pass
    if find_vault_key is not None:
        try:
            key = find_vault_key("agnes")
            if key:
                return key
        except Exception:  # noqa: BLE001 — fall through to env
            pass
    return os.environ.get("AGNES_API_KEY", "")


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
        return ("Agnes AI rejected the key (401). Check the key in "
                "Settings → API Keys → Agnes AI.")
    if status == 403:
        return ("Agnes AI refused access (403). The key may be revoked or "
                "lack image/video permission — regenerate it on the Agnes AI "
                "dashboard and update Settings → API Keys → Agnes AI.")
    return detail


def _headers(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


async def _raise_for_status(r: httpx.Response, err_cls: type[AgnesError],
                            what: str) -> None:
    """Translate HTTP errors into AgnesError. Never raises for 2xx."""
    status = r.status_code
    if status < 400:
        return
    if status in (401, 403):
        detail = ""
        try:
            detail = str(r.json().get("error", ""))[:200]
        except Exception:  # noqa: BLE001
            pass
        raise err_cls(_auth_hint(status, detail), status=status)
    if status == 400:
        raise err_cls(f"Agnes AI rejected the request (400): {r.text[:200]}",
                      status=400)
    if status in (429, 502, 503, 504):
        retry_after = 0.0
        try:
            retry_after = min(float(r.headers.get("retry-after") or 0), 60.0)
        except Exception:  # noqa: BLE001
            pass
        raise err_cls(f"transient {status} on {what}", status=status,
                      retry_after=retry_after)
    raise err_cls(f"{what} failed ({status}): {r.text[:200]}", status=status)


async def _with_retries(coro_factory, err_cls: type[AgnesError], what: str,
                        *, attempts: int = 4):
    """Run coro_factory() with exponential backoff on transient failures.

    Auth errors and 400 fail fast; transport errors retry. Returns the
    coroutine's result. Raises err_cls on exhaustion.
    """
    last_exc: Exception | None = None
    retries = 0
    for attempt in range(attempts):
        try:
            result = await coro_factory()
            return result, retries
        except err_cls as exc:
            if exc.auth or exc.status == 400 or attempt == attempts - 1:
                raise
            last_exc = exc
            retries = attempt + 1
            wait = max(2.0 * (2 ** attempt), exc.retry_after)
            _log.warning("agnes %s -> %s, retry %d/%d in %.1fs",
                         what, exc.status, retries, attempts - 1, wait)
            await asyncio.sleep(wait)
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            if attempt == attempts - 1:
                raise err_cls(
                    f"{what} failed: {type(exc).__name__}") from exc
            last_exc = exc
            retries = attempt + 1
            wait = 2.0 * (2 ** attempt)
            _log.warning("agnes %s -> %s, retry %d/%d in %.1fs",
                         what, type(exc).__name__, retries, attempts - 1, wait)
            await asyncio.sleep(wait)
    raise err_cls(f"{what} failed after retries: {last_exc}") from last_exc


def _sniff_image_mime(data: bytes) -> str | None:
    """Identify jpeg/png/webp from magic bytes. None when unknown."""
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _prepare_reference_image(ref: str | None) -> str | None:
    """Return the value for the Agnes `image` (img2img) parameter, or None.

    Accepts a public URL (passed through), a data URI (passed through), or
    a local file path (read, format-sniffed, embedded as a data URI).
    Never raises and never logs the image content: on any failure it logs a
    warning and returns None so the campaign generates without the
    reference instead of dying.
    """
    if not ref or not str(ref).strip():
        return None
    ref = str(ref).strip()
    if ref.startswith(("http://", "https://", "data:")):
        return ref
    try:
        data = Path(ref).read_bytes()
    except OSError as exc:
        _log.warning("reference image unreadable (%s) — generating without it",
                     type(exc).__name__)
        return None
    mime = _sniff_image_mime(data)
    if mime is None:
        _log.warning("reference image has an unrecognized format — "
                     "generating without it")
        return None
    import base64
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


async def generate_image(
    prompt: str,
    key: str,
    *,
    timeout: float = 90.0,
    reference_image: str | None = None,
) -> tuple[bytes, dict]:
    """Render one image via agnes-image-2.1-flash.

    `reference_image` (optional) anchors the render on a product: a public
    URL or data URI is passed through to the Agnes `image` (img2img)
    parameter; a local path is embedded as a data URI. When reference prep
    fails the generation proceeds without it — a bad reference never kills
    the campaign.

    Returns (png_bytes, info{model, latency_ms, retries, source_url}). The generation
    POST returns a JSON payload with data[0].url; the file is then downloaded
    (its own small retry loop — a download hiccup never re-spends a
    generation). source_url is the public CDN address of the render, for
    reuse as e.g. a video first frame. Raises AgnesImageError. The key never appears in logs.
    """
    t0 = time.perf_counter()
    ref_param = _prepare_reference_image(reference_image)
    if reference_image and ref_param is None:
        _log.warning("proceeding without reference image")

    async def _gen():
        async with httpx.AsyncClient(timeout=timeout) as client:
            payload = {"model": IMAGE_MODEL, "prompt": prompt}
            if ref_param is not None:
                payload["image"] = ref_param
            r = await client.post(
                f"{AGNES_BASE}/v1/images/generations",
                headers=_headers(key),
                json=payload,
            )
            await _raise_for_status(r, AgnesImageError, "image generation")
            try:
                url = r.json()["data"][0]["url"]
            except (KeyError, IndexError, TypeError, ValueError) as exc:
                raise AgnesImageError(
                    "unexpected image response shape") from exc
            return url

    # Phase 1 — generation (retried). The download below is separate so a
    # network hiccup fetching the file never burns another generation.
    url, gen_retries = await _with_retries(_gen, AgnesImageError,
                                           "image generation")

    async def _dl():
        # NOTE: the output CDN URL is pre-signed/public — sending the
        # Bearer token here makes the CDN answer 401 (verified 2026-10-09).
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.get(url)
            await _raise_for_status(r, AgnesImageError, "image download")
            return r.content, r.headers.get("content-type", "")

    (data, _ctype), _ = await _with_retries(_dl, AgnesImageError,
                                              "image download", attempts=3)
    # Lenient on content-type (some CDNs serve images generically) — the
    # size floor is the real signal.
    if len(data) < 1024:
        raise AgnesImageError("empty image download")
    latency_ms = int((time.perf_counter() - t0) * 1000)
    return data, {"model": IMAGE_MODEL, "latency_ms": latency_ms,
                  "retries": gen_retries, "source_url": url}


async def submit_video(
    prompt: str,
    key: str,
    *,
    width: int = 1280,
    height: int = 704,
    num_frames: int = 121,
    frame_rate: int = 24,
    timeout: float = 60.0,
) -> tuple[str, dict]:
    """Submit an async text-to-video job via agnes-video-v2.0.

    Returns (video_id, info{status, model}). Raises AgnesVideoError.
    NOT wired into the campaign pipeline — client-ready only.
    """
    t0 = time.perf_counter()

    async def _submit():
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(
                f"{AGNES_BASE}/v1/videos",
                headers=_headers(key),
                json={"model": VIDEO_MODEL, "prompt": prompt, "width": width,
                      "height": height, "num_frames": num_frames,
                      "frame_rate": frame_rate},
            )
            await _raise_for_status(r, AgnesVideoError, "video submit")
            try:
                body = r.json()
                video_id = body["video_id"]
            except (KeyError, TypeError, ValueError) as exc:
                raise AgnesVideoError(
                    "unexpected video submit response shape") from exc
            return video_id, body

    (video_id, body), _ = await _with_retries(_submit, AgnesVideoError,
                                              "video submit")
    latency_ms = int((time.perf_counter() - t0) * 1000)
    return video_id, {"status": body.get("status", "queued"),
                      "model": VIDEO_MODEL, "latency_ms": latency_ms}


async def poll_video(
    video_id: str,
    key: str,
    *,
    timeout: float = 30.0,
) -> dict:
    """Single status poll for an async video job.

    Returns the decoded status payload (keys vary: "status", "progress",
    "video_url"/"url" on completion). Raises AgnesVideoError on HTTP errors.
    Callers decide completion/failure from the payload.
    NOT wired into the campaign pipeline — client-ready only.
    """
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.get(
            f"{AGNES_BASE}/agnesapi",
            params={"video_id": video_id},
            headers=_headers(key),
        )
        await _raise_for_status(r, AgnesVideoError, "video poll")
        try:
            return r.json()
        except ValueError as exc:
            raise AgnesVideoError("unexpected video poll response") from exc

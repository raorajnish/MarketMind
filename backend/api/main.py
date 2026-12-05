"""FastAPI entrypoint: campaign runs, SSE event streaming, snapshots.

Endpoints (exact contract shared with the frontend agent):
  POST /api/campaigns            {product_name, description, target_audience,
                                 tone_hints, launch_window} -> {run_id, status}
  GET  /api/campaigns/{id}/events  SSE text/event-stream; replays persisted
                                   events on connect, then streams live
  GET  /api/campaigns/{id}       -> {brief, assets[], critiques[],
                                     keyword_network, timing_grid[],
                                     escalations[], status}
  GET  /api/campaigns            -> [{run_id, product_name, status, created_at}]

Runner sourcing: prefers backend.orchestrator.runner.run_campaign (the
agents/graph agent's code, signature: async def run_campaign(brief: dict)
yielding event dicts). Falls back to the clearly-labeled demo scaffold in
observability/demo_events.py until the real runner is importable.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import shutil
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from typing import AsyncIterator

import httpx
from PIL import Image
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

from backend.db.store import Store, utcnow
from backend.reports.client_report import build_client_report
from backend.reports.pdf import render_pdf as render_client_pdf
from backend.agents import llm as llm_mod
from backend.agents.base import extract_json
from backend.orchestrator.state import CompanyProfile, GraphState
from backend.config import (
    AGENT_NAMES,
    PROVIDERS,
    create_key,
    delete_key,
    find_key_for_provider,
    get_settings,
    list_keys,
    live_mode_available,
    resolve_base_url,
    resolve_llm,
    update_agent,
    update_global,
)

log = logging.getLogger("campaign-engine")

store = Store()
_tasks: set[asyncio.Task] = set()

# Uploaded reference product images live here: backend/data/refs/<uuid>.<ext>
# (staging) and backend/data/refs/<run_id>/ref.<ext> (attached to a run).
REFS_DIR = Path(__file__).resolve().parent.parent / "data" / "refs"
_REF_MIME_TO_EXT = {"image/jpeg": ".jpg", "image/png": ".png",
                    "image/webp": ".webp"}
_REF_MAX_BYTES = 5 * 1024 * 1024
_MAX_ACTIVE_RUNS = 3
_HOSTED_DAILY_RUN_LIMIT = 25


# ---------------------------------------------------------------- models
class BriefIn(BaseModel):
    product_name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)
    target_audience: str = Field(default="", max_length=1000)
    tone_hints: str = Field(default="", max_length=1000)
    launch_window: str = Field(default="", max_length=20)
    video_duration: int = Field(default=15, ge=5, le=15)  # 5|10|15s -> 1|2|3 scenes
    regions: list[str] | None = None
    reference_image_url: str = Field(default="", max_length=2000)  # optional pasted URL
    reference_image_ref: str = Field(default="", max_length=64)  # upload token from /api/uploads/reference


class SettingsUpdate(BaseModel):
    scope: str = Field(pattern="^(global|agent)$")
    agent: str = ""
    patch: dict = Field(default_factory=dict)


class SettingsTest(BaseModel):
    """Manual connection-test request. Overrides are optional; anything
    missing falls back to the resolved stored config for the agent (or
    global). The key is never logged or returned."""
    provider: str | None = None
    model: str | None = None
    api_key: str | None = None
    key_id: str | None = None
    agent: str | None = None


# One-line roles for the settings page (dev prototype).
AGENT_ROLES = {
    "market_intel": "Grounds the campaign in the live market — trends, competitors, cultural moments.",
    "brand_architect": "Writes the brand constitution (voice, tone, taboos) every agent must obey.",
    "video_director": "Directs two luxury video concepts — logline, shots, mood, VO beats.",
    "social_copywriter": "Writes the Instagram, LinkedIn, and WhatsApp copy suite.",
    "seo_strategist": "Writes the optimized blog article and the keyword set.",
    "critic": "Scores every asset against the brand constitution; forces redesigns.",
    "localization_specialist": "Re-aligns approved assets culturally for India and the US.",
    "visual_designer": "Renders campaign visuals from approved assets — FLUX image generation via Hugging Face.",
    "video_producer": "Produces the multi-scene campaign video from the approved video concept — Agnes AI, scenes shown as they render.",
    "account_manager": "Compiles the client-ready campaign package.",
}

_PROMPTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "..", "prompts")


def _system_prompt(name: str) -> str | None:
    path = os.path.join(_PROMPTS_DIR, f"{name}.v1.md")
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return fh.read()
    except OSError:
        return None


# ---------------------------------------------------------------- runner
def _get_runner():
    """Return (run_campaign, is_fallback). Real orchestrator wins when present."""
    try:
        from backend.orchestrator.runner import run_campaign  # noqa
        return run_campaign, False
    except ImportError:
        log.warning(
            "backend.orchestrator.runner not importable — using demo scaffold; "
            "real orchestrator takes precedence once it lands."
        )
        from backend.observability.demo_events import demo_run_campaign
        return demo_run_campaign, True


async def _execute_run(run_id: str, brief: dict) -> None:
    mode = "demo"
    try:
        mode = "live" if live_mode_available() else "demo"
        store.set_status(run_id, "running")
        run_campaign, is_fallback = _get_runner()
        if is_fallback:
            log.warning("run %s executing on demo scaffold", run_id)
        async for event in run_campaign(brief):
            event = dict(event or {})
            # Backfill fields the runner may omit; contract says it should set them.
            event.setdefault("run_id", run_id)
            event.setdefault("ts", utcnow())
            event.setdefault("mode", mode)
            event["data"] = event.get("data") or {}
            store.append_event(run_id, event)
            if event["type"] in ("run_completed", "run_failed"):
                return
        raise RuntimeError("Campaign runner exited without a terminal event")
    except Exception:  # never leave a run hanging in "running"
        log.exception("run %s failed", run_id)
        err = {
            "type": "run_failed", "run_id": run_id, "ts": utcnow(),
            "mode": mode,
            "data": {"error": "The campaign could not finish. See the backend logs for details."},
        }
        store.append_event(run_id, err)


# ---------------------------------------------------------------- app
@asynccontextmanager
async def lifespan(app: FastAPI):
    get_settings()
    store.fail_interrupted_runs()
    try:
        yield
    finally:
        tasks = tuple(_tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        store.fail_interrupted_runs()


app = FastAPI(title="MarketMind AI API", lifespan=lifespan)

_ALLOWED_ORIGINS = [
    origin.strip() for origin in os.environ.get(
        "MARKETMIND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",") if origin.strip()
]
_SESSION_COOKIE = "marketmind_session"
_SESSION_TTL = 8 * 60 * 60


def _session_signature(secret: str, expires: str) -> str:
    message = f"marketmind-workspace-session:{expires}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def _private_access(request: Request) -> bool:
    secret = os.environ.get("MARKETMIND_ADMIN_TOKEN")
    if secret:
        expires, _, signature = request.cookies.get(_SESSION_COOKIE, "").partition(".")
        return bool(re.fullmatch(r"[0-9]{1,12}", expires)) and int(expires) > time.time() and (
            hmac.compare_digest(signature.encode(), _session_signature(secret, expires).encode())
        )
    return (
        request.url.hostname in ("localhost", "127.0.0.1", "::1")
        and request.client is not None
        and request.client.host in ("127.0.0.1", "::1", "testclient")
    )


@app.middleware("http")
async def protect_workspace(request: Request, call_next):
    path = request.url.path
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD", "OPTIONS") and origin:
        if origin not in _ALLOWED_ORIGINS and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "Origin is not allowed"}, status_code=403)
    if (path.startswith("/api/") and not path.startswith("/api/share/")
            and path != "/api/session" and request.method != "OPTIONS"
            and not _private_access(request)):
        return JSONResponse({"detail": "Workspace sign-in required"}, status_code=401)
    return await call_next(request)


class ReferenceBodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] != "/api/uploads/reference":
            return await self.app(scope, receive, send)

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > _REF_MAX_BYTES + 64 * 1024:
                raise HTTPException(status_code=413, detail="image must be 5MB or smaller")
            return message

        return await self.app(scope, limited_receive, send)


app.add_middleware(ReferenceBodyLimit)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class WorkspaceSignIn(BaseModel):
    token: str = Field(max_length=1024)


@app.get("/api/session")
async def session_status(request: Request):
    return {"authenticated": _private_access(request)}


@app.post("/api/session")
async def sign_in(body: WorkspaceSignIn, request: Request):
    secret = os.environ.get("MARKETMIND_ADMIN_TOKEN")
    if request.url.scheme != "https" and request.url.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise HTTPException(status_code=400, detail="Workspace sign-in requires HTTPS")
    if not secret or not hmac.compare_digest(body.token.encode(), secret.encode()):
        raise HTTPException(status_code=401, detail="Invalid workspace token")
    response = JSONResponse({"authenticated": True})
    expires = str(int(time.time()) + _SESSION_TTL)
    session = f"{expires}.{_session_signature(secret, expires)}"
    response.set_cookie(_SESSION_COOKIE, session, max_age=_SESSION_TTL, httponly=True,
                        secure=request.url.scheme == "https", samesite="strict")
    return response


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def root():
    return {"service": "campaign-engine", "docs": "/docs"}


# ------------------------------------------------------------- reference images
@app.post("/api/uploads/reference", status_code=201)
async def upload_reference(file: UploadFile = File(...)):
    """Accept an optional reference product image for a campaign brief.

    Only jpeg/png/webp, <=5MB. Returns {"ref_id"} — the frontend passes it
    back as `reference_image_ref` when creating the campaign.
    """
    ctype = (file.content_type or "").lower().split(";")[0].strip()
    ext = _REF_MIME_TO_EXT.get(ctype)
    if ext is None:
        raise HTTPException(status_code=400,
                            detail="only jpeg, png or webp images are accepted")
    data = await file.read(_REF_MAX_BYTES + 1)
    if len(data) > _REF_MAX_BYTES:
        raise HTTPException(status_code=400,
                            detail="image must be 5MB or smaller")
    def validate_image() -> None:
        expected = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}[ctype]
        try:
            with Image.open(BytesIO(data), formats=[expected]) as image:
                if image.width * image.height > 16_000_000:
                    raise ValueError("image dimensions exceed the limit")
                image.verify()
            with Image.open(BytesIO(data), formats=[expected]) as image:
                image.load()
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            raise HTTPException(status_code=400, detail="Invalid image or unsupported dimensions")

    await asyncio.to_thread(validate_image)
    ref_id = uuid.uuid4().hex
    REFS_DIR.mkdir(parents=True, exist_ok=True)
    cutoff = time.time() - 24 * 60 * 60
    for path in REFS_DIR.glob("*.*"):
        if not re.fullmatch(r"[0-9a-f]{32}\.(?:jpg|jpeg|png|webp)", path.name):
            continue
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink(missing_ok=True)
        except OSError:
            log.warning("Could not remove an expired reference upload", exc_info=True)
    (REFS_DIR / f"{ref_id}{ext}").write_bytes(data)
    return {"ref_id": ref_id}


def _attach_reference_image(run_id: str, payload: dict) -> None:
    """Move a staged reference upload into the run's dir and record its path.

    Never raises: an unknown/gone ref_id only logs a warning and the
    campaign proceeds without a reference image.
    """
    ref_id = (payload.get("reference_image_ref") or "").strip()
    if not ref_id:
        return
    if not re.fullmatch(r"[0-9a-f]{32}", ref_id):
        log.warning("run %s: ignoring malformed reference_image_ref", run_id)
        return
    matches = list(REFS_DIR.glob(f"{ref_id}.*"))
    if not matches:
        log.warning("run %s: reference upload %s not found — continuing "
                    "without reference image", run_id, ref_id)
        return
    src = matches[0]
    if src.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
        log.warning("run %s: reference upload has unexpected type — "
                    "continuing without it", run_id)
        return
    try:
        dest_dir = REFS_DIR / run_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"ref{src.suffix.lower()}"
        src.rename(dest)
        payload["reference_image_path"] = str(dest.resolve())
    except OSError as exc:
        log.warning("run %s: could not attach reference image (%s) — "
                    "continuing without it", run_id, exc)


def _queue_campaign(payload: dict, *, source_run: dict | None = None) -> dict:
    if len(_tasks) >= _MAX_ACTIVE_RUNS:
        raise HTTPException(status_code=429, detail="Too many campaigns are running. Try again later.")
    if os.environ.get("MARKETMIND_ADMIN_TOKEN"):
        midnight = utcnow().split("T", 1)[0] + "T00:00:00+00:00"
        if store.count_runs_since(midnight) >= _HOSTED_DAILY_RUN_LIMIT:
            raise HTTPException(status_code=429, detail="Daily workspace campaign limit reached")
    run_id = uuid.uuid4().hex[:12]
    if source_run is None:
        profile = store.get_company_profile()
        if any(profile.values()):
            payload["company_profile"] = profile
            if not payload.get("target_audience", "").strip():
                payload["target_audience"] = profile.get("audience", "")
            if not payload.get("tone_hints", "").strip():
                payload["tone_hints"] = profile.get("brand_voice", "")
        _attach_reference_image(run_id, payload)
    else:
        original = source_run["brief"]
        payload["rerun_of"] = source_run["run_id"]
        payload["company_profile"] = original.get("company_profile")
        payload["reference_image_ref"] = ""
        if original.get("reference_image_path"):
            filename = Path(original["reference_image_path"]).name
            source = (REFS_DIR / source_run["run_id"] / filename).resolve()
            if (re.fullmatch(r"ref\.(?:jpg|jpeg|png|webp)", filename)
                    and source.is_relative_to(REFS_DIR.resolve()) and source.is_file()):
                try:
                    target_dir = REFS_DIR / run_id
                    target_dir.mkdir(parents=True, exist_ok=True)
                    target = target_dir / filename
                    shutil.copyfile(source, target)
                    payload["reference_image_path"] = str(target.resolve())
                except OSError:
                    raise HTTPException(status_code=409, detail="Could not copy the original reference image.")
            elif not payload.get("reference_image_url"):
                raise HTTPException(status_code=409, detail="The original reference image is missing.")
    store.create_run(run_id, payload, "queued", utcnow())
    task = asyncio.create_task(_execute_run(run_id, payload))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return {"run_id": run_id, "status": "queued"}


@app.post("/api/campaigns")
async def create_campaign(brief: BriefIn):
    return _queue_campaign(brief.model_dump())


@app.post("/api/campaigns/{run_id}/rerun", status_code=201)
async def rerun_campaign(run_id: str):
    original = store.get_run(run_id)
    if original is None:
        raise HTTPException(status_code=404, detail="Campaign not found.")
    if original["status"] not in ("completed", "failed"):
        raise HTTPException(status_code=409, detail="Wait for this run to finish before rerunning it.")
    return _queue_campaign(BriefIn.model_validate(original["brief"]).model_dump(), source_run=original)


@app.get("/api/company-profile", response_model=CompanyProfile)
async def read_company_profile():
    return store.get_company_profile()


@app.put("/api/company-profile", response_model=CompanyProfile)
async def save_company_profile(profile: CompanyProfile):
    cleaned = {field: value.strip() for field, value in profile.model_dump().items()}
    store.save_company_profile(cleaned)
    return cleaned


def _sse(event: dict) -> str:
    # NOTE: no `event:` line on purpose — the frontend listens via onmessage,
    # which only fires for unnamed SSE frames. The event type lives in data.type.
    return f"id: {event['id']}\ndata: {json.dumps(event, default=str)}\n\n"


@app.get("/api/campaigns/{run_id}/events")
async def stream_events(run_id: str, request: Request):
    run = store.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="unknown run_id")

    last_id = request.headers.get("last-event-id", "")
    cursor = int(last_id) if re.fullmatch(r"[0-9]{1,18}", last_id) else 0

    async def gen() -> AsyncIterator[str]:
        after_id = cursor
        clock = asyncio.get_running_loop().time
        heartbeat = clock() + 20
        while not await request.is_disconnected():
            # Read status first. Terminal status and its event commit together.
            status = store.get_run(run_id)["status"]
            for event in store.get_events(run_id, after_id=after_id):
                after_id = event["id"]
                yield _sse(event)
                heartbeat = clock() + 20
                if event["type"] in ("run_completed", "run_failed"):
                    return
            if status in ("completed", "failed"):
                return
            if clock() >= heartbeat:
                yield ": ping\n\n"
                heartbeat = clock() + 20
            await asyncio.sleep(0.5)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/campaigns/{run_id}")
async def get_campaign(run_id: str):
    snap = store.get_snapshot(run_id)
    if snap is None:
        raise HTTPException(status_code=404, detail="unknown run_id")
    return snap


@app.get("/api/campaigns/{run_id}/assets/{filename}")
async def get_campaign_asset(run_id: str, filename: str):
    """Serve a rendered asset (PNG visual or MP4 video) from the run's asset dir.

    Filenames are restricted to the run's own directory (no traversal);
    only .png/.mp4 files the agents wrote are served.
    """
    from backend.agents.hf_images import ASSETS_DIR
    safe = re.sub(r"[^a-zA-Z0-9_.-]", "", filename)
    ext_ok = safe.endswith(".png") or safe.endswith(".mp4")
    if not ext_ok or safe != filename or ".." in filename:
        raise HTTPException(status_code=400, detail="invalid filename")
    path = (ASSETS_DIR / run_id / safe).resolve()
    try:
        path.relative_to(ASSETS_DIR.resolve())
    except ValueError:
        raise HTTPException(status_code=400, detail="invalid path")
    if not path.is_file():
        raise HTTPException(status_code=404, detail="asset not found")
    media_type = "video/mp4" if safe.endswith(".mp4") else "image/png"
    return FileResponse(path, media_type=media_type)


@app.get("/api/campaigns/{run_id}/reference")
async def get_campaign_reference(run_id: str):
    """Serve the reference product image attached to a run (admin preview).

    404 when the brief had no reference image.
    """
    if not re.fullmatch(r"[0-9a-f]{12}", run_id or ""):
        raise HTTPException(status_code=404, detail="unknown run_id")
    run_dir = (REFS_DIR / run_id).resolve()
    try:
        run_dir.relative_to(REFS_DIR.resolve())
    except ValueError:
        raise HTTPException(status_code=404, detail="unknown run_id")
    for ext, media_type in ((".jpg", "image/jpeg"), (".jpeg", "image/jpeg"),
                            (".png", "image/png"), (".webp", "image/webp")):
        path = run_dir / f"ref{ext}"
        if path.is_file():
            return FileResponse(path, media_type=media_type)
    raise HTTPException(status_code=404, detail="no reference image")


# ------------------------------------------------------------- share links
@app.post("/api/campaigns/{run_id}/share", status_code=201)
async def create_share_link(run_id: str):
    """Create a share token for a run's read-only client report."""
    if store.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="unknown run_id")
    share = store.create_share(run_id)
    return {"token": share["token"], "url": f"/share/{share['token']}"}


@app.delete("/api/campaigns/{run_id}/share", status_code=204)
async def revoke_share_link(run_id: str):
    """Revoke all share tokens for a run."""
    if store.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="unknown run_id")
    store.revoke_share(run_id)
    return None


@app.get("/api/share/{token}")
async def read_share(token: str):
    """Read-only client report for a share token. No agent internals."""
    share = store.get_share(token)
    if share is None:
        raise HTTPException(status_code=404, detail="unknown or revoked share token")
    snap = store.get_snapshot(share["run_id"])
    if snap is None:
        raise HTTPException(status_code=404, detail="run not found")
    return JSONResponse(build_client_report(snap, run_id=share["run_id"], share_token=token),
                        headers={"Cache-Control": "private, no-store",
                                 "Referrer-Policy": "no-referrer"})


@app.get("/api/share/{token}/assets/{filename}")
async def read_shared_asset(token: str, filename: str):
    share = store.get_share(token)
    if share is None:
        raise HTTPException(status_code=404, detail="unknown or revoked share token")
    run_id = share["run_id"]
    snapshot = store.get_snapshot(run_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="run not found")
    report = build_client_report(snapshot, run_id=run_id, share_token=token)
    url = f"/api/share/{token}/assets/{filename}"
    if not any(isinstance(asset["content"], dict) and asset["content"].get("url") == url
               for assets in report["assets_by_region"].values() for asset in assets):
        raise HTTPException(status_code=404, detail="asset not published")
    response = await get_campaign_asset(run_id, filename)
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


# ------------------------------------------------------------- PDF export
@app.get("/api/campaigns/{run_id}/export.pdf")
async def export_pdf(run_id: str):
    """One-click brand deck PDF for a run."""
    snap = store.get_snapshot(run_id)
    if snap is None:
        raise HTTPException(status_code=404, detail="unknown run_id")
    report = build_client_report(snap, run_id=run_id)
    pdf_bytes = render_client_pdf(report)
    product = re.sub(r"[^a-z0-9]+", "-", (report.get("product_name") or "campaign").lower()).strip("-")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="marketmind-{product}-deck.pdf"'},
    )


@app.get("/api/campaigns")
async def list_campaigns():
    return store.list_runs()


@app.get("/api/settings")
async def read_settings():
    return get_settings()


@app.put("/api/settings")
async def write_settings(update: SettingsUpdate):
    try:
        if update.scope == "global":
            settings = update_global(update.patch or {})
        else:
            if update.agent not in AGENT_NAMES:
                raise HTTPException(status_code=400,
                                    detail=f"unknown agent: {update.agent}")
            settings = update_agent(update.agent, update.patch or {})
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    # Return the masked settings directly — same shape as GET /api/settings,
    # which is what the frontend's SettingsResponse type expects.
    return settings


class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    provider: str
    api_key: str = Field(min_length=1)
    base_url: str | None = None


@app.get("/api/settings/keys")
async def list_api_keys():
    """Masked named-key vault: [{id, name, provider, key_set, base_url}]."""
    return list_keys()


@app.post("/api/settings/keys", status_code=201)
async def create_api_key(body: KeyIn):
    """Create a named vault key; returns the masked entry (never the raw key)."""
    try:
        return create_key(body.name, body.provider, body.api_key, body.base_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/api/settings/keys/{key_id}", status_code=204)
async def delete_api_key(key_id: str):
    """Delete a vault key. 400 when still referenced by global or an agent."""
    try:
        delete_key(key_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="unknown key id")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return None


@app.get("/api/providers")
async def list_providers():
    """Provider registry for the Settings UI: id, label, default models."""
    return [
        {"id": pid, "label": info["label"], "models": list(info["models"])}
        for pid, info in PROVIDERS.items()
    ]


# ---------------------------------------------------------------- live models
# Substrings marking a model as NOT chat-completions capable (audio, image,
# video, speech, embeddings, legacy completion models, ...).
_NON_CHAT_HINTS = (
    "whisper", "tts", "embedding", "dall-e", "sora", "transcribe",
    "realtime", "audio", "image", "babbage", "davinci", "computer-use",
    "veo", "lyria", "robotics", "deep-research", "antigravity", "live",
)

_MODELS_CACHE: dict[str, dict] = {}  # provider_id -> {"models": [...], "at": ts}
_MODELS_TTL = 600  # seconds


def _chat_capable(model_id: str) -> bool:
    low = model_id.lower()
    return not any(h in low for h in _NON_CHAT_HINTS)


async def _fetch_live_models(provider_id: str, key: str) -> list[str]:
    """Call the provider's models endpoint with the stored key.

    The key is used in-memory only — never logged, stored, or returned.
    """
    if provider_id == "gemini":
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                headers={"x-goog-api-key": key},  # header, not URL: stays out of logs
                params={"pageSize": 100},
            )
            r.raise_for_status()
            out = []
            for m in r.json().get("models", []):
                if "generateContent" not in m.get("supportedGenerationMethods", []):
                    continue
                name = str(m.get("name", "")).split("/")[-1]
                if name and _chat_capable(name):
                    out.append(name)
            return sorted(set(out))
    # OpenAI-compatible /models (openai, groq)
    base = resolve_base_url(provider_id, None)
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.get(
            f"{base}/models",
            headers={"Authorization": "Bearer " + key},
        )
        r.raise_for_status()
        ids = [str(m.get("id", "")) for m in r.json().get("data", [])]
        return sorted({i for i in ids if i and _chat_capable(i)})


@app.get("/api/providers/{provider_id}/models")
async def provider_models(provider_id: str, refresh: bool = False):
    """Live model list for a provider.

    When an API key is stored for the provider, returns the models that key
    can actually call (10-min server-side cache; refresh=1 bypasses it).
    Otherwise falls back to the curated defaults. The key is never exposed.
    """
    if provider_id != "custom" and provider_id not in PROVIDERS:
        raise HTTPException(status_code=404,
                            detail=f"unknown provider: {provider_id}")
    curated = list(PROVIDERS.get(provider_id, {}).get("models", []))
    if provider_id in ("huggingface", "agnes"):
        # Media-only providers: no /models endpoint and no chat test — the
        # curated model list is the whole story.
        hints = {
            "huggingface": "Store a Hugging Face token, then run a campaign — the "
                           "Visual Designer renders through it.",
            "agnes": "Store an Agnes AI key, then run a campaign — the "
                     "Visual Designer renders images through it (video is "
                     "client-ready but not in the pipeline yet).",
        }
        return {
            "provider": provider_id,
            "models": curated,
            "live": False,
            "source": "curated",
            "hint": hints[provider_id],
        }
    key = None if provider_id == "custom" else find_key_for_provider(provider_id)
    if not key:
        return {
            "provider": provider_id,
            "models": curated,
            "live": False,
            "source": "curated",
            "hint": "Store an API key for this provider to list its live models.",
        }
    now = time.monotonic()
    cached = _MODELS_CACHE.get(provider_id)
    if cached and not refresh and now - cached["at"] < _MODELS_TTL:
        return {"provider": provider_id, "models": cached["models"],
                "live": True, "source": "live", "cached": True}
    try:
        models = await _fetch_live_models(provider_id, key)
    except Exception as exc:  # noqa: BLE001 — degraded to curated defaults
        log.warning("live models fetch failed provider=%s err=%s",
                    provider_id, type(exc).__name__)
        return {"provider": provider_id, "models": curated, "live": False,
                "source": "curated",
                "error": f"Provider unreachable ({type(exc).__name__}); showing defaults."}
    live = bool(models)
    if not live:
        models = curated
    _MODELS_CACHE[provider_id] = {"models": models, "at": now}
    return {"provider": provider_id, "models": models, "live": live,
            "source": "live" if live else "curated", "cached": False}


@app.post("/api/settings/test")
async def test_settings(req: SettingsTest):
    """Ping a provider with a tiny chat completion.

    Manual button only — not rate-limited beyond that. Returns
    {ok, latency_ms, model} or {ok:false, error}. The API key is never
    logged, stored, or returned.
    """
    if req.agent and req.agent not in AGENT_NAMES:
        raise HTTPException(status_code=400,
                            detail=f"unknown agent: {req.agent}")
    try:
        cfg = resolve_llm(req.agent or "", provider_override=req.provider,
                          key_id=req.key_id, api_key=req.api_key)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    provider = cfg["provider"]
    if provider in ("huggingface", "agnes"):
        api_key = (cfg.get("api_key") or "").strip()
        if not api_key:
            return {"ok": False, "error": f"No API key configured for {provider}."}
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                if provider == "huggingface":
                    r = await client.get(
                        "https://huggingface.co/api/whoami-v2",
                        headers={"Authorization": f"Bearer {api_key}"},
                    )
                    ok = r.status_code == 200
                    detail = r.json().get("name", "Hugging Face") if ok else f"HTTP {r.status_code}"
                else:
                    r = await client.get(
                        "https://apihub.agnes-ai.com/v1/models",
                        headers={"Authorization": f"Bearer {api_key}"},
                    )
                    ok = r.status_code < 400
                    detail = "Agnes AI" if ok else f"HTTP {r.status_code}"
            latency_ms = round((time.perf_counter() - t0) * 1000)
            if ok:
                return {"ok": True, "latency_ms": latency_ms, "model": detail}
            return {"ok": False, "error": f"{provider} rejected the key ({detail})"}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": f"{provider} check failed: {type(exc).__name__}"}
    model = req.model or cfg.get("model") or "gpt-4o"
    key = cfg.get("api_key") or ""
    if not key:
        return {"ok": False, "error": "No API key configured for this provider."}
    base = cfg["base_url"]
    t0 = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                f"{base}/chat/completions",
                headers={"Authorization": "Bearer " + key,
                         "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [{"role": "user",
                                  "content": "Reply with: ok"}],
                    "max_tokens": 512,
                },
            )
            r.raise_for_status()
            content = r.json()["choices"][0]["message"].get("content")
            if not isinstance(content, str) or not content.strip():
                return {"ok": False, "error": f"{model} returned no reply text."}
    except httpx.TimeoutException:
        return {"ok": False, "error": f"{model} did not respond to the test within the 20-second timeout."}
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        hint = {
            401: "Check the selected API key.",
            403: "Check whether the key has access to this model.",
            404: "Check the model ID and whether the provider still offers it for this key.",
            429: "The provider rate limit or quota was reached.",
        }.get(status, "The provider could not complete the test.")
        return {"ok": False, "error": f"{model} returned HTTP {status}. {hint}"}
    except httpx.RequestError:
        return {"ok": False, "error": "The backend could not reach the provider."}
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return {"ok": False, "error": f"{model} returned an unexpected response."}
    latency_ms = int((time.perf_counter() - t0) * 1000)
    log.info("settings test ok provider=%s model=%s latency_ms=%d",
             provider, model, latency_ms)
    return {"ok": True, "latency_ms": latency_ms, "model": model}


@app.get("/api/agents")
async def list_agents():
    return [
        {
            "name": name,
            "role": AGENT_ROLES.get(name, ""),
            "system_prompt": _system_prompt(name),
        }
        for name in AGENT_NAMES
    ]


# ---------------------------------------------------------------- chat
class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    run_id: str | None = None


_CHAT_ROUTER_PROMPT: str | None = None


def _chat_router_prompt() -> str:
    """System prompt for the critic-as-chat-router (cached after first read).

    Uses the versioned loader: prompts/chat_router.vN.md, highest N wins.
    """
    global _CHAT_ROUTER_PROMPT
    if _CHAT_ROUTER_PROMPT is None:
        try:
            from backend.agents.base import load_prompt
            _ver, _CHAT_ROUTER_PROMPT = load_prompt("chat_router")
        except (OSError, FileNotFoundError):
            raise HTTPException(status_code=500,
                                detail="chat router prompt missing")
    return _CHAT_ROUTER_PROMPT


def _chat_run_summary(snapshot: dict) -> str:
    """Compact run summary for the router: assets (id/type/status) +
    latest critiques (verdicts)."""
    brief = snapshot.get("brief") or {}
    lines = [
        f"Run {snapshot.get('run_id')} status={snapshot.get('status')}",
        f"Product: {brief.get('product_name', '')} — "
        f"{(brief.get('description') or '')[:200]}",
    ]
    assets = snapshot.get("assets") or []
    lines.append(f"Assets ({len(assets)}):")
    for a in assets[:24]:
        content = a.get("content") or {}
        preview = (content.get("text") or content.get("body")
                   or content.get("title") or "")
        preview = " ".join(str(preview).split())[:140]
        region = f" region={a['region']}" if a.get("region") else ""
        lines.append(f"- {a.get('id')} [{a.get('type')}] "
                     f"status={a.get('status')} v{a.get('version')}{region}: "
                     f"{preview}")
    critiques = snapshot.get("critiques") or []
    lines.append(f"Critiques ({len(critiques)}):")
    for c in critiques[:24]:
        fb = " ".join(str(c.get("feedback") or "").split())[:160]
        lines.append(f"- {c.get('asset_id')} v{c.get('version')}: "
                     f"{c.get('verdict')} (overall {c.get('overall')}) — {fb}")
    return "\n".join(lines)


# Demo-mode fallback: keyword routing when the critic LLM is offline.
# Bound on the router LLM call: chat must answer in seconds even when the
# provider stalls (hangs are caught and fall back to keyword routing).
_CHAT_ROUTER_TIMEOUT_S = 12
_CHAT_ROUTE_RULES: list[tuple[tuple[str, ...], str]] = [
    (("image", "visual", "hero", "banner", "picture", "photo", "creative",
       "illustrate"), "visual_designer"),
    (("render video", "produce video", "generate video", "film", "mp4",
       "footage"), "video_producer"),
    (("rewrite", "social", "instagram", "linkedin", "whatsapp", "caption",
       "copy", "post", "more message"), "social_copywriter"),
    (("video", "concept", "storyboard", "shot"), "video_director"),
    (("blog", "seo", "keyword", "article"), "seo_strategist"),
    (("brand", "voice", "persona", "taboo"), "brand_architect"),
    (("translate", "translation", "local", "hindi"), "localization_specialist"),
    (("market", "trend", "competitor"), "market_intel"),
    (("score", "critic", "review", "judge"), "critic"),
    (("package", "client"), "account_manager"),
]

_CHAT_FALLBACK_ANSWER = (
    "I can answer questions about the latest run (assets, critiques, scores) "
    "or route a change request to the right agent — try 'rewrite the Instagram "
    "caption', 'make a new video concept', or 'translate the WhatsApp copy for "
    "India'. (The critic is offline, so I'm routing by keyword.)"
)


def _rule_based_route(message: str) -> dict:
    low = message.lower()
    matched: list[str] = []
    for keywords, agent in _CHAT_ROUTE_RULES:
        if any(k in low for k in keywords) and agent not in matched:
            if agent == "social_copywriter" and "visual_designer" in matched and not any(
                w in low for w in ("rewrite", "caption", "copy", "post", "whatsapp", "message", "text")
            ):
                continue
            matched.append(agent)
    has_conj = any(sep in low for sep in (" and ", " then ", ","))
    if len(matched) > 1 and has_conj:
        steps = [{"agent": a, "instruction": message} for a in matched[:4]]
        return {
            "action": "route",
            "steps": steps,
            "agent": matched[0],
            "instruction": message,
            "reply": f"Running {len(steps)} agents ({', '.join(matched[:4])}) for: '{message[:100]}'…",
        }
    if matched:
        agent = matched[0]
        return {
            "action": "route",
            "agent": agent,
            "instruction": message,
            "reply": f"Routing to the {agent} to handle: '{message[:120]}'…",
        }
    return {"action": "answer", "reply": _CHAT_FALLBACK_ANSWER}


def _chat_graph_state(run_id: str, snapshot: dict) -> GraphState:
    """Rebuild the blackboard state for a directly-invoked agent node."""
    history = snapshot.get("asset_history") or snapshot.get("assets") or []
    return GraphState(
        run_id=run_id,
        brief=snapshot.get("brief") or {},
        market_snapshot=snapshot.get("market_snapshot"),
        brand_voice=snapshot.get("brand_voice"),
        assets=history if isinstance(history, list) else [],
        critiques=snapshot.get("critiques") or [],
        keyword_network=snapshot.get("keyword_network"),
        timing_grid=snapshot.get("timing_grid"),
        package=snapshot.get("package"),
    )


def _merge_chat_updates(snapshot: dict, updates: dict) -> dict:
    """Fold a routed agent's updates into the persisted snapshot.

    Assets dedupe by (id, version), last write wins; the "assets" view is
    recomputed as latest-per-id; critiques keep the latest version per asset.
    """
    snap = dict(snapshot)
    for key, val in (updates or {}).items():
        if key == "assets" and isinstance(val, list):
            history = [a for a in (snap.get("asset_history") or snap.get("assets") or [])
                       if isinstance(a, dict)]
            by_key = {(a.get("id"), a.get("version")): a for a in history}
            for a in val:
                if isinstance(a, dict):
                    previous = max(
                        (item.get("version", 0) for item in by_key.values()
                         if item.get("id") == a.get("id")),
                        default=0,
                    )
                    version = max(a.get("version", 1), previous + 1)
                    by_key[(a.get("id"), version)] = {**a, "version": version}
            history = list(by_key.values())
            snap["asset_history"] = history
            latest: dict = {}
            for a in history:
                k = a.get("id")
                if k not in latest or a.get("version", 0) > latest[k].get("version", 0):
                    latest[k] = a
            snap["assets"] = list(latest.values())
        elif key == "critiques" and isinstance(val, list):
            existing = [c for c in (snap.get("critiques") or [])
                        if isinstance(c, dict)]
            by_key = {(c.get("asset_id"), c.get("version")): c for c in existing}
            for c in val:
                if isinstance(c, dict):
                    by_key[(c.get("asset_id"), c.get("version"))] = c
            latest_c: dict = {}
            for c in by_key.values():
                k = c.get("asset_id")
                if k not in latest_c or c.get("version", 0) > latest_c[k].get("version", 0):
                    latest_c[k] = c
            snap["critiques"] = list(latest_c.values())
        else:
            snap[key] = val
    return snap


async def _prepare_chat_route(run_id: str, snapshot: dict, agent_name: str, instruction: str, target_asset_ids: set[str]):
    import importlib

    try:
        module = importlib.import_module(f"backend.agents.{agent_name}")
    except ImportError:
        raise HTTPException(status_code=500,
                            detail=f"agent module missing: {agent_name}")
    node = getattr(module, "node", None)
    if not callable(node):
        raise HTTPException(status_code=500,
                            detail=f"agent has no node: {agent_name}")

    mode = "live" if llm_mod.is_live(agent_name) else "demo"
    q: asyncio.Queue = asyncio.Queue()
    state = _chat_graph_state(run_id, snapshot)
    existing = [
        asset for asset in snapshot.get("assets") or []
        if asset.get("origin_agent") == agent_name
    ]
    targets = target_asset_ids.intersection(asset["id"] for asset in existing)
    state.brief = {
        **state.brief,
        "requested_edit": instruction,
        "target_asset_ids": sorted(targets),
        "existing_agent_assets": [asset for asset in existing if not targets or asset["id"] in targets],
    }
    low_inst = instruction.lower()
    if agent_name == "social_copywriter" and "whatsapp" in low_inst and any(
        w in low_inst for w in ("more", "add", "extra", "another", "additional", "generate")
    ):
        import re as _re
        m = _re.search(r"\b([1-9])\b", low_inst)
        state.brief["chat_whatsapp_count"] = int(m.group(1)) if m else 5
    if agent_name in ("visual_designer", "video_producer"):
        state.brief["chat_media"] = True
    if agent_name == "visual_designer":
        social_imgs = [
            aid for aid, kw in (
                ("instagram_post", "instagram"),
                ("linkedin_post", "linkedin"),
                ("blog_article", "blog"),
            ) if kw in low_inst
        ]
        if social_imgs:
            state.brief["chat_social_images"] = social_imgs
    config = {"configurable": {"event_queue": q, "run_id": run_id,
                               "mode": mode}}
    return node, state, config, q, mode, targets


def _finalize_chat_route(run_id: str, agent_name: str, instruction: str, reply: str,
                         mode: str, targets: set[str], updates: dict, events: list[dict]) -> dict:
    if any(event.get("type") == "node_failed" for event in events):
        raise HTTPException(status_code=502, detail="The campaign agent could not apply the request")
    if targets and "assets" in updates and agent_name not in ("visual_designer", "video_producer"):
        filtered = [
            asset for asset in updates["assets"]
            if asset["id"] in targets or asset.get("source_asset_id") in targets
        ]
        if filtered:
            updates["assets"] = filtered
        else:
            raise HTTPException(status_code=502, detail="The agent returned no update for the selected assets")
    try:
        store.update_snapshot(run_id, lambda current: _merge_chat_updates(current, updates or {}))
    except (OSError, LookupError, sqlite3.Error):
        log.exception("chat: failed to save routed snapshot")
        raise HTTPException(status_code=503, detail="Could not save the campaign update")
    for e in events:
        try:
            store.append_event(run_id, e)
        except Exception:  # noqa: BLE001 — persistence must not break chat
            log.warning("chat: failed to persist routed event", exc_info=True)

    if mode == "demo":
        reply = f"{agent_name.replace('_', ' ').capitalize()} generated a demo result. Custom edits require a live provider."
    elif not reply:
        reply = f"Routed to the {agent_name}: {instruction[:160]}"
    return {
        "reply": reply,
        "action_taken": "routed",
        "agent": agent_name,
        "instruction": instruction,
        "events": events,
    }


async def _chat_route_agent(run_id: str, snapshot: dict, agent_name: str,
                            instruction: str, reply: str,
                            target_asset_ids: set[str]) -> dict:
    """Invoke one agent's node directly against the run's state."""
    node, state, config, q, mode, targets = await _prepare_chat_route(
        run_id, snapshot, agent_name, instruction, target_asset_ids
    )
    updates = await node(state, config)

    events: list[dict] = []
    while not q.empty():
        try:
            events.append(q.get_nowait())
        except asyncio.QueueEmpty:
            break
    return _finalize_chat_route(run_id, agent_name, instruction, reply, mode, targets, updates or {}, events)


async def _decide_chat_action(body: ChatIn) -> tuple[str, dict, dict]:
    run_id = body.run_id
    if run_id:
        if store.get_run(run_id) is None:
            raise HTTPException(status_code=404, detail="unknown run_id")
    else:
        runs = store.list_runs()
        if not runs:
            raise HTTPException(
                status_code=404,
                detail="no campaign runs yet — create one first")
        run_id = runs[0]["run_id"]
    snapshot = store.get_snapshot(run_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="unknown run_id")
    summary = _chat_run_summary(snapshot)

    decision: dict
    if llm_mod.is_live("critic"):
        try:
            system = _chat_router_prompt()
            user = (f"USER MESSAGE:\n{body.message}\n\n"
                    f"LATEST RUN SUMMARY:\n{summary}")
            text, _info = await asyncio.wait_for(
                llm_mod.complete(system, user, node="critic"),
                timeout=_CHAT_ROUTER_TIMEOUT_S)
            decision = extract_json(text)
            if not isinstance(decision, dict) or decision.get("action") not in ("answer", "route"):
                raise ValueError("Invalid router response")
        except Exception:  # noqa: BLE001 — chat must survive a router failure
            log.warning("chat router LLM failed; using keyword fallback")
            decision = _rule_based_route(body.message)
    else:
        decision = _rule_based_route(body.message)
    return run_id, snapshot, decision


def _extract_chat_steps(decision: dict, fallback_message: str) -> list[dict]:
    raw_steps = decision.get("steps")
    steps: list[dict] = []
    if isinstance(raw_steps, list):
        for s in raw_steps:
            if isinstance(s, dict) and s.get("agent") in AGENT_NAMES:
                wanted = s.get("target_asset_ids")
                targets = {aid for aid in wanted if isinstance(aid, str)} if isinstance(wanted, list) else set()
                steps.append({
                    "agent": s["agent"],
                    "instruction": str(s.get("instruction") or fallback_message),
                    "targets": targets,
                })
    if not steps and decision.get("agent") in AGENT_NAMES:
        wanted = decision.get("target_asset_ids")
        targets = {aid for aid in wanted if isinstance(aid, str)} if isinstance(wanted, list) else set()
        steps.append({
            "agent": decision["agent"],
            "instruction": str(decision.get("instruction") or fallback_message),
            "targets": targets,
        })
    return steps


@app.get("/api/chat")
async def get_chat_history(run_id: str | None = None):
    """Return persisted chat messages for a campaign run."""
    if not run_id:
        runs = store.list_runs()
        if not runs:
            return {"run_id": None, "messages": []}
        run_id = runs[0]["run_id"]
    if store.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="unknown run_id")
    return {"run_id": run_id, "messages": store.get_chat_messages(run_id)}


@app.post("/api/chat")
async def chat(body: ChatIn):
    """Chat with the campaign. Supports single-agent and chained multi-agent routing."""
    run_id, snapshot, decision = await _decide_chat_action(body)
    store.append_chat_message(run_id, "user", body.message)
    steps = _extract_chat_steps(decision, body.message) if decision.get("action") == "route" else []
    if steps:
        if snapshot.get("status") in ("queued", "running"):
            raise HTTPException(status_code=409, detail="Wait for the campaign to finish before editing it")
        all_events: list[dict] = []
        last_result: dict = {}
        current_snap = snapshot
        for step in steps:
            last_result = await _chat_route_agent(
                run_id, current_snap, step["agent"], step["instruction"],
                str(decision.get("reply") or ""), step["targets"],
            )
            all_events.extend(last_result.get("events") or [])
            current_snap = store.get_snapshot(run_id) or current_snap
        agents_run = [s["agent"] for s in steps]
        reply_text = str(decision.get("reply") or last_result.get("reply") or "")
        if len(steps) > 1 and not decision.get("reply"):
            reply_text = f"Completed {len(steps)} agents: {', '.join(agents_run)}."
        resp = {
            "reply": reply_text,
            "action_taken": "routed",
            "agent": agents_run[-1],
            "agents": agents_run,
            "instruction": steps[-1]["instruction"],
            "events": all_events,
        }
        store.append_chat_message(run_id, "assistant", resp["reply"], {
            "routedTo": resp["agent"], "agents": agents_run, "events": all_events,
        })
        return resp
    reply_text = str(decision.get("reply") or _CHAT_FALLBACK_ANSWER)
    store.append_chat_message(run_id, "assistant", reply_text)
    return {"reply": reply_text, "action_taken": "answered"}


@app.post("/api/chat/stream")
async def chat_stream(body: ChatIn):
    """Streaming version of /api/chat (NDJSON) supporting single and multi-agent steps."""
    run_id, snapshot, decision = await _decide_chat_action(body)
    store.append_chat_message(run_id, "user", body.message)
    steps = _extract_chat_steps(decision, body.message) if decision.get("action") == "route" else []

    async def gen():
        if not steps:
            reply_text = str(decision.get("reply") or _CHAT_FALLBACK_ANSWER)
            store.append_chat_message(run_id, "assistant", reply_text)
            yield json.dumps({
                "type": "done",
                "result": {"reply": reply_text, "action_taken": "answered"},
            }) + "\n"
            return

        if snapshot.get("status") in ("queued", "running"):
            yield json.dumps({"type": "error", "detail": "Wait for the campaign to finish before editing it"}) + "\n"
            return

        all_events: list[dict] = []
        last_result: dict = {}
        current_snap = snapshot
        try:
            for step in steps:
                agent_name = step["agent"]
                instruction = step["instruction"]
                reply = str(decision.get("reply") or "")
                yield json.dumps({
                    "type": "routed",
                    "agent": agent_name,
                    "instruction": instruction,
                    "reply": reply,
                }) + "\n"

                node, state, config, q, mode, resolved_targets = await _prepare_chat_route(
                    run_id, current_snap, agent_name, instruction, step["targets"]
                )
                task = asyncio.create_task(node(state, config))
                step_events: list[dict] = []
                while not task.done() or not q.empty():
                    try:
                        evt = await asyncio.wait_for(q.get(), timeout=0.15)
                        step_events.append(evt)
                        all_events.append(evt)
                        yield json.dumps({"type": "event", "event": evt}, default=str) + "\n"
                    except asyncio.TimeoutError:
                        continue
                updates = await task
                last_result = _finalize_chat_route(
                    run_id, agent_name, instruction, reply, mode, resolved_targets, updates or {}, step_events
                )
                current_snap = store.get_snapshot(run_id) or current_snap

            agents_run = [s["agent"] for s in steps]
            final_reply = str(decision.get("reply") or last_result.get("reply") or "")
            if len(steps) > 1 and not decision.get("reply"):
                final_reply = f"Completed {len(steps)} agents: {', '.join(agents_run)}."
            result = {
                "reply": final_reply,
                "action_taken": "routed",
                "agent": agents_run[-1],
                "agents": agents_run,
                "instruction": steps[-1]["instruction"],
                "events": all_events,
            }
            store.append_chat_message(run_id, "assistant", final_reply, {
                "routedTo": result["agent"], "agents": agents_run, "events": all_events,
            })
            yield json.dumps({"type": "done", "result": result}, default=str) + "\n"
        except HTTPException as exc:
            yield json.dumps({"type": "error", "detail": exc.detail}) + "\n"
        except Exception as exc:  # noqa: BLE001
            yield json.dumps({"type": "error", "detail": str(exc) or "Agent execution failed"}) + "\n"

    return StreamingResponse(gen(), media_type="application/x-ndjson")


class RetryIn(BaseModel):
    nodes: list[str] | None = None


class AssetStatusIn(BaseModel):
    status: str = Field(pattern="^(approved|escalated|draft)$")


@app.post("/api/campaigns/{run_id}/retry-failed")
async def retry_failed_nodes(run_id: str, body: RetryIn | None = None):
    """Retry only failed nodes (or specified nodes) against the existing snapshot."""
    snapshot = store.get_snapshot(run_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="unknown run_id")
    if snapshot.get("status") in ("queued", "running"):
        raise HTTPException(status_code=409, detail="Wait for the campaign to finish first")
    if body and body.nodes:
        targets = [n for n in body.nodes if n in AGENT_NAMES]
    else:
        latest_state: dict[str, str] = {}
        for e in store.get_events(run_id):
            n = e.get("node")
            if n in AGENT_NAMES and e.get("type") in ("node_started", "node_completed", "node_failed"):
                latest_state[n] = e["type"]
        targets = [n for n, t in latest_state.items() if t == "node_failed"]
    if not targets:
        return {"run_id": run_id, "retried_nodes": [], "events": []}
    all_events: list[dict] = []
    for agent_name in targets:
        snap_now = store.get_snapshot(run_id) or snapshot
        res = await _chat_route_agent(run_id, snap_now, agent_name, f"Retry {agent_name}", "", set())
        all_events.extend(res.get("events") or [])
    return {"run_id": run_id, "retried_nodes": targets, "events": all_events}


@app.post("/api/campaigns/{run_id}/assets/{asset_id}/status")
async def update_asset_status(run_id: str, asset_id: str, body: AssetStatusIn):
    """Human-in-the-loop approval/escalation override for an asset."""
    snapshot = store.get_snapshot(run_id)
    if snapshot is None:
        raise HTTPException(status_code=404, detail="unknown run_id")
    found = False

    def _apply(current: dict) -> dict:
        nonlocal found
        snap = dict(current)
        updated_assets = []
        for a in snap.get("assets") or []:
            if a.get("id") == asset_id:
                found = True
                updated_assets.append({**a, "status": body.status})
            else:
                updated_assets.append(a)
        snap["assets"] = updated_assets
        return snap

    store.update_snapshot(run_id, _apply)
    if not found:
        raise HTTPException(status_code=404, detail="unknown asset_id")
    return {"run_id": run_id, "asset_id": asset_id, "status": body.status}

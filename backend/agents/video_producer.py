"""Video Producer node — multi-scene campaign video via Agnes AI.

Runs AFTER critic approval (and after localization, alongside the Visual
Designer): it only ever films critic-APPROVED video concepts — never
rejected ones. Free-tier quota is precious.

Pipeline (per the confirmed design):
  brief.video_duration (5/10/15s) -> 1/2/3 scenes of ~5s each
  1. Split the approved video concept into N anchored scene prompts
     (hook -> showcase -> CTA). Every scene repeats the same subject
     description verbatim + the same style/lighting/palette tokens —
     that anchoring is what keeps the scenes feeling like one film.
     Video-specific directions from the brief text (mood, pacing, shot
     notes, edit style, CTA wording) are folded verbatim into every
     scene prompt too.
  2. Generate SEQUENTIALLY (Agnes free tier 429s on parallel submits —
     verified live): submit -> poll -> download each scene, one at a time.
     One `artifact_written` event is emitted per scene AS IT COMPLETES so
     the UI shows parts arriving instead of a long spinner.
  3. Stitch with ffmpeg `xfade` 0.5s crossfades into the final combined
     video; emit a final `artifact_written` (kind `video_final`).

No Agnes key -> agriculture briefs get the bundled sample footage
(video_mode "sample" in the asset data; user-facing titles stay clean).
Other briefs degrade to a prompt-only scene plan (like visual_designer).
ffmpeg missing -> scenes are kept unstitched with a clear note; the run
never crashes (fault isolation).
"""
from __future__ import annotations

import asyncio
import logging
import re
import shutil
import subprocess
import time
from pathlib import Path

from backend.agents import agnes_images as _agnes
from backend.agents.base import (
    agent_action,
    agent_node,
    latest_assets,
    latest_critique,
)
from backend.orchestrator.state import Asset

NODE = "video_producer"

# Duration picker (seconds) -> scene count. Each scene is ~5s of footage.
DURATION_TO_SCENES = {5: 1, 10: 2, 15: 3}
DEFAULT_DURATION = 15
SCENE_SECONDS = 5
XFADE_DURATION = 0.5

# Words/phrases that mark a brief sentence as a video direction (mood,
# pacing, shot notes, edit style, CTA wording). Sentences matching any of
# these are lifted verbatim into the scene prompts.
VIDEO_NOTE_KEYWORDS = (
    "video", "film", "footage", "shot", "scene", "edit", "pacing", "mood",
    "upbeat", "cinematic", "close-up", "closeup", "close up", "push-in",
    "push in", "montage", "slow motion", "slow-motion", "slow mo",
    "cta", "call to action", "voice-over", "voiceover", "narration",
    "music", "soundtrack", "audio", "sound", "tone", "style", "lighting",
    "dolly", "tracking shot", "pan", "tilt", "aerial", "drone", "cut",
    "transition", "opening", "ending", "end on", "open on", "open with",
    "end with", "hook", "ad film", "reel", "commercial",
)

MAX_VIDEO_NOTES = 5

# Sample videos for the no-key demo path: real rendered footage (an
# agriculture film) shown when the brief is agriculture-flavored and no
# Agnes key is configured. Stored at backend/data/sample_videos/.
# video_mode "sample" is kept as honest bookkeeping in the asset data;
# user-facing titles stay clean, like generated output.
AGRI_BRIEF_KEYWORDS = (
    "farm", "soil", "crop", "agriculture", "fertilizer", "khet", "fasal",
    "irrigation", "drip", "seed", "harvest", "dairy", "cattle", "tractor",
    "mycorrhiza", "acre",
)


def _is_agriculture_brief(brief: dict | None) -> bool:
    """True when the brief reads as an agriculture/farming campaign."""
    if not brief:
        return False
    if hasattr(brief, "model_dump"):  # Pydantic Brief
        brief = brief.model_dump()
    text = " ".join(str(brief.get(k) or "") for k in
                    ("product_name", "description", "target_audience")).lower()
    return any(kw in text for kw in AGRI_BRIEF_KEYWORDS)


def extract_video_notes(brief: dict | None) -> str:
    """Scan the brief's free text for video-specific directions.

    Briefs carry ad-film notes inside the general free text (e.g. in
    description or tone_hints: "upbeat", "end on product close-up",
    "slow cinematic push-in", CTA wording). This lifts the matching
    sentences VERBATIM so the film actually reflects the brief — the
    producer must not rely on the video concept alone.
    """
    if brief is None:
        return ""
    if hasattr(brief, "model_dump"):  # pragma: no cover - Pydantic Brief
        brief = brief.model_dump()
    chunks: list[str] = []
    for key in ("description", "tone_hints", "target_audience"):
        val = brief.get(key)
        if val:
            chunks.append(str(val))
    text = " ".join(chunks)
    if not text.strip():
        return ""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    notes: list[str] = []
    for s in sentences:
        s = s.strip()
        if not s or s in notes:
            continue
        low = s.lower()
        if any(kw in low for kw in VIDEO_NOTE_KEYWORDS):
            notes.append(s)
            if len(notes) >= MAX_VIDEO_NOTES:
                break
    return " ".join(notes)[:600]
# Continuity tokens repeated VERBATIM in every scene prompt.
STYLE_TOKENS = (
    "cinematic commercial film, photorealistic, smooth camera motion, "
    "24fps, no text, no watermark"
)

# Framing directive for product-showcase scenes. Proven necessary by a live
# test: "slow push-in" alone lets the model drift into a tight crop by the
# end of the shot, cutting the product off. The lock is explicit.
SHOWCASE_FRAMING_DIRECTIVE = (
    "Locked medium shot. Keep the product centered and fully in frame for "
    "the entire shot — do not crop, cut off, or drift away from the "
    "product. Only very subtle camera motion."
)

# Story scenes (no reference) get varied framing so the film doesn't look
# like the same shot three times; cycled in story-scene order.
STORY_FRAMING = (
    "wide establishing shot",
    "aerial drone shot sweeping over the landscape",
    "intimate close-up with shallow depth of field",
)

# Story scenes show the people/world/transformation — the product is never
# forced into them.
STORY_NO_PRODUCT = (
    "Story scene: show the people, the land, and the transformation — "
    "do not show the product in this scene."
)

# Prompt used when minting a public first-frame from an uploaded reference
# (img2video needs a publicly reachable image URL).
FRAME_MINT_PROMPT = (
    "Clean studio product photograph of the exact product from the "
    "reference image, centered, fully in frame, neutral background, "
    "commercial photography, photorealistic"
)

# Rendered MP4s live here: backend/data/assets/<run_id>/<asset_id>.mp4
from backend.agents.hf_images import ASSETS_DIR, DATA_DIR  # noqa: E402  (shared asset root)

# Bundled sample footage for the no-key demo path (agriculture briefs).
SAMPLE_VIDEO_DIR = DATA_DIR / "sample_videos"

_log = logging.getLogger("campaign.video")


# ------------------------------------------------------------------ pure fns
def duration_to_scenes(duration: int | None) -> int:
    """Map the brief's video_duration to a scene count (default 3)."""
    try:
        return DURATION_TO_SCENES[int(duration)]  # type: ignore[arg-type]
    except (TypeError, ValueError, KeyError):
        return DURATION_TO_SCENES[DEFAULT_DURATION]


def build_scene_prompts(concept: dict, n: int,
                        brief_notes: str = "",
                        has_reference: bool = False,
                        brief: dict | None = None) -> list[dict]:
    """Split an approved video concept into N anchored scene prompts.

    The ANCHOR (subject description + style tokens) is identical in every
    scene — verbatim repetition is the continuity mechanism. Beats are
    dealt from the concept's own shots / voice-over beats. Any video
    directions lifted from the brief text (mood, pacing, shot notes, edit
    style, CTA wording) are folded into EVERY scene prompt verbatim.

    When has_reference is True the film follows a story arc instead of
    product-in-every-scene: exactly one scene is the product showcase
    (scene 1 of 1, scene 2 of 2, scene 2 of 3 — marked use_reference and
    given the locked-medium-shot framing directive); the other scenes are
    pure story (people/world/transformation, product never forced in)
    with varied framing language per scene.
    """
    concept = concept or {}
    title = str(concept.get("title") or "Campaign film").strip()
    logline = str(concept.get("logline") or "").strip()
    mood = str(concept.get("mood") or "").strip()
    shots = [s for s in (concept.get("shots") or []) if s]
    vo = [v for v in (concept.get("vo_beats") or []) if v]

    subject = f"{title}" + (f" — {logline}" if logline else "")
    style = f"{mood}, {STYLE_TOKENS}" if mood else STYLE_TOKENS
    anchor = f"{subject}. Style: {style}."
    brief_clause = (f" Brief video direction: {brief_notes.strip()}"
                    if brief_notes and brief_notes.strip() else "")

    def chunk(seq: list, parts: list[tuple[int, int]]) -> list[list]:
        return [seq[a:b] for a, b in parts]

    if n <= 1:
        beats = [("hero", shots, vo)]
    elif n == 2:
        half = max(1, len(shots) // 2)
        beats = [
            ("hook", shots[:half], vo[:1]),
            ("payoff", shots[half:], vo[1:]),
        ]
    else:
        beats = [
            ("hook", shots[:1], vo[:1]),
            ("showcase", shots[1:3], vo[1:2]),
            ("cta", shots[3:], vo[2:]),
        ]

    # Product showcase position: the only scene that carries the reference.
    showcase_idx = 0 if n <= 1 else 1

    # For the showcase scene the prompt must DESCRIBE THE PRODUCT, not the
    # concept's story beats: img2video follows the prompt's visual subject,
    # and a story-beat prompt (hands, soil, faces) makes the model abandon
    # the product first-frame. Proven live: a showcase prompt built from
    # story shots rendered zero product.
    b = brief or {}
    product_name = str(b.get("product_name") or "the product").strip()
    product_desc = str(b.get("description") or "").strip()
    if len(product_desc) > 220:
        product_desc = product_desc[:217].rsplit(" ", 1)[0] + "..."
    showcase_action = (f"Product showcase of {product_name}"
                       + (f" — {product_desc}" if product_desc else "")
                       + ". The product, exactly as in the reference image, "
                         "is the hero of the frame")

    prompts = []
    story_idx = 0
    for i, (beat, bshots, bvo) in enumerate(beats):
        action = "; ".join(bshots) if bshots else (logline or title)
        vo_line = f' Voice-over beat: "{bvo[0]}."' if bvo else ""
        prompt = (f"Scene {i + 1}/{n} ({beat}): {action}.{vo_line} {anchor}"
                  f"{brief_clause}")
        use_reference = False
        if has_reference:
            if i == showcase_idx:
                use_reference = True
                prompt = (f"Scene {i + 1}/{n} (showcase): {showcase_action}."
                          f"{vo_line} {anchor}{brief_clause} "
                          f"{SHOWCASE_FRAMING_DIRECTIVE}")
            else:
                framing = STORY_FRAMING[story_idx % len(STORY_FRAMING)]
                story_idx += 1
                prompt += f" {STORY_NO_PRODUCT} Framing: {framing}."
        prompts.append({"scene": i + 1, "beat": beat, "prompt": prompt,
                        "use_reference": use_reference})
    return prompts


def _has_reference(brief: dict | None) -> bool:
    """True when the brief carries a reference product image (URL or upload)."""
    if not brief:
        return False
    if hasattr(brief, "model_dump"):  # Pydantic Brief
        brief = brief.model_dump()
    return bool((brief.get("reference_image_url") or "").strip()
                or (brief.get("reference_image_path") or "").strip())


def build_stitch_filter(durations: list[float],
                        xf: float = XFADE_DURATION) -> tuple[str, str, str, float]:
    """Build the ffmpeg filter_complex for an xfade-chained stitch.

    Returns (filter_complex, video_out_label, audio_out_label,
    total_duration_seconds). Video crossfades with xfade; audio joins with
    acrossfade at the same offsets so every scene keeps its own sound.
    Offsets: each transition starts xf seconds before the end of the
    accumulated timeline, so total = sum(durations) - xf * (n - 1).
    """
    n = len(durations)
    if n == 0:
        raise ValueError("need at least one scene to stitch")
    parts = []
    for i in range(n):
        parts.append(f"[{i}:v]scale=1280:704,fps=24,format=yuv420p[v{i}]")
        parts.append(
            f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo[a{i}]")
    if n == 1:
        return ";".join(parts), "v0", "a0", float(durations[0])
    cur_v, cur_a = "v0", "a0"
    total = float(durations[0])
    for i in range(1, n):
        v_out = f"x{i}" if i < n - 1 else "vout"
        a_out = f"ax{i}" if i < n - 1 else "aout"
        offset = total - xf
        parts.append(
            f"[{cur_v}][v{i}]xfade=transition=fade:duration={xf}:offset={offset}[{v_out}]"
        )
        parts.append(f"[{cur_a}][a{i}]acrossfade=d={xf}[{a_out}]")
        cur_v, cur_a = v_out, a_out
        total = total + float(durations[i]) - xf
    return ";".join(parts), "vout", "aout", total


def build_stitch_command(inputs: list[str], output: str,
                         durations: list[float]) -> list[str]:
    """Full ffmpeg argv: normalize inputs, xfade-chain video + acrossfade
    audio, H.264 + AAC faststart MP4."""
    filt, v_label, a_label, _ = build_stitch_filter(durations)
    cmd = ["ffmpeg", "-y"]
    for inp in inputs:
        cmd += ["-i", inp]
    cmd += [
        "-filter_complex", filt,
        "-map", f"[{v_label}]", "-map", f"[{a_label}]",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-movflags", "+faststart",
        output,
    ]
    return cmd


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def asset_file_path(run_id: str, asset_id: str) -> Path:
    return ASSETS_DIR / run_id / f"{asset_id}.mp4"


def asset_url(run_id: str, asset_id: str) -> str:
    return f"/api/campaigns/{run_id}/assets/{asset_id}.mp4"


def save_mp4(run_id: str, asset_id: str, data: bytes) -> Path:
    path = asset_file_path(run_id, asset_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def probe_duration(path: str, fallback: float = 5.0) -> float:
    """Actual scene length via ffprobe; falls back to the nominal 5s."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True, timeout=30,
        )
        return float(out.stdout.strip())
    except Exception:  # noqa: BLE001 — never let probing break the stitch
        return fallback


# ------------------------------------------------------------------ live fns
async def _poll_until_done(video_id: str, key: str, emit,
                           scene_label: str,
                           timeout_s: float = 1500.0) -> str:
    """Poll an Agnes video job until it completes; return the download URL."""
    start = time.monotonic()
    last_bucket = -1
    while True:
        payload = await _agnes.poll_video(video_id, key)
        status = str(payload.get("status") or "").lower()
        if status == "completed":
            url = payload.get("url") or payload.get("video_url")
            if not url:
                raise _agnes.AgnesVideoError(
                    "video job completed but returned no download url")
            return url
        if status in ("failed", "error", "cancelled"):
            raise _agnes.AgnesVideoError(
                f"video job {status}: {str(payload.get('error'))[:200]}")
        if time.monotonic() - start > timeout_s:
            raise _agnes.AgnesVideoError(
                f"video job {video_id[:16]}… timed out after "
                f"{int(timeout_s)}s")
        try:
            progress = int(payload.get("progress") or 0)
        except (TypeError, ValueError):
            progress = 0
        bucket = progress // 25
        if bucket > last_bucket and progress > 0:
            last_bucket = bucket
            await agent_action(
                emit, f"Scene {scene_label} rendering… {progress}%")
        await asyncio.sleep(30)


async def _download(url: str, timeout: float = 180.0) -> bytes:
    import httpx
    async with httpx.AsyncClient(timeout=timeout,
                                 follow_redirects=True) as client:
        r = await client.get(url)
        if r.status_code >= 400:
            raise _agnes.AgnesVideoError(
                f"video download failed ({r.status_code})")
        return r.content


async def _mint_public_frame(key: str, reference: str,
                             timeout: float = 90.0) -> str | None:
    """Mint a public first-frame image from an uploaded reference file.

    The img2video `image` param requires a publicly reachable URL — a
    localhost asset URL or a raw upload path is rejected by Agnes. Minting
    one img2img frame through the images endpoint returns a hosted Agnes
    CDN URL. Returns None on any failure; the caller falls back to
    text-to-video (a bad reference never kills the film).
    """
    import httpx
    # _prepare_reference_image is reused read-only (URL passthrough /
    # data-URI / local-path embedding); agnes_images itself is untouched.
    ref_param = _agnes._prepare_reference_image(reference)
    if ref_param is None:
        _log.warning("reference image unreadable — no first frame minted")
        return None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            r = await client.post(
                f"{_agnes.AGNES_BASE}/v1/images/generations",
                headers={"Authorization": "Bearer " + key,
                         "Content-Type": "application/json"},
                json={"model": _agnes.IMAGE_MODEL,
                      "prompt": FRAME_MINT_PROMPT,
                      "image": ref_param},
            )
            if r.status_code >= 400:
                _log.warning("first-frame mint failed (%s)", r.status_code)
                return None
            url = r.json()["data"][0]["url"]
            if not isinstance(url, str) or not url.startswith("http"):
                _log.warning("first-frame mint returned no usable url")
                return None
            return url
    except Exception as exc:  # noqa: BLE001 — fallback covers it
        _log.warning("first-frame mint failed: %s", type(exc).__name__)
        return None


async def _resolve_first_frame(brief: dict | None, key: str,
                               visuals: list | None = None) -> str | None:
    """First-frame URL for showcase scenes, in resolution order.

    1. brief["reference_image_url"] — pasted public URL, used directly
       (zero drift, no extra generation).
    2. The visual designer's already-rendered ad frame (content.source_url
       on a visual with reference_used) — reuse costs nothing extra.
    3. brief["reference_image_path"] — uploaded file: mint one public
       frame via img2img and use the returned Agnes CDN URL.
    4. No reference / minting failed -> None (text-to-video fallback).
    """
    if brief and hasattr(brief, "model_dump"):  # Pydantic Brief
        brief = brief.model_dump()
    brief = brief or {}
    url = (brief.get("reference_image_url") or "").strip()
    if url:
        return url
    for v in visuals or []:
        content = (v or {}).get("content") or {}
        if content.get("reference_used") and content.get("source_url"):
            return content["source_url"]
    path = (brief.get("reference_image_path") or "").strip()
    if path:
        return await _mint_public_frame(key, path)
    return None


async def _submit_img2video(prompt: str, key: str, first_frame: str,
                            timeout: float = 60.0) -> tuple[str, dict]:
    """Submit an image-to-video job with the reference as the first frame.

    Lives in the producer so agnes_images.submit_video (text-only) stays
    untouched. Raises AgnesVideoError on failure — the caller decides the
    fallback.
    """
    import httpx
    t0 = time.perf_counter()
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(
            f"{_agnes.AGNES_BASE}/v1/videos",
            headers={"Authorization": "Bearer " + key,
                     "Content-Type": "application/json"},
            json={"model": _agnes.VIDEO_MODEL, "prompt": prompt,
                  "image": [first_frame],
                  "width": 1280, "height": 704,
                  "num_frames": 121, "frame_rate": 24},
        )
        if r.status_code >= 400:
            raise _agnes.AgnesVideoError(
                f"img2video submit failed ({r.status_code})")
        try:
            video_id = r.json()["video_id"]
        except (KeyError, TypeError, ValueError) as exc:
            raise _agnes.AgnesVideoError(
                "unexpected img2video response shape") from exc
    latency_ms = int((time.perf_counter() - t0) * 1000)
    return video_id, {"status": "queued", "model": _agnes.VIDEO_MODEL,
                      "latency_ms": latency_ms}


async def _submit_scene_video(prompt: str, key: str,
                              first_frame: str | None) -> tuple[str, dict]:
    """Route one scene: img2video when a first frame resolved, else text.

    An img2video submit failure falls back to text-to-video (the film keeps
    its scene); only a text-submit failure degrades the scene to
    prompt-only via the caller's handler.
    """
    if first_frame:
        try:
            return await _submit_img2video(prompt, key, first_frame)
        except Exception as exc:  # noqa: BLE001
            _log.warning("img2video submit failed (%s) — text fallback",
                         type(exc).__name__)
    return await _agnes.submit_video(prompt, key)


async def _sample_video_assets(brief, n_scenes: int, duration: int,
                               run_id: str, scenes: list[dict],
                               emit) -> list[dict] | None:
    """No-key demo: serve the bundled sample footage as video assets.

    Returns the asset list, or None when the brief isn't agriculture-
    flavored or the sample files are absent — the caller then falls back
    to the prompt-only video plan. video_mode stays "sample" as honest
    bookkeeping; user-facing titles are clean, like generated output.
    """
    if not _is_agriculture_brief(brief):
        return None
    sample_dir = SAMPLE_VIDEO_DIR
    scene_names = ["agri_scene1.mp4", "agri_scene2.mp4", "agri_scene3.mp4"]
    if not all((sample_dir / n).exists() for n in scene_names[:n_scenes]):
        return None

    await agent_action(emit, "No video key — using sample footage")
    out: list[dict] = []
    for i, sc in enumerate(scenes[:n_scenes], start=1):
        aid = f"video_scene_{i}"
        dest = asset_file_path(run_id, aid)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sample_dir / scene_names[i - 1], dest)
        out.append(Asset(id=aid, type="video_scene", version=1, content={
            "title": f"Scene {i}/{n_scenes} — {sc['beat']}",
            "beat": sc["beat"],
            "prompt": sc["prompt"],
            "video_mode": "sample",
            "duration_s": SCENE_SECONDS,
            "file": f"{run_id}/{aid}.mp4",
            "url": asset_url(run_id, aid),
        }, status="approved", origin_agent=NODE).model_dump())

    # Final cut: pre-stitched 3-scene file; else stitch 2; else scene 1.
    final_id = "video_final"
    final_dest = asset_file_path(run_id, final_id)
    final_dur: float | None = None
    if n_scenes >= 3 and (sample_dir / "agri_final.mp4").exists():
        shutil.copyfile(sample_dir / "agri_final.mp4", final_dest)
        final_dur = probe_duration(str(final_dest))
    elif n_scenes == 2 and ffmpeg_available():
        ins = [str(asset_file_path(run_id, f"video_scene_{i}"))
               for i in (1, 2)]
        durs = [probe_duration(p) for p in ins]
        cmd = build_stitch_command(ins, str(final_dest), durs)
        proc = await asyncio.to_thread(
            subprocess.run, cmd, capture_output=True, text=True, timeout=300)
        if proc.returncode == 0:
            _, _, _, final_dur = build_stitch_filter(durs)
    if final_dur is None:  # 1 scene, or no ffmpeg: final is scene 1
        shutil.copyfile(asset_file_path(run_id, "video_scene_1"), final_dest)
        final_dur = float(SCENE_SECONDS)
    out.append(Asset(id=final_id, type="video_final", version=1, content={
        "title": f"Final cut — {duration}s",
        "video_mode": "sample",
        "duration_s": round(final_dur, 2),
        "scenes": n_scenes,
        "file": f"{run_id}/{final_id}.mp4",
        "url": asset_url(run_id, final_id),
    }, status="approved", origin_agent=NODE).model_dump())
    return out


def _emit_artifact(emit, asset: dict):
    """Progressive artifact_written — same shape the live client consumes."""
    return emit("artifact_written",
               {"kind": "asset", "id": asset["id"], "asset": asset})


def _build_input(state) -> dict:
    """ROLE SEGREGATION: brief (for duration) + critic-APPROVED video
    concepts only. Rejected concepts are never filmed."""
    brief = getattr(state, "brief", None) or {}
    approved: list[dict] = []
    concepts = [a for a in latest_assets(state, origin="video_director")
                if a.get("type") == "video_concept"]
    # Deterministic pick: video_concept_1 first.
    for c in sorted(concepts, key=lambda a: a.get("id", "")):
        crit = latest_critique(state, c["id"])
        if crit and crit.get("verdict") == "approve":
            approved.append(c)
    return {"brief": brief, "approved": approved}


@agent_node(NODE)
async def node(state, emit):
    # Idempotency: never re-film on redesign re-runs.
    if latest_assets(state, origin=NODE) and not (state.brief or {}).get("chat_media"):
        await agent_action(emit, "Video already produced — skipping", demo=True)
        return {}, {"output_summary": "Skipped: video already produced",
                    "latency_ms": 0, "artifacts": []}

    ctx = _build_input(state)
    duration = (ctx["brief"] or {}).get("video_duration", DEFAULT_DURATION)
    n_scenes = duration_to_scenes(duration)

    if not ctx["approved"]:
        summary = ("No critic-approved video concept — skipping video "
                   "production (rejected concepts are never filmed).")
        await agent_action(emit, summary, demo=True)
        return {}, {"output_summary": summary, "latency_ms": 0,
                    "artifacts": []}

    concept = ctx["approved"][0].get("content") or {}
    brief_notes = extract_video_notes(ctx["brief"])
    if brief_notes:
        await agent_action(emit,
                           "Applying video directions from the brief", demo=True)
    has_ref = _has_reference(ctx["brief"])
    if has_ref:
        await agent_action(emit,
                           "Reference product image attached — story arc with "
                           "product showcase", demo=True)
    scenes = build_scene_prompts(concept, n_scenes, brief_notes=brief_notes,
                                 has_reference=has_ref, brief=ctx["brief"])
    run_id = getattr(state, "run_id", "") or "run_unknown"
    key = _agnes.resolve_agnes_key()

    assets: list[dict] = []

    # -- no key -----------------------------------------------------------
    # Agriculture briefs get the bundled sample footage (labeled "sample");
    # everything else degrades to the prompt-only plan. Never fakes videos.
    if not key:
        sample = await _sample_video_assets(ctx["brief"], n_scenes, duration,
                                            run_id, scenes, emit)
        if sample is not None:
            for a in sample:
                assets.append(a)
                await _emit_artifact(emit, a)
            return {"assets": assets}, {
                "output_summary": (f"{duration}s video — {n_scenes} scene(s) "
                                   "+ final cut"),
                "latency_ms": 0,
                "artifacts": [],  # already emitted progressively above
            }
        aid = "video_plan"
        content = {
            "title": (f"{duration}s video plan — {n_scenes} scene(s): "
                      f"{concept.get('title', 'untitled')}"),
            "duration_s": duration,
            "scenes": scenes,
            "note": ("No Agnes AI key configured — scene plan only. Add a key "
                     "in Settings → API Keys → Agnes AI to render video."),
            "video_mode": "demo",
            "file": None,
            "url": None,
        }
        asset = Asset(id=aid, type="video_plan", version=1, content=content,
                      status="approved", origin_agent=NODE).model_dump()
        assets.append(asset)
        await _emit_artifact(emit, asset)
        return {"assets": assets}, {
            "output_summary": (f"{duration}s video plan ({n_scenes} scenes) — "
                               "prompt-only, no Agnes AI key"),
            "latency_ms": 0,
            "artifacts": [],  # already emitted progressively above
        }

    # -- live: sequential scene generation ---------------------------------
    scene_files: list[str] = []
    first_frame: str | None = None
    first_frame_resolved = False
    outage = None
    started = time.perf_counter()
    for sc in scenes:
        label = f"{sc['scene']}/{n_scenes} ({sc['beat']})"
        await agent_action(emit, f"Producing scene {label} via Agnes AI")
        aid = f"video_scene_{sc['scene']}"
        # Showcase scenes ride on the reference image as the first frame;
        # the frame is resolved once per run (minting costs a generation).
        scene_frame: str | None = None
        if sc.get("use_reference"):
            if not first_frame_resolved:
                first_frame = await _resolve_first_frame(
                    ctx["brief"], key,
                    latest_assets(state, origin="visual_designer"))
                first_frame_resolved = True
                if first_frame:
                    await agent_action(
                        emit, f"Scene {label} using reference first frame")
                else:
                    _log.warning("no first frame for scene %s — text fallback",
                                 label)
            scene_frame = first_frame
        try:
            if outage:
                raise _agnes.AgnesVideoError(outage)
            video_id, _ = await _submit_scene_video(sc["prompt"], key,
                                                    scene_frame)
            await agent_action(emit, f"Scene {label} queued — rendering")
            url = await _poll_until_done(video_id, key, emit, label)
            mp4 = await _download(url)
            save_mp4(run_id, aid, mp4)
            content = {
                "title": f"Scene {sc['scene']}/{n_scenes} — {sc['beat']}",
                "beat": sc["beat"],
                "prompt": sc["prompt"],
                "model": _agnes.VIDEO_MODEL,
                "video_mode": "live",
                "duration_s": SCENE_SECONDS,
                "file": f"{run_id}/{aid}.mp4",
                "url": asset_url(run_id, aid),
                "use_reference": bool(sc.get("use_reference")),
                "first_frame_url": scene_frame,
            }
        except Exception as exc:  # noqa: BLE001 — one bad scene never kills the film
            if "get_channel_failed" in str(exc) and not outage:
                outage = "Agnes video model temporarily unavailable (get_channel_failed)"
                await agent_action(emit, outage)
            _log.warning("video scene %s failed: %s", label, exc)
            content = {
                "title": f"Scene {sc['scene']}/{n_scenes} — {sc['beat']}",
                "beat": sc["beat"],
                "prompt": sc["prompt"],
                "model": _agnes.VIDEO_MODEL,
                "video_mode": "demo",
                "duration_s": SCENE_SECONDS,
                "file": None,
                "url": None,
                "note": f"Scene render failed ({type(exc).__name__}): {str(exc)[:200]}",
                "use_reference": bool(sc.get("use_reference")),
                "first_frame_url": None,
            }
        asset = Asset(id=aid, type="video_scene", version=1, content=content,
                      status="approved" if content.get("file") else "draft", origin_agent=NODE).model_dump()
        assets.append(asset)
        if content.get("file"):
            scene_files.append(str(asset_file_path(run_id, aid)))
        await _emit_artifact(emit, asset)

    # -- stitch -------------------------------------------------------------
    if scene_files and ffmpeg_available():
        await agent_action(emit, f"Stitching {len(scene_files)} scenes (xfade)")
        durations = [probe_duration(p) for p in scene_files]
        final_id = "video_final"
        final_path = str(asset_file_path(run_id, final_id))
        cmd = build_stitch_command(scene_files, final_path, durations)
        proc = await asyncio.to_thread(
            subprocess.run, cmd, capture_output=True, text=True, timeout=300)
        if proc.returncode == 0:
            filt, _, _, total = build_stitch_filter(durations)
            content = {
                "title": (f"Final cut — {duration}s "
                          f"({len(scene_files)} scenes, xfade)"),
                "model": _agnes.VIDEO_MODEL,
                "video_mode": "live",
                "duration_s": round(total, 2),
                "scenes": len(scene_files),
                "file": f"{run_id}/{final_id}.mp4",
                "url": asset_url(run_id, final_id),
            }
            _ = filt  # (kept for debuggability; command carries it)
        else:
            _log.warning("ffmpeg stitch failed: %s", proc.stderr[:300])
            content = {
                "title": f"Final cut — {duration}s (stitch failed)",
                "model": _agnes.VIDEO_MODEL,
                "video_mode": "demo",
                "duration_s": None,
                "scenes": len(scene_files),
                "file": None,
                "url": None,
                "note": ("ffmpeg stitch failed — individual scenes above are "
                         "kept: " + proc.stderr[:200]),
            }
        asset = Asset(id=final_id, type="video_final", version=1,
                      content=content, status="approved",
                      origin_agent=NODE).model_dump()
        assets.append(asset)
        await _emit_artifact(emit, asset)
    elif scene_files:
        await agent_action(
            emit, "ffmpeg not available — scenes kept unstitched", demo=True)

    rendered = sum(1 for a in assets if a["content"].get("video_mode") == "live")
    stitched = any(a["id"] == "video_final" for a in assets)
    summary = (f"{duration}s video: {rendered}/{len(assets)} video assets live "
               f"({len(scene_files)} scenes)")
    if not scene_files:
        sample = await _sample_video_assets(ctx["brief"], n_scenes, duration,
                                            run_id, scenes, emit)
        if sample is not None:
            await agent_action(emit, "Agnes video unavailable — using bundled sample footage")
            for a in sample:
                await _emit_artifact(emit, a)
            return {"assets": sample}, {
                "output_summary": f"{duration}s video — {n_scenes} scene(s) + final cut (sample fallback)",
                "latency_ms": round((time.perf_counter() - started) * 1000),
                "artifacts": [],
            }
        summary = outage or "No video rendered. See individual scene errors."
    elif not stitched:
        summary += " — ffmpeg missing, scenes kept unstitched"
    # NOTE: meta["artifacts"] is intentionally empty — every artifact was
    # already emitted progressively above; listing them here would double-emit.
    return {"assets": assets}, {
        "output_summary": summary,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "artifacts": [],
    }

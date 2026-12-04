"""Visual Designer node — renders campaign creatives via Agnes AI or Hugging Face.

Two phases, one node (runs AFTER critic approval, illustrating only approved
assets):
  1. An LLM writes 3 detailed image prompts (hero / blog header / banner)
     grounded in the brand voice — via the standard chat path.
  2. Each prompt is rendered through the selected image backend, max 3
     images per run. PNGs are saved under backend/data/assets/<run_id>/.

Backend precedence: Agnes AI wins when its key is configured (vault key
tagged "agnes" or the agent's provider set to "agnes"); otherwise Hugging
Face FLUX.1-schnell; otherwise prompt-only demo degradation.

Degradation (never kills the run):
  - No image key configured -> prompt-only artifacts, image_mode "demo", with
    a note pointing at Settings → API Keys.
  - 401/403 or exhausted retries -> that visual degrades to prompt-only with
    the actionable error as its note; the other visuals still render.
"""
from __future__ import annotations

import json
from uuid import uuid4

import httpx

from backend.agents import agnes_images as _agnes
from backend.agents import demo_scaffold as _scaffold
from backend.agents import hf_images as _hf
from backend.agents import llm as _llm
from backend.agents.base import (
    agent_action,
    agent_node,
    extract_json,
    latest_assets,
    load_prompt,
    render,
)
from backend.orchestrator.state import Asset

NODE = "visual_designer"
MAX_IMAGES = 3  # rate-limit respect: never render more than 3 per run

SPECS = [
    ("visual_hero", "Instagram hero creative"),
    ("visual_blog", "Blog header image"),
    ("visual_banner", "LinkedIn post image"),
]
SOCIAL_TARGETS = {
    "visual_hero": ("instagram_post", "Create a portrait-friendly Instagram feed image."),
    "visual_blog": ("blog_article", "Create a wide editorial blog header image."),
    "visual_banner": ("linkedin_post", "Create a landscape LinkedIn feed image with strong focal contrast."),
}

NO_KEY_NOTE = (
    "No image key configured — prompt only. "
    "Add a key in Settings → API Keys → Hugging Face or Agnes AI to render images."
)



def build_input_visual_designer(state) -> dict:
    """ROLE SEGREGATION: sees brand + APPROVED assets only (no drafts, no critiques)."""
    approved = [a for a in latest_assets(state)
                if a.get("status") == "approved"
                and not a.get("region")]
    return {"brand": state.brand_voice, "assets": approved}


def _chat_node() -> str:
    """Node name for the prompt-writing chat call.

    If visual_designer itself is pointed at a media-only provider (Hugging
    Face or Agnes AI, for its image key), chat must NOT go there — neither
    has a chat endpoint. Fall back to the global chat config in that case.
    """
    try:
        from backend.config import resolve_llm
        cfg = resolve_llm(NODE)
        if (cfg.get("provider") or "") in ("huggingface", "agnes"):
            return ""  # "" resolves to the global chat config
    except Exception:  # noqa: BLE001
        pass
    return NODE


def _select_image_backend():
    """Pick the image renderer.

    Agnes AI wins when its key is configured (agent override or vault key);
    otherwise Hugging Face when its token is configured; otherwise no
    backend (prompt-only demo degradation).

    Returns (module, key, model_label); module is None when no key exists.
    """
    agnes_key = _agnes.resolve_agnes_key()
    if agnes_key:
        return _agnes, agnes_key, _agnes.IMAGE_MODEL
    hf_token = _hf.resolve_hf_token()
    if hf_token:
        return _hf, hf_token, _hf.HF_MODEL
    return None, None, ""


@agent_node(NODE)
async def node(state, emit):
    brief = getattr(state, "brief", None) or {}
    requested = brief.get("chat_social_images") or []
    # Idempotency: after a critic redesign loop this node runs again — never
    # re-render; the approved set it illustrated is already on the board.
    if latest_assets(state, origin=NODE) and not brief.get("chat_media"):
        await agent_action(emit, "Visuals already rendered — skipping", demo=True)
        return {}, {"output_summary": "Skipped: visuals already rendered",
                    "latency_ms": 0}

    ctx = build_input_visual_designer(state)
    if requested:
        ctx["assets"] = [a for a in latest_assets(state) if a["id"] in requested and not a.get("region")]
    if not ctx["assets"] and not requested:
        return {}, {"output_summary": "No approved assets to illustrate",
                    "latency_ms": 0}

    chat_node = _chat_node()
    img_backend, img_key, model_label = _select_image_backend()
    image_provider = "Agnes AI" if img_backend is _agnes else "Hugging Face" if img_backend is _hf else None
    await emit("agent_action", {
        "action": f"Image renderer: {image_provider}" if image_provider else "Image renderer unavailable: no image key configured",
        "image_provider": image_provider or "No key configured",
        "image_model": model_label,
    })
    await agent_action(emit, "Writing image prompts with the chat model",
                       demo=not _llm.is_live(chat_node))
    # Demo canned prompts are brief-aware (VedaGlow keeps its classic prompts
    # verbatim). Role segregation is preserved: the brief only feeds the
    # canned fallback, never the live LLM prompt (brand + approved assets).
    demo_canned = _scaffold.image_prompts(brief)
    _ver, tpl = load_prompt(NODE)
    previews = [
        {"id": asset["id"], "type": asset["type"],
         "excerpt": json.dumps(asset.get("content"), ensure_ascii=False)[:350]}
        for asset in ctx["assets"][:12]
    ]
    system = render(tpl, {"BRAND_JSON": ctx["brand"], "APPROVED_JSON": previews})
    user = "Write the three image prompts. Output STRICT JSON only."
    info = None
    prompts = {}
    try:
        text, info = await _llm.complete(system, user, node=chat_node,
                                         canned_text=json.dumps(demo_canned))
        data = extract_json(text) if isinstance(text, str) else {}
        proposed = data.get("prompts") if isinstance(data, dict) else None
        if isinstance(proposed, list):
            prompts = {p["id"]: p["prompt"] for p in proposed
                       if isinstance(p, dict) and isinstance(p.get("id"), str)
                       and isinstance(p.get("prompt"), str) and p["prompt"].strip()}
    except (httpx.HTTPError, ValueError, TypeError) as exc:
        await emit("agent_action", {
            "action": "Using brief-based prompts after the prompt provider failed",
            "prompt_model": getattr(exc, "model", None),
        })
    defaults = {p["id"]: p["prompt"] for p in demo_canned["prompts"]}
    # Match against all latest non-regional assets (including escalated social
    # posts) so visual_hero / visual_banner always link to their parent post.
    all_by_type = {a["type"]: a for a in latest_assets(state) if not a.get("region")}
    approved_by_type = {a["type"]: a for a in ctx["assets"]}

    run_id = getattr(state, "run_id", "") or "run_unknown"

    # Optional reference product image from the brief: a pasted URL wins,
    # otherwise the uploaded file's local path. Only Agnes supports img2img,
    # so the kwarg is passed exclusively on the Agnes path (HF's generate_image
    # signature is untouched).
    ref_url = (brief.get("reference_image_url") or "").strip()
    ref_path = (brief.get("reference_image_path") or "").strip()
    reference = ref_url or ref_path or None
    gen_kwargs = ({"reference_image": reference}
                  if (img_backend is _agnes and reference) else {})

    assets = []
    rendered = 0
    specs = [spec for spec in SPECS if SOCIAL_TARGETS.get(spec[0], (None,))[0] in requested] if requested else SPECS
    for aid, title in specs[:MAX_IMAGES]:
        target_type, direction = SOCIAL_TARGETS.get(aid, ("", ""))
        post = approved_by_type.get(target_type) or all_by_type.get(target_type)
        if aid == "visual_banner" and post is None:
            title = "Campaign banner"
        prompt_text = prompts.get(aid) or defaults[aid]
        if post and target_type in ("instagram_post", "linkedin_post"):
            caption = str(post.get("content", {}).get("text") or "")[:300]
            prompt_text = f"{prompt_text}\n{direction} Coordinate the visual with this caption: {caption}"
        elif direction:
            prompt_text = f"{prompt_text}\n{direction}"
        if brief.get("requested_edit"):
            prompt_text += f"\nRequested visual direction: {brief['requested_edit']}"
        content = {
            "title": title,
            "prompt": prompt_text,
            "model": model_label,
            "image_mode": "demo",
            "file": None,
            "url": None,
            "source_url": None,
            "reference_used": bool(gen_kwargs),
        }
        if img_backend:
            await agent_action(emit, f"Rendering {title} via {model_label}")
            try:
                png, ginfo = await img_backend.generate_image(
                    prompt_text, img_key, **gen_kwargs)
                file_id = f"{aid}_{uuid4().hex[:12]}" if brief.get("chat_media") else aid
                img_backend.save_png(run_id, file_id, png)
                content.update({
                    "image_mode": "live",
                    "file": f"{run_id}/{file_id}.png",
                    "url": img_backend.asset_url(run_id, file_id),
                    # Public CDN address of the render — the video producer
                    # reuses it as the showcase first frame (zero extra
                    # generation). None on the HF path.
                    "source_url": ginfo.get("source_url"),
                    "latency_ms": ginfo["latency_ms"],
                })
                rendered += 1
                await emit("image_generated", {
                    "asset_id": aid,
                    "model": ginfo["model"],
                    "latency_ms": ginfo["latency_ms"],
                    "retries": ginfo["retries"],
                    "image_mode": "live",
                })
            except (_agnes.AgnesImageError, _hf.HfImageError, OSError) as exc:
                # Degrade this visual to prompt-only; keep the run alive.
                content["note"] = str(exc)[:300]
                await emit("image_generated", {
                    "asset_id": aid,
                    "model": model_label,
                    "latency_ms": 0,
                    "image_mode": "demo",
                    "error": f"{type(exc).__name__}: {str(exc)[:160]}",
                })
        else:
            content["note"] = NO_KEY_NOTE
            await emit("image_generated", {
                "asset_id": aid,
                "model": model_label,
                "latency_ms": 0,
                "image_mode": "demo",
                "error": "no_hf_key",
            })
        assets.append(Asset(id=aid, type="image", version=1, content=content,
                            status="draft" if post and post.get("status") == "draft" else "approved", origin_agent=NODE,
                            source_asset_id=post["id"] if post else None).model_dump())

    mode_word = "rendered" if rendered else "prompt-only"
    meta = {
        "latency_ms": info["latency_ms"] if info else 0,
        "output_summary": (f"{len(assets)} visuals {mode_word} "
                           f"({rendered}/{len(assets)} rendered via {model_label})"
                           if img_backend else
                           f"{len(assets)} visual prompts (no image key — prompt-only, demo mode)"),
        "artifacts": [{"kind": "asset", "id": a["id"]} for a in assets],
    }
    if info:
        meta["llm"] = info
    return {"assets": assets}, meta

"""Client report assembler — the SINGLE source of truth for stakeholder-facing
output. Used by both the share-link endpoint (GET /api/share/{token}) and
the PDF brand-deck generator so both always show the same content.

Contains NO agent internals: no event log, no prompts, no settings, no keys.
"""
from __future__ import annotations

from typing import Any


def _text_of(v: Any) -> str:
    if isinstance(v, str):
        return v
    if isinstance(v, dict):
        for k in ("text", "copy", "body", "content", "message", "post"):
            if isinstance(v.get(k), str):
                return v[k]
    return ""


def _as_list(v: Any) -> list:
    return v if isinstance(v, list) else []


def _as_dict(v: Any) -> dict:
    return v if isinstance(v, dict) else {}


def _kind(asset_type: str) -> str:
    t = (asset_type or "").lower()
    if "image" in t:
        return "image"
    if "video" in t:
        return "video"
    if "whatsapp" in t:
        return "whatsapp"
    if any(k in t for k in ("instagram", "linkedin", "social", "post", "tweet")):
        return "social"
    if "blog" in t or "article" in t:
        return "blog"
    if "tone" in t or "guideline" in t or "voice" in t:
        return "tone"
    return "other"


def asset_title(a: dict) -> str:
    content = a.get("content")
    o = _as_dict(content)
    items = _as_list(content)
    kind = _kind(a.get("type", ""))
    if kind == "image":
        t = o.get("title")
        return str(t) if t else "Campaign visual"
    if kind == "video":
        first = _as_dict(items[0] if items else o)
        t = first.get("title")
        return str(t) if t else "Video concept"
    if kind == "blog":
        t = o.get("title")
        return str(t) if t else "SEO article"
    if kind == "social":
        t = (a.get("type") or "").lower()
        platform = (
            "Instagram" if "instagram" in t
            else "LinkedIn" if "linkedin" in t
            else "Social"
        )
        return f"{platform} post"
    if kind == "whatsapp":
        return "WhatsApp notification"
    if kind == "tone":
        return "Tone of voice"
    return (a.get("type") or "asset").replace("_", " ")


def asset_preview(a: dict, limit: int = 160) -> str:
    content = a.get("content")
    o = _as_dict(content)
    items = _as_list(content)
    kind = _kind(a.get("type", ""))
    text = ""
    if kind == "image":
        text = str(o.get("prompt") or "")
    elif kind == "video":
        first = _as_dict(items[0] if items else o)
        text = str(first.get("logline") or "")
    elif kind == "blog":
        body = str(o.get("body") or _text_of(content))
        text = body.split("\n\n")[0] if "\n\n" in body else body
    else:
        text = _text_of(content)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _report_asset(a: dict) -> dict:
    return {
        "id": a.get("id"),
        "type": a.get("type"),
        "version": a.get("version", 1),
        "status": a.get("status", "draft"),
        "region": a.get("region"),
        "source_asset_id": a.get("source_asset_id"),
        "title": asset_title(a),
        "preview": asset_preview(a),
        "content": a.get("content") or {},
    }


def published_media_name(asset: dict, run_id: str) -> str | None:
    import re
    from urllib.parse import urlsplit

    raw = _as_dict(asset.get("content")).get("url")
    if not isinstance(raw, str):
        return None
    try:
        path = urlsplit(raw).path
    except ValueError:
        return None
    prefix = f"/api/campaigns/{run_id}/assets/"
    name = path.removeprefix(prefix)
    if path.startswith(prefix) and re.fullmatch(r"[A-Za-z0-9_-]+\.(?:png|mp4)", name):
        return name
    return None


def _public_content(content, media_url: str | None):
    fields = {
        "text", "copy", "body", "message", "messages", "post", "caption", "title",
        "mood", "logline", "shots", "vo_beats", "time", "voice",
        "dos", "do", "donts", "dont", "avoid", "duration_seconds",
    }
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return [_public_content(item, None) for item in content if isinstance(item, (str, dict))]
    result = {}
    for field, value in _as_dict(content).items():
        if field in fields and isinstance(value, (str, int, float)):
            result[field] = value
        elif field in fields and isinstance(value, list):
            result[field] = [item for item in value if isinstance(item, str)]
    if media_url:
        result["url"] = media_url
    return result


def build_client_report(snapshot: dict, run_id: str = "", *, share_token: str | None = None) -> dict:
    """Assemble the stakeholder-facing report from a run snapshot."""
    brief = snapshot.get("brief") or {}
    assets = snapshot.get("assets") or []
    package = snapshot.get("package") or {}
    product = brief.get("product_name") or "Untitled campaign"

    by_id: dict[str, dict] = {}
    for a in assets:
        rid = _report_asset(a)
        key = rid["id"]
        if key and (key not in by_id or rid["version"] > by_id[key]["version"]):
            by_id[key] = rid
    deduped = list(by_id.values())
    if share_token:
        deduped = [asset for asset in deduped if asset["status"] == "approved"]
        for asset in deduped:
            filename = published_media_name(asset, run_id)
            url = f"/api/share/{share_token}/assets/{filename}" if filename else None
            asset["content"] = _public_content(asset["content"], url)
            asset["title"] = asset_title(asset)
            asset["preview"] = asset_preview(asset)

    global_assets = [a for a in deduped if not a["region"]]
    assets_by_region = {
        region: global_assets + [a for a in deduped if a["region"] == region]
        for region in ("IN", "US")
    }

    timing = snapshot.get("timing_grid") or []
    timing_summary = [
        {
            "region": r.get("region"),
            "date": r.get("date"),
            "platform": r.get("platform"),
            "slot": r.get("slot"),
        }
        for r in sorted(timing, key=lambda r: (r.get("region", ""), r.get("date", "")))
    ]
    channels = sorted({r.get("platform") for r in timing if r.get("platform")})

    audience = brief.get("target_audience") or "its target market"
    tone = brief.get("tone_hints") or "the brand constitution"
    objectives = [
        f"Introduce {product} to {audience}.",
        f"Establish a distinctive brand voice — {tone}.",
        "Convert launch-window demand across India and the United States.",
    ]

    return {
        "run_id": run_id or snapshot.get("run_id", ""),
        "product_name": product,
        "created_at": snapshot.get("created_at", ""),
        "regions": ["IN", "US"],
        "brief": {
            "product_name": brief.get("product_name", ""),
            "description": brief.get("description", ""),
            "target_audience": brief.get("target_audience", ""),
            "tone_hints": brief.get("tone_hints", ""),
            "launch_window": brief.get("launch_window", ""),
        },
        "plan": {
            "summary": package.get("summary", ""),
            "audience": brief.get("target_audience", ""),
            "channels": channels,
            "objectives": objectives,
            "next_steps": package.get("next_steps", []),
        },
        "assets_by_region": assets_by_region,
        "tone_guidelines": package.get("tone_guidelines", []),
        "keyword_highlights": package.get("keyword_highlights", []),
        "timing_summary": timing_summary,
    }

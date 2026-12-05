"""Localization Specialist node — IN + US variants with lineage."""
from __future__ import annotations

import copy
import json

import httpx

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

NODE = "localization_specialist"
REGIONS = ["IN", "US"]
LOCALIZABLE_TYPES = {
    "instagram_post",
    "linkedin_post",
    "whatsapp_notification",
    "blog_article",
    "video_concept",
}
_REGION_ALIASES = {
    "IN": "IN",
    "INDIA": "IN",
    "US": "US",
    "USA": "US",
    "UNITED STATES": "US",
    "UK": "UK",
    "GB": "UK",
    "UNITED KINGDOM": "UK",
    "EU": "EU",
    "EUROPE": "EU",
    "MEA": "MEA",
    "MIDDLE EAST": "MEA",
    "APAC": "APAC",
    "CA": "CA",
    "CANADA": "CA",
    "AU": "AU",
    "AUSTRALIA": "AU",
}


def _target_regions(brief: dict | None) -> list[str]:
    raw = (brief or {}).get("regions")
    if not isinstance(raw, list) or not raw:
        return list(REGIONS)
    out: list[str] = []
    for item in raw:
        code = _REGION_ALIASES.get(str(item or "").strip().upper()) or str(item or "").strip().upper()[:4]
        if code and code not in out:
            out.append(code)
    return out or list(REGIONS)

NOTES = {
    ("instagram_post", "IN"): [
        "Reframed around Diwali gifting ('gift the ritual')",
        "WhatsApp-first CTA retained for Indian commerce norms",
        "Festival emoji + gifting idiom added",
    ],
    ("instagram_post", "US"): [
        "Reframed 'festive glow' → 'holiday radiance'",
        "CTA kept platform-native (link in bio)",
        "Winter-skin rescue angle for Nov–Dec",
    ],
    ("linkedin_post", "IN"): [
        "Launch timed to Diwali season in narrative",
        "Small-batch transparency emphasized (trust driver in India)",
    ],
    ("linkedin_post", "US"): [
        "Efficacy language kept FDA-cautious",
        "Ingredient-transparency angle foregrounded for clean-beauty buyers",
    ],
    ("whatsapp_notification", "IN"): [
        "Added warm Hindi endearment 'apke liye'",
        "Kept under 300 chars per WhatsApp norms",
        "Diwali gifting angle queued for follow-up",
    ],
    ("whatsapp_notification", "US"): [
        "WhatsApp de-emphasized (SMS/email primary in US) — kept as template",
        "Shipping-across-the-US note added",
        "Efficacy language softened for FDA caution",
    ],
    ("blog_article", "IN"): [
        "Diwali-season reading frame added",
        "Ritual/family gifting context woven in",
    ],
    ("blog_article", "US"): [
        "'Appearance of fine lines' phrasing (FDA-cautious)",
        "Winter-skin rescue framing for Nov–Dec",
    ],
    ("video_concept", "IN"): [
        "Diwali gifting beat added to VO",
        "Marigold/brass visual codes retained (read as premium in India)",
    ],
    ("video_concept", "US"): [
        "Holiday-radiance beat added to VO",
        "Ingredient-origin story foregrounded for transparency-seeking buyers",
    ],
}


def build_input_localization(state) -> dict:
    """ROLE SEGREGATION: sees brand + approved source assets only (no drafts, no critiques)."""
    approved = [
        a for a in latest_assets(state)
        if a.get("status") == "approved"
        and not a.get("region")
        and a.get("type") in LOCALIZABLE_TYPES
    ]
    return {"brand": state.brand_voice, "assets": approved}


def _demo_variant(asset: dict, region: str) -> dict:
    """Rule-based cultural re-alignment (demo mode). Taboos travel — none introduced."""
    content = copy.deepcopy(asset.get("content", {}))
    atype = asset.get("type", "")
    text = content.get("text", "")
    if region == "IN":
        if atype == "instagram_post":
            content["text"] = text + "\n\n🪔 Perfect for Diwali gifting — gift the ritual, not just the product."
        elif atype == "linkedin_post":
            content["text"] = text + "\n\nLaunching in India this Diwali season."
        elif atype == "whatsapp_notification":
            content["text"] = "Apke liye 🌙 " + text
        elif atype == "blog_article":
            content["body"] = content.get("body", "") + (
                "\n\n*In India, this ritual shines brightest in the Diwali season — "
                "gift a bottle, gift the glow.*")
        elif atype == "video_concept":
            beats = list(content.get("vo_beats", []))
            beats.append("Diwali gifting beat: 'Gift the ritual.'")
            content["vo_beats"] = beats
    else:  # US, UK, EU, MEA, etc.
        if atype == "instagram_post":
            content["text"] = text + (
                "\n\n🍂 Your holiday-season skin rescue."
                if region == "US"
                else f"\n\n✨ Tailored for {region} audiences."
            )
        elif atype == "linkedin_post":
            content["text"] = text + (
                "\n\nUS launch timed for holiday gifting."
                if region == "US"
                else f"\n\nNow launching across {region}."
            )
        elif atype == "whatsapp_notification":
            content["text"] = (
                text + " — now shipping across the US."
                if region == "US"
                else text + f" — available in {region}."
            )
        elif atype == "blog_article":
            content["body"] = content.get("body", "") + (
                "\n\n*US note: think 'appearance of fine lines' — winter-skin rescue framing for Nov–Dec.*"
                if region == "US"
                else f"\n\n*Regional note ({region}): adapted for local seasonal context and compliance.*"
            )
        elif atype == "video_concept":
            beats = list(content.get("vo_beats", []))
            beats.append(
                "Holiday radiance beat: 'Glow, gifted.'"
                if region == "US"
                else f"{region} regional beat: tailored local framing."
            )
            content["vo_beats"] = beats
    return {
        "source_asset_id": asset["id"],
        "region": region,
        "content": content,
        "adaptations": NOTES.get((atype, region), ["Culturally re-aligned for " + region]),
    }


@agent_node(NODE)
async def node(state, emit):
    demo = not _llm.is_live(NODE)
    ctx = build_input_localization(state)
    await agent_action(emit, f"Loading {len(ctx['assets'])} approved asset(s)", demo=demo)
    if not ctx["assets"]:
        return {}, {"output_summary": "No approved assets to localize", "latency_ms": 0}

    target_regions = _target_regions(getattr(state, "brief", None))
    _ver, tpl = load_prompt(NODE)
    # Keep large articles out of shared batches so each response can fit
    # full regional variants without crowding out smaller assets.
    short = [asset for asset in ctx["assets"] if len(json.dumps(asset["content"])) <= 1200]
    long = [asset for asset in ctx["assets"] if len(json.dumps(asset["content"])) > 1200]
    batches = [ctx["assets"]] if demo else (
        [short[i:i + 3] for i in range(0, len(short), 3)] + [[asset] for asset in long]
    )

    variants = {}
    calls = []
    pending = [(batch, list(target_regions)) for batch in batches]
    while pending:
        batch, regions = pending.pop(0)
        sources = {asset["id"]: asset for asset in batch}
        inputs = [{"id": a["id"], "type": a["type"], "content": a["content"]} for a in batch]
        system = render(tpl, {"BRAND_JSON": ctx["brand"], "ASSETS_JSON": inputs})
        canned = json.dumps({"variants": [_demo_variant(a, r) for a in batch for r in target_regions]}) if demo else None
        try:
            edit_note = (ctx.get("brand") and (getattr(state, "brief", None) or {}).get("requested_edit")) or ""
            edit_clause = f" Apply this edit instruction: {edit_note}." if edit_note else ""
            user = f"Produce variants for {', '.join(regions)} only.{edit_clause} Return a JSON object with a variants array."
            text, info = await _llm.complete(system, user, node=NODE, canned_text=canned)
            calls.append(info)
            payload = extract_json(text) if isinstance(text, str) else {}
            if isinstance(payload, list):
                entries = payload
            elif isinstance(payload, dict):
                entries = payload.get("variants")
            else:
                entries = None
            if not isinstance(entries, list):
                raise ValueError("Missing variants array")
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            detail = f"HTTP {exc.response.status_code}" if isinstance(exc, httpx.HTTPStatusError) else type(exc).__name__
            await agent_action(emit, f"Localization batch unavailable ({detail})", demo=demo)
            entries = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            source_id, raw_region, content = (entry.get(field) for field in ("source_asset_id", "region", "content"))
            region = _REGION_ALIASES.get(str(raw_region or "").strip().upper())
            if not isinstance(source_id, str) or source_id not in sources or region not in regions:
                continue
            src = sources[source_id]
            if isinstance(content, str) and src["type"] in ("instagram_post", "linkedin_post", "whatsapp_notification"):
                content = {"text": content}
            if not isinstance(content, dict):
                continue
            merged = copy.deepcopy(content)
            # Backfill non-primary / omitted keys from source content instead of
            # discarding an otherwise valid localized variant.
            has_localized_field = False
            invalid_type = False
            for key, value in src["content"].items():
                if key not in merged:
                    merged[key] = copy.deepcopy(value)
                elif type(merged[key]) is not type(value):
                    invalid_type = True
                    break
                else:
                    has_localized_field = True
            if invalid_type or not has_localized_field:
                continue
            if src["type"] == "whatsapp_notification" and src["content"].get("messages"):
                primary = merged.get("text")
                if not isinstance(primary, str) or not primary.strip():
                    continue
                primary = primary.strip()[:300]
                raw_alts = merged.get("messages")
                seen = {primary.casefold()}
                cleaned_alts = []
                if isinstance(raw_alts, list):
                    for message in raw_alts:
                        if isinstance(message, str):
                            m = message.strip()[:300]
                            if m and m.casefold() not in seen:
                                cleaned_alts.append(m)
                                seen.add(m.casefold())
                if not cleaned_alts:
                    cleaned_alts = [m for m in src["content"]["messages"]
                                    if isinstance(m, str) and m.strip() and m.strip().casefold() not in seen]
                merged["text"] = primary
                merged["messages"] = cleaned_alts
            variants[(source_id, region)] = Asset(
                id=f"{source_id}_{region.lower()}", type=src["type"], version=1,
                content=merged, status="approved", origin_agent=NODE,
                region=region, source_asset_id=source_id,
            ).model_dump()
        if not demo and list(regions) == target_regions:
            missing = [(asset, region) for asset in batch for region in regions
                       if (asset["id"], region) not in variants]
            if missing:
                await agent_action(emit, f"Retrying {len(missing)} missing variants individually")
                pending.extend(([asset], [region]) for asset, region in missing)

    if not variants:
        await agent_action(emit, "Provider returned no usable variants — applying rule-based regional re-alignment", demo=demo)
        for asset in ctx["assets"]:
            for region in target_regions:
                dv = _demo_variant(asset, region)
                variants[(asset["id"], region)] = Asset(
                    id=f"{asset['id']}_{region.lower()}", type=asset["type"], version=1,
                    content=dv["content"], status="approved", origin_agent=NODE,
                    region=region, source_asset_id=asset["id"],
                ).model_dump()
    assets = list(variants.values())
    expected = len(ctx["assets"]) * len(target_regions)
    meta = {
        "latency_ms": sum(info["latency_ms"] for info in calls),
        "output_summary": f"{len(assets)}/{expected} localized variants across {', '.join(target_regions)}",
        "artifacts": [{"kind": "asset", "id": asset["id"]} for asset in assets],
    }
    if calls and calls[0]["mode"] == "live":
        usage = {**calls[-1], "latency_ms": meta["latency_ms"]}
        for field in ("tokens_in", "tokens_out"):
            if all(field in info for info in calls):
                usage[field] = sum(info[field] for info in calls)
            else:
                usage.pop(field, None)
        meta["llm"] = usage
    return {"assets": assets}, meta

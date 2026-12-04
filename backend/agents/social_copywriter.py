"""Social Media Copywriter node — IG, LinkedIn, WhatsApp.

Demo-mode note: the v1 WhatsApp notification deliberately violates brand
taboos (discount-bait + anti-aging fear language + cure claims) so the Critic
has something genuine to reject on the first pass. The revision fixes it.
"""
from __future__ import annotations

import json

from backend.agents import demo_scaffold as _scaffold
from backend.agents import llm as _llm
from backend.agents.base import (
    agent_action,
    agent_node,
    extract_json,
    latest_assets,
    latest_critique,
    load_prompt,
    origin_of,
    render,
)
from backend.orchestrator.state import Asset

NODE = "social_copywriter"
KEYS = ["instagram_post", "linkedin_post", "whatsapp_notification"]


async def _complete_posts(system, user, canned, targets, emit, *, revision=False):
    for attempt in range(2):
        text, info = await _llm.complete(system, user, node=NODE, canned_text=json.dumps(canned))
        try:
            data = extract_json(text) if isinstance(text, str) else None
            posts = data.get("posts", data) if revision and isinstance(data, dict) else data
            if not isinstance(posts, dict):
                raise ValueError("Expected a JSON object of social posts")
            for key in targets:
                value = posts.get(key)
                options = value if key == "whatsapp_notification" and isinstance(value, list) else [value]
                if not options or any(not isinstance(item, str) or not item.strip() for item in options):
                    raise ValueError(f"Missing usable copy for {key}")
            return posts, info
        except ValueError as exc:
            if attempt:
                raise ValueError("Social Copywriter returned incomplete or invalid JSON after retrying") from exc
            await agent_action(emit, "Retrying after an invalid social copy response")
            user += " Return only the requested JSON object with every requested asset. Do not include commentary."


def _post_content(asset_id: str, value, brief: dict) -> dict:
    if asset_id != "whatsapp_notification":
        return {"text": value}
    product = str(brief.get("product_name") or "our new release")[:100]
    options = value if isinstance(value, list) else [value]
    messages = list(dict.fromkeys(
        message.strip() for message in options
        if isinstance(message, str) and 0 < len(message.strip()) <= 300
    ))[:6]
    if len(messages) < 4:
        fallback = (
            f"Meet {product}. Curious what it is and who it’s for? Reply and we’ll send the details.",
            f"A quick update: {product} is part of our latest launch. Want the overview? Just reply here.",
            f"Considering {product}? Tell us what you’re looking for and we’ll help you see if it’s a fit.",
            f"Have a question about {product}? Send it here and we’ll help you find the answer.",
            f"Want to learn more about {product} at your own pace? Reply for a quick introduction.",
        )
        messages = list(dict.fromkeys([*messages, *fallback]))[:5]
    return {"text": messages[0], "messages": messages[1:]}


def build_input_social_copywriter(state) -> dict:
    """ROLE SEGREGATION: sees brief + brand + market (+ own prior version & critique on redesign)."""
    return {"brief": state.brief, "brand": state.brand_voice, "market": state.market_snapshot}


def _revision_block(targets: list[str], state, edit_instruction: str = "") -> tuple[str, str]:
    lines = ["REVISION MODE — revise, do not create from scratch."]
    for aid in targets:
        prior = max(
            (a for a in latest_assets(state, origin=NODE) if a["id"] == aid),
            key=lambda a: a["version"],
        )
        crit = latest_critique(state, aid)
        lines.append(f"\nASSET {aid} v{prior['version']} (prior copy):\n{json.dumps(prior['content'], ensure_ascii=False)}")
        if edit_instruction:
            lines.append(f"USER EDIT REQUEST — apply this:\n{edit_instruction}")
        elif crit:
            lines.append(f"CRITIQUE — address every point:\n{crit['feedback']}\nFailed scores: {json.dumps(crit['scores'])}")
    rules = "- Revise ONLY the flagged asset(s). Keep everything the critique praised.\n- Output a JSON object with a posts map keyed by asset ID. Return a string for Instagram or LinkedIn and an array of 4–6 strings for WhatsApp."
    return "\n".join(lines), rules


async def _generate(state, emit, demo: bool):
    ctx = build_input_social_copywriter(state)
    for label in ("Writing Instagram post", "Writing LinkedIn post", "Writing WhatsApp notification"):
        await agent_action(emit, label, demo=demo)
    _ver, tpl = load_prompt(NODE)
    system = render(tpl, {
        "BRIEF_JSON": ctx["brief"], "BRAND_JSON": ctx["brand"], "MARKET_JSON": ctx["market"],
        "REVISION_BLOCK": "", "REVISION_RULES": "",
    })
    user = "Write the three social assets. Output STRICT JSON only."
    data, info = await _complete_posts(system, user, _scaffold.social_posts(ctx["brief"]), KEYS, emit)
    assets = [
        Asset(id=k, type=k, version=1, content=_post_content(k, data[k], ctx["brief"]),
              status="draft", origin_agent=NODE).model_dump()
        for k in KEYS
    ]
    updates = {"assets": assets}
    meta = {
        "llm": info,
        "latency_ms": info["latency_ms"],
        "output_summary": "3 social assets drafted: Instagram, LinkedIn, WhatsApp",
        "artifacts": [{"kind": "asset", "id": k} for k in KEYS],
    }
    return updates, meta


async def _append_whatsapp(state, emit):
    asset_id = "whatsapp_notification"
    prior = next((asset for asset in latest_assets(state, origin=NODE) if asset["id"] == asset_id), None)
    if not prior:
        raise ValueError("Create the first WhatsApp message before adding alternatives")
    existing = prior["content"]
    old = [existing["text"], *existing.get("messages", [])]
    ctx = build_input_social_copywriter(state)
    system = (
        "Write additional standalone WhatsApp alternatives under 300 characters each. "
        "Respect the brand voice and use only claims supported by the brief. "
        "Do not repeat existing messages. Return an object with a whatsapp_notification array."
    )
    user = json.dumps({"brief": ctx["brief"], "brand": ctx["brand"], "existing": old}, ensure_ascii=False)
    canned = {asset_id: _post_content(asset_id, [], ctx["brief"]).get("messages", [])}
    posts, info = await _complete_posts(system, user, canned, [asset_id], emit)
    options = posts[asset_id]
    seen = {message.casefold() for message in old}
    added = []
    for message in (options if isinstance(options, list) else [options]):
        message = message.strip()
        if 0 < len(message) <= 300 and message.casefold() not in seen:
            added.append(message)
            seen.add(message.casefold())
    if not added:
        raise ValueError("The response contained no new WhatsApp messages")
    count = state.brief.get("chat_whatsapp_count", 5)
    added = added[:count]
    asset = {**prior, "version": prior["version"] + 1, "status": "draft",
             "content": {**existing, "messages": [*old[1:], *added]}}
    return {"assets": [asset]}, {
        "llm": info, "latency_ms": info["latency_ms"],
        "output_summary": f"Added {len(added)} WhatsApp message options",
        "artifacts": [{"kind": "asset", "id": asset_id}],
    }


async def _revise(state, emit, targets: list[str], demo: bool, edit_instruction: str = ""):
    block, rules = _revision_block(targets, state, edit_instruction=edit_instruction)
    ctx = build_input_social_copywriter(state)
    _ver, tpl = load_prompt(NODE)
    system = render(tpl, {
        "BRIEF_JSON": ctx["brief"], "BRAND_JSON": ctx["brand"], "MARKET_JSON": ctx["market"],
        "REVISION_BLOCK": block, "REVISION_RULES": rules,
    })
    for aid in targets:
        action = f"Updating {aid} per user request" if edit_instruction else f"Rewriting {aid} — removing taboo language"
        await agent_action(emit, action, demo=demo, pause=0.3)
    user = f"Revise the flagged asset(s) per the {'user request' if edit_instruction else 'critique'}. Output STRICT JSON only."
    canned = {"posts": {}}
    revs = _scaffold.social_post_revisions(ctx["brief"])
    for aid in targets:
        prior = max(
            (a for a in latest_assets(state, origin=NODE) if a["id"] == aid),
            key=lambda a: a["version"],
        )
        canned["posts"][aid] = revs.get(aid, prior["content"].get("text", ""))
    posts, info = await _complete_posts(system, user, canned, targets, emit, revision=True)
    assets = []
    for aid in targets:
        prior = max(
            (a for a in latest_assets(state, origin=NODE) if a["id"] == aid),
            key=lambda a: a["version"],
        )
        content = _post_content(aid, posts[aid], ctx["brief"])
        assets.append(Asset(id=aid, type=aid, version=prior["version"] + 1,
                            content=content, status="approved" if edit_instruction and prior.get("status") == "approved" else "draft",
                            origin_agent=NODE).model_dump())
    meta = {
        "llm": info,
        "latency_ms": info["latency_ms"],
        "output_summary": f"Revised {len(assets)} asset(s): {', '.join(targets)}",
        "artifacts": [{"kind": "asset", "id": aid} for aid in targets],
    }
    return {"assets": assets}, meta


@agent_node(NODE)
async def node(state, emit):
    demo = not _llm.is_live(NODE)
    brief = state.brief or {}
    if brief.get("chat_whatsapp_count"):
        return await _append_whatsapp(state, emit)
    targets = [aid for aid in (state.redesign_targets or []) if origin_of(state, aid) == NODE]
    if targets and state.phase == "redesign":
        return await _revise(state, emit, targets, demo)
    requested_edit = brief.get("requested_edit")
    if requested_edit:
        existing_ids = {a["id"] for a in latest_assets(state, origin=NODE)}
        chat_targets = [aid for aid in (brief.get("target_asset_ids") or []) if aid in existing_ids]
        if not chat_targets:
            low = str(requested_edit).lower()
            inferred = [k for k, kw in (
                ("instagram_post", "instagram"),
                ("linkedin_post", "linkedin"),
                ("whatsapp_notification", "whatsapp"),
            ) if kw in low and k in existing_ids]
            chat_targets = inferred or [k for k in KEYS if k in existing_ids]
        if chat_targets:
            return await _revise(state, emit, chat_targets, demo, edit_instruction=str(requested_edit))
    return await _generate(state, emit, demo)

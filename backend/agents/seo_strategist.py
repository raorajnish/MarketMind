"""SEO & Content Strategist node — blog article + keyword set."""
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

NODE = "seo_strategist"
AID = "blog_article"

async def _complete_blog(system, user, brief, emit, prior_keywords=None, prior_content=None):
    canned = json.dumps(_scaffold.blog_package(brief))
    for retry in range(2):
        text, info = await _llm.complete(system, user, node=NODE, canned_text=canned)
        try:
            data = extract_json(text)
            if not isinstance(data, dict):
                raise ValueError("Expected a blog object")
            revisions = data.get("revisions") if isinstance(data.get("revisions"), dict) else {}
            article = next(
                (cand for cand in (
                    data.get(AID),
                    revisions.get(AID),
                    data.get("article"),
                    data.get("blog"),
                ) if isinstance(cand, dict)),
                data,
            )
            if not isinstance(article, dict):
                raise ValueError("Expected blog_article object")
            title = article.get("title")
            body = article.get("body")
            keywords = data.get("keywords", article.get("keywords", prior_keywords))
            if isinstance(prior_content, dict):
                if not isinstance(title, str) or not title.strip():
                    title = prior_content.get("title")
                if not isinstance(body, str) or not body.strip():
                    body = prior_content.get("body")
            if not isinstance(title, str) or not title.strip() or not isinstance(body, str) or not body.strip():
                raise ValueError("Expected blog_article with a title and body")
            if not isinstance(keywords, list) or not keywords or any(
                not isinstance(keyword, str) or not keyword.strip() for keyword in keywords
            ):
                raise ValueError("Expected a list of keyword strings")
            return {"title": title, "body": body, "keywords": keywords}, info
        except (ValueError, AttributeError) as exc:
            if retry:
                raise ValueError(f"SEO response could not be saved: {exc}") from exc
            await agent_action(emit, "Retrying an incomplete blog response")
            user += ' Return {"blog_article":{"title":"...","body":"..."},"keywords":["..."]}.'

def build_input_seo_strategist(state) -> dict:
    """ROLE SEGREGATION: sees brief + brand + market (+ own prior version & critique on redesign)."""
    return {"brief": state.brief, "brand": state.brand_voice, "market": state.market_snapshot}


async def _generate(state, emit, demo: bool):
    ctx = build_input_seo_strategist(state)
    await agent_action(emit, "Drafting blog article", demo=demo)
    await agent_action(emit, "Extracting keywords", demo=demo)
    _ver, tpl = load_prompt(NODE)
    system = render(tpl, {
        "BRIEF_JSON": ctx["brief"], "BRAND_JSON": ctx["brand"], "MARKET_JSON": ctx["market"],
        "REVISION_BLOCK": "", "REVISION_RULES": "",
    })
    user = "Write the blog article and keyword set. Output STRICT JSON only."
    if ctx["brief"].get("requested_edit"):
        user = f"Apply this request: {ctx['brief']['requested_edit']}. Output STRICT JSON only."
    content, info = await _complete_blog(system, user, ctx["brief"], emit)
    asset = Asset(id=AID, type=AID, version=1, content=content,
                  status="draft", origin_agent=NODE).model_dump()
    # stash keywords on the asset for the keyword-graph engine
    updates = {"assets": [asset]}
    meta = {
        "llm": info,
        "latency_ms": info["latency_ms"],
        "output_summary": f"Blog '{content['title']}' + {len(content['keywords'])} keywords",
        "artifacts": [{"kind": "asset", "id": AID}],
    }
    return updates, meta


async def _revise(state, emit, targets: list[str], demo: bool, edit_instruction: str = ""):
    ctx = build_input_seo_strategist(state)
    _ver, tpl = load_prompt(NODE)
    lines = ["REVISION MODE — revise, do not create from scratch."]
    prior = None
    for aid in targets:
        prior = max(
            (a for a in latest_assets(state, origin=NODE) if a["id"] == aid),
            key=lambda a: a["version"],
        )
        crit = latest_critique(state, aid)
        lines.append(f"\nASSET {aid} v{prior['version']} (prior):\n{json.dumps(prior['content'], ensure_ascii=False)}")
        if edit_instruction:
            lines.append(f"USER EDIT REQUEST:\n{edit_instruction}")
        elif crit:
            lines.append(f"CRITIQUE:\n{crit['feedback']}")
        await agent_action(emit, f"Revising {aid} per {'user request' if edit_instruction else 'critique'}", demo=demo, pause=0.3)
    system = render(tpl, {
        "BRIEF_JSON": ctx["brief"], "BRAND_JSON": ctx["brand"], "MARKET_JSON": ctx["market"],
        "REVISION_BLOCK": "\n".join(lines),
        "REVISION_RULES": "- Revise ONLY the flagged asset(s). Output STRICT JSON like the original.",
    })
    user = f"Revise per the {'user request' if edit_instruction else 'critique'}. Output STRICT JSON only."
    content, info = await _complete_blog(
        system, user, ctx["brief"], emit,
        prior_keywords=prior["content"].get("keywords") if prior else None,
        prior_content=prior["content"] if prior else None,
    )
    assets = []
    for aid in targets:
        prior = max(
            (a for a in latest_assets(state, origin=NODE) if a["id"] == aid),
            key=lambda a: a["version"],
        )
        assets.append(Asset(id=aid, type=aid, version=prior["version"] + 1, content=content,
                            status="draft", origin_agent=NODE).model_dump())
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
    targets = [aid for aid in (state.redesign_targets or []) if origin_of(state, aid) == NODE]
    if targets and state.phase == "redesign":
        return await _revise(state, emit, targets, demo)
    requested_edit = (state.brief or {}).get("requested_edit")
    if requested_edit and any(a["id"] == AID for a in latest_assets(state, origin=NODE)):
        return await _revise(state, emit, [AID], demo, edit_instruction=requested_edit)
    return await _generate(state, emit, demo)

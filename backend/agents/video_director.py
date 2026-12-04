"""Video Concept Director node — two luxury video concepts."""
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

NODE = "video_director"
ASSET_IDS = ["video_concept_1", "video_concept_2"]
CONCEPT_FORMAT = '{"title":"…","logline":"…","shots":["…"],"mood":"…","vo_beats":["…"]}'

def build_input_video_director(state) -> dict:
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
        lines.append(f"\nASSET {aid} v{prior['version']} (prior content):\n{json.dumps(prior['content'], indent=2)}")
        if edit_instruction:
            lines.append(f"USER EDIT REQUEST — apply this:\n{edit_instruction}")
        elif crit:
            lines.append(f"CRITIQUE — address every point:\n{crit['feedback']}\nFailed scores: {json.dumps(crit['scores'])}")
    rules = "- Revise ONLY the flagged asset(s). Keep everything the critique praised.\n- Output the FULL asset content (all fields), not a diff."
    return "\n".join(lines), rules


async def _generate(state, emit, demo: bool):
    ctx = build_input_video_director(state)
    await agent_action(emit, "Drafting luxury concept 1/2", demo=demo)
    await agent_action(emit, "Drafting luxury concept 2/2", demo=demo)
    _ver, tpl = load_prompt(NODE)
    system = render(tpl, {
        "BRIEF_JSON": ctx["brief"], "BRAND_JSON": ctx["brand"], "MARKET_JSON": ctx["market"],
        "CONCEPT_TASK": f'Create two distinct concepts in {{"concepts": [{CONCEPT_FORMAT}, {CONCEPT_FORMAT}]}}.',
        "REVISION_BLOCK": "", "REVISION_RULES": "",
    })
    user = "Create the two video concepts. Output STRICT JSON only."
    text, info = await _llm.complete(system, user, node=NODE,
                                     canned_text=json.dumps(_scaffold.video_concepts(ctx["brief"])))
    await agent_action(emit, "Writing shot lists and VO beats", demo=demo)
    data = extract_json(text)
    assets = [
        Asset(id=aid, type="video_concept", version=1, content=concept,
              status="draft", origin_agent=NODE).model_dump()
        for aid, concept in zip(ASSET_IDS, data["concepts"])
    ]
    updates = {"assets": assets}
    meta = {
        "llm": info,
        "latency_ms": info["latency_ms"],
        "output_summary": f"2 luxury video concepts: {data['concepts'][0]['title']} / {data['concepts'][1]['title']}",
        "artifacts": [{"kind": "asset", "id": aid} for aid in ASSET_IDS],
    }
    return updates, meta


async def _revise(state, emit, targets: list[str], demo: bool, edit_instruction: str = ""):
    # Exactly ONE LLM call per node invocation, however many targets.
    block, rules = _revision_block(targets, state, edit_instruction=edit_instruction)
    ctx = build_input_video_director(state)
    _ver, tpl = load_prompt(NODE)
    system = render(tpl, {
        "BRIEF_JSON": ctx["brief"], "BRAND_JSON": ctx["brand"], "MARKET_JSON": ctx["market"],
        "CONCEPT_TASK": f'Return {{"revisions": {{"<flagged asset id>": {CONCEPT_FORMAT}}}}}. Use exactly these asset IDs: {", ".join(targets)}.',
        "REVISION_BLOCK": block,
        "REVISION_RULES": rules,
    })
    for aid in targets:
        await agent_action(emit, f"Revising {aid} per {'user request' if edit_instruction else 'critique'}", demo=demo, pause=0.3)
    user = f"Revise all flagged concepts per the {'user request' if edit_instruction else 'critique'}. Output STRICT JSON only."
    revs = _scaffold.video_concept_revisions(ctx["brief"])
    canned = {"revisions": {aid: revs.get(aid, revs["video_concept_1"]) for aid in targets}}
    text, info = await _llm.complete(system, user, node=NODE, canned_text=json.dumps(canned))
    data = extract_json(text)
    revisions = data.get("revisions", data) if isinstance(data, dict) else {}
    if not isinstance(revisions, dict):
        revisions = {}
    if len(targets) == 1 and not isinstance(revisions.get(targets[0]), dict):
        concepts = data.get("concepts", []) if isinstance(data, dict) else []
        if isinstance(concepts, list) and len(concepts) == 1 and isinstance(concepts[0], dict):
            revisions = {targets[0]: concepts[0]}
    assets = []
    for aid in targets:
        content = revisions.get(aid)
        if not isinstance(content, dict) or not content.get("title") or not content.get("shots"):
            continue
        prior = max(
            (a for a in latest_assets(state, origin=NODE) if a["id"] == aid),
            key=lambda a: a["version"],
        )
        assets.append(Asset(id=aid, type="video_concept", version=prior["version"] + 1,
                            content=content, status="draft",
                            origin_agent=NODE).model_dump())
    if not assets:
        raise ValueError("The provider returned no complete revisions for the requested video concepts")
    meta = {
        "llm": info,
        "latency_ms": info["latency_ms"],
        "output_summary": f"Revised {len(assets)} concept(s): {', '.join(targets)}",
        "artifacts": [{"kind": "asset", "id": asset["id"]} for asset in assets],
    }
    return {"assets": assets}, meta


@agent_node(NODE)
async def node(state, emit):
    demo = not _llm.is_live(NODE)
    targets = [aid for aid in (state.redesign_targets or []) if origin_of(state, aid) == NODE]
    if targets and state.phase == "redesign":
        return await _revise(state, emit, targets, demo)
    requested_edit = (state.brief or {}).get("requested_edit")
    if requested_edit:
        existing_ids = [a["id"] for a in latest_assets(state, origin=NODE) if a["id"] in ASSET_IDS]
        chat_targets = [aid for aid in ((state.brief or {}).get("target_asset_ids") or []) if aid in existing_ids] or existing_ids
        if chat_targets:
            return await _revise(state, emit, chat_targets, demo, edit_instruction=str(requested_edit))
    return await _generate(state, emit, demo)

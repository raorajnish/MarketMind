"""Brand Persona Architect node — writes the BrandVoiceDoc constitution."""
from __future__ import annotations

import json

from backend.agents import demo_scaffold as _scaffold
from backend.agents import llm as _llm
from backend.agents.base import agent_action, agent_node, extract_json, load_prompt, render

NODE = "brand_architect"


def build_input_brand_architect(state) -> dict:
    """ROLE SEGREGATION: brand_architect sees ONLY the brief."""
    return {"brief": state.brief}


@agent_node(NODE)
async def node(state, emit):
    ctx = build_input_brand_architect(state)
    demo = not _llm.is_live(NODE)
    await agent_action(emit, "Drafting brand persona", demo=demo)
    await agent_action(emit, "Calibrating tone sliders", demo=demo)
    await agent_action(emit, "Finalizing taboo list", demo=demo)
    _ver, tpl = load_prompt(NODE)
    system = render(tpl, {"BRIEF_JSON": ctx["brief"]})
    user = "Write the BrandVoiceDoc for this brief. Output STRICT JSON only."
    text, info = await _llm.complete(system, user, node=NODE,
                                     canned_text=json.dumps(_scaffold.brand_voice(ctx["brief"])))
    data = extract_json(text)
    updates = {"brand_voice": data}
    meta = {
        "llm": info,
        "latency_ms": info["latency_ms"],
        "output_summary": (
            f"Persona + {len(data.get('vocabulary', []))} vocabulary terms, "
            f"{len(data.get('taboos', []))} taboos defined"
        ),
        "artifacts": [{"kind": "brand_voice", "id": f"brand_{state.run_id}"}],
    }
    return updates, meta

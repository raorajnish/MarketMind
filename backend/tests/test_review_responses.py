import asyncio
import json

from backend.agents import critic, social_copywriter
from backend.orchestrator.state import GraphState, Scores


def test_critic_derives_missing_verdict(monkeypatch):
    asset = {"id": "blog_article", "type": "blog_article", "version": 1,
             "content": {"body": "Draft"}, "status": "draft"}
    state = GraphState(run_id="test", brief={}, assets=[asset])

    async def complete(*args, **kwargs):
        scores = dict.fromkeys(Scores.model_fields, 80)
        return json.dumps({"critiques": [{"asset_id": asset["id"], "scores": scores}]}), {
            "mode": "live", "latency_ms": 1,
        }

    async def emit(*args):
        pass

    monkeypatch.setattr(critic._llm, "complete", complete)
    monkeypatch.setattr(critic._llm, "is_live", lambda _: True)
    updates, _ = asyncio.run(critic.node.__wrapped__(state, emit))
    assert updates["critiques"][0]["verdict"] == "approve"
    assert updates["critiques"][0]["overall"] == 80
    assert updates["assets"][0]["status"] == "approved"


def test_social_revision_retries_unstructured_response(monkeypatch):
    replies = iter(["Here is your revised post.", '{"posts":{"instagram_post":"Revised caption"}}'])
    events = []

    async def complete(*args, **kwargs):
        return next(replies), {"mode": "live"}

    async def emit(kind, data):
        events.append((kind, data))

    monkeypatch.setattr(social_copywriter._llm, "complete", complete)
    posts, _ = asyncio.run(social_copywriter._complete_posts(
        "system", "revise", {}, ["instagram_post"], emit, revision=True,
    ))
    assert posts == {"instagram_post": "Revised caption"}
    assert len(events) == 1 and "Retrying" in events[0][1]["action"]

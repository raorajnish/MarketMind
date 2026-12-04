"""Demo-mode brief-awareness tests.

The demo scaffold (backend/agents/demo_scaffold.py) must render canned content
FROM the brief: an agriculture brief must never yield VedaGlow-flavored copy,
while the VedaGlow flagship brief keeps its classic outputs verbatim.

NOTE on scope: visual_designer.py is intentionally untouched (prompt-only demo
artifacts there keep their static prompts), so the marker-leakage assertions
below exclude assets with origin_agent == "visual_designer".
"""
import asyncio
import os
import tempfile

# Isolate test DB BEFORE importing the app (module-level Store reads env).
os.environ["CAMPAIGN_DB"] = os.path.join(tempfile.mkdtemp(), "test_brief_aware.db")

import pytest  # noqa: E402

from backend.agents.demo_scaffold import VEDAGLOW_MARKERS  # noqa: E402
from backend.observability.demo_events import demo_run_campaign  # noqa: E402

DHARTIJEEV_BRIEF = {
    "product_name": "DhartiJeev Bio-Fertilizer",
    "description": (
        "Organic bio-fertilizer with living microbes that rebuild soil health "
        "for smallholder farmers. Affordable, made in Maharashtra."
    ),
    "target_audience": "Smallholder farmers across India",
    "tone_hints": "earthy, honest, hopeful",
    "launch_window": "2026-11-01",
}

VEDAGLOW_BRIEF = {
    "product_name": "VedaGlow Kumkumadi Face Oil",
    "description": "Ayurvedic luxury kumkumadi face oil for radiant skin, D2C launch",
    "target_audience": "Women 25-44, premium skincare buyers",
    "tone_hints": "calm, ritualistic, luxurious",
    "launch_window": "2026-10-20",
}


def _isolate_settings(monkeypatch, tmp_path):
    """Force demo mode: no vault keys, no env keys (mirrors test_demo_run.py)."""
    import backend.config as cfg_mod

    fake = str(tmp_path / "settings.json")
    monkeypatch.setattr(cfg_mod, "_SETTINGS_PATH", fake)
    monkeypatch.setattr(cfg_mod, "_SETTINGS_DIR", str(tmp_path))
    for var in ("LLM_API_KEY", "AGNES_API_KEY", "HF_TOKEN", "TAVILY_API_KEY"):
        monkeypatch.delenv(var, raising=False)


def _run_real(brief):
    import importlib

    async def go():
        mod = importlib.import_module("backend.orchestrator.runner")
        events = [e async for e in mod.run_campaign(brief)]
        return events

    return asyncio.run(go())


def _strings(o):
    if isinstance(o, str):
        yield o
    elif isinstance(o, dict):
        for v in o.values():
            yield from _strings(v)
    elif isinstance(o, list):
        for v in o:
            yield from _strings(v)


def _snapshot_of(events):
    final = [e for e in events if e["type"] == "run_completed"]
    assert final, "expected a run_completed event"
    return final[-1]["data"]["snapshot"]


def _covered_text(snapshot) -> str:
    """All user-visible demo text EXCEPT visual_designer prompt artifacts."""
    parts: list[str] = []
    for a in snapshot.get("assets", []) + snapshot.get("asset_history", []):
        if a.get("origin_agent") == "visual_designer":
            continue
        parts.extend(_strings(a.get("content", {})))
    parts.extend(_strings(snapshot.get("brand_voice", {})))
    parts.extend(_strings(snapshot.get("market_snapshot", {})))
    parts.extend(_strings((snapshot.get("package") or {})))
    for n in (snapshot.get("keyword_network") or {}).get("nodes", []):
        parts.append(str(n.get("label", "")))
    return " ".join(parts)


# ------------------------------------------------- real runner, agri brief
def test_agri_brief_no_vedaglow_leakage(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    events = _run_real(DHARTIJEEV_BRIEF)
    blob = _covered_text(_snapshot_of(events)).lower()
    leaks = [m for m in VEDAGLOW_MARKERS if m in blob]
    assert not leaks, f"VedaGlow markers leaked into DhartiJeev run: {leaks}"


def test_agri_brief_product_woven_across_assets(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    snap = _snapshot_of(_run_real(DHARTIJEEV_BRIEF))
    by_id = {a["id"]: a for a in snap["assets"] if a.get("origin_agent") != "visual_designer"}
    for aid in ("video_concept_1", "video_concept_2", "instagram_post",
                "linkedin_post", "whatsapp_notification", "blog_article"):
        text = " ".join(_strings(by_id[aid]["content"])).lower()
        assert "dhartijeev" in text, f"{aid} never mentions the product"
    brand_text = " ".join(_strings(snap["brand_voice"])).lower()
    assert "dhartijeev" in brand_text, "brand voice never mentions the product"
    market_text = " ".join(_strings(snap["market_snapshot"])).lower()
    assert "dhartijeev" in market_text or "bio-fertilizer" in market_text.replace("-", ""), \
        "market snapshot ignores the brief's product"


def test_demo_event_shapes_and_modes_unchanged(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    events = _run_real(DHARTIJEEV_BRIEF)
    assert all(e.get("mode") == "demo" for e in events), "every event must be demo-badged"
    types = {e["type"] for e in events}
    for required in ("run_started", "node_started", "llm_called", "node_completed",
                     "artifact_written", "critique_scored", "deterministic_computed",
                     "run_completed"):
        assert required in types, f"missing event type {required}"
    snap = _snapshot_of(events)
    assert snap["assets"], "snapshot must carry assets"
    assert snap["keyword_network"]["nodes"], "snapshot must carry keyword network"
    assert {r["region"] for r in snap["timing_grid"]} == {"IN", "US"}
    assert snap["status"] == "completed"


def test_critic_revise_then_approve_arc(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    events = _run_real(DHARTIJEEV_BRIEF)
    scored = [(e["data"].get("asset_id"), e["data"].get("version"),
               e["data"].get("verdict"))
              for e in events if e["type"] == "critique_scored"]
    wa = [(v, ver) for aid, v, ver in scored if aid == "whatsapp_notification"]
    assert (1, "revise") in wa, f"WhatsApp v1 must be rejected, got {wa}"
    assert (2, "approve") in wa, f"WhatsApp v2 must be approved, got {wa}"
    others = {(aid, ver) for aid, v, ver in scored if aid != "whatsapp_notification"}
    assert all(ver == "approve" for _, ver in others), \
        f"only WhatsApp should revise on first pass: {others}"


# ------------------------------------------------- VedaGlow flagship parity
def test_vedaglow_brief_keeps_classic_outputs(monkeypatch, tmp_path):
    _isolate_settings(monkeypatch, tmp_path)
    snap = _snapshot_of(_run_real(VEDAGLOW_BRIEF))
    by_id = {a["id"]: a for a in snap["assets"]}
    ig = " ".join(_strings(by_id["instagram_post"]["content"]))
    assert "VedaGlow" in ig, "flagship Instagram copy changed"
    blog = by_id["blog_article"]["content"]
    assert any("kumkumadi" in k for k in blog.get("keywords", [])), \
        "flagship blog keywords changed"
    wa_v1 = next(a for a in snap["asset_history"]
                 if a["id"] == "whatsapp_notification" and a["version"] == 1)
    assert "FLASH SALE" in wa_v1["content"]["text"], "flagship WhatsApp v1 changed"


# ------------------------------------------------- fallback event sequence
def test_fallback_demo_events_brief_aware():
    async def collect(brief):
        return [e async for e in demo_run_campaign(brief)]

    events = asyncio.run(collect(DHARTIJEEV_BRIEF))
    assert all(e.get("mode") == "demo" for e in events)
    blob_parts: list[str] = []
    for e in events:
        blob_parts.extend(_strings(e.get("data", {})))
    blob = " ".join(blob_parts).lower()
    leaks = [m for m in VEDAGLOW_MARKERS if m in blob]
    assert not leaks, f"fallback leaked markers: {leaks}"
    assert blob.count("dhartijeev") > 5, "fallback ignores the brief's product"
    verdicts = [(e["data"].get("asset_id"), e["data"].get("verdict"))
                for e in events if e["type"] == "critique_scored"]
    assert ("asset_wa_1", "revise") in verdicts
    assert ("asset_wa_1", "approve") in verdicts


def test_fallback_demo_events_vedaglow_classic():
    async def collect(brief):
        return [e async for e in demo_run_campaign(brief)]

    events = asyncio.run(collect(VEDAGLOW_BRIEF))
    parts: list[str] = []
    for e in events:
        parts.extend(_strings(e.get("data", {})))
    blob = " ".join(parts)
    assert "VedaGlow Kumkumadi Oil" in blob, "fallback flagship content changed"
    assert "kumkumadi" in blob.lower()

"""Standalone VedaGlow demo event sequence.

TEMPORARY SCAFFOLDING — used in two cases:
  1. The API falls back to it when backend.orchestrator.runner is not yet
     importable (the agents/graph agent is building the real orchestrator in
     parallel). The real runner takes precedence the moment it lands.
  2. The test-suite exercises the full API path against it.

Every event carries mode="demo" and follows the shared event schema:
{type, run_id, ts, node?, mode, data}. run_id/ts/mode are backfilled by the
API layer if missing. The deterministic payloads below are produced by the
REAL deterministic engines (keywords.py / timing.py), so the demo exercises
genuine algorithmic output.
"""
from __future__ import annotations

from typing import AsyncIterator

from backend.db.store import utcnow
from backend.deterministic.keywords import build_keyword_network
from backend.deterministic.timing import build_timing_grid
from backend.agents import demo_scaffold as _scaffold

DEMO_KEYWORDS = [
    "kumkumadi oil",
    "kumkumadi face oil benefits",
    "kumkumadi oil for pigmentation",
    "ayurvedic skincare",
    "ayurvedic face oil",
    "saffron skincare",
    "saffron face oil benefits",
    "natural glow serum",
    "clean beauty India",
    "luxury ayurveda",
    "ayurvedic night ritual",
    "Diwali skincare ritual",
    "pigmentation ayurvedic remedy",
    "chemical-free face oil",
]
DEMO_TREND_TERMS = ["Diwali 2026", "clean beauty", "skinimalism", "Black Friday skincare"]

BRAND_DOC = {
    "id": "brand_v1",
    "persona": "The wise friend who knows ancient secrets — calm, assured, never shouty.",
    "tone_sliders": {"calm": 0.9, "luxurious": 0.85, "ritualistic": 0.8,
                     "playful": 0.2, "urgent": 0.05},
    "vocabulary": ["ritual", "botanical", "golden", "ancient", "slow beauty",
                   "anoint", "radiance"],
    "taboos": ["HURRY", "LIMITED STOCK!!!", "!!!", "chemical",
               "instant results", "flash sale"],
    "example_lines": [
        "Your evening ritual awaits.",
        "Twelve botanicals. One golden drop.",
    ],
}

MARKET_SNAPSHOT = {
    "id": "ms_1",
    "trending_topics": ["Diwali 2026 gifting", "skinimalism", "clean beauty India"],
    "competitor_angles": ["Forest Essentials festive limited editions",
                          "D2C ayurveda subscription boxes"],
    "cultural_moments": ["Diwali gifting season (Oct-Nov, IN)",
                         "Black Friday skincare rush (Nov 27, US)"],
}


def _pack_vedaglow() -> dict:
    """Original hardcoded VedaGlow demo content (byte-identical to the old scaffold)."""
    return {
        "keywords": DEMO_KEYWORDS,
        "trend_terms": DEMO_TREND_TERMS,
        "brand_doc": BRAND_DOC,
        "market_snapshot": MARKET_SNAPSHOT,
        "assets": _assets_v1(),
        "wa_v2": ("Your evening ritual awaits 🌙\n\nVedaGlow Kumkumadi "
                  "Oil — twelve Ayurvedic botanicals, one golden "
                  "drop at a time. Begin tonight: [link]"),
        "ig_variants": [
            ("IN",
             "Diwali glow isn't bought — it's ritualised. 🪔\n\nTwelve Ayurvedic "
             "botanicals, slow-infused with saffron. One golden drop, every evening.\n\n"
             "#VedaGlow #KumkumadiRitual #DiwaliGlow",
             ["Festival framing (Diwali)", "WhatsApp-forwardable caption length",
              "INR pricing cue in visual"]),
            ("US",
             "Your skin remembers rituals your calendar forgot. 🌙\n\nA 3,000-year-old "
             "Ayurvedic facial oil — saffron, sandalwood, twelve botanicals. "
             "Clean, vegan, dermatologist reviewed.\n\n#VedaGlow #CleanBeauty #Skinimalism",
             ["Clinical-trust framing ('dermatologist reviewed')",
              "Vegan/clean-beauty vocabulary", "USD pricing cue in visual"]),
        ],
    }


def _pack_generated(brief: dict) -> dict:
    """Brief-aware demo content rendered by the deterministic scaffold."""
    brand = {"id": "brand_v1", **_scaffold.brand_voice(brief)}
    market = {"id": "ms_1", **_scaffold.market_snapshot(brief)}
    vc = _scaffold.video_concepts(brief)["concepts"]
    sp = _scaffold.social_posts(brief)
    bp = _scaffold.blog_package(brief)
    keywords, trend_terms = _scaffold.keyword_terms(brief)
    product = (brief or {}).get("product_name", "the product")
    assets = [
        {"id": "asset_video_1", "type": "video_concept", "version": 1,
         "region": "global", "status": "draft", "content": vc[0]},
        {"id": "asset_video_2", "type": "video_concept", "version": 1,
         "region": "global", "status": "draft", "content": vc[1]},
        {"id": "asset_ig_1", "type": "instagram_post", "version": 1,
         "region": "global", "status": "draft",
         "content": {
             "caption": sp["instagram_post"],
             "visual_note": f"Flat-lay: {product} hero shot, warm natural light"}},
        {"id": "asset_li_1", "type": "linkedin_post", "version": 1,
         "region": "global", "status": "draft",
         "content": {"text": sp["linkedin_post"]}},
        {"id": "asset_wa_1", "type": "whatsapp_notification", "version": 1,
         "region": "global", "status": "draft",
         "content": {"text": sp["whatsapp_notification"]}},
        {"id": "asset_blog_1", "type": "blog_article", "version": 1,
         "region": "global", "status": "draft",
         "content": {"title": bp["blog_article"]["title"],
                     "body": bp["blog_article"]["body"],
                     "keywords": bp["keywords"][:8]}},
    ]
    ig_caption = sp["instagram_post"]
    return {
        "keywords": keywords,
        "trend_terms": trend_terms,
        "brand_doc": brand,
        "market_snapshot": market,
        "assets": assets,
        "wa_v2": _scaffold.social_post_revisions(brief)["whatsapp_notification"],
        "ig_variants": [
            ("IN",
             ig_caption + "\n\n🪔 Festive-season framing — gift the ritual, not just the product.",
             ["Festival framing (Diwali)", "WhatsApp-forwardable caption length",
              "INR pricing cue in visual"]),
            ("US",
             ig_caption + "\n\n🍂 Holiday-season framing for Nov–Dec gifting.",
             ["Holiday-season framing", "Platform-native CTA",
              "USD pricing cue in visual"]),
        ],
    }


def _pack_for(brief: dict | None) -> dict:
    """VedaGlow briefs keep the classic hardcoded set; everything else is generated."""
    if _scaffold.is_vedaglow_brief(brief):
        return _pack_vedaglow()
    return _pack_generated(brief or {})


def _assets_v1() -> list[dict]:
    return [
        {"id": "asset_video_1", "type": "video_concept", "version": 1,
         "region": "global", "status": "draft",
         "content": {
             "title": "The Ritual",
             "logline": "A 45-second luxury film: macro shots of golden oil, "
                        "a brass diya, and slow hands — Ayurveda as meditation.",
             "shots": ["Extreme macro: oil drop falling in slow motion",
                       "Hands warming oil between palms, temple-like calm",
                       "Diya flame reflected in the glass bottle"],
             "mood": "serene, golden, unhurried",
             "vo_beats": ["For 3,000 years, beauty began with ritual.",
                           "Twelve botanicals. One golden drop.",
                           "VedaGlow Kumkumadi Oil."]}},
        {"id": "asset_video_2", "type": "video_concept", "version": 1,
         "region": "global", "status": "draft",
         "content": {
             "title": "Golden Hour Skin",
             "logline": "UGC-style morning routine: a creator applies the oil "
                        "at golden hour, no filters, skin doing the talking.",
             "shots": ["Bathroom shelf, morning light",
                       "Dropper close-up, genuine first reaction",
                       "Before/after in natural light, 7 days apart"],
             "mood": "authentic, warm, relatable",
             "vo_beats": ["Day 1 vs day 7. No filter.",
                           "My grandmother was right about kumkumadi."]}},
        {"id": "asset_ig_1", "type": "instagram_post", "version": 1,
         "region": "global", "status": "draft",
         "content": {
             "caption": "Diwali glow isn't bought — it's ritualised. 🪔\n\n"
                        "Twelve Ayurvedic botanicals, slow-infused with saffron. "
                        "One golden drop, every evening.\n\n"
                        "#VedaGlow #KumkumadiRitual #SlowBeauty #DiwaliGlow",
             "visual_note": "Flat-lay: bottle beside marigolds and a diya, warm light"}},
        {"id": "asset_li_1", "type": "linkedin_post", "version": 1,
         "region": "global", "status": "draft",
         "content": {
             "text": "Ayurveda spent 3,000 years perfecting skincare. Modern "
                     "clean beauty spent 10 years rediscovering it.\n\n"
                     "At VedaGlow we're bottling that convergence: a kumkumadi "
                     "formulation rooted in classical texts, validated by "
                     "modern dermatology. Tradition isn't the opposite of "
                     "science — it's the longest clinical trial in history."}},
        {"id": "asset_wa_1", "type": "whatsapp_notification", "version": 1,
         "region": "global", "status": "draft",
         "content": {
             "text": "⚡HURRY! VedaGlow Kumkumadi Oil at 40% OFF — TODAY ONLY! "
                     "Limited stock!!! Click now 👇 [link]"}},
        {"id": "asset_blog_1", "type": "blog_article", "version": 1,
         "region": "global", "status": "draft",
         "content": {
             "title": "The Ancient Science of Kumkumadi: Why Saffron Has Been "
                      "India's Beauty Secret for 3,000 Years",
             "body": "Kumkumadi tailam appears in classical Ayurvedic texts as "
                     "the pre-eminent facial oil... [2,000-word article: the "
                     "saffron harvest, the 12 botanicals, the slow-infusion "
                     "method, and how to build an evening ritual around it.]",
             "keywords": DEMO_KEYWORDS[:8]}},
    ]


def _critique(asset_id: str, version: int, scores: dict, verdict: str,
              feedback: str = "") -> dict:
    return {"type": "critique_scored", "node": "critic", "mode": "demo",
            "ts": utcnow(),
            "data": {"asset_id": asset_id, "version": version,
                     "scores": scores, "verdict": verdict, "feedback": feedback}}


def _approve(asset_id: str, version: int = 1) -> dict:
    return _critique(asset_id, version, {
        "tone_compliance": 88, "claim_accuracy": 92, "cta_presence": 80,
        "platform_fit": 90, "voice_alignment": 86}, "approve")


async def demo_run_campaign(brief: dict) -> AsyncIterator[dict]:
    """Yield a complete, coherent campaign run (demo mode).

    VedaGlow briefs get the classic hardcoded set; every other brief gets
    content rendered from the brief by the deterministic demo scaffold.
    """
    product = (brief or {}).get("product_name", "VedaGlow Kumkumadi Face Oil")
    launch = (brief or {}).get("launch_window") or "2026-10-20"
    pack = _pack_for(brief)

    def ev(etype: str, node: str | None = None, data: dict | None = None) -> dict:
        return {"type": etype, "node": node, "mode": "demo",
                "ts": utcnow(), "data": data or {}}

    yield ev("run_started", data={"brief_summary": product, "mode": "demo"})

    # Phase 1: market intel + brand architect (parallel in the real graph)
    for node, summary, artifact in [
        ("market_intel", "12 trend signals, 2 competitor angles captured",
         {"kind": "market_snapshot", "id": "ms_1", "snapshot": pack["market_snapshot"]}),
        ("brand_architect", "BrandVoiceDoc v1 written — calm/luxurious/ritualistic",
         {"kind": "brand_doc", "id": "brand_v1", "asset": pack["brand_doc"]}),
    ]:
        yield ev("node_started", node)
        yield ev("llm_called", node, {"model": "demo-canned-v1",
                                     "prompt_hash": f"demo:{node}"})
        yield ev("node_completed", node, {"output_summary": summary,
                                          "latency_ms": 120, "mode": "demo"})
        yield ev("artifact_written", data=artifact)

    # Phase 2: content agents (parallel)
    assets = pack["assets"]
    node_of = {"asset_video_1": "video_director", "asset_video_2": "video_director",
               "asset_ig_1": "social_copywriter", "asset_li_1": "social_copywriter",
               "asset_wa_1": "social_copywriter", "asset_blog_1": "seo_strategist"}
    for node in ("video_director", "social_copywriter", "seo_strategist"):
        yield ev("node_started", node)
        yield ev("llm_called", node, {"model": "demo-canned-v1",
                                     "prompt_hash": f"demo:{node}"})
        mine = [a for a in assets if node_of[a["id"]] == node]
        yield ev("node_completed", node,
                 {"output_summary": f"{len(mine)} assets drafted", "latency_ms": 200,
                  "mode": "demo"})
        for a in mine:
            yield ev("artifact_written",
                     data={"kind": "asset", "id": a["id"], "asset": a})

    # Deterministic layer — REAL algorithmic output.
    network = build_keyword_network(pack["keywords"], pack["trend_terms"])
    yield ev("deterministic_computed", "keyword_graph_engine",
             {"node": "keyword_graph_engine",
              "output_summary": f"PageRank over {len(network['nodes'])} terms; "
                                f"top term: {network['nodes'][0]['id']}",
              "output": network})
    grid = build_timing_grid(
        [{"id": a["id"], "type": a["type"]} for a in assets],
        ["IN", "US"], launch)
    yield ev("deterministic_computed", "timing_optimizer",
             {"node": "timing_optimizer",
              "output_summary": f"{len(grid)} slots across IN/US, 30-day grid",
              "output": grid})

    # Phase 3: critic — every asset scored, WhatsApp v1 REJECTED.
    yield ev("node_started", "critic")
    for a in assets:
        if a["id"] == "asset_wa_1":
            yield _critique("asset_wa_1", 1, {
                "tone_compliance": 62, "claim_accuracy": 88, "cta_presence": 70,
                "platform_fit": 75, "voice_alignment": 58}, "revise",
                "Tone violation: aggressive flash-sale urgency ('HURRY', "
                "'TODAY ONLY', '!!!') contradicts the brand voice (calm, "
                "ritualistic, luxurious). WhatsApp is an intimate channel — "
                "rewrite as a personal ritual invitation, no discount shouting.")
        else:
            yield _approve(a["id"], 1)
    yield ev("node_completed", "critic",
             {"output_summary": "5 approved, 1 revise (asset_wa_1)",
              "latency_ms": 150, "mode": "demo"})

    # Redesign loop: origin agent (social_copywriter) revises with critique.
    yield ev("node_started", "social_copywriter",
             {"attempt": 2, "redesign_of": "asset_wa_1"})
    wa2 = dict(assets[4])
    wa2["version"] = 2
    wa2["status"] = "draft"
    wa2["content"] = {"text": pack["wa_v2"]}
    yield ev("artifact_written",
             data={"kind": "asset", "id": "asset_wa_1", "asset": wa2})
    yield ev("node_started", "critic")
    yield _critique("asset_wa_1", 2, {
        "tone_compliance": 91, "claim_accuracy": 90, "cta_presence": 85,
        "platform_fit": 92, "voice_alignment": 89}, "approve",
        "Ritual framing restored; urgency removed. Approved.")
    yield ev("node_completed", "critic",
             {"output_summary": "asset_wa_1 v2 approved", "latency_ms": 90,
              "mode": "demo"})

    # Phase 4: localization (IN + US) for the hero Instagram asset.
    yield ev("node_started", "localization_specialist")
    yield ev("llm_called", "localization_specialist",
             {"model": "demo-canned-v1", "prompt_hash": "demo:localization_specialist"})
    ig = next(a for a in assets if a["id"] == "asset_ig_1")
    for region, caption, adaptations in pack["ig_variants"]:
        loc = {"id": f"asset_ig_1_{region}", "type": "instagram_post",
               "version": 1, "region": region, "status": "localized",
               "source_asset_id": "asset_ig_1",
               "content": {"caption": caption}, "adaptations": adaptations}
        yield ev("artifact_written",
                 data={"kind": "localized_asset", "id": loc["id"], "asset": loc})
    yield ev("node_completed", "localization_specialist",
             {"output_summary": "IN + US variants of asset_ig_1", "latency_ms": 110,
              "mode": "demo"})

    # Phase 5: account manager compiles the package.
    yield ev("node_started", "account_manager")
    final_assets = [a for a in assets if a["id"] != "asset_wa_1"] + [wa2]
    snapshot = {
        "brief": brief,
        "assets": final_assets,
        "critiques": [
            {"asset_id": "asset_wa_1", "version": 1, "verdict": "revise",
             "scores": {"tone_compliance": 62, "voice_alignment": 58}},
            {"asset_id": "asset_wa_1", "version": 2, "verdict": "approve"},
        ],
        "keyword_network": network,
        "timing_grid": grid,
        "escalations": [],
        "status": "completed",
    }
    yield ev("artifact_written",
             data={"kind": "campaign_package", "id": "pkg_1"})
    yield ev("node_completed", "account_manager",
             {"output_summary": "client package compiled: 6 assets, 2 regions",
              "latency_ms": 60, "mode": "demo"})
    yield ev("run_completed", data={"snapshot": snapshot})

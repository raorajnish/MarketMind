"""Pydantic state schema for the campaign orchestration graph.

The graph itself runs on GraphState (a Pydantic model with Annotated reducers so
parallel nodes can merge their writes). Domain objects (Brief, Asset, Critique)
are Pydantic models used for validation at the boundaries and in snapshots.

See docs/agents.md §2 for the full schema rationale.
"""
from __future__ import annotations

import operator
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

AssetStatus = Literal["draft", "approved", "rejected", "escalated"]
Verdict = Literal["approve", "revise", "escalate"]
Region = Literal["IN", "US"]


class CompanyProfile(BaseModel):
    name: str = Field(default="", max_length=150)
    website: str = Field(default="", max_length=500)
    description: str = Field(default="", max_length=2000)
    audience: str = Field(default="", max_length=500)
    brand_voice: str = Field(default="", max_length=1000)
    guardrails: str = Field(default="", max_length=1000)


class Brief(BaseModel):
    product_name: str
    description: str
    target_audience: str = ""
    tone_hints: str = ""
    launch_window: str = ""  # YYYY-MM-DD
    video_duration: int = 15  # 5 | 10 | 15 seconds -> 1 | 2 | 3 scenes
    # Optional reference product image (attached at brief start). The API
    # layer resolves uploads into reference_image_path; the runner must not
    # drop these fields when re-validating (they drive visual_designer
    # img2img and video_producer's showcase first-frame).
    reference_image_url: str = ""
    reference_image_ref: str = ""
    reference_image_path: str = ""
    company_profile: CompanyProfile | None = None
    rerun_of: str | None = None


class Asset(BaseModel):
    id: str
    type: str  # video_concept | instagram_post | linkedin_post | whatsapp_notification | blog_article
    version: int = 1
    content: dict[str, Any] = Field(default_factory=dict)
    status: AssetStatus = "draft"
    origin_agent: str = ""
    region: Region | None = None
    source_asset_id: str | None = None


class Scores(BaseModel):
    tone_compliance: float = 0.0
    claim_accuracy: float = 0.0
    cta_presence: float = 0.0
    platform_fit: float = 0.0
    voice_alignment: float = 0.0


class Critique(BaseModel):
    asset_id: str
    version: int
    scores: Scores
    overall: float
    verdict: Verdict
    feedback: str


def _merge_assets(old: list, new: list) -> list:
    """Append asset dicts, deduped by (id, version) — last write wins."""
    by_key: dict = {}
    order: list = []
    for a in list(old or []) + list(new or []):
        key = (a.get("id"), a.get("version")) if isinstance(a, dict) else (a.id, a.version)
        if key not in by_key:
            order.append(key)
        by_key[key] = a
    return [by_key[k] for k in order]


def _merge_dict(old: dict, new: dict) -> dict:
    return {**(old or {}), **(new or {})}


def _replace(_old, new):
    return new


class GraphState(BaseModel):
    """LangGraph state. Nodes return partial dicts; reducers merge parallel writes."""

    run_id: str
    brief: dict[str, Any]
    market_snapshot: dict[str, Any] | None = None
    brand_voice: dict[str, Any] | None = None
    assets: Annotated[list, _merge_assets] = Field(default_factory=list)
    critiques: Annotated[list, operator.add] = Field(default_factory=list)
    attempts: Annotated[dict, _merge_dict] = Field(default_factory=dict)
    keyword_network: dict[str, Any] | None = None
    timing_grid: list | None = None
    phase: str = "initial"  # initial | redesign
    redesign_targets: Annotated[list, _replace] = Field(default_factory=list)
    redesign_plan: dict[str, Any] | None = None
    package: dict[str, Any] | None = None

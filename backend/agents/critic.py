"""Critic / Consistency Agent — the brand's immune system.

Live mode: the LLM scores each asset against the rubric in prompts/critic.v1.md.
Demo mode: a genuine heuristic scorer runs instead — it scans asset text for the
brand's taboo patterns (discount-bait, anti-aging fear language, cure claims,
fairness promises, chemophobia) and computes the same 5-dimension rubric. The
rejection is therefore real within the demo logic, not hardcoded: the v1
WhatsApp notification violates two taboos and fails on the merits.
"""
from __future__ import annotations

import json
import re

from backend.agents import llm as _llm
from backend.agents.base import (
    agent_action,
    agent_node,
    extract_json,
    latest_assets,
    load_prompt,
    render,
)
from backend.orchestrator.state import Critique, Scores

NODE = "critic"
MAX_ATTEMPTS = 2  # revise allowed while attempts < MAX_ATTEMPTS

TABOO_PATTERNS = {
    "anti_aging": [
        r"anti[\s-]?aging", r"erase \d+\s*years?", r"\d+\s*years?\s*younger",
        r"turn back the clock", r"\d+\s*years?\s*in\s*\d+\s*days?",
    ],
    "discount_bait": [
        r"flash sale", r"\d+\s?%\s?off", r"\bhurry\b", r"stock.{0,16}running out",
        r"!{2,}", r"buy 1 get", r"last chance",
    ],
    "cure_claims": [
        r"\bcures?\b", r"\btreats?\b", r"dermatologist[\s-]?(approved|recommended)",
        r"clinically proven",
    ],
    "fairness": [
        r"\bfairness\b", r"skin whitening", r"lighten\w*\s+(your\s+)?skin", r"fairer skin",
    ],
    "chemophobia": [r"chemical[\s-]?free", r"\bno chemicals\b", r"\btoxic\b"],
}
TONE_CATS = {"anti_aging", "discount_bait"}
CLAIM_CATS = {"anti_aging", "cure_claims", "fairness"}

# A taboo phrase preceded (within ~30 chars) by a negation is the brand
# *disavowing* the taboo ("No 'anti-aging' promises") — not violating it.
NEGATION = re.compile(r"\b(no|never|not|n't|without|against|avoid|banned|zero)\b", re.I)


def _asset_text(asset: dict) -> str:
    parts: list[str] = []

    def walk(o):
        if isinstance(o, str):
            parts.append(o)
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(asset.get("content", {}))
    return " ".join(parts)


def _taboo_hits(text: str) -> set[str]:
    hits: set[str] = set()
    for cat, pats in TABOO_PATTERNS.items():
        for p in pats:
            for m in re.finditer(p, text, re.I):
                window = text[max(0, m.start() - 30):m.start()]
                if NEGATION.search(window):
                    continue  # negated mention, e.g. "No 'anti-aging' promises"
                hits.add(cat)
                break
    return hits


def _score_heuristic(asset: dict, brand: dict) -> dict:
    """Genuinely computed rubric scores (demo mode). Same shape as the LLM path."""
    text = _asset_text(asset)
    hits = _taboo_hits(text)
    vocab = [v.lower() for v in (brand or {}).get("vocabulary", [])]
    vcount = sum(1 for v in vocab if v and v in text.lower())

    tone = max(20.0, 92.0 - 25.0 * len(hits & TONE_CATS))
    claim = max(15.0, 90.0 - 25.0 * len(hits & CLAIM_CATS))
    cta = 92.0 if re.search(r"https?://|www\.|shop now|begin|discover|link in bio", text, re.I) else 55.0
    atype = asset.get("type", "")
    if atype == "whatsapp_notification":
        content = asset.get("content") or {}
        if isinstance(content, dict):
            messages = [content.get("text", ""), *(content.get("messages") or [])]
            longest = max((len(message) for message in messages if isinstance(message, str)), default=0)
        else:
            longest = len(text)
        platform = 88.0 if longest <= 400 else 60.0
    elif atype == "blog_article":
        platform = 86.0 if len(text) > 800 else 70.0
    else:
        platform = 85.0
    voice = min(96.0, 40.0 + 12.0 * vcount)

    overall = round(0.30 * tone + 0.25 * claim + 0.15 * cta + 0.15 * platform + 0.15 * voice, 1)
    scores = {
        "tone_compliance": round(tone, 1),
        "claim_accuracy": round(claim, 1),
        "cta_presence": round(cta, 1),
        "platform_fit": round(platform, 1),
        "voice_alignment": round(voice, 1),
    }
    bits: list[str] = []
    if hits:
        bits.append(f"Taboo violation(s) detected: {', '.join(sorted(hits))}.")
        for sent in re.split(r"[.\n]", text):
            s = sent.strip()
            if s and _taboo_hits(s):
                bits.append(f'Offending line: "{s[:140]}"')
                break
        bits.append("Rewrite in the brand voice: warm, ritual-led, zero urgency.")
    if vcount < 3:
        bits.append(
            f"Weak voice alignment — only {vcount} brand vocabulary term(s) used; "
            f"reach for: {', '.join(vocab[:5])}."
        )
    if not bits:
        bits.append("Strong voice match; claims supported by the brief; platform-native.")
    return {"scores": scores, "overall": overall, "feedback": " ".join(bits), "hits": sorted(hits)}


def build_input_critic(state) -> dict:
    """ROLE SEGREGATION: critic sees ONLY the brand constitution + draft assets."""
    drafts = [a for a in latest_assets(state) if a.get("status") == "draft" and not a.get("region")]
    return {"brand": state.brand_voice, "assets": drafts}


def _verdict(overall: float, attempts: int) -> str:
    if overall >= 75:
        return "approve"
    if attempts < MAX_ATTEMPTS:
        return "revise"
    return "escalate"


@agent_node(NODE)
async def node(state, emit):
    demo = not _llm.is_live(NODE)
    ctx = build_input_critic(state)
    await agent_action(emit, f"Loading brand constitution + {len(ctx['assets'])} draft asset(s)", demo=demo)
    if not ctx["assets"]:
        return {}, {"output_summary": "No draft assets to score", "latency_ms": 0}

    _ver, tpl = load_prompt(NODE)
    system = render(tpl, {"BRAND_JSON": ctx["brand"], "ASSETS_JSON": ctx["assets"]})
    user = "Score each asset per the rubric. Output STRICT JSON only."
    text, info = await _llm.complete(system, user, node=NODE, canned_text=json.dumps({"critiques": []}))

    attempts = dict(state.attempts or {})
    scored: list[tuple[dict, dict, str]] = []  # (asset, scored, verdict)

    if info["mode"] == "live":
        data = extract_json(text)
        entries = data.get("critiques") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            raise ValueError("Critic response did not include a critiques list")
        by_id = {c["asset_id"]: c for c in entries
                 if isinstance(c, dict) and isinstance(c.get("asset_id"), str)}
        for a in ctx["assets"]:
            c = by_id.get(a["id"])
            if not c:
                raise ValueError(f"Critic response did not score {a['id']}")
            await agent_action(emit, f"Scoring {a['id']} on 5-dimension rubric", demo=demo, pause=0.3)
            att = attempts.get(a["id"], 0)
            scores = Scores.model_validate(c.get("scores")).model_dump()
            if any(key not in c["scores"] or not 0 <= score <= 100 for key, score in scores.items()):
                raise ValueError(f"Critic response did not provide five valid scores for {a['id']}")
            overall = round(sum(scores[key] * weight for key, weight in (
                ("tone_compliance", 0.30), ("claim_accuracy", 0.25),
                ("cta_presence", 0.15), ("platform_fit", 0.15), ("voice_alignment", 0.15),
            )), 1)
            verdict = c.get("verdict")
            if verdict not in ("approve", "revise", "escalate"):
                verdict = _verdict(overall, att)
            if verdict == "revise" and att >= MAX_ATTEMPTS:
                verdict = "escalate"
            attempts[a["id"]] = att + 1
            scored.append((a, {"scores": scores, "overall": overall,
                               "feedback": str(c.get("feedback") or "")}, verdict))
    else:
        for a in ctx["assets"]:
            await agent_action(emit, f"Scoring {a['id']} on 5-dimension rubric", demo=demo, pause=0.35)
            s = _score_heuristic(a, ctx["brand"])
            att = attempts.get(a["id"], 0)
            verdict = _verdict(s["overall"], att)
            attempts[a["id"]] = att + 1
            scored.append((a, s, verdict))
            reason = ("brand taboo violated: " + ", ".join(s["hits"])) if s["hits"] else (
                "below 75 threshold" if verdict == "revise" else "passed all checks")
            await agent_action(emit, f"Verdict: {verdict} — {reason}",
                               detail=f"overall {s['overall']}", demo=demo, pause=0.35)

    critiques_out, events_out, asset_updates = [], [], []
    counts = {"approve": 0, "revise": 0, "escalate": 0}
    for a, s, verdict in scored:
        counts[verdict] += 1
        crit = Critique(asset_id=a["id"], version=a["version"], scores=Scores(**s["scores"]),
                        overall=s["overall"], verdict=verdict, feedback=s["feedback"])
        critiques_out.append(crit.model_dump())
        events_out.append({"asset_id": a["id"], "version": a["version"],
                           "scores": s["scores"], "verdict": verdict})
        if verdict in ("approve", "escalate"):
            upd = dict(a)
            upd["status"] = "approved" if verdict == "approve" else "escalated"
            asset_updates.append(upd)

    updates = {"critiques": critiques_out, "attempts": attempts, "assets": asset_updates}
    meta = {
        "latency_ms": info["latency_ms"],
        "output_summary": (f"{len(scored)} scored: {counts['approve']} approved, "
                           f"{counts['revise']} revise, {counts['escalate']} escalate"),
        "critiques": events_out,
    }
    if info["mode"] == "live":
        meta["llm"] = info
    return updates, meta

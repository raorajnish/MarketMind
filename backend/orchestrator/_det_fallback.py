"""Fallback deterministic engines (pure Python, zero LLM).

The real engines live in backend.deterministic (owned by the API/DB agent).
These fallbacks implement the same function signatures so the brain verifies
standalone; the adapter prefers backend.deterministic when importable.

- build_keyword_network: co-occurrence graph + PageRank power iteration
  (PR(u) = (1-d)/N + d * Σ PR(v)/L(v), d=0.85).
- build_timing_grid: platform × daypart weight tables → greedy 30-day assignment,
  region-aware (Diwali window for IN, Black Friday week for US).
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from backend.deterministic import normalize_terms

DAMPING = 0.85


def _tokens(t: str) -> set[str]:
    return set(re.findall(r"[a-z]+", t.lower()))


def build_keyword_network(keywords: list[object], trend_terms: list[object]) -> dict:
    terms = normalize_terms([*(keywords or []), *(trend_terms or [])])
    toks = {t: _tokens(t) for t in terms}
    edges: list[dict] = []
    for i, a in enumerate(terms):
        for b in terms[i + 1:]:
            w = len(toks[a] & toks[b])
            if w:
                edges.append({"source": a, "target": b, "weight": w})

    n = len(terms)
    adj = {t: [] for t in terms}
    for e in edges:
        adj[e["source"]].append((e["target"], e["weight"]))
        adj[e["target"]].append((e["source"], e["weight"]))
    out_w = {t: sum(w for _, w in adj[t]) for t in terms}

    pr = {t: 1.0 / n for t in terms} if n else {}
    for _ in range(50):  # power iteration of the PageRank formula
        nxt = {}
        for u in terms:
            s = 0.0
            for v, w in adj[u]:
                s += pr[v] * w / out_w[v] if out_w[v] > 0 else pr[v] / n
            nxt[u] = (1 - DAMPING) / n + DAMPING * s
        pr = nxt

    return {
        "nodes": [{"id": t, "label": t} for t in terms],
        "edges": edges,
        "pagerank": {t: round(v, 6) for t, v in pr.items()},
        "algorithm": "pagerank",
        "damping": DAMPING,
        "llm_free": True,
    }


PLATFORM = {
    "instagram": {
        "base": 0.90, "slots": ["evening (7–10pm)"], "types": {"video_concept", "instagram_post"},
        "weekday_boost": {"Fri": 0.06, "Sat": 0.10, "Sun": 0.08},
    },
    "whatsapp": {
        "base": 0.85, "slots": ["morning (9–11am)"], "types": {"whatsapp_notification"},
        "weekday_boost": {"Sat": 0.05, "Sun": 0.05},
    },
    "linkedin": {
        "base": 0.75, "slots": ["morning (9–11am)"], "types": {"linkedin_post"},
        "weekday_boost": {"Tue": 0.08, "Wed": 0.08, "Thu": 0.06},
    },
    "blog": {
        "base": 0.70, "slots": ["morning (8–10am)"], "types": {"blog_article"},
        "weekday_boost": {"Tue": 0.05, "Wed": 0.05},
    },
}
REGION_PLATFORMS = {
    "IN": ["instagram", "whatsapp", "blog"],
    "US": ["instagram", "linkedin", "blog"],
}


def _cultural_boost(region: str, d: date) -> tuple[float, str]:
    if region == "IN" and abs((d - date(2026, 10, 20)).days) <= 14:
        return 0.25, "Diwali window"
    if region == "US" and abs((d - date(2026, 11, 27)).days) <= 7:
        return 0.25, "Black Friday week"
    return 0.0, ""


def build_timing_grid(assets: list[dict], regions: list[str], launch_window: str) -> list[dict]:
    try:
        start = date.fromisoformat(launch_window) if launch_window else date.today()
    except ValueError:
        start = date.today()
    days = [start + timedelta(days=i) for i in range(30)]
    taken: set[tuple[str, str]] = set()
    order = {"video_concept": 0, "instagram_post": 1, "linkedin_post": 1,
             "whatsapp_notification": 2, "blog_article": 3}
    sched = sorted(
        [a for a in (assets or []) if not a.get("region")],
        key=lambda a: order.get(a.get("type"), 9),
    )
    rows: list[dict] = []
    for a in sched:
        for region in regions:
            plats = [p for p in REGION_PLATFORMS.get(region, []) if a.get("type") in PLATFORM[p]["types"]]
            best = None
            for p in plats:
                cfg = PLATFORM[p]
                for d in days:
                    key = (d.isoformat(), p)
                    if key in taken:
                        continue
                    w = cfg["base"] + cfg["weekday_boost"].get(d.strftime("%a"), 0.0)
                    cb, reason = _cultural_boost(region, d)
                    w += cb
                    if best is None or w > best[0]:
                        best = (w, d, p, cfg["slots"][0], reason)
            if best:
                w, d, p, slot, reason = best
                taken.add((d.isoformat(), p))
                rationale = f"{p.title()} {slot} — base {PLATFORM[p]['base']:.2f}"
                if reason:
                    rationale += f" + {reason}"
                rationale += f" (w={w:.2f})"
                rows.append({
                    "date": d.isoformat(), "region": region, "platform": p,
                    "asset_id": a["id"], "slot": slot,
                    "weight": round(w, 3), "rationale": rationale,
                })
    rows.sort(key=lambda r: (r["date"], r["region"]))
    return rows

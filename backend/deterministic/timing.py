"""Deterministic campaign timing optimizer — PURE, zero LLM.

Produces a hardcoded 30-day publishing grid from platform-specific weight
models. For each (day x platform x daypart) slot a weight is computed from:

    weight = base(platform, daypart)
           x weekday_factor(platform, weekday)
           x region_factor(region, platform)
           x festival_boost(region, date)

Assets are greedily assigned to their highest-weight free slot
(one asset per platform per day per region). Region-aware:
IN leans WhatsApp + festival (Diwali) timing, US leans LinkedIn/Blog +
Black Friday timing.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

PLATFORMS = ("Instagram", "LinkedIn", "WhatsApp", "Blog")
DAYparts = ("morning", "afternoon", "evening")

# Base engagement weight per platform x daypart (0..1).
_BASE_WEIGHTS: dict[str, dict[str, float]] = {
    "Instagram": {"morning": 0.50, "afternoon": 0.70, "evening": 1.00},
    "LinkedIn": {"morning": 0.90, "afternoon": 0.80, "evening": 0.40},
    "WhatsApp": {"morning": 0.85, "afternoon": 0.70, "evening": 0.60},
    "Blog": {"morning": 0.80, "afternoon": 0.50, "evening": 0.40},
}

# Weekend multipliers per platform.
_WEEKEND_MULT: dict[str, float] = {
    "Instagram": 1.10,
    "LinkedIn": 0.50,
    "WhatsApp": 0.95,
    "Blog": 0.70,
}

# Region x platform affinity multipliers.
_REGION_MULT: dict[str, dict[str, float]] = {
    "IN": {"Instagram": 1.10, "LinkedIn": 0.90, "WhatsApp": 1.30, "Blog": 1.00},
    "US": {"Instagram": 1.00, "LinkedIn": 1.15, "WhatsApp": 0.60, "Blog": 1.10},
    "UK": {"Instagram": 1.05, "LinkedIn": 1.15, "WhatsApp": 0.75, "Blog": 1.10},
    "EU": {"Instagram": 1.05, "LinkedIn": 1.10, "WhatsApp": 0.85, "Blog": 1.10},
    "MEA": {"Instagram": 1.15, "LinkedIn": 1.00, "WhatsApp": 1.25, "Blog": 0.95},
    "APAC": {"Instagram": 1.10, "LinkedIn": 1.00, "WhatsApp": 1.15, "Blog": 1.00},
}

# (month, day, name, boost, window_days) cultural moments per region.
_FESTIVALS: dict[str, list[tuple[int, int, str, float, int]]] = {
    "IN": [(11, 8, "Diwali", 1.50, 7), (10, 20, "Dhanteras", 1.30, 5)],
    "US": [(11, 26, "Thanksgiving", 1.20, 4), (11, 27, "Black Friday", 1.50, 7)],
}

_GRID_DAYS = 30


def _platforms_for(asset_type: str) -> list[str]:
    t = (asset_type or "").lower()
    if "video" in t:
        return ["Instagram"]
    if "whatsapp" in t:
        return ["WhatsApp"]
    if "blog" in t:
        return ["Blog"]
    if "linkedin" in t:
        return ["LinkedIn"]
    if "instagram" in t or "social" in t or "post" in t:
        return ["Instagram", "LinkedIn"]
    return ["Instagram"]


def _festival_boost(region: str, day: date) -> tuple[float, str | None]:
    for month, fday, name, boost, window in _FESTIVALS.get(region, []):
        try:
            fest = date(day.year, month, fday)
        except ValueError:
            continue
        if abs((day - fest).days) <= window:
            return boost, name
    return 1.0, None


def _best_daypart(platform: str) -> str:
    weights = _BASE_WEIGHTS[platform]
    return max(weights, key=lambda dp: weights[dp])


def _slot_weight(platform: str, region: str, day: date) -> tuple[float, str]:
    daypart = _best_daypart(platform)
    w = _BASE_WEIGHTS[platform][daypart]
    notes: list[str] = []
    if day.weekday() >= 5:  # weekend
        w *= _WEEKEND_MULT[platform]
        notes.append("weekend")
    w *= _REGION_MULT.get(region, {}).get(platform, 1.0)
    boost, fest = _festival_boost(region, day)
    if boost > 1.0:
        w *= boost
        notes.append(f"{fest} window")
    return round(w, 3), daypart


def _parse_launch(launch_window: str | None) -> date:
    if launch_window:
        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y"):
            try:
                return datetime.strptime(launch_window.strip(), fmt).date()
            except (ValueError, AttributeError):
                continue
    return date.today()


def build_timing_grid(
    assets: list[dict], regions: list[str], launch_window: str | None
) -> list[dict]:
    """Return [{date, region, platform, asset_id, slot, weight, rationale}].

    assets: [{id, type, ...}] — type drives platform eligibility.
    regions: e.g. ["IN", "US"]. launch_window: ISO date string.
    """
    regions = [r for r in (regions or ["IN"]) if r]
    start = _parse_launch(launch_window)
    days = [start + timedelta(days=i) for i in range(_GRID_DAYS)]

    candidates: list[tuple[float, dict]] = []
    for asset in assets or []:
        asset_id = asset.get("id", "asset_unknown")
        for region in regions:
            for platform in _platforms_for(asset.get("type", "")):
                weight, daypart = 0.0, _best_daypart(platform)
                for day in days:
                    weight, daypart = _slot_weight(platform, region, day)
                    _boost, fest = _festival_boost(region, day)
                    rationale = f"{platform} {daypart} slot — peak engagement window"
                    if day.weekday() >= 5:
                        rationale += "; weekend"
                    if fest:
                        rationale += f"; {fest} window boost ({region})"
                    mult = _REGION_MULT.get(region, {}).get(platform, 1.0)
                    if mult != 1.0:
                        rationale += f"; {region} affinity x{mult}"
                    candidates.append((
                        weight,
                        {
                            "date": day.isoformat(),
                            "region": region,
                            "platform": platform,
                            "asset_id": asset_id,
                            "slot": daypart,
                            "weight": weight,
                            "rationale": rationale,
                        },
                    ))

    # Greedy: highest weight first, one asset per (date, region, platform).
    candidates.sort(key=lambda c: c[0], reverse=True)
    taken: set[tuple[str, str, str]] = set()
    placed_assets: set[tuple[str, str]] = set()  # (asset_id, region) placed once
    grid: list[dict] = []
    for weight, row in candidates:
        key = (row["date"], row["region"], row["platform"])
        areg = (row["asset_id"], row["region"])
        if key in taken or areg in placed_assets:
            continue
        taken.add(key)
        placed_assets.add(areg)
        grid.append(row)

    grid.sort(key=lambda r: (r["region"], r["date"], r["platform"]))
    return grid

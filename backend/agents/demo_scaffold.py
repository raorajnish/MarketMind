"""Brief-aware demo scaffold — deterministic canned content generator (zero LLM).

Demo mode (no API keys) used to serve one static VedaGlow-flavored canned set
no matter the brief. This module renders the full canned set FROM the brief,
deterministically (stdlib only — no LLM, no network, no randomness):

  market_snapshot(brief)          -> market_intel's canned shape
  brand_voice(brief)              -> brand_architect's canned shape
  video_concepts(brief)           -> video_director's canned shape {"concepts": [...]}
  video_concept_revisions(brief)  -> {"<asset_id>": <full concept>} per-asset revisions
  social_posts(brief)             -> social_copywriter's canned shape (v1)
  social_post_revisions(brief)    -> {"whatsapp_notification": <v2 text>}
  blog_package(brief)             -> seo_strategist's canned shape
  keyword_terms(brief)            -> (keywords, trend_terms) for the keyword network

VedaGlow briefs return the ORIGINAL hardcoded constants verbatim (exact parity
with the pre-scaffold demo). Every other brief gets generated copy woven from
its own product_name / description / target_audience / tone_hints — no
VedaGlow marker words unless the brief itself contains them.

Critic-arc contract (the demo critic is heuristic — see critic.py):
  * the v1 WhatsApp notification DELIBERATELY violates discount-bait,
    anti-aging and cure-claim taboos, scoring < 75 on the merits -> revise
  * every other asset is clean, CTA-bearing and vocabulary-rich -> >= 75
  * the v2 WhatsApp revision is clean and short -> >= 75 -> approve
"""
from __future__ import annotations

import copy
import re

# Marker words that must never leak into a non-VedaGlow run (tests assert this).
VEDAGLOW_MARKERS = frozenset({
    "vedaglow", "kumkumadi", "saffron", "ayurveda", "ayurvedic", "tailam",
    "sandalwood", "marigold", "diya", "vaidya", "shloka",
})

# ---------------------------------------------------------------------------
# VedaGlow verbatim constants (exact pre-scaffold demo content)
# ---------------------------------------------------------------------------

VEDAGLOW_MARKET = {
    "trending_topics": [
        "Skin cycling with facial oils: creators layer actives, then seal with a single oil step",
        "Ayurveda x modern routines: #AyurvedaSkincare ritual videos outperform product demos on saves",
        "Saffron as hero ingredient: 'liquid gold' macro storytelling trend in beauty Reels",
        "#SlowBeauty: 60-second dusk-ritual videos drive 3x the saves of 15-second demos",
    ],
    "competitor_angles": [
        "Forest Essentials owns the luxury-Ayurveda shelf — VedaGlow must win on ritual storytelling, not heritage claims",
        "Kama Ayurveda competes on classical authenticity — differentiate with small-batch transparency (batch no., sourcing)",
        "US clean-beauty buyers distrust exoticism — lead with INCI transparency and third-party testing",
    ],
    "cultural_moments": [
        "Diwali (Oct 20, 2026): gifting + 'festive glow' narratives peak across India, Oct–Nov",
        "US holiday season (late Nov–Dec): self-care gifting; 'winter skin rescue' angle",
    ],
}

VEDAGLOW_BRAND = {
    "persona": (
        "The wise modern vaidya — a warm, knowledgeable friend who reads ingredient labels, "
        "believes skincare is a ritual not a routine, and never raises her voice to make a point."
    ),
    "tone_sliders": {"warmth": 0.9, "luxury": 0.85, "playfulness": 0.35, "clinical": 0.25, "urgency": 0.15},
    "vocabulary": [
        "ritual", "kumkumadi", "saffron", "golden drop", "heritage",
        "slow beauty", "botanicals", "glow", "anoint", "dusk",
    ],
    "taboos": [
        "No 'anti-aging' or fear-based aging language (no 'erase years', 'turn back the clock')",
        "No discount-bait (no FLASH SALE, % OFF blasts, countdown panic, !!! barrages)",
        "No medical or cure claims",
        "No fairness / skin-lightening promises",
        "No 'chemical-free' chemophobia framing",
    ],
    "example_lines": [
        "One golden drop, every dusk — that is the whole ritual.",
        "Twelve botanicals. One ancient recipe. Zero hurry.",
    ],
}

VEDAGLOW_VIDEO = {
    "concepts": [
        {
            "title": "The Golden Hour Ritual",
            "logline": "At dusk, a woman slows down and anoints her skin — sixty seconds that feel like a ceremony.",
            "shots": [
                "Macro: saffron threads blooming in golden oil",
                "Hands warming a single drop between palms",
                "Window light across real, unretouched skin",
                "The bottle on a brass tray beside marigolds",
                "Slow push-in as she presses oil to skin, eyes closed",
            ],
            "mood": "Warm window light, amber and deep green, unhurried 24fps",
            "vo_beats": [
                "One golden drop, every dusk.",
                "Twelve botanicals. One ancient recipe.",
                "VedaGlow Kumkumadi Tailam — the ritual, not the routine.",
            ],
        },
        {
            "title": "Twelve Botanicals",
            "logline": "Twelve ingredients, twelve origins — a sourcing journey from Kerala sandalwood to Kashmiri saffron.",
            "shots": [
                "Saffron harvest at dawn, Kashmir",
                "Sandalwood grove, Mysore — slow aerial drift",
                "Copper vessel: oil blended in small batches",
                "Batch number hand-stamped on glass",
                "The finished bottle, backlit, glowing gold",
            ],
            "mood": "Documentary-luxe, earthy tones, tactile macro",
            "vo_beats": [
                "Twelve botanicals. Twelve origins.",
                "Small-batch. Hand-stamped. Traceable.",
                "Know everything your skin drinks.",
            ],
        },
    ]
}

VEDAGLOW_VIDEO_REVISIONS = {
    "video_concept_1": {
        "title": "The Golden Hour Ritual",
        "logline": "At dusk, a woman slows down and anoints her skin — sixty seconds that feel like a ceremony.",
        "shots": [
            "Macro: saffron threads blooming in golden oil",
            "Hands warming a single drop between palms",
            "Window light across real, unretouched skin",
            "Overhead flat-lay: the full ritual — bottle, brass tray, marigold",
            "Slow push-in as she presses oil to skin, eyes closed",
        ],
        "mood": "Warm window light, amber and deep green, unhurried 24fps",
        "vo_beats": [
            "One golden drop, every dusk.",
            "Twelve botanicals. One ancient recipe.",
            "VedaGlow Kumkumadi Tailam — the ritual, not the routine.",
        ],
    },
    "video_concept_2": {
        "title": "Twelve Botanicals",
        "logline": "Twelve ingredients, twelve origins — a sourcing journey from Kerala sandalwood to Kashmiri saffron.",
        "shots": [
            "Saffron harvest at dawn, Kashmir",
            "Sandalwood grove, Mysore — slow aerial drift",
            "Copper vessel: oil blended in small batches",
            "Hands holding the raw botanicals to camera, one by one",
            "The finished bottle, backlit, glowing gold",
        ],
        "mood": "Documentary-luxe, earthy tones, tactile macro",
        "vo_beats": [
            "Twelve botanicals. Twelve origins.",
            "Small-batch. Hand-stamped. Traceable.",
            "Know everything your skin drinks.",
        ],
    },
}

VEDAGLOW_SOCIAL_V1 = {
    "instagram_post": (
        "Your skin keeps score of every late night. 🌙\n\n"
        "Begin the dusk ritual: warm one golden drop of VedaGlow Kumkumadi Tailam "
        "between your palms, press — don't rub — into skin, and let twelve botanicals "
        "do the slow work while you sleep.\n\n"
        "#SlowBeauty #Kumkumadi #AyurvedaSkincare #VedaGlow\nLink in bio ✨"
    ),
    "linkedin_post": (
        "We spent 18 months on one question: what does a 5,000-year-old recipe look like in a modern routine?\n\n"
        "VedaGlow Kumkumadi Tailam launches next month — twelve botanicals, cold-pressed in small batches, "
        "every batch numbered and traceable. No 'anti-aging' promises. No miracles. Just a ritual that respects your intelligence.\n\n"
        "Building modern Ayurveda means saying no to most of what the industry does. Here's our full no-list: [link]"
    ),
    # DELIBERATELY OFF-BRAND v1: discount-bait + anti-aging fear language → the critic will reject this.
    "whatsapp_notification": (
        "🚨 FLASH SALE!!! 50% OFF VedaGlow Kumkumadi Oil — ERASE 10 YEARS in 10 DAYS! "
        "⏰ Hurry, stock running out!! Shop now: vedaglow.example/sale"
    ),
}

VEDAGLOW_SOCIAL_REVISIONS = {
    "whatsapp_notification": (
        "Your dusk ritual awaits 🌙\n\n"
        "One golden drop of VedaGlow Kumkumadi Tailam — twelve botanicals, zero hurry. "
        "Begin tonight: vedaglow.example/ritual"
    ),
}

VEDAGLOW_BLOG = {
    "blog_article": {
        "title": "The Dusk Ritual: Why Ayurveda Anoints Skin at Sundown",
        "body": (
            "There is a reason the classical texts prescribe kumkumadi tailam at dusk. "
            "As light fades, the skin's repair rhythm begins — and a warm oil, pressed gently into skin, "
            "works with that rhythm instead of against it.\n\n"
            "Kumkumadi tailam is not a moisturizer with a story attached. It is a story with a formula attached: "
            "saffron, sandalwood, lotus and nine other botanicals, slow-infused in a sesame base exactly as the "
            "Ashtanga Hridayam describes.\n\n"
            "The ritual itself is disarmingly simple. Warm one golden drop between your palms. Press — don't rub — "
            "into cleansed skin. Breathe. That is the whole instruction, and it has survived five thousand years "
            "without needing an upgrade.\n\n"
            "Modern skin doesn't need more steps. It needs slower ones. A single oil, used nightly, replaces the "
            "three serums competing for space on your shelf — and the decision fatigue that came with them.\n\n"
            "Begin at dusk. Your skin keeps its own time; this is how you keep it."
        ),
    },
    "keywords": [
        "kumkumadi tailam", "kumkumadi oil benefits", "ayurvedic facial oil",
        "saffron for skin", "best facial oil for glowing skin",
        "kumkumadi oil for pigmentation", "ayurvedic skincare routine",
        "oil cleansing method", "slow beauty ritual", "kumkumadi tailam how to use",
        "saffron skincare benefits", "natural glow serum",
        "ayurvedic night routine", "face oil for dry skin",
    ],
}


# ---------------------------------------------------------------------------
# Brief parsing (deterministic)
# ---------------------------------------------------------------------------

_STOPWORDS = frozenset(
    "a an and are as at be by can chemical for free from had has have in is it its "
    "of on or our that the their this to was were will with without your you we "
    "they them his her she he into over under out up down all any once only other "
    "same so than too very just don both each few more most such no nor had do "
    "does did but if then else when where which who whom whose what".split()
)
# NOTE: "chemical" and "free" are stopwords on purpose — they keep the
# chemophobia pattern ("chemical-free") from ever assembling in clean copy.

_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:'[a-z]+)?")


def is_vedaglow_brief(brief: dict | None) -> bool:
    """The flagship demo brief keeps its classic canned outputs verbatim."""
    name = ((brief or {}).get("product_name") or "")
    return "vedaglow" in name.lower()


def _words(text: str) -> list[str]:
    return _WORD_RE.findall(text or "")


def _parse(brief: dict | None) -> dict:
    """Deterministic brief digest. Every downstream string is built from this."""
    brief = brief or {}
    product = (brief.get("product_name") or "the product").strip()
    description = (brief.get("description") or "").strip()
    audience = (brief.get("target_audience") or "").strip() or "customers"
    tone = (brief.get("tone_hints") or "").strip() or "warm, trustworthy"

    name_words = [w for w in _words(product) if len(w) > 1]
    short = name_words[0] if name_words else product
    noun = name_words[-1].lower() if len(name_words) > 1 else "product"
    slug = re.sub(r"[^a-z0-9]+", "", short.lower()) or "product"
    link = f"{slug}.example"

    seen: set[str] = set()
    keywords: list[str] = []
    for w in _words(description) + _words(product):
        lw = w.lower()
        if len(lw) > 3 and lw not in _STOPWORDS and lw not in seen:
            seen.add(lw)
            keywords.append(lw)
    keywords = keywords[:14]

    def kw(i: int, fallback: str) -> str:
        return keywords[i] if i < len(keywords) else fallback

    tone_first = tone.split(",")[0].strip() or "warm"
    aud_cap = audience[:1].upper() + audience[1:] if audience else "Customers"
    return {
        "product": product,
        "short": short,
        "noun": noun,
        "slug": slug,
        "link": link,
        "audience": audience,
        "audience_cap": aud_cap,
        "tone": tone,
        "tone_first": tone_first,
        "keywords": keywords,
        "kw1": kw(0, "quality"),
        "kw2": kw(1, "craft"),
        "kw3": kw(2, "care"),
        "kw4": kw(3, "trust"),
    }


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:] if s else s


# ---------------------------------------------------------------------------
# Generators — one per agent canned shape
# ---------------------------------------------------------------------------

def market_snapshot(brief: dict | None) -> dict:
    if is_vedaglow_brief(brief):
        return copy.deepcopy(VEDAGLOW_MARKET)
    p = _parse(brief)
    return {
        "trending_topics": [
            f"Peer proof beats polish: {p['audience']} trust real {p['kw1']} results over brand claims",
            f"The {p['kw2']} conversation: {p['kw3']}-focused communities are growing fast online",
            f"Traceability wins: buyers ask where their {p['kw1']} comes from — show the source",
            f"Short video demos outperform static posts for {p['product']} consideration",
        ],
        "competitor_angles": [
            f"Category leaders own the shelf — {p['short']} must win on {p['kw1']} storytelling, not spec sheets",
            f"D2C challengers race to the bottom on price — differentiate with {p['kw2']} transparency",
            "Skeptical buyers distrust hype — lead with plain proof, not superlatives",
        ],
        "cultural_moments": [
            "Diwali (Oct 20, 2026): festive narratives peak across India, Oct–Nov",
            "US holiday season (late Nov–Dec): gifting; seasonal buying mindset",
        ],
    }


def brand_voice(brief: dict | None) -> dict:
    if is_vedaglow_brief(brief):
        return copy.deepcopy(VEDAGLOW_BRAND)
    p = _parse(brief)
    tone_l = p["tone"].lower()
    sliders = {"warmth": 0.75, "luxury": 0.5, "playfulness": 0.4,
               "clinical": 0.3, "urgency": 0.15}
    if "playful" in tone_l:
        sliders["playfulness"] = 0.85
    if "luxur" in tone_l:
        sliders["luxury"] = 0.85
        sliders["warmth"] = 0.9
    if "calm" in tone_l:
        sliders["warmth"] = 0.9
        sliders["urgency"] = 0.1
    if "bold" in tone_l or "confident" in tone_l:
        sliders["urgency"] = 0.45
        sliders["clinical"] = 0.45
    vocab: list[str] = []
    for v in [p["short"].lower()] + p["keywords"][:6] + ["trust", "craft"]:
        if v not in vocab:
            vocab.append(v)
    vocab = vocab[:10]
    return {
        "persona": (
            f"The honest guide — a {p['tone_first']}-voiced friend to {p['audience']} "
            f"who knows {p['kw1']} inside out, explains things plainly, "
            "and never raises their voice to make a point."
        ),
        "tone_sliders": sliders,
        "vocabulary": vocab,
        "taboos": [
            "No discount-bait (no FLASH SALE, % OFF blasts, countdown panic, !!! barrages)",
            "No fear-based language (no 'erase years', 'act now or else')",
            "No miracle or cure claims",
            "No fake urgency — one exclamation mark max",
            "No shouting; no hype the product cannot prove",
        ],
        "example_lines": [
            f"{p['short']} — {p['tone_first']} by design, honest by habit.",
            f"Ask what is inside. We will tell you: {p['kw1']}, {p['kw2']}, and nothing to hide.",
        ],
    }


def _concept_a(p: dict) -> dict:
    return {
        "title": f"The Making of {p['short']}",
        "logline": (
            f"From {p['kw1']} to finished {p['noun']} — the craft, the people, "
            f"and the patience behind {p['short']}."
        ),
        "shots": [
            f"Macro: {p['kw1']} at the source, morning light",
            f"Hands at work — the {p['kw2']} step, unhurried",
            "The maker, mid-process, no performance",
            f"Detail: {p['short']} packaging, honest materials",
            f"A {p['audience'].split()[0] if p['audience'] else 'customer'} using it — real, unscripted",
        ],
        "mood": f"{p['tone_first']}, unhurried, tactile",
        "vo_beats": [
            f"{_cap(p['kw1'])}, done right.",
            f"{_cap(p['kw2'])}. {_cap(p['kw3'])}. No shortcuts.",
            f"Begin with {p['short']} — {p['link']}.",
        ],
    }


def _concept_b(p: dict) -> dict:
    return {
        "title": f"{_cap(p['kw1'])}, Up Close",
        "logline": (
            f"A close-up love letter to {p['kw1']} — what it is, where it comes "
            "from, and why it matters."
        ),
        "shots": [
            f"Extreme close-up: {p['kw1']} texture and detail",
            f"Where {p['kw2']} begins — the source, on location",
            f"Side-by-side: ordinary {p['noun']} vs {p['short']}",
            f"Hands holding the finished {p['noun']} to camera",
            f"{p['short']} in daily life — quiet, consistent, real",
        ],
        "mood": "Documentary-honest, natural light, steady frames",
        "vo_beats": [
            f"Look closer at {p['kw1']}.",
            f"{_cap(p['kw2'])} you can trace. {_cap(p['kw3'])} you can feel.",
            f"Discover {p['short']} — {p['link']}.",
        ],
    }


def video_concepts(brief: dict | None) -> dict:
    if is_vedaglow_brief(brief):
        return copy.deepcopy(VEDAGLOW_VIDEO)
    p = _parse(brief)
    return {"concepts": [_concept_a(p), _concept_b(p)]}


def video_concept_revisions(brief: dict | None) -> dict:
    """Per-asset full revised concepts (demo revise path)."""
    if is_vedaglow_brief(brief):
        return copy.deepcopy(VEDAGLOW_VIDEO_REVISIONS)
    p = _parse(brief)
    a = _concept_a(p)
    a["shots"] = a["shots"][:3] + [
        f"Overhead flat-lay: the full {p['short']} kit — {p['noun']}, {p['kw1']}, {p['kw2']}",
        a["shots"][4],
    ]
    b = _concept_b(p)
    b["shots"] = b["shots"][:3] + [
        f"Slow pan across the {p['kw2']} source at golden hour",
        b["shots"][4],
    ]
    return {"video_concept_1": a, "video_concept_2": b}


def social_posts(brief: dict | None) -> dict:
    if is_vedaglow_brief(brief):
        return copy.deepcopy(VEDAGLOW_SOCIAL_V1)
    p = _parse(brief)
    short_tag = re.sub(r"[^A-Za-z0-9]+", "", p["short"])
    return {
        "instagram_post": (
            f"Your {p['kw1']} deserves better than guesswork. 🌾\n\n"
            f"{p['product']} brings {p['kw2']} and {p['kw3']} together — "
            f"{p['tone_first']}, honest, made for {p['audience']}.\n\n"
            f"#{short_tag} #{p['kw1']}{p['kw2']} #KnowYour{_cap(p['kw3'])}\n"
            "Link in bio ✨"
        ),
        "linkedin_post": (
            f"We spent 18 months on one question: what does honest {p['kw1']} look like?\n\n"
            f"{p['product']} is almost here — {p['kw2']}, {p['kw3']}, every batch traceable. "
            f"No miracle promises. No hype. Just {p['tone_first']} craft that respects your intelligence.\n\n"
            f"Here's our full no-list: {p['link']}/no-list"
        ),
        # DELIBERATELY OFF-BRAND v1: discount-bait + anti-aging + cure-claim
        # taboo violations -> the heuristic critic rejects this on the merits.
        "whatsapp_notification": (
            f"🚨 FLASH SALE!!! 50% OFF {p['product']} — ERASE 10 YEARS in 10 DAYS! "
            f"CURES {p['kw1']} problems for good! "
            f"⏰ Hurry, stock running out!! Shop now: {p['link']}/sale"
        ),
    }


def social_post_revisions(brief: dict | None) -> dict:
    if is_vedaglow_brief(brief):
        return copy.deepcopy(VEDAGLOW_SOCIAL_REVISIONS)
    p = _parse(brief)
    return {
        "whatsapp_notification": (
            f"Your {p['kw1']} ritual awaits 🌾\n\n"
            f"One honest {p['noun']} of {p['product']} — {p['kw2']}, {p['kw3']}, "
            "handled with care. "
            f"Begin tonight: {p['link']}/start"
        ),
    }


def blog_package(brief: dict | None) -> dict:
    if is_vedaglow_brief(brief):
        return copy.deepcopy(VEDAGLOW_BLOG)
    p = _parse(brief)
    k1, k2, k3 = _cap(p["kw1"]), _cap(p["kw2"]), _cap(p["kw3"])
    body = (
        f"There is a quiet moment in every {p['kw3']} routine when you wonder whether any of it "
        f"is working. {p['product']} was built for that moment — not another promise, but {p['kw1']} "
        "you can verify with your own eyes.\n\n"
        f"Start with the source. {p['short']} begins with {p['kw2']}, handled {p['tone_first']} from day one. "
        f"{k1} is not a marketing word here; it is the whole method: {p['kw3']}, patience, and nothing hidden.\n\n"
        f"The routine itself is simple. {p['audience_cap']} do not need more steps — they need fewer, better ones. "
        f"One {p['noun']}, used consistently, replaces the shelf of half-kept promises. Begin with the basics: "
        f"{p['kw1']}, {p['kw2']}, and time.\n\n"
        f"What to expect? Not miracles — trajectory. Week one: {p['kw3']} feels different. Week four: the people "
        f"around you notice before you do. That is how honest {p['kw1']} works — slowly, then all at once.\n\n"
        f"Begin tonight. {p['short']} keeps its promises small and its {p['kw2']} transparent. Your {p['kw3']} keeps "
        "its own time; this is how you keep it."
    )
    kws = p["keywords"]
    phrases: list[str] = []
    def add(s: str) -> None:
        if s and s not in phrases:
            phrases.append(s)
    if kws:
        add(kws[0])
    if len(kws) > 1:
        add(f"{kws[0]} {kws[1]}")
    if len(kws) > 2:
        add(f"{kws[1]} {kws[2]}")
    add(f"{p['short'].lower()} {kws[0]}" if kws else p["short"].lower())
    if len(kws) > 3:
        add(f"best {kws[0]} for {kws[3]}")
    if len(kws) > 2:
        add(f"{kws[2]} benefits")
    if kws:
        add(f"{kws[0]} guide")
    if len(kws) > 4:
        add(f"{kws[3]} {kws[4]}")
    if kws:
        add(f"how to use {kws[0]}")
    add(f"{p['short'].lower()} reviews")
    if kws:
        add(f"buy {kws[0]} online")
    # Use k1/k2/k3 in a no-op-ish way that keeps linters honest about intent.
    _ = (k1, k2, k3)
    return {
        "blog_article": {
            "title": f"{_cap(p['kw1'])} Done Right: What We Learned Building {p['short']}",
            "body": body,
        },
        "keywords": phrases[:12],
    }


def keyword_terms(brief: dict | None) -> tuple[list[str], list[str]]:
    """(keywords, trend_terms) for the keyword-network engine."""
    if is_vedaglow_brief(brief):
        return (
            [
                "kumkumadi oil", "kumkumadi face oil benefits",
                "kumkumadi oil for pigmentation", "ayurvedic skincare",
                "ayurvedic face oil", "saffron skincare",
                "saffron face oil benefits", "natural glow serum",
                "clean beauty India", "luxury ayurveda",
                "ayurvedic night ritual", "Diwali skincare ritual",
                "pigmentation ayurvedic remedy", "chemical-free face oil",
            ],
            ["Diwali 2026", "clean beauty", "skinimalism", "Black Friday skincare"],
        )
    p = _parse(brief)
    pkg = blog_package(brief)
    trends = [p["kw1"], f"{p['kw1']} {p['kw2']}", p["short"].lower(),
              f"{p['audience'].split()[0].lower()} {p['kw1']}" if p["audience"] else p["kw1"]]
    return pkg["keywords"], trends


VEDAGLOW_IMAGE_PROMPTS = {
    "prompts": [
        {
            "id": "visual_hero",
            "title": "Instagram hero creative",
            "prompt": (
                "Luxury beauty macro photograph: a single golden drop of kumkumadi "
                "face oil suspended above real, unretouched skin at dusk, saffron "
                "threads blooming inside the drop, warm window light, deep amber "
                "and forest-green palette, brass tray with marigolds softly blurred "
                "behind, unhurried ceremonial mood, ultra-detailed skin texture, "
                "no text, no watermark"
            ),
        },
        {
            "id": "visual_blog",
            "title": "Blog header image",
            "prompt": (
                "Wide editorial photograph: the VedaGlow kumkumadi oil bottle backlit "
                "on a stone ledge beside dried botanicals — saffron, sandalwood, "
                "vetiver — morning light raking across, generous negative space on "
                "the left for a headline, earthy gold and clay tones, documentary "
                "luxury, tactile macro detail, no text, no watermark"
            ),
        },
        {
            "id": "visual_banner",
            "title": "Campaign banner",
            "prompt": (
                "Panoramic luxury key visual: Kerala backwater at golden hour, a "
                "woman's hands warming a drop of golden oil between palms in the "
                "foreground, coconut groves and still water behind, cinematic warm "
                "light, amber and deep green palette, calm ritual mood, "
                "photorealistic, no text, no watermark"
            ),
        },
    ]
}


def image_prompts(brief: dict | None) -> dict:
    """Three image prompts (hero / blog header / banner) for visual_designer."""
    if is_vedaglow_brief(brief):
        return copy.deepcopy(VEDAGLOW_IMAGE_PROMPTS)
    p = _parse(brief)
    return {"prompts": [
        {
            "id": "visual_hero",
            "title": "Instagram hero creative",
            "prompt": (
                f"Striking product photograph: {p['product']} hero shot, {p['kw1']} "
                f"and {p['kw2']} visible in crisp detail, {p['tone_first']} mood, "
                f"warm directional light, rich natural palette, softly blurred "
                f"background hinting at {p['kw3']}, premium commercial feel, "
                f"ultra-detailed texture, no text, no watermark"
            ),
        },
        {
            "id": "visual_blog",
            "title": "Blog header image",
            "prompt": (
                f"Wide editorial photograph: {p['product']} in a real-world setting "
                f"loved by {p['audience']}, morning light raking across, generous "
                f"negative space on the left for a headline, {p['kw1']} and "
                f"{p['kw4']} tones, documentary craft feel, tactile detail, "
                f"no text, no watermark"
            ),
        },
        {
            "id": "visual_banner",
            "title": "Campaign banner",
            "prompt": (
                f"Panoramic key visual: {p['short']} {p['noun']} at golden hour, "
                f"{p['kw2']} landscape behind, a person's hands presenting the "
                f"product in the foreground, cinematic warm light, {p['tone_first']} "
                f"mood, photorealistic, no text, no watermark"
            ),
        },
    ]}

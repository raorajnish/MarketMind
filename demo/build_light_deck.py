#!/usr/bin/env python3
"""Build the LIGHT-THEME variant of the Campaign Engine pitch deck.

Rebuild: python3 build_light_deck.py  ->  campaign-engine-pitch-light.pptx
Content mirrors campaign-engine-pitch.pptx (dark) slide-for-slide.
"""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

# ---------- palette ----------
BG      = RGBColor(0xFA, 0xFA, 0xF8)   # warm white
INK     = RGBColor(0x11, 0x11, 0x11)   # dark ink
GREY    = RGBColor(0x55, 0x55, 0x55)   # body grey
FAINT   = RGBColor(0x99, 0x99, 0x99)   # tertiary
ACCENT  = RGBColor(0x3F, 0x6B, 0x4F)   # deep sage (text-safe on light)
SAGE    = RGBColor(0x8B, 0xA8, 0x95)   # light sage (large fills only)
CARD    = RGBColor(0xFF, 0xFF, 0xFF)   # card white
TINT    = RGBColor(0xEF, 0xF4, 0xF0)   # pale sage tint (highlight cards)
BORDER  = RGBColor(0xE3, 0xE3, 0xE0)   # hairline
DIVIDER = RGBColor(0xE3, 0xE3, 0xE0)

SW, SH = Inches(13.333), Inches(7.5)
ML, MR = Inches(0.7), Inches(0.7)          # side margins
CW = SW - ML - MR                          # content width

FONT = "Calibri"

prs = Presentation()
prs.slide_width, prs.slide_height = SW, SH
BLANK = prs.slide_layouts[6]

# ---------- helpers ----------
def textbox(slide, x, y, w, h, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    return tf

def para(tf, first=False):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.space_after = Pt(2); p.space_before = Pt(0)
    p.line_spacing = 1.15
    return p

def run(p, text, size=13, bold=False, color=INK, font=FONT):
    r = p.add_run(); r.text = text
    r.font.size = Pt(size); r.font.bold = bold
    r.font.color.rgb = color; r.font.name = font
    return r

def bullet_box(tf, items, size=13, gap=8):
    """items: list of (lead, rest) — lead bold ink, rest grey."""
    for i, (lead, rest) in enumerate(items):
        p = para(tf, first=(i == 0))
        p.space_after = Pt(gap); p.space_before = Pt(0)
        run(p, "▸  ", size=size, color=ACCENT)
        if lead:
            run(p, lead + " ", size=size, bold=True, color=INK)
        run(p, rest, size=size, color=GREY)

def card(slide, x, y, w, h, fill=CARD, border=BORDER, radius=0.09):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
    shp.fill.solid(); shp.fill.fore_color.rgb = fill
    shp.line.color.rgb = border; shp.line.width = Pt(1)
    try: shp.adjustments[0] = radius
    except Exception: pass
    shp.shadow.inherit = False
    return shp

def soft_shadow(shp):
    """Subtle diffuse drop shadow via XML."""
    from pptx.oxml.ns import qn
    from lxml import etree
    spPr = shp._element.find(qn('p:spPr'))
    if spPr is None: return
    effLst = spPr.find(qn('a:effectLst'))
    if effLst is None:
        effLst = etree.SubElement(spPr, qn('a:effectLst'))
    shdw = etree.SubElement(effLst, qn('a:outerShdw'))
    shdw.set('blurRad', '38100'); shdw.set('dist', '12700')
    shdw.set('dir', '5400000'); shdw.set('algn', 'ctr'); shdw.set('rotWithShape', '0')
    srgb = etree.SubElement(shdw, qn('a:srgbClr')); srgb.set('val', '000000')
    alpha = etree.SubElement(srgb, qn('a:alpha')); alpha.set('val', '12000')

def new_slide():
    s = prs.slides.add_slide(BLANK)
    s.background.fill.solid(); s.background.fill.fore_color.rgb = BG
    # footer
    tf = textbox(s, ML, SH - Inches(0.5), CW, Inches(0.35))
    p = para(tf, first=True)
    run(p, "CAMPAIGN ENGINE  ·  HACKATHON BUILD", size=9, color=RGBColor(0xBB,0xBB,0xBB))
    return s

def header(slide, eyebrow, title, subtitle=None, num=""):
    tf = textbox(slide, ML, Inches(0.42), CW - Inches(0.8), Inches(1.2))
    p = para(tf, first=True)
    run(p, eyebrow, size=11, bold=True, color=ACCENT)
    for ch in (): pass
    # letterspacing via runs is complex; keep simple
    p2 = para(tf); p2.space_before = Pt(4)
    run(p2, title, size=34, bold=True, color=INK)
    if subtitle:
        p3 = para(tf); p3.space_before = Pt(2)
        run(p3, subtitle, size=17, color=GREY)
    # divider
    ln = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, ML, Inches(1.62), CW, Pt(1))
    ln.fill.solid(); ln.fill.fore_color.rgb = DIVIDER; ln.line.fill.background()
    if num:
        tf2 = textbox(slide, SW - MR - Inches(0.8), SH - Inches(0.62), Inches(0.8), Inches(0.4))
        p = para(tf2, first=True); p.alignment = PP_ALIGN.RIGHT
        run(p, num, size=15, bold=True, color=ACCENT)

BODY_TOP = Inches(1.95)

# =====================================================================
# SLIDE 1 — title
s = new_slide()
tf = textbox(s, ML, Inches(1.55), CW, Inches(4))
p = para(tf, first=True); run(p, "HACKATHON 2026  ·  AUTONOMOUS AI CREATIVE SYSTEMS", size=12, bold=True, color=ACCENT)
p2 = para(tf); p2.space_before = Pt(10); run(p2, "Campaign Engine", size=56, bold=True, color=INK)
p3 = para(tf); p3.space_before = Pt(6); run(p3, "One brief. Eight agents. A full campaign.", size=22, color=ACCENT)
p4 = para(tf); p4.space_before = Pt(14)
run(p4, "An autonomous multi-agent engine that turns a single product brief into a complete, culturally-localized marketing campaign — video concepts, social copy, SEO, WhatsApp drops — judged in the open by an AI critic.", size=14, color=GREY)
p5 = para(tf); p5.space_before = Pt(18); run(p5, "Built by Rajnish Rao", size=12, color=FAINT)
tf2 = textbox(s, SW - MR - Inches(0.8), SH - Inches(0.62), Inches(0.8), Inches(0.4))
p = para(tf2, first=True); p.alignment = PP_ALIGN.RIGHT; run(p, "01", size=15, bold=True, color=ACCENT)

# =====================================================================
# SLIDE 2 — problem
s = new_slide(); header(s, "THE PROBLEM", "Briefs in. Chaos out.", num="02")
problems = [
    ("Briefs become chaos", "A one-line brief explodes into 40 scattered tasks across docs, chats and freelancers."),
    ("Agencies are slow & expensive", "Weeks of turnaround and retainer fees for every campaign iteration."),
    ("Localization is an afterthought", "One generic campaign gets copy-pasted across cultures — and falls flat."),
    ("AI work is a black box", "You get output with no visibility into who did what, or why it's good."),
]
gw, gh, gx, gy, gap = (CW - Inches(0.4)) / 2, Inches(1.55), ML, BODY_TOP, Inches(0.4)
for i, (t, d) in enumerate(problems):
    x, y = gx + (i % 2) * (gw + gap), gy + (i // 2) * (gh + Inches(0.35))
    c = card(s, x, y, gw, gh); soft_shadow(c)
    tf = textbox(s, x + Inches(0.32), y + Inches(0.26), gw - Inches(0.64), gh - Inches(0.5))
    p = para(tf, first=True); run(p, t, size=15, bold=True, color=INK)
    p2 = para(tf); p2.space_before = Pt(6); run(p2, d, size=12.5, color=GREY)

# =====================================================================
# SLIDE 3 — solution
s = new_slide(); header(s, "THE SOLUTION", "Brief in. Campaign out.", num="03")
tf = textbox(s, ML, BODY_TOP, CW, Inches(0.8))
p = para(tf, first=True)
run(p, "Campaign Engine is an autonomous creative agency in software: ten specialized AI agents that research, create, judge, localize and package a full multi-channel campaign — while you watch every step live.", size=13.5, color=GREY)
pillars = [
    ("01", "Autonomous", "From a single brief to 18 finished assets with zero hand-holding."),
    ("02", "Judged in the open", "An AI critic scores every asset — weak work gets revised, not shipped."),
    ("03", "Localized, not translated", "India and US get genuinely different campaigns, not the same copy."),
]
pw = (CW - 2 * Inches(0.4)) / 3; py = BODY_TOP + Inches(1.05); ph = Inches(2.1)
for i, (n, t, d) in enumerate(pillars):
    x = ML + i * (pw + Inches(0.4))
    c = card(s, x, py, pw, ph); soft_shadow(c)
    tf = textbox(s, x + Inches(0.32), py + Inches(0.28), pw - Inches(0.64), ph - Inches(0.5))
    p = para(tf, first=True); run(p, n, size=13, bold=True, color=ACCENT)
    p2 = para(tf); p2.space_before = Pt(6); run(p2, t, size=15, bold=True, color=INK)
    p3 = para(tf); p3.space_before = Pt(6); run(p3, d, size=12.5, color=GREY)

# =====================================================================
# SLIDE 4 — architecture
s = new_slide(); header(s, "ARCHITECTURE", "LangGraph orchestration", num="04")
ORCH = "diagrams/media-generation-orchestration-diagram-light-v2-0-269c290e-74b1-43fa-954a-68e16f677e64.png"
img_w = Inches(7.3)
s.shapes.add_picture(ORCH, ML, BODY_TOP + Inches(0.1), width=img_w)
bx = ML + img_w + Inches(0.5); bw = SW - MR - bx
tf = textbox(s, bx, BODY_TOP, bw, Inches(4.6))
bullet_box(tf, [
    ("LangGraph", "orchestrator with explicit nodes and edges — every agent's role is legible."),
    ("Shared state, strict segregation.", "typed blackboard state; each node sees only its input slice."),
    ("Structured handoffs.", "artifacts (briefs, assets, critiques) routed by graph edges; critiques return to the origin agent only."),
    ("Server-Sent Events.", "every event is streamed to the dashboard; every event carries live | demo mode."),
    ("Hybrid.", "deterministic engines run as graph nodes with zero LLM calls."),
], size=12.5, gap=10)

# =====================================================================
# SLIDE 5 — agents
s = new_slide(); header(s, "MEET THE AGENTS", "Ten nodes. One pipeline.", num="05")
agents = [
    ("▸", "Market Intel", "Researches market, audience & competitors", False),
    ("▸", "Brand Architect", "Defines voice, positioning & messaging pillars", False),
    ("▸", "Video Director", "Concepts for video ads & reels", False),
    ("▸", "Social Copywriter", "Platform-native social copy", False),
    ("▸", "SEO Strategist", "Search-optimized articles & keywords", False),
    ("▸", "Keyword Graph", "∅ Deterministic PageRank keyword scoring", False),
    ("▸", "Timing Optimizer", "∅ Deterministic 30-day posting schedule", False),
    ("◆", "Critic", "Judge — scores every asset; weak work is revised", True),
    ("▸", "Localization", "Adapts the campaign for India + US", False),
    ("▸", "Account Mgr", "Compiles the client-ready package", False),
]
aw = (CW - Inches(0.4)) / 2; ah = Inches(0.78)
for i, (mk, name, desc, hl) in enumerate(agents):
    x, y = ML + (i % 2) * (aw + Inches(0.4)), BODY_TOP + (i // 2) * (ah + Inches(0.14))
    c = card(s, x, y, aw, ah, fill=(TINT if hl else CARD),
             border=(ACCENT if hl else BORDER))
    if hl: soft_shadow(c)
    tf = textbox(s, x + Inches(0.28), y + Inches(0.12), aw - Inches(0.5), ah - Inches(0.2))
    p = para(tf, first=True)
    run(p, mk + "  ", size=12.5, color=ACCENT, bold=hl)
    run(p, name + "   ", size=13, bold=True, color=INK)
    run(p, desc, size=12, color=GREY)

# =====================================================================
# SLIDE 6 — deterministic core (side-by-side: diagram left, bullets right)
s = new_slide(); header(s, "DETERMINISTIC CORE", "Real algorithms. Zero LLM.", num="06")
DETER = "diagrams/deterministic-diagram-light-trimmed.png"
img_w = Inches(6.6)
s.shapes.add_picture(DETER, ML, BODY_TOP + Inches(0.05), width=img_w)
bx = ML + img_w + Inches(0.45); bw = SW - MR - bx
tf = textbox(s, bx, BODY_TOP + Inches(0.3), bw, Inches(4.2))
bullet_box(tf, [
    ("NetworkX PageRank keyword engine.", "co-occurrence graph over campaign text, ranked — 18 keywords scored in the demo, no LLM involved."),
    ("Timing optimizer.", "30-day channel × region posting grid computed with NumPy/Pandas from engagement weights."),
    ("Why it matters.", "deterministic = provable, instant, and free. An AST import-guard test fails the build if LLM code sneaks in."),
], size=12.5, gap=12)

# =====================================================================
# SLIDE 7 — localization
s = new_slide(); header(s, "LOCALIZATION", "Same campaign. Two cultures.", num="07")
tf = textbox(s, ML, BODY_TOP, CW, Inches(0.7))
p = para(tf, first=True)
run(p, "The Localization Specialist doesn't translate — it re-imagines each asset for the region's culture, festivals and tone. VedaGlow demo:", size=13, color=GREY)
regions = [
    ("INDIA", [
        "Diwali gifting beats woven into video & social concepts",
        "Hinglish copy that sounds like a friend, not a brand",
        "WhatsApp-first drops — India's highest-intent channel",
    ]),
    ("UNITED STATES", [
        "Clean-beauty science tone: ingredients, ritual, results",
        "Direct CTAs tuned for email & SEO-led discovery",
        "Cultural references rebuilt, never transliterated",
    ]),
]
rw = (CW - Inches(0.4)) / 2; ry = BODY_TOP + Inches(0.85); rh = Inches(2.9)
for i, (title, pts) in enumerate(regions):
    x = ML + i * (rw + Inches(0.4))
    c = card(s, x, ry, rw, rh); soft_shadow(c)
    tf = textbox(s, x + Inches(0.35), ry + Inches(0.3), rw - Inches(0.7), rh - Inches(0.6))
    p = para(tf, first=True); run(p, title, size=14, bold=True, color=ACCENT)
    for j, pt in enumerate(pts):
        q = para(tf); q.space_before = Pt(10)
        run(q, "▸  ", size=12.5, color=ACCENT); run(q, pt, size=12.5, color=GREY)

# =====================================================================
# SLIDE 8 — mission control
s = new_slide(); header(s, "MISSION CONTROL", "Every agent, visible, live.", num="08")
tf = textbox(s, ML, BODY_TOP, CW, Inches(0.6))
p = para(tf, first=True)
run(p, "A real-time observability dashboard streams the entire run — nothing happens off-camera:", size=13, color=GREY)
panels = [
    ("Live execution graph", "all 10 nodes with status; the working agent shimmers"),
    ("SSE event stream", "218 events in the demo run — actions, LLM calls, artifacts"),
    ("Critic scores", "every score visible; revise loops happen in the open"),
    ("Artifact diffs", "before/after view of every critic-driven revision"),
    ("Vector memory", "brand docs + critique history the agents actually consult"),
    ("Honest badging", "every event tagged live | demo — no fake 'AI' theater"),
]
cw3 = (CW - 2 * Inches(0.35)) / 3; chh = Inches(1.28)
for i, (t, d) in enumerate(panels):
    x, y = ML + (i % 3) * (cw3 + Inches(0.35)), BODY_TOP + Inches(0.75) + (i // 3) * (chh + Inches(0.3))
    c = card(s, x, y, cw3, chh); soft_shadow(c)
    tf = textbox(s, x + Inches(0.28), y + Inches(0.2), cw3 - Inches(0.56), chh - Inches(0.4))
    p = para(tf, first=True); run(p, t, size=13, bold=True, color=INK)
    p2 = para(tf); p2.space_before = Pt(4); run(p2, d, size=11.5, color=GREY)

# =====================================================================
# SLIDE 9 — results
s = new_slide(); header(s, "RESULTS", "The VedaGlow demo run.", num="09")
tf = textbox(s, ML, BODY_TOP, CW, Inches(0.5))
p = para(tf, first=True)
run(p, "Fictional D2C ayurvedic brand — kumkumadi face oil. One brief in:", size=13, color=GREY)
stats = [
    ("18", "assets", "6 global + 6 IN + 6 US"),
    ("218", "live events", "streamed"),
    ("10/10", "nodes", "completed"),
    ("2", "zero-LLM", "engines"),
]
sw4 = (CW - 3 * Inches(0.35)) / 4; sy = BODY_TOP + Inches(0.65); shh = Inches(1.7)
for i, (big, mid, sub) in enumerate(stats):
    x = ML + i * (sw4 + Inches(0.35))
    c = card(s, x, sy, sw4, shh); soft_shadow(c)
    tf = textbox(s, x + Inches(0.2), sy + Inches(0.22), sw4 - Inches(0.4), shh - Inches(0.4))
    p = para(tf, first=True); p.alignment = PP_ALIGN.CENTER; run(p, big, size=30, bold=True, color=ACCENT)
    p2 = para(tf); p2.alignment = PP_ALIGN.CENTER; p2.space_before = Pt(2); run(p2, mid, size=13, bold=True, color=INK)
    p3 = para(tf); p3.alignment = PP_ALIGN.CENTER; run(p3, sub, size=11, color=GREY)
cy = sy + shh + Inches(0.35)
c = card(s, ML, cy, CW, Inches(1.55), fill=TINT, border=ACCENT); soft_shadow(c)
tf = textbox(s, ML + Inches(0.4), cy + Inches(0.28), CW - Inches(0.8), Inches(1.1))
p = para(tf, first=True); run(p, "The critic in action", size=14, bold=True, color=INK)
p2 = para(tf); p2.space_before = Pt(6)
run(p2, "The Critic scored a WhatsApp draft below threshold, sent it back with notes, and approved the revision — the whole loop visible on the dashboard, with a before/after diff. That's quality control you can audit.", size=12.5, color=GREY)

# =====================================================================
# SLIDE 10 — what's next
s = new_slide(); header(s, "WHAT'S NEXT", "Stack & roadmap.", num="10")
cols = [
    ("TECH STACK", [
        ("LangGraph", "multi-agent orchestration"),
        ("FastAPI + SQLite", "backend, Server-Sent Events"),
        ("React + Vite + Tailwind", "mission-control UI"),
        ("NetworkX · NumPy · Pandas", "deterministic engines"),
        ("OpenAI · Gemini · Groq", "— per-agent model choice"),
    ]),
    ("ROADMAP", [
        ("More channels", "— email, SMS, push"),
        ("Brand memory", "across campaigns"),
        ("A/B testing", "with the critic as judge"),
        ("Scheduled autopilot", "runs"),
    ]),
]
cw2 = (CW - Inches(0.4)) / 2; cy2 = BODY_TOP + Inches(0.15); ch2 = Inches(3.35)
for i, (title, items) in enumerate(cols):
    x = ML + i * (cw2 + Inches(0.4))
    c = card(s, x, cy2, cw2, ch2); soft_shadow(c)
    tf = textbox(s, x + Inches(0.4), cy2 + Inches(0.32), cw2 - Inches(0.8), ch2 - Inches(0.6))
    p = para(tf, first=True); run(p, title, size=13, bold=True, color=ACCENT)
    for j, (lead, rest) in enumerate(items):
        q = para(tf); q.space_before = Pt(10)
        run(q, "▸  ", size=12.5, color=ACCENT)
        run(q, lead + " ", size=12.5, bold=True, color=INK)
        run(q, rest, size=12.5, color=GREY)
tf = textbox(s, ML, cy2 + ch2 + Inches(0.4), CW, Inches(0.6))
p = para(tf, first=True)
run(p, "One brief. Eight agents. A full campaign.   →   Thank you.", size=16, color=GREY)

prs.save("campaign-engine-pitch-light.pptx")
print("saved campaign-engine-pitch-light.pptx,", len(prs.slides.__iter__.__self__._sldIdLst), "slides")

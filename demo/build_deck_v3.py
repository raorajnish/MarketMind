#!/usr/bin/env python3
"""Build the v3 pitch deck — MarketMind AI, official presentation requirements.

12 slides: Title, Problem identification, Objectives, Methodology, Architecture,
Innovation, Results, Validation, Applications, Future scope, Conclusion,
Thank you / Q&A. Light Apple-keynote theme (palette copied from build_deck_v2).

Requires demo/diagrams_v3/*.png (run build_diagrams_v3.py first).
Rebuild: python3 build_deck_v3.py  ->  marketmind-ai-pitch-v3.pptx
"""
import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

HERE = os.path.dirname(os.path.abspath(__file__))
DIAG = os.path.join(HERE, "diagrams_v3")

# ---------- palette (same family as v2 light deck) ----------
BG      = RGBColor(0xFA, 0xFA, 0xF8)
INK     = RGBColor(0x11, 0x11, 0x11)
GREY    = RGBColor(0x55, 0x55, 0x55)
FAINT   = RGBColor(0x99, 0x99, 0x99)
ACCENT  = RGBColor(0x3F, 0x6B, 0x4F)
SAGE    = RGBColor(0x8B, 0xA8, 0x95)
CARD    = RGBColor(0xFF, 0xFF, 0xFF)
TINT    = RGBColor(0xEF, 0xF4, 0xF0)
BORDER  = RGBColor(0xE3, 0xE3, 0xE0)
DIVIDER = RGBColor(0xE3, 0xE3, 0xE0)

SW, SH = Inches(13.333), Inches(7.5)
ML, MR = Inches(0.7), Inches(0.7)
CW = SW - ML - MR
FONT = "Calibri"
FOOTER = "MARKETMIND AI  \u00b7  HACKATHON BUILD"

prs = Presentation()
prs.slide_width, prs.slide_height = SW, SH
BLANK = prs.slide_layouts[6]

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
    for i, (lead, rest) in enumerate(items):
        p = para(tf, first=(i == 0))
        p.space_after = Pt(gap); p.space_before = Pt(0)
        run(p, "\u25b8  ", size=size, color=ACCENT)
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
    tf = textbox(s, ML, SH - Inches(0.5), CW, Inches(0.35))
    p = para(tf, first=True)
    run(p, FOOTER, size=9, color=RGBColor(0xBB,0xBB,0xBB))
    return s

def header(slide, eyebrow, title, subtitle=None, num=""):
    tf = textbox(slide, ML, Inches(0.42), CW - Inches(0.8), Inches(1.2))
    p = para(tf, first=True)
    run(p, eyebrow, size=11, bold=True, color=ACCENT)
    p2 = para(tf); p2.space_before = Pt(4)
    run(p2, title, size=34, bold=True, color=INK)
    if subtitle:
        p3 = para(tf); p3.space_before = Pt(2)
        run(p3, subtitle, size=17, color=GREY)
    ln = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, ML, Inches(1.62), CW, Pt(1))
    ln.fill.solid(); ln.fill.fore_color.rgb = DIVIDER; ln.line.fill.background()
    if num:
        tf2 = textbox(slide, SW - MR - Inches(0.8), SH - Inches(0.62), Inches(0.8), Inches(0.4))
        p = para(tf2, first=True); p.alignment = PP_ALIGN.RIGHT
        run(p, num, size=15, bold=True, color=ACCENT)

BODY_TOP = Inches(1.95)

def caption(slide, y, text):
    tf = textbox(slide, ML, y, CW, Inches(0.5))
    p = para(tf, first=True); p.alignment = PP_ALIGN.CENTER
    run(p, text, size=12, color=GREY)

# =====================================================================
# SLIDE 1 — title
s = new_slide()
tf = textbox(s, ML, Inches(1.45), CW, Inches(4.2))
p = para(tf, first=True); run(p, "HACKATHON 2026", size=12, bold=True, color=ACCENT)
p2 = para(tf); p2.space_before = Pt(10); run(p2, "MarketMind AI", size=58, bold=True, color=INK)
p3 = para(tf); p3.space_before = Pt(8); run(p3, "Autonomous AI Creative, Marketing & Campaign Engine", size=22, color=ACCENT)
p4 = para(tf); p4.space_before = Pt(16)
run(p4, "One brief in. A judged campaign out \u2014 eight specialized agents, two zero-LLM engines, and a critic that rejects weak work, all observable live.", size=14, color=GREY)
p5 = para(tf); p5.space_before = Pt(20); run(p5, "Built by Rajnish Rao", size=12, color=FAINT)
tf2 = textbox(s, SW - MR - Inches(0.8), SH - Inches(0.62), Inches(0.8), Inches(0.4))
p = para(tf2, first=True); p.alignment = PP_ALIGN.RIGHT; run(p, "01", size=15, bold=True, color=ACCENT)

# =====================================================================
# SLIDE 2 — problem identification (+ before/after diagram)
s = new_slide(); header(s, "PROBLEM IDENTIFICATION", "Why single-prompt marketing tools fail.", num="02")
img = os.path.join(DIAG, "before_after.png")
iw = Inches(10.6)
s.shapes.add_picture(img, (SW - iw) / 2, BODY_TOP + Inches(0.05), width=iw)
caption(s, SH - Inches(1.15), "Five failure modes of single-prompt tools \u2014 MarketMind AI is engineered against each one.")

# =====================================================================
# SLIDE 3 — objectives
s = new_slide(); header(s, "OBJECTIVES", "What MarketMind AI sets out to do.", num="03")
c = card(s, ML, BODY_TOP, CW, Inches(3.6)); soft_shadow(c)
tf = textbox(s, ML + Inches(0.45), BODY_TOP + Inches(0.35), CW - Inches(0.9), Inches(3.0))
bullet_box(tf, [
    ("Brief \u2192 full localized campaign \u2014", "one product brief becomes a complete multi-channel campaign for India + US."),
    ("Specialized agents \u2014", "8 agents with strict role segregation; each sees only its declared input slice."),
    ("Fully observable \u2014", "every action streamed as a live event; honest live | demo badging throughout."),
    ("Self-correcting quality \u2014", "a critic scores every asset on a 5-axis rubric; weak work is revised, never shipped."),
    ("Deterministic proof points \u2014", "PageRank keyword math and a 30-day timing optimizer run with zero LLM tokens."),
], size=13.5, gap=11)

# =====================================================================
# SLIDE 4 — methodology
s = new_slide(); header(s, "METHODOLOGY", "LangGraph over a typed blackboard.", num="04")
# lane chips
lanes = ["INTEL", "CREATE", "OPTIMIZE \u2205", "JUDGE \u25c6", "LOCALIZE", "DELIVER"]
lw = (CW - 5 * Inches(0.22)) / 6
for i, lane in enumerate(lanes):
    x = ML + i * (lw + Inches(0.22))
    c = card(s, x, BODY_TOP, lw, Inches(0.62), fill=TINT, border=ACCENT)
    tf = textbox(s, x + Inches(0.05), BODY_TOP + Inches(0.1), lw - Inches(0.1), Inches(0.45))
    p = para(tf, first=True); p.alignment = PP_ALIGN.CENTER
    run(p, lane, size=11, bold=True, color=ACCENT)
my = BODY_TOP + Inches(0.95)
c = card(s, ML, my, CW, Inches(3.35)); soft_shadow(c)
tf = textbox(s, ML + Inches(0.45), my + Inches(0.3), CW - Inches(0.9), Inches(2.9))
bullet_box(tf, [
    ("LangGraph pipeline \u2014", "10 nodes across 6 lanes: Intel \u2192 Create \u2192 Optimize \u2192 Judge \u2192 Localize \u2192 Deliver."),
    ("8 specialized agents \u2014", "Market Intel, Brand Architect, Video Director, Social Copywriter, SEO Strategist, Critic, Localization Specialist, Account Manager."),
    ("Blackboard pattern \u2014", "agents communicate only through the shared typed CampaignState; role segregation is enforced in code, not promised in prose."),
    ("2 zero-LLM deterministic engines \u2014", "NetworkX PageRank keyword network and a NumPy/Pandas 30-day timing optimizer."),
], size=13, gap=10)

# =====================================================================
# SLIDE 5 — architecture diagram
s = new_slide(); header(s, "ARCHITECTURE", "How the pieces fit together.", num="05")
img = os.path.join(DIAG, "architecture.png")
iw = Inches(8.7)
s.shapes.add_picture(img, (SW - iw) / 2, BODY_TOP - Inches(0.05), width=iw)
caption(s, SH - Inches(0.95), "Critiques staple to assets and route back to the origin agent only \u2014 no agent ever sees another agent's internals.")

# =====================================================================
# SLIDE 6 — innovation (+ critic loop diagram)
s = new_slide(); header(s, "INNOVATION", "Three things no wrapper does.", num="06")
innov = [
    ("A critic that really rejects", "Calibrated thresholds: \u226575 approve, 60\u201374 revise, <60 escalate \u2014 on a 5-axis rubric."),
    ("Zero-LLM engines", "PageRank keywords + timing math; an AST import-guard test fails the build if LLM code sneaks in."),
    ("Per-agent model routing", "Creators on Groq, analysts on Gemini \u2014 every event badged live | demo."),
]
gw = (CW - 2 * Inches(0.35)) / 3; gy = BODY_TOP; gh = Inches(1.62)
for i, (t, d) in enumerate(innov):
    x = ML + i * (gw + Inches(0.35))
    c = card(s, x, gy, gw, gh); soft_shadow(c)
    tf = textbox(s, x + Inches(0.3), gy + Inches(0.22), gw - Inches(0.6), gh - Inches(0.44))
    p = para(tf, first=True); run(p, "0%d" % (i + 1), size=12, bold=True, color=ACCENT)
    p2 = para(tf); p2.space_before = Pt(4); run(p2, t, size=13.5, bold=True, color=INK)
    p3 = para(tf); p3.space_before = Pt(4); run(p3, d, size=11.5, color=GREY)
img = os.path.join(DIAG, "critic_loop.png")
iw = Inches(10.0)
iy = gy + gh + Inches(0.25)
s.shapes.add_picture(img, (SW - iw) / 2, iy, width=iw)

# =====================================================================
# SLIDE 7 — results (+ metrics strip)
# NOTE: the "VedaGlow Kumkumadi Face Oil." subtitle used to sit in the header
# and overlapped the divider — it now lives fully below the divider.
s = new_slide(); header(s, "RESULTS", "Live run e7b10debbd86.", num="07")
tf = textbox(s, ML, Inches(1.80), CW, Inches(0.38))
p = para(tf, first=True)
run(p, "VedaGlow Kumkumadi Face Oil.", size=17, color=GREY)
tf = textbox(s, ML, Inches(2.28), CW, Inches(0.42))
p = para(tf, first=True)
run(p, "Fictional D2C ayurvedic brand. One brief in \u2014 a full live-mode run, no canned outputs:", size=13, color=GREY)
img = os.path.join(DIAG, "metrics_strip.png")
iw = Inches(10.9)
s.shapes.add_picture(img, (SW - iw) / 2, Inches(2.88), width=iw)
extras = [
    ("10", "live LLM calls", "5 Groq \u00b7 5 Gemini"),
    ("0", "rate-limit hits", "spread across providers"),
    ("0", "retries needed", "clean first pass"),
]
sw3 = (CW - 2 * Inches(0.35)) / 3; ey = Inches(5.22); eh = Inches(1.35)
for i, (big, mid, sub) in enumerate(extras):
    x = ML + i * (sw3 + Inches(0.35))
    c = card(s, x, ey, sw3, eh); soft_shadow(c)
    tf = textbox(s, x + Inches(0.2), ey + Inches(0.18), sw3 - Inches(0.4), eh - Inches(0.35))
    p = para(tf, first=True); p.alignment = PP_ALIGN.CENTER; run(p, big, size=26, bold=True, color=ACCENT)
    p2 = para(tf); p2.alignment = PP_ALIGN.CENTER; run(p2, mid, size=12.5, bold=True, color=INK)
    p3 = para(tf); p3.alignment = PP_ALIGN.CENTER; run(p3, sub, size=11, color=GREY)

# =====================================================================
# SLIDE 8 — validation
s = new_slide(); header(s, "VALIDATION", "The critic caught its own brand violation.", num="08")
c = card(s, ML, BODY_TOP, CW, Inches(2.0), fill=TINT, border=ACCENT); soft_shadow(c)
tf = textbox(s, ML + Inches(0.45), BODY_TOP + Inches(0.3), CW - Inches(0.9), Inches(1.5))
p = para(tf, first=True); run(p, "WhatsApp v1 \u2192 scored 50 tone / 50 voice \u2014 verdict: revise.", size=14, bold=True, color=INK)
p2 = para(tf); p2.space_before = Pt(8)
run(p2, "v1: \u201cHey! I\u2019ve started using VedaGlow\u2019s Kumkumadi Face Oil\u2026\u201d  \u2192  ", size=12.5, color=GREY)
run(p2, "v2: \u201cNamaste \u2014 Kerala-crafted golden elixir\u2026\u201d \u2014 approved.", size=12.5, bold=True, color=ACCENT)
vy = BODY_TOP + Inches(2.3)
vitems = [
    ("45/45 pytest green", "hermetic suite \u2014 no keys needed"),
    ("Fault isolation", "one node failure can\u2019t kill a run"),
    ("Retry with backoff", "2s / 4s / 8s \u00b7 honors Retry-After"),
]
vw = (CW - 2 * Inches(0.35)) / 3; vh = Inches(1.5)
for i, (t, d) in enumerate(vitems):
    x = ML + i * (vw + Inches(0.35))
    c = card(s, x, vy, vw, vh); soft_shadow(c)
    tf = textbox(s, x + Inches(0.3), vy + Inches(0.24), vw - Inches(0.6), vh - Inches(0.45))
    p = para(tf, first=True); run(p, t, size=13.5, bold=True, color=INK)
    p2 = para(tf); p2.space_before = Pt(5); run(p2, d, size=12, color=GREY)

# =====================================================================
# SLIDE 9 — applications
s = new_slide(); header(s, "APPLICATIONS", "Where MarketMind AI goes to work.", num="09")
apps = [
    ("D2C brand launches", "A new product brief becomes a full launch campaign \u2014 video concepts, social copy, SEO, localized for each market."),
    ("Agency white-label", "Agencies run client campaigns on the platform; the client view is already stakeholder-ready, shareable by link."),
    ("Multi-region campaigns", "One brief, culturally re-aligned per market \u2014 Diwali for India, holiday gifting for the US, computed on one grid."),
]
gw = (CW - 2 * Inches(0.35)) / 3; gy = BODY_TOP; gh = Inches(2.9)
for i, (t, d) in enumerate(apps):
    x = ML + i * (gw + Inches(0.35))
    c = card(s, x, gy, gw, gh); soft_shadow(c)
    tf = textbox(s, x + Inches(0.32), gy + Inches(0.3), gw - Inches(0.64), gh - Inches(0.6))
    p = para(tf, first=True); run(p, "0%d" % (i + 1), size=13, bold=True, color=ACCENT)
    p2 = para(tf); p2.space_before = Pt(6); run(p2, t, size=15, bold=True, color=INK)
    p3 = para(tf); p3.space_before = Pt(8); run(p3, d, size=12.5, color=GREY)

# =====================================================================
# SLIDE 10 — future scope
s = new_slide(); header(s, "FUTURE SCOPE", "What comes after the hackathon.", num="10")
future = [
    ("Visual Designer agent", "Renders platform ad creatives via Hugging Face FLUX \u2014 the agent authors, the API renders."),
    ("Video generation", "Veo / Gemini clips when billing allows \u2014 concepts are already shot-list ready."),
    ("Scheduled trend refresh", "Market intel re-runs weekly; campaigns stay culturally current."),
    ("Run A/B comparison", "Two briefs side by side \u2014 the critic judges the showdown."),
    ("Cost tracker", "Tokens \u00d7 provider pricing per run: \u201cthis campaign cost \u20b9X\u201d."),
    ("Brand memory", "Persistent memory across campaigns, with conflict resolution."),
]
cw3 = (CW - 2 * Inches(0.35)) / 3; chh = Inches(1.42)
for i, (t, d) in enumerate(future):
    x, y = ML + (i % 3) * (cw3 + Inches(0.35)), BODY_TOP + (i // 3) * (chh + Inches(0.3))
    c = card(s, x, y, cw3, chh); soft_shadow(c)
    tf = textbox(s, x + Inches(0.3), y + Inches(0.24), cw3 - Inches(0.6), chh - Inches(0.45))
    p = para(tf, first=True); run(p, t, size=13.5, bold=True, color=INK)
    p2 = para(tf); p2.space_before = Pt(5); run(p2, d, size=12, color=GREY)

# =====================================================================
# SLIDE 11 — conclusion
s = new_slide(); header(s, "CONCLUSION", "The takeaway.", num="11")
tf = textbox(s, ML, BODY_TOP + Inches(0.35), CW, Inches(1.2))
p = para(tf, first=True)
run(p, "Brief in. Judged campaign out. In the open.", size=30, bold=True, color=INK)
tf = textbox(s, ML, BODY_TOP + Inches(1.9), CW, Inches(2.5))
bullet_box(tf, [
    ("Eight specialized agents", "do the work of an agency \u2014 visibly, on a live mission-control dashboard."),
    ("A critic guarantees quality;", "math guarantees the schedule \u2014 zero-LLM engines, zero tokens."),
    ("Localization makes it land", "in every market \u2014 culturally re-aligned, not translated."),
], size=14, gap=12)

# =====================================================================
# SLIDE 12 — thank you / Q&A
s = new_slide()
tf = textbox(s, ML, Inches(2.0), CW, Inches(3.5))
p = para(tf, first=True); p.alignment = PP_ALIGN.CENTER
run(p, "Thank you.", size=54, bold=True, color=INK)
p2 = para(tf); p2.alignment = PP_ALIGN.CENTER; p2.space_before = Pt(14)
run(p2, "Questions?", size=26, color=ACCENT)
p3 = para(tf); p3.alignment = PP_ALIGN.CENTER; p3.space_before = Pt(20)
run(p3, "MarketMind AI \u2014 live demo ready \u00b7 poster \u00b7 prototype \u00b7 90-second tour video", size=13, color=GREY)
tf2 = textbox(s, SW - MR - Inches(0.8), SH - Inches(0.62), Inches(0.8), Inches(0.4))
p = para(tf2, first=True); p.alignment = PP_ALIGN.RIGHT; run(p, "12", size=15, bold=True, color=ACCENT)

OUT = os.path.join(HERE, "marketmind-ai-pitch-v3.pptx")
prs.save(OUT)
print("saved", OUT, ",", len(prs.slides._sldIdLst), "slides")

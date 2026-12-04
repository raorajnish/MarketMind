#!/usr/bin/env python3
"""Build the SECOND pitch deck — formal academic flow (PS, problems, solution,
working, flows, future scope, conclusion, references).

Rebuild: python3 build_deck_v2.py  ->  campaign-engine-pitch-v2-flow.pptx
Design matches campaign-engine-pitch-light.pptx (warm white, ink, deep sage).
"""
import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR

HERE = os.path.dirname(os.path.abspath(__file__))

# ---------- palette (same as light deck) ----------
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
    run(p, "CAMPAIGN ENGINE  \u00b7  HACKATHON BUILD", size=9, color=RGBColor(0xBB,0xBB,0xBB))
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

# =====================================================================
# SLIDE 1 — title
s = new_slide()
tf = textbox(s, ML, Inches(1.55), CW, Inches(4))
p = para(tf, first=True); run(p, "HACKATHON 2026", size=12, bold=True, color=ACCENT)
p2 = para(tf); p2.space_before = Pt(10); run(p2, "Campaign Engine", size=56, bold=True, color=INK)
p3 = para(tf); p3.space_before = Pt(6); run(p3, "One brief. Eight agents. A full campaign.", size=22, color=ACCENT)
p4 = para(tf); p4.space_before = Pt(14)
run(p4, "An autonomous multi-agent creative, marketing & campaign engine — ten specialized agents turn a single product brief into a complete, culturally-localized campaign, judged in the open.", size=14, color=GREY)
p5 = para(tf); p5.space_before = Pt(18); run(p5, "Built by Rajnish Rao", size=12, color=FAINT)
tf2 = textbox(s, SW - MR - Inches(0.8), SH - Inches(0.62), Inches(0.8), Inches(0.4))
p = para(tf2, first=True); p.alignment = PP_ALIGN.RIGHT; run(p, "01", size=15, bold=True, color=ACCENT)

# =====================================================================
# SLIDE 2 — problem statement (the actual PS2)
s = new_slide(); header(s, "PROBLEM STATEMENT 2", "The brief we were given.", num="02")
c = card(s, ML, BODY_TOP, CW, Inches(2.05), fill=TINT, border=ACCENT); soft_shadow(c)
tf = textbox(s, ML + Inches(0.4), BODY_TOP + Inches(0.3), CW - Inches(0.8), Inches(1.6))
p = para(tf, first=True)
run(p, "\u201cAutonomous AI Creative, Marketing & Campaign Engine\u201d \u2014 an enterprise-grade multi-agent generative marketing system that turns a single product/business input into a multi-channel, culturally localized digital marketing campaign, coordinated by at least 8 specialized AI agents, with an observability dashboard.", size=14.5, color=INK)
rules = [
    ("Absolute role segregation \u2014", "single-prompt chains masquerading as multiple agents score zero."),
    ("No-LLM guardrails \u2014", "the PageRank keyword engine and timing optimizer must be pure algorithms."),
    ("Mandatory critic refinement \u2014", "the Critic must force at least one downstream redesign."),
]
ry = BODY_TOP + Inches(2.35)
tf = textbox(s, ML, ry, CW, Inches(2.2))
bullet_box(tf, rules, size=13, gap=9)
tf = textbox(s, ML, SH - Inches(1.15), CW, Inches(0.5))
p = para(tf, first=True)
run(p, "Deliverables: ", size=12.5, bold=True, color=INK)
run(p, "deployed multi-agent prototype \u00b7 dual dashboard views \u00b7 architectural pitch deck \u00b7 3\u20135 min demo video", size=12.5, color=GREY)

# =====================================================================
# SLIDE 3 — problems in current solutions
s = new_slide(); header(s, "PROBLEMS IN CURRENT SOLUTIONS", "Why the old ways fail.", num="03")
problems = [
    ("Agencies are slow & expensive", "Weeks of turnaround and retainer fees \u2014 every campaign iteration costs more."),
    ("Single-prompt AI wrappers", "One giant prompt pretending to be a team: no role separation, no accountability."),
    ("AI black boxes", "Output appears with no trace of who did what \u2014 or whether it is any good."),
    ("Localization as afterthought", "Translation \u2260 adaptation. One generic campaign copy-pasted across cultures falls flat."),
]
gw, gh = (CW - Inches(0.4)) / 2, Inches(1.7)
for i, (t, d) in enumerate(problems):
    x, y = ML + (i % 2) * (gw + Inches(0.4)), BODY_TOP + (i // 2) * (gh + Inches(0.35))
    c = card(s, x, y, gw, gh); soft_shadow(c)
    tf = textbox(s, x + Inches(0.32), y + Inches(0.28), gw - Inches(0.64), gh - Inches(0.5))
    p = para(tf, first=True); run(p, t, size=15, bold=True, color=INK)
    p2 = para(tf); p2.space_before = Pt(6); run(p2, d, size=12.5, color=GREY)

# =====================================================================
# SLIDE 4 — our solution
s = new_slide(); header(s, "OUR SOLUTION", "An autonomous creative agency in software.", num="04")
tf = textbox(s, ML, BODY_TOP, CW, Inches(0.7))
p = para(tf, first=True)
run(p, "Campaign Engine: ten specialized AI agents, orchestrated by LangGraph, turn one product brief into a complete, culturally-localized, critic-judged campaign \u2014 while you watch every step live.", size=13.5, color=GREY)
diffs = [
    ("10 role-segregated agents", "Each with its own system prompt and input slice; blackboard communication only."),
    ("AI critic judge", "Scores every asset on a 5-dimension rubric \u2014 weak work is revised, never shipped."),
    ("Zero-LLM deterministic engines", "PageRank keywords + timing optimizer: provable, instant, and free."),
    ("Live mission control", "Every action streamed as events; honest live | demo badging throughout."),
]
gw = (CW - 3 * Inches(0.35)) / 4; gy = BODY_TOP + Inches(0.95); gh = Inches(2.6)
for i, (t, d) in enumerate(diffs):
    x = ML + i * (gw + Inches(0.35))
    c = card(s, x, gy, gw, gh); soft_shadow(c)
    tf = textbox(s, x + Inches(0.3), gy + Inches(0.28), gw - Inches(0.6), gh - Inches(0.5))
    p = para(tf, first=True); run(p, "0%d" % (i + 1), size=13, bold=True, color=ACCENT)
    p2 = para(tf); p2.space_before = Pt(6); run(p2, t, size=14, bold=True, color=INK)
    p3 = para(tf); p3.space_before = Pt(6); run(p3, d, size=12, color=GREY)

# =====================================================================
# SLIDE 5 — working: the 10 nodes + architecture diagram
s = new_slide(); header(s, "WORKING", "Ten nodes. One pipeline.", num="05")
nodes = [
    ("Market Intel", False), ("Brand Architect", False), ("Video Director", False),
    ("Social Copywriter", False), ("SEO Strategist", False),
    ("Keyword Graph \u2205", False), ("Timing Optimizer \u2205", False),
    ("Critic \u25c6", True), ("Localization", False), ("Account Mgr", False),
]
nw = (CW - 4 * Inches(0.22)) / 5; nh = Inches(0.52)
for i, (name, hl) in enumerate(nodes):
    x = ML + (i % 5) * (nw + Inches(0.22))
    y = BODY_TOP + (i // 5) * (nh + Inches(0.14))
    c = card(s, x, y, nw, nh, fill=(TINT if hl else CARD),
             border=(ACCENT if hl else BORDER))
    tf = textbox(s, x + Inches(0.1), y + Inches(0.08), nw - Inches(0.2), nh - Inches(0.14))
    p = para(tf, first=True); p.alignment = PP_ALIGN.CENTER
    run(p, name, size=11.5, bold=True, color=(ACCENT if hl else INK))
ORCH = os.path.join(HERE, "diagrams/media-generation-orchestration-diagram-light-v2-0-269c290e-74b1-43fa-954a-68e16f677e64.png")
img_w = Inches(7.6)
pic_y = BODY_TOP + Inches(1.5)
s.shapes.add_picture(ORCH, (SW - img_w) / 2, pic_y, width=img_w)
tf = textbox(s, ML, SH - Inches(0.95), CW, Inches(0.4))
p = para(tf, first=True); p.alignment = PP_ALIGN.CENTER
run(p, "LangGraph routes typed artifacts along explicit edges \u2014 critiques return to the origin agent only; \u2205 nodes run pure algorithms with zero LLM calls.", size=12, color=GREY)

# =====================================================================
# SLIDE 6 — flows: control flow + event flow
s = new_slide(); header(s, "FLOWS", "Control flow and event flow.", num="06")
FLOW_A = os.path.join(HERE, "diagrams/media-generation-flow-control-light-0-70140e8a-c5ab-47d5-8963-43af305ceb6a.png")
FLOW_B = os.path.join(HERE, "diagrams/media-generation-flow-events-light-0-5951b4c1-2523-4e13-a8d9-b0a9bbd7549f.png")
fw = (CW - Inches(0.4)) / 2; fy = BODY_TOP + Inches(0.1)
for i, (img, cap) in enumerate([(FLOW_A, "(a) Control flow \u2014 how a brief becomes a campaign"),
                                (FLOW_B, "(b) Event flow \u2014 how every action becomes observable")]):
    x = ML + i * (fw + Inches(0.4))
    c = card(s, x, fy, fw, Inches(3.9)); soft_shadow(c)
    s.shapes.add_picture(img, x + Inches(0.25), fy + Inches(0.25), width=fw - Inches(0.5))
    tf = textbox(s, x + Inches(0.25), fy + Inches(3.28), fw - Inches(0.5), Inches(0.5))
    p = para(tf, first=True); run(p, cap, size=11.5, color=GREY)

# =====================================================================
# SLIDE 7 — deterministic core
s = new_slide(); header(s, "DETERMINISTIC CORE", "Real algorithms. Zero LLM.", num="07")
DETER = os.path.join(HERE, "diagrams/deterministic-diagram-light-trimmed.png")
img_w = Inches(6.6)
s.shapes.add_picture(DETER, ML, BODY_TOP + Inches(0.05), width=img_w)
bx = ML + img_w + Inches(0.45); bw = SW - MR - bx
tf = textbox(s, bx, BODY_TOP + Inches(0.3), bw, Inches(4.2))
bullet_box(tf, [
    ("NetworkX PageRank keyword engine.", "co-occurrence graph over campaign text, ranked \u2014 18 keywords scored in the demo, no LLM involved."),
    ("Timing optimizer.", "30-day channel \u00d7 region posting grid computed with NumPy/Pandas from engagement weights."),
    ("Why it matters.", "deterministic = provable, instant, and free. An AST import-guard test fails the build if LLM code sneaks in."),
], size=12.5, gap=12)

# =====================================================================
# SLIDE 8 — results / demo
s = new_slide(); header(s, "RESULTS", "The VedaGlow demo run.", num="08")
tf = textbox(s, ML, BODY_TOP, CW, Inches(0.5))
p = para(tf, first=True)
run(p, "Fictional D2C ayurvedic brand \u2014 kumkumadi face oil. One brief in:", size=13, color=GREY)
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
run(p2, "The Critic scored a WhatsApp draft below threshold (\u226575 approve / 60\u201374 revise / <60 escalate), sent it back with notes, and approved the revision \u2014 the whole loop visible on the dashboard with a before/after diff.", size=12.5, color=GREY)

# =====================================================================
# SLIDE 9 — future scope
s = new_slide(); header(s, "FUTURE SCOPE", "Where this goes next.", num="09")
future = [
    ("Visual & UGC assets", "Gemini image generation for ad creatives and UGC narratives."),
    ("Video generation", "Veo / Gemini Omni clips when billing allows \u2014 minutes per clip today."),
    ("More regions & channels", "Beyond IN + US; email, SMS and push added to the mix."),
    ("Brand memory", "Persistent memory across campaigns, with conflict resolution."),
    ("A/B testing", "The critic as judge over variant showdowns."),
    ("Autopilot + deployment", "Scheduled runs and a public deployed prototype."),
]
cw3 = (CW - 2 * Inches(0.35)) / 3; chh = Inches(1.42)
for i, (t, d) in enumerate(future):
    x, y = ML + (i % 3) * (cw3 + Inches(0.35)), BODY_TOP + (i // 3) * (chh + Inches(0.3))
    c = card(s, x, y, cw3, chh); soft_shadow(c)
    tf = textbox(s, x + Inches(0.3), y + Inches(0.24), cw3 - Inches(0.6), chh - Inches(0.45))
    p = para(tf, first=True); run(p, t, size=13.5, bold=True, color=INK)
    p2 = para(tf); p2.space_before = Pt(5); run(p2, d, size=12, color=GREY)

# =====================================================================
# SLIDE 10 — conclusion
s = new_slide(); header(s, "CONCLUSION", "The takeaway.", num="10")
tf = textbox(s, ML, BODY_TOP + Inches(0.35), CW, Inches(1.2))
p = para(tf, first=True)
run(p, "Brief in. Judged campaign out. In the open.", size=30, bold=True, color=INK)
tf = textbox(s, ML, BODY_TOP + Inches(1.9), CW, Inches(2.5))
bullet_box(tf, [
    ("Ten specialized agents", "do the work of an agency \u2014 visibly, on a live dashboard."),
    ("A critic guarantees quality;", "math guarantees the schedule \u2014 zero-LLM engines, zero tokens."),
    ("Localization makes it land", "in every market \u2014 adapted, not translated."),
], size=14, gap=12)

# =====================================================================
# SLIDE 11 — references
s = new_slide(); header(s, "REFERENCES", "Built on open foundations.", num="11")
refs = [
    ("LangGraph", "langchain.com/langgraph", "multi-agent orchestration"),
    ("FastAPI", "fastapi.tiangolo.com", "async backend + SSE"),
    ("React", "react.dev", "mission-control UI"),
    ("Groq", "groq.com", "fast LLM inference"),
    ("OpenAI", "openai.com", "GPT models"),
    ("Google Gemini", "ai.google.dev", "text \u00b7 image \u00b7 video models"),
    ("NetworkX", "networkx.org", "PageRank keyword graph"),
    ("NumPy", "numpy.org", "timing optimizer"),
    ("Pandas", "pandas.pydata.org", "30-day grid"),
    ("SQLite", "sqlite.org", "run store"),
    ("Server-Sent Events", "html.spec.whatwg.org", "live event streaming"),
]
cw2 = (CW - Inches(0.4)) / 2; ry2 = BODY_TOP + Inches(0.1)
cols = [refs[:6], refs[6:]]
for i, col in enumerate(cols):
    x = ML + i * (cw2 + Inches(0.4))
    c = card(s, x, ry2, cw2, Inches(4.35)); soft_shadow(c)
    tf = textbox(s, x + Inches(0.4), ry2 + Inches(0.3), cw2 - Inches(0.8), Inches(3.9))
    for j, (name, url, note) in enumerate(col):
        q = para(tf, first=(j == 0)); q.space_after = Pt(9)
        run(q, "\u25b8  ", size=12.5, color=ACCENT)
        run(q, name + "  ", size=12.5, bold=True, color=INK)
        run(q, url + "  ", size=12, color=ACCENT)
        run(q, "\u2014 " + note, size=12, color=GREY)

OUT = os.path.join(HERE, "campaign-engine-pitch-v2-flow.pptx")
prs.save(OUT)
print("saved", OUT, ",", len(prs.slides._sldIdLst), "slides")

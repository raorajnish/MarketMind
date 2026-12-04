#!/usr/bin/env python3
"""Build the v3 pitch deck — MarketMind AI, official presentation requirements.

Sections: Title, Problem identification, Objectives, Methodology (+architecture),
Innovation (+critic loop), Results (+metrics), Validation, Applications,
Future scope, Conclusion, Thank you/Q&A — 12 slides, light Apple-keynote theme.

Diagrams are drawn with matplotlib into demo/diagrams_v3/ in the same
restrained sage/slate palette, then embedded.

Rebuild: python3 build_deck_v3.py  ->  marketmind-ai-pitch-v3.pptx
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
import matplotlib.patheffects as pe

HERE = os.path.dirname(os.path.abspath(__file__))
DIAG = os.path.join(HERE, "diagrams_v3")
os.makedirs(DIAG, exist_ok=True)

# ---------- shared diagram style ----------
BG      = "#FAFAF8"
INK     = "#111111"
GREY    = "#555555"
FAINT   = "#999999"
ACCENT  = "#3F6B4F"
SAGE    = "#8BA895"
SAGE_LT = "#EFF4F0"
CARD    = "#FFFFFF"
BORDER  = "#E3E3E0"
WARN    = "#A86A3F"   # muted amber for "before" side

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans"],
    "figure.facecolor": BG,
    "axes.facecolor": BG,
})

def rbox(ax, xy, w, h, face=CARD, edge=BORDER, lw=1.2, alpha=1.0, z=2):
    b = FancyBboxPatch(xy, w, h, boxstyle="round,pad=0.015,rounding_size=0.09",
                       facecolor=face, edgecolor=edge, linewidth=lw,
                       alpha=alpha, zorder=z)
    ax.add_patch(b)
    return b

def txt(ax, x, y, s, size=11, color=INK, weight="normal", ha="center", va="center", z=3, style="normal"):
    ax.text(x, y, s, fontsize=size, color=color, weight=weight, ha=ha, va=va,
            zorder=z, style=style, linespacing=1.35)

def arrow(ax, x0, y0, x1, y1, color=ACCENT, lw=1.6, z=2, style="-"):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle="-|>", color=color, lw=lw,
                                linestyle=style, shrinkA=2, shrinkB=4), zorder=z)

def finalize(fig, path):
    fig.tight_layout(pad=0.6)
    fig.savefig(path, dpi=150, facecolor=BG)
    plt.close(fig)
    print("diagram:", path)

# =====================================================================
# DIAGRAM 1 — before / after
# =====================================================================
def diagram_before_after():
    fig, ax = plt.subplots(figsize=(11.9, 4.4))
    ax.set_xlim(0, 12); ax.set_ylim(0, 4.4); ax.axis("off")

    # ---- BEFORE (left) ----
    txt(ax, 2.9, 4.05, "BEFORE — single-prompt tools", size=13, weight="bold", color=WARN)
    rbox(ax, (1.55, 2.55), 2.7, 0.85, face=CARD, edge=WARN, lw=1.6)
    txt(ax, 2.9, 2.98, "Single prompt", size=12, weight="bold")
    scattered = [
        (0.35, 1.55, "generic post"), (2.15, 1.15, "off-brand copy"),
        (3.95, 1.55, "random blog"), (1.25, 0.35, "mistimed ad"),
        (3.35, 0.35, "unlocalized"),
    ]
    for (x, y, label) in scattered:
        rbox(ax, (x, y), 1.5, 0.62, face="#F4F1EC", edge="#D8D2C4")
        txt(ax, x + 0.75, y + 0.31, label, size=9.5, color=GREY)
        arrow(ax, 2.9, 2.55, x + 0.75, y + 0.62, color="#C9BFA9", lw=1.2)
    txt(ax, 2.9, 0.02, "disconnected · no brand memory · black box", size=10, color=WARN, style="italic", va="bottom")

    # divider
    ax.plot([5.95, 5.95], [0.15, 3.9], color=BORDER, lw=1.5, zorder=1)

    # ---- AFTER (right) ----
    txt(ax, 9.05, 4.05, "AFTER — MarketMind AI", size=13, weight="bold", color=ACCENT)
    rbox(ax, (6.75, 2.55), 1.7, 0.85, face=CARD, edge=ACCENT, lw=1.6)
    txt(ax, 7.6, 2.98, "Brief", size=12, weight="bold")
    rbox(ax, (8.85, 2.35), 2.75, 1.25, face=SAGE_LT, edge=ACCENT, lw=1.8)
    txt(ax, 10.22, 3.25, "8 agents + critic", size=12, weight="bold", color=ACCENT)
    txt(ax, 10.22, 2.82, "role-segregated · judged", size=10, color=GREY)
    arrow(ax, 8.45, 2.98, 8.85, 2.98, color=ACCENT, lw=2)
    outs = [("video ×2", 6.55), ("social ×3", 7.85), ("SEO ×1", 9.15), ("IN + US ×12", 10.45)]
    for (label, x) in outs:
        rbox(ax, (x, 1.15), 1.2, 0.62, face=CARD, edge=ACCENT)
        txt(ax, x + 0.6, 1.46, label, size=9.5, color=INK)
        arrow(ax, 10.22, 2.35, x + 0.6, 1.77, color=SAGE, lw=1.4)
    txt(ax, 9.05, 0.55, "18 judged assets", size=11, weight="bold", color=ACCENT)
    txt(ax, 9.05, 0.02, "orchestrated · critic-scored · localized", size=10, color=ACCENT, style="italic", va="bottom")

    finalize(fig, os.path.join(DIAG, "before_after.png"))

# =====================================================================
# DIAGRAM 2 — system architecture
# =====================================================================
def diagram_architecture():
    fig, ax = plt.subplots(figsize=(11.9, 6.0))
    ax.set_xlim(0, 12); ax.set_ylim(0, 6.0); ax.axis("off")

    # brief (top)
    rbox(ax, (4.9, 5.0), 2.2, 0.7, face=CARD, edge=ACCENT, lw=1.8)
    txt(ax, 6.0, 5.35, "Product brief", size=12.5, weight="bold")
    arrow(ax, 6.0, 5.0, 6.0, 4.55, color=ACCENT, lw=2)

    # blackboard spine
    rbox(ax, (2.2, 3.55), 7.6, 0.95, face=SAGE_LT, edge=ACCENT, lw=1.8)
    txt(ax, 6.0, 4.18, "CampaignState — typed blackboard", size=12.5, weight="bold", color=ACCENT)
    txt(ax, 6.0, 3.82, "each agent reads only its declared input slice", size=10.5, color=GREY)

    # agent lanes (6 groups)
    lanes = [
        ("INTEL", ["Market Intel", "Brand Architect"]),
        ("CREATE", ["Video Director", "Social Copywriter", "SEO Strategist"]),
        ("OPTIMIZE ∅", ["Keyword Graph", "Timing Grid"]),
        ("JUDGE ◆", ["Critic"]),
        ("LOCALIZE", ["Localization"]),
        ("DELIVER", ["Account Mgr"]),
    ]
    # agent lanes: uniform boxes on one shared baseline, equal-length arrows
    x0, gw, gap = 0.25, 1.72, 0.22
    lane_top, lane_bot = 2.62, 0.94
    bh = lane_top - lane_bot
    for i, (lane, agents) in enumerate(lanes):
        x = x0 + i * (gw + gap)
        y = lane_bot
        rbox(ax, (x, y), gw, bh, face=CARD, edge=BORDER)
        txt(ax, x + gw / 2, y + bh - 0.22, lane, size=9, weight="bold", color=ACCENT)
        for j, a in enumerate(agents):
            txt(ax, x + gw / 2, y + bh - 0.55 - j * 0.40, a, size=9.5, color=INK)
        # double arrow lane <-> blackboard (identical length for every lane)
        cx = x + gw / 2
        arrow(ax, cx, 3.55, cx, lane_top, color=SAGE, lw=1.3)
        arrow(ax, cx, lane_top, cx, 3.55, color=SAGE, lw=1.3)

    # critic revise loop: dashed line runs BELOW the lanes so it never
    # crosses the vertical arrows; JUDGE -> CREATE (origin agent only)
    judge_cx = x0 + 3 * (gw + gap) + gw / 2
    create_cx = x0 + 1 * (gw + gap) + gw / 2
    ry = 0.60
    ax.annotate("", xy=(create_cx + gw / 2, ry), xytext=(judge_cx - gw / 2, ry),
                arrowprops=dict(arrowstyle="-|>", color=ACCENT, lw=1.6,
                                linestyle=(0, (5, 4)), shrinkA=2, shrinkB=4), zorder=2)
    txt(ax, (judge_cx + create_cx) / 2, ry + 0.18, "revise → origin agent only", size=10, color=ACCENT, style="italic")

    # client package: right side under LOCALIZE, fed by one clean vertical arrow
    localize_cx = x0 + 4 * (gw + gap) + gw / 2
    arrow(ax, localize_cx, lane_bot, localize_cx, 0.68, color=ACCENT, lw=2)
    rbox(ax, (localize_cx - 1.7, 0.06), 3.4, 0.60, face=ACCENT, edge=ACCENT, lw=1.5)
    txt(ax, localize_cx, 0.36, "Client package — 18 assets · IN + US", size=11, weight="bold", color="white")

    finalize(fig, os.path.join(DIAG, "architecture.png"))

# =====================================================================
# DIAGRAM 3 — critic loop sequence
# =====================================================================
def diagram_critic_loop():
    fig, ax = plt.subplots(figsize=(11.9, 3.6))
    ax.set_xlim(0, 12); ax.set_ylim(0, 3.6); ax.axis("off")

    steps = [
        ("Draft asset", "agent writes v1", CARD, INK),
        ("5-axis score", "tone · claims · CTA\nplatform fit · voice", CARD, INK),
        ("Verdict", "≥75 approve\n60–74 revise\n<60 escalate", SAGE_LT, ACCENT),
        ("Revise", "feedback →\norigin agent only", CARD, INK),
        ("v2", "rewritten draft", CARD, INK),
        ("Approve ✓", "ships to client", ACCENT, "white"),
    ]
    bw, bh, gap = 1.50, 1.60, 0.45
    total = 6 * bw + 5 * gap
    x0 = (12 - total) / 2
    y = 1.45
    for i, (title, sub, face, tcol) in enumerate(steps):
        x = x0 + i * (bw + gap)
        ec = ACCENT if face == ACCENT else (ACCENT if i == 2 else BORDER)
        rbox(ax, (x, y), bw, bh, face=face, edge=ec, lw=1.8 if face in (ACCENT, SAGE_LT) else 1.2)
        tw = "bold"
        txt(ax, x + bw / 2, y + bh - 0.45, title, size=11.5, weight=tw, color=tcol)
        txt(ax, x + bw / 2, y + 0.58, sub, size=9.5, color=(tcol if tcol != INK else GREY))
        if i < 5:
            arrow(ax, x + bw, y + bh / 2, x + bw + gap, y + bh / 2, color=ACCENT, lw=1.8)

    txt(ax, 6.0, 0.62, "Real run: WhatsApp v1 scored 50 tone / 50 voice → revised → v2 approved",
        size=11, color=ACCENT, style="italic", weight="bold")
    finalize(fig, os.path.join(DIAG, "critic_loop.png"))

# =====================================================================
# DIAGRAM 4 — metrics strip
# =====================================================================
def diagram_metrics():
    fig, ax = plt.subplots(figsize=(11.9, 2.3))
    ax.set_xlim(0, 12); ax.set_ylim(0, 2.3); ax.axis("off")

    stats = [
        ("10/10", "nodes completed"),
        ("18", "assets · 6 global + 6 IN + 6 US"),
        ("318", "events streamed"),
        ("45/45", "pytest green"),
    ]
    bw, gap = 2.35, 0.35
    total = 4 * bw + 3 * gap
    x0 = (12 - total) / 2
    for i, (big, label) in enumerate(stats):
        x = x0 + i * (bw + gap)
        rbox(ax, (x, 0.25), bw, 1.8, face=CARD, edge=BORDER)
        txt(ax, x + bw / 2, 1.45, big, size=30, weight="bold", color=ACCENT)
        txt(ax, x + bw / 2, 0.72, label, size=10.5, color=GREY)
    finalize(fig, os.path.join(DIAG, "metrics_strip.png"))


if __name__ == "__main__":
    diagram_before_after()
    diagram_architecture()
    diagram_critic_loop()
    diagram_metrics()
    print("all diagrams done ->", DIAG)

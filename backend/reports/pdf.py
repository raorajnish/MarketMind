"""PDF brand-deck generator — renders the shared client report
(see backend/reports/client_report.py) as a one-click brand deck.

Built on fpdf2 with core fonts only (no heavy HTML stack). All text is
sanitized to latin-1 since core fonts can't do unicode; common symbols
(₹, em-dash, emoji) are mapped or stripped deterministically.
"""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from fpdf import FPDF

BRAND = "MarketMind AI"

# Rendered campaign visuals live here (written by the Visual Designer node).
ASSETS_DIR = Path(__file__).resolve().parent.parent / "data" / "assets"

# Deterministic unicode -> latin-1 mapping for core-font rendering.
_REPLACEMENTS = {
    "₹": "Rs. ", "—": "-", "–": "-", "―": "-",
    "\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'",
    "•": "-", "…": "...", "✓": "[x]", "✗": "[ ]", "★": "*",
    "→": "->", "←": "<-", "’": "'",
}


def clean(text: object) -> str:
    s = str(text or "")
    for src, dst in _REPLACEMENTS.items():
        s = s.replace(src, dst)
    # strip emoji / anything outside latin-1
    s = re.sub(r"[^\x09\x0a\x0d\x20-\xff]", "", s)
    return s.encode("latin-1", "replace").decode("latin-1")


class Deck(FPDF):
    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(140, 140, 140)
        self.cell(0, 10, f"{BRAND}  |  page {self.page_no()}/{{nb}}", align="C")

    # -- building blocks -------------------------------------------------
    def brand_header(self):
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(90, 90, 160)
        self.cell(0, 8, clean(BRAND), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(200, 200, 220)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(4)

    def h1(self, text: str):
        self.set_font("Helvetica", "B", 22)
        self.set_text_color(20, 20, 25)
        self.multi_cell(0, 10, clean(text))
        self.ln(2)

    def h2(self, text: str):
        self.ln(4)
        if self.get_y() > 245:
            self.add_page()
        self.set_font("Helvetica", "B", 14)
        self.set_text_color(40, 40, 60)
        self.cell(0, 9, clean(text), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(220, 220, 230)
        self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
        self.ln(3)

    def h3(self, text: str):
        if self.get_y() > 250:
            self.add_page()
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(60, 60, 80)
        self.cell(0, 7, clean(text), new_x="LMARGIN", new_y="NEXT")
        self.ln(1)

    def body(self, text: str, italic: bool = False):
        self.set_font("Helvetica", "I" if italic else "", 10)
        self.set_text_color(50, 50, 55)
        self.multi_cell(0, 5.5, clean(text))
        self.ln(1)

    def bullet(self, text: str, indent: int = 10):
        # Reset x explicitly: multi_cell leaves the cursor at the right
        # margin, so a second bullet would compute a negative width.
        self.set_x(self.l_margin + indent)
        self.set_font("Helvetica", "", 10)
        self.set_text_color(50, 50, 55)
        self.multi_cell(
            w=self.w - self.r_margin - self.l_margin - indent,
            h=5.5,
            text=clean("- " + text),
            new_x="LMARGIN",
            new_y="NEXT",
        )

    def meta(self, text: str):
        self.set_font("Helvetica", "", 9)
        self.set_text_color(120, 120, 130)
        self.cell(0, 6, clean(text), new_x="LMARGIN", new_y="NEXT")


def _asset_type_label(t: str) -> str:
    return (t or "asset").replace("_", " ").title()


def _is_visual(a: dict) -> bool:
    return "image" in (a.get("type") or "").lower()


def _render_image(pdf: Deck, a: dict, o: dict):
    """Campaign visual: embed the rendered PNG; degrade to prompt + note."""
    title = o.get("title") or a.get("title") or "Campaign visual"
    pdf.h3(str(title))
    embedded = False
    rel = o.get("file")  # "<run_id>/<asset_id>.png" under ASSETS_DIR
    if rel:
        p = (ASSETS_DIR / str(rel)).resolve()
        try:
            p.relative_to(ASSETS_DIR.resolve())
            is_ok = p.is_file()
        except ValueError:
            is_ok = False
        if is_ok:
            try:
                if pdf.get_y() > 200:
                    pdf.add_page()
                pdf.image(str(p), x=30, w=150)
                pdf.ln(3)
                embedded = True
            except Exception:  # noqa: BLE001 — degrade to text below
                embedded = False
    if o.get("prompt"):
        pdf.body("Prompt: " + str(o["prompt"]), italic=True)
    mode = o.get("image_mode") or "demo"
    model = o.get("model") or ""
    pdf.meta(f"{model}  |  {mode}".strip(" |"))
    if not embedded:
        note = o.get("note") or (
            "Render pending — add a Hugging Face key in Settings → API Keys "
            "to generate this visual.")
        pdf.body(str(note), italic=True)


def _render_asset(pdf: Deck, a: dict):
    """Render one asset's full content, sectioned by type."""
    content = a.get("content") or {}
    kind = (a.get("type") or "").lower()
    items = content if isinstance(content, list) else []
    o = content if isinstance(content, dict) else {}

    if "image" in kind:
        _render_image(pdf, a, o)
        return

    def txt(v):
        if isinstance(v, str):
            return v
        if isinstance(v, dict):
            for k in ("text", "copy", "body", "content", "message", "post"):
                if isinstance(v.get(k), str):
                    return v[k]
        return ""

    if "video" in kind:
        concepts = items if items else [o]
        for i, c in enumerate(concepts):
            c = c if isinstance(c, dict) else {}
            if len(concepts) > 1:
                pdf.h3(f"Concept {i + 1}: {c.get('title', '')}")
            elif c.get("title"):
                pdf.h3(str(c["title"]))
            if c.get("logline"):
                pdf.body(str(c["logline"]), italic=True)
            shots = c.get("shots") or []
            if shots:
                pdf.set_font("Helvetica", "B", 10)
                pdf.set_text_color(60, 60, 80)
                pdf.cell(0, 6, "Shot list", new_x="LMARGIN", new_y="NEXT")
                for j, s in enumerate(shots, 1):
                    pdf.bullet(f"{j}. {s}")
            beats = c.get("vo_beats") or []
            if beats:
                pdf.set_font("Helvetica", "B", 10)
                pdf.set_text_color(60, 60, 80)
                pdf.cell(0, 6, "Voice-over beats", new_x="LMARGIN", new_y="NEXT")
                for b in beats:
                    pdf.bullet(str(b))
    elif "blog" in kind or "article" in kind:
        if o.get("title"):
            pdf.h3(str(o["title"]))
        body = str(o.get("body") or txt(content))
        for para in [p.strip() for p in body.split("\n\n") if p.strip()]:
            pdf.body(para)
    else:
        text = txt(content)
        if text:
            pdf.body(text)
        elif o:
            for k, v in o.items():
                if isinstance(v, (str, int, float)) and str(v).strip():
                    pdf.bullet(f"{k}: {v}")


def render_pdf(report: dict) -> bytes:
    """Render the shared client report as a PDF brand deck. Returns bytes."""
    pdf = Deck(format="A4")
    pdf.alias_nb_pages("{nb}")
    pdf.set_auto_page_break(True, margin=20)
    pdf.set_margins(20, 18, 20)

    brief = report.get("brief") or {}
    plan = report.get("plan") or {}
    product = report.get("product_name") or "Untitled campaign"
    created = (report.get("created_at") or "")[:10] or datetime.now().strftime("%Y-%m-%d")

    # ---- cover ---------------------------------------------------------
    pdf.add_page()
    pdf.brand_header()
    pdf.ln(14)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(120, 120, 140)
    pdf.cell(0, 8, "CAMPAIGN BRAND DECK", new_x="LMARGIN", new_y="NEXT")
    pdf.h1(product)
    pdf.meta(f"Prepared {created}  |  Regions: India + United States")
    pdf.ln(4)
    if brief.get("description"):
        pdf.body(brief["description"])
    if plan.get("summary"):
        pdf.ln(2)
        pdf.body(plan["summary"], italic=True)

    # ---- plan ----------------------------------------------------------
    pdf.h2("The plan")
    objectives = plan.get("objectives") or []
    if objectives:
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(60, 60, 80)
        pdf.cell(0, 7, "Objectives", new_x="LMARGIN", new_y="NEXT")
        for ob in objectives:
            pdf.bullet(ob)
        pdf.ln(2)
    if brief.get("target_audience"):
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(60, 60, 80)
        pdf.cell(0, 7, "Audience", new_x="LMARGIN", new_y="NEXT")
        pdf.body(brief["target_audience"])
    channels = plan.get("channels") or []
    if channels:
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(60, 60, 80)
        pdf.cell(0, 7, "Channels", new_x="LMARGIN", new_y="NEXT")
        pdf.body(", ".join(channels))

    # ---- campaign visuals (global — rendered once, not per region) -----
    assets_by_region = report.get("assets_by_region") or {}
    visuals: list = []
    _seen: set = set()
    for a in (assets_by_region.get("IN") or []):
        if _is_visual(a) and a.get("id") not in _seen:
            _seen.add(a.get("id"))
            visuals.append(a)
    if visuals:
        pdf.add_page()
        pdf.h1("Campaign visuals")
        pdf.body(
            "AI-rendered key visuals from the approved campaign "
            "(Hugging Face FLUX.1-schnell). Prompts are written from the "
            "brand constitution; images render only when a key is configured."
        )
        for a in visuals:
            _render_asset(pdf, a)

    # ---- assets by region, then type -----------------------------------
    for region in ("IN", "US"):
        assets = [a for a in (assets_by_region.get(region) or [])
                  if not _is_visual(a)]
        if not assets:
            continue
        pdf.add_page()
        pdf.h1(f"Assets — {'India' if region == 'IN' else 'United States'}")
        # group by type, preserving a sensible order
        order = ["video", "social", "whatsapp", "blog", "tone", "other"]

        def type_rank(a):
            t = (a.get("type") or "").lower()
            for i, key in enumerate(order):
                if key == "other":
                    continue
                if key in t or (key == "social" and any(
                        k in t for k in ("instagram", "linkedin", "post", "tweet"))):
                    return i
            return len(order)

        for a in sorted(assets, key=type_rank):
            pdf.h2(f"{a.get('title') or _asset_type_label(a.get('type', ''))}")
            pdf.meta(
                f"{_asset_type_label(a.get('type', ''))}  |  v{a.get('version', 1)}"
                f"  |  {a.get('status', 'draft')}"
                + (f"  |  {a.get('region')}" if a.get("region") else "")
            )
            pdf.ln(1)
            _render_asset(pdf, a)

    # ---- tone guidelines ------------------------------------------------
    guidelines = report.get("tone_guidelines") or []
    if guidelines:
        pdf.add_page()
        pdf.h1("Tone guidelines")
        pdf.body("Every asset was scored against these rules before release.")
        for g in guidelines:
            pdf.bullet(g)

    # ---- keyword highlights ---------------------------------------------
    highlights = report.get("keyword_highlights") or []
    if highlights:
        pdf.h2("Keyword highlights")
        pdf.body("Top terms by PageRank — computed with zero LLM calls.")
        for h in highlights:
            pdf.bullet(h)

    # ---- timing grid summary --------------------------------------------
    timing = report.get("timing_summary") or []
    if timing:
        pdf.h2("30-day publishing grid (summary)")
        pdf.body(
            "Deterministic slot assignment from platform weight models. "
            "Showing the first 40 scheduled posts."
        )
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(60, 60, 80)
        col_w = [22, 30, 45, 73]
        for head, w in zip(["Region", "Date", "Platform", "Slot"], col_w):
            pdf.cell(w, 6, head, border=1)
        pdf.ln()
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(50, 50, 55)
        for r in timing[:40]:
            if pdf.get_y() > 265:
                pdf.add_page()
                pdf.set_font("Helvetica", "B", 9)
                pdf.set_text_color(60, 60, 80)
                for head, w in zip(["Region", "Date", "Platform", "Slot"], col_w):
                    pdf.cell(w, 6, head, border=1)
                pdf.ln()
                pdf.set_font("Helvetica", "", 9)
                pdf.set_text_color(50, 50, 55)
            pdf.cell(col_w[0], 6, clean(r.get("region") or ""))
            pdf.cell(col_w[1], 6, clean((r.get("date") or "")[:10]))
            pdf.cell(col_w[2], 6, clean(r.get("platform") or ""))
            pdf.cell(col_w[3], 6, clean(r.get("slot") or ""))
            pdf.ln()
        if len(timing) > 40:
            pdf.ln(2)
            pdf.meta(f"+ {len(timing) - 40} more posts in the full grid.")

    out = pdf.output()
    return bytes(out)

"""
YOUTUBE INTELLIGENCE REPORT — PDF BUILDER
==========================================
Takes Claude's JSON analysis output and renders a premium PDF report.
Called by Make.com via webhook or run locally.

Usage:
  python build_report.py --data report_data.json --config creator_config.json --output report.pdf
"""

import json
import sys
import argparse
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak,
    Table, TableStyle, HRFlowable, KeepTogether
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT, TA_JUSTIFY
from reportlab.platypus import Flowable

# ── PAGE SETUP ────────────────────────────────────────────────────────────────
PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN_LEFT   = 20 * mm
MARGIN_RIGHT  = 20 * mm
MARGIN_TOP    = 25 * mm
MARGIN_BOTTOM = 25 * mm
USABLE_WIDTH  = PAGE_WIDTH - MARGIN_LEFT - MARGIN_RIGHT


def load_brand(config):
    pdf_cfg = config.get("pdf", {})
    return {
        "primary":   colors.HexColor(pdf_cfg.get("brand_primary",   "#0D1B2A")),
        "accent":    colors.HexColor(pdf_cfg.get("brand_accent",    "#C9A84C")),
        "secondary": colors.HexColor(pdf_cfg.get("brand_secondary", "#1B2A3B")),
        "light":     colors.HexColor("#F5F5F0"),
        "white":     colors.HexColor("#FFFFFF"),
        "text":      colors.HexColor("#1A1A1A"),
        "muted":     colors.HexColor("#888888"),
        "success":   colors.HexColor("#27AE60"),
        "danger":    colors.HexColor("#C0392B"),
    }


# ── STYLES ────────────────────────────────────────────────────────────────────
def build_styles(BRAND):
    return {
        "h1": ParagraphStyle("H1", fontName="Helvetica-Bold", fontSize=26,
            textColor=BRAND["white"], spaceAfter=6*mm, leading=32, alignment=TA_LEFT),
        "h2": ParagraphStyle("H2", fontName="Helvetica-Bold", fontSize=16,
            textColor=BRAND["accent"], spaceAfter=4*mm, spaceBefore=6*mm, leading=20),
        "h3": ParagraphStyle("H3", fontName="Helvetica-Bold", fontSize=12,
            textColor=BRAND["primary"], spaceAfter=3*mm, spaceBefore=4*mm, leading=15),
        "body": ParagraphStyle("Body", fontName="Helvetica", fontSize=10,
            textColor=BRAND["text"], spaceAfter=3*mm, leading=15, alignment=TA_JUSTIFY),
        "body_left": ParagraphStyle("BodyLeft", fontName="Helvetica", fontSize=10,
            textColor=BRAND["text"], spaceAfter=3*mm, leading=15, alignment=TA_LEFT),
        "bullet": ParagraphStyle("Bullet", fontName="Helvetica", fontSize=10,
            textColor=BRAND["text"], spaceAfter=2*mm, leading=14,
            leftIndent=8*mm, bulletIndent=2*mm),
        "callout": ParagraphStyle("Callout", fontName="Helvetica-Bold", fontSize=10,
            textColor=BRAND["white"], spaceAfter=2*mm, leading=14,
            leftIndent=4*mm, rightIndent=4*mm),
        "callout_label": ParagraphStyle("CalloutLabel", fontName="Helvetica-Bold", fontSize=8,
            textColor=BRAND["accent"], spaceAfter=1*mm, leading=10, letterSpacing=1.5),
        "caption": ParagraphStyle("Caption", fontName="Helvetica-Oblique", fontSize=8,
            textColor=BRAND["muted"], spaceAfter=2*mm, leading=11, alignment=TA_CENTER),
        "tag": ParagraphStyle("Tag", fontName="Helvetica-Bold", fontSize=8,
            textColor=BRAND["accent"], leading=10, alignment=TA_LEFT),
        "kpi_num": ParagraphStyle("KPINum", fontName="Helvetica-Bold", fontSize=28,
            textColor=BRAND["accent"], spaceAfter=1*mm, leading=32, alignment=TA_CENTER),
        "kpi_lbl": ParagraphStyle("KPILbl", fontName="Helvetica", fontSize=8,
            textColor=BRAND["muted"], leading=11, alignment=TA_CENTER),
        "cover_sub": ParagraphStyle("CoverSub", fontName="Helvetica", fontSize=13,
            textColor=BRAND["accent"], spaceAfter=3*mm, leading=18, alignment=TA_LEFT),
        "footer_txt": ParagraphStyle("FooterTxt", fontName="Helvetica", fontSize=7.5,
            textColor=BRAND["muted"], leading=10, alignment=TA_CENTER),
        "rank": ParagraphStyle("Rank", fontName="Helvetica-Bold", fontSize=20,
            textColor=BRAND["accent"], leading=24, alignment=TA_CENTER),
    }


# ── COLOUR BLOCK FLOWABLE ─────────────────────────────────────────────────────
class ColourBlock(Flowable):
    def __init__(self, width, height, colour):
        super().__init__()
        self.width, self.height, self.colour = width, height, colour
    def draw(self):
        self.canv.setFillColor(self.colour)
        self.canv.rect(0, 0, self.width, self.height, fill=1, stroke=0)


# ── HEADER / FOOTER ───────────────────────────────────────────────────────────
def make_header_footer(doc_title, author, BRAND):
    def _draw(canvas, doc):
        canvas.saveState()
        w, h = doc.pagesize
        # Header bar
        canvas.setFillColor(BRAND["primary"])
        canvas.rect(0, h - 12*mm, w, 12*mm, fill=1, stroke=0)
        canvas.setFillColor(BRAND["accent"])
        canvas.rect(0, h - 13*mm, w, 1*mm, fill=1, stroke=0)
        canvas.setFillColor(BRAND["white"])
        canvas.setFont("Helvetica-Bold", 7.5)
        canvas.drawString(20*mm, h - 8*mm, doc_title.upper())
        canvas.setFont("Helvetica", 7.5)
        canvas.drawRightString(w - 20*mm, h - 8*mm, author)
        # Footer bar
        canvas.setFillColor(BRAND["primary"])
        canvas.rect(0, 0, w, 10*mm, fill=1, stroke=0)
        canvas.setFillColor(BRAND["muted"])
        canvas.setFont("Helvetica", 7)
        canvas.drawCentredString(w/2, 3.5*mm, f"Page {doc.page}  |  Confidential  |  {author}")
        canvas.restoreState()
    return _draw, _draw


# ── HELPERS ───────────────────────────────────────────────────────────────────
def divider(story, BRAND):
    story.append(HRFlowable(width="100%", thickness=0.5, color=BRAND["accent"],
                             spaceAfter=4*mm, spaceBefore=2*mm))

def callout_box(story, text, label, BRAND, S):
    bg = ColourBlock(USABLE_WIDTH, 2*mm, BRAND["secondary"])
    story.append(bg)
    accent_hex = BRAND["accent"].hexval() if hasattr(BRAND["accent"], "hexval") else "C9A84C"
    if isinstance(accent_hex, int):
        accent_hex = f"{accent_hex:06X}"
    data = [[Paragraph(f'<font color="#{accent_hex}">{label}</font>', S["callout_label"]),
             Paragraph(text, S["callout"])]]
    t = Table(data, colWidths=[30*mm, USABLE_WIDTH - 30*mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), BRAND["secondary"]),
        ("VALIGN",     (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 8),
        ("BOTTOMPADDING",(0,0),(-1,-1),8),
        ("LEFTPADDING",(0,0),(-1,-1), 6),
    ]))
    story.append(t)
    story.append(Spacer(1, 4*mm))

def bullet_list(story, items, S, BRAND):
    for item in items:
        story.append(Paragraph(f"- {item}", S["bullet"]))

def kpi_row(story, kpis, S, BRAND):
    cols = len(kpis)
    col_w = USABLE_WIDTH / cols
    data = [[Paragraph(str(k["value"]), S["kpi_num"]) for k in kpis],
            [Paragraph(k["label"], S["kpi_lbl"]) for k in kpis]]
    t = Table(data, colWidths=[col_w]*cols)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), BRAND["secondary"]),
        ("TOPPADDING", (0,0), (-1,-1), 8),
        ("BOTTOMPADDING",(0,0),(-1,-1),8),
        ("ALIGN",      (0,0), (-1,-1), "CENTER"),
    ]))
    story.append(t)
    story.append(Spacer(1, 5*mm))

def data_table(story, headers, rows, BRAND, col_widths=None):
    if not col_widths:
        col_widths = [USABLE_WIDTH / len(headers)] * len(headers)
    safe_rows = []
    for row in rows:
        safe_rows.append([Paragraph(str(cell), ParagraphStyle(
            "td", fontName="Helvetica", fontSize=8.5,
            textColor=BRAND["text"], leading=12)) for cell in row])
    header_cells = [Paragraph(str(h), ParagraphStyle(
        "th", fontName="Helvetica-Bold", fontSize=8.5,
        textColor=BRAND["white"], leading=12)) for h in headers]
    t = Table([header_cells] + safe_rows, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), BRAND["primary"]),
        ("ROWBACKGROUNDS", (0,1), (-1,-1), [BRAND["white"], BRAND["light"]]),
        ("GRID", (0,0), (-1,-1), 0.4, BRAND["muted"]),
        ("TOPPADDING", (0,0), (-1,-1), 6),
        ("BOTTOMPADDING",(0,0),(-1,-1),6),
        ("LEFTPADDING", (0,0),(-1,-1),5),
        ("VALIGN",     (0,0), (-1,-1), "MIDDLE"),
    ]))
    story.append(t)
    story.append(Spacer(1, 5*mm))


# ── COVER PAGE ────────────────────────────────────────────────────────────────
def build_cover(story, config, run_date, S, BRAND):
    story.append(ColourBlock(USABLE_WIDTH, 60*mm, BRAND["primary"]))
    story.append(Spacer(1, 8*mm))
    story.append(Paragraph("YOUTUBE INTELLIGENCE REPORT", S["cover_sub"]))
    story.append(Paragraph(config["creator"]["brand_name"], S["h1"]))
    story.append(Spacer(1, 4*mm))
    story.append(Paragraph(f"Week of {run_date}", S["cover_sub"]))
    story.append(Spacer(1, 3*mm))
    story.append(Paragraph(
        f'Niche: <b>{config["creator"]["niche"]}</b>', S["body_left"]))
    story.append(Paragraph(
        f'Keywords tracked: {", ".join(config["keywords"])}', S["body_left"]))
    story.append(Spacer(1, 6*mm))
    story.append(HRFlowable(width="100%", thickness=1, color=BRAND["accent"],
                             spaceAfter=4*mm))
    story.append(Paragraph(
        "Powered by Apify + Claude AI  |  Confidential — For Creator Use Only",
        S["caption"]))
    story.append(PageBreak())


# ── SECTION 1: VIRAL SNAPSHOT ─────────────────────────────────────────────────
def section_viral_snapshot(story, data, S, BRAND):
    story.append(Paragraph("SECTION 1", S["tag"]))
    story.append(Paragraph("Viral Snapshot", S["h2"]))
    divider(story, BRAND)

    v = data.get("viral_threshold", {})
    kpis = [
        {"value": f'{v.get("viral_count", 0)}', "label": "Viral Videos Found"},
        {"value": f'{int(v.get("avg_views_viral", 0)):,}', "label": "Avg Viral Views"},
        {"value": f'{int(v.get("avg_views_normal", 0)):,}', "label": "Avg Normal Views"},
        {"value": f'{int(v.get("min_views_to_qualify", 0)):,}', "label": "Viral Threshold"},
    ]
    kpi_row(story, kpis, S, BRAND)

    story.append(Paragraph("Keyword Performance", S["h3"]))
    kw_data = data.get("keyword_performance", [])
    if kw_data:
        headers = ["Keyword", "Videos Found", "Avg Views", "Signal", "Top Video"]
        rows = [[
            k.get("keyword",""),
            str(k.get("total_videos_found","")),
            f'{int(k.get("avg_views",0)):,}',
            k.get("growth_signal",""),
            k.get("top_video_title","")[:50] + "..." if len(k.get("top_video_title","")) > 50 else k.get("top_video_title","")
        ] for k in kw_data]
        data_table(story, headers, rows, BRAND,
                   col_widths=[35*mm, 22*mm, 22*mm, 22*mm, USABLE_WIDTH-101*mm])
    story.append(PageBreak())


# ── SECTION 2: TOP 10 VIDEOS ──────────────────────────────────────────────────
def section_top_videos(story, data, S, BRAND):
    story.append(Paragraph("SECTION 2", S["tag"]))
    story.append(Paragraph("Top 10 Performing Videos", S["h2"]))
    divider(story, BRAND)

    top10 = data.get("top_10_videos", [])
    for i, vid in enumerate(top10[:10], 1):
        inner = [
            [Paragraph(str(i), S["rank"]),
             Paragraph(f'<b>{vid.get("title","")}</b>', S["body_left"])],
            ["",
             Paragraph(
                f'Views: <b>{int(vid.get("views",0)):,}</b>  |  '
                f'Engagement: <b>{vid.get("engagement_rate","")}</b>  |  '
                f'Channel: {vid.get("channel","")}',
                S["body_left"])],
            ["",
             Paragraph(f'Why it worked: {vid.get("why_it_worked","")}', S["body_left"])],
        ]
        t = Table(inner, colWidths=[15*mm, USABLE_WIDTH-15*mm])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,-1), BRAND["light"] if i%2==0 else BRAND["white"]),
            ("VALIGN",     (0,0), (-1,-1), "TOP"),
            ("TOPPADDING", (0,0), (-1,-1), 5),
            ("BOTTOMPADDING",(0,0),(-1,-1),5),
            ("LEFTPADDING", (0,0),(-1,-1),5),
            ("SPAN",       (0,0), (0,2)),
            ("BOX",        (0,0), (-1,-1), 0.3, BRAND["muted"]),
        ]))
        story.append(t)
        story.append(Spacer(1, 2*mm))
    story.append(PageBreak())


# ── SECTION 3: TITLE & HOOK PATTERNS ─────────────────────────────────────────
def section_patterns(story, data, transcript_data, S, BRAND):
    story.append(Paragraph("SECTION 3", S["tag"]))
    story.append(Paragraph("Title Formulas & Hook Patterns", S["h2"]))
    divider(story, BRAND)

    story.append(Paragraph("Winning Title Formulas", S["h3"]))
    patterns = data.get("title_patterns", [])
    if patterns:
        headers = ["Title Formula", "Frequency", "Avg Views", "Example"]
        rows = [[
            p.get("pattern",""),
            str(p.get("frequency","")),
            f'{int(p.get("avg_views",0)):,}',
            p.get("example_title","")[:45] + "..." if len(p.get("example_title","")) > 45 else p.get("example_title","")
        ] for p in patterns]
        data_table(story, headers, rows, BRAND,
                   col_widths=[55*mm, 22*mm, 22*mm, USABLE_WIDTH-99*mm])

    story.append(Paragraph("Hook Formulas That Work", S["h3"]))
    for f in data.get("hook_formulas", []):
        story.append(Paragraph(f"- {f}", S["bullet"]))

    if transcript_data:
        best_hook = transcript_data.get("best_hook_formula","")
        if best_hook:
            callout_box(story, best_hook, "YOUR HOOK FORMULA", BRAND, S)

    ol = data.get("optimal_length", {})
    if ol:
        story.append(Paragraph("Optimal Video Length", S["h3"]))
        story.append(Paragraph(
            f'Sweet spot: <b>{ol.get("sweet_spot_minutes","")} minutes</b>  |  '
            f'Underperforming: {ol.get("underperforming_length","")} min',
            S["body_left"]))
        story.append(Paragraph(ol.get("insight",""), S["body"]))

    story.append(PageBreak())


# ── SECTION 4: CONTENT GAPS ───────────────────────────────────────────────────
def section_gaps(story, data, S, BRAND):
    story.append(Paragraph("SECTION 4", S["tag"]))
    story.append(Paragraph("Content Gaps & Opportunities", S["h2"]))
    divider(story, BRAND)

    gaps = data.get("content_gaps", [])
    for g in sorted(gaps, key=lambda x: x.get("opportunity_score",0), reverse=True):
        score = g.get("opportunity_score", 0)
        score_color = "#27AE60" if score >= 7 else "#F39C12" if score >= 4 else "#C0392B"
        story.append(Paragraph(
            f'<font color="{score_color}"><b>Score: {score}/10</b></font>  —  <b>{g.get("gap","")}</b>',
            S["body_left"]))
        story.append(Paragraph(f'Evidence: {g.get("evidence","")}', S["body"]))
        story.append(Spacer(1, 2*mm))

    story.append(Paragraph("What Is Dying", S["h3"]))
    for d in data.get("what_is_dying", []):
        story.append(Paragraph(f"- {d}", S["bullet"]))

    story.append(PageBreak())


# ── SECTION 5: TRANSCRIPT DEEP DIVE ──────────────────────────────────────────
def section_transcripts(story, transcript_data, S, BRAND):
    if not transcript_data:
        return
    story.append(Paragraph("SECTION 5", S["tag"]))
    story.append(Paragraph("Transcript Deep Dive — Top 15 Videos", S["h2"]))
    divider(story, BRAND)

    story.append(Paragraph("Hook Analysis", S["h3"]))
    hooks = transcript_data.get("hook_analysis", [])
    headers = ["Video Title", "Hook Type", "Score", "Why It Works"]
    rows = [[
        h.get("video_title","")[:40],
        h.get("hook_type",""),
        f'{h.get("hook_score","")}/10',
        h.get("why_it_works","")[:60]
    ] for h in hooks]
    if rows:
        data_table(story, headers, rows, BRAND,
                   col_widths=[55*mm, 25*mm, 15*mm, USABLE_WIDTH-95*mm])

    story.append(Paragraph("Power Phrases", S["h3"]))
    for p in transcript_data.get("power_phrases", [])[:8]:
        story.append(Paragraph(
            f'<b>"{p.get("phrase","")}"</b> — used in {p.get("used_by","")} videos.  {p.get("context","")}',
            S["body_left"]))

    story.append(Paragraph("CTA Strategies", S["h3"]))
    for c in transcript_data.get("cta_strategies", []):
        story.append(Paragraph(
            f'<b>{c.get("cta_type","").upper()}</b> ({c.get("placement","")})  —  '
            f'"{c.get("phrasing_example","")}"',
            S["bullet"]))

    story.append(PageBreak())


# ── SECTION 6: YOUR ACTION BRIEF ─────────────────────────────────────────────
def section_action_brief(story, action_data, S, BRAND):
    if not action_data:
        return
    story.append(Paragraph("SECTION 6", S["tag"]))
    story.append(Paragraph("Your Personalized Action Brief", S["h2"]))
    divider(story, BRAND)

    callout_box(story, action_data.get("executive_summary",""), "EXECUTIVE SUMMARY", BRAND, S)

    story.append(Paragraph("5 Video Ideas For This Week", S["h3"]))
    for vid in action_data.get("video_ideas", [])[:5]:
        story.append(KeepTogether([
            Paragraph(f'<b>#{vid.get("rank","")}  {vid.get("title","")}</b>', S["body_left"]),
            Paragraph(f'Hook: <i>{vid.get("hook","")}</i>', S["body_left"]),
            Paragraph(f'Structure: {vid.get("structure","")}\nWhy it works: {vid.get("why_this_will_work","")}', S["body"]),
            Paragraph(f'Revenue angle: {vid.get("monetization_angle","")}', S["body_left"]),
            Paragraph(f'Thumbnail: {vid.get("thumbnail_concept","")}', S["body_left"]),
            Spacer(1, 3*mm),
            HRFlowable(width="100%", thickness=0.3, color=BRAND["muted"], spaceAfter=3*mm),
        ]))

    story.append(Paragraph("Do This Week", S["h3"]))
    for item in action_data.get("do_this_week", []):
        story.append(Paragraph(f"- {item}", S["bullet"]))

    story.append(Paragraph("Stop Doing", S["h3"]))
    for item in action_data.get("stop_doing", []):
        story.append(Paragraph(f"- {item}", S["bullet"]))

    callout_box(story, action_data.get("competitive_edge",""), "YOUR COMPETITIVE EDGE", BRAND, S)

    schedule = action_data.get("posting_schedule", {})
    if schedule:
        story.append(Paragraph("Recommended Posting Schedule", S["h3"]))
        story.append(Paragraph(
            f'Days: <b>{", ".join(schedule.get("recommended_days",[]))}</b>  |  '
            f'Time: <b>{schedule.get("recommended_time","")}</b>',
            S["body_left"]))
        story.append(Paragraph(schedule.get("reasoning",""), S["body"]))

    story.append(PageBreak())


# ── BACK COVER ────────────────────────────────────────────────────────────────
def build_back_cover(story, config, run_date, S, BRAND):
    story.append(ColourBlock(USABLE_WIDTH, 20*mm, BRAND["primary"]))
    story.append(Spacer(1, 8*mm))
    story.append(Paragraph("Next Report", S["h3"]))
    story.append(Paragraph("This report auto-generates every Friday at 08:00.", S["body"]))
    story.append(Paragraph(
        f'Built with: Apify + Claude AI + Make.com + Python PDF Builder',
        S["body_left"]))
    story.append(Spacer(1, 4*mm))
    story.append(Paragraph(config["creator"]["brand_name"], S["h2"]))
    story.append(Paragraph(
        "YouTube Intelligence Agent — Do not distribute.", S["caption"]))


# ── MAIN BUILD ────────────────────────────────────────────────────────────────
def build_report(viral_data, transcript_data, action_data, config, output_path):
    BRAND = load_brand(config)
    S = build_styles(BRAND)

    run_date = datetime.now().strftime("%B %d, %Y")
    doc_title = f"YouTube Intelligence — {run_date}"
    author = config["creator"]["report_author"]

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        leftMargin=MARGIN_LEFT,
        rightMargin=MARGIN_RIGHT,
        topMargin=MARGIN_TOP + 13*mm,
        bottomMargin=MARGIN_BOTTOM + 10*mm,
        title=doc_title,
        author=author,
    )

    story = []
    build_cover(story, config, run_date, S, BRAND)
    section_viral_snapshot(story, viral_data, S, BRAND)
    section_top_videos(story, viral_data, S, BRAND)
    section_patterns(story, viral_data, transcript_data, S, BRAND)
    section_gaps(story, viral_data, S, BRAND)
    section_transcripts(story, transcript_data, S, BRAND)
    section_action_brief(story, action_data, S, BRAND)
    build_back_cover(story, config, run_date, S, BRAND)

    hf_first, hf_later = make_header_footer(doc_title, author, BRAND)
    doc.build(story, onFirstPage=hf_first, onLaterPages=hf_later)
    print(f"Report built: {output_path}")
    return output_path


# ── CLI ENTRY POINT ───────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--viral",      default="viral_analysis.json")
    parser.add_argument("--transcript", default="transcript_analysis.json")
    parser.add_argument("--action",     default="action_brief.json")
    parser.add_argument("--config",     default="creator_config.json")
    parser.add_argument("--output",     default="intelligence_report.pdf")
    args = parser.parse_args()

    with open(args.viral)      as f: viral_data      = json.load(f)
    with open(args.transcript) as f: transcript_data = json.load(f)
    with open(args.action)     as f: action_data     = json.load(f)
    with open(args.config)     as f: config          = json.load(f)

    build_report(viral_data, transcript_data, action_data, config, args.output)

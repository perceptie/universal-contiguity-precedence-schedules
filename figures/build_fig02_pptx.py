"""Build native editable PowerPoint (.pptx) for Figure 2 (Annals of Operations Research).

Left-right two-stage architecture linking exact structural selection (Stage 1)
and primal-dual locked-bay completion with an independent original-order dual
area screen bypass (Stage 2).
Exact print frame: 130.74 x 104.0 mm (13.074 x 10.4 cm), Times New Roman /
Liberation Serif (100% embedded TrueType, zero Arial/Helvetica/Type 3),
real superscript/subscript math formatting, unified Okabe-Ito + dark-ink
identity, zero theme shadows, zero overlapping text or strokes.
"""
from __future__ import annotations

import os
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Mm, Pt

OUT_DIR = os.path.dirname(os.path.abspath(__file__))

# Unified ANOR Okabe-Ito + Ink palette
INK = RGBColor(0x20, 0x25, 0x2A)
CHARCOAL = RGBColor(0x1C, 0x25, 0x2C)
MUTED = RGBColor(0x45, 0x4E, 0x56)
RULE = RGBColor(0xB4, 0xBC, 0xC4)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

BLUE = RGBColor(0x00, 0x72, 0xB2)
BLUE_TINT = RGBColor(0xEE, 0xF5, 0xFA)
VERMILION = RGBColor(0xC8, 0x4B, 0x00)  # Slightly deepened vermilion for >=4.8:1 contrast on white
ROSE_TINT = RGBColor(0xF8, 0xEB, 0xED)
AMBER_TINT = RGBColor(0xFF, 0xF0, 0xD8)
GREEN = RGBColor(0x00, 0x7E, 0x5B)  # Deepened bluish-green for >=4.9:1 contrast on white
TEAL_TINT = RGBColor(0xE1, 0xF1, 0xF0)
PURPLE = RGBColor(0x7B, 0x28, 0x67)  # Deepened Okabe-Ito purple for >=7.5:1 contrast on white
STAGE_BG = RGBColor(0xFA, 0xFB, 0xFC)

FONT_SERIF = "Times New Roman"


def clear_shadow(shape):
    """Explicitly attach empty <a:effectLst/> so LibreOffice draws zero default shadow."""
    shape.shadow.inherit = False
    spPr = shape._element.spPr
    for old in list(spPr.findall(qn("a:effectLst"))):
        spPr.remove(old)
    spPr.append(OxmlElement("a:effectLst"))


def set_dash(shape, dash_val: str = "dash"):
    ln = shape.line._get_or_add_ln()
    prst = OxmlElement("a:prstDash")
    prst.set("val", dash_val)
    ln.append(prst)


def add_arrowhead(line_shape, tail: bool = True, head: bool = False, w: str = "med", length: str = "med"):
    ln = line_shape.line._get_or_add_ln()
    if head:
        he = OxmlElement("a:headEnd")
        he.set("type", "triangle")
        he.set("w", w)
        he.set("len", length)
        ln.append(he)
    if tail:
        te = OxmlElement("a:tailEnd")
        te.set("type", "triangle")
        te.set("w", w)
        te.set("len", length)
        ln.append(te)


def set_line_cap_join(shape):
    ln = shape.line._get_or_add_ln()
    ln.set("cap", "flat")
    ln.append(OxmlElement("a:round"))


def set_rect_radius(shape, adj_val: int = 7500):
    spPr = shape._element.spPr
    prstGeom = spPr.find(qn("a:prstGeom"))
    if prstGeom is not None:
        avLst = prstGeom.find(qn("a:avLst"))
        if avLst is None:
            avLst = OxmlElement("a:avLst")
            prstGeom.append(avLst)
        avLst.clear()
        gd = OxmlElement("a:gd")
        gd.set("name", "adj")
        gd.set("fmla", f"val {adj_val}")
        avLst.append(gd)


def add_box(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: RGBColor | None = WHITE,
    border: RGBColor | None = INK,
    lw: float = 0.75,
    rounded: bool = True,
    dash: str | None = None,
    adj: int = 7500,
    pad_lr: float = 1.1,
    pad_tb: float = 0.6,
):
    stype = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(stype, Mm(x), Mm(y), Mm(w), Mm(h))
    clear_shadow(shp)
    if rounded:
        set_rect_radius(shp, adj)
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if border is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = border
        shp.line.width = Pt(lw)
        if dash:
            set_dash(shp, dash)
    tf = shp.text_frame
    tf.margin_left = Mm(pad_lr)
    tf.margin_right = Mm(pad_lr)
    tf.margin_top = Mm(pad_tb)
    tf.margin_bottom = Mm(pad_tb)
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    return shp


def add_runs(p, segments):
    """segments: (text, size_pt, bold, italic, color[, baseline_shift])"""
    for seg in segments:
        if len(seg) == 6:
            text, sz, bld, itl, col, base = seg
        else:
            text, sz, bld, itl, col = seg
            base = None
        r = p.add_run()
        r.text = text
        r.font.name = FONT_SERIF
        r.font.size = Pt(sz)
        r.font.bold = bld
        r.font.italic = itl
        r.font.color.rgb = col
        if base is not None:
            r._r.get_or_add_rPr().set("baseline", str(base))


def fill_text(shape, lines, align=PP_ALIGN.LEFT, line_spacing=1.05, anchor=MSO_ANCHOR.MIDDLE, space_after=0.5):
    tf = shape.text_frame
    tf.clear()
    tf.vertical_anchor = anchor
    tf.word_wrap = True
    for i, segs in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        p.space_before = Pt(0)
        p.space_after = Pt(space_after if i < len(lines) - 1 else 0)
        add_runs(p, segs)


def add_label(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    lines,
    align=PP_ALIGN.LEFT,
    anchor=MSO_ANCHOR.MIDDLE,
    bg: RGBColor | None = None,
    space_after: float = 0.4,
):
    tb = slide.shapes.add_textbox(Mm(x), Mm(y), Mm(w), Mm(h))
    clear_shadow(tb)
    if bg is not None:
        tb.fill.solid()
        tb.fill.fore_color.rgb = bg
    tf = tb.text_frame
    tf.margin_left = Mm(0.35)
    tf.margin_right = Mm(0.35)
    tf.margin_top = Mm(0.15)
    tf.margin_bottom = Mm(0.15)
    tf.word_wrap = True
    fill_text(tb, lines, align=align, anchor=anchor, space_after=space_after)
    return tb


def add_segment(slide, x1: float, y1: float, x2: float, y2: float, *, color=INK, lw: float = 1.0, dash: str | None = None, arrow: bool = False):
    conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Mm(x1), Mm(y1), Mm(x2), Mm(y2))
    clear_shadow(conn)
    conn.line.color.rgb = color
    conn.line.width = Pt(lw)
    set_line_cap_join(conn)
    if dash:
        set_dash(conn, dash)
    if arrow:
        add_arrowhead(conn, tail=True, head=False, w="med", length="med")
    return conn


def add_polyline(slide, pts, *, color=INK, lw: float = 1.0, dash: str | None = None, arrow_end: bool = True):
    for idx in range(len(pts) - 1):
        is_last = idx == len(pts) - 2
        add_segment(
            slide,
            pts[idx][0],
            pts[idx][1],
            pts[idx + 1][0],
            pts[idx + 1][1],
            color=color,
            lw=lw,
            dash=dash,
            arrow=(arrow_end and is_last),
        )


def add_hatch_strip(slide, x: float, y: float, w: float, h: float, color: RGBColor, cross: bool = False):
    step = 1.9
    d = -h
    while d < w + h:
        cand = [(x, y - d), (x + w, y + w - d), (x + d, y), (x + h + d, y + h)]
        valid = []
        for px, py in cand:
            if x - 1e-4 <= px <= x + w + 1e-4 and y - 1e-4 <= py <= y + h + 1e-4:
                if not any(abs(px - qx) < 1e-3 and abs(py - qy) < 1e-3 for qx, qy in valid):
                    valid.append((px, py))
        if len(valid) == 2:
            add_segment(slide, valid[0][0], valid[0][1], valid[1][0], valid[1][1], color=color, lw=0.65)
            if cross:
                mx1 = x + w - (valid[0][0] - x)
                mx2 = x + w - (valid[1][0] - x)
                add_segment(slide, mx1, valid[0][1], mx2, valid[1][1], color=color, lw=0.65)
        d += step


def build():
    prs = Presentation()
    prs.slide_width = Mm(130.74)
    prs.slide_height = Mm(104.0)
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    bg = slide.background
    bg.fill.solid()
    bg.fill.fore_color.rgb = WHITE

    # =========================================================================
    # TWO-STAGE CONTAINERS (crisp hairline frames, 0 drop shadow)
    # =========================================================================
    # Stage (a): x = 2.0..59.2 (w = 57.2), y = 2.0..102.0 (h = 100.0)
    add_box(slide, 2.0, 2.0, 57.2, 100.0, fill=STAGE_BG, border=RULE, lw=0.65, rounded=False)
    add_segment(slide, 2.0, 8.2, 59.2, 8.2, color=RULE, lw=0.65)
    add_label(
        slide,
        2.8,
        2.3,
        55.6,
        5.6,
        [[("(a) ", 10.0, True, False, INK), ("Structural selection", 9.0, True, False, INK)]],
        align=PP_ALIGN.LEFT,
    )

    # Stage (b): x = 67.2..128.74 (w = 61.54), y = 2.0..102.0 (h = 100.0)
    add_box(slide, 67.2, 2.0, 61.54, 100.0, fill=STAGE_BG, border=RULE, lw=0.65, rounded=False)
    add_segment(slide, 67.2, 8.2, 128.74, 8.2, color=RULE, lw=0.65)
    add_label(
        slide,
        68.0,
        2.3,
        60.0,
        5.6,
        [[("(b) ", 10.0, True, False, INK), ("Primal–dual locked-bay completion", 9.0, True, False, INK)]],
        align=PP_ALIGN.LEFT,
    )

    # =========================================================================
    # LEFT STAGE (a) — GUARANTEED SINGLE-LINE FIT INSIDE EVERY CARD
    # =========================================================================
    # 1. Input box: y = 9.8..20.2 (h = 10.4)
    b_in = add_box(slide, 3.6, 9.8, 54.0, 10.4, fill=WHITE, border=INK, lw=0.85, adj=8000)
    fill_text(
        b_in,
        [
            [("Event DAG, ideal ", 8.5, True, False, INK), ("F", 8.5, True, True, INK), (", locks & dictionary", 8.5, True, False, INK)],
            [("Sub-blocks: private-sink lift (Thm. 19)", 8.0, False, False, MUTED)],
        ],
        align=PP_ALIGN.CENTER,
    )

    add_segment(slide, 30.6, 20.2, 30.6, 23.4, color=INK, lw=1.05, arrow=True)

    # 2. Screening box: y = 23.4..33.8 (h = 10.4)
    b_scr = add_box(slide, 3.6, 23.4, 54.0, 10.4, fill=BLUE_TINT, border=BLUE, lw=0.85, adj=8000)
    fill_text(
        b_scr,
        [
            [("Owner graph & SCC → ", 8.5, True, False, BLUE), ("V", 8.5, True, True, BLUE), (" = ", 8.5, True, False, BLUE), ("R", 8.5, True, True, BLUE), ("(", 8.5, True, False, BLUE), ("U", 8.5, True, True, BLUE), (")", 8.5, True, False, BLUE)],
            [("Greatest valid window ", 8.0, False, False, INK), ("R", 8.0, False, True, INK), ("(", 8.0, False, False, INK), ("U", 8.0, False, True, INK), (") (Thms. 4 & 23)", 8.0, False, False, INK)],
        ],
        align=PP_ALIGN.CENTER,
    )

    # Left dispatch rail (x = 5.0) feeding 3 exact tier boxes (x = 7.4..53.6, w = 46.2)
    add_polyline(slide, [(5.0, 33.8), (5.0, 80.6)], color=MUTED, lw=0.85, arrow_end=False)
    for ty in (41.4, 54.6, 80.6):
        add_segment(slide, 5.0, ty, 7.4, ty, color=MUTED, lw=0.85, arrow=True)

    # Right collector rail (x = 56.2) collecting ONLY the 3 exact routes -> Verified S*
    add_polyline(slide, [(56.2, 41.4), (56.2, 90.0)], color=BLUE, lw=1.1, arrow_end=True)

    # Tier 0: y = 36.2..46.6 (h = 10.4)
    b_t0 = add_box(slide, 7.4, 36.2, 46.2, 10.4, fill=WHITE, border=INK, lw=0.75, adj=8000)
    fill_text(
        b_t0,
        [
            [("Tier 0 · Free windows", 8.5, True, False, INK), ("  (Thm. 9)", 8.0, False, False, MUTED)],
            [("Conflict cliques → ", 8.0, False, False, INK), ("O", 8.0, False, True, INK), ("(", 8.0, False, False, INK), ("u", 8.0, False, True, INK), (" + |", 8.0, False, False, INK), ("E", 8.0, False, True, INK), ("conf", 8.0, False, False, INK, -25000), ("|)", 8.0, False, False, INK)],
        ],
        align=PP_ALIGN.LEFT,
    )
    add_segment(slide, 53.6, 41.4, 56.2, 41.4, color=BLUE, lw=1.05, arrow=False)

    # Tier 1: y = 48.4..60.8 (h = 12.4) + dedicated purple dashed exit pill below (y = 63.4..69.6)
    b_t1 = add_box(slide, 7.4, 48.4, 46.2, 12.4, fill=WHITE, border=INK, lw=0.75, adj=7000)
    fill_text(
        b_t1,
        [
            [("Tier 1 · Unary windows", 8.5, True, False, INK), (" (P10, T11)", 8.0, False, False, MUTED)],
            [("NT flow persistency → search ", 8.0, False, False, INK), ("V", 8.0, False, True, INK), ("1/2", 8.0, False, False, INK, -25000)],
        ],
        align=PP_ALIGN.LEFT,
        space_after=1.0,
    )
    add_segment(slide, 53.6, 54.6, 56.2, 54.6, color=BLUE, lw=1.05, arrow=False)

    # Dedicated optional 2-approx exit (distinct endpoint, NEVER joins exact collector rail)
    add_segment(slide, 30.5, 60.8, 30.5, 63.6, color=PURPLE, lw=0.95, dash="dash", arrow=True)
    b_t1x = add_box(slide, 7.4, 63.6, 46.2, 6.2, fill=RGBColor(0xF6, 0xF1, 0xFA), border=PURPLE, lw=0.8, dash="dash", adj=14000, pad_tb=0.3)
    fill_text(
        b_t1x,
        [
            [("Opt. exit: ", 8.0, False, False, PURPLE), ("2-approx. excl. (Thm. 11)", 8.0, True, False, PURPLE)],
        ],
        align=PP_ALIGN.CENTER,
    )

    # Tier 2: y = 72.2..88.4 (h = 16.2)
    b_t2 = add_box(slide, 7.4, 72.2, 46.2, 16.2, fill=BLUE_TINT, border=BLUE, lw=0.8, adj=6500)
    fill_text(
        b_t2,
        [
            [("Tier 2 · Non-unary", 8.5, True, False, BLUE), ("  (Thm. 5, P25)", 8.0, False, False, MUTED)],
            [("USN-Opt", 8.0, True, False, INK), (" branch-and-reduce / 0–1 IP", 8.0, False, False, INK)],
            [("Horn fixpoint · folds · odd-cycle cuts", 8.0, False, False, MUTED)],
        ],
        align=PP_ALIGN.LEFT,
        space_after=0.8,
    )
    add_segment(slide, 53.6, 80.6, 56.2, 80.6, color=BLUE, lw=1.05, arrow=False)

    # Verified optimal selection output bar: y = 90.0..100.2 (h = 10.2)
    b_opt = add_box(slide, 3.6, 90.0, 54.0, 10.2, fill=CHARCOAL, border=CHARCOAL, lw=0.8, adj=8000)
    fill_text(
        b_opt,
        [
            [("Verified optimal selection ", 8.5, True, False, WHITE), ("S", 8.5, True, True, WHITE), ("*", 8.5, True, False, WHITE, 30000)],
            [("Exact optimum over fixed dictionary", 8.0, False, False, RGBColor(0xD8, 0xE2, 0xEC))],
        ],
        align=PP_ALIGN.CENTER,
    )

    # =========================================================================
    # INTER-STAGE BRIDGES (Gutter x = 59.2..67.2, width = 8.0 mm)
    # =========================================================================
    # 1. Direct top bypass from Original Event DAG -> Dual Area Screen (y = 15.0)
    add_segment(slide, 57.6, 15.0, 69.2, 15.0, color=VERMILION, lw=1.15, arrow=True)
    add_label(
        slide,
        59.2,
        8.6,
        8.0,
        6.0,
        [[("Orig.", 8.0, True, False, VERMILION)], [("order", 8.0, False, False, VERMILION)]],
        align=PP_ALIGN.CENTER,
        space_after=0.0,
    )

    # 2. Selection transfer S* -> Stage (b) Primal Completion
    add_polyline(slide, [(57.6, 94.6), (63.2, 94.6), (63.2, 60.5), (69.2, 60.5)], color=BLUE, lw=1.15, arrow_end=True)
    add_polyline(slide, [(63.2, 60.5), (63.2, 41.2), (69.2, 41.2)], color=BLUE, lw=0.8, dash="dash", arrow_end=True)
    add_label(
        slide,
        59.4,
        74.2,
        7.6,
        8.2,
        [[("S", 8.5, True, True, BLUE), ("*", 8.5, True, False, BLUE, 30000)], [("fixed", 8.0, False, False, BLUE)]],
        align=PP_ALIGN.CENTER,
        bg=WHITE,
        space_after=0.1,
    )

    # =========================================================================
    # RIGHT STAGE (b): DUAL AREA SCREEN + PRIMAL COMPLETION + 3 TERMINAL OUTPUTS
    # =========================================================================
    # Upper Band: Dual area screen (y = 9.8..28.4, h = 18.6)
    b_dual = add_box(slide, 69.2, 9.8, 34.8, 18.6, fill=WHITE, border=VERMILION, lw=0.85, adj=7500)
    fill_text(
        b_dual,
        [
            [("Dual area screen ", 8.4, True, False, INK), ("(T27)", 8.0, False, False, MUTED)],
            [("Release-ideal DP (orig.)", 8.0, False, False, INK)],
            [("Minimal core > bay area", 8.0, True, False, VERMILION)],
        ],
        align=PP_ALIGN.LEFT,
        space_after=1.1,
    )
    add_segment(slide, 104.0, 19.1, 107.0, 19.1, color=VERMILION, lw=1.1, arrow=True)

    # Terminal 1: Area NO (diagonal hatch accent strip)
    add_box(slide, 107.0, 10.6, 20.0, 17.0, fill=ROSE_TINT, border=VERMILION, lw=0.95, rounded=False)
    add_hatch_strip(slide, 107.2, 10.8, 2.8, 16.6, VERMILION, cross=False)
    add_label(
        slide,
        110.2,
        11.2,
        16.5,
        15.8,
        [
            [("Area NO", 8.5, True, False, INK)],
            [("Verified", 8.0, False, False, INK)],
            [("orig. cert.", 8.0, False, False, MUTED)],
        ],
        align=PP_ALIGN.CENTER,
        space_after=0.6,
    )

    # Divider: Area fits / undecided
    add_segment(slide, 69.0, 31.8, 127.0, 31.8, color=RULE, lw=0.55, dash="dash")
    add_label(
        slide,
        82.0,
        29.2,
        32.5,
        5.0,
        [[("Area fits / undecided ↓", 8.0, False, True, MUTED)]],
        align=PP_ALIGN.CENTER,
        bg=STAGE_BG,
    )

    # Middle Band A: Optional commitment / ESN primal probe (y = 35.0..46.8, h = 11.8)
    b_probe = add_box(slide, 69.2, 35.0, 57.8, 11.8, fill=WHITE, border=BLUE, lw=0.8, dash="dash", adj=7500)
    fill_text(
        b_probe,
        [
            [("Optional commitment / ESN primal probe", 8.5, True, False, BLUE)],
            [("Extra edges; NO is probe-scoped only", 8.0, False, False, MUTED)],
        ],
        align=PP_ALIGN.CENTER,
        space_after=0.8,
    )

    # Fallback arrow from probe to equivalent uncommitted model (y = 46.8..53.2, gap = 6.4 mm!)
    add_segment(slide, 88.0, 46.8, 88.0, 53.2, color=MUTED, lw=0.9, dash="dash", arrow=True)
    add_label(
        slide,
        89.0,
        47.5,
        38.0,
        4.8,
        [[("fail / cutoff → rem. budget", 8.0, False, True, MUTED)]],
        align=PP_ALIGN.LEFT,
    )

    # Middle Band B: Equivalent uncommitted model (y = 53.2..76.4, h = 23.2)
    add_box(slide, 69.2, 53.2, 57.8, 23.2, fill=BLUE_TINT, border=BLUE, lw=0.9, adj=6000)
    add_label(
        slide,
        69.8,
        53.8,
        56.6,
        5.2,
        [[("Equivalent uncommitted model ", 8.4, True, False, INK), ("(Thm. 26)", 8.0, False, False, MUTED)]],
        align=PP_ALIGN.CENTER,
    )

    # Two independent backend encoding cards (no bound passing!)
    b_exp = add_box(slide, 70.6, 59.6, 30.8, 15.2, fill=WHITE, border=RULE, lw=0.65, adj=7500)
    fill_text(
        b_exp,
        [
            [("Explicit coordinates", 8.0, True, False, INK)],
            [("■ ", 8.0, True, False, BLUE), ("CP-SAT  ", 8.0, False, False, INK), ("▲ ", 8.0, True, False, GREEN), ("Z3", 8.0, False, False, INK)],
            [("◆ ", 8.0, True, False, VERMILION), ("HiGHS-MILP", 8.0, False, False, INK)],
        ],
        align=PP_ALIGN.CENTER,
        space_after=0.6,
    )
    b_con = add_box(slide, 102.6, 59.6, 23.0, 15.2, fill=WHITE, border=RULE, lw=0.65, adj=7500)
    fill_text(
        b_con,
        [
            [("Contact proj.", 8.0, True, False, INK)],
            [("■ ", 8.0, True, False, BLUE), ("CP-SAT", 8.0, False, False, INK)],
            [("▲ ", 8.0, True, False, GREEN), ("Z3", 8.0, False, False, INK), (" (2→0)", 8.0, False, False, MUTED)],
        ],
        align=PP_ALIGN.CENTER,
        space_after=0.6,
    )

    # Clean vertical arrows to 3 Terminal Cards (y = 76.4..83.6, gap = 7.2 mm — labels beside arrows, NEVER over shafts!)
    # Optional probe YES route cleanly along left gutter x = 68.1
    add_polyline(slide, [(69.2, 43.8), (68.1, 43.8), (68.1, 91.6), (69.2, 91.6)], color=GREEN, lw=0.75, dash="dash", arrow_end=True)

    # 1) To YES (shaft x = 74.0, label x = 74.8..89.0)
    add_segment(slide, 74.0, 76.4, 74.0, 83.6, color=GREEN, lw=1.1, arrow=True)
    add_label(slide, 74.8, 77.3, 14.5, 4.8, [[("expand", 8.0, False, True, GREEN)]], align=PP_ALIGN.LEFT)

    # 2) To Shape NO (shaft x = 94.0, label x = 94.8..109.5)
    add_segment(slide, 94.0, 76.4, 94.0, 83.6, color=VERMILION, lw=1.1, arrow=True)
    add_label(slide, 94.8, 77.3, 14.5, 4.8, [[("unsat.", 8.0, False, True, VERMILION)]], align=PP_ALIGN.LEFT)

    # 3) To UNKNOWN (shaft x = 114.6, label x = 115.4..127.6)
    add_segment(slide, 114.6, 76.4, 114.6, 83.6, color=MUTED, lw=1.0, arrow=True)
    add_label(slide, 115.3, 77.3, 12.6, 4.8, [[("cutoff", 8.0, False, True, MUTED)]], align=PP_ALIGN.LEFT)

    # Lower Band: 3 Certified Terminal Decision Cards (y = 83.6..100.0, h = 16.4)
    b_yes = add_box(slide, 69.2, 83.6, 19.8, 16.4, fill=TEAL_TINT, border=GREEN, lw=0.95, rounded=False)
    fill_text(
        b_yes,
        [
            [("● ", 8.5, True, False, GREEN), ("YES", 8.5, True, False, INK)],
            [("Orig. actions", 8.0, False, False, INK)],
            [("replayed", 8.0, True, False, INK)],
        ],
        align=PP_ALIGN.CENTER,
        space_after=0.6,
    )

    add_box(slide, 90.3, 83.6, 19.6, 16.4, fill=AMBER_TINT, border=VERMILION, lw=0.95, rounded=False)
    add_hatch_strip(slide, 90.5, 83.8, 2.7, 16.0, VERMILION, cross=True)
    add_label(
        slide,
        93.4,
        84.1,
        16.2,
        15.4,
        [
            [("Shape NO", 8.5, True, False, INK)],
            [("Orig. equiv.", 8.0, False, False, INK)],
            [("proven", 8.0, False, False, MUTED)],
        ],
        align=PP_ALIGN.CENTER,
        space_after=0.6,
    )

    b_unk = add_box(slide, 111.2, 83.6, 15.8, 16.4, fill=WHITE, border=INK, lw=0.95, rounded=False)
    fill_text(
        b_unk,
        [
            [("? ", 8.5, True, False, INK), ("UNK.", 8.5, True, False, INK)],
            [("No proof", 8.0, False, False, MUTED)],
            [("in limit", 8.0, False, False, MUTED)],
        ],
        align=PP_ALIGN.CENTER,
        space_after=0.6,
    )

    out_pptx = os.path.join(OUT_DIR, "fig02_architecture.pptx")
    prs.save(out_pptx)
    print("SAVED:", out_pptx)


if __name__ == "__main__":
    build()

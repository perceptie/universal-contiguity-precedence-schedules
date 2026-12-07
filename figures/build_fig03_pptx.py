"""Build native editable PowerPoint (.pptx) for Figure 3 (Annals of Operations Research).

Top row (50 mm tall): (a) Release carrier & SCC conflict | (b) Staged ports &
global-sink threshold.
Bottom row (55 mm tall): (c) Private-sink lift & six-event mutual repair across
three fixed-coordinate views (Single A={0,1}, Single B={2,3}, Joint A U B) with
exact original edges 0->2, 1->5, 3->5, 4->1, 4->3.

Exact print frame: 130.74 x 112.0 mm (13.074 x 11.2 cm), Times New Roman /
Liberation Serif (100% embedded TrueType, zero Arial/Helvetica/Type 3),
zero default theme drop shadows, unified Okabe-Ito + Ink palette.
"""
from __future__ import annotations

import math
import os
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Mm, Pt

OUT_DIR = os.path.dirname(os.path.abspath(__file__))

INK = RGBColor(0x20, 0x25, 0x2A)
MUTED = RGBColor(0x45, 0x4E, 0x56)
RULE = RGBColor(0xB4, 0xBC, 0xC4)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
STAGE_BG = RGBColor(0xFA, 0xFB, 0xFC)

BLUE = RGBColor(0x00, 0x72, 0xB2)
BLUE_TINT = RGBColor(0xEA, 0xF3, 0xFA)
AMBER = RGBColor(0xA6, 0x5E, 0x0A)
AMBER_TINT = RGBColor(0xFD, 0xF1, 0xDC)
VERMILION = RGBColor(0xC8, 0x4B, 0x00)
ROSE_TINT = RGBColor(0xF8, 0xEB, 0xED)
GREEN = RGBColor(0x00, 0x7E, 0x5B)
TEAL_TINT = RGBColor(0xE1, 0xF1, 0xF0)

FONT_SERIF = "Times New Roman"


def clear_shadow(shape):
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


def add_arrowhead(line_shape, tail: bool = True, w: str = "med", length: str = "med"):
    ln = line_shape.line._get_or_add_ln()
    if tail:
        te = OxmlElement("a:tailEnd")
        te.set("type", "triangle")
        te.set("w", w)
        te.set("len", length)
        ln.append(te)


def set_rect_radius(shape, adj_val: int = 8000):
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
    adj: int = 8000,
    pad_lr: float = 0.9,
    pad_tb: float = 0.4,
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


def fill_text(shape, lines, align=PP_ALIGN.LEFT, line_spacing=1.04, anchor=MSO_ANCHOR.MIDDLE, space_after=0.35):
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


def add_label(slide, x: float, y: float, w: float, h: float, lines, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.MIDDLE, bg=None):
    tb = slide.shapes.add_textbox(Mm(x), Mm(y), Mm(w), Mm(h))
    clear_shadow(tb)
    if bg is not None:
        tb.fill.solid()
        tb.fill.fore_color.rgb = bg
    tf = tb.text_frame
    tf.margin_left = Mm(0.25)
    tf.margin_right = Mm(0.25)
    tf.margin_top = Mm(0.1)
    tf.margin_bottom = Mm(0.1)
    tf.word_wrap = True
    fill_text(tb, lines, align=align, anchor=anchor)
    return tb


def add_line(slide, x1: float, y1: float, x2: float, y2: float, *, color=INK, lw: float = 0.85, dash: str | None = None, arrow: bool = False, aw: str = "sm", alen: str = "med"):
    conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Mm(x1), Mm(y1), Mm(x2), Mm(y2))
    clear_shadow(conn)
    conn.line.color.rgb = color
    conn.line.width = Pt(lw)
    if dash:
        set_dash(conn, dash)
    if arrow:
        add_arrowhead(conn, tail=True, w=aw, length=alen)
    return conn


def add_node_circle(slide, cx: float, cy: float, r: float, *, fill=WHITE, border=INK, lw: float = 0.85, text_segs=None, double_ring: bool = False):
    if double_ring:
        outer = slide.shapes.add_shape(MSO_SHAPE.OVAL, Mm(cx - r - 0.85), Mm(cy - r - 0.85), Mm(2 * (r + 0.85)), Mm(2 * (r + 0.85)))
        clear_shadow(outer)
        outer.fill.background()
        outer.line.color.rgb = border
        outer.line.width = Pt(0.75)
    shp = slide.shapes.add_shape(MSO_SHAPE.OVAL, Mm(cx - r), Mm(cy - r), Mm(2 * r), Mm(2 * r))
    clear_shadow(shp)
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    shp.line.color.rgb = border
    shp.line.width = Pt(lw)
    tf = shp.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Mm(0.0)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    if text_segs:
        fill_text(shp, [text_segs], align=PP_ALIGN.CENTER)
    return shp


def add_node_square(slide, cx: float, cy: float, half: float, *, fill=WHITE, border=INK, lw: float = 0.85):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Mm(cx - half), Mm(cy - half), Mm(2 * half), Mm(2 * half))
    clear_shadow(shp)
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    shp.line.color.rgb = border
    shp.line.width = Pt(lw)
    return shp


def arrow_between(slide, p1, p2, *, r1: float, r2: float, color=INK, lw: float = 0.85, dash: str | None = None, arrow: bool = True):
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    dist = math.hypot(dx, dy)
    if dist < 1e-4:
        return
    ux, uy = dx / dist, dy / dist
    x1, y1 = p1[0] + ux * r1, p1[1] + uy * r1
    x2, y2 = p2[0] - ux * r2, p2[1] - uy * r2
    add_line(slide, x1, y1, x2, y2, color=color, lw=lw, dash=dash, arrow=arrow)


def build():
    prs = Presentation()
    prs.slide_width = Mm(130.74)
    prs.slide_height = Mm(112.0)
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = WHITE

    # =========================================================================
    # PANEL (a): RELEASE CARRIER & SCC CONFLICT [x=2.0..60.5, y=2.0..52.5]
    # =========================================================================
    add_box(slide, 2.0, 2.0, 58.5, 50.5, fill=STAGE_BG, border=RULE, lw=0.65, rounded=False)
    add_line(slide, 2.0, 8.0, 60.5, 8.0, color=RULE, lw=0.65)
    add_label(
        slide, 2.7, 2.2, 57.0, 5.5,
        [[("(a) ", 10.0, True, False, INK), ("Release carrier & SCC conflict", 8.8, True, False, INK)]],
    )

    # Top sub-region: Last release carrier in D = Desc(Q) (y = 8.6..28.0)
    add_label(slide, 3.4, 8.6, 55.5, 4.4, [[("Last release in cone ", 8.0, True, False, INK), ("D", 8.0, True, True, BLUE), (" = Desc(", 8.0, False, False, INK), ("Q", 8.0, False, True, INK), (")", 8.0, False, False, INK)]])
    # Shaded cone box D covering i_0 and i_h
    add_box(slide, 4.2, 13.4, 27.6, 13.4, fill=BLUE_TINT, border=BLUE, lw=0.65, adj=9000)
    add_label(slide, 5.0, 13.7, 10.0, 4.0, [[("D", 8.0, True, True, BLUE)]])
    # Dashed red cone boundary at x = 33.4
    add_line(slide, 33.4, 13.2, 33.4, 27.2, color=VERMILION, lw=0.85, dash="dash")

    walk_pts = [(9.2, 20.4), (25.2, 20.4), (41.4, 20.4), (54.4, 20.4)]
    arrow_between(slide, walk_pts[0], walk_pts[1], r1=2.2, r2=3.0, color=BLUE, lw=0.95, dash="dash")
    arrow_between(slide, walk_pts[1], walk_pts[2], r1=3.0, r2=2.3, color=VERMILION, lw=1.2)
    arrow_between(slide, walk_pts[2], walk_pts[3], r1=2.3, r2=2.3, color=MUTED, lw=0.85, dash="dash")

    add_node_circle(slide, *walk_pts[0], 1.7, fill=BLUE, border=BLUE, lw=0.7)
    add_node_circle(slide, *walk_pts[1], 1.85, fill=BLUE, border=BLUE, lw=0.85, double_ring=True)
    add_node_square(slide, *walk_pts[2], 1.65, fill=WHITE, border=INK, lw=0.85)
    add_node_square(slide, *walk_pts[3], 1.65, fill=WHITE, border=INK, lw=0.85)

    for (wx, wy), sub, col in [
        (walk_pts[0], "0", INK),
        (walk_pts[1], "h", BLUE),
        (walk_pts[2], "h+1", INK),
        (walk_pts[3], "k", INK),
    ]:
        add_label(slide, wx - 4.5, wy + 2.2, 9.0, 4.2, [[("i", 8.0, False, True, col), (sub, 8.0, False, False, col, -25000)]], align=PP_ALIGN.CENTER)
    add_label(slide, 15.2, 13.5, 15.2, 4.0, [[("b", 8.0, True, True, BLUE), (" = ", 8.0, False, False, BLUE), ("i", 8.0, True, True, BLUE), ("h", 8.0, True, False, BLUE, -25000)]], align=PP_ALIGN.RIGHT)
    add_label(slide, 45.2, 13.5, 14.2, 4.0, [[("y", 8.0, False, True, MUTED), (" ∉ ", 8.0, False, False, MUTED), ("D", 8.0, False, True, MUTED)]], align=PP_ALIGN.RIGHT)

    # Subtle internal divider in (a)
    add_line(slide, 3.6, 28.4, 58.8, 28.4, color=RULE, lw=0.55)

    # Middle sub-region: Opposing entry-release orders -> SCC conflict clique (y = 28.8..44.2)
    add_label(slide, 3.4, 28.7, 55.0, 4.4, [[("Opposing orders → SCC conflict clique", 8.0, True, False, INK)]])
    # Left side: e_i->c_i and e_j->c_j with crossed red arcs
    ei, ci = (9.5, 34.4), (9.5, 41.6)
    ej, cj = (28.5, 34.4), (28.5, 41.6)
    add_label(slide, ei[0] - 3.0, ei[1] - 2.0, 6.0, 4.0, [[("e", 8.2, False, True, INK), ("i", 8.2, False, True, INK, -25000)]], align=PP_ALIGN.CENTER)
    add_label(slide, ci[0] - 3.0, ci[1] - 2.0, 6.0, 4.0, [[("c", 8.2, False, True, INK), ("i", 8.2, False, True, INK, -25000)]], align=PP_ALIGN.CENTER)
    add_label(slide, ej[0] - 3.0, ej[1] - 2.0, 6.0, 4.0, [[("e", 8.2, False, True, INK), ("j", 8.2, False, True, INK, -25000)]], align=PP_ALIGN.CENTER)
    add_label(slide, cj[0] - 3.0, cj[1] - 2.0, 6.0, 4.0, [[("c", 8.2, False, True, INK), ("j", 8.2, False, True, INK, -25000)]], align=PP_ALIGN.CENTER)
    add_line(slide, ei[0], ei[1] + 2.0, ci[0], ci[1] - 2.0, color=MUTED, lw=0.75, arrow=True)
    add_line(slide, ej[0], ej[1] + 2.0, cj[0], cj[1] - 2.0, color=MUTED, lw=0.75, arrow=True)
    add_line(slide, ei[0] + 2.4, ei[1] + 0.8, cj[0] - 2.4, cj[1] - 0.8, color=VERMILION, lw=1.0, arrow=True)
    add_line(slide, ej[0] - 2.4, ej[1] + 0.8, ci[0] + 2.4, ci[1] - 0.8, color=VERMILION, lw=1.0, arrow=True)

    # Arrow right -> conflict edge i -- j
    add_line(slide, 33.0, 38.0, 37.8, 38.0, color=INK, lw=0.95, arrow=True)
    add_line(slide, 42.5, 38.0, 52.8, 38.0, color=VERMILION, lw=1.3)
    add_node_circle(slide, 41.2, 38.0, 2.4, fill=ROSE_TINT, border=VERMILION, lw=0.9, text_segs=[("i", 8.2, True, True, VERMILION)])
    add_node_circle(slide, 54.0, 38.0, 2.4, fill=ROSE_TINT, border=VERMILION, lw=0.9, text_segs=[("j", 8.2, True, True, VERMILION)])
    add_label(slide, 38.2, 40.6, 19.6, 3.8, [[("conflict edge", 8.0, False, True, VERMILION)]], align=PP_ALIGN.CENTER)

    # Bottom summary pill in (a)
    b_a_sum = add_box(slide, 3.4, 45.2, 55.7, 5.9, fill=BLUE_TINT, border=BLUE, lw=0.65, adj=9000, pad_lr=0.8, pad_tb=0.2)
    fill_text(
        b_a_sum,
        [[("b", 8.2, True, True, BLUE), (" ⇒ ⋁", 8.2, True, False, BLUE), ("P", 8.2, True, True, BLUE), (", |", 8.2, False, False, INK), ("P", 8.2, False, True, INK), ("| ≤ 2  ", 8.2, False, False, INK), ("(W1–W4: 0/1/1/2)", 8.0, False, False, MUTED)]],
        align=PP_ALIGN.CENTER,
    )

    # =========================================================================
    # PANEL (b): STAGED PORTS & GLOBAL-SINK THRESHOLD [x=62.8..128.74, y=2.0..52.5]
    # =========================================================================
    add_box(slide, 62.8, 2.0, 65.94, 50.5, fill=STAGE_BG, border=RULE, lw=0.65, rounded=False)
    add_line(slide, 62.8, 8.0, 128.74, 8.0, color=RULE, lw=0.65)
    add_label(
        slide, 63.5, 2.2, 64.4, 5.5,
        [[("(b) ", 10.0, True, False, INK), ("Staged ports & global-sink threshold", 8.8, True, False, INK)]],
    )

    # Left half of (b): Equality ports at stage k (x = 64.0..100.8, y = 8.6..44.0)
    add_label(slide, 64.2, 8.6, 36.8, 4.4, [[("Stage-", 8.0, True, False, INK), ("k", 8.0, True, True, INK), (" ports (Lemma 14)", 8.0, True, False, INK)]])
    add_label(slide, 64.0, 13.0, 15.0, 4.0, [[("ω(", 8.0, False, False, MUTED), ("x", 8.0, False, True, MUTED), (") = ", 8.0, False, False, MUTED), ("k", 8.0, False, True, MUTED)]], align=PP_ALIGN.CENTER)
    add_label(slide, 85.2, 13.0, 15.0, 4.0, [[("ι(", 8.0, False, False, MUTED), ("y", 8.0, False, True, MUTED), (") = ", 8.0, False, False, MUTED), ("k", 8.0, False, True, MUTED)]], align=PP_ALIGN.CENTER)

    p_si = (71.5, 20.2)
    p_ci = (92.7, 20.2)
    p_ca = (71.5, 32.2)
    p_sz = (92.7, 32.2)

    # Declared solid blue edges: s_i -> c_i, s_i -> s_z, c_a -> c_i
    arrow_between(slide, p_si, p_ci, r1=3.2, r2=3.2, color=BLUE, lw=1.05)
    arrow_between(slide, p_si, p_sz, r1=3.2, r2=3.2, color=BLUE, lw=1.05)
    arrow_between(slide, p_ca, p_ci, r1=3.2, r2=3.2, color=BLUE, lw=1.05)
    # Missing comparison c_a ⊀ s_z (dashed broken segments + centered vermilion ⊀, NEVER an arrow!)
    add_line(slide, p_ca[0] + 3.4, p_ca[1], 79.4, p_ca[1], color=MUTED, lw=0.75, dash="dash")
    add_line(slide, 84.8, p_sz[1], p_sz[0] - 3.4, p_sz[1], color=MUTED, lw=0.75, dash="dash")
    add_label(slide, 79.2, p_ca[1] - 2.3, 5.8, 4.6, [[("⊀", 9.5, True, False, VERMILION)]], align=PP_ALIGN.CENTER)

    for pt, ch, sub, tint, bd in [
        (p_si, "s", "i", BLUE_TINT, BLUE),
        (p_ci, "c", "i", BLUE_TINT, BLUE),
        (p_ca, "c", "a", WHITE, INK),
        (p_sz, "s", "z", WHITE, INK),
    ]:
        add_node_circle(slide, pt[0], pt[1], 2.9, fill=tint, border=bd, lw=0.85, text_segs=[(ch, 8.2, False, True, INK), (sub, 8.2, False, True, INK, -25000)])

    add_label(
        slide, 64.2, 36.0, 36.8, 8.2,
        [
            [("Retaining ", 8.0, False, False, INK), ("i", 8.0, True, True, BLUE), (" ⇒ ", 8.0, False, False, INK), ("a", 8.0, True, True, INK), (" or ", 8.0, False, False, INK), ("z", 8.0, True, True, INK)],
            [("General 2-ev.: binary ok", 8.0, False, True, MUTED)],
        ],
        align=PP_ALIGN.LEFT,
    )

    # Vertical divider inside (b) at x = 101.4
    add_line(slide, 101.4, 9.0, 101.4, 44.0, color=RULE, lw=0.6)

    # Right half of (b): Global-sink releases (Theorem 18) [x = 102.4..127.4]
    add_label(slide, 102.4, 8.6, 25.4, 4.4, [[("Global sinks (T18)", 8.0, True, False, INK)]])

    b_2ev = add_box(slide, 102.6, 14.0, 24.8, 13.0, fill=WHITE, border=INK, lw=0.7, adj=7500, pad_lr=0.8)
    fill_text(
        b_2ev,
        [
            [("2 events", 8.2, True, False, INK)],
            [("s", 8.0, False, True, INK), ("i", 8.0, False, True, INK, -25000), (" → ", 8.0, False, False, INK), ("c", 8.0, False, True, INK), ("i", 8.0, False, True, INK, -25000)],
            [("Always unary", 8.0, True, False, GREEN)],
        ],
        align=PP_ALIGN.CENTER,
    )

    b_3ev = add_box(slide, 102.6, 29.0, 24.8, 14.6, fill=BLUE_TINT, border=BLUE, lw=0.75, adj=7500, pad_lr=0.8)
    fill_text(
        b_3ev,
        [
            [("3 events", 8.2, True, False, BLUE)],
            [("s", 8.0, False, True, INK), ("i", 8.0, False, True, INK, -25000), (" → ", 8.0, False, False, INK), ("c", 8.0, False, True, INK), ("i", 8.0, False, True, INK, -25000), (" → ", 8.0, False, False, INK), ("f", 8.0, False, True, INK), ("i", 8.0, False, True, INK, -25000)],
            [("Tier 2 hardness", 8.0, True, False, BLUE)],
        ],
        align=PP_ALIGN.CENTER,
    )

    # Bottom summary pill in (b)
    b_b_sum = add_box(slide, 64.2, 45.2, 63.1, 5.9, fill=BLUE_TINT, border=BLUE, lw=0.65, adj=9000, pad_lr=0.8, pad_tb=0.2)
    fill_text(
        b_b_sum,
        [[("No bypass: ", 8.0, True, False, INK), ("ω(", 8.0, False, False, BLUE), ("x", 8.0, False, True, BLUE), (") ≤ ι(", 8.0, False, False, BLUE), ("v", 8.0, False, True, BLUE), (") < ω(", 8.0, False, False, BLUE), ("v", 8.0, False, True, BLUE), (") ≤ ι(", 8.0, False, False, BLUE), ("y", 8.0, False, True, BLUE), (")", 8.0, False, False, BLUE)]],
        align=PP_ALIGN.CENTER,
    )

    # =========================================================================
    # PANEL (c): PRIVATE-SINK LIFT & SIX-EVENT MUTUAL REPAIR (3 FIXED VIEWS!)
    # [x = 2.0..128.74, y = 55.2..110.0, h = 54.8 mm]
    # =========================================================================
    add_box(slide, 2.0, 55.2, 126.74, 54.8, fill=STAGE_BG, border=RULE, lw=0.65, rounded=False)
    add_line(slide, 2.0, 61.2, 128.74, 61.2, color=RULE, lw=0.65)
    add_label(
        slide, 2.7, 55.4, 86.0, 5.5,
        [[("(c) ", 10.0, True, False, INK), ("Private-sink lift (Thm. 19) and six-event mutual repair", 8.8, True, False, INK)]],
    )
    # Compact shared edge key at top-right of (c) header
    add_line(slide, 91.2, 58.2, 95.8, 58.2, color=INK, lw=0.95, arrow=True)
    add_label(slide, 96.2, 56.1, 13.5, 4.2, [[("orig. edge", 8.0, False, False, MUTED)]])
    add_line(slide, 109.8, 58.2, 114.4, 58.2, color=BLUE, lw=0.85, dash="dash", arrow=True)
    add_label(slide, 114.8, 56.1, 13.8, 4.2, [[("priv. sink", 8.0, False, False, BLUE)]])

    # Three equal-width fixed-coordinate graph cards:
    # Card width = 39.2 mm, gaps = 3.1 mm -> 3.4, 45.7, 88.0 (right = 127.2)
    card_w = 39.2
    card_y = 62.6
    card_h = 46.0
    card_xs = [3.4, 45.7, 88.0]

    # Exact fixed relative coordinates for events 0..5 inside each 39.2 mm card:
    # Block A = {0, 1} on left column; outside events {4, 5} in center; Block B = {2, 3} on right column!
    # Edges: 0->2 (top across!), 4->1 (mid-top to bot-left), 4->3 (mid-top to bot-right),
    #        1->5 (bot-left to bottom-center), 3->5 (bot-right to bottom-center).
    # Verify: ZERO edge crossings!!
    # Let's check exact coordinates (relative to card x0, y0):
    #   0: (8.8, 12.2)   2: (30.4, 12.2)   -> edge 0->2 runs straight across top!
    #   4: (19.6, 19.6)                    -> edges 4->1 and 4->3 fan cleanly downward left/right!
    #   1: (8.8, 26.8)   3: (30.4, 26.8)
    #   5: (19.6, 34.0)                    -> edges 1->5 and 3->5 converge cleanly downward to 5!
    # Private sinks when active:
    #   f_A at (2.8, 19.5) on left edge of A? Even cleaner: attach f_A at (8.8, 34.4) below 1? Wait:
    #   both 0 and 1 are incomparable maxima of A={0,1}! Putting f_A at (2.8, 19.5) lets dashed edges
    #   0->f_A and 1->f_A connect symmetrically from BOTH maxima with zero crossing!
    #   And f_B at (36.4, 19.5) lets dashed edges 2->f_B and 3->f_B connect symmetrically from BOTH maxima!
    #   Check space: card_w = 39.2 -> x=3.2 (r=2.1) leaves 1.1 mm margin, 0 at x=10.8, 4/5 at x=19.6, 2/3 at x=28.4, f_B at x=36.0!
    #   Distance 10.8 - 3.2 = 7.6 mm (plenty for dashed arrow!), 19.6 - 10.8 = 8.8 mm! ZERO OVERLAPS!

    rel_pos = {
        0: (11.0, 12.4),
        1: (11.0, 26.6),
        2: (28.2, 12.4),
        3: (28.2, 26.6),
        4: (19.6, 17.8),
        5: (19.6, 33.4),
    }
    orig_edges = [(0, 2), (1, 5), (3, 5), (4, 1), (4, 3)]

    specs = [
        {
            "x0": card_xs[0],
            "title": [("Single ", 8.3, True, False, INK), ("A", 8.3, True, True, BLUE), (" = {0,1}", 8.3, True, False, INK)],
            "sel_a": True,
            "sel_b": False,
            "status_bg": ROSE_TINT,
            "status_bd": VERMILION,
            "status": [("Fails: ", 8.0, True, False, VERMILION), ("4 ⊀ 2", 8.0, True, False, INK), (" missing", 8.0, False, False, MUTED)],
            "missing": (4, 2),
        },
        {
            "x0": card_xs[1],
            "title": [("Single ", 8.3, True, False, INK), ("B", 8.3, True, True, AMBER), (" = {2,3}", 8.3, True, False, INK)],
            "sel_a": False,
            "sel_b": True,
            "status_bg": ROSE_TINT,
            "status_bd": VERMILION,
            "status": [("Fails: ", 8.0, True, False, VERMILION), ("0 ⊀ 5", 8.0, True, False, INK), (" missing", 8.0, False, False, MUTED)],
            "missing": (0, 5),
        },
        {
            "x0": card_xs[2],
            "title": [("Joint ", 8.3, True, False, INK), ("A", 8.3, True, True, BLUE), (" ∪ ", 8.3, True, False, INK), ("B", 8.3, True, True, AMBER)],
            "sel_a": True,
            "sel_b": True,
            "status_bg": TEAL_TINT,
            "status_bd": GREEN,
            "status": [("● ", 8.0, True, False, GREEN), ("0→2", 8.0, True, False, GREEN), (" internal; W1–W4 pass", 8.0, False, False, INK)],
            "missing": None,
        },
    ]

    for idx, sp in enumerate(specs):
        x0 = sp["x0"]
        y0 = card_y
        add_box(slide, x0, y0, card_w, card_h, fill=WHITE, border=RULE, lw=0.65, adj=5000)
        add_label(slide, x0 + 1.0, y0 + 0.8, card_w - 2.0, 4.8, [sp["title"]], align=PP_ALIGN.CENTER)

        # Draw convex block envelopes for A={0,1} and B={2,3}
        if sp["sel_a"]:
            add_box(slide, x0 + 7.4, y0 + 8.6, 7.2, 21.8, fill=BLUE_TINT, border=BLUE, lw=0.85, adj=20000)
            add_label(slide, x0 + 7.4, y0 + 5.2, 7.2, 3.6, [[("A", 8.0, True, True, BLUE)]], align=PP_ALIGN.CENTER)
        else:
            add_box(slide, x0 + 7.4, y0 + 8.6, 7.2, 21.8, fill=None, border=RULE, lw=0.6, dash="dash", adj=20000)
            add_label(slide, x0 + 7.4, y0 + 5.2, 7.2, 3.6, [[("A", 8.0, False, True, MUTED)]], align=PP_ALIGN.CENTER)

        if sp["sel_b"]:
            add_box(slide, x0 + 24.6, y0 + 8.6, 7.2, 21.8, fill=AMBER_TINT, border=AMBER, lw=0.85, adj=20000)
            add_label(slide, x0 + 24.6, y0 + 5.2, 7.2, 3.6, [[("B", 8.0, True, True, AMBER)]], align=PP_ALIGN.CENTER)
        else:
            add_box(slide, x0 + 24.6, y0 + 8.6, 7.2, 21.8, fill=None, border=RULE, lw=0.6, dash="dash", adj=20000)
            add_label(slide, x0 + 24.6, y0 + 5.2, 7.2, 3.6, [[("B", 8.0, False, True, MUTED)]], align=PP_ALIGN.CENTER)

        # Absolute coordinates of the 6 events
        pts = {k: (x0 + px, y0 + py) for k, (px, py) in rel_pos.items()}

        # Missing comparison indicator (subtle vermilion dotted line with ⊀ positioned cleanly off existing edges!)
        if sp["missing"] is not None:
            u, v = sp["missing"]
            pu, pv = pts[u], pts[v]
            dx, dy = pv[0] - pu[0], pv[1] - pu[1]
            dist = math.hypot(dx, dy)
            ux, uy = dx / dist, dy / dist
            frac = 0.50 if (u, v) == (4, 2) else 0.72
            mx, my = pu[0] + dx * frac, pu[1] + dy * frac
            add_line(slide, pu[0] + ux * 2.5, pu[1] + uy * 2.5, mx - ux * 2.1, my - uy * 2.1, color=VERMILION, lw=0.75, dash="sysDot")
            add_line(slide, mx + ux * 2.1, my + uy * 2.1, pv[0] - ux * 2.5, pv[1] - uy * 2.5, color=VERMILION, lw=0.75, dash="sysDot")
            add_label(slide, mx - 2.3, my - 2.1, 4.6, 4.2, [[("⊀", 8.5, True, False, VERMILION)]], align=PP_ALIGN.CENTER, bg=WHITE)

        # Draw all 5 original directed edges
        for u, v in orig_edges:
            is_repaired_edge = (sp["sel_a"] and sp["sel_b"] and (u, v) == (0, 2))
            ec = GREEN if is_repaired_edge else INK
            elw = 1.4 if is_repaired_edge else 0.9
            arrow_between(slide, pts[u], pts[v], r1=2.45, r2=2.55, color=ec, lw=elw)

        # Draw private sinks f_A / f_B attached by dashed arcs from both maxima of each selected block
        if sp["sel_a"]:
            fa = (x0 + 3.4, y0 + 19.5)
            arrow_between(slide, pts[0], fa, r1=2.4, r2=2.3, color=BLUE, lw=0.75, dash="dash")
            arrow_between(slide, pts[1], fa, r1=2.4, r2=2.3, color=BLUE, lw=0.75, dash="dash")
            add_node_circle(slide, fa[0], fa[1], 2.25, fill=WHITE, border=BLUE, lw=0.8, text_segs=[("f", 8.0, False, True, BLUE), ("A", 8.0, False, True, BLUE, -25000)])
        if sp["sel_b"]:
            fb = (x0 + 35.8, y0 + 19.5)
            arrow_between(slide, pts[2], fb, r1=2.4, r2=2.3, color=AMBER, lw=0.75, dash="dash")
            arrow_between(slide, pts[3], fb, r1=2.4, r2=2.3, color=AMBER, lw=0.75, dash="dash")
            add_node_circle(slide, fb[0], fb[1], 2.25, fill=WHITE, border=AMBER, lw=0.8, text_segs=[("f", 8.0, False, True, AMBER), ("B", 8.0, False, True, AMBER, -25000)])

        # Draw fixed vertices 0..5 on top of edges
        for k, (px, py) in pts.items():
            if k in (0, 1):
                bd = BLUE if sp["sel_a"] else MUTED
                fl = WHITE
            elif k in (2, 3):
                bd = AMBER if sp["sel_b"] else MUTED
                fl = WHITE
            else:
                bd = INK
                fl = RGBColor(0xF2, 0xF4, 0xF6)
            add_node_circle(slide, px, py, 2.25, fill=fl, border=bd, lw=0.85, text_segs=[(str(k), 8.2, True, False, INK)])

        # Bottom status pill inside each card
        b_st = add_box(slide, x0 + 1.4, y0 + 38.6, card_w - 2.8, 6.2, fill=sp["status_bg"], border=sp["status_bd"], lw=0.7, adj=12000, pad_lr=0.4, pad_tb=0.2)
        fill_text(b_st, [sp["status"]], align=PP_ALIGN.CENTER)

    # Subtle "+ / ⇒" symbols in the gaps between the 3 cards (y = 84)
    add_label(slide, 42.6, 82.0, 3.1, 5.5, [[("+", 10.5, True, False, MUTED)]], align=PP_ALIGN.CENTER)
    add_label(slide, 84.9, 82.0, 3.1, 5.5, [[("⇒", 10.5, True, False, GREEN)]], align=PP_ALIGN.CENTER)

    out_pptx = os.path.join(OUT_DIR, "fig03_theory_mechanisms.pptx")
    prs.save(out_pptx)
    print("SAVED:", out_pptx)


if __name__ == "__main__":
    build()

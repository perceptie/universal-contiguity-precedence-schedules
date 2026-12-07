"""Composite Figure 1 (Annals of Operations Research): Paired Blender 3D shipyard
bay states at t = 4 + aligned dual Gantt execution timelines.

Exact print width: 130.74 mm (5.14724 in), height: 98.0 mm.
Typography: Times New Roman + STIXGeneral (100% embedded TrueType/Type 1,
min font >= 8.0 pt, zero Arial/Helvetica/Type 3).
"""
from __future__ import annotations

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import matplotlib.patheffects as pe
from PIL import Image

OUT_DIR = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(OUT_DIR, "blender_raw")

# Exact sn-jnl print width = 130.74 mm
MM_TO_IN = 1.0 / 25.4
FIG_W_MM = 130.74
FIG_H_MM = 98.0

# Unified ANOR Okabe-Ito + Ink palette
INK = "#20252A"
CHARCOAL = "#1C252C"
MUTED = "#4B545D"
RULE = "#B8C0C8"
WHITE = "#FFFFFF"
BLUE = "#0072B2"
BLUE_LIGHT = "#DCECF6"
AMBER = "#B56B14"
AMBER_LIGHT = "#FDF0DC"
VERMILION = "#C84B00"
GREEN = "#007E5B"


def configure_rc():
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
        "mathtext.fontset": "stix",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "axes.edgecolor": INK,
        "axes.linewidth": 0.7,
        "xtick.color": INK,
        "ytick.color": INK,
        "text.color": INK,
    })


def add_callout(ax, xy_target, xy_text, text, ha="center", va="center", color=INK, dot_color=WHITE, fontsize=8.2):
    """Crisp white-haloed pointer line inspired by Fig01_shipyard_problem.png."""
    # White halo under dark pointer line
    ax.plot(
        [xy_target[0], xy_text[0]],
        [xy_target[1], xy_text[1]],
        color=WHITE,
        lw=1.9,
        solid_capstyle="round",
        zorder=8,
    )
    ax.plot(
        [xy_target[0], xy_text[0]],
        [xy_target[1], xy_text[1]],
        color=INK,
        lw=0.85,
        solid_capstyle="round",
        zorder=9,
    )
    ax.scatter(
        [xy_target[0]],
        [xy_target[1]],
        s=15,
        facecolor=dot_color,
        edgecolor=INK,
        linewidth=0.85,
        zorder=10,
    )
    ax.text(
        xy_text[0],
        xy_text[1],
        text,
        fontsize=fontsize,
        ha=ha,
        va=va,
        color=color,
        bbox=dict(boxstyle="round,pad=0.14", facecolor=WHITE, edgecolor="none", alpha=0.88),
        zorder=11,
    )


def build():
    configure_rc()
    fig = plt.figure(figsize=(FIG_W_MM * MM_TO_IN, FIG_H_MM * MM_TO_IN), dpi=300, facecolor=WHITE)

    # Full-figure normalized coordinate axis for exact mm-level layout control
    # Convert mm coordinates (origin bottom-left) cleanly to [0, 1]
    def rect_mm(x, y, w, h):
        return [x / FIG_W_MM, y / FIG_H_MM, w / FIG_W_MM, h / FIG_H_MM]

    # Top-level overlay axis for panel headings & subtle section divider
    ax_bg = fig.add_axes([0, 0, 1, 1], frameon=False)
    ax_bg.set_xlim(0, FIG_W_MM)
    ax_bg.set_ylim(0, FIG_H_MM)
    ax_bg.set_xticks([])
    ax_bg.set_yticks([])

    # =========================================================================
    # PANEL (a): PAIRED IDENTICAL-CAMERA BLENDER 3D SHIPYARD STATES AT t = 4
    # =========================================================================
    # y from 50.5 to 96.5 mm (height 46.0 mm)
    ax_bg.text(2.0, 94.8, "(a)", fontsize=10.0, fontweight="bold", va="center", ha="left", color=INK)
    ax_bg.text(8.5, 94.8, "Paired shipyard assembly-bay states at fixed time $t = 4$ (identical camera and placements)", fontsize=8.8, fontweight="bold", va="center", ha="left", color=INK)

    img_orig = Image.open(os.path.join(RAW_DIR, "fig01_blender_orig.png"))
    img_usn = Image.open(os.path.join(RAW_DIR, "fig01_blender_usn.png"))

    # Two equal-width image axes: w = 61.37 mm each, h = 41.2 mm (aspect ~1.49 vs image 1.424; crop slightly top/bottom cleanly)
    # Image is 1680 x 1180; crop slightly to 1680 x 1110 (removing small bottom concrete margin) -> exact aspect 1.5135
    crop_box = (0, 18, 1680, 1138)
    img_orig_c = img_orig.crop(crop_box)
    img_usn_c = img_usn.crop(crop_box)

    w_img = 61.37
    h_img = w_img * (img_orig_c.size[1] / img_orig_c.size[0])  # ~40.91 mm
    y_img = 51.4

    for idx, (x0, im, title, vacated) in enumerate([
        (2.0, img_orig_c, "Original execution ($t = 4$): bay full", False),
        (2.0 + w_img + 4.0, img_usn_c, "Normalized execution ($t = 4$): $(0,0)$ free", True),
    ]):
        ax = fig.add_axes(rect_mm(x0, y_img, w_img, h_img))
        ax.imshow(im, extent=[0, 100, 0, 100], aspect="auto")
        ax.set_xlim(0, 100)
        ax.set_ylim(0, 100)
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_edgecolor(INK)
            sp.set_linewidth(0.75)

        # Crisp top banner pill inside upper-left of each 3D frame (zero overlap with crane or blocks!)
        ax.text(
            2.2,
            95.5,
            title,
            fontsize=8.1,
            fontweight="bold",
            ha="left",
            va="top",
            color=INK,
            bbox=dict(boxstyle="round,pad=0.22", facecolor=WHITE, edgecolor=RULE, linewidth=0.55, alpha=0.94),
            zorder=12,
        )

        # Exact normalized image coordinates (measured on 1680x1120 cropped render):
        # Block A / Vacated (0,0) center: ~(31, 31)
        # Block B (1,0) center: ~(47, 45)
        # Locked Resident (2,0) center: ~(64, 57)
        if not vacated:
            add_callout(ax, (29.5, 34.5), (15.0, 67.0), "$A\\;(0,0)$", ha="center", va="center", color=BLUE, dot_color=BLUE, fontsize=8.2)
            add_callout(ax, (47.5, 49.0), (35.5, 76.5), "$B\\;(1,0)$", ha="center", va="center", color=AMBER, dot_color=AMBER, fontsize=8.2)
            add_callout(ax, (66.5, 58.0), (80.0, 22.0), "Locked\nresident $(2,0)$", ha="center", va="center", color=INK, dot_color=CHARCOAL, fontsize=8.0)
        else:
            add_callout(ax, (30.5, 30.0), (19.0, 68.0), "Vacated $(0,0)$\n($A$ left at $3.2$)", ha="center", va="center", color=BLUE, dot_color=WHITE, fontsize=8.0)
            add_callout(ax, (47.5, 49.0), (42.5, 77.5), "$B\\;(1,0)$", ha="center", va="center", color=AMBER, dot_color=AMBER, fontsize=8.2)
            add_callout(ax, (66.5, 58.0), (80.0, 22.0), "Resident $(2,0)$\nunchanged", ha="center", va="center", color=INK, dot_color=CHARCOAL, fontsize=8.0)

    # Subtle separator line between Panel (a) and Panel (b)
    ax_bg.plot([2.0, FIG_W_MM - 2.0], [49.4, 49.4], color=RULE, lw=0.6)

    # =========================================================================
    # PANEL (b): ALIGNED DUAL GANTT EXECUTION TIMELINES (t in [0.7, 6.45])
    # =========================================================================
    ax_bg.text(2.0, 46.8, "(b)", fontsize=10.0, fontweight="bold", va="center", ha="left", color=INK)
    ax_bg.text(8.5, 46.8, "Aligned execution timelines: owner $A$ contracts inside $[2.4,3.2]$ with external milestones fixed", fontsize=8.5, fontweight="bold", va="center", ha="left", color=INK)

    # Timeline axis box: x = 23.0..127.8 (w = 104.8 mm), y = 11.2..43.6 (h = 32.4 mm)
    ax_t = fig.add_axes(rect_mm(23.0, 11.2, 104.8, 32.4))
    ax_t.set_xlim(0.75, 6.42)
    ax_t.set_ylim(0.0, 10.0)
    ax_t.spines["top"].set_visible(False)
    ax_t.spines["right"].set_visible(False)
    ax_t.spines["left"].set_visible(False)
    ax_t.spines["bottom"].set_color(INK)
    ax_t.spines["bottom"].set_linewidth(0.75)
    ax_t.set_yticks([])
    ax_t.set_xticks([1, 2, 3, 4, 5, 6])
    ax_t.set_xticklabels(["1", "2", "3", "4", "5", "6"], fontsize=8.4)
    ax_t.tick_params(axis="x", length=3.0, width=0.7, pad=2.0)

    # X-axis title directly on left of ticks
    ax_bg.text(21.2, 8.2, "Time $t$", fontsize=8.4, ha="right", va="center", color=INK)

    # Vertical fixed external milestone guides at t = 2 (p), t = 4 (t — highlighted!), t = 6 (c_B)
    for t_val, lw, col, dash in [
        (2.0, 0.65, RULE, (2.2, 2.0)),
        (4.0, 0.95, "#6B7680", (3.0, 1.8)),
        (6.0, 0.65, RULE, (2.2, 2.0)),
    ]:
        ax_t.axvline(t_val, ymin=0.02, ymax=0.96, color=col, lw=lw, linestyle=(0, dash), zorder=1)
    # Tag vertical t = 4 reference centered at x = 4.0 (equidistant from a_1 at 3.0 and c_A at 5.0!)
    ax_t.text(4.0, 9.25, "$t = 4$ snapshot", fontsize=8.0, style="italic", color=MUTED, ha="center", va="center",
              bbox=dict(boxstyle="square,pad=0.06", facecolor=WHITE, edgecolor="none"), zorder=7)

    # Helper to draw Gantt residence interval bar
    def draw_bar(y, t0, t1, face, edge, lw=1.0, dashed=False, zorder=3):
        h = 1.08
        rect = FancyBboxPatch(
            (t0, y - h / 2),
            t1 - t0,
            h,
            boxstyle="round,pad=0.02,rounding_size=0.06",
            facecolor=face,
            edgecolor=edge,
            linewidth=lw,
            linestyle=(0, (3.2, 1.8)) if dashed else "solid",
            zorder=zorder,
        )
        ax_t.add_patch(rect)

    # Row Y positions inside ax_t [0..10]:
    # Original execution band: A at y = 8.0, B at y = 5.7
    # Normalized execution band: A at y = 3.1, B at y = 1.1
    y_oa, y_ob = 8.15, 5.85
    y_na, y_nb = 3.05, 0.95

    # Horizontal dashed separator between Original and Normalized bands
    ax_t.axhline(4.55, color="#D8DEE4", lw=0.6, linestyle="-", zorder=0)

    # Left group & owner row labels in ax_bg (exact alignment with ax_t y-coords!)
    def y_to_mm(y_val):
        return 11.2 + (y_val / 10.0) * 32.4

    ax_bg.text(2.2, y_to_mm(7.55), "Original", fontsize=8.5, fontweight="bold", ha="left", va="center", color=INK)
    ax_bg.text(2.2, y_to_mm(6.25), "execution", fontsize=8.2, ha="left", va="center", color=MUTED)
    ax_bg.text(20.6, y_to_mm(y_oa), "$A$", fontsize=8.8, fontweight="bold", ha="right", va="center", color=BLUE)
    ax_bg.text(20.6, y_to_mm(y_ob), "$B$", fontsize=8.8, fontweight="bold", ha="right", va="center", color=AMBER)

    ax_bg.text(2.2, y_to_mm(2.60), "Normalized", fontsize=8.5, fontweight="bold", ha="left", va="center", color=BLUE)
    ax_bg.text(2.2, y_to_mm(1.30), "execution", fontsize=8.2, ha="left", va="center", color=MUTED)
    ax_bg.text(20.6, y_to_mm(y_na), "$A$", fontsize=8.8, fontweight="bold", ha="right", va="center", color=BLUE)
    ax_bg.text(20.6, y_to_mm(y_nb), "$B$", fontsize=8.8, fontweight="bold", ha="right", va="center", color=AMBER)

    # --- ORIGINAL EXECUTION ---
    draw_bar(y_oa, 1.0, 5.0, BLUE_LIGHT, BLUE, lw=1.0)
    draw_bar(y_ob, 2.0, 6.0, AMBER_LIGHT, AMBER, lw=1.0, dashed=True)

    # Events on Original A: (1, 3, 5)
    for tv, lab in [(1.0, "$a_0$"), (3.0, "$a_1$"), (5.0, "$c_A$")]:
        ax_t.scatter([tv], [y_oa], s=26, facecolor=BLUE, edgecolor=WHITE, linewidth=0.6, zorder=6)
        ax_t.text(tv, y_oa + 0.78, lab, fontsize=8.3, ha="center", va="bottom", color=INK, zorder=7)

    # Events on Original B: (2, 4, 6) with crisp white halo over dashed guides
    for tv, lab in [(2.0, "$p$"), (4.0, "$t$"), (6.0, "$c_B$")]:
        ax_t.scatter([tv], [y_ob], s=26, marker="s", facecolor=WHITE, edgecolor=INK, linewidth=0.95, zorder=6)
        ax_t.text(
            tv, y_ob - 0.72, lab, fontsize=8.3, ha="center", va="top", color=INK,
            bbox=dict(boxstyle="square,pad=0.04", facecolor=WHITE, edgecolor="none"), zorder=7,
        )

    # Cross-owner precedence arrows (vermilion): a_0 (1) -> t (4) and p (2) -> a_1 (3)
    arr1 = FancyArrowPatch(
        (1.08, y_oa - 0.45),
        (3.92, y_ob + 0.48),
        connectionstyle="arc3,rad=0.14",
        arrowstyle="-|>,head_length=3.6,head_width=2.0",
        color=VERMILION,
        linewidth=1.05,
        zorder=5,
    )
    ax_t.add_patch(arr1)
    for col, lw, z in [(WHITE, 2.6, 5.1), (VERMILION, 1.05, 5.2)]:
        arr2 = FancyArrowPatch(
            (2.06, y_ob + 0.48),
            (2.94, y_oa - 0.45),
            connectionstyle="arc3,rad=-0.16",
            arrowstyle="-|>,head_length=3.6,head_width=2.0" if lw < 2 else "-",
            color=col,
            linewidth=lw,
            zorder=z,
        )
        ax_t.add_patch(arr2)
    # Place cross-owner legend strictly ABOVE Original B's bar (in open space right of c_A = 5.0!)
    ax_t.text(
        5.14, 8.38, "Covers: $a_0 \\!\\to\\! t,\\; p \\!\\to\\! a_1$",
        fontsize=8.0, color=VERMILION, ha="left", va="center",
        bbox=dict(boxstyle="square,pad=0.05", facecolor=WHITE, edgecolor="none"), zorder=7,
    )
    ax_t.text(
        5.14, 7.22, "Given: $p \\prec t$",
        fontsize=8.0, color=MUTED, ha="left", va="center",
        bbox=dict(boxstyle="square,pad=0.05", facecolor=WHITE, edgecolor="none"), zorder=7,
    )

    # --- NORMALIZED EXECUTION ---
    draw_bar(y_na, 1.0, 5.0, "none", "#9DA7B0", lw=0.7, dashed=True, zorder=2)
    draw_bar(y_na, 2.4, 3.2, BLUE_LIGHT, BLUE, lw=1.15, zorder=4)
    draw_bar(y_nb, 2.0, 6.0, AMBER_LIGHT, AMBER, lw=1.0, dashed=True, zorder=3)

    # Staggered Rougier-style leader stems: a_0 (2.4) upper-left, c_A (3.2) upper-right (finishing < 3.92),
    # and a_1 (2.8) cleanly BELOW bar in the wide open pocket between p=2 and t=4!
    ax_t.scatter([2.4, 2.8, 3.2], [y_na, y_na, y_na], s=24, facecolor=BLUE, edgecolor=WHITE, linewidth=0.55, zorder=6)
    # a_0 (2.4) -> cleanly left of p=2.0 vertical guide so zero contact with p!
    ax_t.plot([2.4, 2.18, 1.90], [y_na + 0.34, y_na + 0.72, y_na + 0.72], color=BLUE, lw=0.65, zorder=5)
    ax_t.text(1.86, y_na + 0.72, "$a_0\\,(2.4)$", fontsize=8.0, ha="right", va="center", color=BLUE,
              bbox=dict(boxstyle="square,pad=0.04", facecolor=WHITE, edgecolor="none"), zorder=7)
    # c_A (3.2) -> upper-right, ending strictly left of t=4.0 guide!
    ax_t.plot([3.2, 3.30], [y_na + 0.34, y_na + 0.76], color=BLUE, lw=0.65, zorder=5)
    ax_t.text(3.32, y_na + 0.76, "$c_A\\,(3.2)$", fontsize=8.0, ha="left", va="center", color=BLUE,
              bbox=dict(boxstyle="square,pad=0.04", facecolor=WHITE, edgecolor="none"), zorder=7)
    # a_1 (2.8) -> cleanly BELOW bar in wide-open pocket
    ax_t.plot([2.8, 2.8], [y_na - 0.34, y_na - 0.84], color=BLUE, lw=0.65, zorder=5)
    ax_t.text(2.8, y_na - 0.86, "$a_1\\,(2.8)$", fontsize=8.0, ha="center", va="top", color=BLUE, zorder=7)

    # Fixed B milestones pinned identically at (2, 4, 6) with clean white halo over dashed guides
    for tv, lab in [(2.0, "$p$"), (4.0, "$t$"), (6.0, "$c_B$")]:
        ax_t.scatter([tv], [y_nb], s=26, marker="s", facecolor=WHITE, edgecolor=INK, linewidth=0.95, zorder=6)
        ax_t.text(
            tv, y_nb + 0.68, lab, fontsize=8.0, ha="center", va="bottom", color=INK,
            bbox=dict(boxstyle="square,pad=0.04", facecolor=WHITE, edgecolor="none"), zorder=7,
        )

    # Direct note on right of normalized bar explaining cleared slot before t = 4
    ax_t.text(
        4.12, y_na, "slot $(0,0)$ free before $t=4$", fontsize=8.0, color=BLUE, ha="left", va="center",
        style="italic", bbox=dict(boxstyle="square,pad=0.04", facecolor=WHITE, edgecolor="none"), zorder=7,
    )

    # =========================================================================
    # BOTTOM COMPACT SUMMARY STRIP (y = 1.6..6.4 mm): q(S): 2 -> 1 + legend
    # =========================================================================
    strip = FancyBboxPatch(
        (2.0, 1.5),
        FIG_W_MM - 4.0,
        5.0,
        boxstyle="round,pad=0.0,rounding_size=0.9",
        facecolor="#F2F6FA",
        edgecolor="#C8D4DF",
        linewidth=0.6,
        zorder=2,
    )
    ax_bg.add_patch(strip)
    ax_bg.text(4.2, 4.0, "Persistent unstarted owners:", fontsize=8.3, fontweight="bold", ha="left", va="center", color=INK, zorder=3)
    ax_bg.text(44.5, 4.0, "Full  $q(S) = 2$", fontsize=8.3, ha="left", va="center", color=INK, zorder=3)
    ax_bg.annotate(
        "",
        xy=(72.8, 4.0),
        xytext=(64.0, 4.0),
        arrowprops=dict(arrowstyle="-|>,head_length=0.35,head_width=0.22", color=BLUE, lw=1.05),
        zorder=3,
    )
    ax_bg.text(74.4, 4.0, "USN  $q(S) = 1$", fontsize=8.3, fontweight="bold", ha="left", va="center", color=BLUE, zorder=3)
    # Mini legend right side of strip
    ax_bg.scatter([99.5], [4.0], s=18, facecolor=BLUE, edgecolor=INK, linewidth=0.4, zorder=4)
    ax_bg.text(101.6, 4.0, "contracted", fontsize=8.0, ha="left", va="center", color=MUTED, zorder=4)
    ax_bg.scatter([116.5], [4.0], s=18, marker="s", facecolor=WHITE, edgecolor=INK, linewidth=0.85, zorder=4)
    ax_bg.text(118.6, 4.0, "fixed", fontsize=8.0, ha="left", va="center", color=MUTED, zorder=4)

    out_pdf = os.path.join(OUT_DIR, "fig01_scenario_usn.pdf")
    out_svg = os.path.join(OUT_DIR, "fig01_scenario_usn.svg")
    fig.savefig(out_pdf, format="pdf", dpi=300)
    fig.savefig(out_svg, format="svg", dpi=300)
    plt.close(fig)
    print("SAVED:", out_pdf, out_svg)


if __name__ == "__main__":
    build()

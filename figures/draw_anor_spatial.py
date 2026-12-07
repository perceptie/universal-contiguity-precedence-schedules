"""Draw Figures 7, 8, and 9 (Spatial Suites S1, S2, S3, S4a) directly from
verified locked-spatial benchmark CSV/JSON outputs.

Exact sn-jnl print width = 130.74 mm, Times New Roman + STIXGeneral, min font >= 8.0 pt:
  - Fig. 7: S1 three-paradigm 3x3 trellis + S2 explicit/contact forest (130.74 x 134 mm)
  - Fig. 8: S3 sub-block rank scatter + R5 commitment spectrum + 35 area cores (130.74 x 110 mm)
  - Fig. 9: S4a 14x6 feasibility matrix + matched commitment curves (130.74 x 104 mm)
"""
from __future__ import annotations

import csv
import json
import os
from collections import Counter, defaultdict
from statistics import median

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle, Circle, FancyBboxPatch
import matplotlib.ticker as ticker

from style_anor import (
    AMBER, AMBER_TINT, BACKEND_STYLE, BLUE, BLUE_TINT, CHARCOAL, FIG_W_IN,
    FIG_W_MM, FLOW_STYLE, GRAY, GRAY_TINT, GREEN, GRID, INK, MM_TO_IN, MUTED,
    PURPLE, ROSE_TINT, RULE, TEAL_TINT, VERMILION, WHITE, apply_style,
    clean_axes, save_figure,
)

FIG_DIR = os.path.dirname(os.path.abspath(__file__))
SP_DIR = os.environ.get(
    "USN_SPATIAL_DIR",
    os.path.abspath(os.path.join(FIG_DIR, "..", "spatial_e2e"))
    if os.path.isdir(os.path.join(FIG_DIR, "..", "spatial_e2e"))
    else os.path.abspath(os.path.join(FIG_DIR, "..", "spatial")),
)


def read_csv(name: str):
    with open(os.path.join(SP_DIR, name), newline="") as f:
        return list(csv.DictReader(f))


def quantiles(vals):
    arr = np.sort(np.asarray(vals, dtype=float))
    return float(np.median(arr)), float(np.percentile(arr, 25)), float(np.percentile(arr, 75))


def rect_mm(w_mm, h_mm, x, y, w, h):
    return [x / w_mm, y / h_mm, w / w_mm, h / h_mm]


# =============================================================================
# FIG. 7: S1 three-paradigm 3x3 trellis + S2 explicit/contact encoding forest
# =============================================================================
def draw_fig07():
    apply_style()
    H_MM = 134.0
    fig = plt.figure(figsize=(FIG_W_IN, H_MM * MM_TO_IN), dpi=300)
    ax_bg = fig.add_axes([0, 0, 1, 1], frameon=False)
    ax_bg.set_xlim(0, FIG_W_MM)
    ax_bg.set_ylim(0, H_MM)
    ax_bg.set_xticks([])
    ax_bg.set_yticks([])

    ax_bg.text(2.0, H_MM - 2.6, "(a)", fontsize=10.0, fontweight="bold", ha="left", va="center")
    ax_bg.text(8.5, H_MM - 2.6, "S1 locked-completion scaling across three solver paradigms (30 s cap)", fontsize=8.6, fontweight="bold", ha="left", va="center")

    s1_rows = read_csv("s1_scaling.csv")
    backends = ["CP", "Z3", "HiGHS-MILP"]
    regimes = [("R1", "R1 · Shipyard"), ("R2", "R2 · Cross-bay"), ("R3", "R3 · Cycle chains")]
    flows = ["Full", "TG", "USN"]
    ns = [30, 60, 80, 100, 120, 150]

    # Per (backend, regime, n, method, case_id) -> median capped seconds across 3 reps -> median across 2 cases
    per_case = defaultdict(list)
    for r in s1_rows:
        t_cap = float(r["seconds"]) if r["status"] in ("YES", "NO") else float(r["cap_s"])
        per_case[(r["backend"], r["regime"], int(r["n"]), r["method"], r["case_id"])].append(t_cap)

    agg = {}
    for bk in backends:
        for rg, _ in regimes:
            for n in ns:
                for m in flows:
                    vals = [median(vs) for (b0, r0, n0, m0, _), vs in per_case.items() if b0 == bk and r0 == rg and n0 == n and m0 == m]
                    if vals:
                        agg[(bk, rg, n, m)] = median(vals)

    # 3x3 trellis geometry:
    # Left backend header strip x = 2.0..18.5, y-axis ticks at x = 28.0
    # 3 columns: w = 31.0 mm, gap = 3.0 mm -> x = 28.5, 62.5, 96.5 (right = 127.5)
    # 3 rows (top to bottom): y = 107.0, 85.2, 63.4, h = 18.6 mm (gap 3.2 mm)
    col_xs = [28.5, 62.5, 96.5]
    row_ys = [107.0, 85.2, 63.4]
    cw, ch = 31.0, 18.6

    for r_i, bk in enumerate(backends):
        bst = BACKEND_STYLE[bk]
        yc_mm = row_ys[r_i] + ch / 2.0
        # Crisp backend identity badge safely centered at x = 7.6 mm
        ax_bg.scatter([7.6], [yc_mm + 2.4], s=28, marker=bst["marker"], facecolor=bst["mfc"], edgecolor=bst["mec"], linewidth=0.55, zorder=5)
        b_lab = "HiGHS-\nMILP" if bk == "HiGHS-MILP" else bst["label"]
        ax_bg.text(7.6, yc_mm - 2.0, b_lab, fontsize=8.0, fontweight="bold", ha="center", va="top", color=bst["color"])

        for c_i, (rg, rtitle) in enumerate(regimes):
            ax = fig.add_axes(rect_mm(FIG_W_MM, H_MM, col_xs[c_i], row_ys[r_i], cw, ch))
            clean_axes(ax, "y")
            ax.set_yscale("log")
            ax.set_ylim(0.008, 48.0)
            ax.axhline(30.0, color=MUTED, ls="--", lw=0.7, zorder=2)

            for m in flows:
                st = FLOW_STYLE[m]
                xs = [n for n in ns if (bk, rg, n, m) in agg]
                ys = [agg[(bk, rg, n, m)] for n in xs]
                ax.plot(
                    xs, ys, color=st["color"], ls=st["ls"], lw=st["lw"],
                    marker=st["marker"], ms=st["ms"] - 0.3, mfc=st["mfc"], mec=st["mec"], mew=st["mew"],
                    zorder=st["z"],
                )

            if r_i == 0:
                ax.set_title(rtitle, fontsize=8.5, fontweight="bold", pad=3.5)
            ax.set_xlim(22, 158)
            ax.set_xticks([30, 60, 100, 150])
            if r_i == 2:
                ax.set_xticklabels(["30", "60", "100", "150"], fontsize=8.0)
                if c_i == 1:
                    ax.set_xlabel("Schedule size $N$ (owners)", fontsize=8.4, labelpad=1.8)
            else:
                ax.set_xticklabels([])

            ax.set_yticks([0.01, 0.1, 1.0, 10.0])
            if c_i == 0:
                ax.set_yticklabels(["0.01", "0.1", "1", "10"], fontsize=8.0)
                if r_i == 1:
                    ax.set_ylabel("Capped time (s)", fontsize=8.4, labelpad=1.5)
            else:
                ax.set_yticklabels([])
            ax.yaxis.set_minor_locator(ticker.NullLocator())

    # Shared S1 flow legend centered cleanly below trellis (y = 48.2..52.2 mm)
    f_handles = [
        Line2D([0], [0], color=FLOW_STYLE[m]["color"], ls=FLOW_STYLE[m]["ls"], lw=FLOW_STYLE[m]["lw"],
               marker=FLOW_STYLE[m]["marker"], ms=FLOW_STYLE[m]["ms"], mfc=FLOW_STYLE[m]["mfc"],
               mec=FLOW_STYLE[m]["mec"], mew=FLOW_STYLE[m]["mew"], label=lab)
        for m, lab in [("Full", "Full events"), ("TG", "Target-guarded (TG)"), ("USN", "USN whole-block")]
    ]
    f_handles.append(Line2D([0], [0], color=MUTED, ls="--", lw=0.75, label="30 s cap"))
    fig.legend(
        handles=f_handles, loc="lower center", bbox_to_anchor=(0.56, 47.8 / H_MM),
        ncol=4, frameon=False, handlelength=1.9, columnspacing=1.0, handletextpad=0.45, fontsize=8.1,
    )

    # Divider between (a) and (b)
    ax_bg.plot([2.0, FIG_W_MM - 2.0], [46.2, 46.2], color=RULE, lw=0.55)

    # --- Panel (b): S2 Explicit / Contact encoding paired ratio forest plot ---
    ax_bg.text(2.0, 43.4, "(b)", fontsize=10.0, fontweight="bold", ha="left", va="center")
    ax_bg.text(8.5, 43.4, "S2 coordinate encoding: paired explicit / contact runtime ratio (jointly decided)", fontsize=8.5, fontweight="bold", ha="left", va="center")

    s2_rows = read_csv("s2_paired.csv")
    reg_order = ["R1", "R2", "R3", "R4", "R5"]
    reg_labels = ["R1 · Shipyard", "R2 · Cross-bay", "R3 · Cycles", "R4 · Sub-block", "R5 · Handoff"]

    s2_agg = {}
    s2_counts = Counter()
    for bk in ("CP", "Z3"):
        for rg in reg_order:
            vals = [float(r["ratio"]) for r in s2_rows if r["backend"] == bk and r["regime"] == rg and r["all_decided"] == "True"]
            s2_counts[bk] += len(vals)
            s2_agg[(bk, rg)] = quantiles(vals)

    ax_f = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 26.0, 9.2, 102.2, 25.4))
    clean_axes(ax_f, "x")
    ax_f.set_xscale("log")
    ax_f.axvline(1.0, color=INK, ls="--", lw=0.8, zorder=2)

    y_pos = np.arange(len(reg_order))[::-1]
    for i, rg in enumerate(reg_order):
        y = y_pos[i]
        if i % 2 == 1:
            ax_f.axhspan(y - 0.45, y + 0.45, color="#F7F9FB", zorder=0)
        for bk, dy in [("CP", 0.15), ("Z3", -0.15)]:
            bst = BACKEND_STYLE[bk]
            med, q1, q3 = s2_agg[(bk, rg)]
            ax_f.plot([q1, q3], [y + dy, y + dy], color=bst["color"], lw=1.25, solid_capstyle="round", zorder=4)
            ax_f.scatter([med], [y + dy], s=26, marker=bst["marker"], facecolor=bst["mfc"], edgecolor=bst["mec"], linewidth=0.5, zorder=5)

    ax_f.set_yticks(y_pos)
    ax_f.set_yticklabels(reg_labels, fontsize=8.2)
    ax_f.set_ylim(-0.6, len(reg_order) - 0.4)
    ax_f.set_xlim(0.14, 1.38)
    ax_f.set_xticks([0.2, 0.3, 0.5, 0.75, 1.0, 1.25])
    ax_f.set_xticklabels(["0.2", "0.3", "0.5", "0.75", "1.0", "1.25"], fontsize=8.1)
    ax_f.xaxis.set_minor_locator(ticker.NullLocator())
    ax_f.set_xlabel("Explicit / contact median time ratio  ($<1$: explicit faster; macro coords $2 \\to 0$)", fontsize=8.3, labelpad=1.8)
    ax_f.text(0.155, 0.35, "explicit faster ←", fontsize=8.0, style="italic", color=MUTED, ha="left", va="center")

    s2_handles = [
        Line2D([0], [0], color=BLUE, lw=1.25, marker="s", ms=4.6, mfc=BLUE, mec=CHARCOAL, mew=0.45, label=f"CP-SAT ($n={s2_counts['CP']}/142$, med. [IQR])"),
        Line2D([0], [0], color=GREEN, lw=1.25, marker="^", ms=5.0, mfc=GREEN, mec=CHARCOAL, mew=0.45, label=f"Z3 ($n={s2_counts['Z3']}/142$, med. [IQR])"),
    ]
    ax_f.legend(handles=s2_handles, loc="lower center", bbox_to_anchor=(0.48, 1.02), ncol=2, frameon=False, handlelength=1.6, columnspacing=1.2, fontsize=8.0)

    save_figure(fig, FIG_DIR, "fig07_s1_s2_spatial_encodings")


# =============================================================================
# FIG. 8: Sub-block rank scatter (a), R5 commitment spectrum (b), area cores (c)
# =============================================================================
def draw_fig08():
    apply_style()
    H_MM = 110.0
    fig = plt.figure(figsize=(FIG_W_IN, H_MM * MM_TO_IN), dpi=300)
    ax_bg = fig.add_axes([0, 0, 1, 1], frameon=False)
    ax_bg.set_xlim(0, FIG_W_MM)
    ax_bg.set_ylim(0, H_MM)
    ax_bg.set_xticks([])
    ax_bg.set_yticks([])

    sp_json = json.loads(open(os.path.join(SP_DIR, "spectrum_r4_r5.json")).read())
    sp_csv = read_csv("spectrum_r4_r5.csv")
    cores_json = json.loads(open(os.path.join(SP_DIR, "dual_area_cores.json")).read())

    # --- Top-left (a): Equal-aspect paired rank scatter with multiplicity bubbles ---
    ax_bg.text(2.0, H_MM - 2.6, "(a)", fontsize=10.0, fontweight="bold", ha="left", va="center")
    ax_bg.text(8.5, H_MM - 2.6, "Sub-block rank contraction", fontsize=8.6, fontweight="bold", ha="left", va="center")

    # Square axis box: 42 x 42 mm at x = 13.0, y = 60.5
    ax_a = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 13.0, 61.0, 42.5, 42.5))
    clean_axes(ax_a, "")
    ax_a.grid(True, color=GRID, lw=0.5, zorder=0)

    # Count multiplicity separately for R4 and R5
    r4_pts = Counter()
    r5_pts = Counter()
    r4_zero_tot = 0
    r4_zero_red = 0
    for item in sp_json:
        wr, sr = int(item["whole_rank"]), int(item["subblock_rank"])
        if item["regime"] == "R4":
            r4_pts[(wr, sr)] += 1
            if int(item["U"]) > 0 and int(item["q_full"]) == int(item["U"]):
                r4_zero_tot += 1
                if sr < wr:
                    r4_zero_red += 1
        else:
            r5_pts[(wr, sr)] += 1

    max_rank = max(max(wr for wr, _ in r4_pts), max(wr for wr, _ in r5_pts))
    lim_hi = max_rank + 18
    ax_a.plot([0, lim_hi], [0, lim_hi], color=MUTED, ls="--", lw=0.75, zorder=2)
    ax_a.text(lim_hi * 0.72, lim_hi * 0.80, "$y = x$", fontsize=8.0, style="italic", color=MUTED, rotation=45, ha="center", va="center")

    # Bubble area strictly proportional to count: s = 14 * count (min 16)
    for pts, col, mk, lab in [(r4_pts, BLUE, "o", "R4 ($n=96$)"), (r5_pts, VERMILION, "D", "R5 ($n=16$)")]:
        xs = [k[0] for k in pts]
        ys = [k[1] for k in pts]
        ss = [12.0 + 10.5 * v for v in pts.values()]
        ax_a.scatter(xs, ys, s=ss, marker=mk, facecolor=col, edgecolor=WHITE, linewidth=0.55, alpha=0.86, label=lab, zorder=5)

    ax_a.set_xlim(0, lim_hi)
    ax_a.set_ylim(0, lim_hi)
    ax_a.set_aspect("equal", adjustable="box")
    ax_a.set_xlabel("Whole-block event rank", fontsize=8.3, labelpad=1.5)
    ax_a.set_ylabel("Sub-block event rank", fontsize=8.3, labelpad=1.5)
    ax_a.text(
        lim_hi * 0.96, lim_hi * 0.05,
        f"R4 zero-whole subset:\n{r4_zero_red}/{r4_zero_tot} reduced",
        fontsize=8.0, ha="right", va="bottom", color=INK,
        bbox=dict(boxstyle="round,pad=0.22", facecolor=WHITE, edgecolor=RULE, lw=0.5, alpha=0.92),
    )
    # Compact legend + multiplicity note in upper-left empty corner
    leg_a = ax_a.legend(loc="upper left", frameon=True, facecolor=WHITE, edgecolor="none", framealpha=0.9, borderpad=0.2, handletextpad=0.35, fontsize=8.0, markerscale=0.75)

    # --- Top-right (b): R5 commitment spectrum q(b) with broken axis + isolated ESN ---
    ax_bg.text(62.5, H_MM - 2.6, "(b)", fontsize=10.0, fontweight="bold", ha="left", va="center")
    ax_bg.text(69.0, H_MM - 2.6, "R5 commitment spectrum $q(b)$ & ESN", fontsize=8.6, fontweight="bold", ha="left", va="center")

    # Main finite-budget axis (x = 71.5..114.5, w=43.0) + isolated ESN strip sharing IDENTICAL y-axis
    ax_b1 = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 71.5, 61.0, 43.0, 42.5))
    ax_b2 = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 117.2, 61.0, 11.2, 42.5), sharey=ax_b1)
    clean_axes(ax_b1, "y")
    ax_b2.spines["top"].set_visible(False)
    ax_b2.spines["right"].set_visible(False)
    ax_b2.spines["left"].set_visible(False)
    ax_b2.grid(True, axis="y", color=GRID, lw=0.55, zorder=0)
    ax_b2.set_axisbelow(True)

    r5_rows = [r for r in sp_csv if r["regime"] == "R5"]
    ns_r5 = sorted({int(r["n"]) for r in r5_rows})
    b_cols = [("q_0", "0"), ("q_1", "1"), ("q_2", "2"), ("q_4", "4"), ("q_8", "8"), ("q_16", "16")]
    x_idx = np.arange(len(b_cols))

    n_styles = {
        20: (GRAY, ":", "v", WHITE),
        40: (GREEN, "--", "^", GREEN),
        60: (BLUE, "-.", "s", BLUE),
        80: (CHARCOAL, "-", "o", CHARCOAL),
    }
    ymax_q = 0
    for n_val in ns_r5:
        sub = [r for r in r5_rows if int(r["n"]) == n_val]
        col, ls, mk, mfc = n_styles.get(n_val, (CHARCOAL, "-", "o", CHARCOAL))
        ys = [median([float(r[c]) for r in sub]) for c, _ in b_cols]
        y_esn = median([float(r["q_esn"]) for r in sub])
        ymax_q = max(ymax_q, max(ys), y_esn)
        ax_b1.plot(x_idx, ys, color=col, ls=ls, lw=1.15, marker=mk, ms=4.2, mfc=mfc, mec=CHARCOAL if mfc != WHITE else col, mew=0.65, label=f"$N={n_val}$", zorder=5)
        # Isolated hollow ESN endpoint (NO line connecting b=16 to ESN!)
        ax_b2.scatter([0.0], [y_esn], s=28, marker=mk, facecolor=WHITE, edgecolor=col, linewidth=1.1, zorder=6)

    # Set ticks FIRST and lock identical y-limits across both shared-y halves (zero scale drift!)
    ax_b1.set_yticks([0, 20, 40, 60])
    ax_b1.set_ylim(0, 74.0)
    ax_b2.set_ylim(0, 74.0)
    ax_b1.set_xticks(x_idx)
    ax_b1.set_xticklabels([lab for _, lab in b_cols], fontsize=8.1)
    ax_b1.set_xlim(-0.35, len(b_cols) - 0.65)
    ax_b1.set_xlabel("Commitment budget $b$", fontsize=8.3, labelpad=1.5)
    ax_b1.set_ylabel("Persistent owners $q$", fontsize=8.3, labelpad=1.5)

    ax_b2.set_xlim(-0.6, 0.6)
    ax_b2.set_xticks([0.0])
    ax_b2.set_xticklabels(["ESN"], fontsize=8.1, fontweight="bold")
    ax_b2.tick_params(axis="y", length=0, labelleft=False)

    # Draw crisp diagonal axis break ticks // between ax_b1 and ax_b2
    d_brk = 0.022
    ax_b1.plot((1 - d_brk, 1 + d_brk), (-d_brk, +d_brk), transform=ax_b1.transAxes, color=INK, lw=0.8, clip_on=False)
    ax_b2.plot((-d_brk * 3.5, +d_brk * 3.5), (-d_brk, +d_brk), transform=ax_b2.transAxes, color=INK, lw=0.8, clip_on=False)

    ax_b1.legend(loc="upper right", frameon=True, facecolor=WHITE, edgecolor="none", framealpha=0.88, ncol=2, handlelength=1.4, columnspacing=0.65, handletextpad=0.35, borderpad=0.2, fontsize=8.0)

    # Subtle divider between top row and Panel (c)
    ax_bg.plot([2.0, FIG_W_MM - 2.0], [49.4, 49.4], color=RULE, lw=0.55)

    # --- Bottom full-width (c): Independently verified minimal area obstructions ---
    by_case = cores_json["by_case"]
    # Verify strictly > cap and all single deletions <= capacity using exact arbitrary-precision int!
    by_reg = defaultdict(list)
    for item in by_case:
        cap = int(item["capacity"])
        pk = int(item["whole"]["minimum_peak_area"])
        assert pk > cap, f"Core not strictly > cap on {item['case_id']}"
        for sd in item["each_single_deletion"]:
            assert int(sd["minimum_peak_area"]) <= cap, f"Non-minimal core on {item['case_id']}"
        rg = item["regime"]
        # Exact float ratio (for 2^80-scale excess of +1, pk/cap = 1 + ~5e-26, plotted faithfully at >1.0)
        by_reg[rg].append(float(pk) / float(cap))

    ax_bg.text(2.0, 46.6, "(c)", fontsize=10.0, fontweight="bold", ha="left", va="center")
    ax_bg.text(8.5, 46.6, f"Independently verified inclusion-minimal area obstructions ($n = {len(by_case)}$ across 223 frozen inputs)", fontsize=8.5, fontweight="bold", ha="left", va="center")

    reg_c_order = [("R1", "R1 · Shipyard"), ("R4", "R4 · Sub-block"), ("R5", "R5 · Handoff"), ("audit", "Small controls")]
    reg_c_present = [(k, lab) for k, lab in reg_c_order if by_reg[k]]

    ax_c = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 31.0, 10.2, 97.2, 32.5))
    clean_axes(ax_c, "x")
    ax_c.axvline(1.0, color=VERMILION, ls="--", lw=0.9, zorder=2)
    ax_c.text(1.016, 1.50, "capacity ($1.0$)", fontsize=8.0, style="italic", color=VERMILION, ha="left", va="center",
              bbox=dict(boxstyle="square,pad=0.04", facecolor=WHITE, edgecolor="none"))
    ax_c.annotate(
        r"$\mathtt{audit\_big\_0}$: $+1$ ($10^{25}$ scale)",
        xy=(1.003, 0.06), xytext=(1.07, 0.48),
        fontsize=7.6, color=GREEN, ha="left", va="center",
        arrowprops=dict(arrowstyle="->", color=GREEN, lw=0.75, shrinkA=1, shrinkB=2, connectionstyle="arc3,rad=0.14"),
        bbox=dict(boxstyle="square,pad=0.04", facecolor=WHITE, edgecolor="none", alpha=0.92),
        zorder=7,
    )

    rng = np.random.default_rng(77)
    y_c = np.arange(len(reg_c_present))[::-1]
    c_cols = {"R1": BLUE, "R4": CHARCOAL, "R5": VERMILION, "audit": GREEN}
    c_mks = {"R1": "s", "R4": "o", "R5": "D", "audit": "^"}

    all_ratios = []
    for i, (rg, lab) in enumerate(reg_c_present):
        y = y_c[i]
        vals = sorted(by_reg[rg])
        all_ratios.extend(vals)
        if i % 2 == 1:
            ax_c.axhspan(y - 0.45, y + 0.45, color="#F7F9FB", zorder=0)
        # Deterministic small vertical spread for identical ratios so every single core is countable!
        counts_seen = Counter()
        ys_jit = []
        for v in vals:
            k_rep = counts_seen[round(v, 5)]
            counts_seen[round(v, 5)] += 1
            # Alternate offsets 0, +0.11, -0.11, +0.22, -0.22 ...
            off = 0.0 if k_rep == 0 else (0.085 * ((k_rep + 1) // 2) * (1 if k_rep % 2 == 1 else -1))
            ys_jit.append(y + off)
        ax_c.scatter(vals, ys_jit, s=22, marker=c_mks[rg], facecolor=c_cols[rg], edgecolor=WHITE, linewidth=0.45, alpha=0.9, zorder=5)
        med = median(vals)
        ax_c.plot([med, med], [y - 0.28, y + 0.28], color=INK, lw=1.4, zorder=6)

    ax_c.set_yticks(y_c)
    ax_c.set_yticklabels([f"{lab} ($n={len(by_reg[rg])}$)" for rg, lab in reg_c_present], fontsize=8.2)
    ax_c.set_ylim(-0.55, len(reg_c_present) - 0.45)
    ax_c.set_xlim(0.97, max(all_ratios) * 1.06)
    ax_c.set_xlabel("Minimum peak area / total bay capacity  (all single deletions $\\leq 1.0$; bars = median)", fontsize=8.2, labelpad=1.8)

    save_figure(fig, FIG_DIR, "fig08_s3_subblock_commitment_cores")


# =============================================================================
# FIG. 9: S4a discrete bay-width feasibility matrix (a) + matched q(b) (b)
# =============================================================================
def draw_fig09():
    apply_style()
    H_MM = 104.0
    fig = plt.figure(figsize=(FIG_W_IN, H_MM * MM_TO_IN), dpi=300)
    ax_bg = fig.add_axes([0, 0, 1, 1], frameon=False)
    ax_bg.set_xlim(0, FIG_W_MM)
    ax_bg.set_ylim(0, H_MM)
    ax_bg.set_xticks([])
    ax_bg.set_yticks([])

    s4_rows = read_csv("s4_capacity_sensitivity.csv")

    # Group rows by base_id sorted by delta_width ascending
    by_base = defaultdict(list)
    for r in s4_rows:
        by_base[r["base_id"]].append(r)
    for bid in by_base:
        by_base[bid].sort(key=lambda r: int(r["delta_width"]))

    # Ordered 14 schedules (R1 [2], R4 [6], R5 [6]) with compact readable names + increment key I..IV
    row_specs = [
        ("shipyard_n60_tight", "R1  shipyard_n60", "I", "s"),
        ("shipyard_n100_tight", "R1  shipyard_n100", "I", None),
        ("e23_forced_co_residence_n6_r0_scale1", "R4  forced_n6_r0", "II", None),
        ("e23_forced_co_residence_n12_r0_scale1", "R4  forced_n12_r0", "II", None),
        ("e23_forced_co_residence_n12_r1_scale1", "R4  forced_n12_r1", "II", None),
        ("e23_fragmented_locked_n6_r0_scale1", "R4  frag_n6_r0", "II", None),
        ("e23_fragmented_locked_n12_r0_scale1", "R4  frag_n12_r0", "II", "^"),
        ("e23_fragmented_locked_n12_r1_scale1", "R4  frag_n12_r1", "II", None),
        ("random_handoff_n40_s0", "R5  handoff_n40_s0", "III", None),
        ("random_handoff_n60_s0", "R5  handoff_n60_s0", "IV", "o"),
        ("random_handoff_n80_s0", "R5  handoff_n80_s0", "I", None),
        ("random_handoff_n80_s1", "R5  handoff_n80_s1", "III", None),
        ("random_handoff_n80_s2", "R5  handoff_n80_s2", "III", None),
        ("random_handoff_n80_s3", "R5  handoff_n80_s3", "III", None),
    ]

    # --- Panel (a): 14 x 6 discrete categorical feasibility matrix ---
    ax_bg.text(2.0, H_MM - 2.5, "(a)", fontsize=10.0, fontweight="bold", ha="left", va="center")
    ax_bg.text(8.5, H_MM - 2.5, "S4a bay-width feasibility regimes (14 schedules $\\times$ 6 discrete widths; 30 s CP-SAT)", fontsize=8.5, fontweight="bold", ha="left", va="center")

    # Matrix box: x = 35.0..85.4 (6 cols x 8.4 mm = 50.4 mm), y = 44.8..95.2 (14 rows x 3.6 mm = 50.4 mm)
    ax_m = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 35.0, 44.8, 50.4, 50.4))
    ax_m.set_xlim(0, 6)
    ax_m.set_ylim(0, 14)
    ax_m.invert_yaxis()
    ax_m.set_xticks(np.arange(6) + 0.5)
    ax_m.set_xticklabels([f"$k={k}$" for k in range(1, 7)], fontsize=8.1)
    ax_m.xaxis.tick_top()
    ax_m.tick_params(axis="x", length=0, pad=2.2)
    ax_m.set_yticks([])
    for sp in ax_m.spines.values():
        sp.set_edgecolor(INK)
        sp.set_linewidth(0.75)

    # Render each discrete cell with color + hatch/symbol double-encoding
    mark_colors = {"s": BLUE, "^": CHARCOAL, "o": VERMILION}
    for r_i, (bid, short_name, inc_key, mk) in enumerate(row_specs):
        rows = by_base[bid]
        assert len(rows) == 6
        # Left row label in ax_bg
        y_center_mm = 44.8 + (14 - (r_i + 0.5)) * (50.4 / 14.0)
        if mk is not None:
            ax_bg.scatter([3.2], [y_center_mm], s=20, marker=mk, facecolor=mark_colors[mk], edgecolor=CHARCOAL, linewidth=0.45, zorder=6)
        ax_bg.text(5.1, y_center_mm, short_name, fontsize=8.0, ha="left", va="center", color=INK)
        ax_bg.text(34.2, y_center_mm, inc_key, fontsize=8.0, fontweight="bold", ha="right", va="center", color=MUTED)

        for c_i, r in enumerate(rows):
            z = r["zone"]
            cz = r["confirmed_zone"]
            dw = int(r["delta_width"])
            if z == "AREA_DEFICIT":
                rect = Rectangle((c_i, r_i), 1.0, 1.0, facecolor=ROSE_TINT, edgecolor=WHITE, linewidth=0.65, hatch="////", zorder=2)
                rect.set_edgecolor(VERMILION)
                ax_m.add_patch(rect)
                # Crisp white inner grid line overlay
                ax_m.add_patch(Rectangle((c_i, r_i), 1.0, 1.0, facecolor="none", edgecolor=WHITE, linewidth=0.75, zorder=3))
            elif z == "GEOMETRIC_NO":
                rect = Rectangle((c_i, r_i), 1.0, 1.0, facecolor=AMBER_TINT, edgecolor=VERMILION, linewidth=0.65, hatch="xxxx", zorder=2)
                ax_m.add_patch(rect)
                ax_m.add_patch(Rectangle((c_i, r_i), 1.0, 1.0, facecolor="none", edgecolor=WHITE, linewidth=0.75, zorder=3))
            elif z == "FEASIBLE":
                ax_m.add_patch(Rectangle((c_i, r_i), 1.0, 1.0, facecolor=TEAL_TINT, edgecolor=WHITE, linewidth=0.75, zorder=2))
                ax_m.scatter([c_i + 0.5], [r_i + 0.5], s=18, marker="o", facecolor=GREEN, edgecolor=CHARCOAL, linewidth=0.4, zorder=4)
            else:  # UNRESOLVED
                ax_m.add_patch(Rectangle((c_i, r_i), 1.0, 1.0, facecolor=WHITE, edgecolor=RULE, linewidth=0.65, zorder=2))
                ax_m.text(c_i + 0.5, r_i + 0.54, "?", fontsize=8.0, fontweight="bold", ha="center", va="center", color=INK, zorder=4)

            # Hollow outer ring ONLY if confirmed_zone differs from fresh zone (zero rows in v4, kept honest)
            if cz != z:
                ax_m.scatter([c_i + 0.5], [r_i + 0.5], s=48, marker="o", facecolor="none", edgecolor=CHARCOAL, linewidth=0.85, zorder=5)

            # Crisp baseline bar at bottom edge of cell where delta_width == 0
            if dw == 0:
                ax_m.plot([c_i + 0.14, c_i + 0.86], [r_i + 0.88, r_i + 0.88], color=CHARCOAL, lw=1.6, solid_capstyle="butt", zorder=6)

    # Bold family dividers between R1/R4 (y=2) and R4/R5 (y=8)
    for y_div in (2.0, 8.0):
        ax_m.axhline(y_div, color=INK, lw=1.15, zorder=7)

    # --- Right Key Column inside Panel (a) [x = 87.6..128.7, y = 44.5..96.5] ---
    ax_bg.text(87.8, 96.4, "Cell regime key", fontsize=8.3, fontweight="bold", ha="left", va="center", color=INK)
    leg_items = [
        ("Area NO (DP cert.)", ROSE_TINT, VERMILION, "////", None, 92.2),
        ("Shape NO (2D unsat.)", AMBER_TINT, VERMILION, "xxxx", None, 87.7),
        ("Replayed YES", TEAL_TINT, GREEN, None, "dot", 83.2),
        ("Area fits, geom. ?", WHITE, INK, None, "q", 78.7),
        ("Baseline ($\\Delta W = 0$)", WHITE, RULE, None, "bar", 74.2),
    ]
    for lab, fc, ec, ht, sym, yy in leg_items:
        sw = Rectangle((87.8, yy - 1.5), 5.0, 3.0, facecolor=fc, edgecolor=ec if ht else RULE, linewidth=0.65, hatch=ht, zorder=3)
        ax_bg.add_patch(sw)
        if sym == "dot":
            ax_bg.scatter([90.3], [yy], s=14, marker="o", facecolor=GREEN, edgecolor=CHARCOAL, linewidth=0.4, zorder=4)
        elif sym == "q":
            ax_bg.text(90.3, yy, "?", fontsize=8.0, fontweight="bold", ha="center", va="center", color=INK, zorder=4)
        elif sym == "bar":
            ax_bg.plot([88.5, 92.1], [yy - 0.9, yy - 0.9], color=CHARCOAL, lw=1.6, zorder=4)
        ax_bg.text(94.1, yy, lab, fontsize=8.0, ha="left", va="center", color=INK)

    # Bottom block: Exact increment key I-IV (generous 5.3 mm vertical spacing!)
    ax_bg.plot([87.6, 128.4], [70.6, 70.6], color=RULE, lw=0.55)
    ax_bg.text(87.8, 68.0, "Width & area key ($k=1\\dots 6$)", fontsize=8.1, fontweight="bold", ha="left", va="center", color=INK)
    inc_lines = [
        ("I", "$\\Delta W$: $-2..+3$", "$\\Delta A$: $-6..+9$ ($H\\!=\\!3$)"),
        ("II", "$\\Delta W$: $-2..+3$", "$\\Delta A$: $-16..+24$ ($H\\!=\\!8$)"),
        ("III", "$\\Delta W$: $-2..+3$", "$\\Delta A$: $-4..+6$ ($H\\!=\\!2$)"),
        ("IV", "$\\Delta W$: $-1..+4$", "$\\Delta A$: $-2..+8$ ($H\\!=\\!2$)"),
    ]
    for idx_i, (code, s1, s2) in enumerate(inc_lines):
        yy = 63.3 - idx_i * 5.4
        ax_bg.text(87.8, yy, code, fontsize=8.0, fontweight="bold", ha="left", va="center", color=VERMILION if code == "IV" else INK)
        ax_bg.text(92.4, yy + 1.15, s1, fontsize=8.0, ha="left", va="center", color=INK)
        ax_bg.text(92.4, yy - 1.35, s2, fontsize=8.0, ha="left", va="center", color=MUTED)

    # Subtle separator between (a) and (b)
    ax_bg.plot([2.0, FIG_W_MM - 2.0], [41.8, 41.8], color=RULE, lw=0.55)

    # --- Panel (b): Matched commitment spectrum q(b) on 3 marked schedules (DW=0 vs +1) ---
    ax_bg.text(2.0, 39.2, "(b)", fontsize=10.0, fontweight="bold", ha="left", va="center")
    ax_bg.text(8.5, 39.2, "Matched commitment curves $q(b)$ on marked schedules ($\\Delta W = 0$ and $+1$ coincide)", fontsize=8.4, fontweight="bold", ha="left", va="center")

    ax_q1 = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 13.0, 9.2, 95.5, 25.5))
    ax_q2 = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 111.5, 9.2, 16.8, 25.5))
    clean_axes(ax_q1, "y")
    ax_q2.spines["top"].set_visible(False)
    ax_q2.spines["right"].set_visible(False)
    ax_q2.spines["left"].set_visible(False)
    ax_q2.grid(True, axis="y", color=GRID, lw=0.55, zorder=0)
    ax_q2.set_axisbelow(True)

    b_cols = [("q_0", "0"), ("q_1", "1"), ("q_2", "2"), ("q_4", "4"), ("q_8", "8"), ("q_16", "16")]
    x_idx = np.arange(len(b_cols))
    sel_scheds = [
        ("shipyard_n60_tight", "R1 shipyard_n60", BLUE, "s"),
        ("e23_fragmented_locked_n12_r0_scale1", "R4 frag_n12_r0", CHARCOAL, "^"),
        ("random_handoff_n60_s0", "R5 handoff_n60_s0", VERMILION, "o"),
    ]
    ymax_b = 0
    for bid, lab, col, mk in sel_scheds:
        r0 = next(r for r in by_base[bid] if int(r["delta_width"]) == 0)
        r1 = next(r for r in by_base[bid] if int(r["delta_width"]) == 1)
        y0 = [float(r0[c]) for c, _ in b_cols]
        y1 = [float(r1[c]) for c, _ in b_cols]
        e0, e1 = float(r0["q_esn"]), float(r1["q_esn"])
        ymax_b = max(ymax_b, max(y0), max(y1), e0, e1)
        ax_q1.plot(x_idx, y0, color=col, ls="-", lw=1.25, marker=mk, ms=4.3, mfc=col, mec=CHARCOAL, mew=0.45, label=lab, zorder=5)
        if y1 != y0:
            ax_q1.plot(x_idx, y1, color=col, ls="--", lw=1.0, marker=mk, ms=4.1, mfc=WHITE, mec=col, mew=0.85, zorder=6)
        ax_q2.scatter([0.0], [e0], s=28, marker=mk, facecolor=WHITE, edgecolor=col, linewidth=1.15, zorder=6)
        if e1 != e0:
            ax_q2.scatter([0.15], [e1], s=22, marker=mk, facecolor=col, edgecolor=CHARCOAL, linewidth=0.5, zorder=6)

    for ax in (ax_q1, ax_q2):
        ax.set_ylim(-1.5, 49.0)
        ax.set_yticks([0, 10, 20, 30, 40])
    ax_q1.set_xlim(-0.3, len(b_cols) - 0.7)
    ax_q1.set_xticks(x_idx)
    ax_q1.set_xticklabels([lab for _, lab in b_cols], fontsize=8.1)
    ax_q1.set_xlabel("Commitment budget $b$  (precedence edges)", fontsize=8.3, labelpad=1.5)
    ax_q1.set_ylabel("Persistent $q$", fontsize=8.3, labelpad=1.5)

    ax_q2.set_xlim(-0.6, 0.6)
    ax_q2.set_xticks([0.0])
    ax_q2.set_xticklabels(["ESN"], fontsize=8.1, fontweight="bold")
    ax_q2.set_yticklabels([])
    ax_q2.tick_params(axis="y", length=0)

    # Diagonal break //
    d_brk = 0.025
    ax_q1.plot((1 - d_brk * 0.45, 1 + d_brk * 0.45), (-d_brk, +d_brk), transform=ax_q1.transAxes, color=INK, lw=0.8, clip_on=False)
    ax_q2.plot((-d_brk * 2.4, +d_brk * 2.4), (-d_brk, +d_brk), transform=ax_q2.transAxes, color=INK, lw=0.8, clip_on=False)

    ax_q1.legend(loc="upper right", frameon=True, facecolor=WHITE, edgecolor="none", framealpha=0.9, ncol=3, handlelength=1.4, columnspacing=0.8, handletextpad=0.35, borderpad=0.18, fontsize=8.0)

    save_figure(fig, FIG_DIR, "fig09_s4_capacity_commitments")


if __name__ == "__main__":
    draw_fig07()
    draw_fig08()
    draw_fig09()

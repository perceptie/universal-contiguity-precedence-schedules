"""Draw Figures 4, 5, and 6 (Combinatorial Suites C0, C1, C2, C3) directly from
verified combinatorial benchmark CSV/JSON outputs.

Exact sn-jnl print width = 130.74 mm, Times New Roman + STIXGeneral, min font >= 8.0 pt:
  - Fig. 4: C0 log-log operator scaling + C2 paired ablation forest (130.74 x 104 mm)
  - Fig. 5: C1 five-family scaling small multiples + weighted exclusion strip (130.74 x 128 mm)
  - Fig. 6: C2 conflict-clique phase grid + C3 3-SAT/unary ratio dichotomy (130.74 x 104 mm)
"""
from __future__ import annotations

import csv
import gzip
import json
import math
import os
from collections import defaultdict
from statistics import median

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.colors import BoundaryNorm, ListedColormap
import matplotlib.ticker as ticker

from style_anor import (
    AMBER, BLUE, BLUE_TINT, CHARCOAL, FIG_W_IN, FIG_W_MM, GRAY, GREEN, GRID,
    INK, LIGHT_GRAY, METHOD_STYLE, MM_TO_IN, MUTED, PURPLE, RULE, VERMILION,
    WHITE, apply_style, clean_axes, save_figure,
)

FIG_DIR = os.path.dirname(os.path.abspath(__file__))
EXP_DIR = os.environ.get(
    "USN_EXP_DIR",
    os.path.abspath(os.path.join(FIG_DIR, "..", "experiments"))
    if os.path.isdir(os.path.join(FIG_DIR, "..", "experiments"))
    else os.path.abspath(os.path.join(FIG_DIR, "..", "combinatorial")),
)


def read_csv(name: str):
    with open(os.path.join(EXP_DIR, name), newline="") as f:
        return list(csv.DictReader(f))


def quantiles(vals):
    arr = np.sort(np.asarray(vals, dtype=float))
    return float(np.median(arr)), float(np.percentile(arr, 25)), float(np.percentile(arr, 75))


def rect_mm(w_mm, h_mm, x, y, w, h):
    return [x / w_mm, y / h_mm, w / w_mm, h / h_mm]


# =============================================================================
# FIG. 4: Window screening, dual-Horn compilation and component ablation
# =============================================================================
def draw_fig04():
    apply_style()
    H_MM = 104.0
    fig = plt.figure(figsize=(FIG_W_IN, H_MM * MM_TO_IN), dpi=300)
    ax_bg = fig.add_axes([0, 0, 1, 1], frameon=False)
    ax_bg.set_xlim(0, FIG_W_MM)
    ax_bg.set_ylim(0, H_MM)
    ax_bg.set_xticks([])
    ax_bg.set_yticks([])

    # --- Load C0 screening & compilation ---
    c0_rows = read_csv("c0_screening_compiler.csv")

    def agg_c0(family, methods):
        # Group per (method, u, case) -> median primary_s over reps, then median over cases
        by_mu = defaultdict(lambda: defaultdict(list))
        counts = defaultdict(lambda: [0, 0])  # [valid, total]
        for r in c0_rows:
            if r["family"] != family or r["method"] not in methods:
                continue
            key = (r["method"], int(r["u"]))
            counts[key][1] += 1
            if r["status"] in ("WINDOW", "COMPILED") and r["primary_s"]:
                counts[key][0] += 1
                by_mu[key][r["case"]].append(float(r["primary_s"]))
        out = defaultdict(list)
        for (m, u), cases in sorted(by_mu.items(), key=lambda kv: (kv[0][0], kv[0][1])):
            per_case = [median(vs) for vs in cases.values()]
            med, q1, q3 = quantiles(per_case)
            out[m].append((u, med, q1, q3))
        return out, counts

    sp_data, sp_cnt = agg_c0("shared_pressure", ["R_noSCC_single", "R_SCC_single", "R_full"])
    ov_data, ov_cnt = agg_c0("overlap_cycle", ["Full-Compile", "Compile_fast"])

    c0_ok = sum(1 for r in c0_rows if r["matched"] == "True")
    c0_tot = len(c0_rows)
    assert c0_ok == c0_tot and c0_tot > 0, f"C0 match failure: {c0_ok}/{c0_tot}"
    pct_str = f"{100 * c0_ok // c0_tot}%"

    # Panel headings for top row (a)
    ax_bg.text(2.0, H_MM - 2.6, "(a)", fontsize=10.0, fontweight="bold", ha="left", va="center")
    ax_bg.text(8.5, H_MM - 2.6, f"Fresh C0 operator scaling on unified binary ({pct_str} mask/digest parity)", fontsize=8.6, fontweight="bold", ha="left", va="center")

    # Top two panels: y = 65.4..93.6 (h = 28.2 mm) leaving crisp breathing room below (a) heading
    ax_l = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 12.5, 65.2, 54.0, 28.0))
    ax_r = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 74.0, 65.2, 54.5, 28.0))

    clean_axes(ax_l, "y")
    clean_axes(ax_r, "y")

    # Shared log y-range across both C0 operator panels
    y_lo, y_hi = 3e-4, 3.2
    for ax in (ax_l, ax_r):
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_ylim(y_lo, y_hi)

    # Left: Shared pressure (u = 50..1600)
    l_styles = [
        ("R_noSCC_single", "No-SCC single", VERMILION, "--", "s", WHITE),
        ("R_SCC_single", "SCC single", BLUE, "-.", "^", BLUE),
        ("R_full", "Full batched", CHARCOAL, "-", "o", CHARCOAL),
    ]
    for m, lab, col, ls, mk, mfc in l_styles:
        pts = sp_data[m]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        ax_l.plot(xs, ys, color=col, ls=ls, lw=1.15, marker=mk, ms=4.0, mfc=mfc, mec=col if mfc == WHITE else CHARCOAL, mew=0.65, label=lab, zorder=5)

    ax_l.set_title("Shared pressure (window screening)", fontsize=8.6, fontweight="bold", pad=3.5)
    ax_l.set_xlabel("Unstarted owners $u$", fontsize=8.4, labelpad=1.5)
    ax_l.set_ylabel("Operator time (s)", fontsize=8.4, labelpad=2.0)
    ax_l.set_xlim(40, 2100)
    ax_l.set_xticks([50, 200, 800, 1600])
    ax_l.get_xaxis().set_major_formatter(ticker.ScalarFormatter())
    ax_l.xaxis.set_minor_locator(ticker.NullLocator())
    ax_l.legend(loc="upper left", frameon=True, facecolor=WHITE, edgecolor="none", framealpha=0.88, handlelength=1.9, borderpad=0.25, labelspacing=0.22, fontsize=8.0)

    # Right: Overlapping cycles (Full compile u=30,60,100; Pruned compile u=30..800)
    r_styles = [
        ("Full-Compile", "Full compile ($u \\leq 100$)", VERMILION, "--", "D", WHITE),
        ("Compile_fast", "Pruned compile ($u \\leq 800$)", CHARCOAL, "-", "o", CHARCOAL),
    ]
    for m, lab, col, ls, mk, mfc in r_styles:
        pts = ov_data[m]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        ax_r.plot(xs, ys, color=col, ls=ls, lw=1.15, marker=mk, ms=4.1, mfc=mfc, mec=col if mfc == WHITE else CHARCOAL, mew=0.65, label=lab, zorder=5)

    ax_r.axvline(100, color=RULE, ls=":", lw=0.75, zorder=2)
    ax_r.text(114, 1.35, "pruned-only\nextension", fontsize=7.9, style="italic", color=MUTED, ha="left", va="top")
    ax_r.set_title("Overlapping cycles (dual-Horn compilation)", fontsize=8.6, fontweight="bold", pad=3.5)
    ax_r.set_xlabel("Unstarted owners $u$", fontsize=8.4, labelpad=1.5)
    ax_r.set_xlim(24, 1050)
    ax_r.set_xticks([30, 100, 200, 400, 800])
    ax_r.get_xaxis().set_major_formatter(ticker.ScalarFormatter())
    ax_r.xaxis.set_minor_locator(ticker.NullLocator())
    ax_r.set_yticklabels([])
    ax_r.legend(loc="lower right", frameon=True, facecolor=WHITE, edgecolor="none", framealpha=0.92, handlelength=1.8, borderpad=0.22, labelspacing=0.20, fontsize=7.9)

    # Subtle separator between (a) and (b)
    ax_bg.plot([2.0, FIG_W_MM - 2.0], [56.2, 56.2], color=RULE, lw=0.55)

    # --- Panel (b): C2 Eight-option paired ablation forest plot ---
    ax_bg.text(2.0, 53.5, "(b)", fontsize=10.0, fontweight="bold", ha="left", va="center")
    ax_bg.text(8.5, 53.5, "C2 single-component ablation: paired variant / default time ratio", fontsize=8.6, fontweight="bold", ha="left", va="center")

    ab_rows = read_csv("c2_ablation.csv")
    fstats = json.loads(open(os.path.join(EXP_DIR, "formal_anor_stats.json")).read())

    # Aggregate capped time per (family, case, method) -> median across 3 repeats
    per_case_t = defaultdict(list)
    for r in ab_rows:
        t_cap = float(r["wall_s"]) if r["status"] == "OPTIMAL" else float(r["cap"])
        per_case_t[(r["family"], r["case"], r["method"])].append(t_cap)
    case_med = {k: median(v) for k, v in per_case_t.items()}

    # Extract exact Holm-adjusted significance for connected_incidence directly from formal_anor_stats.json (no fallback!)
    holm_sig = set()
    ab_stats = fstats.get("ablation", [])
    assert isinstance(ab_stats, list) and len(ab_stats) > 0, "Missing ablation list in formal_anor_stats.json"
    ci_matched = 0
    for item in ab_stats:
        if item.get("family") == "connected_incidence":
            ci_matched += 1
            opt_k = item["alternative"]
            hp = float(item["holm_p"])
            if hp < 0.05:
                holm_sig.add(opt_k)
    assert ci_matched == 8, f"Expected 8 connected_incidence ablation rows, found {ci_matched}"

    # Compute exact paired ratios per option
    options_all = [
        "-lazy_cache", "-pure_kernel", "-deg2_fold", "+unconfined_2nb",
        "-gated_nt", "-odd_cycle_bound", "-dep_dom_twin", "-bidir_branch",
    ]
    ci_cases = sorted({r["case"] for r in ab_rows if r["family"] == "connected_incidence"})
    ds_cases = sorted({r["case"] for r in ab_rows if r["family"] == "dense_scc"})

    ci_stats = {}
    ds_stats = {}
    for opt in options_all:
        ci_rats = [case_med[("connected_incidence", c, opt)] / case_med[("connected_incidence", c, "USN-Opt")] for c in ci_cases]
        ds_rats = [case_med[("dense_scc", c, opt)] / case_med[("dense_scc", c, "USN-Opt")] for c in ds_cases]
        ci_stats[opt] = quantiles(ci_rats)
        ds_stats[opt] = quantiles(ds_rats)

    # Sort descending by Connected incidence median ratio
    options_ord = sorted(options_all, key=lambda o: ci_stats[o][0], reverse=True)

    # Forest plot axes: x = 36.0..128.2 (w = 92.2 mm), y = 9.8..46.0 (h = 36.2 mm) leaving clean 4.5 mm for legend below (b)
    ax_f = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 36.0, 9.8, 92.2, 36.2))
    clean_axes(ax_f, grid_axis="x")
    ax_f.set_xscale("log")
    ax_f.axvline(1.0, color=INK, ls="--", lw=0.8, zorder=2)

    y_pos = np.arange(len(options_ord))[::-1]
    for idx, opt in enumerate(options_ord):
        y = y_pos[idx]
        med_c, q1_c, q3_c = ci_stats[opt]
        med_d, q1_d, q3_d = ds_stats[opt]
        # Subtle alternating horizontal guide tint
        if idx % 2 == 1:
            ax_f.axhspan(y - 0.45, y + 0.45, color="#F7F9FB", zorder=0)
        # Connected incidence (n=15): solid charcoal filled circle + IQR whisker at y + 0.13
        col_c = CHARCOAL if opt in holm_sig else BLUE
        ax_f.plot([q1_c, q3_c], [y + 0.13, y + 0.13], color=col_c, lw=1.25, solid_capstyle="round", zorder=4)
        ax_f.scatter([med_c], [y + 0.13], s=26, marker="o", facecolor=col_c, edgecolor=WHITE, linewidth=0.45, zorder=5)
        # Dense SCCs (n=5 descriptive): hollow slate circle at y - 0.17
        ax_f.scatter([med_d], [y - 0.17], s=22, marker="o", facecolor=WHITE, edgecolor="#5C646C", linewidth=0.95, zorder=5)

    labels = [f"{opt}*" if opt in holm_sig else opt for opt in options_ord]
    ax_f.set_yticks(y_pos)
    ax_f.set_yticklabels(labels, fontsize=8.3)
    ax_f.set_ylim(-0.65, len(options_ord) - 0.35)
    ax_f.set_xlim(0.72, 24.0)
    ax_f.set_xticks([0.8, 1.0, 1.5, 2.0, 4.0, 10.0, 20.0])
    ax_f.set_xticklabels(["0.8", "1", "1.5", "2", "4", "10", "20"], fontsize=8.2)
    ax_f.xaxis.set_minor_locator(ticker.NullLocator())
    ax_f.set_xlabel("Paired capped time ratio  (variant / default;  $>1$ slower)", fontsize=8.4, labelpad=2.0)

    # Compact legend cleanly above forest axes (y = 50.0..53.2 mm)
    leg_handles = [
        Line2D([0], [0], color=CHARCOAL, lw=1.25, marker="o", ms=4.8, mfc=CHARCOAL, mec=WHITE, label="Connected inc. ($n=15$, med. [IQR]; *Holm $p<0.05$)"),
        Line2D([0], [0], color="none", marker="o", ms=4.6, mfc=WHITE, mec="#5C646C", mew=0.95, label="Dense SCCs ($n=5$, med.)"),
    ]
    ax_f.legend(handles=leg_handles, loc="lower center", bbox_to_anchor=(0.45, 1.02), ncol=2, frameon=False, handlelength=1.4, columnspacing=0.9, handletextpad=0.35, fontsize=8.0)

    save_figure(fig, FIG_DIR, "fig04_c0_c2_screening_ablation")


# =============================================================================
# FIG. 5: Time to optimality across 5 families + weighted exclusion quality
# =============================================================================
def draw_fig05():
    apply_style()
    H_MM = 128.0
    fig = plt.figure(figsize=(FIG_W_IN, H_MM * MM_TO_IN), dpi=300)
    ax_bg = fig.add_axes([0, 0, 1, 1], frameon=False)
    ax_bg.set_xlim(0, FIG_W_MM)
    ax_bg.set_ylim(0, H_MM)
    ax_bg.set_xticks([])
    ax_bg.set_yticks([])

    c1_rows = read_csv("c1_benchmark.csv")
    methods = ["USN-Opt", "USN-Opt-v2", "HiGHS-MILP", "CP-SAT-Conflict", "CP-SAT-LazyCut", "Z3-Rank"]
    families = [
        ("sparse_pairs", "(a) Sparse pairs"),
        ("dense_scc", "(b) Dense SCCs"),
        ("coupled_chain", "(c) Coupled chain"),
        ("overlap_cycle", "(d) Overlapping cycles"),
        ("connected_incidence", "(e) Connected incidence"),
    ]
    us = [100, 300, 600, 1000, 1500, 2000]

    # Per (family, u, method, case) -> median capped proof time over 3 reps -> median over 5 cases
    per_case = defaultdict(list)
    for r in c1_rows:
        m = r["method"]
        if m not in methods:
            continue
        t_cap = float(r["wall_s"]) if r["status"] == "OPTIMAL" else float(r["cap"])
        per_case[(r["family"], int(r["u"]), m, r["case"])].append(t_cap)

    agg = {}
    for fam, _ in families:
        for u in us:
            for m in methods:
                vals = [median(vs) for (f0, u0, m0, _), vs in per_case.items() if f0 == fam and u0 == u and m0 == m]
                if vals:
                    agg[(fam, u, m)] = median(vals)

    # 2x3 panel layout:
    # Cols: x0 = 12.2, x1 = 74.2, w = 54.0 mm
    # Rows (from top): y_r0 = 91.5 (h=30.0), y_r1 = 55.0 (h=30.0), y_r2 = 18.5 (h=30.0)
    # Bottom shared legend strip: y = 1.5..11.2 mm
    col_xs = [12.5, 74.2]
    row_ys = [94.8, 60.4, 20.6]
    pw, ph = 54.2, 27.6

    for idx, (fam, title) in enumerate(families):
        r_idx = idx // 2
        c_idx = idx % 2
        ax = fig.add_axes(rect_mm(FIG_W_MM, H_MM, col_xs[c_idx], row_ys[r_idx], pw, ph))
        clean_axes(ax, "y")
        ax.set_yscale("log")
        ax.set_ylim(0.006, 30.0)
        ax.axhline(20.0, color=MUTED, ls="--", lw=0.75, zorder=2)
        ax.text(2030, 21.8, "20 s cap", fontsize=8.0, color=MUTED, ha="right", va="bottom", style="italic")

        for m in methods:
            st = METHOD_STYLE[m]
            xs = [u for u in us if (fam, u, m) in agg]
            ys = [agg[(fam, u, m)] for u in xs]
            ax.plot(
                xs, ys, color=st["color"], ls=st["ls"], lw=st["lw"],
                marker=st["marker"], ms=st["ms"] - 0.3, mfc=st["mfc"], mec=st["mec"], mew=st["mew"],
                zorder=st["z"],
            )

        ax.set_title(title, fontsize=8.7, fontweight="bold", loc="left", pad=3.2)
        ax.set_xlim(20, 2100)
        ax.set_xticks([100, 600, 1000, 1500, 2000])
        if r_idx == 2 or idx == 3:
            ax.set_xticklabels(["0.1", "0.6", "1.0", "1.5", "2.0"], fontsize=8.1)
            ax.set_xlabel("Unstarted owners $u$ ($\\times 10^3$)", fontsize=8.2, labelpad=1.2)
        else:
            ax.set_xticklabels([])

        ax.set_yticks([0.01, 0.1, 1.0, 10.0])
        if c_idx == 0:
            ax.set_yticklabels(["0.01", "0.1", "1", "10"], fontsize=8.1)
            ax.set_ylabel("Capped time (s)", fontsize=8.4, labelpad=1.5)
        else:
            ax.set_yticklabels([])
        ax.yaxis.set_minor_locator(ticker.NullLocator())

    # --- Panel (f): Weighted exclusion quality (horizontal ratios, 40 inputs) ---
    w_rows = read_csv("c1_weighted.csv")
    # Compute total weight per input from inputs/{case}.json.gz AND verify exact opt from USN-Opt & HiGHS-MILP
    by_case_m = defaultdict(list)
    h_by_case = defaultdict(list)
    for r in w_rows:
        by_case_m[(r["case"], r["method"])].append(r)
        if r["method"] == "LP-Cycle" and r["stats"]:
            try:
                st = json.loads(r["stats"])
                if "h" in st:
                    h_by_case[r["case"]].append(float(st["h"]))
            except Exception:
                pass

    cases_w = sorted({r["case"] for r in w_rows})
    mf_ratios, lp_ratios, lp_hs = [], [], []
    zero_opt = 0
    for case in cases_w:
        # Read total weight from input json.gz
        inp_p = os.path.join(EXP_DIR, "inputs", f"{case}.json.gz")
        with gzip.open(inp_p, "rt") as gf:
            inp = json.load(gf)
        tot_w = sum(inp["weights"])
        # Certified optimum retention from USN-Opt (verify HiGHS agrees)
        opt_u = int(by_case_m[(case, "USN-Opt")][0]["objective"])
        opt_h = int(by_case_m[(case, "HiGHS-MILP")][0]["objective"])
        assert opt_u == opt_h, f"Exact mismatch on {case}: {opt_u} vs {opt_h}"
        opt_excl = tot_w - opt_u
        if opt_excl == 0:
            zero_opt += 1
            continue
        mf_excls = [float(r["exclusion"]) if r["exclusion"] else (tot_w - int(r["objective"])) for r in by_case_m[(case, "MaxFlow-2Approx")]]
        lp_excls = [float(r["exclusion"]) if r["exclusion"] else (tot_w - int(r["objective"])) for r in by_case_m[(case, "LP-Cycle")]]
        mf_ratios.append(median(mf_excls) / opt_excl)
        lp_ratios.append(median(lp_excls) / opt_excl)
        if h_by_case[case]:
            lp_hs.append(median(h_by_case[case]))

    ax_w = fig.add_axes(rect_mm(FIG_W_MM, H_MM, col_xs[1] + 9.0, row_ys[2], pw - 9.0, ph))
    clean_axes(ax_w, "x")
    ax_w.set_title(f"(f) Weighted exclusion ($n={len(mf_ratios)}$)", fontsize=8.7, fontweight="bold", loc="left", pad=3.2)

    # Vertical reference lines: 1.0 spans both rows; MaxFlow bound 2.0 spans ONLY MaxFlow row (y in [0.55, 1.45])
    ax_w.axvline(1.0, color=INK, ls="--", lw=0.75, zorder=2)
    ax_w.plot([2.0, 2.0], [0.58, 1.42], color=BLUE, ls=":", lw=1.1, zorder=2)
    ax_w.text(1.97, 1.38, "bound 2", fontsize=8.0, color=BLUE, ha="right", va="top", style="italic")

    rng = np.random.default_rng(2026)
    for y_row, vals, col, mk, mfc, lab in [
        (1.0, mf_ratios, BLUE, "D", WHITE, "MaxFlow\n2-Approx"),
        (0.0, lp_ratios, PURPLE, "x", PURPLE, "LP-Cycle"),
    ]:
        jitter = rng.uniform(-0.14, 0.14, size=len(vals))
        if mk == "x":
            ax_w.scatter(vals, y_row + jitter, s=16, marker=mk, color=col, linewidth=0.85, alpha=0.84, zorder=4)
        else:
            ax_w.scatter(vals, y_row + jitter, s=15, marker=mk, facecolor=mfc, edgecolor=col, linewidth=0.75, alpha=0.84, zorder=4)
        med, q1, q3 = quantiles(vals)
        ax_w.plot([q1, q3], [y_row, y_row], color=CHARCOAL, lw=1.6, zorder=6)
        ax_w.plot([med, med], [y_row - 0.22, y_row + 0.22], color=CHARCOAL, lw=1.8, zorder=7)

    # Annotate exact LP bound h note cleanly
    if lp_hs:
        h_lo, h_hi = int(min(lp_hs)), int(max(lp_hs))
        h_txt = f"bound $h={h_lo}$" if h_lo == h_hi else f"bound $h\\in[{h_lo},{h_hi}]$"
        ax_w.text(2.04, 0.0, h_txt, fontsize=8.0, color=PURPLE, ha="right", va="center", style="italic")

    ax_w.set_yticks([0.0, 1.0])
    ax_w.set_yticklabels(["LP-Cycle", "MaxFlow"], fontsize=8.2)
    ax_w.set_ylim(-0.55, 1.55)
    ax_w.set_xlim(0.95, 2.08)
    ax_w.set_xticks([1.0, 1.25, 1.5, 1.75, 2.0])
    ax_w.set_xticklabels(["1.0", "1.25", "1.5", "1.75", "2.0"], fontsize=8.1)
    ax_w.set_xlabel("Exclusion ratio  (approx. / opt.)", fontsize=8.3, labelpad=1.5)

    # Shared 3x2 bottom legend for Panels (a)-(e)
    handles = []
    for m in methods:
        st = METHOD_STYLE[m]
        handles.append(Line2D(
            [0], [0], color=st["color"], ls=st["ls"], lw=st["lw"],
            marker=st["marker"], ms=st["ms"], mfc=st["mfc"], mec=st["mec"], mew=st["mew"],
            label=m,
        ))
    fig.legend(
        handles=handles, loc="lower center", bbox_to_anchor=(0.51, 0.008),
        ncol=3, frameon=True, facecolor="#F8FAFC", edgecolor=RULE,
        handlelength=2.1, columnspacing=1.2, handletextpad=0.5, borderpad=0.4, fontsize=8.2,
    )

    save_figure(fig, FIG_DIR, "fig05_c1_scaling_weighted")


# =============================================================================
# FIG. 6: Conflict-clique grid (a) + C3 3-SAT vs unary dichotomy ratios (b)
# =============================================================================
def draw_fig06():
    apply_style()
    H_MM = 104.0
    fig = plt.figure(figsize=(FIG_W_IN, H_MM * MM_TO_IN), dpi=300)
    ax_bg = fig.add_axes([0, 0, 1, 1], frameon=False)
    ax_bg.set_xlim(0, FIG_W_MM)
    ax_bg.set_ylim(0, H_MM)
    ax_bg.set_xticks([])
    ax_bg.set_yticks([])

    # --- Panel (a): Three matched 4x6 proof-count heatmaps (USN-Opt, HiGHS-MILP, Legacy-Core) ---
    ax_bg.text(2.0, H_MM - 2.6, "(a)", fontsize=10.0, fontweight="bold", ha="left", va="center")
    ax_bg.text(8.5, H_MM - 2.6, "Conflict-clique grid ($h \\times c$): exact proofs within 15 s (out of 6 runs / cell)", fontsize=8.6, fontweight="bold", ha="left", va="center")

    ph_rows = read_csv("c2_phase_grid.csv")
    hs = [2, 4, 6, 8]
    cs = [1, 2, 3, 4, 6, 8]

    def build_grid(method):
        mat = np.zeros((len(hs), len(cs)), dtype=int)
        times = []
        for r in ph_rows:
            if r["method"] != method:
                continue
            hi = hs.index(int(r["h"]))
            ci = cs.index(int(r["c"]))
            if r["status"] == "OPTIMAL":
                mat[hi, ci] += 1
            times.append(float(r["wall_s"]) if r["status"] == "OPTIMAL" else float(r["cap"]))
        return mat, median(times)

    # Neutral monochrome steel-blue 7-level discrete palette (0..6) with crystal-clear grayscale ramp
    cmap_colors = ["#F4F6F8", "#D9E4EE", "#B5CDE0", "#89B0CE", "#5B8FB8", "#2F6C9C", "#184973"]
    cmap = ListedColormap(cmap_colors)
    norm = BoundaryNorm(np.arange(-0.5, 7.5, 1.0), cmap.N)

    # Three equal matrices across x = 10.5..116.5 (each w = 33.2 mm, gaps = 3.2 mm), colorbar at x = 119.0
    m_specs = [
        ("USN-Opt", 10.5, True),
        ("HiGHS-MILP", 47.0, False),
        ("Legacy-Core", 83.5, False),
    ]
    mat_h = 26.6
    mat_y = 63.4

    im_ref = None
    for m_name, x0, show_y in m_specs:
        mat, med_s = build_grid(m_name)
        ax = fig.add_axes(rect_mm(FIG_W_MM, H_MM, x0, mat_y, 33.2, mat_h))
        im_ref = ax.imshow(mat, cmap=cmap, norm=norm, aspect="auto", origin="upper")
        # White hairline cell dividers
        ax.set_xticks(np.arange(-0.5, len(cs), 1), minor=True)
        ax.set_yticks(np.arange(-0.5, len(hs), 1), minor=True)
        ax.grid(which="minor", color=WHITE, linestyle="-", linewidth=0.9)
        ax.tick_params(which="minor", bottom=False, left=False)
        for sp in ax.spines.values():
            sp.set_edgecolor(INK)
            sp.set_linewidth(0.65)

        for i in range(len(hs)):
            for j in range(len(cs)):
                v = mat[i, j]
                txt_col = WHITE if v >= 4 else INK
                ax.text(j, i, str(v), ha="center", va="center", fontsize=8.2, fontweight="bold" if v in (0, 6) else "normal", color=txt_col)

        tot_p = int(mat.sum())
        med_str = f"{med_s*1000:.0f} ms" if med_s < 1.0 else f"{med_s:.1f} s"
        ax.set_title(f"{m_name}\n({tot_p}/144, med. {med_str})", fontsize=8.2, fontweight="bold", pad=3.0)
        ax.set_xticks(range(len(cs)))
        ax.set_xticklabels([str(c) for c in cs], fontsize=8.0)
        ax.set_xlabel("Cliques $c$", fontsize=8.2, labelpad=1.5)
        ax.set_yticks(range(len(hs)))
        if show_y:
            ax.set_yticklabels([str(h) for h in hs], fontsize=8.0)
            ax.set_ylabel("Clique size $h$", fontsize=8.3, labelpad=1.5)
        else:
            ax.set_yticklabels([])

    # Shared discrete colorbar (0..6) on right
    cax = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 119.5, mat_y, 3.2, mat_h))
    cb = fig.colorbar(im_ref, cax=cax, ticks=range(7))
    cb.ax.tick_params(labelsize=8.0, length=2.2, pad=2.0)
    cb.outline.set_edgecolor(INK)
    cb.outline.set_linewidth(0.6)
    cb.set_label("Proofs / 6", fontsize=8.1, labelpad=2.5)

    # Subtle divider between (a) and (b)
    ax_bg.plot([2.0, FIG_W_MM - 2.0], [55.2, 55.2], color=RULE, lw=0.55)

    # --- Panel (b): C3 paired non-unary / unary capped wall-clock ratio (compiled, max) ---
    ax_bg.text(2.0, 52.3, "(b)", fontsize=10.0, fontweight="bold", ha="left", va="center")
    ax_bg.text(8.5, 52.3, "C3 event-level 3-SAT vs. matched unary control (compiled, max; 20 pairs / $v$)", fontsize=8.5, fontweight="bold", ha="left", va="center")

    c3_rows = read_csv("c3_dichotomy.csv")
    c3_methods = ["USN-Opt", "HiGHS-MILP", "CP-SAT-Conflict", "Z3-Rank"]
    vs_list = [10, 15, 20, 25, 30]

    # Pair exact plain vs unary on key (method, v, ratio, seed, realization) for track=compiled, task=max
    plain_t = {}
    unary_t = {}
    for r in c3_rows:
        if r["suite"] != "c3" or r["track"] != "compiled" or r["task"] != "max":
            continue
        if r["method"] not in c3_methods:
            continue
        t_cap = float(r["wall_s"]) if r["status"] == "OPTIMAL" else float(r["cap"])
        key = (r["method"], int(r["v"]), r["ratio"], r["seed"], r["realization"])
        if r["kind"] == "plain":
            plain_t[key] = t_cap
        elif r["kind"] == "unary":
            unary_t[key] = t_cap

    ax_b = fig.add_axes(rect_mm(FIG_W_MM, H_MM, 14.0, 9.8, 113.5, 34.5))
    clean_axes(ax_b, "y")
    ax_b.set_yscale("log")
    ax_b.axhline(1.0, color=INK, ls="--", lw=0.75, zorder=2)

    for m in c3_methods:
        st = METHOD_STYLE[m]
        meds, q1s, q3s = [], [], []
        for v in vs_list:
            rats = [plain_t[k] / unary_t[k] for k in plain_t if k[0] == m and k[1] == v and k in unary_t]
            med, q1, q3 = quantiles(rats)
            meds.append(med)
            q1s.append(q1)
            q3s.append(q3)
        ax_b.plot(
            vs_list, meds, color=st["color"], ls=st["ls"], lw=st["lw"] + 0.05,
            marker=st["marker"], ms=st["ms"] + 0.2, mfc=st["mfc"], mec=st["mec"], mew=st["mew"],
            label=m, zorder=st["z"],
        )
        # Subtle IQR ribbon ONLY for USN-Opt and HiGHS-MILP? Keep ultra-clean without messy overlapping ribbons!

    ax_b.set_xlim(9.0, 31.2)
    ax_b.set_xticks(vs_list)
    ax_b.set_xticklabels([str(v) for v in vs_list], fontsize=8.3)
    ax_b.set_xlabel("3-SAT formula variables $v$", fontsize=8.4, labelpad=1.8)
    ax_b.set_ylabel("Median ratio\n(non-unary / unary)", fontsize=8.3, labelpad=2.0)
    ax_b.set_ylim(0.75, 24.0)
    ax_b.set_yticks([1.0, 2.0, 5.0, 10.0, 20.0])
    ax_b.set_yticklabels(["1", "2", "5", "10", "20"], fontsize=8.2)
    ax_b.yaxis.set_minor_locator(ticker.NullLocator())
    ax_b.text(30.6, 0.85, "parity (1.0)", fontsize=8.0, style="italic", color=MUTED, ha="right", va="center")

    ax_b.legend(
        loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=4,
        frameon=False, handlelength=2.0, columnspacing=1.1, handletextpad=0.45, fontsize=8.1,
    )

    save_figure(fig, FIG_DIR, "fig06_c2_c3_clique_dichotomy")


if __name__ == "__main__":
    draw_fig04()
    draw_fig05()
    draw_fig06()

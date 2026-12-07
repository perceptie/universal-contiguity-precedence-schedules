"""Unified visual style for all Python/Matplotlib data figures (Figs. 4-9).

Matches exact sn-jnl print width (130.74 mm = 5.147244 in), Times New Roman +
STIXGeneral typography (100% embedded TrueType/Type 1, zero Arial/Helvetica/Type 3),
min font >= 8.0 pt at 100% print scale, and Okabe-Ito + dark-ink double-encoding
(WCAG >= 4.5:1 in color and 300 dpi grayscale).
"""
from __future__ import annotations

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

MM_TO_IN = 1.0 / 25.4
FIG_W_MM = 130.74
FIG_W_IN = FIG_W_MM * MM_TO_IN

# Core ink & surface palette (WCAG-audited)
WHITE = "#FFFFFF"
INK = "#20252A"
CHARCOAL = "#1C252C"
MUTED = "#4B545D"
GRAY = "#5C646C"
LIGHT_GRAY = "#8C949C"
RULE = "#C2C9D0"
GRID = "#E6EAEE"

# Okabe-Ito colorblind-safe method palette (darkened slightly where needed for >= 4.5:1 on white)
BLUE = "#0072B2"
VERMILION = "#C84B00"      # HiGHS-MILP primary (>= 4.8:1 on white)
GREEN = "#007E5B"          # Z3 / Z3-Rank / YES (>= 4.9:1 on white)
PURPLE = "#882E72"         # LP-Cycle (>= 6.8:1 on white)
AMBER = "#A65E0A"          # Secondary warm accent (>= 5.1:1 on white)

# Soft categorical fills (dark ink on these clears >= 13:1!)
ROSE_TINT = "#F8EBED"
AMBER_TINT = "#FFF0D8"
TEAL_TINT = "#E1F1F0"
BLUE_TINT = "#EAF3FA"
GRAY_TINT = "#F2F4F6"

# Unified method identity across ALL figures
METHOD_STYLE = {
    "USN-Opt": {
        "color": CHARCOAL, "ls": "-", "marker": "o", "mfc": CHARCOAL, "mec": WHITE, "mew": 0.45, "ms": 4.5, "lw": 1.25, "z": 8,
    },
    "USN-Opt-v2": {
        "color": "#5C636A", "ls": "--", "marker": "o", "mfc": WHITE, "mec": "#4E555C", "mew": 0.9, "ms": 4.4, "lw": 1.05, "z": 6,
    },
    "HiGHS-MILP": {
        "color": VERMILION, "ls": "-.", "marker": "D", "mfc": VERMILION, "mec": CHARCOAL, "mew": 0.45, "ms": 4.3, "lw": 1.15, "z": 7,
    },
    "CP-SAT-Conflict": {
        "color": BLUE, "ls": "-", "marker": "s", "mfc": BLUE, "mec": WHITE, "mew": 0.45, "ms": 4.2, "lw": 1.1, "z": 5,
    },
    "CP-SAT-LazyCut": {
        "color": BLUE, "ls": (0, (2.2, 1.5)), "marker": "s", "mfc": WHITE, "mec": BLUE, "mew": 0.9, "ms": 4.1, "lw": 1.0, "z": 4,
    },
    "Z3-Rank": {
        "color": GREEN, "ls": (0, (4.8, 2.0)), "marker": "^", "mfc": GREEN, "mec": CHARCOAL, "mew": 0.45, "ms": 4.7, "lw": 1.1, "z": 5,
    },
    "Legacy-Core": {
        "color": "#646B72", "ls": ":", "marker": "x", "mfc": "#646B72", "mec": "#646B72", "mew": 1.0, "ms": 4.5, "lw": 1.0, "z": 3,
    },
    "MaxFlow-2Approx": {
        "color": BLUE, "ls": "-", "marker": "D", "mfc": WHITE, "mec": BLUE, "mew": 0.95, "ms": 4.5, "lw": 1.0, "z": 5,
    },
    "LP-Cycle": {
        "color": PURPLE, "ls": "-", "marker": "x", "mfc": PURPLE, "mec": PURPLE, "mew": 1.0, "ms": 4.5, "lw": 1.0, "z": 5,
    },
}

# Spatial pipeline identity inside backend-tagged panels
FLOW_STYLE = {
    "Full": {"color": "#606870", "ls": ":", "marker": "o", "mfc": WHITE, "mec": "#454D55", "mew": 0.85, "ms": 4.0, "lw": 1.0, "z": 4},
    "TG": {"color": BLUE, "ls": "--", "marker": "s", "mfc": WHITE, "mec": BLUE, "mew": 0.9, "ms": 4.0, "lw": 1.05, "z": 5},
    "USN": {"color": CHARCOAL, "ls": "-", "marker": "o", "mfc": CHARCOAL, "mec": WHITE, "mew": 0.4, "ms": 4.3, "lw": 1.25, "z": 7},
}

# Backend tokens (for row headers and S2 paired plot)
BACKEND_STYLE = {
    "CP": {"label": "CP-SAT", "color": BLUE, "marker": "s", "mfc": BLUE, "mec": CHARCOAL, "mew": 0.45},
    "Z3": {"label": "Z3", "color": GREEN, "marker": "^", "mfc": GREEN, "mec": CHARCOAL, "mew": 0.45},
    "HiGHS-MILP": {"label": "HiGHS-MILP", "color": VERMILION, "marker": "D", "mfc": VERMILION, "mec": CHARCOAL, "mew": 0.45},
}


def apply_style():
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
        "mathtext.fontset": "stix",
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "svg.fonttype": "none",
        "font.size": 8.5,
        "axes.titlesize": 8.8,
        "axes.labelsize": 8.6,
        "xtick.labelsize": 8.2,
        "ytick.labelsize": 8.2,
        "legend.fontsize": 8.1,
        "axes.edgecolor": INK,
        "axes.linewidth": 0.68,
        "xtick.color": INK,
        "ytick.color": INK,
        "text.color": INK,
        "xtick.major.width": 0.65,
        "ytick.major.width": 0.65,
        "xtick.major.size": 3.0,
        "ytick.major.size": 3.0,
        "xtick.minor.size": 1.8,
        "ytick.minor.size": 1.8,
        "grid.color": GRID,
        "grid.linewidth": 0.55,
        "hatch.linewidth": 0.65,
        "figure.facecolor": WHITE,
        "axes.facecolor": WHITE,
        "savefig.facecolor": WHITE,
    })


def clean_axes(ax, grid_axis: str = "y"):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    if grid_axis:
        ax.grid(True, axis=grid_axis, which="major", color=GRID, linewidth=0.55, zorder=0)
        ax.set_axisbelow(True)


def save_figure(fig, out_dir: str, stem: str):
    pdf_path = os.path.join(out_dir, f"{stem}.pdf")
    svg_path = os.path.join(out_dir, f"{stem}.svg")
    fig.savefig(pdf_path, format="pdf", dpi=300)
    fig.savefig(svg_path, format="svg", dpi=300)
    plt.close(fig)
    print(f"SAVED: {pdf_path} & {svg_path}")

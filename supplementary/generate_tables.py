"""Generate Tables 2--6, Tables S1--S23 and anor_numbers.json.

Set USN_EXP_DIR, USN_SPATIAL_DIR and USN_TAB_DIR to override the data and
output directories. Relative overrides are resolved from the working directory.
By default the input directories are siblings of supplementary/.
"""
from __future__ import annotations

import csv
import glob
import gzip
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from statistics import median

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if not __debug__:
    raise RuntimeError("Run without -O to retain validation checks.")


def data_dir(variable, name):
    path = os.path.abspath(os.environ.get(variable, os.path.join(ROOT, name)))
    if not os.path.isdir(path):
        raise FileNotFoundError(f"Set {variable} to the directory containing {name} records")
    return path


EXP_DIR = data_dir("USN_EXP_DIR", "combinatorial")
SP_DIR = data_dir("USN_SPATIAL_DIR", "spatial")
TAB_DIR = os.path.abspath(os.environ.get("USN_TAB_DIR", os.path.join(HERE, "tables")))


def read_csv(path: str):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def read_json(path: str):
    with open(path) as f:
        return json.load(f)


def fmt_s(v: float) -> str:
    if v < 0.001:
        return f"{v:.4f}"
    if v < 0.1:
        return f"{v:.3f}"
    if v < 10.0:
        return f"{v:.2f}"
    return f"{v:.1f}"


def fmt_num(n: int) -> str:
    return f"{n:,}"


def count_val(x) -> int:
    if isinstance(x, (list, dict, set, tuple)):
        return len(x)
    return int(x)


def tex_esc(s: str) -> str:
    return s.replace("_", "\\_").replace("&", "\\&").replace("%", "\\%")


def write_tex(fname: str, content: str):
    p = os.path.join(TAB_DIR, fname)
    with open(p, "w") as f:
        f.write(content.strip() + "\n")


def manuscript_table(name, label, title, columns, heading, rows, note, sep=3):
    body = "\n".join(rows)
    write_tex(name + ".tex", rf"""
\begin{{table}}[!htbp]
\caption{{{title}}}\label{{tab:{label}}}
\centering\tablebodyfont
\setlength{{\tabcolsep}}{{{sep}pt}}
\begin{{tabular*}}{{\linewidth}}{{@{{\extracolsep{{\fill}}}}{columns}@{{}}}}
\toprule
{heading}\\
\midrule
{body}
\bottomrule
\end{{tabular*}}\par
\smallskip
\begin{{minipage}}{{\linewidth}}\tablefootnotefont\raggedright
{note}
\end{{minipage}}
\end{{table}}
""")


def supplement_table(number, title, columns, heading, rows, note="", sep=3):
    """Use longtable throughout so page breaks cannot reorder the supplement."""
    ncols = len(columns)
    assert set(columns) <= set("lcr") and heading.count("&") == ncols - 1
    assert rows and all(row.count("&") == ncols - 1 for row in rows)
    # Keep related inputs on the same page, particularly matched C3 pairs.
    group_size = {3: 6, 6: 8, 7: 6, 8: 6, 10: 6, 11: 9, 12: 4, 13: 3, 14: 7, 15: 5, 18: 14, 19: 3, 20: 10}.get(number, 1)
    def keep_with_next(i):
        if number == 2:
            return rows[i - 1].split("&")[:2] == rows[i].split("&")[:2]
        if number == 5:
            return i not in (8, 16, 24, 34, 44, 54)
        if number == 17:
            return i not in (12, 18, 22, 35)
        return i % group_size != 0
    body = "\n".join(
        row + ("*" if i < len(rows) and keep_with_next(i) else "")
        for i, row in enumerate(rows, 1)
    )
    lastfoot = ""
    if note:
        # A centred, zero-width box lets the note span the page without stretching
        # the last data column of a narrow table.
        lastfoot = rf"""
\bottomrule
\multicolumn{{{ncols}}}{{@{{}}c@{{}}}}{{\makebox[0pt][c]{{\parbox[t]{{\linewidth}}{{\scriptsize\raggedright {note}}}}}}}\\
\endlastfoot"""
    write_tex(f"si_S{number:02d}.tex", rf"""
{{\scriptsize\setlength{{\tabcolsep}}{{{sep}pt}}\setlength{{\LTcapwidth}}{{\linewidth}}
\begin{{longtable}}{{@{{}}{columns}@{{}}}}
\caption{{{title}}}\label{{tab:si-s{number}}}\\
\toprule
{heading}\\
\midrule\endfirsthead
\multicolumn{{{ncols}}}{{@{{}}l}}{{\footnotesize\emph{{Table~\thetable\ (continued)}}}}\\
\toprule
{heading}\\
\midrule\endhead
\bottomrule\endfoot{lastfoot}
{body}
\end{{longtable}}}}
""")


def strict_results(rows, key, success, repeats):
    """Require all registered repeats, including timeouts, in the denominator."""
    grouped = defaultdict(list)
    for r in rows:
        grouped[r[key]].append(r)
    for case, runs in grouped.items():
        expected = repeats(runs[0])
        assert len(runs) == len({x["rep"] for x in runs}) == expected, case
        assert len({x["status"] for x in runs if x["status"] in success}) <= 1, case
    covered = sum(all(x["status"] in success for x in runs) for runs in grouped.values())
    return covered, len(grouped)


def capped_spatial(row):
    return float(row["cap_s"] if row["status"] == "UNKNOWN" else row["seconds"])


def quant(vals):
    s = sorted(vals)
    n = len(s)
    if n == 0:
        return (0.0, 0.0, 0.0)
    def pct(p):
        idx = (n - 1) * p
        lo = int(idx)
        hi = min(lo + 1, n - 1)
        return s[lo] + (s[hi] - s[lo]) * (idx - lo)
    return (pct(0.5), pct(0.25), pct(0.75))


def main():
    os.makedirs(TAB_DIR, exist_ok=True)
    # Load all core datasets once
    c0 = read_csv(os.path.join(EXP_DIR, "c0_screening_compiler.csv"))
    c1 = read_csv(os.path.join(EXP_DIR, "c1_benchmark.csv"))
    c1_w = read_csv(os.path.join(EXP_DIR, "c1_weighted.csv"))
    c1_fr = read_json(os.path.join(EXP_DIR, "c1_frontier.json"))
    c2_ab = read_csv(os.path.join(EXP_DIR, "c2_ablation.csv"))
    c2_ph = read_csv(os.path.join(EXP_DIR, "c2_phase_grid.csv"))
    c3 = read_csv(os.path.join(EXP_DIR, "c3_dichotomy.csv"))
    comb_audit = read_json(os.path.join(EXP_DIR, "audit_summary.json"))
    comb_stats = read_json(os.path.join(EXP_DIR, "formal_anor_stats.json"))
    prereg_main = read_json(os.path.join(EXP_DIR, "preregister_anor.json"))
    prereg_f5 = read_json(os.path.join(EXP_DIR, "preregister_frontier_five.json"))

    s1 = read_csv(os.path.join(SP_DIR, "s1_scaling.csv"))
    s2_p = read_csv(os.path.join(SP_DIR, "s2_paired.csv"))
    s2_m = read_csv(os.path.join(SP_DIR, "s2_backend_models.csv"))
    s3 = read_csv(os.path.join(SP_DIR, "s3_primal_dual_r4_r5.csv"))
    s4a = read_csv(os.path.join(SP_DIR, "s4_capacity_sensitivity.csv"))
    s4b = read_csv(os.path.join(SP_DIR, "s4_n80_extended.csv"))
    sp_csv = read_csv(os.path.join(SP_DIR, "spectrum_r4_r5.csv"))
    sp_json = read_json(os.path.join(SP_DIR, "spectrum_r4_r5.json"))
    cores = read_json(os.path.join(SP_DIR, "dual_area_cores.json"))
    sp_audit = read_json(os.path.join(SP_DIR, "audit_summary.json"))

    # Compare registered selection calls with the raw journals.
    plan_comb_main = len(prereg_main["jobs"])
    plan_comb_f5 = len(prereg_f5["jobs"])
    caps_by_suite = defaultdict(set)
    cnt_by_suite = Counter()
    for jb in prereg_main["jobs"]:
        caps_by_suite[jb["suite"]].add(int(jb["cap"]))
        cnt_by_suite[jb["suite"]] += 1
    cap_a210 = sorted(caps_by_suite["audit210"])[0]
    cap_a246 = sorted(caps_by_suite["audit246"])[0]
    n_a210_runs = cnt_by_suite["audit210"]
    n_a246_runs = cnt_by_suite["audit246"]
    n_c1_unw_approx = sum(1 for jb in prereg_main["jobs"] if jb["suite"] in ("main", "extreme") and jb["method"] in ("MaxFlow-2Approx", "LP-Cycle"))
    all_main_caps = sorted({int(jb["cap"]) for jb in prereg_main["jobs"]})
    main_caps_str = ", ".join(map(str, all_main_caps))

    def journal_count(pattern):
        count = 0
        for filename in glob.glob(os.path.join(EXP_DIR, "journal", pattern)):
            with open(filename) as stream:
                count += sum(1 for _ in stream)
        return count

    rec_comb_main = journal_count("lane-*.jsonl")
    rec_comb_f5 = journal_count("frontier-five-[0-9]*.jsonl")
    assert rec_comb_main == plan_comb_main and rec_comb_f5 == plan_comb_f5

    # Cross-check spatial calls against the individual records in the archive.
    # The BFS controls run three methods on three backends, with and without closure.
    plan_sp_ctrl = sp_audit["control_gate"]["inputs"] * 3 * 3 * 2
    s2_raw_rows = read_csv(os.path.join(SP_DIR, "s2_contact_projection.csv"))
    spatial_tables = dict(s1=s1, s2=s2_raw_rows, s3=s3, s4a=s4a, s4b=s4b)
    spatial_counts = {
        sub: len(glob.glob(os.path.join(SP_DIR, "rows", sub, "*.json")))
        for sub in ("control", "s1", "s2", "s3", "s4a", "s4b")
    }
    n_sp_ctrl = spatial_counts.pop("control")
    assert spatial_counts == {name: len(rows) for name, rows in spatial_tables.items()}
    n_sp_matrix = sum(spatial_counts.values())
    n_sp_total = n_sp_ctrl + n_sp_matrix
    assert n_sp_ctrl == plan_sp_ctrl == sp_audit["control_gate"]["runs"]
    assert n_sp_total == sp_audit["matrix_runs"]

    summary = {}

    # =========================================================================
    # MAIN TABLE 2: Registered comparisons and units of replication
    # =========================================================================
    n_c0_inp = len({r["case"] for r in c0})
    n_c1_inp = len({r["case"] for r in c1})
    n_c1w_inp = len({r["case"] for r in c1_w})
    n_c2a_ci = len({r["case"] for r in c2_ab if r["family"] == "connected_incidence"})
    n_c2a_ds = len({r["case"] for r in c2_ab if r["family"] == "dense_scc"})
    n_c2p_inp = len({r["case"] for r in c2_ph})
    n_c3_comp = len({(r["v"], r["ratio"], r["seed"]) for r in c3 if r["suite"] == "c3" and r["track"] == "compiled"})
    n_c3_raw = len({(r["v"], r["ratio"], r["seed"]) for r in c3 if r["suite"] == "c3" and r["track"] == "raw"})
    n_s1_inp = len({r["case_id"] for r in s1})
    n_s2_inp = len({r["case_id"] for r in s2_p})
    n_s3_r4 = len({r["case_id"] for r in s3 if r["regime"] == "R4"})
    n_s3_r5 = len({r["case_id"] for r in s3 if r["regime"] == "R5"})
    n_s4a_base = len({r["base_id"] for r in s4a})
    n_s4a_var = len(s4a)
    n_s4b_inp = len({r["case_id"] for r in s4b})

    n_frontier = len({r["seed"] for r in c1_fr})
    s3_methods = ["Full", "TG", "USN-Full", "USN-SubBlock", "USN-PrimalDual"]
    backends = ("CP", "Z3", "HiGHS-MILP")
    common = set.intersection(*({r["case_id"] for r in s3 if r["backend"] == b} for b in backends))
    extended = {r["case_id"] for r in s3}
    assert common == {r["case_id"] for r in s3 if r["regime"] == "R5" or r["case_id"].endswith("_scale1")}
    # Counts from the spatial design in run.py, independently of the raw call counts.
    expected_calls = {
        "s1": n_s1_inp * 3 * 3 * 3,
        "s2": (n_s3_r4 + (n_s2_inp - n_s3_r4) * 3) * 2 * 2,
        "s3": (n_s3_r4 + 3 * n_s3_r5) * 5 * 2 + (len(common) + 2 * n_s3_r5) * 3,
        "s4a": n_s4a_base * 6,
        "s4b": n_s4b_inp * 3 * 4,
    }
    assert spatial_counts == expected_calls
    plan_sp_matrix = sum(expected_calls.values())
    protocol = [
        rf"C0 & {n_c0_inp} orders in 4 families & 3 screening methods, full and pruned compilation & 3 & 15\\",
        rf"C1 & {n_c1_inp} standard, {n_c1w_inp} weighted, {n_frontier} large & 6 exact methods, 2 approximations and bounds on large cases & 3 or 1 & 20, 60, 180\\",
        rf"C2 & {n_c2a_ci}+{n_c2a_ds} ablation inputs, {n_c2p_inp} clique inputs & 8 option changes in USN-Opt and 5 solvers on the clique grid & 3 or 2 & 20, 15\\",
        rf"C3 & {n_c3_comp} compiled pairs, {n_c3_raw} raw pairs & 6 methods on formulas and unary controls, plus two checks & 1 & 20\\",
        r"\midrule",
        rf"S1 & {n_s1_inp} layouts in R1--R3 & Full, TG and USN on all 3 solvers & 3 & 30\\",
        rf"S2 & {n_s2_inp} layouts in R1--R5 & Explicit coordinates and contact projection on CP-SAT and Z3 & 1 or 3 & 30\\",
        rf"S3 & {n_s3_r4} R4 and {n_s3_r5} R5 layouts & 5 methods on CP-SAT and Z3, 3 on HiGHS for {len(common)} layouts & 1 or 3 & 30\\",
        rf"S4a & {n_s4a_base} layouts at 6 widths each & CP-SAT with USN-PrimalDual and a separate area test & 1 & 30\\",
        rf"S4b & {n_s4b_inp} R5 layouts at $N=80$ & 4 methods on all 3 solvers & 1 & 180\\",
    ]
    manuscript_table(
        "tab2_protocol", "protocol", "Instance design and per-call budgets for the two computational studies",
        r"l>{\raggedright\arraybackslash}p{.232\linewidth}>{\raggedright\arraybackslash}p{.352\linewidth}cr",
        r"Suite & Inputs & Comparison & Repeats & Limit (s)", protocol,
        r"TG denotes target-guarded contraction. C1 runs each large case once at 60~s and once at 180~s per method "
        r"in each batch. Other C1 cases run three times at 20~s. C2 lists ablation before the clique grid. "
        r"In S2 and S3, R4 runs once and all other layouts three times. "
        rf"The separate 2~s area test covers {sp_audit['frozen_inputs']} base inputs and {n_s4a_var} width settings. "
        r"Tables~\ref{tab:si-s1} and \ref{tab:si-s9} describe the controls and extra checks.", sep=2,
    )

    # Table 3 compares the same six C1 methods. C3 replaces LazyCut with an ablation.
    c1_methods = ["USN-Opt", "USN-Opt-v2", "HiGHS-MILP", "CP-SAT-Conflict", "CP-SAT-LazyCut", "Z3-Rank"]
    c3_max = [r for r in c3 if r["suite"] == "c3" and r["track"] == "compiled" and r["task"] == "max"]
    coverage = {}
    coverage_rows = []
    c1_cases = {r["case"] for r in c1 if int(r["u"]) == 2000}
    formula_ids = {(r["v"], r["ratio"], r["seed"]) for r in c3_max}
    for method in c1_methods:
        runs = [r for r in c1 if int(r["u"]) == 2000 and r["method"] == method]
        assert {r["case"] for r in runs} == c1_cases
        strict, total = strict_results(runs, "case", {"OPTIMAL"}, lambda r: 3)
        proofs = sum(r["status"] == "OPTIMAL" for r in runs)
        item = {"proved_runs": proofs, "runs": len(runs), "strict": strict, "inputs": total}
        fields = [method, f"{proofs}/{len(runs)}", f"{strict}/{total}"]
        for kind in ("plain", "unary"):
            sample = [r for r in c3_max if r["kind"] == kind and r["method"] == method]
            if method == "CP-SAT-LazyCut":
                assert not sample
                fields.append("--")
                item[kind] = None
                continue
            assert len(sample) == len(formula_ids) == n_c3_comp
            assert {(r["v"], r["ratio"], r["seed"]) for r in sample} == formula_ids
            count = sum(r["status"] == "OPTIMAL" for r in sample)
            fields.append(f"{count}/{len(sample)}")
            item[kind] = {"proved": count, "inputs": len(sample)}
        coverage_rows.append(" & ".join(fields) + r"\\")
        coverage[method] = item
    ablation = "-conflict_horn_fp"
    ablation_cells = []
    for kind in ("plain", "unary"):
        sample = [r for r in c3_max if r["kind"] == kind and r["method"] == ablation]
        assert len(sample) == len(formula_ids)
        assert {(r["v"], r["ratio"], r["seed"]) for r in sample} == formula_ids
        ablation_cells.append(f"{sum(r['status']=='OPTIMAL' for r in sample)}/{len(sample)}")
    coverage_rows.append(r"Without conflict--Horn closure & -- & -- & " + " & ".join(ablation_cells) + r"\\")
    summary["table3_coverage"] = coverage
    manuscript_table(
        "tab3_coverage", "coverage", "Proof coverage by run and by distinct input under a 20~s limit",
        "lrrrr",
        r" & \multicolumn{2}{c}{C1, $u=2{,}000$} & \multicolumn{2}{c}{C3, compiled maximization}\\"
        r"\cmidrule(lr){2-3}\cmidrule(l){4-5}"
        r"Method & Runs & Strict inputs & Plain & Unary",
        coverage_rows,
        r"Each run has 20~s. A strict C1 success requires a proof in all three runs on the same input. "
        r"C3 tests each formula (plain) and its unary control once. A dash marks an untested method. "
        r"The last row disables the conflict--Horn fixed point in USN-Opt (Table~\ref{tab:si-s8}). USN-Opt-v2 is the earlier baseline build without the dedicated independent-set solver, matching bound and support-aware mixed reductions.",
    )

    # Table 4 uses only the matched five-method batch at each time limit.
    fr5 = [x for x in c1_fr if x.get("suite") == "frontier_five"]
    seeds_fr = sorted({int(x["seed"]) for x in fr5})
    frontier_numbers = []
    for sd in seeds_fr:
        for cap in (60, 180):
            by_m = {x["method"]: x for x in fr5 if int(x["seed"]) == sd and int(x["cap"]) == cap}
            nat_lb = int(by_m["USN-Opt-core-incumbent"]["objective"])
            cp_lb = int(by_m["CP-SAT-OddCuts"]["objective"])
            hi_lb = int(by_m["HiGHS-MILP"]["objective"])
            z3_lb = int(by_m["Z3-Rank"]["objective"])
            hi_ub = int(round(float(by_m["HiGHS-MILP"]["upper"])))
            mat_ub = int(by_m["Doubled-Graph Matching UB"]["certificate"]["original_upper"])
            best_lb = max(nat_lb, cp_lb, hi_lb, z3_lb)
            gap_hi = hi_ub - best_lb
            gap_mat = mat_ub - best_lb
            assert hi_ub == by_m["HiGHS-MILP"]["upper"]
            assert all(x["audit"] for x in by_m.values() if x.get("objective") is not None)
            assert gap_hi >= 0 and gap_mat >= 0
            frontier_numbers.append(dict(seed=sd, cap=cap, nat_lb=nat_lb, cp_lb=cp_lb, hi_lb=hi_lb,
                                         z3_lb=z3_lb, hi_ub=hi_ub, mat_ub=mat_ub, gap_hi=gap_hi, gap_mat=gap_mat))
    limits = {}
    for rec in frontier_numbers:
        lb = max(rec[k] for k in ("nat_lb", "cp_lb", "hi_lb", "z3_lb"))
        ub = min(rec["hi_ub"], rec["mat_ub"])
        limits[rec["seed"], rec["cap"]] = (lb, ub, rec["mat_ub"])
    intervals = []
    for seed in seeds_fr:
        a, b, _ = limits[seed, 60]
        c, d, m = limits[seed, 180]
        intervals.append(rf"{seed} & $[{a},{b}]$ & $[{c},{d}]$ & {d-c} & {100*(d-c)/c:.2f}\% & {m}\\")
    manuscript_table(
        "tab4_frontier", "frontier", r"Bounds on retained owners for the three incidence orders with $u=3{,}000$",
        "rccrrr",
        r"Seed & 60 s & 180 s & Gap & Relative gap & Matching UB",
        intervals,
        r"Each interval combines five runs at the indicated limit. Absolute and relative gaps use the 180~s "
        r"endpoints and the feasible lower bound as denominator. The matching upper bound (UB) is separately "
        r"verifiable (Table~\ref{tab:si-s5}).", sep=2,
    )
    summary["table4_frontier"] = frontier_numbers

    # Table 5 separates the shared layouts from their additional scaled copies.
    def decided(records):
        return strict_results(records, "case_id", {"YES", "NO"}, lambda r: 1 if r["regime"] == "R4" else 3)

    spatial_rows = []
    spatial_numbers = {}
    by_regime = {}
    for method in s3_methods:
        cells = [method]
        for cohort, ids, solvers in (("common", common, backends), ("extended", extended, backends[:2])):
            for backend in solvers:
                sample = [r for r in s3 if r["backend"] == backend and r["method"] == method and r["case_id"] in ids]
                key = f"{backend}_{method}"
                if not sample:
                    assert backend == "HiGHS-MILP" and method in ("TG", "USN-SubBlock")
                    cells.append("--")
                    by_regime[key] = {"R4": None, "R5": None}
                    continue
                assert {r["case_id"] for r in sample} == ids
                strict, total = decided(sample)
                seconds = sum(capped_spatial(r) for r in sample)
                cells.append(rf"{strict}/{total}\,({seconds:.1f})")
                spatial_numbers.setdefault(cohort, {})[key] = dict(
                    strict=strict, inputs=total, calls=len(sample), capped_seconds=seconds,
                )
                by_regime[key] = {rg: decided([r for r in sample if r["regime"] == rg]) for rg in ("R4", "R5")}
        spatial_rows.append(" & ".join(cells) + r"\\")
    manuscript_table(
        "tab5_spatial", "s3-coverage", "Strict coverage and cumulative capped time for locked placement in S3",
        "lccccc",
        rf" & \multicolumn{{3}}{{c}}{{Shared layouts ({len(common)})}} & "
        rf"\multicolumn{{2}}{{c}}{{With scaled copies ({len(extended)})}}\\"
        r"\cmidrule(lr){2-4}\cmidrule(l){5-6}"
        r"Method & CP-SAT & Z3 & HiGHS & CP-SAT & Z3",
        spatial_rows,
        r"Each cell counts layouts decided on every run. Parentheses give total internal seconds across all "
        r"calls, charging 30~s for each unknown. The shared set has 48 R4 layouts (one run) and "
        r"16 R5 layouts (three runs), giving 96 calls. Adding the 48 scaled R4 copies gives 144 calls. "
        r"A dash marks an untested method.", sep=1.4,
    )
    summary["table5_spatial"] = spatial_numbers
    summary["table_s15_by_regime"] = by_regime

    # Table S19. Performance on the 80-owner handoff, seed 1.
    s1_case = "random_handoff_n80_s1"
    shas_s1 = {r["model_sha256"] for r in s3 + s4b if r["case_id"] == s1_case}
    assert len(shas_s1) == 1
    sha_s1_short = next(iter(shas_s1))[:10]
    t5_nums = {}
    for m in ("Full", "USN-Full", "USN-SubBlock", "USN-PrimalDual"):
        for bk in ("CP", "Z3", "HiGHS-MILP"):
            sub30 = [r for r in s3 if r["case_id"] == s1_case and r["backend"] == bk and r["method"] == m]
            sub180 = [r for r in s4b if r["case_id"] == s1_case and r["backend"] == bk and r["method"] == m]
            if sub30:
                cnt = Counter(r["status"] for r in sub30)
                s30 = f"{cnt['YES']}/{cnt['NO']}/{cnt['UNKNOWN']} ({len(sub30)})"
            else:
                s30 = "not reg."
            assert len(sub180) == 1
            r180 = sub180[0]
            st180 = r180["status"]
            t180 = float(r180["seconds"]) if st180 in ("YES", "NO") else float(r180["cap_s"])
            t5_nums[f"{bk}_{m}"] = {"30s": s30, "180s_status": st180, "180s_s": t180}
    summary["table_s19_s4b_n80_s1"] = t5_nums

    # =========================================================================
    # Table S21. Independently verified 15-owner area core (n80_s0)
    # =========================================================================
    core_s0 = next(x for x in cores["by_case"] if x["case_id"] == "random_handoff_n80_s0")
    owners_s0 = core_s0["owners"]
    assert len(owners_s0) == 15 and int(core_s0["whole"]["minimum_peak_area"]) == 19 and int(core_s0["capacity"]) == 18
    # Derive C(j) and D(j) from the event predecessors in the model.
    fix_path = os.path.join(SP_DIR, "fixtures", "random_handoff_n80_s0.json")
    fix_raw = read_json(fix_path)
    mdl = fix_raw["model"]
    tasks = mdl["tasks"]
    pmasks = [int(m) for m in mdl["predecessor_masks"]]
    n_t = len(tasks)
    # Transitive closure over predecessor bitmasks
    changed = True
    while changed:
        changed = False
        for t_i in range(n_t):
            m_cur = pmasks[t_i]
            m_new = m_cur
            x = m_cur
            while x:
                lsb = x & -x
                pred = lsb.bit_length() - 1
                m_new |= pmasks[pred]
                x ^= lsb
            if m_new != m_cur:
                pmasks[t_i] = m_new
                changed = True
    # Map owner -> carry index and remaining entry indices
    done_mask = int(mdl["initial"]["done"])
    carry_idx = {}
    entry_idxs = defaultdict(list)
    for t_i, tname in enumerate(tasks):
        owner_id = int(tname.split(".")[0][1:])
        if tname.endswith(".carry"):
            carry_idx[owner_id] = t_i
        elif not ((done_mask >> t_i) & 1):
            entry_idxs[owner_id].append(t_i)
    blocks = mdl["blocks"]
    del_peak = {sd["deleted"]: int(sd["minimum_peak_area"]) for sd in core_s0["each_single_deletion"]}
    order_pos = {o: idx + 1 for idx, o in enumerate(core_s0["whole"]["attaining_release_order"])}
    rows_s21 = []
    for h, o in enumerate(owners_s0):
        area_o = int(blocks[o]["width"]) * int(blocks[o]["height"])
        c_mask = 0
        d_mask = 1 << h
        rel_anc = pmasks[carry_idx[o]]
        for h2, o2 in enumerate(owners_s0):
            if (rel_anc >> carry_idx[o2]) & 1:
                c_mask |= (1 << h2)
            if any((rel_anc >> e_i) & 1 for e_i in entry_idxs[o2]):
                d_mask |= (1 << h2)
        rows_s21.append(f"{o} & {area_o} & \\texttt{{{c_mask:04X}}} & \\texttt{{{d_mask:04X}}} & {del_peak[o]} & {order_pos[o]}\\\\")

    manuscript_table(
        "si_S21", "si-s21", "An inclusion-minimal area obstruction on the 80-owner handoff, seed 0",
        "rrllrr", r"Owner $j$ & Area & $C(j)$ & $D(j)$ & Peak without $j$ & Release step",
        rows_s21,
        rf"For \texttt{{random\_handoff\_n80\_s0}}, the $4\times3$ and $3\times2$ bays have total area "
        rf"{core_s0['capacity']}. The minimum peak over {fmt_num(core_s0['whole']['ideals'])} release ideals "
        rf"is {core_s0['whole']['minimum_peak_area']}. Row $h$ (starting at zero) gives bit $2^h$ "
        r"in both hexadecimal masks. The final column gives a release order that attains the minimum.",
    )

    # Independent proof after the timed study.
    sys.path.insert(0, ROOT)
    from verify_geometry import handoff, SUBSET
    with gzip.open(os.path.join(SP_DIR, "inputs.json.gz")) as f:
        seed1, = (c for c in json.load(f) if c["case_id"]=="random_handoff_n80_s1")
    dims, pred, need, layer, steps = handoff(seed1)
    assert len(layer) == len(steps)+1
    progress = [rf"{k+1} & {layer[k]} & {sum(row)} & {row[0]} & {row[1]} & {row[2]} & {layer[k+1]}\\"
                for k, row in enumerate(steps)]
    manuscript_table(
        "tab6_transitions", "states", "A 13-owner packing obstruction on the 80-owner handoff, seed 1",
        "rrrrrrr", r"Release & Start sets & Arcs & Area & Shape & Passed & End sets", progress,
        r"Area counts arcs exceeding capacity. Shape counts further failures under free repacking. "
        r"Several arcs can reach the same set. This exact check drops owners 52 and 72 from Table~\ref{tab:si-s22}.",
    )
    masks = [rf"{i} & $ {dims[h][0]}\times{dims[h][1]}$ & \texttt{{{pred[h]:04X}}} & \texttt{{{need[h]:04X}}}\\"
             for h, i in enumerate(SUBSET)]
    manuscript_table(
        "si_S22", "si-s22", "Release predecessors and admissions for the area-tight 80-owner handoff, seed 1",
        "rcll", r"Owner $j$ & Width $\times$ height & $C(j)$ & $D(j)$", masks,
        r"Bit $h$ denotes row $h$ counted from zero, with the least significant bit first. "
        r"Ancestry is computed before projection. The bays measure $6\times2$ and $3\times3$. "
        r"All fifteen owners are initially unstarted. All rows together give a lower bound of 21 on the scalar peak. Removing the rows for owners 52 and 72 and their bits leaves an inclusion-minimal obstruction for the packing test.",
    )
    summary["shape_certificate"] = dict(
        table_s22_owners=SUBSET,
        owners=[i for i in SUBSET if i not in {52, 72}],
        layers=layer, transitions=steps, transition_columns=["area", "shape", "pass"],
    )
    # --- S1: Run counts and execution environment ---
    s1_rows = [
        ("C0--C3 with controls", fmt_num(plan_comb_main), fmt_num(rec_comb_main), fmt_num(plan_comb_main - rec_comb_main), "Socket 0, 0--23", main_caps_str),
        ("C1 five-method batch", fmt_num(plan_comb_f5), fmt_num(rec_comb_f5), fmt_num(plan_comb_f5 - rec_comb_f5), "Socket 0, 0,6,7", "60, 180"),
        ("BFS controls", fmt_num(plan_sp_ctrl), fmt_num(n_sp_ctrl), fmt_num(plan_sp_ctrl - n_sp_ctrl), "Socket 1, 28--51", "30"),
        ("S1--S4b", fmt_num(plan_sp_matrix), fmt_num(n_sp_matrix), fmt_num(plan_sp_matrix - n_sp_matrix), "Socket 1, 28--51", "30, 180"),
    ]
    supplement_table(
        1, "Run counts, processor allocation and time limits", "lrrrrl",
        r"Experiment & Expected & Recorded & Missing & Socket and cores & Limits (s)",
        [" & ".join(row) + r"\\" for row in s1_rows],
        rf"The {fmt_num(rec_comb_main + rec_comb_f5)} selection runs include {n_a210_runs} and {n_a246_runs} "
        rf"reference runs at {cap_a210} and {cap_a246}~s, respectively, and {n_c1_unw_approx} unweighted approximation runs. "
        rf"The {fmt_num(n_sp_total)} spatial calls include {fmt_num(n_sp_ctrl)} breadth-first search (BFS) controls. "
        r"Each solver used one dedicated physical core of a dual-socket Xeon Platinum 8280L. "
        r"Both experiments used Python~3.12.3, g++~13.3.0, OR-Tools~9.15.6755 "
        r"(CP-SAT and HiGHS~1.12.0), Z3~4.15.3 and the same C++20 USN-Opt binary. "
        r"Its SHA-256 digest is \texttt{308e92750b8668ebf491e21a3cd57104\allowbreak 97e80bc7058b9bfe41c6d6f3c2ed510b}.", sep=2.4,
    )

    # --- S2: C0 screening and compilation ---
    c0_grp = defaultdict(list)
    for r in c0:
        c0_grp[(r["family"], int(r["u"]), r["method"])].append(r)
    s2_lines = []
    family_name = {"coupled_chain":"Coupled chains", "overlap_cycle":"Overlapping cycles",
                   "layered_cycles":"Layered cycles", "shared_pressure":"Shared boundaries",
                   "sparse_pairs":"Sparse pairs", "dense_scc":"Dense SCCs",
                   "connected_incidence":"Connected incidence"}
    operator_name = {"R_noSCC_single":"Single", "R_SCC_single":"SCC", "R_full":"Batch",
                     "Full-Compile":"Full", "Compile_fast":"Pruned"}
    def rowkey(item):
        (fam, u, m), _ = item
        return (fam, u, list(operator_name).index(m))
    for (fam, u, m), rs in sorted(c0_grp.items(), key=rowkey):
        med_p = median([float(r["primary_s"]) for r in rs])
        med_w = median([float(r["wall_s"]) for r in rs])
        ok = sum(1 for r in rs if r["matched"] == "True")
        assert len({(r["viable_pairs"], r["boundary_filtered_pairs"]) for r in rs}) == 1
        vp = rs[0]["viable_pairs"] if rs[0]["viable_pairs"] not in ("", "0") else "--"
        bf = rs[0]["boundary_filtered_pairs"] if rs[0]["viable_pairs"] not in ("", "0") else "--"
        s2_lines.append(f"{family_name[fam]} & {u} & {operator_name[m]} & {len(rs)} & {ok}/{len(rs)} & {fmt_s(med_p)} & {fmt_s(med_w)} & {bf} / {vp}\\\\")
    supplement_table(
        2, "Screening and compilation times in C0", "lrlrrrrr",
        r"Family & $u$ & Method & Calls & Matches & Op.\ (s) & Wall (s) & Filtered/viable",
        s2_lines,
        rf"Across {n_c0_inp} inputs, each row gives median operator and wall times over calls. "
        r"Screening compares window masks and compilation compares query digests against reference results. "
        r"The final column counts discarded pairs among viable pairs per input where applicable. "
        r"Table~\ref{tab:si-s10} gives total matches.", sep=2.2,
    )

    # --- S3: C1 exact-solver scaling ---
    c1_fams = ["sparse_pairs", "dense_scc", "coupled_chain", "overlap_cycle", "connected_incidence"]
    c1_us = [100, 300, 600, 1000, 1500, 2000]
    c1_grp = defaultdict(list)
    for r in c1:
        if r["method"] in c1_methods:
            c1_grp[(r["family"], int(r["u"]), r["method"])].append(r)
    s3_lines = []
    fam_short_map = {
        "sparse_pairs": "SP",
        "dense_scc": "DS",
        "coupled_chain": "CC",
        "overlap_cycle": "OC",
        "connected_incidence": "CI",
    }
    for fam in c1_fams:
        for u in c1_us:
            cells = []
            for m in c1_methods:
                rs = c1_grp[(fam, u, m)]
                opt_n = sum(1 for r in rs if r["status"] == "OPTIMAL")
                by_c = defaultdict(list)
                for r in rs:
                    by_c[r["case"]].append(float(r["wall_s"]) if r["status"] == "OPTIMAL" else float(r["cap"]))
                med_t = median([median(v) for v in by_c.values()])
                cells.append(f"{opt_n}/{len(rs)}\\,({fmt_s(med_t)})")
            s3_lines.append(f"{fam_short_map[fam]} & {u} & " + " & ".join(cells) + r"\\")
    supplement_table(
        3, "Proof counts and capped solution times by family in C1", "lrcccccc",
        r"Fam. & $u$ & USN-Opt & v2 & HiGHS & CP-C & CP-L & Z3", s3_lines,
        r"Each cell gives proofs in 15 calls and median seconds in parentheses. Unproved runs count as 20~s. "
        r"Times are medians over three repeats and then over five inputs. "
        r"v2 denotes the earlier baseline build USN-Opt-v2. CP-C and CP-L denote CP-SAT-Conflict and CP-SAT-LazyCut. SP denotes sparse pairs, DS dense "
        r"strongly connected components, CC coupled chains, OC overlapping cycles and CI connected incidence.", sep=1.1,
    )

    # --- S4: C1 weighted exclusion & approximation guarantees ---
    w_by_fm = defaultdict(list)
    w_by_cm = defaultdict(list)
    for r in c1_w:
        w_by_fm[(r["family"], int(r["u"]), r["method"])].append(r)
        w_by_cm[(r["case"], r["method"])].append(r)
    w_cases = sorted({r["case"] for r in c1_w})
    w_ratios = {"MaxFlow-2Approx": [], "LP-Cycle": []}
    w_zero_opt = 0
    w_viol = 0
    for case in w_cases:
        with gzip.open(os.path.join(EXP_DIR, "inputs", f"{case}.json.gz"), "rt") as gf:
            weights = json.load(gf)["weights"]
            tot_w = sum(weights.values() if isinstance(weights, dict) else weights)
        opt_u = int(w_by_cm[(case, "USN-Opt")][0]["objective"])
        assert all(r["status"] == "OPTIMAL" and int(r["objective"]) == opt_u
                   for m in ("USN-Opt", "HiGHS-MILP") for r in w_by_cm[(case, m)])
        opt_e = tot_w - opt_u
        if opt_e == 0:
            w_zero_opt += 1
        else:
            for am in ("MaxFlow-2Approx", "LP-Cycle"):
                for r in w_by_cm[(case, am)]:
                    assert r["status"] == "APPROX"
                    ex_r = tot_w - int(r["objective"])
                    assert not r["exclusion"] or ex_r == int(r["exclusion"])
                    bnd = 2 if am == "MaxFlow-2Approx" else int(json.loads(r["stats"])["h"])
                    if ex_r > bnd * opt_e:
                        w_viol += 1
                ex = median([float(r["exclusion"]) if r["exclusion"] else (tot_w - int(r["objective"])) for r in w_by_cm[(case, am)]])
                w_ratios[am].append(ex / opt_e)
    s4_lines = []
    for (fam, u), _ in sorted({(r["family"], int(r["u"])): 1 for r in c1_w}.items()):
        row = [family_name[fam], str(u)]
        for m in ("USN-Opt", "HiGHS-MILP", "MaxFlow-2Approx", "LP-Cycle"):
            rs = w_by_fm[(fam, u, m)]
            ok_n = sum(1 for r in rs if r["status"] in ("OPTIMAL", "APPROX"))
            med_t = median([float(r["wall_s"]) for r in rs])
            row.append(f"{ok_n}/{len(rs)}\\,({fmt_s(med_t)})")
        s4_lines.append(" & ".join(row) + r"\\")
    mf_m, mf_q1, mf_q3 = quant(w_ratios["MaxFlow-2Approx"])
    lp_m, lp_q1, lp_q3 = quant(w_ratios["LP-Cycle"])
    summary["weighted_ratios"] = {
        "n_inputs": len(w_cases),
        "maxflow_med": mf_m, "maxflow_iqr": [mf_q1, mf_q3], "maxflow_max": max(w_ratios["MaxFlow-2Approx"]),
        "lp_med": lp_m, "lp_iqr": [lp_q1, lp_q3], "lp_max": max(w_ratios["LP-Cycle"]),
    }
    supplement_table(
        4, "Weighted exclusion costs and solution times in C1", "lrcccc",
        r"Family & $u$ & USN-Opt & HiGHS & MaxFlow-2 & LP-Cycle", s4_lines,
        rf"Each cell gives completed runs and pooled median seconds. Each method has {len(w_cases)} inputs "
        rf"with three runs each. For each input, divide median excluded weight by the certified optimum. "
        rf"MaxFlow-2 has median {mf_m:.3f}, interquartile range [{mf_q1:.3f}, {mf_q3:.3f}] and maximum "
        rf"{max(w_ratios['MaxFlow-2Approx']):.3f}. LP-Cycle gives {lp_m:.3f}, [{lp_q1:.3f}, {lp_q3:.3f}] "
        rf"and {max(w_ratios['LP-Cycle']):.3f}. The number of zero optima is {w_zero_opt}. "
        rf"Checking factors 2 and $h_i$, respectively, gives {w_viol} violations. Here $h_i$ is the largest strongly connected component size for input $i$.", sep=2.8,
    )

    # --- S5: Full u=3,000 residual-core bounds & witnesses (4-method & 5-method batches) ---
    s5_lines = []
    for x in sorted(c1_fr, key=lambda z: (z["suite"], int(z["seed"]), int(z["cap"]), z["method"])):
        batch_lbl = "4-m" if x["suite"] == "frontier" else "5-m"
        obj = str(int(x["objective"])) if x.get("objective") is not None else "--"
        ub = str(int(round(float(x["upper"])))) if x.get("upper") is not None else "--"
        st_d = x.get("stats") or {}
        cuts = f"{st_d.get('triangles', '--')}/{st_d.get('chordless_five', '--')}" if "triangles" in st_d else "--"
        st_short = x["status"]
        m_short = (
            x["method"]
            .replace("USN-Opt-core-incumbent", "USN-Opt-inc")
            .replace("Doubled-Graph Matching UB", "Match-UB")
            .replace("CP-SAT-OddCuts", "CP+cuts")
            .replace("HiGHS-MILP", "HiGHS")
        )
        s5_lines.append(f"{batch_lbl} & {x['seed']} & {x['cap']} & {tex_esc(m_short)} & {st_short} & {obj} & {ub} & {cuts} & {float(x['wall_s']):.2f}\\\\")
    supplement_table(
        5, r"Incumbents and upper bounds for $u=3{,}000$ in C1", "lrrllrrlr",
        r"Batch & Seed & Limit (s) & Method & Status & LB & UB & Tri/5c & Wall (s)",
        s5_lines,
        rf"The first batch (4-m) has {len(c1_fr)-len(fr5)} runs. Adding Z3-Rank gives {len(fr5)} runs in the second (5-m). "
        r"FEASIBLE marks an incumbent without a proof of optimality. CERTIFICATE marks a doubled-graph matching "
        r"upper bound. LB and UB are lower and upper bounds on retention. The four searches and the matching bound use the same reduced graph. "
        r"Tri/5c counts triangle and chordless five-cycle cuts on that graph. A dash marks an unavailable value.", sep=1.8,
    )

    # --- S6: C2 Eight paired component ablation comparisons ---
    s6_lines = []
    for item in comb_stats["ablation"]:
        fam = fam_short_map[item["family"]]
        opt = {"+unconfined_2nb": "Extra reductions", "-bidir_branch": "Conflict-edge branching",
               "-deg2_fold": "No folding", "-dep_dom_twin": "No mixed domination/twins",
               "-gated_nt": "Ungated checks", "-lazy_cache": "Full compilation",
               "-odd_cycle_bound": "No path/cycle bound", "-pure_kernel": "No graph kernel"}[item["alternative"]]
        n_p = item["n"]
        sf = f"{item['slower']}/{item['faster']}"
        mr = f"{item['median_ratio']:.3f}"
        pf = item.get("p_fraction", f"{item['p']:.4g}")
        hf = item.get("holm_fraction", f"{item['holm_p']:.4g}")
        s6_lines.append(f"{fam} & {opt} & {n_p} & {sf} & {mr} & {pf} & {hf}\\\\")
    supplement_table(
        6, "Effects of changing one USN-Opt option in C2", "llrrccc",
        r"Family & Option change & $n$ & Slower/faster & Median ratio & Exact $p$ & Holm $p$", s6_lines,
        r"CI denotes connected incidence and DS dense strongly connected components. Pair the variant and "
        r"default on each of $n$ inputs using the median of three runs capped at 20~s. "
        r"A ratio above one means the variant took longer. The two-sided Wilcoxon signed-rank test uses "
        r"paired time differences. Holm adjustment covers eight comparisons per family. Full compilation skips on-demand probes but still tests the single-exclusion closures. Ungated checks lift the frequency limit on bounding and fixing. Extra reductions enable unconfined vertices and mirror branching. "
        r"Edge branching and mixed domination/twins act outside the pure graph solver. In CI both changes "
        r"left the search counters and selected sets unchanged in all repetitions.", sep=2.1,
    )

    # --- S7: C2 Full conflict-clique parameter grid (24 cells x 5 solvers) ---
    ph_grp = defaultdict(list)
    for r in c2_ph:
        ph_grp[(int(r["h"]), int(r["c"]), r["method"])].append(r)
    ph_methods = ["USN-Opt", "HiGHS-MILP", "CP-SAT-Conflict", "Z3-Rank", "Legacy-Core"]
    s7_lines = []
    for h in (2, 4, 6, 8):
        for c in (1, 2, 3, 4, 6, 8):
            cells = []
            for m in ph_methods:
                rs = ph_grp[(h, c, m)]
                ok = sum(1 for r in rs if r["status"] == "OPTIMAL")
                med_t = median([float(r["wall_s"]) if r["status"] == "OPTIMAL" else float(r["cap"]) for r in rs])
                cells.append(f"{ok}/{len(rs)}\\,({fmt_s(med_t)})")
            s7_lines.append(f"{h} & {c} & " + " & ".join(cells) + r"\\")
    supplement_table(
        7, "Proof counts by clique size and number of cliques in C2", "rrccccc",
        r"$h$ & $c$ & USN-Opt & HiGHS-MILP & CP-SAT-Conflict & Z3-Rank & Legacy-Core",
        s7_lines,
        r"Each row fixes clique size $h$ and count $c$. Cells give proofs and median seconds over three seeds "
        r"with two runs each (144 runs per solver). An unproved run contributes 15~s.", sep=3,
    )

    # --- S8: C3 Paired formula & unary-control summary ---
    c3_grp = defaultdict(list)
    for r in c3:
        if r["suite"] == "c3":
            c3_grp[(r["track"], r["task"], r["kind"], r["method"])].append(r)
    c3_ms = ["USN-Opt", "USN-Opt-v2", "HiGHS-MILP", "CP-SAT-Conflict", "Z3-Rank", "-conflict_horn_fp"]
    s8_lines = []
    for trk, tsk, knd in sorted({(r["track"], r["task"], r["kind"]) for r in c3 if r["suite"] == "c3"}):
        cells = []
        for m in c3_ms:
            rs = c3_grp[(trk, tsk, knd, m)]
            ok = sum(1 for r in rs if r["status"] == "OPTIMAL")
            med_t = median([float(r["wall_s"]) if r["status"] == "OPTIMAL" else float(r["cap"]) for r in rs])
            cells.append(f"{ok}\\,({fmt_s(med_t)})")
        trk_s = "C" if trk == "compiled" else "R"
        tsk_s = tsk.replace("nonempty", "nonem.")
        knd_s = knd.replace("unary-gated", "ug").replace("unary", "un")
        s8_lines.append(f"{trk_s} & {tsk_s} & {knd_s} & " + " & ".join(cells) + r"\\")
    supplement_table(
        8, "Proof counts on formulas and matched unary controls in C3", "lllcccccc",
        r"Input & Task & Kind & USN-Opt & v2 & HiGHS & CP-C & Z3 & No-H", s8_lines,
        rf"Each cell gives proofs and median seconds, counting an unproved run as 20~s. "
        rf"Compiled inputs (C) have {n_c3_comp} pairs. Raw events (R) have {n_c3_raw} pairs with $v\le20$. "
        r"Plain and gated denote non-unary formulas, un and ug their unary controls. "
        r"v2 denotes the earlier baseline build USN-Opt-v2. CP-C denotes CP-SAT-Conflict. No-H omits initial strengthening and keeps node propagation. Compiled times include event checks of witnesses.", sep=1.5,
    )

    # --- S9: C3 conflict injection & two-event cross-realization checks ---
    st_grp = defaultdict(list)
    cr_rows = [r for r in c3 if r["suite"] == "c3cross"]
    cr_methods = sorted({r["method"] for r in cr_rows})
    cr_opt = sum(1 for r in cr_rows if r["status"] == "OPTIMAL")
    for r in c3:
        if r["suite"] == "c3stress":
            st_grp[r["method"]].append(r)
    s9_lines = []
    for m in c3_ms:
        rs = st_grp[m]
        ok = sum(1 for r in rs if r["status"] == "OPTIMAL")
        med_t = median([float(r["wall_s"]) if r["status"] == "OPTIMAL" else float(r["cap"]) for r in rs])
        m_label = "No-H" if m.endswith("conflict_horn_fp") else tex_esc(m)
        s9_lines.append(rf"Extra requirement & {m_label} & {ok}/{len(rs)} & {fmt_s(med_t)}\\")
    cr_checks = comb_audit.get("cross_realization", [])
    n_cross = len(cr_checks)
    n_cross_ok = sum(1 for x in cr_checks if x.get("match"))
    cr_short = ", ".join(m.replace("CP-SAT-Conflict", "CP-Conf").replace("HiGHS-MILP", "HiGHS") for m in cr_methods)
    s9_lines.append(
        rf"Two realizations & {tex_esc(cr_short)} & {n_cross_ok}/{n_cross} ({cr_opt}/{len(cr_rows)}) & --\\"
    )
    supplement_table(
        9, "Additional literal requirements and equivalent event orders in C3", "llcc",
        r"Check & Method & Successes & Median (s)", s9_lines,
        rf"The first {len(c3_ms)} rows count proofs on {len(st_grp[c3_ms[0]])} instances with extra implications. "
        r"Times charge 20~s per unproved run. The final row counts agreements across two realizations "
        r"of each of three formulas on three tasks. The three methods are CP-SAT-Conflict, HiGHS-MILP "
        r"and USN-Opt. Parentheses give proofs across individual runs.", sep=2.2,
    )

    # --- S10: Combinatorial audit & reference parity ---
    c0_win = [r for r in c0 if r["status"] == "WINDOW"]
    c0_cmp = [r for r in c0 if r["status"] == "COMPILED"]
    c0_win_ok = sum(1 for r in c0_win if r["matched"] == "True")
    c0_cmp_ok = sum(1 for r in c0_cmp if r["matched"] == "True")
    h210 = comb_audit["historical"]["audit210"]
    h246 = comb_audit["historical"]["audit246"]
    h210_ok = sum(1 for x in h210["ledger"] if x["matched"])
    h246_ok = sum(1 for x in h246["ledger"] if x["matched"])
    s10_rows = [
        (r"C0 window-mask / compile-digest matches", f"{c0_win_ok}/{len(c0_win)}, {c0_cmp_ok}/{len(c0_cmp)} ({comb_audit['c0_matches']}/{comb_audit['c0_rows']})"),
        ("C0 implementation counters checked", fmt_num(comb_audit["c0_shared_native_counters_checked"])),
        ("Returned selections checked for event feasibility", fmt_num(comb_audit["event_witnesses"])),
        ("Distinct pairs of registered case ID and selected set", fmt_num(comb_audit["distinct_event_witnesses"])),
        ("Event-level feasibility violations / objective errors", f"{count_val(comb_audit['event_violations'])} / {count_val(comb_audit['objective_reconstruction_errors'])}"),
        ("Groups compared across methods / solver families", f"{fmt_num(comb_audit['cross_solver_groups'])} / {fmt_num(comb_audit['independent_solver_family_groups'])}"),
        ("Cross-solver conflicts / oracle mismatches / run errors", f"{count_val(comb_audit['conflicts'])} / {count_val(comb_audit['oracle_mismatches'])} / {count_val(comb_audit['run_errors'])}"),
        ("Independently re-verified non-unary dual-window certificates", fmt_num(comb_audit["window_certificates"])),
        ("Reference matches on 210 and 246 inputs (3 methods each)", f"{h210_ok}/{h210['inputs']} \\,/\\, {h246_ok}/{h246['inputs']}"),
    ]
    supplement_table(
        10, "Verification of selection results against events and reference solutions", "lr",
        r"Check & Count", [rf"{a} & {b}\\" for a, b in s10_rows], sep=2.4,
    )

    # --- S11: Spatial S1 scaling & paired TG/USN ratios ---
    s1_lines = []
    for bk in ("CP", "HiGHS-MILP", "Z3"):
        for rg in ("R1", "R2", "R3"):
            sub = [r for r in s1 if r["backend"] == bk and r["regime"] == rg]
            def med_and_cov(m):
                by_c = defaultdict(list)
                for r in sub:
                    if r["method"] == m:
                        by_c[r["case_id"]].append((r["status"], float(r["seconds"]) if r["status"] in ("YES", "NO") else float(r["cap_s"])))
                cov = sum(1 for vs in by_c.values() if all(s in ("YES", "NO") for s, _ in vs))
                med_c = median([median([t for _, t in vs]) for vs in by_c.values()])
                return cov, len(by_c), med_c, by_c
            c_f, n_f, m_f, _ = med_and_cov("Full")
            c_t, n_t, m_t, d_t = med_and_cov("TG")
            c_u, n_u, m_u, d_u = med_and_cov("USN")
            capped_rats = [median([x[1] for x in d_t[k]]) / median([x[1] for x in d_u[k]]) for k in d_u]
            bk_disp = "CP-SAT" if bk == "CP" else bk
            s1_lines.append(f"{bk_disp} & {rg} & {c_f}/{n_f}\\,({fmt_s(m_f)}) & {c_t}/{n_t}\\,({fmt_s(m_t)}) & {c_u}/{n_u}\\,({fmt_s(m_u)}) & {median(capped_rats):.2f}$\\times$\\\\")
    supplement_table(
        11, "Strict coverage and paired completion times in S1", "llcccc",
        r"Solver & Regime & Full & TG & USN & TG/USN", s1_lines,
        r"Coverage requires a decision in all three calls per layout. Parentheses give median seconds "
        r"over 12 layouts after taking the median for each layout and charging 30~s for each unknown. "
        r"The last column gives the median of the paired time ratios. TG uses target-guarded contraction.", sep=4,
    )

    # --- S12: Spatial S2 coordinate encodings & backend model sizes ---
    s12_lines = []
    for bk in ("CP", "Z3"):
        bk_disp = "CP-SAT" if bk == "CP" else "Z3"
        for rg in ("R1", "R2", "R3", "R4", "R5", "ALL"):
            sub_p = [r for r in s2_p if r["backend"] == bk and (rg == "ALL" or r["regime"] == rg)]
            sub_m = [r for r in s2_m if r["backend"] == bk and (rg == "ALL" or r["regime"] == rg)]
            jd = [float(r["ratio"]) for r in sub_p if r["all_decided"] == "True"]
            all_r = [float(r["ratio"]) for r in sub_p]
            m_j, q1_j, q3_j = quant(jd)
            dvars = [int(r["delta_variables"]) for r in sub_m]
            s12_lines.append(f"{bk_disp} & {rg} & {len(jd)}/{len(sub_p)} & {m_j:.3f}\\,[{q1_j:.3f}, {q3_j:.3f}] & {median(all_r):.3f} & {median(dvars):+.1f}\\\\")
    positive = sum(int(r["explicit_macro_coordinate_variables"]) > 0 for r in s2_m)
    assert all(int(r["contact_macro_coordinate_variables"]) == 0 for r in s2_m)
    increases = {sum(int(r["delta_variables"]) > 0 for r in s2_m if r["backend"] == bk) for bk in ("CP", "Z3")}
    assert len(increases) == 1
    supplement_table(
        12, "Explicit coordinates and contact projection in S2", "llcccc",
        r"Solver & Regime & Both decided & Joint median [IQR] & All pairs & Median $\Delta$ vars", s12_lines,
        r"Divide the median time for explicit coordinates by that for contact projection on each input. "
        r"Joint medians and interquartile ranges (IQR) require all calls to decide both models. All-pair medians "
        r"charge 30~s per unknown. Projection removes two coordinates per full block, reducing positive "
        rf"counts to zero in {positive} of {len(s2_m)} pairs. The other {len(s2_m)-positive} already had zero. "
        rf"Total variables (contact minus explicit) increase in {next(iter(increases))}/{n_s2_inp} pairs per solver.", sep=3,
    )

    # --- S13: Spatial S3 sub-block ranks & mutual repairs ---
    s13_lines = []
    for rg, cohort in (("R4", "R4"), ("R4", "R4 native"), ("R5", "R5")):
        sub = [x for x in sp_json if x["regime"] == rg and (cohort == rg or x["case_id"] in common)]
        n_red = sum(1 for x in sub if int(x["subblock_rank"]) < int(x["whole_rank"]))
        z_sub = [x for x in sub if int(x["U"]) > 0 and int(x["q_full"]) == int(x["U"])]
        z_red = sum(1 for x in z_sub if int(x["subblock_rank"]) < int(x["whole_rank"]))
        wr_med = median([int(x["whole_rank"]) for x in sub])
        sr_med = median([int(x["subblock_rank"]) for x in sub])
        bad_pairs = sum(len(x["adjacent_disjoint_failed_pairs"]) if isinstance(x["adjacent_disjoint_failed_pairs"], list) else int(x["adjacent_disjoint_failed_pairs"]) for x in sub)
        mut_pairs = sum(len(x["mutual"]) if isinstance(x["mutual"], list) else int(x["mutual"]) for x in sub)
        zero_whole = f"{z_red}/{len(z_sub)}" if z_sub else "--"
        q_red = sum(int(x["q_subblock"]) < int(x["q_full"]) for x in sub)
        s13_lines.append(f"{cohort} & {len(sub)} & {wr_med:.1f} & {sr_med:.1f} & {n_red}/{len(sub)} & {q_red}/{len(sub)} & {zero_whole} & {mut_pairs}/{bad_pairs}\\\\")
    supplement_table(
        13, "Event ranks and mutual repair under sub-block contraction in S3", "lrrrrrrr",
        r"Layouts & Inputs & Whole & Partial & Fewer ranks & Lower $q$ & No whole & Repaired", s13_lines,
        r"Whole and Partial give median rank counts. Fewer ranks and Lower $q$ count layouts where sub-blocks reduce the rank count and the number of persistent placements, respectively. "
        r"No whole gives the fraction with fewer ranks among layouts with unstarted owners but no whole contraction. A dash means no such input. "
        r"Repaired pairs pass jointly among adjacent disjoint pairs that fail individually. "
        r"R4 includes each native layout and one copy scaled by $2^{80}$.", sep=2.8,
    )

    # --- S14: Spatial S3 commitment spectrum by regime and N ---
    s14_grp = defaultdict(list)
    for r in sp_csv:
        s14_grp[(r["regime"], int(r["n"]))].append(r)
    s14_lines = []
    s14_groups = sorted(s14_grp.items())
    s14_groups.append((("R5", "All"), [r for r in sp_csv if r["regime"] == "R5"]))
    for (rg, n_v), rs in s14_groups:
        qs = [f"{median([float(r[c]) for r in rs]):.1f}" for c in ("q_0", "q_1", "q_2", "q_4", "q_8", "q_16", "q_esn")]
        s14_lines.append(f"{rg} & {n_v} & {len(rs)} & " + " & ".join(qs) + r"\\")
    supplement_table(
        14, "Median persistent owner counts under precedence commitments in S3", "lrrrrrrrrr",
        r"Regime & $N$ & Inputs & $q_0$ & $q_1$ & $q_2$ & $q_4$ & $q_8$ & $q_{16}$ & $q_{\ESN}$",
        s14_lines,
        r"For a budget of $b$ edges, $q_b$ uses greedy additions and exact selection on each resulting order. "
        r"The final column gives the exact existential optimum. The last row pools all R5 layouts.", sep=4,
    )

    # --- S15: Spatial S3 primal-dual coverage & common 64-input comparison ---
    s15_lines = []
    for bk in ("CP", "Z3", "HiGHS-MILP"):
        bk_disp = "CP-SAT" if bk == "CP" else bk
        for m in s3_methods:
            sub = [r for r in s3 if r["backend"] == bk and r["method"] == m]
            if not sub:
                continue
            cnt = Counter(r["status"] for r in sub)
            by_c = defaultdict(list)
            by_c64 = defaultdict(list)
            for r in sub:
                by_c[r["case_id"]].append(r["status"])
                if r["case_id"] in common:
                    by_c64[r["case_id"]].append(r["status"])
            cov_all = sum(1 for v in by_c.values() if all(s in ("YES", "NO") for s in v))
            cov_64 = sum(1 for v in by_c64.values() if all(s in ("YES", "NO") for s in v))
            med_t = median(capped_spatial(r) for r in sub)
            r4, r5 = by_regime[f"{bk}_{m}"].values()
            s15_lines.append(f"{bk_disp} & {tex_esc(m)} & {len(sub)} & {cnt['YES']}/{cnt['NO']}/{cnt['UNKNOWN']} & {cov_all}/{len(by_c)} & {cov_64}/{len(by_c64)} & {r4[0]}/{r4[1]} & {r5[0]}/{r5[1]} & {fmt_s(med_t)}\\\\")
    supplement_table(
        15, "Decisions per call and per layout in S3", "llrrrrrrr",
        r"Solver & Method & Calls & Y/N/U & All & Shared & R4 & R5 & Med.\ (s)", s15_lines,
        r"Y/N/U counts yes, no and unknown calls. The next four columns count layouts decided in every "
        r"repeat, overall, on the 64 shared layouts and within each regime. HiGHS uses only native layouts. "
        r"Times are medians over calls, with 30~s for each unknown.", sep=2.5,
    )

    # --- S16: Standalone area screen & small BFS controls ---
    sa_by_r = defaultdict(Counter)
    # Use dual_area_cores.json standalone summary
    sa_list = cores.get("standalone", [])
    if isinstance(sa_list, list):
        for item in sa_list:
            st_val = item["standalone"]["status"] if isinstance(item.get("standalone"), dict) else item["status"]
            sa_by_r[item["regime"]][st_val] += 1
    elif isinstance(sa_list, dict):
        for cid, item in sa_list.items():
            sa_by_r[item["regime"]][item["status"]] += 1
    n_false_no_total = count_val(sp_audit["false_area_nos"])
    assert n_false_no_total == 0
    s16_lines = []
    for rg in ("R1", "R2", "R3", "R4", "R5", "audit"):
        c = sa_by_r[rg]
        tot = sum(c.values())
        if tot == 0:
            continue
        s16_lines.append(f"{rg} & {tot} & {c['NO']} & {c['RELAXED_FIT']} & {c.get('UNKNOWN', 0)} & {n_false_no_total}\\\\")
    cg = sp_audit["control_gate"]
    supplement_table(
        16, "Area screening on the base layouts", "lrrrrr",
        r"Cohort & Inputs & Area NO & Area fits & Unknown & False NO", s16_lines,
        rf"The independent 2~s area test covers {sp_audit['frozen_inputs']} inputs. Fitting the area alone "
        rf"does not establish feasibility. The audit cohort contains {cg['inputs']} small BFS controls. "
        rf"Across three solvers, three methods and two closure settings, {cg['runs']} control calls produced "
        rf"{cg['counts']['NO']} NO and {cg['counts']['YES']} YES decisions with {cg['bfs_disagreements']} "
        r"disagreements against BFS.", sep=4,
    )

    # --- S17: All 35 independently verified minimal area obstructions ---
    s17_lines = []
    short_seen = set()
    for item in sorted(cores["by_case"], key=lambda x: (x["regime"], x["case_id"])):
        cid = item["case_id"]
        short_cid = (
            cid.replace("e23_forced_co_residence_", "forced_")
               .replace("e23_fragmented_locked_", "frag_")
               .replace("scale1208925819614629174706176", "s2p80")
               .replace("scale1", "s1")
               .replace("random_handoff_", "handoff_")
               .replace("shipyard_", "ship_")
        )
        assert short_cid not in short_seen, f"Duplicate S17 short ID: {short_cid}"
        short_seen.add(short_cid)
        cap = int(item["capacity"])
        pk = int(item["whole"]["minimum_peak_area"])
        ex = pk - cap
        assert ex > 0
        max_del = max(int(sd["minimum_peak_area"]) for sd in item["each_single_deletion"])
        assert max_del <= cap
        n_id = int(item["whole"]["ideals"])
        def fmt_big(v: int) -> str:
            if v >= 2**160:
                quotient, remainder = divmod(v, 2**160)
                assert not remainder and short_cid.endswith("s2p80")
                return "$" + (str(quotient) if quotient > 1 else "") + "B$"
            if v >= 2**84:
                assert cid == "audit_big_0" and 0 <= v - 2**84 < 10
                return "$A+" + str(v - 2**84) + "$"
            return str(v)
        s17_lines.append(f"{item['regime']} & \\texttt{{{tex_esc(short_cid)}}} & {len(item['owners'])} & {fmt_big(pk)} & {fmt_big(cap)} & +{fmt_big(ex)} & {fmt_big(max_del)} & {fmt_num(n_id)}\\\\")
    supplement_table(
        17, "Inclusion-minimal area obstructions on base layouts", "llrrrrrr",
        r"Regime & Layout & $|M|$ & Peak & Capacity & Excess & Max del. & Ideals",
        s17_lines,
        r"Peak is the minimum peak area charged to $M$. Max del.\ is the largest such value after removing one "
        r"charge, with all events and precedences unchanged. For exact values put $A=2^{84}$ and $B=2^{160}$. "
        r"Suffixes s1 and s2p80 in R4 denote native dimensions and lengths scaled by $2^{80}$, respectively.", sep=3.1,
    )

    # --- S18: S4a bay widths and commitment budgets ---
    proof = read_csv(os.path.join(HERE, "widths", "thresholds.csv"))
    assert len(proof) == 14 and {r["base_id"] for r in proof} == {r["base_id"] for r in s4a}
    by_b = defaultdict(dict)
    for r in s4a:
        delta = int(r["delta_width"])
        assert delta not in by_b[r["base_id"]] and r["suite"] == "s4a" and float(r["cap_s"]) == 30
        by_b[r["base_id"]][delta] = r
    def s18_layout(name: str) -> str:
        for prefix, label in (
            ("shipyard", "Yard"),
            ("random_handoff", "Handoff"),
            ("e23_forced_co_residence", "Forced"),
            ("e23_fragmented_locked", "Split"),
        ):
            if name.startswith(prefix + "_n"):
                return label + " " + name[len(prefix) + 2:].replace("_scale1", "").replace("_tight", "").replace("_", "/")
        raise ValueError(name)
    zone_code = {"AREA_DEFICIT": "A", "GEOMETRIC_NO": "G", "FEASIBLE": "Y", "UNRESOLVED": "?"}
    s18_body = [
        r"\begin{table}[!htbp]",
        r"\caption{Timed width tests and baseline commitments in S4a}\label{tab:si-s18}",
        r"\centering\scriptsize",
        r"\setlength{\tabcolsep}{1.3pt}",
        r"\begin{tabular*}{\linewidth}{@{\extracolsep{\fill}}llr*{7}{c}rcc@{}}",
        r"\toprule",
        r"& & & \multicolumn{7}{c}{Width change $\Delta W$} & \multicolumn{2}{c}{Area} & Baseline\\",
        r"\cmidrule(lr){4-10}\cmidrule(lr){11-12}",
        r"Reg. & Layout & $A_0$ & $-2$ & $-1$ & $0$ & $+1$ & $+2$ & $+3$ & $+4$ & NO/YES & $\Delta A^\star$ & $q_0\to q_{16}\to q_{\ESN}$\\",
        r"\midrule",
    ]
    for i, r_order in enumerate(proof):
        bid = r_order["base_id"]
        if i in (2, 5, 8):
            s18_body.append(r"\addlinespace[2pt]")
        rows_b = by_b[bid]
        rs = [rows_b[dw] for dw in sorted(rows_b)]
        dws = sorted(rows_b)
        assert dws == list(range(dws[0], dws[0] + 6)) and set(dws) <= set(range(-2, 5))
        assert all(int(a["capacity"]) < int(b["capacity"]) for a, b in zip(rs, rs[1:]))
        assert all(r["confirmed_zone"] == r["zone"] and r["confirmed_decision"] == r["status"] for r in rs)
        base_r = rows_b[0]
        cap0 = int(base_r["capacity"])
        assert {r["regime"] for r in rs} == {base_r["regime"]}
        cells_dw = [zone_code[rows_b[j]["zone"]] if j in rows_b else "" for j in range(-2, 5)]
        max_no = max((int(r["capacity"]) for r in rs if zone_code[r["zone"]] in ("A", "G")), default=None)
        min_yes = min((int(r["capacity"]) for r in rs if zone_code[r["zone"]] == "Y"), default=None)
        if max_no is not None and min_yes is not None:
            assert max_no < min_yes
        da = int(rows_b[1]["capacity"]) - cap0
        change = f"$+{min_yes - cap0}$" if max_no and min_yes and min_yes - max_no == da else "--"
        counts = r"\to ".join(base_r[f"q_{n}"] for n in (0, 16, "esn"))
        s18_body.append(
            " & ".join([base_r["regime"], s18_layout(bid), str(cap0), *cells_dw, f"{max_no or '--'}/{min_yes or '--'}", change, "$" + counts + "$"]) + r"\\"
        )
    s18_body.extend([
        r"\bottomrule",
        r"\end{tabular*}\par",
        r"\smallskip",
        r"\begin{minipage}{\linewidth}\scriptsize\raggedright",
        r"A and G denote area and geometric rejection, Y a replayed schedule and a question mark an undecided call at 30~s. Blank cells were untested. NO/YES lists the greatest rejected and least feasible areas. Adjacent decisions determine the increase $\Delta A^\star$ above $A_0$. A dash means that the grid leaves a bound or threshold open. Counts $q$ use the original width. Table~\ref{tab:si-s23} adds the subsequent certificates.",
        r"\end{minipage}",
        r"\end{table}",
    ])
    write_tex(os.path.join(TAB_DIR, "si_S18.tex"), "\n".join(s18_body) + "\n")

    # --- S19: S4b hard-frontier 180 s diagnostics across all 4 N=80 seeds ---
    s19_lines = []
    for seed_tag in ("random_handoff_n80_s0", "random_handoff_n80_s1", "random_handoff_n80_s2", "random_handoff_n80_s3"):
        short_s = seed_tag.replace("random_handoff_", "")
        for bk in ("CP", "Z3", "HiGHS-MILP"):
            bk_disp = "CP-SAT" if bk == "CP" else bk
            cells = []
            for m in ("Full", "USN-Full", "USN-SubBlock", "USN-PrimalDual"):
                r = next(x for x in s4b if x["case_id"] == seed_tag and x["backend"] == bk and x["method"] == m)
                st = r["status"]
                sec = float(r["seconds"]) if st in ("YES", "NO") else float(r["cap_s"])
                display = f"{sec:.2f}" if seed_tag == s1_case else fmt_s(sec)
                cells.append(rf"{st}\,({display})" if st != "UNKNOWN" else rf"U\,({sec:g})")
            s19_lines.append(f"\\texttt{{{tex_esc(short_s)}}} & {bk_disp} & " + " & ".join(cells) + r"\\")
    for bk in backends:
        counts = [t5_nums[f"{bk}_{m}"]["30s"].split()[0] if t5_nums[f"{bk}_{m}"]["30s"] != "not reg." else "--"
                  for m in ("Full", "USN-Full", "USN-SubBlock", "USN-PrimalDual")]
        bk_disp = "CP-SAT" if bk == "CP" else bk
        s19_lines.append(rf"\texttt{{n80\_s1}} (30 s) & {bk_disp} & " + " & ".join(counts) + r"\\")
    s19_lines[-3] = r"\midrule " + s19_lines[-3]
    dual_calls = [r for r in s4b if r["dual_status"] == "NO"]
    area_times = [float(r["seconds"]) for r in dual_calls]
    ext_max = max(float(r["external_wall_s"]) for r in dual_calls)
    geometric = [r for r in s4b if r["case_id"] == s1_case]
    handoff = next(x["standalone"] for x in cores["standalone"] if x["case_id"] == s1_case)
    assert handoff["attained_peak"] == handoff["capacity"]
    supplement_table(
        19, r"Spatial decisions on the four $N=80$ handoff layouts", "llcccc",
        r"Layout & Solver & Full & USN-Full & USN-SubBlock & USN-PrimalDual", s19_lines,
        rf"The first {len(s4b)//4} rows show {len(s4b)} single runs at 180~s with internal seconds in parentheses. "
        rf"U denotes unknown. USN-PrimalDual rejects s0, s2 and s3 by area in {min(area_times):.3f}--{max(area_times):.3f}~s "
        rf"(external wall time below {int(ext_max*1000+1)/1000:.3f}~s). For s1 (model \texttt{{{sha_s1_short}\ldots}}), "
        rf"a release sequence attains capacity {handoff['capacity']}, yet {sum(r['status']=='NO' for r in geometric)}/{len(geometric)} "
        r"runs prove geometric infeasibility. The last three rows show S3 yes/no/unknown counts over three "
        r"30~s calls on that model. A dash marks an untested method.", sep=2,
    )

    # --- S20: Original-action replay and deadline checks ---
    preflight_log = os.path.join(SP_DIR, "logs", "preflight.log")
    if os.path.exists(preflight_log):
        preflight_txt = open(preflight_log).read()
        m_pre = re.search(r"Ran (\d+) tests in [\d.]+s\s+OK", preflight_txt)
        assert m_pre is not None, "Could not verify deadline unit tests from logs/preflight.log"
        n_pre_tests = int(m_pre.group(1))
    else:
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "test_dual_deadline.py"],
            cwd=SP_DIR,
            capture_output=True,
            text=True,
            check=True,
        )
        m_pre = re.search(r"Ran (\d+) tests in [\d.]+s\s+OK", proc.stderr + "\n" + proc.stdout)
        assert m_pre is not None, "Could not verify deadline unit tests via test_dual_deadline.py"
        n_pre_tests = int(m_pre.group(1))
    file_note = (
        r"Each positive call is checked on its original events and initial state. "
        r"The separate area checks do not count as timed solver calls. "
        r"Definitive answers are compared on identical layouts, including the width setting."
    )
    s20_rows = [
        (r"Base spatial inputs (incl.\ 39 BFS controls)", fmt_num(sp_audit["frozen_inputs"])),
        ("Standalone release-ideal area screen (base / S4a)", f"{sp_audit['frozen_inputs']} / {len(s4a)}"),
        ("Timed calls (controls + S1--S4b)", f"{fmt_num(n_sp_total)} ({fmt_num(n_sp_ctrl)} + {fmt_num(n_sp_matrix)})"),
        ("YES decisions independently replayed on original actions", fmt_num(sp_audit["audited_yes"])),
        ("Original physical actions replayed", fmt_num(sp_audit["replayed_actions"])),
        ("Original-action replay violations", str(count_val(sp_audit["replay_violations"]))),
        ("Conflicting decisions across methods or solvers", str(count_val(sp_audit["decision_conflicts"]))),
        ("False area NOs on known-feasible inputs", str(count_val(sp_audit["false_area_nos"]))),
        ("Independently verified minimal area obstructions (base)", str(sp_audit["frozen_area_cores"])),
        (r"Deadline regression suite (\texttt{test\_dual\_deadline.py})", f"{n_pre_tests}/{n_pre_tests} passed"),
    ]
    supplement_table(
        20, "Spatial checks and replay of original actions", "lr",
        r"Check & Result", [rf"{a} & {b}\\" for a, b in s20_rows],
        file_note, sep=4,
    )

    # Table S23 is independent of timed throughput and coverage.
    certificate_rows = []
    for r in proof:
        name = (r["base_id"].replace("e23_forced_co_residence", "Forced")
                .replace("e23_fragmented_locked", "Split").replace("random_handoff", "Handoff")
                .replace("shipyard", "Yard").replace("_scale1", "").replace("_tight", "")
                .replace("_n", " ").replace("_", "/"))
        edge = str(int(r["bay"])+1) + r["edge"][0].upper()
        w = int(r["base_width"])
        no = int(r["rejected_width"])
        yes = w + int(r["threshold"]) if r["threshold"] != "none" else None
        assert yes is None or yes == no+1 >= int(r["area_width"])
        proof_type = {"area": "Area", "joint": "Set", "repacking": "Shape", "two loads": "Loads"}[r["reason"]]
        count = r["actions"] or "--"
        if r["schedule"] == "post hoc":
            count += r"$^{*}$"
        certificate_rows.append(
            rf"{name} & {edge} & {w} & {r['peak']} & {r['area_width']} & {no} & {yes or '--'} & "
            rf"{proof_type} & {r['charges']} & {count}\\")
    manuscript_table(
        "si_S23", "si-s23", "Minimum widths under a single moving boundary",
        "lcrrrrrlrr", r"Layout & Edge & $W_0$ & $P$ & $W_A$ & NO & YES & Proof & $|M|$ & Steps",
        certificate_rows,
        r"The bay number starts at one. L and R designate its left and right edges. $W_0$ is the original "
        r"width, $P$ the full minimum peak area and $W_A$ the width bound from area and resident containment. "
        r"NO gives the last infeasible width and YES the first feasible width. A dash means that no width "
        r"works on the chosen edge. Proof and $|M|$ identify the rejection test and the "
        r"number charged. Steps count the original actions replayed at YES. A star marks a new schedule. "
        r"Only the original trials enter Table~\ref{tab:si-s18}.", sep=2.1,
    )
    summary["single_boundary_certificates"] = proof

    # Save machine-readable summary for prose verification
    summary["comb_audit"] = {
        "total_jobs": rec_comb_main + rec_comb_f5,
        "c0_matches": comb_audit["c0_matches"],
        "event_witnesses": comb_audit["event_witnesses"],
        "distinct_witnesses": comb_audit["distinct_event_witnesses"],
        "window_certs": comb_audit["window_certificates"],
    }
    summary["spatial_audit"] = {
        "timed_calls": n_sp_total,
        "control_calls": n_sp_ctrl,
        "matrix_calls": n_sp_matrix,
        "audited_yes": sp_audit["audited_yes"],
        "replayed_actions": sp_audit["replayed_actions"],
        "frozen_cores": sp_audit["frozen_area_cores"],
        "s4a_zones": dict(Counter(r["zone"] for r in s4a)),
    }
    with open(os.path.join(TAB_DIR, "anor_numbers.json"), "w") as f:
        json.dump(summary, f, indent=2)
    print("GENERATED 5 NUMERICAL MAIN TABLES + 23 SUPPLEMENT TABLES + anor_numbers.json SUCCESSFULLY!")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Verify the examples in the text, Table 3 and Figures 1, 2, 5, 7, 8 and 10 with Python 3.9+ (standard library).

Run python3 verify_examples.py [--root ARTIFACT_DIR] or call main(root).
The artifact directory contains combinatorial/ and spatial/. No solver is run.
"""

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from itertools import permutations, product
from pathlib import Path
from statistics import median


def check(actual, expected, label):
    """Keep checks active even when Python is run with -O."""
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, got {actual!r}")


def rows(path):
    with path.open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


def groups(records, *fields):
    result = defaultdict(list)
    for row in records:
        result[tuple(row[field] for field in fields)].append(row)
    return result


def extensions(owners, cross_edges):
    events = [kind + owner for owner in owners for kind in ("s", "c")]
    edges = [("s" + owner, "c" + owner) for owner in owners] + cross_edges
    orders = {}
    for order in permutations(events):
        pos = dict(zip(order, range(1, len(events) + 1)))
        if all(pos[u] < pos[v] for u, v in edges):
            orders[order] = pos
    return orders, edges


def placements(pos, edges, selected):
    """Enumerate block placements directly, without using the window tests.

    A consecutive block can be squeezed into one open unit gap inside its
    original span. All fixed events and span endpoints are at integers.
    Trying every block order within a shared gap therefore suffices. Scale
    time to give each block two distinct interior ticks, avoiding roundoff.
    """
    scale = 2 * len(selected) + 1
    gaps = [range(pos["s" + i], pos["c" + i]) for i in selected]
    for choices in product(*gaps):
        for order in permutations(zip(selected, choices)):
            times = {e: p * scale for e, p in pos.items()}
            for j, (i, gap) in enumerate(order):
                times["s" + i] = scale * gap + 2 * j + 1
                times["c" + i] = scale * gap + 2 * j + 2
            if all(times[u] < times[v] for u, v in edges):
                yield choices


def check_orders():
    orders, edges = extensions("PIT", [
        ("cP", "cI"), ("sI", "sT"), ("sP", "sT"), ("cP", "cT")
    ])
    check(len(orders), 13, "Three-chain linear extensions")
    good = ("sP", "sI", "cP", "sT", "cI", "cT")
    bad = ("sP", "sI", "sT", "cP", "cI", "cT")
    check(list(placements(orders[good], edges, "I")), [(3,)], "Figure 1 gap")
    check(list(placements(orders[bad], edges, "I")), [], "Swapped outside events")
    counts = Counter()
    for pos in orders.values():
        for selected in ("I", "PI", "IT"):
            feasible = any(placements(pos, edges, selected))
            counts[selected] += feasible
            if selected == "I":
                check(feasible, pos["cP"] < pos["sT"], f"I in {tuple(pos)}")
    check(counts, {"I": 9, "PI": 13, "IT": 13}, "Three-chain contractions")
    crossed, edges = extensions("AB", [("sA", "cB"), ("sB", "cA")])
    check(len(crossed), 4, "Crossed-entry extensions")
    joint = sum(any(placements(p, edges, "AB")) for p in crossed.values())
    check(joint, 0, "Crossed-entry conflict")
    variant, arcs = extensions("PIT", [("cP", "cI"), ("sI", "sT")])
    check(len(variant), 19, "Reduced three-chain order")
    for chosen, total in (("P",19), ("I",9), ("T",19), ("PI",15), ("IT",15), ("PT",19), ("PIT",18)):
        check(sum(any(placements(p, arcs, chosen)) for p in variant.values()), total, chosen)
    summary = ", ".join(f"{s} {n}/{len(orders)}" for s, n in counts.items())
    print(f"Figures 1-2: {summary}. Crossed pair {joint}/{len(crossed)}.")


def check_proofs(comb):
    # Each pair gives optimal runs and inputs with all three runs optimal.
    expected = {
        "USN-Opt": (75, 25), "USN-Opt-v2": (60, 20), "HiGHS-MILP": (51, 16),
        "CP-SAT-Conflict": (49, 16), "CP-SAT-LazyCut": (34, 11), "Z3-Rank": (33, 11),
    }
    c1 = [r for r in rows(comb / "c1_benchmark.csv")
          if r["u"] == "2000" and r["method"] in expected]
    by_case = groups(c1, "case")
    check(len(by_case), 25, "C1 inputs at u=2000")
    check({float(r["cap"]) for r in c1}, {20}, "C1 time limit")
    totals = {m: [] for m in expected}
    for (case,), runs in by_case.items():
        check(len({r["input_sha256"] for r in runs}), 1, f"C1 {case} input")
        for (method,), batch in groups(runs, "method").items():
            check(sorted(r["rep"] for r in batch), ["1", "2", "3"], f"C1 {case} {method}")
            totals[method].append(sum(r["status"] == "OPTIMAL" for r in batch))
    for method, values in totals.items():
        check(len(values), 25, f"C1 {method} inputs")
        check((sum(values), values.count(3)), expected[method], f"C1 {method} proofs")
        print(f"Table 3 C1 {method}: {sum(values)}/75 runs, {values.count(3)}/25 inputs")

    # Match controls by generation parameters, not by their different case names.
    plain = {"USN-Opt": 86, "USN-Opt-v2": 53, "HiGHS-MILP": 100,
             "CP-SAT-Conflict": 100, "Z3-Rank": 100, "-conflict_horn_fp": 85}
    c3 = [r for r in rows(comb / "c3_dichotomy.csv")
          if r["suite"] == "c3" and r["track"] == "compiled" and r["task"] == "max"
          and r["kind"] in ("plain", "unary")]
    pairs = groups(c3, "v", "ratio", "seed")
    check(len(pairs), 100, "C3 parameter triples")
    check({float(r["cap"]) for r in c3}, {20}, "C3 time limit")
    grid = product((10, 15, 20, 25, 30), (3.0, 4.0, 4.26, 4.8))
    check(Counter((int(v), float(r)) for v, r, _ in pairs),
          {cell: 5 for cell in grid}, "C3 seeds per size and ratio")
    cells = Counter(product(plain, ("plain", "unary")))
    proofs = Counter()
    for key, runs in pairs.items():
        check(Counter((r["method"], r["kind"]) for r in runs), cells, f"C3 {key}")
        for (kind,), batch in groups(runs, "kind").items():
            check(len({r["input_sha256"] for r in batch}), 1, f"C3 {key} {kind} input")
        proofs.update((r["method"], r["kind"]) for r in runs if r["status"] == "OPTIMAL")
    for method, count in plain.items():
        result = proofs[method, "plain"], proofs[method, "unary"]
        check(result, (count, 100), f"C3 {method} compiled max")
        print(f"Table 3 C3 {method}: plain {result[0]}/100, unary {result[1]}/100")


def check_fallback(spatial):
    records = groups(rows(spatial / "s3_primal_dual_r4_r5.csv"), "case_id", "backend", "method")
    for case, q in (("random_handoff_n40_s2", 28), ("random_handoff_n60_s1", 39)):
        runs = records[case, "CP", "USN-PrimalDual"]
        check(sorted(r["rep"] for r in runs), ["0", "1", "2"], f"S3 {case} replicates")
        for r in runs:
            rep = r["rep"]
            name = f"{case}__{rep}__USN-PrimalDual__CP__1.json"
            raw = json.loads((spatial / "rows" / "s3" / name).read_text(encoding="utf-8"))
            for key in ("case_id", "rep", "method", "backend", "model_sha256", "audit_events"):
                check(str(raw[key]), r[key], f"{name} {key}")
            stages = [[stage["kind"], stage["status"]] for stage in raw["stages"]]
            check(stages, [["primal", "NO"], ["exact", "YES"]], name)
            check(json.loads(r["stage_outcomes"]), stages, f"{name} ledger")
            check((raw["q"], raw["status"], raw["audited"]), (q, "YES", True), name)
            check((int(r["q"]), r["status"], r["audited"]), (q, "YES", "True"), name)
        print(f"Figure 7 CP {case}, q={q}: probe NO, original YES, audited 3/3")


def check_scaling(spatial):
    backends = ("CP", "HiGHS-MILP", "Z3")
    # Median q pair, printed median time ratios and cases with any TG timeout.
    targets = {
        "R1": ((89, 1), (7.66, 37.46, 49.90), (0, 5, 6)),
        "R2": ((59.5, 2), (7.85, 33.91, 11.98), (1, 5, 3)),
        "R3": ((5, 3), (1.09, 1.11, 1.16), (0, 0, 0)),
    }
    data = [r for r in rows(spatial / "s1_scaling.csv") if r["method"] in ("TG", "USN")]
    cases = groups(data, "regime", "case_id")
    check(len(cases), 36, "S1 layouts")
    q_values, ratios, timeouts = defaultdict(list), defaultdict(list), Counter()
    for (regime, case), runs in cases.items():
        check(len({r["model_sha256"] for r in runs}), 1, f"S1 {case} model")
        check(len(runs), 18, f"S1 {case} TG and USN runs")
        for method in ("TG", "USN"):
            q = {int(r["q"]) for r in runs if r["method"] == method}
            check(len(q), 1, f"S1 {case} {method} q across runs and backends")
            q_values[regime, method].append(q.pop())
        batches = groups(runs, "backend", "method")
        for backend in backends:
            costs = {}
            for method in ("TG", "USN"):
                batch = batches[backend, method]
                label = f"S1 {case} {backend} {method}"
                check(sorted(r["rep"] for r in batch), ["0", "1", "2"], label)
                capped = []
                for r in batch:
                    seconds, cap = float(r["seconds"]), float(r["cap_s"])
                    check(cap, 30, f"{label} cap")
                    check(math.isfinite(seconds) and seconds > 0, True, f"{label} time")
                    check(r["status"] in ("YES", "NO", "UNKNOWN"), True, f"{label} status")
                    capped.append(cap if r["status"] == "UNKNOWN" else min(seconds, cap))
                costs[method] = median(capped)
                if any(r["status"] == "UNKNOWN" for r in batch):
                    check(method, "TG", f"{label} timeout")
                    timeouts[regime, backend] += 1
            ratios[regime, backend].append(costs["TG"] / costs["USN"])
    for regime, (expected_q, expected_ratios, expected_timeouts) in targets.items():
        pair = tuple(median(q_values[regime, m]) for m in ("TG", "USN"))
        check(pair, expected_q, f"S1 {regime} q")
        for backend, target, unknown in zip(backends, expected_ratios, expected_timeouts):
            values = ratios[regime, backend]
            check(len(values), 12, f"S1 {regime} {backend} matched inputs")
            check(round(median(values), 2), target, f"S1 {regime} {backend} median ratio")
            check(timeouts[regime, backend], unknown, f"S1 {regime} {backend} TG timeouts")
        summary = ", ".join(f"{b} {median(ratios[regime, b]):.2f}" for b in backends)
        print(f"Figure 8 {regime}: median q {pair[0]:g} -> {pair[1]:g}, TG/USN {summary}")


def check_widths(spatial):
    by_layout = groups(rows(spatial / "s4_capacity_sensitivity.csv"), "base_id")
    check(len(by_layout), 14, "S4a layouts")
    zones = {("NO", "NO"): "AREA_DEFICIT", ("NO", "RELAXED_FIT"): "GEOMETRIC_NO",
             ("YES", "RELAXED_FIT"): "FEASIBLE", ("UNKNOWN", "RELAXED_FIT"): "UNRESOLVED"}
    budgets = ("q_0", "q_1", "q_2", "q_4", "q_8", "q_16", "q_esn")
    counts, exact, bounds, changes = Counter(), {}, {}, {}
    for (base,), runs in by_layout.items():
        first = -1 if base == "random_handoff_n60_s0" else -2
        check(sorted(int(r["delta_width"]) for r in runs), list(range(first, first + 6)), base)
        check(len({(r["bay_index"], r["moved_edge"]) for r in runs}), 1, f"{base} moved edge")
        grid = {int(r["delta_width"]): r for r in runs}
        for width, r in grid.items():
            zone = zones[r["status"], r["area_status"]]
            check((r["zone"], r["confirmed_zone"]), (zone, zone), r["case_id"])
            check(r["confirmed_decision"], r["status"], r["case_id"])
            if zone == "FEASIBLE":
                check(r["audited"], "True", r["case_id"])
            counts[zone] += 1
            changed = tuple(k for k in budgets if int(r[k]) != int(grid[0][k]))
            if changed:
                changes[base, width] = changed
        # An unresolved intermediate cell cannot certify an infeasible width.
        no = [w for w, r in grid.items() if r["status"] == "NO"]
        yes = [w for w, r in grid.items() if r["status"] == "YES"]
        check(bool(no or yes), True, f"{base} has a one-sided or stronger bound")
        if no and yes:
            lower, upper = max(no) + 1, min(yes)
            check(lower <= upper, True, f"{base} monotonicity")
            if lower == upper:
                area = int(grid[upper]["capacity"]) - int(grid[0]["capacity"])
                exact[base] = (upper, area, grid[upper - 1]["zone"])
            else:
                bounds[base] = (lower, upper)
    check(counts, Counter(AREA_DEFICIT=35, GEOMETRIC_NO=14, FEASIBLE=28, UNRESOLVED=7),
          "S4a tested cells")
    check(exact, {
        "shipyard_n60_tight": (1, 3, "AREA_DEFICIT"),
        "shipyard_n100_tight": (1, 3, "AREA_DEFICIT"),
        "e23_forced_co_residence_n12_r0_scale1": (3, 24, "AREA_DEFICIT"),
        "e23_fragmented_locked_n6_r0_scale1": (3, 24, "GEOMETRIC_NO"),
        "e23_fragmented_locked_n12_r0_scale1": (3, 24, "GEOMETRIC_NO"),
    }, "S4a exact thresholds (width, added area, preceding zone)")
    check(bounds, {"random_handoff_n80_s0": (1, 3)}, "S4a two-sided bounds")
    check(changes, {("random_handoff_n80_s0", -2): budgets[:-1]}, "S4a q changes vs baseline")
    for base, (width, area, _) in sorted(exact.items()):
        print(f"Figure 10, timed grid {base}: threshold +{width}, area +{area}")
    for base, (lo, hi) in bounds.items():
        print(f"Figure 10, timed grid {base}: threshold in [{lo}, {hi}].")
    print(f"Figure 10, timed one-sided bounds: {len(by_layout) - len(exact) - len(bounds)}")
    print("Figure 10 q: baseline and +1 agree for 14/14 layouts at 0,1,2,4,8,16 and ESN.")
    print("Across all widths, only random_handoff_n80_s0 at -2 differs (finite budgets).")


def exact_signed_rank(values):
    """Enumerate equiprobable signs on nonzero differences using doubled midranks."""
    v = [x for x in values if x]
    ordered = sorted(map(abs, v))
    ranks = [1 + ordered.index(abs(x)) + len(v) - ordered[::-1].index(abs(x)) for x in v]
    observed = abs(sum(r if x > 0 else -r for x, r in zip(v, ranks)))
    sums = [0]
    for r in ranks:
        sums = [y for x in sums for y in (x - r, x + r)]
    return sum(abs(x) >= observed for x in sums) / len(sums)


def check_ablation(comb):
    trials = list(rows(comb / "c2_ablation.csv"))
    check(len(trials), 540, "C2 calls")
    records = json.loads((comb / "formal_anor_stats.json").read_text())["ablation"]
    reports = {(r["family"], r["alternative"]): r for r in records}
    check(len(reports), 16, "C2 comparisons")
    for (family,), obs in groups(trials, "family").items():
        t = {}
        for key, batch in groups(obs, "case", "method").items():
            check(len({v["rep"] for v in batch}), 3, str(key))
            t[key] = median(min(float(v["wall_s"]), float(v["cap"]))
                            if v["status"] == "OPTIMAL" else float(v["cap"]) for v in batch)
        cases = sorted({v["case"] for v in obs})
        methods = {v["method"] for v in obs} - {"USN-Opt"}
        check(len(methods), 8, family)
        tests = []
        for m in methods:
            pairs = [(t[c, "USN-Opt"], t[c, m]) for c in cases]
            p = exact_signed_rank([b - a for a, b in pairs])
            r = reports[family, m]
            check(r["p"], p, m)
            check(r["median_ratio"], median(b / a for a, b in pairs), m)
            tests.append((p, m))
        adjusted = 0
        for i, (p, m) in enumerate(sorted(tests)):
            adjusted = max(adjusted, min(1, p * (len(tests) - i)))
            check(reports[family, m]["holm_p"], adjusted, m)
        print(f"Figure 5 {family}: {len(cases)} paired inputs and {len(tests)} Holm tests")


def main(root):
    """Check the artifact at root, raising on any discrepancy."""
    root = Path(root)
    check_orders()
    check_proofs(root / "combinatorial")
    check_ablation(root / "combinatorial")
    check_fallback(root / "spatial")
    check_scaling(root / "spatial")
    check_widths(root / "spatial")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent,
                        help="artifact directory (default: this script's directory)")
    try:
        main(parser.parse_args().root)
    except (OSError, KeyError, ValueError, csv.Error) as error:
        parser.exit(1, f"Verification failed: {error}\n")

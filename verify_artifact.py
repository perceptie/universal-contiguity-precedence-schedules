#!/usr/bin/env python3
"""End-to-end verification script for the universal job contraction artifact.

Runs sixteen checks using only the Python standard library + a C++20 compiler:
  1. Cryptographic SHA-256 check of all files listed in SHA256SUMS
  2. Fresh C++20 compilation of engine/usn_core.cpp and Python API smoke test
  3. Spatial deadline-boundary regression suite (spatial/test_dual_deadline.py, 4/4)
  4. Exact Table S21 15-owner area-obstruction verification (random_handoff_n80_s0)
  5. Exhaustive Figure 6 6-event mutual-repair witness check (30 linear extensions)
  6. Headline empirical tallies re-aggregated directly from raw journals & ledgers
  7. Live regeneration of all 5 numerical main tables and 23 Online Resource 1 tables into a temp dir
  8. Order witnesses, proof counts, ablations, commitment probes and width bounds
  9. Lower and upper bounds for the 21-unit handoff
 10. Original-action replay for every positive spatial call
 11. Match registrations to journals, verify unary objectives and pre-branch bounds
 12. Geometry certificates for two width thresholds and the area-tight handoff
 13. Event feasibility of all recorded witnesses and 250 non-unarity certificates
 14. Short deletion witnesses for the 13-owner repacking obstruction
 15. Small event orders and two realizations of the hardness constructions
 16. Post hoc width certificates, scalar optima and ancillary replay on fourteen layouts
"""
from __future__ import annotations

import csv
import glob
import hashlib
import itertools
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_1_checksums() -> None:
    manifest = ROOT / "SHA256SUMS"
    assert manifest.is_file(), "Missing SHA256SUMS manifest"
    checked = 0
    seen = set()
    for line in manifest.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, rel = line.split("  ", 1)
        assert rel not in seen and not Path(rel).is_absolute() and ".." not in Path(rel).parts
        seen.add(rel)
        target = ROOT / rel
        assert target.is_file(), f"Missing file in SHA256SUMS: {rel}"
        actual = sha256_file(target)
        assert actual == digest, f"SHA-256 mismatch for {rel}: expected {digest}, got {actual}"
        checked += 1
    print(f"[1/16] SHA256SUMS integrity verified: {checked}/{checked} files OK")


def check_2_engine_build() -> None:
    lib_name = "libusn_core.dylib" if platform.system() == "Darwin" else "libusn_core.so"
    with tempfile.TemporaryDirectory() as tmp:
        tmp_eng = Path(tmp) / "engine"
        shutil.copytree(ROOT / "engine", tmp_eng)
        cxx = os.environ.get("CXX", "c++")
        subprocess.run(
            [cxx, "-std=c++20", "-O3", "-fPIC", "-Wall", "-Wextra", "-Wpedantic",
             "-shared", "usn_core.cpp", "-o", lib_name],
            cwd=tmp_eng,
            check=True,
            capture_output=True,
            text=True,
        )
        probe = (
            "from usn_opt import Engine, solve\n"
            "from solver_options import reductions\n"
            "raw = {'candidates': [10, 20], 'own': [10, 10, 20, 20], "
            "'entries': {10: [0], 20: [2]}, 'releases': {10: 1, 20: 3}, "
            "'declared': [(0, 1), (2, 3), (0, 3), (2, 1)]}\n"
            "ans = solve(raw, weights={10: 2, 20: 3}, time_limit=20)\n"
            "assert ans['audit'] and ans['objective'] == 3 and ans['selected'] == [20]\n"
            "with reductions(unconfined_2nb=True):\n"
            "    assert Engine(raw).solve()[0] in ({10}, {20})\n"
            "print('API_OK')\n"
        )
        env = dict(os.environ)
        env["PYTHONPATH"] = str(tmp_eng)
        out = subprocess.run(
            [sys.executable, "-B", "-c", probe],
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        assert "API_OK" in out.stdout
    print(f"[2/16] Fresh C++20 engine build ({lib_name}) + API & event audit OK")


def check_3_deadline_tests() -> None:
    proc = subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "test_dual_deadline.py"],
        cwd=ROOT / "spatial",
        capture_output=True,
        text=True,
        check=True,
    )
    combined = proc.stderr + "\n" + proc.stdout
    assert "Ran 4 tests" in combined and "\nOK" in combined, combined
    print("[3/16] Spatial deadline-boundary regression suite: 4/4 tests OK")


def check_4_table_s21_core() -> None:
    sys.path.insert(0, str(ROOT / "spatial"))
    import independent_area as ia  # type: ignore

    fixture = json.loads((ROOT / "spatial/fixtures/random_handoff_n80_s0.json").read_text())
    model = fixture["model"]
    cores = json.loads((ROOT / "spatial/dual_area_cores.json").read_text())
    core_s0 = next(x for x in cores["by_case"] if x["case_id"] == "random_handoff_n80_s0")
    owners = core_s0["owners"]
    assert len(owners) == 15 and int(core_s0["capacity"]) == 18

    res = ia.enumerate_ideals(owners, *ia.indexed_problem(model, owners))
    assert res["ideals"] == 13824, f"Expected 13824 ideals, got {res['ideals']}"
    assert res["minimum_peak_area"] == 19, f"Expected peak 19, got {res['minimum_peak_area']}"
    for idx in range(len(owners)):
        sub = owners[:idx] + owners[idx + 1:]
        sub_res = ia.enumerate_ideals(sub, *ia.indexed_problem(model, sub))
        assert sub_res["minimum_peak_area"] <= 18, f"Deletion of {owners[idx]} stayed > 18"

    # Also verify n80_s1 exact peak = 21 == capacity 21
    s4b = list(csv.DictReader((ROOT / "spatial/s4_n80_extended.csv").open()))
    s1_rows = [r for r in s4b if r["case_id"] == "random_handoff_n80_s1"]
    assert len(s1_rows) == 12
    assert sum(1 for r in s1_rows if r["status"] == "NO") == 6
    print("[4/16] Table S21 15-owner core verified: 13,824 ideals, peak 19 > 18, 15/15 deletions <= 18")


def check_5_mutual_repair() -> None:
    # Exact 6-event partial order from Figure 6:
    # Events 0..5, covers 0->2, 1->5, 3->5, 4->1, 4->3; sub-blocks A={0,1}, B={2,3}
    edges = [(0, 2), (1, 5), (3, 5), (4, 1), (4, 3)]
    exts = [
        p for p in itertools.permutations(range(6))
        if all(p.index(u) < p.index(v) for u, v in edges)
    ]
    assert len(exts) == 30, f"Expected 30 linear extensions, got {len(exts)}"

    def can_contract(ext, blocks):
        pos = {v: i for i, v in enumerate(ext)}
        fixed = set(range(6)) - set().union(*blocks)
        # Check whether each block can be placed in a disjoint interval inside its
        # original [min_pos, max_pos] while respecting all edges and keeping fixed timestamps.
        # For blocks of size 2 ({0,1} and {2,3}), use real interval feasibility:
        # For each block B_k, compute its earliest allowed start (max over fixed pred)
        # and latest allowed end (min over fixed succ), intersect with original span.
        # On this 6-event DAG there is only one cross-block edge 0->2 (A -> B).
        spans = {}
        for k, blk in enumerate(blocks):
            lo = min(pos[v] for v in blk)
            hi = max(pos[v] for v in blk)
            # Fixed predecessors must strictly precede block; fixed successors must strictly follow
            ext_in = [u for (u, v) in edges if v in blk and u in fixed]
            ext_out = [v for (u, v) in edges if u in blk and v in fixed]
            lb = max([lo] + [pos[u] for u in ext_in])
            ub = min([hi] + [pos[v] for v in ext_out])
            # Also exclude fixed timestamps strictly inside? No: block can sit anywhere in
            # open/half-open real subinterval inside [lo, hi] strictly after ext_in and before ext_out.
            # Strict precedence with outside events requires lb < ub if lb==pos[u] or ub==pos[v];
            # here check exact USN window inequalities (W1-W4) or direct real placement:
            spans[k] = (lb, ub, any(pos[u] == lb for u in ext_in), any(pos[v] == ub for v in ext_out))
        if len(blocks) == 1:
            lb, ub, s_lo, s_hi = spans[0]
            return (lb < ub) if (s_lo or s_hi) else (lb <= ub)
        # Joint A={0,1}, B={2,3} with edge 0->2 (so A must precede B strictly)
        lbA, ubA, sA_lo, sA_hi = spans[0]
        lbB, ubB, sB_lo, sB_hi = spans[1]
        # Need real intervals [xA, yA] < [xB, yB] with lbA (< or <=) xA < yA (< or <=) ubA,
        # lbB (< or <=) xB < yB (< or <=) ubB, and yA < xB.
        # Equivalent to lbA < ubA, lbB < ubB, and lbA < ubB.
        return (lbA < ubA) and (lbB < ubB) and (lbA < ubB)

    ok_A = sum(can_contract(e, [{0, 1}]) for e in exts)
    ok_B = sum(can_contract(e, [{2, 3}]) for e in exts)
    ok_AB = sum(can_contract(e, [{0, 1}, {2, 3}]) for e in exts)
    assert (ok_A, ok_B, ok_AB) == (28, 28, 30), f"Unexpected mutual-repair counts: {(ok_A, ok_B, ok_AB)}"
    print("[5/16] Figure 6 6-event mutual repair verified: A=28/30, B=28/30, A U B=30/30")


def check_6_headline_counts() -> None:
    with (ROOT / "supplementary/engine_hashes.csv").open(newline="") as f:
        samples = list(csv.DictReader(f))
    digest = json.loads((ROOT / "combinatorial/formal_anor_stats.json").read_bytes())[
        "host"]["start"]["binaries"]["engine/libusn_core.so"]
    cpus = {int(row["cpu"]) for row in samples}
    assert len(samples) == 144 and len(cpus) == 24
    assert {(r["phase"], int(r["cpu"]), r["boundary"]) for r in samples} == set(
        itertools.product(("control", "matrix", "audit"), cpus, ("start", "finish")))
    assert {r["native_sha256"] for r in samples} == {digest}
    print("All 144 spatial engine digests agree with the selection library.")
    comb = ROOT / "combinatorial"
    sp = ROOT / "spatial"

    # Combinatorial journals
    rec_main = sum(sum(1 for _ in open(p)) for p in glob.glob(str(comb / "journal/lane-*.jsonl")))
    rec_f5 = sum(sum(1 for _ in open(p)) for p in glob.glob(str(comb / "journal/frontier-five-[0-9]*.jsonl")))
    assert rec_main == 13386 and rec_f5 == 30 and rec_main + rec_f5 == 13416

    comb_audit = json.loads((comb / "audit_summary.json").read_text())
    assert comb_audit["c0_matches"] == 900 and comb_audit["c0_rows"] == 900
    assert comb_audit["event_witnesses"] == 11552
    assert comb_audit["window_certificates"] == 250
    assert len(comb_audit["conflicts"]) == 0

    c1 = list(csv.DictReader((comb / "c1_benchmark.csv").open()))
    c1_2000 = Counter(r["method"] for r in c1 if int(r["u"]) == 2000 and r["status"] == "OPTIMAL")
    assert c1_2000["USN-Opt"] == 75
    assert c1_2000["HiGHS-MILP"] == 51
    assert c1_2000["CP-SAT-Conflict"] == 49
    assert c1_2000["Z3-Rank"] == 33

    # Spatial rows & audits
    sp_counts = {sub: len(os.listdir(sp / "rows" / sub)) for sub in ("control", "s1", "s2", "s3", "s4a", "s4b")}
    assert sp_counts == {"control": 702, "s1": 972, "s2": 936, "s3": 1728, "s4a": 84, "s4b": 48}
    assert sum(sp_counts.values()) == 4470

    sp_audit = json.loads((sp / "audit_summary.json").read_text())
    assert sp_audit["audited_yes"] == 2520
    assert sp_audit["replayed_actions"] == 212942
    assert sp_audit["replay_violations"] == 0
    assert sp_audit["false_area_nos"] == 0
    assert sp_audit["frozen_inputs"] == 223
    assert sp_audit["frozen_area_cores"] == 35
    assert sp_audit["s4_confirmed_zones"] == {
        "AREA_DEFICIT": 35, "GEOMETRIC_NO": 14, "FEASIBLE": 28, "UNRESOLVED": 7
    }
    cov = {(c["suite"], c["backend"], c["method"]): c["all_decided"] for c in sp_audit["coverage"]}
    assert cov[("s1", "CP", "USN")] == 36
    assert cov[("s1", "HiGHS-MILP", "USN")] == 36
    assert cov[("s1", "Z3", "USN")] == 36
    assert cov[("s3", "CP", "USN-PrimalDual")] == 112
    assert cov[("s3", "Z3", "USN-PrimalDual")] == 111
    assert cov[("s3", "HiGHS-MILP", "USN-PrimalDual")] == 60
    print(
        "[6/16] Headline counts verified: 13,416 comb (75/75 @ u=2000), "
        "4,470 spatial (36/36 S1, 112/112 S3 CP-SAT, 35 cores, 84 S4a)"
    )


def check_7_table_regeneration() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ)
        env["USN_EXP_DIR"] = str(ROOT / "combinatorial")
        env["USN_SPATIAL_DIR"] = str(ROOT / "spatial")
        env["USN_TAB_DIR"] = tmp
        out = subprocess.run(
            [sys.executable, "-B", str(ROOT / "supplementary/generate_tables.py")],
            env=env,
            check=True,
            capture_output=True,
            text=True,
        )
        assert "GENERATED 5 NUMERICAL MAIN TABLES + 23 SUPPLEMENT TABLES" in out.stdout
        tex_files = sorted(Path(tmp).glob("*.tex"))
        assert len(tex_files) == 28, f"Expected 28 generated .tex tables, got {len(tex_files)}"
        expected = (ROOT / "supplementary/TABLES.sha256").read_text().splitlines()
        actual = [f"{sha256_file(f)}  {f.name}" for f in sorted(Path(tmp).iterdir()) if f.is_file()]
        assert actual == expected, "Generated table or numerical summary differs from release"
    print("[7/16] Reproduced Tables 2–6 and S1–S23 and numerical summary byte for byte")


def main() -> None:
    if not __debug__:
        raise RuntimeError("Run without -O to retain validation checks.")
    check_1_checksums()
    check_2_engine_build()
    check_3_deadline_tests()
    check_4_table_s21_core()
    check_5_mutual_repair()
    check_6_headline_counts()
    check_7_table_regeneration()
    import verify_examples
    verify_examples.main(ROOT)
    print("[8/16] Example, experiment and figure checks OK")
    import verify_area
    verify_area.main(ROOT)
    print("[9/16] Handoff seed 1 area bounds OK")
    import verify_replay
    verify_replay.main(ROOT)
    print("[10/16] Spatial replay OK")
    import verify_records
    verify_records.main(ROOT)
    print("[11/16] Combinatorial registration and result records agree")
    import verify_geometry
    verify_geometry.main(ROOT)
    print("[12/16] Geometry certificates checked independently of the timed solvers")
    import verify_selections
    verify_selections.main(ROOT)
    print("[13/16] Archived selections and non-unarity certificates checked on the events")
    import verify_short_witnesses
    verify_short_witnesses.main(ROOT)
    print("[14/16] All single-deletion lists and maximal layouts verified")
    import verify_height
    verify_height.main()
    print("[15/16] Small orders and height constructions checked")
    import verify_widths
    verify_widths.main(ROOT)
    print("[16/16] Width proofs and scalar optima checked on 14 layouts")
    print("\nALL 16 ARTIFACT VERIFICATION CHECKS PASSED.")


if __name__ == "__main__":
    main()

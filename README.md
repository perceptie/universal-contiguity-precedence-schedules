# Universal Contiguity in Precedence-Constrained Schedules

Official code, benchmark suites, raw trial records, figure scripts, verification artifact, and Online Resource 1 accompanying:

> **Universal Contiguity in Precedence-Constrained Schedules: Complexity Tiers, Exact Selection, and Primal--Dual Locked Spatial Completion**  
> Zixi Wang and Weimin Wu  
> *State Key Laboratory of Industrial Control Technology, Institute of Cyber-Systems and Control, College of Control Science and Engineering, Zhejiang University, Hangzhou 310027, China*

---

## Overview

In heavy assembly yards such as shipbuilding, each hull block occupies a locked axis-aligned floor footprint from its entry event until physical release. **Universal residence-shrinking normalization ($\mathrm{USN}$)** certifies—prior to solving the downstream spatial completion problem—which subset of unstarted owners can be contracted into contiguous macro-events across *every* linear extension of the remaining precedence partial order while all external timestamps remain fixed.

This companion repository contains:

1. **`engine/`** — Unified C++20 implementation of `USN-Opt` (word-parallel SCC-condensed screening, intersection-pruned width-two dual-Horn compilation, gated Nemhauser--Trotter persistency, dependency-aware branch-and-reduce, and residual-core hooks), C header (`usn_opt.h`), and Python bindings (`usn_opt.py`, `compiled.py`, `solver_options.py`, `verification.py`).
2. **`combinatorial/`** — Track I benchmark suites **C0–C3** (13,416 runs across 613 frozen gzipped inputs, 27 per-lane JSONL raw journals, `USN-Opt`, earlier branch-and-reduce baseline `USN-Opt-v2`, `HiGHS-MILP`, `CP-SAT`, and `Z3`, plus audited CSV/JSON summaries and dual-window certificates).
3. **`spatial/`** — Track II locked spatial completion suites **S1–S4b** and BFS control gate (4,470 distinct timed completion calls across 223 frozen shipyard-inspired inputs + 84 S4a bay-width sensitivity variants, MILP/CP/SMT encoders, contact projection, convex sub-block lifting, exact arbitrary-precision release-ideal area-obstruction DP `peak_area.cpp` and `independent_area.py`, 35 verified minimal area cores, 421 independent check files, and all 4,470 raw per-call JSON records).
4. **`figures/`** — Publication vector figures (`fig01`–`fig09`, `.pdf` and `.svg`), editable PowerPoint sources (`fig02_architecture.pptx`, `fig03_theory_mechanisms.pptx`), Blender 3D bay-state script and renders for Fig. 1, and reproducible Matplotlib scripts (`draw_anor_comb.py`, `draw_anor_spatial.py`).
5. **`supplementary/`** — **Online Resource 1 (`ESM_1.pdf`, Tables S1–S20)** and `generate_tables.py`, which regenerates all 5 main tables and all 20 supplementary tables directly from the raw records in `combinatorial/` and `spatial/`.
6. **`verify_artifact.py`** & **`SHA256SUMS`** — One-command end-to-end cryptographic and mathematical verification of the artifact.

---

## Quick Verification

Prerequisites: Python 3.10+ and a C++20 compiler (`g++` or `clang++`). (Full benchmark re-execution additionally uses `ortools` for CP-SAT / HiGHS-MILP, `z3-solver`, `numpy`, and `matplotlib`.)

```bash
python3 -B verify_artifact.py
```

`verify_artifact.py` performs seven live checks in a few seconds:

1. **Cryptographic integrity:** Verifies every file listed in `SHA256SUMS`.
2. **C++20 `USN-Opt` compilation & API check:** Compiles `engine/usn_core.cpp` fresh into a temporary shared library and runs the documented exact selection and independent event-level audit check.
3. **Deadline-boundary regression tests:** Runs `spatial/test_dual_deadline.py` (4/4 tests, including fresh C++20 compilation of `spatial/native/peak_area.cpp` and exact 15-owner verification on `random_handoff_n80_s0`).
4. **Appendix D 15-owner area core:** Independently enumerates all `13,824` release ideals of `random_handoff_n80_s0`, confirming full-core minimum peak `19 > 18` and all 15 single-owner deletions `<= 18`.
5. **Figure 3c six-event mutual repair:** Exhaustively enumerates all `30` linear extensions of the 6-event partial order (`0->2, 1->5, 3->5, 4->1, 4->3`), confirming single sub-blocks `A={0,1}` and `B={2,3}` each fail on `2/30` extensions while their union `A U B` passes `30/30`.
6. **Headline experimental counts:** Re-aggregates raw journals, row ledgers, and audit files to confirm all reported counts (13,416 combinatorial runs, 75/75 `USN-Opt` proofs at `u=2,000`, 4,470 spatial calls, 2,520 replayed YES witnesses covering 212,942 physical actions with 0 violations, 36/36 S1 coverage across all three paradigms, 112/112 CP-SAT S3 coverage, 35 verified minimal area obstructions, and 84 S4a capacity evaluations: 35 Area NO / 14 Shape NO / 28 YES / 7 Unresolved).
7. **Live table regeneration:** Executes `supplementary/generate_tables.py` into a temporary output directory to confirm all 5 main tables and 20 Online Resource 1 tables regenerate cleanly from raw records.

---

## Building the C++20 Engine and Reproducing Figures / Tables

### Build the C++20 `USN-Opt` shared library
```bash
make -C engine
```
(The Linux x86-64 benchmark campaigns reported in the paper were executed with an identical C++20 build of `engine/usn_core.cpp` using `g++ 13.3.0`, ELF SHA-256 `308e92750b8668ebf491e21a3cd5710497e80bc7058b9bfe41c6d6f3c2ed510b`.)

### Build the spatial native libraries (`libusn_core` + `peak_area`)
```bash
bash spatial/build.sh
```

### Regenerate all LaTeX tables (Main Tables 2–6 & Online Resource 1 Tables S1–S20)
```bash
USN_TAB_DIR=/tmp/usn_tables python3 -B supplementary/generate_tables.py
```

### Regenerate data figures (Figs. 4–9)
```bash
python3 -B figures/draw_anor_comb.py
python3 -B figures/draw_anor_spatial.py
```

---

## Citation

If you use this code or benchmark archive, please cite:

```bibtex
@article{WangWu2026USN,
  author  = {Zixi Wang and Weimin Wu},
  title   = {Universal Contiguity in Precedence-Constrained Schedules: Complexity Tiers, Exact Selection, and Primal--Dual Locked Spatial Completion},
  journal = {Annals of Operations Research},
  year    = {2026},
  note    = {Submitted manuscript; code and Online Resource~1 at \url{https://github.com/perceptie/universal-contiguity-precedence-schedules}}
}
```

## License

Released under the [MIT License](LICENSE).

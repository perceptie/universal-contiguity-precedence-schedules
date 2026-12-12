# Universal Contiguity in Precedence-Constrained Schedules

[Zixi Wang](https://orcid.org/0009-0005-0050-1598) and [Weimin Wu](https://orcid.org/0000-0002-1958-1920) · Zhejiang University

Can we replace a workpiece's operations by one event before choosing an order? In the [opening example](figures/fig01_residence.pdf), one workpiece can be grouped in nine of thirteen orders. Letting either neighbour move with it makes the grouping possible in all thirteen. This repository contains the algorithms, inputs and numerical evidence for the paper, including [Online Resource 1](supplementary/ESM_1.pdf).

## Reproduce the checks

Use Python 3.10 or later and a C++20 compiler. The checks use the standard library and build native code in temporary directories. Run from the repository root.

```bash
python3 -B verify_artifact.py
```

The script verifies the SHA-256 manifest, compiles the selection engine, exercises the Python API, runs four deadline regression tests and enumerates the 13,824 release ideals for the obstruction in Appendix D. It enumerates the six-event example in Figure 5, checks counts against journals and published summaries, and compares regenerated tables with the release digests. The final checks match combinatorial registration records with trial journals and exported results, enumerate the opening example, recalculate paired comparisons, certify the 21-unit area peak and replay all positive spatial witnesses. The checks in [verify_examples.py](verify_examples.py), [verify_area.py](verify_area.py), [verify_records.py](verify_records.py) and [verify_replay.py](verify_replay.py) also run independently with Python alone.

The check uses archived trial records. It neither reruns the benchmark campaigns nor solves all the spatial models. The replay checker reconstructs the width variants and applies the original action and geometry checks to each positive result. It does not reprove geometric infeasibility. The combinatorial checks match stored witnesses and audit flags with the records. They do not regenerate the full C3 event orders or check every selection witness for feasibility anew. The campaign launchers and collection scripts document the measurement environment. Some of those scripts read machine-specific logs and provenance files excluded from this release. The portable entry points above work directly from the distributed records. Changes to tracked figure files or tables can invalidate the checksums. Use a separate copy for editing.

## Trace a result

| Question | Where to look |
| --- | --- |
| Why can two groups work together when one fails? | [Support and conflict](figures/fig02_support.pdf), [mutual repair](figures/fig05_repair.pdf), `verify_examples.py` and the Figure 5 check in `verify_artifact.py` |
| Which solver closes each instance? | [C1 trials](combinatorial/c1_benchmark.csv), [C3 comparisons](combinatorial/c3_dichotomy.csv) and [Figure 3](figures/fig03_coverage.pdf) |
| Which selection rules matter? | [C2 trials](combinatorial/c2_ablation.csv) and [Figure 4](figures/fig04_ablation.pdf). The script recomputes paired signed-rank tests and Holm adjustments. |
| What happens when extra precedences rule out a feasible order? | [Figure 6](figures/fig06_decision.pdf) and [S3 calls](spatial/s3_primal_dual_r4_r5.csv) |
| Does contraction save solve time? | [S1 calls](spatial/s1_scaling.csv) and [Figure 7](figures/fig07_spatial.pdf) |
| How much additional width suffices? | [S4a width records](spatial/s4_capacity_sensitivity.csv), [Figure 8](figures/fig08_widths.pdf) and Tables S17–S19 |

In C1 at 2,000 owners, USN-Opt proved optimality on 75 runs from 25 different inputs. In the compiled C3 plain formulas it proved 86 of 100, while three general methods proved all 100. In S4a, five of fourteen layouts have an exact integer widening threshold, one has a two-sided interval and eight have one-sided bounds. Width increments and area increments use different units.

## Data and implementation

* [engine](engine/) provides the C++20 implementation and Python interface.
* [combinatorial](combinatorial/) contains the C0–C3 scripts, 613 compressed inputs, trial journals, audit summaries and tables covering 13,416 runs.
* [spatial](spatial/) contains the encodings, frozen inputs, 4,470 call records including 702 controls, area obstructions and replay audits. The 2,520 positive calls account for 212,942 replayed actions.
* [figures](figures/FIGURE_MANIFEST.md) lists the eight PDFs, four editable PowerPoint files, Blender scene script and four statistical plots with SVG and CSV files.
* [supplementary](supplementary/) contains Online Resource 1, the numerical table generator and the reference hashes.

The measurements used the same Linux x86-64 engine build for both sets of experiments. Its SHA-256 was `308e92750b8668ebf491e21a3cd5710497e80bc7058b9bfe41c6d6f3c2ed510b`. [Engine fingerprints](supplementary/engine_hashes.csv) record the phase, core number, start or finish marker and native SHA-256 value extracted from the spatial logs. The verifier compares all 144 entries with the binary hash in the selection environment record. The runs used Python 3.12.3, g++ 13.3.0, OR-Tools 9.15.6755, HiGHS 1.12.0 and Z3 4.15.3. Solver experiments use OR-Tools, z3-solver and NumPy. The plots also require pandas and Matplotlib. Building on other systems can change binary hashes and timings.

```bash
make -C engine
bash spatial/build.sh
```

## Regenerate the tables

Table 1 summarizes the theory. The generator writes the four numerical main tables, Table D1, Tables S1–S20 and a JSON summary. For Table S20 it runs the deadline tests, which need the C++20 compiler.

```bash
out=$(mktemp -d)
USN_TAB_DIR="$out" python3 -B supplementary/generate_tables.py
```

## Citation

```bibtex
@unpublished{WangWu2026USN,
  author = {Zixi Wang and Weimin Wu},
  title  = {Universal Contiguity in Precedence-Constrained Schedules},
  year   = {2026},
  note   = {Manuscript and companion research artifact},
  url    = {https://github.com/perceptie/universal-contiguity-precedence-schedules}
}
```

## License

[MIT License](LICENSE)

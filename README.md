# Selecting jobs for universal contraction in precedence-constrained schedules

[Zixi Wang](https://orcid.org/0009-0005-0050-1598) and [Weimin Wu](https://orcid.org/0000-0002-1958-1920) · The State Key Laboratory of Industrial Control Technology, Institute of Cyber-Systems and Control, Zhejiang University

A workpiece occupies a fixed position from entry until release. If its operations can be brought together in every admissible order, they can be represented by a single unit before solving the placement problem. In the [three-job example](figures/fig01_yard.pdf), one job can be contracted on its own in nine of thirteen orders. With either neighbour, all thirteen orders work.

This repository contains the selection engine, spatial models, generated inputs, archived measurements, print figures, plot data and [Online Resource 1](supplementary/ESM_1.pdf). The manuscript and Online Resource 2 contain the mathematical argument and extended proofs.

Release tag for this paper: `paper-20261227`.

## Run the checks

Start from a clean copy on macOS or Linux with Python 3.10 or later, Make and a C++20 compiler. No solver installation is needed for the sixteen checks. The script builds native code in temporary directories. Rebuilding the formula orders and checking their selections can take several minutes.

```bash
python3 -B verify_artifact.py
```

[The verifier](verify_artifact.py) checks the [release digests](SHA256SUMS), builds the C++20 engine, tests its Python interface, runs the four deadline tests, regenerates all 28 numerical tables and checks the following evidence.

| Evidence | How to inspect it |
| --- | --- |
| Universal contraction | [Enumerate the opening orders](verify_examples.py), inspect the [last reachable release](figures/fig02_obstructions.pdf) and follow the [two sub-blocks](figures/fig06_repair.pdf). Step 5 checks all 30 extensions of the latter example. |
| Height and selection | [Finite checks](verify_height.py) enumerate all 916 labelled three-job orders with one entry and one release per job and height at most three. They construct the sparse kernel and check small instances of both lower-bound constructions. See [three versus four levels](figures/figB1_height.pdf). |
| Proofs and time limits | [Registration and journal checks](verify_records.py) reconcile 13,416 calls with their recorded specifications. The script also checks the unary controls, reconstructs the three graphs in Table S5, verifies all twelve matching partitions and recounts triangle and five-cycle cuts. |
| Selection witnesses | [Event checks](verify_selections.py) rebuild 432 registered formula cases and verify 11,552 selections, comprising 3,404 distinct registered-case and selection pairs. They check 250 certificates of failure of intersection closure. |
| Spatial witnesses | [Replay](verify_replay.py) checks the 212,942 original actions in the 2,520 positive records. The [area calculation](verify_area.py) supplies both bounds for the 21-unit handoff. |
| Width decisions | [Width checks](verify_widths.py) certify all fourteen scalar optima, verify the [thresholds](supplementary/widths/thresholds.csv) and expand ten additional schedules into 2,273 actions. |
| Geometric obstructions | [Geometric checks](verify_geometry.py) prove the two split-floor bounds and the 13-owner obstruction. [Short witnesses](verify_short_witnesses.py) check all 156 single-deletion steps against six [explicit packings](figures/figS4_packings.pdf). |

The timings are archived observations. The verifier checks the recorded values and reconstructs witnesses. It does not repeat the timing campaigns or independently re-solve every optimality or infeasibility claim. The handoff repacking argument and the additional width certificates come from separate analyses after the timed study. Finite checks of constructions supplement the mathematical proofs.

## Trace a result

* [Selection comparisons](figures/fig04_costs.pdf) show the change from raw event orders to compiled formulas. At 2,000 owners USN-Opt proved 75 of 75 optima on 25 [C1 inputs](combinatorial/c1_benchmark.csv). On the 100 original compiled [C3 maximization cases](combinatorial/c3_dichotomy.csv) the counts were 86 for USN-Opt and 100 for each of three general methods. On the matched 60 cases from raw events these four counts were 45, 46, 46 and 46. Supplying the compiled constraints on those same cases yielded 60 proofs each.
* [C2](combinatorial/c2_ablation.csv) reuses 20 C1 inputs. The [paired comparison](figures/fig05_mechanisms.pdf) uses within-input medians with a time cap. The tests use paired time differences. [Private pairs and folding](figures/figA1_projection.pdf) explain why an instance with disjoint original conflicts can lead to a general graph.
* The [S1 and S2 encoding comparisons](figures/figS3_encodings.pdf) (Online Resource 1, Fig. S3) distinguish persistent positions from local coordinates. In [S3](spatial/s3_primal_dual_r4_r5.csv), a failed probe may still lead to a feasible completion. [The flow of 96 calls](figures/fig07_routes.pdf) includes six such cases, and [ranks and persistent positions](figures/fig08_positions.pdf) summarize sub-block contraction and precedence commitments.
* The 84 timed [S4a settings](spatial/s4_capacity_sensitivity.csv) on [fourteen layouts](figures/fig09_widths.pdf) yielded five exact thresholds, one interval and eight one-sided bounds. [Separate certificates](supplementary/widths/README.md) resolve seven timeouts and extend the same boundary tests outside the grid. Ten layouts require widening, three allow narrowing and the last has no feasible width along that edge.

## Solve the six-workpiece example

At width 14 the locked strips leave gaps of 3, 4 and 5. The arriving piece needs six units of uninterrupted width. In the [width-15 replay](figures/fig10_floor.pdf), it enters at action 9. The following optional example runs CP-SAT on the original model and two equivalent encodings. Use Python 3.12 in a separate working copy.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install "ortools==9.15.6755"
bash spatial/build.sh
.venv/bin/python -B spatial/example_width.py
```

Each model should reject width 14 and accept width 15. Each returned schedule must pass an 18-action replay. Different feasible placements are possible. The example compares decisions with the archived study, which used the combined screening and search procedure. The two contracted models use 13 ranks. Contact projection eliminates four explicit coordinates.

## Search for new certificates

The optional [search program](find_widths.py) takes its models from the recorded grid. It does not load the orders or positions in `supplementary/widths/`. From the environment above, run

```bash
out=$(mktemp -d)
.venv/bin/python -B find_widths.py peaks --output "$out/peaks.json"
.venv/bin/python -B find_widths.py schedules --output "$out/schedules.json"
```

The first command uses the standard library. It starts from the archived area bounds and searches the release ideals for a full order and a matching lower bound for each of the 14 layouts. The second uses OR-Tools to find locked placements for ten particular width queries. For six handoffs it tries a release order with a small surviving load. For the other four queries it selects a path and positions jointly. The queries and search seeds are listed in `QUERIES`. To run only the hardest joint handoff, use `.venv/bin/python -B find_widths.py schedules --only random_handoff_n80_s0__width+1`.

The search checks each new witness before reporting success. We regenerated both files using Python 3.12 and OR-Tools 9.15.6755. Release orders and coordinates can vary between environments. For the separate eight-release change on handoff 80/s2, the [two-load argument](supplementary/widths/README.md#two-limits-on-handoff-80s2) refers to the distributed order. Failure to find a schedule by this procedure leaves the decision open. The independent lower bounds in [verify_widths.py](verify_widths.py) establish infeasibility at the preceding width or at the largest admissible width. The search is separate from all benchmark counts and timings.

## Rebuild tables and inspect figures

Table 1 summarizes mathematical results. To regenerate Tables 2–6, Tables S1–S23 and the numerical summary matching the final manuscript edition byte for byte, run the following at the repository root.

```bash
out=$(mktemp -d)
USN_TAB_DIR="$out" python3 -B supplementary/generate_tables.py
(cd "$out" && shasum -a 256 -c -) < supplementary/TABLES.sha256
```

The table generator uses the deadline tests. The [figure index](figures/FIGURE_MANIFEST.md) lists all sixteen print masters (Figs. 1–10, S1–S4, A1 and B1), the eight measurement and coordinate CSV files and the Blender scene script for Fig. 1.

## Data and software

The [engine](engine/) uses C++20. The [selection records](combinatorial/) include 613 compressed inputs, the generated formula specifications, 27 trial journals and result tables. The [spatial records](spatial/) include 223 frozen layouts and 4,470 calls, comprising 702 controls and 3,768 study calls. The two studies used the same Linux x86-64 engine build. The [144 fingerprints](supplementary/engine_hashes.csv) match the binary digest `308e92750b8668ebf491e21a3cd5710497e80bc7058b9bfe41c6d6f3c2ed510b` in the selection environment record.

Of the 19 selection scripts in the [launch record](combinatorial/formal_anor_stats.json), 17 match their recorded digests. In `frozen_inputs.py` and `milp.py` only the one-line module docstrings were edited for distribution. The original digests are preserved in the record. [The source check](verify_records.py) verifies those two bodies against digests computed from the launch copies after the first newline. Neither the seed definitions nor the model implementation changed.

In the spatial package, the case readers in [core.py](spatial/method/core.py) and [unified.py](spatial/method/unified.py) use [the distributed inputs](spatial/inputs.json.gz). They return 112 and 130 models respectively, including the two additional 150-owner cycle models in the second reader. This replaces references to intermediate generation files. The archived models and run records are unchanged.

The measurement environment used Python 3.12.3, g++ 13.3.0, OR-Tools 9.15.6755, HiGHS 1.12.0 and Z3 4.15.3. Building elsewhere can change the binary digest and timings. The low-level launch, collection and sealing scripts document the original campaigns. Some expect Linux CPU affinity, the original machine's core layout or host logs and provenance files that are outside this release. Use the root verification scripts on the distributed records.

## Citation

```bibtex
@unpublished{WangWu2026USN,
  author = {Wang, Zixi and Wu, Weimin},
  title  = {Selecting jobs for universal contraction in precedence-constrained schedules},
  year   = {2026},
  note   = {Manuscript and companion research artifact},
  url    = {https://github.com/perceptie/universal-contiguity-precedence-schedules}
}
```

[MIT License](LICENSE)

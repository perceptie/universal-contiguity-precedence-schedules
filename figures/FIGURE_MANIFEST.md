# Figures for Selecting jobs for universal contraction in precedence-constrained schedules

All sixteen print masters use the article's single-column width of 372 TeX points (130.75 mm) with embedded Latin Modern fonts and no external dependencies. Figure 1 combines two orthographic Blender renderings with vector overlays; all other figures are vector graphics. Accompanying CSV files provide the exact measurements plotted in each statistical panel and the six packing coordinates for Fig. S4.

| Figure | Description and evidence | Print master | Data / scene source |
| --- | --- | --- | --- |
| 1 | The same bay before and after regrouping, with two repairs of a failed order (`verify_examples.py`) | [fig01_yard.pdf](fig01_yard.pdf) | [render_yard.py](render_yard.py), [bay/](bay/) |
| 2 | Failed walk with its last reachable release and a two-job conflict | [fig02_obstructions.pdf](fig02_obstructions.pdf) | — |
| 3 | Comparisons through ports at equal and different stages | [fig03_ports.pdf](fig03_ports.pdf) | — |
| 4 | C1 incidence orders and C3 compiled maximization (Tables S3 and S8) | [fig04_costs.pdf](fig04_costs.pdf) | [fig04_costs.csv](fig04_costs.csv) |
| 5 | C0 screening and compilation, C2 paired ablations (Tables S2 and S6) | [fig05_mechanisms.pdf](fig05_mechanisms.pdf) | [fig05_mechanisms.csv](fig05_mechanisms.csv) |
| 6 | Two sub-blocks whose union works in all 30 extensions (`verify_artifact.py`) | [fig06_repair.pdf](fig06_repair.pdf) | — |
| 7 | Routes of all 96 native-layout CP-SAT calls of the combined method in S3 | [fig07_routes.pdf](fig07_routes.pdf) | — |
| 8 | Ranks, persistent positions and added precedences on 64 native layouts (Tables S13 and S14) | [fig08_positions.pdf](fig08_positions.pdf) | [fig08_positions.csv](fig08_positions.csv) |
| 9 | Fourteen layouts: timed width grid and certified minimum width changes (Tables S18 and S23) | [fig09_widths.pdf](fig09_widths.pdf) | [fig09_widths.csv](fig09_widths.csv) |
| 10 | Split floor 6/r0 at width 14 and the recorded state after action 9 at width 15 | [fig10_floor.pdf](fig10_floor.pdf) | — |
| S1 | Full C1 grid and weighted exclusion ratios (Tables S3 and S4) | [figS1_selection.pdf](figS1_selection.pdf) | [figS1_selection.csv](figS1_selection.csv) |
| S2 | S1 placement times by family, size, solver and model (Table S11) | [figS2_placement.pdf](figS2_placement.pdf) | [figS2_placement.csv](figS2_placement.csv) |
| S3 | S1 and S2 paired time ratios for placement encodings (Tables S11 and S12) | [figS3_encodings.pdf](figS3_encodings.pdf) | [figS3_encodings.csv](figS3_encodings.csv) |
| S4 | Six maximal packings covering all 156 single-deletion steps (Table S22) | [figS4_packings.pdf](figS4_packings.pdf) | [figS4_packings.csv](figS4_packings.csv) |
| A1 | Private conflict pairs, a projected pentagon and one degree-two fold (Online Resource 2, Sect. A.3) | [figA1_projection.pdf](figA1_projection.pdf) | — |
| B1 | Deletion dependencies with three and four event levels (Online Resource 2, Sect. B.4) | [figB1_height.pdf](figB1_height.pdf) | — |

## Scene rendering and historical sources

[render_yard.py](render_yard.py) constructs the crane runway, supports and hull blocks as solids under orthographic projection. The two lossless 2300 × 1160 views in [bay/](bay/) were rendered with Blender 5.2.2 and Cycles; run `blender --background --factory-startup --python render_yard.py` to regenerate them.

All underlying experiment records and certificates are unchanged from earlier releases.

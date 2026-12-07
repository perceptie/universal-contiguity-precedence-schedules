# Figure Manifest — Universal Contiguity in Precedence-Constrained Schedules

- **Journal Format:** *Annals of Operations Research* (`sn-jnl`, single-column width **`130.74 mm`** / `370.602 pts`)
- **Typography:** 100% embedded TrueType fonts across all 9 PDFs (0 Arial, 0 Helvetica, 0 Type 3): Figs. 1 and 4–9 use `TimesNewRomanPS` + `STIXGeneral`; Figs. 2–3 (native editable `.pptx` exported to `.pdf`) embed metric-identical `LiberationSerif` with math-operator fallbacks.
- **Visual & Accessibility Design:** Unified Okabe–Ito + dark-ink palette double-encoded with line styles, markers, and hatches for color and grayscale legibility.

| Fig | Stem | Print Size (mm) | Editable Source & Export | Live Data / Witness Source |
|---|---|---|---|---|
| **Fig. 1** | `fig01_scenario_usn` | `130.74 × 98.0` | Blender 5.2.2 LTS (`render_fig01_blender.py`) + Matplotlib vector (`compose_fig01.py`, `.svg`, `.pdf`) | Fixed 6-event illustrative instance (`(0,0),(1,0),(2,0)`, $p\prec t$, $q: 2\to 1$) |
| **Fig. 2** | `fig02_architecture` | `130.74 × 104.0` | Native PowerPoint (`build_fig02_pptx.py` → `.pptx` → `.pdf`) | Theorems 4, 5, 9, 11, 19, 23, 26, 27; Propositions 10, 25; Algs. 1–2 |
| **Fig. 3** | `fig03_theory_mechanisms` | `130.74 × 112.0` | Native PowerPoint (`build_fig03_pptx.py` → `.pptx` → `.pdf`) | Lemmas 3, 6, 14; Theorems 18, 19; exact 6-event mutual-repair witness (`0→2,1→5,3→5,4→1,4→3`) |
| **Fig. 4** | `fig04_c0_c2_screening_ablation` | `130.74 × 104.0` | Python / Matplotlib (`draw_anor_comb.py`, `.svg`, `.pdf`) | `combinatorial/{c0_screening_compiler.csv,c2_ablation.csv,formal_anor_stats.json}` |
| **Fig. 5** | `fig05_c1_scaling_weighted` | `130.74 × 128.0` | Python / Matplotlib (`draw_anor_comb.py`, `.svg`, `.pdf`) | `combinatorial/{c1_benchmark.csv,c1_weighted.csv,inputs/*.json.gz}` |
| **Fig. 6** | `fig06_c2_c3_clique_dichotomy` | `130.74 × 104.0` | Python / Matplotlib (`draw_anor_comb.py`, `.svg`, `.pdf`) | `combinatorial/{c2_phase_grid.csv,c3_dichotomy.csv}` |
| **Fig. 7** | `fig07_s1_s2_spatial_encodings` | `130.74 × 134.0` | Python / Matplotlib (`draw_anor_spatial.py`, `.svg`, `.pdf`) | `spatial/{s1_scaling.csv,s2_paired.csv}` |
| **Fig. 8** | `fig08_s3_subblock_commitment_cores` | `130.74 × 110.0` | Python / Matplotlib (`draw_anor_spatial.py`, `.svg`, `.pdf`) | `spatial/{spectrum_r4_r5.json,spectrum_r4_r5.csv,dual_area_cores.json}` |
| **Fig. 9** | `fig09_s4_capacity_commitments` | `130.74 × 104.0` | Python / Matplotlib (`draw_anor_spatial.py`, `.svg`, `.pdf`) | `spatial/s4_capacity_sensitivity.csv` (84 direct fresh CP-SAT + DP evaluations) |

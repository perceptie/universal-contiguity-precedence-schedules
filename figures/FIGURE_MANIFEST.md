# Figures for Universal Contiguity in Precedence-Constrained Schedules

Each PDF is sized for the 372 TeX point column (about 130.74 mm). The drawings use navy for the reference order, teal for a contraction or a positive result and rust for an obstruction. Labels, line styles and symbols carry the distinctions in greyscale. The distributed PDFs embed Times New Roman and, where needed, mathematical glyphs.

| Figure | File stem | What to check |
| --- | --- | --- |
| 1 | fig01_residence | The same bay just after entry of T, with and without a prior release of I. The bottom timeline exchanges the two outside events. |
| 2 | fig02_support | On the left I needs at least one neighbour. On the right each possible order of the two blocks violates a precedence. |
| 3 | fig03_coverage | C1 requires three optimality proofs per input. C3 uses one run per compiled formula and method. Only methods appearing in both panels are shown. |
| 4 | fig04_ablation | Median capped times are paired by input. Ratios are plotted on a log scale. Tests use the time differences and eight comparisons per family. |
| 5 | fig05_repair | Two choices of sub-blocks on a fixed six-event order. The counts use all 30 extensions. |
| 6 | fig06_decision | The area screen uses the original constraints. Rejection after adding arcs returns control to the unrestricted search. The example is the 40-owner handoff, seed 2. |
| 7 | fig07_spatial | The same 12 layouts within each family are compared on each backend. Each plotted ratio uses the medians of three runs per method. |
| 8 | fig08_widths | Each of the 14 rows contains six tested widths. Blank cells were untested. The outline marks the original width used for the last three columns. |

## Editable drawings

Figures 1, 2, 5 and 6 are single-slide PowerPoint files. The nodes, paths, labels and timelines can be edited as objects. The two views in Figure 1 are original Blender Cycles renders. The embedded images have 695 pixels per inch at print size. Their PNG files are included in `bay/` so editing the slide does not require Blender. The script constructs the geometry, materials and lighting without external assets.

Run the following in a working copy of this directory. Rendering is optional. These commands overwrite the corresponding artwork.

```bash
blender --background --factory-startup --python render_bay.py
python3 -B make_diagrams.py
soffice --headless --convert-to 'pdf:impress_pdf_Export:{"UseLosslessCompression":{"type":"boolean","value":"true"},"ReduceImageResolution":{"type":"boolean","value":"false"}}' --outdir . fig*.pptx
```

The original export used Blender 5.2.2, python-pptx 1.0.2 and LibreOffice. Make Times New Roman available to the exporting application and inspect the exported fonts with `pdffonts`. Font substitution and rendering engines can change line lengths or the output bytes.

## Statistical graphics

Figures 3, 4, 7 and 8 have matching PDF, SVG and CSV files. Run the following from a copy of the public repository. To use the script elsewhere, give `--data-root` the directory containing `combinatorial/` and `spatial/`.

```bash
python3 -B figures/plot_results.py
```

The plotting environment used Python 3.12, NumPy 2.5.5, pandas 3.1.1 and Matplotlib 3.11.2. The script checks grouping, axis limits and text placement. It prefers Times New Roman, then Liberation Serif, then STIXGeneral. PDF fonts are embedded. SVG text stays editable. Figure 4 uses the archived statistical results for the right column. Run `python3 -B verify_examples.py` to recalculate the exact tests and the Holm adjustments from individual calls.

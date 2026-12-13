# Figures for Selecting jobs for universal contraction in precedence-constrained schedules

All panels use the article's single-column width of 372 TeX points (130.74 mm). The single-page PDFs are the print masters. All nine PowerPoint slides use native shapes and text. Eight also use named groups. Figure 7 keeps the flow bands and labels individually editable. Only the two Blender views in Fig. 1 are raster artwork. The statistical plots have SVG versions with live text and CSV files containing the measurements used in each panel.

| Figure | Description and evidence | Source |
| --- | --- | --- |
| [1](fig01_yard.pdf) | The same bay before and after regrouping. Two repairs of a failed order. The counterexample is enumerated by `verify_examples.py`. | [PowerPoint](fig01_yard.pptx), [scene](render_yard.py) |
| [2](fig02_obstructions.pdf) | A failed walk with its last reachable release and a two-job conflict | [PowerPoint](fig02_obstructions.pptx) |
| [3](fig03_ports.pdf) | Comparisons through ports at equal and different stages | [PowerPoint](fig03_ports.pptx) |
| [4](fig04_costs.pdf) | C1 event inputs and C3 compiled maximization. Each comparison retains the time limit. | [SVG](fig04_costs.svg), [CSV](fig04_costs.csv) |
| [5](fig05_mechanisms.pdf) | C0 screening and compilation, C2 paired ablations. Times are first summarized within an input. | [SVG](fig05_mechanisms.svg), [CSV](fig05_mechanisms.csv) |
| [6](fig06_repair.pdf) | Two sub-blocks whose union works in every extension. `verify_artifact.py` checks all thirty. | [PowerPoint](fig06_repair.pptx) |
| [7](fig07_routes.pdf) | Routes of all 96 native-layout CP-SAT calls of the combined method in S3 | [PowerPoint](fig07_routes.pptx) |
| [8](fig08_encodings.pdf) | S1 and S2 matched times for placement encodings | [SVG](fig08_encodings.svg), [CSV](fig08_encodings.csv) |
| [9](fig09_positions.pdf) | Ranks, persistent positions and added precedences on 64 native layouts | [SVG](fig09_positions.svg), [CSV](fig09_positions.csv) |
| [10](fig10_widths.pdf) | Fourteen layouts. The grid shows timed trials. The final column includes additional width certificates. A blank cell is outside the timed grid. | [SVG](fig10_widths.svg), [CSV](fig10_widths.csv) |
| [11](fig11_floor.pdf) | Fixed strips at width 14 and the recorded state after action 9 at width 15 | [PowerPoint](fig11_floor.pptx) |
| [S1](figS1_selection.pdf) | Full C1 grid and weighted exclusion ratios | [SVG](figS1_selection.svg), [CSV](figS1_selection.csv) |
| [S2](figS2_placement.pdf) | S1 times by family, size, solver and model | [SVG](figS2_placement.svg), [CSV](figS2_placement.csv) |
| [S3](figS3_packings.pdf) | Six maximal packings that cover every step of the single-deletion witnesses | [PowerPoint](figS3_packings.pptx), [coordinates](figS3_packings.csv) |
| [A1](figA1_projection.pdf) | Private conflict pairs, a projected pentagon and one degree-two fold | [PowerPoint](figA1_projection.pptx) |
| [B1](figB1_height.pdf) | Deletion dependencies with three and four event levels | [PowerPoint](figB1_height.pptx) |

## Rebuilding the figures

The published images are ready to use. To edit them, work in a separate directory. Set `artifact` to the root of the companion repository containing `combinatorial/`, `spatial/`, `supplementary/widths/` and the verification scripts. From that root, these commands regenerate all sixteen sources without overwriting the distributed masters. They use Python 3.12, Matplotlib 3.11.2 and python-pptx 1.0.2.

```bash
artifact="$PWD"
out=$(mktemp -d)
cp -R figures "$out/"
cd "$out/figures"
python3 -B draw_mechanisms.py --data-root "$artifact"
python3 -B plot_evidence.py --data-root "$artifact"
```

[The scene script](render_yard.py) constructs the crane runway, supports and hull blocks as solids under orthographic projection. The two lossless 2300 × 1160 views in [bay](bay/) are included. For new renders run `blender --background --factory-startup --python render_yard.py` before generating the slides. The reference render uses Blender 5.2.2 and Cycles. Each view has a printed resolution of about 923 pixels per inch.

For the slides, edit [draw_mechanisms.py](draw_mechanisms.py) or the objects in PowerPoint. The slides request Arial. The print export uses the metrically compatible Liberation Sans family throughout. For [plot_evidence.py](plot_evidence.py) install Liberation Sans or set `USN_FONT_DIR` to the directory with its regular, bold, italic and bold italic TrueType files. When unavailable the plots fall back to Arial or DejaVu Sans. Font and software versions affect measurements. The script checks label bounds and intersections.

The print masters use a lossless LibreOffice Impress PDF export. In the copy made above run

```bash
soffice --headless --convert-to 'pdf:impress_pdf_Export:{"UseLosslessCompression":{"type":"boolean","value":"true"},"ReduceImageResolution":{"type":"boolean","value":"false"}}' --outdir . fig*.pptx
```

Compare the regenerated CSVs with the corresponding files under `"$artifact/figures"`. Export timestamps, platform-specific PDF identifiers and rendering differences can change file digests. The checksums in the release identify the supplied masters.

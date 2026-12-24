# Manuscript hand-off — final CJFR candidate

The canonical manuscript is in
[UBC-FRESH/yan-yancun-masc-thesis-paper](https://github.com/UBC-FRESH/yan-yancun-masc-thesis-paper).
The study uses the 2025 inventory as the initial state (2025–2225), five
FEMIC timber supply areas (08, 16, 24, 40 and 41), and the corrected accounting
and archived numerical records. The two-author submission candidate cites
Yan's antecedent thesis (2025, DOI 10.14288/1.0449036). No numerical results
from the thesis are reported as new results.

## Figure and table provenance

| Final manuscript item | Computational record/input | Generation or analysis |
|---|---|---|
| Fig. 1 — study area | Pinned FEMIC boundary feathers; archived results/cross-tsa/figures/five_tsa_map.pdf | scripts/five_tsa_figures.py; manuscript submission/build_submission_figures.py for final map, with Natural Earth BC inset |
| Fig. 2 — age structure | Pinned FEMIC ws3 tsaXX.are sections, five landscapes | scripts/five_tsa_figures.py; manuscript age_structure.tex |
| Table 1 — modelled areas, development types, initial C, reference harvest, response midpoints and zero optima | results/cross-tsa/five_tsa_attributes.csv; cross_tsa_thresholds.csv; five trade-off grids | scripts/five_tsa_figures.py; scripts/cross_tsa_analysis.py |
| Table 2 — leading species | Pinned FEMIC ws3 tsaXX.are sections; results/cross-tsa/species_composition_vri_vs_thlb.csv | scripts/five_tsa_figures.py; scripts/vri_vs_thlb_composition.py |
| Table 3 — TSA 24 no-harvest stock comparison | results/femic-tsa24/no_harvest/no_harvest_pct_diff_summary.csv and stock records | fresh-yan no-harvest |
| Figs. 3–4 — TSA 24 no-harvest stocks and annual net flux | results/femic-tsa24/no_harvest/ figures and records | fresh-yan no-harvest |
| Fig. 5 — five-landscape harvest response heatmaps | results/femic-tsa*/tradeoff_grid/tradeoff_grid_summary.csv | fresh-yan trade-off-grid; manuscript harvest_heatmaps.tex |
| Fig. 6 — 10%, 50%, 90% response points | results/cross-tsa/cross_tsa_thresholds.csv | scripts/cross_tsa_analysis.py; manuscript transition_bands.tex |
| Fig. 7 — midpoint and published displacement estimates | Same cross_tsa_thresholds.csv; literature estimates cited in manuscript | manuscript submission/build_submission_figures.py; literature_overlay.tex |
| Table 4 — Canadian substitution comparison | results/cross-tsa/decision_under_evidence.csv and five trade-off grids | scripts/evidence_decision_analysis.py |
| Fig. 8 — near-optimal harvest intervals | results/near-optimal/near_optimal_summary.csv (30 combinations × 4 tolerances) | fresh-yan near-optimal; manuscript submission/build_submission_figures.py; near_optimal_intervals.tex |

The manuscript's editable figures are presentation derivatives; the archived
numeric records, historical PDFs, scripts and releases remain unchanged.
See manuscript submission/figure-provenance.md for the new figure-generation
inputs and instructions. The manuscript also draws on these supporting records:

- Model land base: results/cross-tsa/thlb_landbase_verification_tsa08.csv and
  thlb_threshold_sweep_tsa08.csv; retained stands have mean HectaresBC THLB
  raster values ≥50% and are included at their full stand areas.
- Direct carbon comparisons: results/femic-tsa24/replay/ and
  results/replay-diagnostics/ (including base schedules for each TSA and two
  emission-minimizing TSA 24 schedules).
- First- versus repeated-rotation carbon: results/cross-tsa/reset_residuals_tsa*.csv.
- Additional sensitivity analysis (TSA 24 only):
  results/femic-tsa24/robustness/robustness_results.csv.
- Response midpoint attributes: results/cross-tsa/threshold_attributes.csv and
  correlation records; descriptive comparisons across five landscapes.
- Displacement-factor convention: results/cross-tsa/df_convention_mapping.csv.
- Record and numerical audit: results/audit/ and
  planning/pre-submission-audit-report.md (historical audit of PR #21).

## Scientific interpretation

The volume-maximizing reference schedules are constrained by harvested area
and utilized harvest volume even-flow, not growing-stock even-flow.
The product pools receive 85% of harvested merchantable stem carbon, split
equally between paper and solid wood in the reference allocation. The same
fraction is applied to merchantable harvest volume. Mill conversion is not
separately represented.

The five-landscape results are conditional comparisons, not a determination
of the actual climate-optimal harvest level. Carbon stock differences in
direct comparisons are scale diagnostics relative to the modelled objective
tolerances, not bounds on error in cumulative net system emissions. The
optimization has not been repeated with corrected carbon yield curves.
Near-optimal objective allowances are not estimates of model uncertainty.

## Records and release provenance

Archived releases are immutable: v0.1.3
(10.5281/zenodo.23518081) and v0.2.0-rc1 (10.5281/zenodo.25268482).
The current documentation describes the manuscript candidate without
retagging these records. See results/experiments/REPRODUCIBILITY.md for
regeneration commands, instance pins and the historical corrected accounting.

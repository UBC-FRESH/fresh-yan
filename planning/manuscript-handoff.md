# Manuscript hand-off

Maps every figure and table in the CJFR manuscript (reframed, five-TSA campaign) to its
source record and regeneration command in this package.

Status: **OK** (record exists) · **RUNNING** (record being generated) · **TODO**
(record/command to be built) · **MISSING** (no known generator; author input needed).

| Manuscript item | Source record | Regenerate with | Status |
|---|---|---|---|
| Fig. 1 — modeling framework (schematic) | drawn manually | — | n/a |
| Fig. 2 — study area (five-unit map) | `results/cross-tsa/figures/five_tsa_map.pdf` | `scripts/five_tsa_figures.py` | OK |
| Fig. 3 — age structure, five units | `results/cross-tsa/figures/five_unit_age.pdf` | `scripts/five_tsa_figures.py` | OK |
| Fig. 4 — species composition, five units | `results/cross-tsa/figures/five_unit_species.pdf` | `scripts/five_tsa_figures.py` | OK |
| Species composition support (VRI vs THLB) | `results/cross-tsa/species_composition_vri_vs_thlb.csv` (+ `thlb_inclusion_by_si.csv`) | `scripts/vri_vs_thlb_composition.py` | OK |
| THLB landbase rule (methods) | `results/cross-tsa/thlb_landbase_verification_tsa08.csv` (+ `thlb_threshold_sweep_tsa08.csv`) | `scripts/verify_thlb_landbase.py` | OK |
| Table — units (THLB, dtypes, initial C, base, flip) | `results/cross-tsa/five_tsa_attributes.csv` + `cross_tsa_thresholds.csv` | `scripts/five_tsa_figures.py` + `scripts/cross_tsa_analysis.py` | OK |
| Fig. 5 — base-scenario area/volume/stock (TSA 24) | `results/femic-tsa24/base_scenario/` | `fresh-yan base-scenario` (femic args) | OK |
| Table — no-harvest stocks vs libCBM (TSA 24) | `results/femic-tsa24/no_harvest/no_harvest_pct_diff_summary.csv` (+ cbm/ws3) | `fresh-yan no-harvest` (femic args) | OK |
| Fig. 6 — no-harvest stocks vs libCBM | `results/femic-tsa24/no_harvest/no_harvest_carbon_stock_whole_st.pdf` | same | OK |
| Fig. 7 — no-harvest net emissions vs libCBM | `results/femic-tsa24/no_harvest/no_harvest_emissions.pdf` (single-panel net emissions) | same | OK |
| Harvested-landscape replay diagnostics (WP B; corrected TSA 24 + 4 TSA base + TSA 24 low/high harvest, staged single-stand) | `results/femic-tsa24/replay/` + `results/replay-diagnostics/` | `scripts/replay_validation.py --tsa 24`; `scripts/replay_diagnostics.py` | OK (harness bug fixed; residual characterised and materiality bounded) |
| Figs. 8 — five-unit optimization surface (3D + orthographic views) | `results/femic-tsa*/tradeoff_grid/tradeoff_grid_summary.csv` + `results/cross-tsa/figures/five_tsa_surfaces.pdf` | `scripts/tsa_campaign_figures.py` | OK |
| Fig. 9 — transition mid-point and 10–90% bands by half-life | `results/cross-tsa/cross_tsa_thresholds.pdf` (+ `.csv`) | `scripts/cross_tsa_analysis.py` | OK |
| Reset-residual record (curve QA; manuscript bound) | `results/cross-tsa/reset_residuals_tsa*.csv` | `scripts/reset_residuals.py` | OK |
| Structural robustness spot-checks (limitations) | `results/femic-tsa24/robustness/robustness_results.csv` | `scripts/robustness_checks.py` (femic args) | OK |
| Stand-level harvested-cycle check (validation text) | `results/femic-tsa24/stand_validation/stand_cycle_diffs.csv` | `scripts/stand_validation.py` (femic args) | OK |
| Evidence-to-decision summary (discussion) | `results/cross-tsa/decision_under_evidence.csv` | `scripts/evidence_decision_analysis.py` | OK |
| Threshold-attribute analysis (results text) | `results/cross-tsa/threshold_attributes.csv` (+ correlations) | `scripts/threshold_attributes.py` | OK |
| DF-convention mapping (methods text) | `results/cross-tsa/df_convention_mapping.csv` | `scripts/df_convention.py` | OK |
| Fig. 10 — uncertainty overlay (literature ranges vs thresholds) | `results/cross-tsa/figures/tsa_overlay.pdf` | `scripts/tsa_campaign_figures.py` | OK |
| Near-optimal harvest summary (WP A; 30 parameter combinations × 4 tolerances) | `results/near-optimal/near_optimal_summary.csv` (+ `near_optimal_trajectories.csv`, `near_optimal_baseline_reproduction.csv`) | `fresh-yan near-optimal --workers 20 --out-dir results/near-optimal` | OK |
| Near-optimal harvest figures (WP A) | `results/near-optimal/figures/near_optimal_intervals.pdf` (+ `near_optimal_pareto_extrema.pdf`, `near_optimal_tolerance_context.pdf`) | `scripts/near_optimal_figures.py` | OK |
| Near-optimal interpretation note (WP A) | `planning/near-optimal-harvest-findings.md` | — | OK |
| Pre-submission audit + manuscript PR #21 compile report (WP C/E) | `results/audit/claim_checks.csv` (+ audit tables); `planning/pre-submission-audit-report.md` | `scripts/repro_audit.py`; isolated pdflatex/bibtex of PR #21 | OK (proposed manuscript corrections documented for ChatGPT workflow) |
| Release v0.2.0-rc1 documentation (WP D) | `RELEASE_NOTES.md`; `planning/release-candidate-v0.2.0rc1.md` | — | archived; tag `v0.2.0-rc1`; DOI `10.5281/zenodo.25268482` |

The removed legacy items (bi-objective trade-off curves; unmanaged/managed split figures;
the max-harvest comparison) are superseded and no longer referenced by the manuscript.

## Convention history (superseded by the corrected accounting)

The legacy `minimize_emission_loop.ipynb` objective (`cmp_c_ce`) evaluated the ecosystem
term as `fm.inventory(t, 'net_emission', ...)`, which under ws3 >= 1.0.5 returns zero for
every lookup, silently dropping the ecosystem term; the published numbers were
reproduced with start-of-period values (`fresh_yan.hwp`), now itself superseded. The
corrected (v2) accounting (`src/fresh_yan/accounting.py`) uses the standard
end-of-period `inventory()` with the harvest-consistent curves, the products-only HWP
ledger split 50/50, and exact per-period decay. The corrected curves/accounting are
implemented in the manuscript methods; the legacy `hwp.py` carries a superseded banner.

## Open items for the authors

1. **Harvested-landscape validation — resolved/characterised (WP B, issue #27).**
   The stand-level harvested-cycle check is reported
   (`results/femic-tsa24/stand_validation/`). The cohort-exact landscape replay
   harness bug (duplicate schedule events) is fixed, the area/event ledger closes
   exactly, and corrected records are under `results/femic-tsa24/replay/` and
   `results/replay-diagnostics/`. Remaining stock residual (TSA 24 mean abs
   ecosystem 1.38%, biomass 2.20%, DOM 1.63%; final +79.6 MtCO2) is characterised
   as a one-year curve-registration offset (biomass), cycle-vs-first-rotation
   DOM/slash convention and harvest-age mismatch (DOM/ecosystem), plus ≤0.48%
   curve simplification; it is material relative to the 0.1% near-optimal
   tolerance and must be disclosed/reflected in manuscript limitations. See
   `planning/managed-landscape-validation-findings.md`.
2. **Uncertainty overlay figure.** Built: `results/cross-tsa/figures/tsa_overlay.pdf`
   (`scripts/tsa_campaign_figures.py`; range data: `planning/df_hl_ranges.csv` in the
   manuscript repository).
3. **Reset-residual bound.** Complete: the five-unit record bounds the first-rotation
   residual at 2.3% of initial ecosystem carbon in the worst unit (TSA 24: 1.6%).
4. **Submission path.** See `planning/cjfr-remediation-status.md` for the
   rejection-simulation worklist status and the open author decisions.

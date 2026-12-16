# Harvested-landscape carbon validation — findings (WP B, issue #27)

Date: 2026-12-16. Code: `src/fresh_yan/replay.py`,
`scripts/replay_diagnostics.py`, fixed `scripts/replay_validation.py`; tests
`tests/test_replay.py`. Records: `results/femic-tsa24/replay/` (provenance
`fy_commit=4631937`) and `results/replay-diagnostics/` (provenance
`fy_commit=7fcef65`), ws3 1.1.0a5, libcbm 2.10.2.

## Root cause fixed: duplicate/offset replay events

`scripts/replay_validation.py` built `sit_tables = to_cbm_sit(fm, ...)` **after**
the base LP schedule had been applied to `fm`. `ws3`'s `to_cbm_sit` exports
`sit_events` from `fm.compile_schedule()`, so `sit_tables["sit_events"]` already
contained the schedule (at `disturbance_year = period*10` and unbounded ages).
The replay then appended its own explicit age-bounded events at
`disturbance_year = 10*(period-1)+1`, giving libCBM duplicate/offset events.
`fresh_yan.replay.replay_tables` now discards the exported events and rebuilds
only the explicit events with `sit_transitions` emptied.

Effect on the TSA 24 base-scenario replay (20 periods, period-mean absolute
percent difference vs libCBM):

| metric | old committed records | corrected records |
|---|---:|---:|
| biomass stock | 38.59% | 2.20% |
| DOM stock | 3.09% | 1.63% |
| ecosystem stock | 7.13% | 1.38% |
| net emission flux | 2989% | 10.25% |

Old records are preserved in git history / archived v0.1.3; the regenerated
records replace the stale replay harness output. No model inputs or campaign
records were changed.

## Staged single-stand diagnostics

`results/replay-diagnostics/staged_single_stand.csv` (+ summary), dtype
`24 managed 2401000 sbs_sx 2401000`, period 1–20 compared to direct libCBM.
"Shifted" uses curve index `age-1`, isolating the one-year curve-registration
offset discovered here:

| stage / case | pool | mean abs diff (current) | mean abs diff (age−1 shifted) |
|---|---|---:|---:|
| 1 no harvest age 30 | biomass | 0.95% | 0.000% |
| 1 no harvest age 100 | biomass | 0.24% | 0.000% |
| 1 no harvest age 200 | biomass | 0.03% | 0.000% |
| 1 no harvest age 100 | DOM / ecosystem | 5.24% / 3.29% | 5.07% / 3.11% |
| 2 single harvest age 100 | biomass | 2.94% | 0.000% |
| 2 single harvest age 100 | DOM / ecosystem | 8.33% / 6.39% | 8.32% / 6.11% |
| 2 reference rotation age 120 | DOM / ecosystem | 5.65% / 4.38% | 5.63% / 4.09% |
| 3 multiple rotations (100 then 120) | biomass | 5.44% | 0.000% |
| 3 multiple rotations (100 then 120) | DOM / ecosystem | 8.38% / 7.10% | 8.56% / 6.86% |

Interpretation:

1. **One-year curve registration offset.** The registered curve index `k`
   matches libCBM state age `k+1` (curves are compiled from a stand initialised
   at age 1 and extracted starting at the event timestep); ws3 evaluates model
   age `a` at curve index `a`. Shifting the curve lookup by −1 removes the
   single-stand **biomass** discrepancy exactly (0.000% in all staged cases).
2. **First-rotation / cycle equilibrium DOM difference.** The curve layer is a
   5-cycle equilibrium at a reference 120-yr rotation; initial libCBM stands and
   first harvests carry their own natural/initial DOM and slash-transfer state.
   DOM differences (3.5–8.4%) remain after the age shift and depend on harvest
   age (age 100 DOM 8.33% vs reference age 120 5.65%).
3. **Multiple rotations accumulate DOM/ecosystem error**: stage 3 ecosystem
   mean abs 7.10% on one hectare; the second rotation does not remove the
   first-rotation state difference.
4. **Multi-dtype/cohort aggregation cancels part of the per-dtype error**
   (`staged_multi_dtype.csv`: two largest TSA 24 dtypes, 54 events, 934,780.6 ha
   harvested at period 1; event area matches schedule to 0.0 ha). Aggregate
   mean abs DOM/biomass/ecosystem = 2.31%/0.55%/1.71% vs per-dtype
   3.82%/4.06%/3.50%.

## Full TSA 24 base-scenario replay decomposition

- **Area/event ledger is exact** (`tsa24_area_ledger.csv`): max total area
  difference `1.4e-9 ha`; max age-cell half-sum difference `2.0e-10 ha`; harvest
  area per period differs by max `5.8e-11 ha` (total schedule and libCBM reset
  area both `6,849,942.595881 ha`; 946 cuts, 20 periods).
- **Cohort model check** (`tsa24_ws3_cohort_validation.csv`): cohort aggregation
  using registered ws3 curves matches `fm.inventory` to `2.4e-7 tC`
  (`3.9e-14`); the raw unsimplified pickle differs from the registered
  simplified curves by max `0.483%` (max `726,009 tC`, mean abs `0.075%`), which
  is the curve-simplification contribution. All replay errors below use the
  registered model curves.
- **Aggregate stock error by pool/period** (`tsa24_aggregate_stock_errors.csv`):
  - biomass: mean abs `2.20%`, max abs `2.78%`; final period +`3.43 MtC`
    (+`12.56 MtCO2`).
  - DOM: mean abs `1.62%`, max abs `4.15%`; final +`18.56 MtC` (+`68.05 MtCO2`).
  - ecosystem: mean abs `1.38%`, max abs `3.75%`; final +`21.70 MtC`
    (+`79.56 MtCO2`).
  - Sign changes across periods (e.g. ecosystem early −0.18 to −0.72%, later
    positive): the residual is not a simple multiplicative scale.
- **Rotation attribution** (`tsa24_rotation_stock_errors.csv`, harvest event count
  carried through libCBM identifier split lineage: a split remainder inherits its
  parent's pre-event count): ecosystem mean abs rel by rotation count 0/1/2/3 =
  `2.27% / 2.04% / 4.27% / 8.08%`; final-period ecosystem diff =
  `0 / −2.34 / +14.55 / +9.49 MtC` for rotations 0/1/2/3 — late-rotation cohorts
  (harvested twice or three times) carry the positive final bias, and
  never-harvested area is non-increasing over periods. The cohort diagnostic
  coalesces ws3 `end_age` with libcbm `age` before filling unmatched area/stock
  cells, retaining distinct cohort ages for CBM-only rows.
- **Development-type attribution** (`tsa24_dtype_stock_errors.csv`): at period 20
  the net ecosystem error is concentrated in a few dominant dtypes; largest
  absolute contributors are `24 managed 2403000 sbs_sx 2423000` (+`8.57 MtC`,
  +`8.5%`), `2403002 sbs_pli 2423002` (+`7.50 MtC`, +`6.9%`) and
  `2402002 sbs_pli 2422002` (+`3.62 MtC`, +`6.5%`). Some dtypes offset this
  (e.g. `2403001 essf_bl 2423001` −`1.48 MtC`, −`9.4%`; `2402004 essf_se
  2422004` −`0.82 MtC`, −`17.1%`), which is why landscape aggregation understates
  per-dtype errors. Cohort-level rows are in `tsa24_cohort_stock_errors.csv`.
- **Shift-by-−1 counterfactual (TSA 24, aggregate at period 20):** removing the
  one-year registration offset reduces biomass final error from +`2.61%` to
  +`0.016%` (+`0.02 MtC`) and ecosystem final error from +`3.75%` to +`3.40%`;
  DOM remains +`4.47%`. Thus the biomass residual is almost entirely the
  registration offset; the DOM/ecosystem residual is the cycle-vs-first-rotation
  slash/DOM convention.

## Landscape and harvest-intensity comparisons

Base scenarios across the five TSA instances (`replay_scenario_summary.csv`;
ecosystem pool; 20 periods; model curves):

| TSA | mean abs % | max abs % | final diff (MtCO2) | final rel % |
|---|---:|---:|---:|---:|
| TSA 24 | 1.38 | 3.75 | +79.56 | +3.75 |
| TSA 08 | 2.71 | 4.09 | +31.01 | +3.10 |
| TSA 16 | 2.16 | 3.63 | −8.55 | −1.03 |
| TSA 40 | 1.18 | 1.85 | +5.81 | +0.91 |
| TSA 41 | 1.77 | 3.18 | −0.26 | −0.06 |

Biomass base-scenario mean abs errors 1.05–2.20%; DOM 1.63–3.37%. Max absolute
ecosystem discrepancies across periods: TSA 24 79.56, TSA 08 50.45, TSA 16
32.68, TSA 41 16.77, TSA 40 12.89 MtCO2.

TSA 24 harvest-intensity comparison (same accounting; no-harvest from committed
records, tradeoff low/high schedules from the existing LP):

| scenario | harvest area (ha) | mean abs eco % | final diff (MtCO2) | max abs diff (MtCO2) |
|---|---:|---:|---:|---:|
| no harvest | 0 | 0.75 | +3.55 | 35.07 |
| low harvest (hl100 df0.5) | 370,962 | 0.75 | +2.99 | 35.15 |
| high harvest (hl100 df2.2) | 3,616,198 | 1.12 | +45.05 | 45.05 |
| base scenario | 6,849,943 | 1.38 | +79.56 | 79.56 |

The mean absolute and final positive bias increase at the high-harvest and
base-scenario intensities; low harvest is dominated by the same initial-state
and cycle errors as no harvest, with cancellations that make its final error
non-monotonic.

## Materiality relative to near-optimality and decision margins

`replay_materiality.csv` compares the absolute ecosystem-stock error (tCO2) to
the WP A near-optimal `delta_abs_tco2` medians for the same TSA and to the
near-opt reference baseline objective difference between low and high
displacement at hl=100:

| TSA/scenario | final error (MtCO2) | max error (MtCO2) | final / 0.1% δ | max / 0.1% δ | final / 5% δ | max / 5% δ | final / low–high df effect |
|---|---:|---:|---:|---:|---:|---:|---:|
| TSA 24 base | 79.56 | 79.56 | 61.8× | 61.8× | 1.24× | 1.24× | 0.297 |
| TSA 08 base | 31.01 | 50.45 | 124.5× | 202.5× | 2.49× | 4.05× | 0.124 |
| TSA 16 base | 8.55 | 32.68 | 21.1× | 80.7× | 0.42× | 1.61× | 0.139 |
| TSA 40 base | 5.81 | 12.89 | 19.5× | 43.2× | 0.39× | 0.86× | 0.050 |
| TSA 41 base | 0.26 | 16.77 | 1.25× | 79.9× | 0.03× | 1.60× | 0.003 |
| TSA 24 low harvest | 2.99 | 35.15 | 2.3× | 27.3× | 0.05× | 0.55× | 0.011 |
| TSA 24 high harvest | 45.05 | 45.05 | 35.0× | 35.0× | 0.70× | 0.70× | 0.168 |

(Median WP A deltas for TSA 24: 0.1% `1.29e6`, 1% `1.29e7`, 5% `6.43e7` tCO2;
TSA 08: `2.49e5`, `2.49e6`, `1.25e7`; TSA 40: `2.99e5`, `2.99e6`, `1.49e7`;
TSA 41: `2.10e5`, `2.10e6`, `1.05e7`; TSA 16: `4.05e5`, `4.05e6`, `2.02e7`.)

The residual is **material relative to the 0.1% near-optimal tolerance**
(20–200×) and reaches 1.2–4.1× the 5% tolerance in TSA 24/08 (max in TSA 16);
at the landscape level it is 5–30% of the low-vs-high displacement objective
effect for base scenarios (up to 53% for TSA 16 at the max period). It cannot
be dismissed as a small percentage of ecosystem carbon.

## Scientific interpretation and recommended manuscript revisions

- The original 14–38% harvested-landscape residual was a replay-harness bug
  (duplicate schedule events), not a ws3 model error; after the fix, cohort
  areas/ages and harvest-event areas match libCBM to machine precision and
  aggregate stock differences are 1.4–2.7% (ecosystem, period-mean absolute)
  for base scenarios.
- The remaining discrepancy is understood structurally: (i) a one-year curve
  registration offset (dominant for biomass), (ii) the 5-cycle reference-120
  curve DOM state vs direct libCBM initial/first-rotation slash transfers and
  actual harvest ages, accumulating over rotations (dominant for DOM/ecosystem),
  plus a small registered-curve simplification effect (≤0.48%).
- This residual is too large to claim exact managed-landscape validation and is
  material relative to tight near-optimal tolerances and up to ~30–53% of the
  displacement-driven objective contrast in some units. Do not present the
  corrected replay as validating exact decision thresholds. The paper should
  state the quantified residual, its structural causes, and its decision-level
  magnitude; it may still submit with explicit disclosure (handoff B4), but the
  quantitative near-threshold harvest claims should carry this structural
  uncertainty and the near-optimality interpretation should not imply
  sub-`1e6 tCO2` precision.
- Recommended wording for limitations: corrected replay closes the event/area
  ledger exactly; aggregate ecosystem stock differs by 1.2–2.7% period-mean
  absolute (max 3.6–4.1% in TSA 16/08/24; final +79.6 MtCO2 in TSA 24) due to
  curve age registration, cycle-vs-first-rotation DOM convention, harvest-age
  mismatch to the 120-yr reference rotation, and curve simplification; this
  residual is comparable to the 5% near-optimal tolerance and motivates
  caution about absolute optimal-harvest levels. Regenerating the full curve
  campaign with corrected registration/age-specific slash handling is out of
  scope for this submission and should be stated as future work if the
  quantitative discrepancy is deemed unacceptable by reviewers.
- Do not claim that the corrected replay "resolves" the managed-landscape
  validation in the sense of exact agreement: it resolves the harness bug and
  bounds/characterises the residual.

## Reproduce

```bash
cd fresh-yan
# corrected TSA 24 aggregate replay records (replace stale pre-fix records)
python scripts/replay_validation.py --tsa 24 --out-dir results/femic-tsa24/replay
# staged + detailed + multi-landscape/harvest-intensity diagnostics
python scripts/replay_diagnostics.py \
  --instances-root /srv/shared-data/gep/jupyterhub02-projects/femic/external \
  --out-dir results/replay-diagnostics --workers 4
# tests
python -m pytest tests/test_replay.py -q
```

Run time: replay_validation ~70 s; diagnostics ~4.5 min on the shared box
(4 workers for the six parallel scenarios; main detailed TSA 24 pass ~2 min).

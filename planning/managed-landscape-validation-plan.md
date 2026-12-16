# Harvested-landscape carbon validation (handoff WP B, issue #27)

Status: implementation plan recorded before code changes (2026-12-16).

## Scope

Diagnose and, where possible, close the harvested-landscape ws3↔libCBM replay
residual without redeveloping the carbon curve method. If exact agreement is not
achievable, quantify the residual by pool, development type, cohort, harvest event,
rotation, period, landscape and harvest intensity, and assess its materiality
relative to the WP A near-optimality tolerances and decision thresholds.

## Immediate finding to test

`scripts/replay_validation.py` calls `to_cbm_sit(fm, ...)` after `base_solve` has
applied the schedule to `fm`. `ws3.forest.ForestModel.to_cbm_sit` exports
`sit_events` from `fm.compile_schedule()`, so `sit_tables["sit_events"]` already
contains the base scenario events (with `disturbance_year = period*10` and all
ages). The harness then appends its own explicit events (`year = 10(p-1)+1`,
age-bounded) to that table, creating duplicate/offset events in libCBM. A clean
SIT export (before schedule application, or clearing `sit_events`) should remove
that confound and leave only curve-convention residuals.

## Staged diagnostics

1. Single dtype, single cohort, no harvest: compare initial stand libCBM
   trajectory with the ws3 cycle curve by pool/age (isolates initial-stand state
   vs curve convention).
2. Single dtype, single harvest: compare libCBM post-harvest trajectory with the
   ws3 curve-reset path at the reference 120 yr rotation and at an actual
   optimised harvest age (isolates pre-harvest state/slash transfer).
3. Single dtype, multiple rotations: repeat cuts and quantify per-rotation
   convergence/accumulation (reference 120 yr vs actual ages).
4. Multiple dtypes and cohorts: aggregate cancellation and per-dtype error.
5. Full TSA 24 base-scenario harvested-landscape replay with the corrected event
   input: area/age ledger check, aggregate stock errors by pool and period,
   per-dtype/cohort decomposition, harvest-event/rotation attribution, tCO2
   errors.
6. Selected harvested scenarios in additional TSA instances (base scenarios for
   additional units and a low- vs high-harvest trade-off schedule where cheap):
   landscape comparison and harvest-intensity dependence.

## Materiality

Compare replay stock/emission discrepancies (in tC and tCO2, absolute and
relative) against:
- WP A near-optimal objective tolerances (absolute delta in tCO2 per TSA and
  tolerance level);
- objective differences between competing schedules (e.g. baseline vs no harvest,
  baseline vs near-optimal extrema, low- vs high-displacement optima).

Do not infer decision error from a small percentage of total ecosystem carbon;
report both absolute tCO2 and decision-relevant margins.

## Outputs

- Corrected replay records under `results/femic-tsa24/replay/` (documented
  replacement of stale pre-fix records; old records remain in git history/v0.1.3).
- `results/replay-diagnostics/`: staged single-stand records, area-ledger
  verification, per-period/pool/dtype cohort error decomposition, landscape and
  harvest-intensity summaries, and materiality table.
- `scripts/replay_diagnostics.py` + tests; updated `planning/ws3-libcbm-replay-findings.md`
  and REPRODUCIBILITY/CHANGE_LOG.

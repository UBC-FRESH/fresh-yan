# Near-optimal harvest analysis (handoff WP A, issue #26)

Status: implementation, records, figures and findings complete (2026-12-16).
Findings: `planning/near-optimal-harvest-findings.md`.

## Scientific question

The five-TSA campaign shows that the emission-minimizing harvest level shifts with HWP
half-life and displacement assumptions. It does not yet show how tightly the carbon
objective constrains harvest volume under a *fixed* parameterization. This experiment
measures the range of cumulative utilized harvest volumes that remain within explicit
objective-degradation tolerances of the emission-minimizing optimum.

## Formulation

For a fixed TSA and HWP parameterization `(half_life, displacement_factor)`, let `X`
be the feasible set of the existing emission-minimizing Model I LP (same prescription
tree, coverage constraints, ±5% first-period-referenced even-flow constraints on
harvest area and volume, 85% utilization, 50/50 paper/solid allocation, paper
half-life 2 yr, zero paper substitution).

Let `e_i` be the coefficient of variable `i` in cumulative net system CO2 emissions
(tCO2) and `v_i` its coefficient in cumulative utilized harvest volume (m3). The
existing ws3 builder maximizes `z(x) = sum_i z_i x_i` with `z_i = -e_i`; therefore
the new implementation works directly with `e_i = -z_i` and minimizes `f(x)=e·x`.

Baseline:

```text
f* = min f(x), x in X
V* = v·x*
```

For each tolerance `delta` (tCO2), add one explicit epsilon row

```text
f(x) <= f* + delta
```

and solve two LPs over the unchanged feasible set:

```text
V_min(delta) = min v·x  s.t. x in X, f(x) <= f* + delta
V_max(delta) = max v·x  s.t. x in X, f(x) <= f* + delta
```

No weighted objective is used.

## Tolerances and normalized interpretation

Four tolerance definitions per parameter combination:

| label | definition | absolute delta (tCO2) |
|---|---|---|
| `exact` | exact optimum subject to documented numerical feasibility tolerance | `1e-5` tCO2 numerical feasibility slack (see numerical note) |
| `rel_0.1pct` | `0.001 * abs(f*)` | recorded per row |
| `rel_1pct` | `0.01 * abs(f*)` | recorded per row |
| `rel_5pct` | `0.05 * abs(f*)` | recorded per row |

Numerical feasibility note for `exact`: the epsilon row RHS is `f* + 1e-5` tCO2.
HiGHS primal feasibility tolerance is set explicitly to `1e-7` row-activity units and
recorded. A literal `f*` row was found to be numerically infeasible in 5 of 30
scenarios because the 73k-term row activity and the dot-product `f*` disagree by
~1e-7-5e-7 tCO2; `1e-5` tCO2 is ~1e-14 of `|f*|` and resolves that roundoff while
remaining far below the 0.1% tolerance (~1e5-1e6 tCO2). The exact absolute tolerance
and the observed feasibility residuals are recorded in every row; non-optimal solves
are never reported as optimal.

Because `f*` is negative and large in magnitude (background ecosystem sequestration
and substitution dominate), percentage tolerances on `abs(f*)` are **not** percentages
of climate impact. Each row records:

- `delta_abs_tco2 = epsilon * abs(f*)` (absolute tolerance);
- `delta_frac_initial_eco_c = delta / (E0_tC * 44/12)`, where `E0` is initial
  landscape ecosystem carbon (tCO2 denominator);
- `no_harvest_objective_tco2`: cumulative net system emissions of the no-harvest
  schedule under the same accounting (ecosystem-only, tCO2), computed from each
  unit's committed no-harvest ws3 record;
- `improvement_vs_no_harvest_tco2 = f_no_harvest - f*` (positive when the optimal
  harvest improves on no harvest);
- `delta_frac_improvement = delta / improvement_vs_no_harvest_tco2` only when the
  improvement exceeds a documented near-zero threshold
  (`max(1.0 tCO2, 1e-9 * abs(f*))`); otherwise the ratio is left blank with an
  explicit `improvement_ratio_flag = zero_or_near_zero`.

## Reference design

For each of the five TSA units (`femic-tsa08/16/24/40/41`):

- solid-wood half-life: 30 and 100 years;
- low displacement: 0.5 tC/tC;
- intermediate displacement: the half-life- and unit-specific `df50` read from
  `results/cross-tsa/cross_tsa_thresholds.csv`, rounded to the nearest 0.1 grid
  increment (half-up);
- high displacement: 2.2 tC/tC.

Reference combinations are deduplicated per unit after rounding. This yields 30
combinations (6 per TSA), 30 baseline solves and 240 epsilon-constrained extremum
solves.

## Implementation

New module `src/fresh_yan/near_optimal.py`:

1. Build the existing Model I problem once per `(tsa, half_life, displacement)` with
   `fresh_yan.tradeoff_grid.build_problem` (exact same feasible set as the archived
   campaign).
2. Extract from the compiled `ws3` `Problem`:
   - variable bounds (all continuous `[0,1]`);
   - all existing constraint rows (`cov_*`, even-flow rows) as one sparse matrix;
   - emissions coefficient vector `e = -problem._z`;
   - cumulative utilized harvest-volume vector `v` from each path leaf's compiled
     per-period `cflw_hv` coefficients (sum over periods).
3. Build one base `HighsLp` per scenario with that matrix. Each solve constructs a
   fresh `highspy.Highs` instance from the base model (`passModel`), sets the
   objective vector (emissions baseline, +V or -V extremum), and for extrema appends
   the single unscaled epsilon row. The compiled ws3 tree/matrix/coefficient vectors
   are reused; a fresh solver instance avoids pathological basis-reuse pivoting and
   the scaled-row stalls observed on several TSA instances.
4. Solve all scenarios in parallel across processes, one TSA model per worker task
   (existing project convention). Solver options mirror `ws3.opt` (`simplex`,
   `simplex_strategy=2`, explicit primal feasibility tolerance, `threads=1` per
   process worker) with a 120 s per-solve time limit and a presolve-off serial-simplex
   retry if a solve returns a non-optimal status. The epsilon row is unscaled (in
   tCO2 coefficient units); scaling it by `max(|e_i|)` was tested and rejected
   because the tight exact tolerance fell below scaled feasibility precision and
   stalled on several TSA instances.
5. Recompute all reported quantities from the returned solution vector
   (`f = e·x`, `V = v·x`) and independently from the applied ws3 schedule
   (`track_system_emission_v2`, `track_system_stock_v2`, `compile_scenario`) for
   verification and trajectory records.

## Outputs (stored separately from `results/femic-tsa*/tradeoff_grid/`)

- `results/near-optimal/near_optimal_summary.csv`: one row per scenario × tolerance
  (120 rows) with all required fields, statuses, solve times, feasibility residuals,
  normalized tolerance interpretations, and provenance.
- `results/near-optimal/near_optimal_trajectories.csv`: per-period harvest, ecosystem
  carbon, HWP stock and emission trajectories for baseline and every extremum.
- `results/near-optimal/near_optimal_baseline_reproduction.csv`: comparison of every
  new baseline objective/harvest volume with the committed 25,000-cell grid summary.
- `results/near-optimal/figures/near_optimal_intervals.pdf`: faceted interval plot
  normalized by each unit's volume-maximizing base scenario.
- `results/near-optimal/figures/near_optimal_pareto_extrema.pdf`: selected
  harvest-volume vs emissions-degradation extrema.
- `results/near-optimal/figures/near_optimal_tolerance_context.pdf`: normalized
  tolerance interpretation (initial carbon and no-harvest improvement).
- `planning/near-optimal-harvest-findings.md`: numerical findings and interpretation.

## Verification and tests

- Synthetic LPs with analytical solutions (positive/zero/negative optimum,
  exact-optimum degeneracy, zero-harvest lower bound, nested tolerance intervals).
- Real-model tests: baseline reproduction against committed grid cells, extrema
  satisfy original coverage/even-flow constraints and the epsilon tolerance,
  coefficient-based and tracked emissions agree, baseline lies inside intervals,
  `V_min <= V_max`, intervals nest with tolerance, provenance present.
- CLI: `fresh-yan near-optimal ...`; figures via `scripts/near_optimal_figures.py`.

## Reproduction commands

```bash
# 1. Records (all five TSAs; run on the shared box)
fresh-yan near-optimal --workers 15 --out-dir results/near-optimal

# 2. Figures
python scripts/near_optimal_figures.py --records-dir results/near-optimal \
  --out-dir results/near-optimal/figures
```

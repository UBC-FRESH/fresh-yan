# Near-optimal harvest analysis — findings (WP A, issue #26)

Date: 2026-12-16. Records: `results/near-optimal/` (provenance `fy_commit=bfa77a6`,
ws3 1.1.0a5, libcbm 2.10.2, HiGHS 1.15.1). Code: `src/fresh_yan/near_optimal.py`,
`scripts/near_optimal_figures.py`, tests `tests/test_near_optimal.py`.

## Experiment executed

30 reference combinations = 5 TSAs × half-lives 30/100 yr × displacement roles:

- low = 0.5 tC/tC;
- intermediate = the committed `results/cross-tsa/cross_tsa_thresholds.csv`
  df50 for that TSA/half-life rounded to the nearest 0.1 grid increment
  (0.8/1.0, 1.8/1.6, 1.8/1.6, 1.2/1.4, 0.6/1.5 for TSA 08/16/24/40/41 at
  hl 30/100);
- high = 2.2 tC/tC.

Each combination: 1 baseline emission-minimizing LP + 4 tolerances
(exact, 0.1%, 1%, 5% of `|f*|`) × 2 harvest extrema = 9 solves; 270 LP solves
total (30 baseline + 240 epsilon-constrained). All 120 scenario-tolerance rows
recorded as `optimal`. Of the 240 harvest extrema (two per row), 238 used the
default HiGHS configuration and two used the documented
`simplex_scale_strategy=0` fallback after default scaling returned `kUnknown`:
`TSA 40` hl 30 df 2.2 exact minimum and `TSA 24` hl 100 df 2.2 exact maximum.
All 30 baselines used the default configuration. Trajectories retained for
baseline + all extrema (5,400 period rows).

Tolerance definition: exact uses a documented `1e-5` tCO2 numerical feasibility
slack (HiGHS primal tolerance `1e-7`); relative tolerances use
`delta = epsilon × |f*|` exactly. The epsilon constraint is unscaled in tCO2
units. Normalized interpretation columns are recorded for every row:
`delta / initial ecosystem C (tCO2)` and, where the improvement over no harvest
is non-negligible, `delta / (f_no_harvest - f*)`.

## Verification

- Baseline reproduction against the committed 25,000-cell grid summary:
  max |objective difference| = `7.15e-7` tCO2 and max |harvest-volume
  difference| = `1.19e-7` m3 across all 30 combinations.
- Both extrema satisfy original constraints: max coverage/flow violation
  `1.34e-9` (coverage units); max variable-bound violation `7.24e-9`; max
  epsilon-constraint violation `9.54e-7` tCO2 (one row at 0.1% etc.); all
  recorded in `near_optimal_summary.csv`.
- Coefficient-based objective vs recomputed trajectories: max difference
  `0.052` tCO2 on objectives of order `1e8-1e9` tCO2; harvest coefficient vs
  tracked volume max difference `0.087` m3 on volumes of order `1e7-1e9` m3.
- Baseline lies inside every interval; `min <= max`; intervals nest
  monotonically with tolerance (tests `tests/test_near_optimal.py`).
- Exact-optimal harvest range is numerically negligible: max width
  `18.2` m3 = `1.94e-8` of the base scenario volume (TSA 24, hl 100, df 2.2).

## Principal numerical findings

### 1. Near-optimal harvest intervals are broad

Width as a fraction of each unit's volume-maximizing base scenario
(`n = 30` combinations per tolerance):

| tolerance | min | median | mean | max |
|---|---:|---:|---:|---:|
| exact (`1e-5` tCO2 slack) | 0 | ~0 | `1.6e-9` | `1.94e-8` |
| 0.1% of `|f*|` | 0.0047 | 0.0512 | 0.0546 | 0.1042 |
| 1% of `|f*|` | 0.0424 | 0.1706 | 0.1805 | 0.3068 |
| 5% of `|f*|` | 0.1583 | 0.3658 | 0.4033 | 0.6495 |

At 0.1% objective tolerance, the harvest range already spans 0.47–10.4% of
base-scenario volume; at 1%, 4.2–30.7%; at 5%, 15.8–65.0%. The baseline optimal
harvest lies inside these intervals, usually near their middle or one end.

### 2. Landscape contrasts are substantial

Median width (fraction of base) by TSA:

| TSA | 0.1% | 1% | 5% |
|---|---:|---:|---:|
| TSA 08 | 0.038 | 0.147 | 0.317 |
| TSA 16 | 0.067 | 0.232 | 0.518 |
| TSA 24 | 0.077 | 0.267 | 0.603 |
| TSA 40 | 0.058 | 0.182 | 0.387 |
| TSA 41 | 0.057 | 0.167 | 0.365 |

TSA 24 and TSA 16 have the widest flexibility (TSA 24 median width 60% of base
at 5%); TSA 08 the narrowest (32% at 5%). Half-life 100 yr has slightly wider
intervals than 30 yr (median width 6.4% vs 4.8% at 0.1%; 37.2% vs 35.9% at 5%).
High-displacement cells are wider than low-displacement cells (median width
0.1%: 6.6% vs 3.5% of base; 5%: 48.6% vs 29.7%).

### 3. Percentage tolerances are not percentages of climate impact

Because `f*` is large and negative (background ecosystem sequestration and
substitution; `-1.7e8` to `-1.46e9` tCO2), `delta = epsilon|f*|` is a small
fraction of initial ecosystem carbon:

- 0.1% tolerance: `delta` = 0.015–0.057% of initial ecosystem C (0.15–0.57 T
  tCO2 across units; absolute `delta` 1.7e5–1.46e6 tCO2);
- 1%: 0.15–0.57% of initial C;
- 5%: 0.73–2.84% of initial C (absolute `delta` 8.5e6–7.32e7 tCO2).

Relative to the improvement over no harvest (`f_no_harvest - f*`), the same
tolerances range much more widely: median `delta/improvement` is 0.38% at 0.1%,
3.8% at 1% and 19.1% at 5%; at low displacement the ratio reaches 6.53 (i.e. a
5% objective tolerance is 6.5× the entire modelled improvement over no
harvest for TSA 24 hl 30 df 0.5). Thus the objective-relative tolerance is a
weak constraint exactly where the optimal solution is near the no-harvest end.

Two TSA 16 low-displacement combinations (hl 30 and 100, df 0.5) have a
zero-harvest baseline optimum and effectively zero improvement over no harvest
(`3.6e-7` tCO2, flagged `zero_or_near_zero`); improvement-relative ratios are
left blank. Nevertheless, the 5% tolerance still allows up to 15.8% (hl 30)
and 21.8% (hl 100) of base-scenario harvest volume at negligible objective cost
relative to initial carbon.

### 4. Does HWP parameter uncertainty remain important after allowing near-optimality?

Yes at 0.1% and 1% tolerances, but the conclusion weakens at 5%. Across all 10
TSA × half-life panels, the low-displacement and high-displacement near-optimal
intervals are disjoint at 0.1% and 1% (minimum low–high gap 16.4 and 4.5
percentage points of base volume respectively). At 5%, they overlap in 8 of 10
panels (the remaining gaps are 4.7 and 3.0 percentage points), because the
near-optimal flexibility at 5% becomes comparable to or larger than the
displacement-driven change in the baseline optimum (baseline low→high gap
median 35.6 percentage points of base, range 22.7–61.4).

### 5. Carbon performance is comparatively insensitive to substantial harvest changes

At 0.1% of `|f*|` (≤0.057% of initial ecosystem carbon), harvest can move by
roughly 5% of base-scenario volume (median) and up to 10.4%. At 5% of `|f*|`
(≤2.84% of initial ecosystem carbon), harvest can move by 37% of base volume
(median) and up to 65%. Therefore, for a fixed HWP parameterization, many
substantially different harvest levels deliver nearly identical modelled net
emissions. This supports distinguishing (i) sensitivity of the optimum to HWP
parameters from (ii) the flatness of carbon performance around that optimum and
(iii) flexibility for other management objectives.

## Recommended manuscript revisions (coordinate with ChatGPT / PR #21)

- Report the near-optimal experiment in Results/Discussion as a direct test of
  objective flatness, with a table or figure of widths by tolerance and unit.
  Lead with the range (median 5%/17%/37% of base at 0.1/1/5%) and the exact
  degeneracy (negligible).
- Explicitly state that 0.1/1/5% tolerances are percentages of `|f*|`, not of
  climate impact, and give the normalized context (≤0.06% / ≤0.57% / ≤2.84% of
  initial ecosystem C; improvement-relative ratios vary by two orders of
  magnitude and are undefined for the zero-harvest TSA 16 cells).
- Add the low-displacement caveat: for TSA 16 hl 30/100 df 0.5 the baseline is
  zero harvest with zero improvement over no harvest; any 5% tolerance opens
  16–22% of base harvest volume.
- Frame the HWP-parameter interpretation carefully: parameter uncertainty still
  separates near-optimal intervals at 0.1–1%, but at 5% the intervals overlap
  low-vs-high in 8/10 panels, so the headline "not identifiable" claim is
  strengthened for small tolerances and qualified for loose ones.
- Mention the numerical-method detail (exact tolerance = 1e-5 tCO2 feasibility
  slack; two of 240 extrema used the no-matrix-scaling fallback) in supplementary
  methods/reproducibility, not main text.

## Limitations and unresolved items

- Only 30 reference combinations (two half-lives × three displacement roles per
  TSA); the full 25,000-cell grid was not re-solved near-optimally.
- No continuous Pareto frontier was computed; the extrema at four tolerances
  are recorded (the Pareto-extrema figure shows the envelope, not a dense
  frontier).
- The no-harvest objective is computed from committed `no_harvest_ws3.csv`
  ecosystem stock (period 20) and model initial stock; HWP pools are zero and
  substitution zero by construction, consistent with the accounting.
- Exact-optimal interval widths depend on the documented `1e-5` tCO2 numerical
  slack; at this scale harvest variation is ≤ `1.9e-8` of base volume.

## Reproduction commands

```bash
cd fresh-yan
# Records (≈5 min on 72-core box with 20 workers)
fresh-yan near-optimal --workers 20 --threads-per-worker 1 \
  --out-dir results/near-optimal
# Figures
python scripts/near_optimal_figures.py --records-dir results/near-optimal \
  --out-dir results/near-optimal/figures
# Tests
python -m pytest tests/test_near_optimal.py -q
```

Records and figures:
- `results/near-optimal/near_optimal_summary.csv`
- `results/near-optimal/near_optimal_trajectories.csv`
- `results/near-optimal/near_optimal_baseline_reproduction.csv`
- `results/near-optimal/figures/near_optimal_intervals.pdf`
- `results/near-optimal/figures/near_optimal_pareto_extrema.pdf`
- `results/near-optimal/figures/near_optimal_tolerance_context.pdf`

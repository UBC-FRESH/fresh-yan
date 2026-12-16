# fresh-yan

Open, reproducible code, data, and results for the CJFR manuscript:

> Paradis, G., Coupland, K., Ghasemi, E., Ghotb, S., & Yan, W. (in preparation).
> The climate-optimal harvest level is not identifiable from current HWP evidence:
> a five-landscape optimization test in British Columbia, Canada.
> *Canadian Journal of Forest Research*.

Built on [`ws3`](https://github.com/UBC-FRESH/ws3) (forest estate simulation and
optimization) and [`libcbm_py`](https://github.com/cat-cfs/libcbm_py) (forest carbon
budget model), using five interior British Columbia timber supply areas (TSA 08,
16, 24, 40 and 41) as the case study.

## Why this exists

The climate benefit of harvesting depends on how long harvested wood products (HWPs)
stay in use (half-life) and how strongly they displace emissions-intensive materials
(displacement factor). Both parameters are deeply uncertain, and the manuscript shows
that they drive the optimal management regime between conservation and intensive
harvest. This package makes every figure and table in the paper reproducible from
tracked records: the model code, the inputs, the scenario grids, and the analysis that
turns records into results.

## What it does

- **No-harvest validation.** Compares ws3's carbon yield-curve approach against
  direct libCBM runs on the five real model landscapes (stocks and net emissions).
- **Base scenario.** Maximizes even-flow harvest volume (harvest area, harvest volume,
  growing stock) over the 200-year horizon, for each of the five units.
- **Emission-minimizing trade-off grid.** Optimal harvest under the net-emission
  objective across HWP half-lives and displacement factors.
- **Sensitivity grids.** 5,000-cell (half-life x displacement) optimal-harvest grids
  per unit, feeding the manuscript's five-unit surface maps.
- **Near-optimal harvest analysis.** Epsilon-constrained min/max utilized harvest
  under exact, 0.1%, 1% and 5% of `|f*|` objective tolerances for 30 reference
  combinations across the five TSAs (`results/near-optimal/`).
- **Cross-TSA analysis.** Transition thresholds (mid-point and 10-90% bands),
  reset-residual bounds and the literature overlay for the five units.
- **Structural robustness.** One-at-a-time variants (even-flow width, horizon, wood
  allocation) re-run on the campaign model.
- **Harvested-landscape replay diagnostics.** Corrected ws3-to-libCBM replay harness
  and staged/landscape validation records (`results/replay-diagnostics/`,
  `results/femic-tsa24/replay/`), with residual and materiality quantification.
- **Pre-submission audit.** Machine-readable claim, provenance, denominator,
  threshold and artifact checks (`results/audit/`).
- **Manuscript figures and tables** regenerate from the tracked records via tracked
  commands.

## Status and releases

- **Archived release:** `v0.2.0-rc1` (git tag `v0.2.0-rc1`, main commit `698b136`,
  package version `0.2.0rc1`; Zenodo DOI
  [10.5281/zenodo.25268482](https://doi.org/10.5281/zenodo.25268482)). It adds the
  near-optimal harvest analysis, corrected harvested-landscape replay and
  diagnostics, pre-submission reproducibility/numerical audit, corrected
  cross-TSA/no-harvest figure records, and documentation cleanup (merged PRs
  #30-#33). See `RELEASE_NOTES.md` and `planning/release-candidate-v0.2.0rc1.md`.
- **Previously archived release:** `v0.1.3` (git tag `v0.1.3`, commit `618b47a`;
  Zenodo DOI [10.5281/zenodo.23518081](https://doi.org/10.5281/zenodo.23518081)).
  It contains the five-TSA campaign records: no-harvest validation, base scenarios,
  emission-minimizing grids, cross-TSA analysis and structural robustness
  (`results/femic-tsa*/`, `results/cross-tsa/`). Archived releases `v0.1.0`-`v0.1.3`
  used the historical package metadata version `0.0.1`.

**Version provenance:** the archived release version is identified by its git tag
and Zenodo DOI; the package version is in `pyproject.toml` / `__version__`; every
record carries the generating git commit (`fy_commit`), package version at generation
(`fy_version`), and dependency versions (`ws3_version`, `libcbm_version`, plus
`highs_version` where recorded). Records generated during candidate development
before the package version bump retain `fy_version=0.0.1`; their authoritative code
identity is `fy_commit` and the dependency pins in
`results/experiments/REPRODUCIBILITY.md`.

## Quick start

```bash
pip install -e ".[dev]"
fresh-yan --help
fresh-yan no-harvest          # regenerates results/no_harvest/*
python -m pytest              # package, accounting, record, WP A/B/C tests
```

See `results/experiments/REPRODUCIBILITY.md` for the full record regeneration
commands and the audited environment.

## Related

- [`msc_walter_yan`](https://github.com/UBC-FRESH/msc_walter_yan) — the original MSc
  modelling repository (TSA 24 ws3 model, carbon yield curve generation, notebooks).
- [`ws3`](https://github.com/UBC-FRESH/ws3) — wood supply simulation and optimization.
- [`yan-yancun-masc-thesis-paper`](https://github.com/UBC-FRESH/yan-yancun-masc-thesis-paper)
  — manuscript sources.

## License

MIT, Copyright (c) 2026 UBC FRESH Lab.

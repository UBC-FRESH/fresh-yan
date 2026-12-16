# Release `v0.2.0-rc1` (issue #29, WP D)

Date: 2026-12-16. Status: **released and archived**. PRs #30 (WP A), #31 (WP B),
#32 (WP C) and the WP D PR were merged into `main` in dependency order
(`698b136`); release tag `v0.2.0-rc1` is published with Zenodo DOI
[10.5281/zenodo.25268482](https://doi.org/10.5281/zenodo.25268482). The archived
`v0.1.3` release and its Zenodo DOI (`10.5281/zenodo.23518081`) are untouched.

## Release identity

- Release tag: `v0.2.0-rc1` (main commit `698b136`; published/archived 2026-12-16).
- Package version: `0.2.0rc1` (`pyproject.toml`, `fresh_yan.__version__`).
- Historical package metadata: archived `v0.1.0`-`v0.1.3` and records generated
  before this candidate carried `0.0.1`; records' authoritative generating code is
  `fy_commit`; dependency versions are recorded in each CSV and in
  `results/experiments/REPRODUCIBILITY.md`.
- Environment pins: Python 3.12; numpy 2.5.4, pandas 3.0.6, scipy 1.18.1,
  matplotlib 3.11.2, geopandas 1.2.0, rasterio 1.5.2, fiona 1.10.1, highspy 1.15.1,
  libcbm 2.10.2, ws3 1.1.0a5 from commit `a267f02` (installed source verified);
  five femic instance pins `9032dc9`, `1d7f5f8`, `8b29bb9`, `7de7927`, `efa2c0d`.

## Included changes and verified records

- **WP A — near-optimal harvest (issue #26, PR #30)**:
  `src/fresh_yan/near_optimal.py`, CLI `fresh-yan near-optimal`,
  `scripts/near_optimal_figures.py`, `tests/test_near_optimal.py`,
  `results/near-optimal/` (summary 120 rows, trajectories 5,400 rows, baseline
  reproduction 30 rows, figures), `planning/near-optimal-harvest*.md`.
  Verification: 270 LP solves all optimal; baseline matches committed grid to
  7.2e-7 tCO2/1.2e-7 m3; exact range <=1.9e-8 of base; 0.1/1/5% interval widths
  median 5.1/17.1/36.6% of base; clean record provenance `bfa77a6`. Findings note
  corrected to 0.47–10.4% minimum/range at 0.1% tolerance and two of 240 extrema
  using the documented no-matrix-scaling fallback.
- **WP B — harvested-landscape replay fix/diagnostics (issue #27, PR #31)**:
  `src/fresh_yan/replay.py`, fixed `scripts/replay_validation.py`,
  `scripts/replay_diagnostics.py`, `tests/test_replay.py`,
  regenerated `results/femic-tsa24/replay/` and `results/replay-diagnostics/`
  (staged single-stand/multi-dtype, full TSA 24 decomposition, 4 additional TSA
  base replays, low/high harvest intensities, lineage-aware rotation/dtype/cohort
  decomposition, materiality), findings note.
  Verification: area/event ledger exact to 1.4e-9 ha; corrected TSA 24 base mean
  abs ecosystem/biomass/DOM 1.38%/2.20%/1.63%; rotation history carried through
  libCBM split lineage (never-harvested area non-increasing; ecosystem mean abs
  rel 2.27/2.04/4.27/8.08% for rotations 0/1/2/3) and cohort ages preserved before
  area/stock zero-fill; remaining residual characterized and disclosed as material
  relative to tight near-optimal tolerances; clean record provenance `4631937`
  (corrected replay) and `7fcef65` (lineage-aware diagnostics).
- **WP C — reproducibility/numerical audit (issue #28, PR #32)**:
  `scripts/repro_audit.py`, `tests/test_audit.py`, `results/audit/` (22/22 claims
  verified, statuses derived from measured values/acceptance criteria with
  failure-mode test), `planning/pre-submission-audit-report.md` including isolated
  compile of manuscript PR #21 at `b36f21b` and proposed corrections (critical
  stale `hs_mh.pdf`, figure labels/units, overfull boxes, CJFR formatting/blinding
  gaps, p-value caveat, version/provenance notes). Clean audit code/records
  provenance `289e074` (`fy_version=0.2.0rc1`).
- **Figure/record closeout:**
  corrected `tsa_overlay.pdf` legend citation (Smyth et al. 2017/2020) and
  transition-midpoint axis label (tC/tC); corrected `cross_tsa_thresholds.pdf`
  transition title/ylabel and TSA labels; changed no-harvest emissions ylabels in
  all five units to annual net flux (tC yr^-1). Regenerated cross-TSA tables and
  five-TSA no-harvest records/figures with identical numeric values and refreshed
  provenance (`fy_commit=289e074`).
- **WP D — repository cleanup/release preparation (issue #29)**:
  README author order (Paradis, Coupland, Ghasemi, Ghotb, Yan), release/package/
  commit/dependency distinction, accurate supplementary/docs/ROADMAP/RELEASE_NOTES,
  `records.py` dirty check includes `scripts/`, package version `0.2.0rc1`, tests
  for documentation/candidate state.

## Release gate (completed)

1. Merged PRs in dependency order (#30 → #31 → #32 → WP D PR); `main` tree matches
   the verified candidate tree (`698b136`).
2. `ruff check .` clean and full `pytest` passed (44 tests); audit records refreshed
   at `0.2.0rc1` and all 22 claims verified; new records carry clean provenance.
3. Manuscript PR #21 (branch head updated) cites the new archived release DOI in its
   data-availability statement; archived `v0.1.3` remains immutable.
4. Updated `planning/manuscript-handoff.md`,
   `results/experiments/REPRODUCIBILITY.md` and `README.md` from candidate to
   archived with release tag and DOI. Published GitHub release `v0.2.0-rc1`; Zenodo
   archived record `25268482` with DOI `10.5281/zenodo.25268482`.

## Unresolved limitations carried into candidate

- WP B replay still has a structural residual (up to ~80 MtCO2 final TSA 24
  ecosystem stock, mean abs 1.38%; material vs 0.1% near-optimal tolerance and
  up to 53% of displacement effect in TSA 16) that must be disclosed and may
  require curve regeneration/age-specific slash handling in future work.
- WP A covers 30 reference combinations (not the full 25,000-cell grid) and no dense
  continuous Pareto frontier.
- Manuscript PR #21 has not yet integrated WP A/B results; compile/format corrections
  are proposed in `planning/pre-submission-audit-report.md` for ChatGPT/author
  workflow.
- Two pre-existing legacy record files carry `+dirty` provenance and local working
  tree contains pre-existing uncommitted provenance-only record edits/untracked
  replay debug files; archived v0.1.3 remains the clean historical reference.

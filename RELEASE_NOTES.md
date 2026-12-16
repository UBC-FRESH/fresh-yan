# fresh-yan Release Notes

Release version = git tag and Zenodo DOI. Package version = `pyproject.toml` /
`fresh_yan.__version__`. Each computational record also carries the generating git
commit (`fy_commit`) and dependency versions (`ws3_version`, `libcbm_version`, and
`solver` / `highs_version` where recorded). These identifiers are distinct; see the
Version provenance section of `README.md` and
`results/experiments/REPRODUCIBILITY.md`.

## `v0.2.0-rc1` — release candidate (unreleased; not tagged or archived)

Package version: `0.2.0rc1`. Status: prepared on branch
`issue-29-release-prep`; PRs #30-#33 are ready for review and have not been merged
into `main`. No candidate tag or Zenodo DOI has been created; the archived `v0.1.3`
release is untouched.

Candidate contents (all verified before inclusion):

- **Near-optimal harvest analysis (WP A, issue #26 / PR #30):**
  `src/fresh_yan/near_optimal.py`, CLI `fresh-yan near-optimal`, 30 reference
  combinations across five TSAs (half-lives 30/100 yr; low/intermediate-df50/high
  displacement), exact + 0.1%/1%/5% `|f*|` tolerances, 270 optimal LP solves,
  `results/near-optimal/` records and vector figures, findings note.
  Baselines reproduce the committed grid to 7.2e-7 tCO2 / 1.2e-7 m3; exact harvest
  range <=1.9e-8 of base; 0.1%/1%/5% intervals span median 5.1%/17.1%/36.6% of base.
  Findings note corrected to 0.47–10.4% minimum/range at 0.1% tolerance and two
  of 240 extrema using the documented no-matrix-scaling fallback.
- **Harvested-landscape replay fix and characterization (WP B, issue #27 / PR #31):**
  fixes duplicate/offset schedule events in `scripts/replay_validation.py` via
  `fresh_yan.replay.replay_tables`; regenerates corrected TSA 24 replay records
  (mean abs ecosystem/biomass/DOM 1.38%/2.20%/1.63%; old stale records
  7.13%/38.59%/3.09%); adds staged single-stand, multi-dtype, per-TSA base,
  low/high harvest-intensity, rotation/dtype/cohort decomposition and materiality
  records under `results/replay-diagnostics/`. Rotation attribution carries
  harvest counts through libCBM split lineage (never-harvested area non-increasing;
  ecosystem mean abs rel 2.27/2.04/4.27/8.08% for rotations 0/1/2/3) and cohort
  records coalesce ws3/cbm ages before zero-filling area/stocks. Remaining residual
  is characterized (curve age registration, cycle-vs-first-rotation DOM/slash +
  harvest-age dependence, curve simplification) and is material relative to tight
  near-optimal tolerances; see `planning/managed-landscape-validation-findings.md`.
- **Pre-submission reproducibility/numerical audit (WP C, issue #28 / PR #32):**
  `scripts/repro_audit.py` + `results/audit/` verify 22/22 handoff claims, with
  each verification status derived from measured comparisons/acceptance criteria
  (mismatched/unverifiable inputs report `mismatch`), plus environment/instance/
  record provenance, base denominators, threshold interpolation, curve bounds,
  no-harvest/zero-harvest/robustness/evidence checks, and artifact hashes; report
  includes isolated compilation audit of manuscript PR #21 with proposed
  figure/text corrections. Clean audit code/records provenance `289e074`
  (`fy_version=0.2.0rc1`).
- **Figure/record closeout:** corrected overlay legend citation (Smyth et al.
  2017/2020), transition-midpoint terminology and tC/tC units, TSA labels, and
  annual no-harvest flux units (tC yr^-1) across all five units; regenerated
  cross-TSA tables, overlay/threshold figures and no-harvest records without
  numeric changes (`fy_commit=289e074`).
- **Repository cleanup and release preparation (WP D, issue #29):**
  README author order synchronized to the manuscript (Paradis first, Coupland
  second); release/package/commit/dependency version distinctions documented;
  supplementary documentation made accurate (no curated supplementary pages are
  currently built or referenced by the manuscript); `records.py` dirty-status scope
  extended to `scripts/`; package version bumped to `0.2.0rc1` for the candidate
  (existing records retain their generation-time `fy_version=0.0.1`, with
  authoritative `fy_commit`).

Verification gate: `ruff check .` clean; `pytest` passes (see final handoff);
records carry clean provenance (`fy_commit` without `+dirty` for WP A:
`bfa77a6`; WP B corrected replay: `4631937`, lineage-aware diagnostics:
`7fcef65`; WP C audit code/records and figure/no-harvest closeout: `289e074`;
WP D changes are documentation/versioning and do not regenerate scientific
records).

## `v0.1.3` — archived (2026-10-20)

- Git tag: `v0.1.3` (commit `618b47a`); package metadata version: `0.0.1`.
- Zenodo DOI: [10.5281/zenodo.23518081](https://doi.org/10.5281/zenodo.23518081).
- Five-TSA campaign records (25,000 emission-minimizing scenarios), corrected
  no-harvest end-of-period comparison, species-composition figure correction, VRI
  vs THLB reconciliation and THLB landbase verification records. This archive is
  preserved unchanged.

## Earlier archived releases

| Release | Git tag | Zenodo DOI | Package metadata |
|---|---|---|---|
| `v0.1.2` | `0093243` | 10.5281/zenodo.23358263 | 0.0.1 |
| `v0.1.1` | `c153b84` | 10.5281/zenodo.23357773 | 0.0.1 |
| `v0.1.0` | `c1bd2b5` | 10.5281/zenodo.23357325 | 0.0.1 |

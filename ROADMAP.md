# Roadmap

| Phase | Scope | Status |
|---|---|---|
| P1 | Scaffold: repo, package skeleton, CLI, CI, inputs (`data/`, `curves/`) | done (2026-10-11) |
| P2 | Records: no-harvest comparison; base max even-flow harvest scenario | done (2026-10-11) |
| P3 | Harvest-consistent carbon curves + corrected (v2) accounting (issue #1) | done (2026-10-11) |
| P3b | Records: trade-off grid (bi-objective loop over half-life x displacement) | done (2026-10-11) |
| P4 | Records: sensitivity grid (3D-map inputs) + analysis scripts | done (2026-10-11) |
| P5 | `supplementary/` tree + manuscript figure/table builders | documentation updated 2026-12-16: no curated supplementary pages currently built/referenced; figure/table builders tracked |
| P6 | Releases `v0.1.0`-`v0.1.3` + Zenodo DOIs + manuscript availability statement | done (v0.1.3 archived: doi:10.5281/zenodo.23518081) |
| WP A | Near-optimal harvest analysis (handoff issue #26) | done on PR #30 (unreleased candidate) |
| WP B | Harvested-landscape replay fix + validation diagnostics (issue #27) | done on PR #31 (unreleased candidate) |
| WP C | Pre-submission reproducibility/numerical audit + PR #21 compile report (issue #28) | done on PR #32 (unreleased candidate) |
| WP D | Repository cleanup + `v0.2.0-rc1` release candidate preparation (issue #29) | prepared (not tagged/archived; pending PR review) |

The full modelling pipeline is orchestrated as a FreshForge workflow
(`workflows/pipeline.yaml`; provider `fresh_yan.pipeline`); record-only regeneration
is in `workflows/records.yaml`. Issue map is tracked in GitHub issues.

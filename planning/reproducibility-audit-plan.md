# Pre-submission reproducibility and numerical audit (handoff WP C, issue #28)

Status: implementation plan recorded before audit code/records (2026-12-16).

## Scope

Independently verify the manuscript/code claims identified in the handoff, audit
model-instance and software provenance, baseline denominators, threshold
interpolation/normalization, curve residual and simplification bounds, and
reproducibility of the archived and newly generated records/figures. Do not
modify the manuscript main branch, Overleaf, or PR #21; report proposed
manuscript corrections through durable audit records and findings.

## Checks

1. **HWP accounting equations**: verify constants and recurrence/credit formula
   against `accounting.py` (`u=0.85`, 50/50 split, 2-yr paper half-life,
   `0.425 u*0.5` effective credit, single 44/12 conversion, telescoping).
2. **Even-flow semantics**: inspect `ws3._normalize_cflw_e` / `build_problem`
   to confirm the 5% band is anchored to first-period output, not consecutive
   periods.
3. **No-harvest claims**: recompute per-TSA sampled flux signs, mean absolute
   paired flux difference (tC), TSA 24 period-0/period-1 ecosystem carbon and
   stock differences.
4. **TSA 16 zero-harvest**: count zero-harvest grid cells, displacement-factor
   distribution and >0.5 count.
5. **Canadian displacement interval**: verify grid coverage for Smyth et al.
   general-use (0.45-0.54) and building-only (2.1-2.2) assumptions and compare
   `decision_under_evidence.csv` extrema to grid recomputation.
6. **Robustness experiment**: verify six configurations including baseline and
   the reported low-vs-high displacement suppression ratio.
7. **Baseline denominators and thresholds**: recompute base totals, threshold
   df10/df50/df90/rmin/rmax from grid summaries using the documented algorithm,
   and compare committed threshold records.
8. **Curve residual/simplification**: recompute net phantom-carbon bounds as
   percent of initial ecosystem carbon; verify ws3 registered-curve
   simplification epsilon (`1e-2`).
9. **Model instance provenance**: compare materialized instance HEADs with the
   campaign config pins; check ws3 section files and curves provenance.
10. **Environment/provenance**: compare installed package/dependency versions
    with pins; scan tracked records for provenance completeness and dirty marks;
    flag legacy/dirty or untracked artifacts.
11. **New WP A/B artifacts**: invariant checks on near-optimal summary,
    replay diagnostics, corrected replay records, and SHA256 artifact manifest.

## Outputs

- `scripts/repro_audit.py`
- `results/audit/*.csv` (provenance-carrying machine-readable audit tables)
- `planning/pre-submission-audit-report.md` (WP C + WP D/E findings, compile
  diagnostics, proposed manuscript corrections)
- `tests/test_audit.py` (fast checks on audit outputs)

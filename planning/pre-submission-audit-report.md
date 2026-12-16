# Pre-submission reproducibility and numerical audit report (WP C + WP E, issue #28)

Date: 2026-12-16. Audit script: `scripts/repro_audit.py`; records:
`results/audit/` (see `claim_checks.csv`, `environment.csv`,
`instance_provenance.csv`, `base_denominators.csv`,
`threshold_reproduction.csv`, `curve_residual_bounds.csv`,
`no_harvest_checks.csv`, `zero_harvest_checks.csv`, `robustness_checks.csv`,
`evidence_decision_checks.csv`, `provenance_audit.csv`,
`artifact_manifest.csv`).

Manuscript audit target: PR #21 branch
`paper/submission-readiness-2026-12-15` at `b36f21b`, extracted read-only to
`/tmp/opencode/manuscript-pr21` (manuscript main c497b2a, live Overleaf, and
PR #21 were not modified or merged).

## 1. Independent verification of the handoff/ChatGPT-identified claims

All 22 machine-checked claims in `results/audit/claim_checks.csv` are
**verified** against code/records. Each status is derived from its computed
value and an explicit acceptance criterion (not a literal); mismatch/unverifiable
inputs are reported as `mismatch`, with regression tests in `tests/test_audit.py`:

- **Accounting (code/TeX alignment):** `u=0.85`, 50/50 paper/solid split,
  paper half-life 2 yr, solid-only credit, `0.425` effective credit per tC
  harvested `M_t`, exact survival `2**(-dt/hl)`, one 44/12 conversion, and
  telescoping identity match `accounting.py`/`tradeoff_grid.py` and the
  corrected manuscript equations (Eqs. 9, 12, 8, 7, 17, 18, 15, 14).
- **Even-flow:** `ws3.forest._normalize_cflw_e` with legacy
  `(eps_dict, ref_period=1)` gives ref period 1 for all periods (verified
  `refs=[1]`); the 5% band is first-period-referenced, not consecutive. The
  manuscript Eq. (3) describes this correctly.
- **No-harvest flux signs/units:** TSA 08 ws3 net flux is positive at sampled
  periods 14–20 (libCBM 15–20); TSA 41 positive at 13–19 (libCBM 13–18); TSAs
  16/24/40 remain sinks at all sampled periods. Mean absolute paired flux
  discrepancy = 13,703.1 (TSA 41) to 142,859.2 tC (TSA 24) per sampled year
  (manuscript rounds to 1.37e4–1.43e5 tC). Code samples annual flux at
  timestep 10p (`total_emission - gross_growth`), not cumulative decadal stock
  change; the manuscript text is correct.
- **TSA 24 carbon values:** period-0 ecosystem C = 703.427 MtC
  (`five_tsa_attributes.csv`), end-of-period-1 = 711.445 MtC (ws3 no-harvest
  record); Table no-harvest values (0.711/1.025, 0.216/0.416, 0.495/0.610 e9
  tC) match period 1/20 records; final-period diffs 0.095%/0.735%/0.814% match
  the text's 0.1%/0.7%/0.8% (ecosystem/biomass/DOM).
- **TSA 16 zero-harvest:** exactly 1,446 zero-harvest cells, max df = 1.1,
  293 cells >0.5, 153 at df=0.5, 5 at df=1.1; TSA 08 has 0. Manuscript statement
  (1,446; up to 1.1) is correct.
- **Canadian displacement interval:** general-use 0.45–0.54 contains only grid
  df=0.5; building-only 2.1–2.2 contains df=2.1 and 2.2. Table evidence values
  match `decision_under_evidence.csv` and independent grid recomputation to
  max 8.6e-17.
- **Robustness:** six configurations including baseline; low-vs-high volume
  ratios 2.87–10.30 (text 2.9–10.3) verified.
- **Baseline denominators/thresholds:** five base totals 0.281e9–1.410e9 m3;
  TSA 24 per-period area 326,188–360,523 ha; all 5,000-cell grids normalized by
  matching `base_scenario ohv.sum()`. Recomputing df10/df50/df90/rmin/rmax from
  grid summaries with the documented per-half-life range normalization matches
  committed `cross_tsa_thresholds.csv` to max 4.44e-16.
- **Curve residuals/simplification:** net phantom-carbon bounds range from
  −0.223% (TSA 16) to +2.299% (TSA 08) of initial ecosystem C (text −0.2% to
  +2.3%); registered-curve simplification epsilon = `1e-2` verified.
- **Instance provenance:** all five materialized femic instances are clean and
  at the expected campaign-config pins (`9032dc9`, `1d7f5f8`, `8b29bb9`,
  `7de7927`, `efa2c0d`); all five `output/ws3/tsa*.{lan,are,yld,act,trn}` files
  present; curves provenance records rotation 120, 700 steps, cycle mode,
  ws3 1.1.0a5, libcbm 2.10.2.
- **Environment:** numpy 2.5.4, pandas 3.0.6, scipy 1.18.1, matplotlib 3.11.2,
  geopandas 1.2.0, rasterio 1.5.2, fiona 1.10.1, highspy 1.15.1, libcbm 2.10.2,
  ws3 1.1.0a5 all match `pyproject.toml`. Installed ws3 is from
  `msc_walter_yan/ws3` at commit `a267f02` (the pyproject pin). Note the
  separately pulled `/home/gep/projects/ws3` checkout is at `b84a0ae` and is
  **not** the installed package; do not use it to interpret campaign results.
- **New WP A/B checks:** near-optimal 120/120 extrema optimal, baseline
  reproduction 7.2e-7 tCO2/1.2e-7 m3, exact width max 1.9e-8 of base; replay
  area ledger max diffs 1.4e-9 ha (total) and 5.8e-11 ha (harvest); corrected
  TSA 24 replay ecosystem mean abs 1.381%, final 79.56 MtCO2; materiality table
  present. Artifact manifest SHA256 covers 24 new record/figure artifacts.

### Audit issues/contradictions found (not silent hand-waves)

1. **Statistical p-values with n=5:** `threshold_attribute_correlations.csv`
   stores asymptotic `scipy.stats.spearmanr` p-values (e.g., ρ=1.0 gives
   p=1.4e-24; ρ=−0.8 gives p=0.104). Exact permutation p-values over 5! = 120
   permutations are 0.017 for ρ=1.0 and 0.133 for ρ=−0.8 (median ρ=0.9:
   0.083). Manuscript quotes p=0.10 for carbon density; conclusion unchanged,
   but the p-values should be labelled asymptotic/exact correctly or omitted
   with n=5. Recommend exact permutation p-values in text/supplement.
2. **Package/release version recording:** `__version__` and `pyproject.toml`
   are `0.0.1`, every record has `fy_version=0.0.1`, while release tags go to
   `v0.1.3` (Zenodo DOI 10.5281/zenodo.23518081). The archived release
   version is not recorded in records; only git commit + package 0.0.1 are.
   Must distinguish in documentation (WP D) without overwriting v0.1.3.
   **Resolved in the WP D release:** package version bumped to `0.2.0rc1`;
   archived release `v0.2.0-rc1` (main commit `698b136`, Zenodo DOI
   `10.5281/zenodo.25268482`); README/RELEASE_NOTES/REPRODUCIBILITY distinguish
   archived release tag+DOI, package version, record `fy_commit` and dependency
   versions; older archived records retain their historical `fy_version=0.0.1`.
3. **Provenance dirty scope:** `fresh_yan.records.git_commit()` checks dirty
   status only under `src/`, `curves/`, `data/`; tracked post-processing
   scripts can be modified without marking a record dirty. All 109 tracked CSVs
   under `results/` carry the four provenance columns, but two legacy records
   are marked dirty (`results/base_scenario/base_scenario.csv`
   `b8580d9+dirty`, `results/cross-tsa/figures/five_tsa_attributes.csv`
   `b492c7c+dirty`), and the working tree currently has uncommitted
   provenance-only modifications to `results/cross-tsa/five_tsa_attributes.csv`
   and `figures/five_tsa_map.pdf`, plus pre-existing untracked
   `results/femic-tsa24/replay/replay_stocks.csv/.pdf` (`3550413`). These are
   flagged rather than silently adopted.
4. **Archive content vs new results:** archived v0.1.3 predates WP A/B records;
   any manuscript integration of near-optimality/replay results requires a new
   release candidate/DOI and updated data-availability statement (handoff WP D).

## 2. WP E manuscript compilation and checks (PR #21 branch b36f21b)

Compiled from a read-only `git archive` extraction at `/tmp/opencode/manuscript-pr21`
with `pdflatex` (pass 1) → `bibtex` → `pdflatex` (pass 2–4). Result: **34 pages,
3.8 MB, exit 0**, BibTeX exit 0 (41 `\bibitem` entries); final pass has **no
undefined citations, no undefined references, and no unresolved label warning**
(label warning disappears after the final pass; the remaining acronym messages
are package Info first-use definitions, not missing acronyms).

- Limits: abstract 184 whitespace words (≤200) and no citations; body from
  Introduction through Discussion ≈5,618 words by `detex` including table/figure
  captions (≤6,000); 41 cited references in compiled bibliography (≤50);
  10 figures, 3 tables.
- Bibliography: 54 entries in `reference.bib`, 41 cited, 0 missing keys, 0
  undefined citations. New/corrected DOIs were checked against Crossref API for
  the 10 changed/new entries: titles, authors, journals, volumes, pages, years
  and DOIs match (minor punctuation/article-number conventions only; e.g.
  Smyth 2020 article 21; Dymond 2012 page field uses article number 8; title
  hyphen/minus spelling in Smyth 2017/Neilson 2008 cosmetic). No metadata error
  found; 13 uncited bib entries are harmless legacy entries.
- **Compile warnings/overfull boxes:**
  - `Overfull \hbox (36.76pt) lines 331–332` (Forest Inventory paragraph;
    inline `(\ac{VRI} $\rightarrow$ VDYP7/TIPSY ... $\rightarrow$ ...)`).
    Reword/remove inline arrows or allow line breaks.
  - `Overfull \hbox (29.77pt) lines 427–428` (long unbreakable `\texttt{results/
    cross-tsa/threshold\_attribute\_correlations.csv}`); shorten or use
    `\path`/`\url` with breakpoints.
  - `Overfull \hbox (3.39pt) lines 503–504` (Conclusion; minor reflow).
  - `Overfull \hbox (0.91pt) lines 385–399` (no-harvest table; minor width).
  - `Overfull \hbox (2.61pt) while output active` (page header/footer layout;
    minor template issue).
  - `!h float specifier changed to !ht` warnings on tables/figures using
    `[h!]`; switch to `[htbp]`/`[H]`.
  - pdfTeX PDF-version warnings for `framework.pdf`, `TSA_Map.pdf`, `hs_mh.pdf`
    (included PDF 1.7 vs max 1.5); non-fatal, flatten/resave if desired.
- **Figure/table/caption consistency findings (proposed corrections for
  ChatGPT's manuscript workflow):**
  1. **CRITICAL — `hs_mh.pdf` is a stale legacy-scenario figure.** The embedded
     figure shows harvested area ≈370–410k ha/period, volume ≈7.5–8.2e7 m3,
     growing stock ≈4–6.5e8 m3, whereas the femic TSA 24 base record and the
     manuscript text/caption values are area 326,188–360,523 ha, volume
     6.73–7.44e7 m3, growing stock 3.65e8→1.95e8 m3. Replace with the femic
     base-scenario plot generated from `results/femic-tsa24/base_scenario/
     base_scenario.csv` (fresh-yan `base_scenario.pdf` has an extra ecosystem-C
     panel; either include/adjust caption or regenerate a 3-panel version).
  2. **`tsa_overlay.pdf` stale legend/axis:** internal legend says "Smyth et al.
     2014/2017" although caption/text cite Smyth et al. 2017/2020; y-axis says
     "Flip mid-threshold df50 (tC/C)" (term "flip"; unit typo tC/C). Update
     figure source labels/axis at next regeneration; numbers/bands are correct.
  3. **`cross_tsa_thresholds.pdf` terminology/labels:** title "Harvest-flip
     displacement threshold by half-life" and y-axis "flip location, df50",
     legend uses `femic-tsa08` IDs; manuscript now uses "transition" and TSA
     labels. Raster matches committed fresh-yan output (byte hash differs only
     metadata); refresh labels/title while preserving values if figure is
     regenerated.
  4. **`no_harvest_emissions.pdf` units:** y-axis says "Emission (tC)" while
     the plotted values are sampled annual net fluxes (tC per year), as the
     caption clarifies. Change axis/caption to tC yr$^{-1}$ (or explicitly
     "annual net flux, tC yr$^{-1}$").
  5. **`TSA_Map.pdf`:** figure is a new five-unit regional map with basemap,
     but caption lacks source/credit and coordinate-system/projection note
     requested by the recorded CJFR guideline audit; add source/projection.
  6. **Consistent figures verified:** `no_harvest_stocks.pdf` and
     `no_harvest_emissions.pdf` hash-match TSA 24 no-harvest records;
     `five_unit_age.pdf`, `five_unit_species.pdf`, `five_tsa_surfaces.pdf`,
     `tsa_overlay.pdf` match committed fresh-yan output; `five_tsa_map.pdf`
     matches fresh-yan committed HEAD (local working tree has a provenance-only
     modified copy); `cross_tsa_thresholds.pdf` raster matches fresh-yan
     regenerated output.
  7. **Table no-harvest caption wording:** "average differences in the
     ecosystem and its distribution between the biomass and DOM stocks ..." is
     grammatically ambiguous; clarify "period-mean absolute percentage
     difference between ws3 and libcbm for ecosystem, biomass and DOM stocks".
- **CJFR submission-format items (relative to the guideline audit recorded in
  PR #21's `planning/submission-readiness-2026-12-15.md`; coordinate with
  author/ChatGPT, do not silently edit):** current source uses
  `\documentclass[preprint,12pt,authoryear]{elsarticle}` (single-spaced
  preprint), while CJFR guidelines recorded there call for double spacing
  (`review`/linestretch), abstract on page 2 after title page, continuous line
  numbering and page numbers (line numbers and page numbers are present), and
  double-anonymous review packaging for submissions after 2026-12-01 (current
  file contains identifying title page, names, affiliations, acknowledgments,
  CRediT and named repository; needs separate anonymized reviewer file/title
  page per publisher instructions). Section heading is `Methods` whereas the
  recorded guideline wording is `Materials and methods`; equations are numbered
  on the right, whereas the recorded guideline audit says left-numbered. All
  declarations (CRediT, competing interests, NSERC RGPIN-2023-04197, data
  availability v0.1.3 DOI, AI disclosure naming OpenCode/DeepSeek V4.1 Flash and
  ChatGPT) are present.
- **Integration gate:** PR #21 does not yet include WP A near-optimal results or
  WP B corrected replay results; its Limitations/Conclusion still say the
  cohort-exact replay is unresolved/future work. Once the computational PRs
  are reviewed/merged, integrate WP A/B numbers and caveats (material replay
  residual vs tight near-optimal tolerances; exact tolerance/normalization
  interpretation), update the archive version/DOI, and rerun the final
  compile/visual/CJFR checks.

## 3. Reproduction commands

```bash
cd fresh-yan
python scripts/repro_audit.py --out-dir results/audit
python -m pytest tests/test_audit.py -q
```

Manuscript compile (from an isolated extraction of the PR branch; do not edit
main/Overleaf):

```bash
git -C ../yan-yancun-masc-thesis-paper archive \
  origin/paper/submission-readiness-2026-12-15 | tar -x -C <tmpdir>
cd <tmpdir>
pdflatex -interaction=nonstopmode -halt-on-error manuscript.tex
bibtex manuscript
pdflatex -interaction=nonstopmode -halt-on-error manuscript.tex
pdflatex -interaction=nonstopmode -halt-on-error manuscript.tex
pdflatex -interaction=nonstopmode -halt-on-error manuscript.tex
```

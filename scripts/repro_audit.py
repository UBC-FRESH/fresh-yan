"""Pre-submission reproducibility and numerical audit (handoff WP C, #28).

Recomputes the claims and invariants listed in the handoff from the committed
records/code and writes machine-readable audit tables under ``results/audit/``.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from fresh_yan import __version__ as fy_version
from fresh_yan.records import with_provenance
from fresh_yan.tradeoff_grid import (
    CREDIT,
    HALF_LIFE_PAPER,
    PROPORTION_SOLID_WOOD,
    UTIL_RATE,
)

TSAS = ("tsa08", "tsa16", "tsa24", "tsa40", "tsa41")
EXPECTED_INSTANCE_PINS = {
    "tsa08": "9032dc9b513748ec2979358ac718d1f618643ba0",
    "tsa16": "1d7f5f8fc17c76620fe0c75abb145039c2dcb786",
    "tsa24": "8b29bb9bec53a1a8378ac67c3ef7a1a46702493e",
    "tsa40": "7de7927119bd67224fcaa94e6a4fb56f91d1444e",
    "tsa41": "efa2c0d9e80f956288faf5a4299dd3243a7e0bba",
}
PINNED = {
    "numpy": "2.5.4",
    "pandas": "3.0.6",
    "scipy": "1.18.1",
    "matplotlib": "3.11.2",
    "geopandas": "1.2.0",
    "rasterio": "1.5.2",
    "fiona": "1.10.1",
    "highspy": "1.15.1",
    "libcbm": "2.10.2",
    "ws3": "1.1.0a5",
}
INSTANCES_ROOT = "/srv/shared-data/gep/jupyterhub02-projects/femic/external"


def _git(repo: str | Path, *args: str) -> str:
    cmd = ["git", "-c", "safe.directory=*", "-C", str(repo), *args]
    try:
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()
    except Exception as exc:
        return f"ERROR: {exc}"


def _sha(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _write(df: pd.DataFrame, out_dir: str, name: str, **extra: str) -> None:
    extras = {k: v for k, v in extra.items() if k not in df.columns}
    with_provenance(df, **extras).to_csv(os.path.join(out_dir, name), index=False)


def _cross(dfs: np.ndarray, r: np.ndarray, level: float) -> float:
    idx = np.where(r >= level)[0]
    if len(idx) == 0:
        return float("nan")
    i = int(idx[0])
    if i == 0:
        return float(dfs[0])
    x0, x1 = float(dfs[i - 1]), float(dfs[i])
    y0, y1 = float(r[i - 1]), float(r[i])
    if y1 <= y0:
        return x1
    return x0 + (level - y0) * (x1 - x0) / (y1 - y0)


def thresholds_for(grid: pd.DataFrame, base_total: float) -> pd.DataFrame:
    rows = []
    for hl, sub in grid.groupby("half_life"):
        sub = sub.sort_values("displacement_factor")
        dfs = sub["displacement_factor"].to_numpy()
        r = sub["total_harvested_volume_m3"].to_numpy() / base_total
        r_min, r_max = float(r.min()), float(r.max())
        r_rel = (r - r_min) / (r_max - r_min) if r_max > r_min else np.zeros_like(r)
        rows.append(
            {
                "half_life": int(hl),
                "df10": _cross(dfs, r_rel, 0.1),
                "df50": _cross(dfs, r_rel, 0.5),
                "df90": _cross(dfs, r_rel, 0.9),
                "r_min_frac_base": r_min,
                "r_max_frac_base": r_max,
            }
        )
    return pd.DataFrame(rows)


def audit(out_dir: str = "results/audit") -> None:
    os.makedirs(out_dir, exist_ok=True)
    claim_rows: list[dict] = []

    def claim(
        cid: str,
        area: str,
        statement: str,
        value,
        evidence: str,
        status: str = "verified",
        note: str = "",
    ) -> None:
        claim_rows.append(
            {
                "claim_id": cid,
                "area": area,
                "statement": statement,
                "recomputed_value": str(value),
                "evidence": evidence,
                "status": status,
                "note": note,
            }
        )

    # --- 1. Accounting constants / formulas ---
    eff_credit = UTIL_RATE * PROPORTION_SOLID_WOOD * CREDIT
    claim(
        "hwp_effective_credit",
        "accounting",
        "0.425 effective displaced C per tC harvested merchantable C",
        round(eff_credit, 6),
        "src/fresh_yan/tradeoff_grid.py constants",
        "verified" if abs(eff_credit - 0.425) < 1e-12 else "mismatch",
    )
    claim(
        "hwp_parameters",
        "accounting",
        "u=0.85, 50/50 paper-solid, paper half-life 2 yr, solid credit only",
        f"u={UTIL_RATE}, prop_solid={PROPORTION_SOLID_WOOD}, "
        f"paper_hl={HALF_LIFE_PAPER}, credit={CREDIT}, paper df=0",
        "src/fresh_yan/tradeoff_grid.py; accounting.py",
        "verified"
        if (
            UTIL_RATE == 0.85
            and PROPORTION_SOLID_WOOD == 0.5
            and HALF_LIFE_PAPER == 2
            and CREDIT == 1.0
        )
        else "mismatch",
    )
    acc = Path("src/fresh_yan/accounting.py").read_text()
    has_decay = "2.0 ** (-fm.period_length / half_life_solid_wood)" in acc
    has_single_conv = acc.count("44.0 / 12.0") >= 1
    claim(
        "hwp_equations_match_code",
        "accounting",
        "HWP eqs (stock recurrence, telecoping, one 44/12 conversion) match code",
        f"decay_expr={has_decay}; conversion_expr={has_single_conv}",
        "src/fresh_yan/accounting.py; tests/test_accounting.py",
        "verified" if has_decay and has_single_conv else "inspect",
        "Source inspection + accounting tests; not parsed from TeX by this script",
    )

    # --- 2. Even-flow anchor ---
    try:
        from ws3.forest import _normalize_cflw_e

        spec = _normalize_cflw_e(({1: 0.05, 2: 0.05}, 1), [1, 2])
        refs = sorted({v[2] for v in spec.values()})
        claim(
            "evenflow_first_period_anchor",
            "model",
            "5% even-flow band is referenced to period 1, not consecutive",
            f"ws3 refs={refs}; tradeoff_grid cflw_e ref=1",
            "ws3/forest.py:_normalize_cflw_e; tradeoff_grid.build_problem",
            "verified" if refs == [1] else "mismatch",
        )
    except Exception as exc:
        claim(
            "evenflow_first_period_anchor",
            "model",
            "5% even-flow band is referenced to period 1, not consecutive",
            f"error {exc}",
            "ws3/forest.py",
            "inspect",
        )

    # --- 3. No-harvest flux / stocks ---
    nh_rows = []
    for tsa in TSAS:
        w = pd.read_csv(f"results/femic-{tsa}/no_harvest/no_harvest_ws3.csv")
        c = pd.read_csv(f"results/femic-{tsa}/no_harvest/no_harvest_cbm.csv")
        summ = pd.read_csv(f"results/femic-{tsa}/no_harvest/no_harvest_pct_diff_summary.csv")
        w = w.sort_values("period").reset_index(drop=True)
        c = c.sort_values("period").reset_index(drop=True)
        flux_diff = (w["net_emission"] - c["net_emission"]).abs()
        m = summ.set_index("metric")["mean_abs_pct_diff"]
        nh_rows.append(
            {
                "tsa": tsa,
                "ws3_positive_periods": ",".join(map(str, w.loc[w["net_emission"] > 0, "period"])),
                "cbm_positive_periods": ",".join(map(str, c.loc[c["net_emission"] > 0, "period"])),
                "ws3_end_net_flux_tc": float(w.iloc[-1]["net_emission"]),
                "cbm_end_net_flux_tc": float(c.iloc[-1]["net_emission"]),
                "mean_abs_paired_flux_diff_tc": float(flux_diff.mean()),
                "mean_abs_pct_diff_biomass": float(m["biomass_stock"]),
                "mean_abs_pct_diff_dom": float(m["dom_stock"]),
                "mean_abs_pct_diff_eco": float(m["eco_stock"]),
            }
        )
    nh = pd.DataFrame(nh_rows)
    _write(nh, out_dir, "no_harvest_checks.csv", tsa="multiple")
    flux_lo, flux_hi = (
        nh["mean_abs_paired_flux_diff_tc"].min(),
        nh["mean_abs_paired_flux_diff_tc"].max(),
    )
    w08 = pd.read_csv("results/femic-tsa08/no_harvest/no_harvest_ws3.csv")
    w41 = pd.read_csv("results/femic-tsa41/no_harvest/no_harvest_ws3.csv")
    w08_pos = sorted(w08.loc[w08["net_emission"] > 0, "period"].astype(int))
    w41_pos = sorted(w41.loc[w41["net_emission"] > 0, "period"].astype(int))
    sinks_ok = all(
        nh.loc[nh.tsa == tsa, "ws3_positive_periods"].iloc[0] == ""
        for tsa in ("tsa16", "tsa24", "tsa40")
    )
    sources_ok = (
        w08_pos == list(range(14, 21))
        and w41_pos == list(range(13, 20))
        and sinks_ok
    )
    claim(
        "no_harvest_source_units",
        "no-harvest",
        "TSA 08 and TSA 41 become net sources at later sampled years; 16/24/40 sink throughout",
        f"TSA08 positive periods {','.join(map(str, w08_pos))}; "
        f"TSA41 {','.join(map(str, w41_pos))}; TSA16/24/40 none",
        "results/femic-tsa*/no_harvest/no_harvest_ws3.csv",
        "verified" if sources_ok else "mismatch",
    )
    flux_min_tsa = nh.loc[nh.mean_abs_paired_flux_diff_tc.idxmin(), "tsa"]
    flux_max_tsa = nh.loc[nh.mean_abs_paired_flux_diff_tc.idxmax(), "tsa"]
    flux_ok = (
        f"{flux_lo:.2e}" == "1.37e+04"
        and f"{flux_hi:.2e}" == "1.43e+05"
        and flux_min_tsa == "tsa41"
        and flux_max_tsa == "tsa24"
    )
    claim(
        "no_harvest_mean_paired_flux_range",
        "no-harvest",
        "mean absolute paired flux discrepancy 1.37e4 to 1.43e5 tC per sampled year",
        f"{flux_lo:,.1f} ({flux_min_tsa}) to {flux_hi:,.1f} ({flux_max_tsa}) tC",
        "results/audit/no_harvest_checks.csv",
        "verified" if flux_ok else "mismatch",
    )
    cbm_src = Path("src/fresh_yan/cbm.py").read_text()
    claim(
        "flux_sampling_is_annual",
        "no-harvest",
        "comparison samples annual fluxes at 10-yr timesteps, not cumulative decadal emissions",
        "cbm.py samples timestep 10p flux columns total_emission-gross_growth; "
        "ws3 uses annual net_emission curve values",
        "src/fresh_yan/cbm.py; src/fresh_yan/noharvest.py",
        "verified" if "iloc[10::10" in cbm_src else "inspect",
    )
    attr = pd.read_csv("results/cross-tsa/five_tsa_attributes.csv").set_index("tsa")
    nh24 = pd.read_csv("results/femic-tsa24/no_harvest/no_harvest_ws3.csv").sort_values("period")
    eco0 = float(attr.loc["tsa24", "initial_eco_mtc"])
    eco1 = float(nh24.iloc[0]["eco_stock"]) / 1e6
    claim(
        "tsa24_period0_period1_eco",
        "no-harvest",
        "TSA 24 initial ecosystem C ~703 MtC at period 0 and ~711 MtC end period 1",
        f"period0={eco0:.3f} MtC; period1={eco1:.3f} MtC",
        "results/cross-tsa/five_tsa_attributes.csv; no_harvest_ws3.csv",
        "verified" if abs(eco0 - 703.0) < 1.0 and abs(eco1 - 711.0) < 1.0 else "mismatch",
    )
    # TSA24 no-harvest table check
    tbl_rows = []
    for per in (1, 20):
        wrow = pd.read_csv("results/femic-tsa24/no_harvest/no_harvest_ws3.csv")
        crow = pd.read_csv("results/femic-tsa24/no_harvest/no_harvest_cbm.csv")
        wrow = wrow[wrow["period"] == per].iloc[0]
        crow = crow[crow["period"] == per].iloc[0]
        for metric, label in (
            ("eco_stock", "eco"),
            ("biomass_stock", "biomass"),
            ("dom_stock", "dom"),
        ):
            tbl_rows.append(
                {
                    "period": per,
                    "metric": label,
                    "ws3_tc": float(wrow[metric]),
                    "cbm_tc": float(crow[metric]),
                    "ws3_gt_mtc": float(wrow[metric]) / 1e6,
                    "cbm_gt_mtc": float(crow[metric]) / 1e6,
                }
            )
    tbl = pd.DataFrame(tbl_rows)
    _write(tbl, out_dir, "tsa24_no_harvest_table_check.csv", tsa="tsa24")
    table_expected = {
        1: {"eco": 0.711, "biomass": 0.216, "dom": 0.495},
        20: {"eco": 1.025, "biomass": 0.416, "dom": 0.610},
    }
    table_ok = all(
        abs(float(r.ws3_gt_mtc) / 1000.0 - table_expected[int(r.period)][r.metric])
        < 5e-4
        for r in tbl.itertuples(index=False)
    )
    table_desc = ", ".join(
        f"p{int(r.period)} {r.metric}={r.ws3_gt_mtc / 1000.0:.3f}"
        for r in tbl.itertuples(index=False)
    )
    claim(
        "no_harvest_table_values",
        "no-harvest",
        "Table no-harvest period 1/20 stocks match records",
        table_desc,
        "results/audit/tsa24_no_harvest_table_check.csv",
        "verified" if table_ok else "mismatch",
    )
    w24_20 = pd.read_csv("results/femic-tsa24/no_harvest/no_harvest_ws3.csv")
    c24_20 = pd.read_csv("results/femic-tsa24/no_harvest/no_harvest_cbm.csv")
    w24_20 = w24_20[w24_20["period"] == 20].iloc[0]
    c24_20 = c24_20[c24_20["period"] == 20].iloc[0]
    final_diffs = {
        "eco": abs(100.0 * (w24_20["eco_stock"] - c24_20["eco_stock"]) / c24_20["eco_stock"]),
        "biomass": abs(
            100.0 * (w24_20["biomass_stock"] - c24_20["biomass_stock"])
            / c24_20["biomass_stock"]
        ),
        "dom": abs(100.0 * (w24_20["dom_stock"] - c24_20["dom_stock"]) / c24_20["dom_stock"]),
    }
    final_ok = (
        f"{final_diffs['eco']:.1f}" == "0.1"
        and f"{final_diffs['biomass']:.1f}" == "0.7"
        and f"{final_diffs['dom']:.1f}" == "0.8"
    )
    claim(
        "tsa24_final_nh_diffs",
        "no-harvest",
        "final-period TSA24 differences 0.1% eco, 0.7% biomass, 0.8% DOM",
        f"computed from no-harvest records: {final_diffs['eco']:.3f}%, "
        f"{final_diffs['biomass']:.3f}%, {final_diffs['dom']:.3f}%",
        "results/femic-tsa24/no_harvest/*",
        "verified" if final_ok else "mismatch",
    )

    # --- 4. TSA16 zero-harvest ---
    zh_rows = []
    for tsa in TSAS:
        g = pd.read_csv(f"results/femic-{tsa}/tradeoff_grid/tradeoff_grid_summary.csv")
        z = g[g["total_harvested_volume_m3"] == 0.0]
        zh_rows.append(
            {
                "tsa": tsa,
                "zero_cells": len(z),
                "max_zero_df": float(z["displacement_factor"].max()) if len(z) else np.nan,
                "zero_cells_gt_0_5": int((z["displacement_factor"] > 0.5).sum()) if len(z) else 0,
                "zero_cells_at_0_5": int((z["displacement_factor"] == 0.5).sum()) if len(z) else 0,
                "zero_cells_at_1_1": int((z["displacement_factor"] == 1.1).sum()) if len(z) else 0,
            }
        )
    zh = pd.DataFrame(zh_rows)
    _write(zh, out_dir, "zero_harvest_checks.csv", tsa="multiple")
    z16 = zh.set_index("tsa").loc["tsa16"]
    claim(
        "tsa16_zero_harvest",
        "grids",
        "TSA16 has 1,446 zero-harvest scenarios, some at df up to 1.1 (>0.5); TSA08 none",
        f"tsa16 count={int(z16.zero_cells)}, max_df={z16.max_zero_df}, "
        f">0.5={int(z16.zero_cells_gt_0_5)}, at0.5={int(z16.zero_cells_at_0_5)}, "
        f"tsa08 count={int(zh.set_index('tsa').loc['tsa08', 'zero_cells'])}",
        "results/audit/zero_harvest_checks.csv",
        "verified"
        if (
            int(z16.zero_cells) == 1446
            and z16.max_zero_df == 1.1
            and int(z16.zero_cells_gt_0_5) > 0
            and int(zh.set_index("tsa").loc["tsa08", "zero_cells"]) == 0
        )
        else "mismatch",
    )

    # --- 5. Canadian displacement interval / decision table ---
    ev_rows = []
    for tsa in TSAS:
        grid = pd.read_csv(f"results/femic-{tsa}/tradeoff_grid/tradeoff_grid_summary.csv")
        base = float(
            pd.read_csv(f"results/femic-{tsa}/base_scenario/base_scenario.csv")["ohv"].sum()
        )
        rec = pd.read_csv("results/cross-tsa/decision_under_evidence.csv")
        for case, lo, hi in (
            ("Smyth et al. 2017 (general end-use basket)", 0.45, 0.54),
            ("Smyth et al. 2017 (building-only high case)", 2.1, 2.2),
        ):
            dfs = sorted(
                grid.loc[
                    (grid["displacement_factor"] >= lo - 1e-9)
                    & (grid["displacement_factor"] <= hi + 1e-9),
                    "displacement_factor",
                ].unique()
            )
            sub = grid[
                (grid["displacement_factor"] >= lo - 1e-9)
                & (grid["displacement_factor"] <= hi + 1e-9)
            ]
            r = sub["total_harvested_volume_m3"] / base
            rr = rec[(rec["unit"] == f"femic-{tsa}") & (rec["case"] == case)].iloc[0]
            ev_rows.append(
                {
                    "tsa": tsa,
                    "case": case,
                    "grid_dfs": ",".join(map(str, dfs)),
                    "n_grid_dfs": len(dfs),
                    "n_cells_record": int(rr["n_cells"]),
                    "recomputed_min_frac": float(r.min()),
                    "recomputed_max_frac": float(r.max()),
                    "record_min_frac": float(rr["vol_min_frac_base"]),
                    "record_max_frac": float(rr["vol_max_frac_base"]),
                    "max_abs_diff": float(
                        max(
                            abs(r.min() - rr["vol_min_frac_base"]),
                            abs(r.max() - rr["vol_max_frac_base"]),
                        )
                    ),
                }
            )
    ev = pd.DataFrame(ev_rows)
    _write(ev, out_dir, "evidence_decision_checks.csv", tsa="multiple")
    gen = ev[ev["case"].str.contains("general")]
    bld = ev[ev["case"].str.contains("building")]
    gen_dfs = sorted(gen.grid_dfs.unique())
    bld_dfs = sorted(bld.grid_dfs.unique())
    claim(
        "canadian_general_interval_grid",
        "decision",
        "general-use interval (0.45-0.54) contains only grid df=0.5; building 2.1-2.2 two points",
        f"general dfs={gen_dfs}; building dfs={bld_dfs}",
        "results/audit/evidence_decision_checks.csv",
        "verified" if gen_dfs == ["0.5"] and bld_dfs == ["2.1,2.2"] else "mismatch",
    )
    claim(
        "decision_table_matches_record",
        "decision",
        "Manuscript end-use table extrema match archived decision record/grid recomputation",
        f"max abs fraction diff={ev.max_abs_diff.max():.2e}",
        "results/audit/evidence_decision_checks.csv",
        "verified" if ev.max_abs_diff.max() < 1e-9 else "mismatch",
    )

    # --- 6. Robustness ---
    rob = pd.read_csv("results/femic-tsa24/robustness/robustness_results.csv")
    variants = sorted(rob["variant"].str.strip().unique())
    rat_rows = []
    for v, sub in rob.groupby(rob["variant"].str.strip()):
        hi = sub[np.isclose(sub["displacement_factor"], 2.0)]["utilized_volume_m3"].iloc[0]
        lo = sub[np.isclose(sub["displacement_factor"], 0.5)]["utilized_volume_m3"].iloc[0]
        rat_rows.append(
            {
                "variant": v,
                "volume_df2.0_m3": float(hi),
                "volume_df0.5_m3": float(lo),
                "ratio_2.0_over_0.5": float(hi / lo) if lo > 0 else np.nan,
            }
        )
    rat = pd.DataFrame(rat_rows)
    _write(rat, out_dir, "robustness_checks.csv", tsa="tsa24")
    claim(
        "robustness_six_configs",
        "robustness",
        "robustness experiment has six configurations including baseline",
        f"{len(variants)} variants: {', '.join(variants)}",
        "results/femic-tsa24/robustness/robustness_results.csv; scripts/robustness_checks.py",
        "verified" if len(variants) == 6 and "baseline" in variants else "mismatch",
    )
    rat_min = float(rat["ratio_2.0_over_0.5"].min())
    rat_max = float(rat["ratio_2.0_over_0.5"].max())
    claim(
        "robustness_ratio_range",
        "robustness",
        "low-displacement suppression persists (2.9-10.3x less volume at df0.5 than df2.0)",
        f"ratios {rat_min:.2f} to {rat_max:.2f}",
        "results/audit/robustness_checks.csv",
        "verified"
        if f"{rat_min:.1f}" == "2.9" and f"{rat_max:.1f}" == "10.3"
        else "mismatch",
    )

    # --- 7. Baseline denominators + thresholds ---
    base_rows = []
    thr_rows = []
    comm_thr = pd.read_csv("results/cross-tsa/cross_tsa_thresholds.csv")
    for tsa in TSAS:
        base = pd.read_csv(f"results/femic-{tsa}/base_scenario/base_scenario.csv")
        grid = pd.read_csv(f"results/femic-{tsa}/tradeoff_grid/tradeoff_grid_summary.csv")
        bt = float(base["ohv"].sum())
        base_rows.append(
            {
                "tsa": tsa,
                "periods": len(base),
                "total_ohv_m3": bt,
                "min_period_ohv_m3": float(base["ohv"].min()),
                "max_period_ohv_m3": float(base["ohv"].max()),
                "min_period_oha_ha": float(base["oha"].min()),
                "max_period_oha_ha": float(base["oha"].max()),
                "growing_stock_start_m3": float(base["ogs"].iloc[0]),
                "growing_stock_end_m3": float(base["ogs"].iloc[-1]),
                "grid_zero_cells": int((grid["total_harvested_volume_m3"] == 0).sum()),
                "grid_max_frac_base": float(grid["total_harvested_volume_m3"].max() / bt),
            }
        )
        sub = comm_thr[comm_thr["label"] == f"femic-{tsa}"].sort_values("half_life")
        # recompute all thresholds for comparison
        rec = sub[sub["half_life"] == 100].iloc[0].to_dict()
        # full-array recompute using helper logic (all half lives)
        thr = thresholds_for(grid, bt)
        merged = sub.merge(thr, on="half_life", suffixes=("_comm", "_recomp"))
        thr_rows.append(
            {
                "tsa": tsa,
                "max_abs_diff_df10": float(
                    np.nanmax(np.abs(merged.df10_comm - merged.df10_recomp))
                ),
                "max_abs_diff_df50": float(
                    np.nanmax(np.abs(merged.df50_comm - merged.df50_recomp))
                ),
                "max_abs_diff_df90": float(
                    np.nanmax(np.abs(merged.df90_comm - merged.df90_recomp))
                ),
                "max_abs_diff_rmin": float(
                    np.nanmax(np.abs(merged.r_min_frac_base_comm - merged.r_min_frac_base_recomp))
                ),
                "max_abs_diff_rmax": float(
                    np.nanmax(np.abs(merged.r_max_frac_base_comm - merged.r_max_frac_base_recomp))
                ),
                "df50_hl100": float(rec["df50"]),
            }
        )
    base_df = pd.DataFrame(base_rows)
    _write(base_df, out_dir, "base_denominators.csv", tsa="multiple")
    thr_df = pd.DataFrame(thr_rows)
    _write(thr_df, out_dir, "threshold_reproduction.csv", tsa="multiple")
    base_min = float(base_df.total_ohv_m3.min())
    base_max = float(base_df.total_ohv_m3.max())
    base_ok = (
        len(base_df) == 5
        and (base_df["periods"] == 20).all()
        and f"{base_min / 1e9:.2f}" == "0.28"
        and f"{base_max / 1e9:.2f}" == "1.41"
    )
    claim(
        "five_tsa_base_denominators",
        "thresholds",
        "five TSA baseline harvest denominators consistent with manuscript ranges (0.28-1.41e9 m3)",
        f"totals min={base_min / 1e9:.3f}e9, "
        f"max={base_max / 1e9:.3f}e9; TSA24 per-period area "
        f"{base_df.loc[base_df.tsa == 'tsa24', 'min_period_oha_ha'].iloc[0]:,.0f}-"
        f"{base_df.loc[base_df.tsa == 'tsa24', 'max_period_oha_ha'].iloc[0]:,.0f} ha",
        "results/audit/base_denominators.csv",
        "verified" if base_ok else "mismatch",
    )
    diff_cols = [c for c in thr_df.columns if c.startswith("max_abs_diff")]
    max_thr_diff = float(thr_df[diff_cols].to_numpy().max())
    claim(
        "threshold_interpolation_reproduction",
        "thresholds",
        "df50/df10/df90 computed from grid summary with per-half-life range normalization",
        f"max threshold diff={max_thr_diff:.2e}",
        "results/audit/threshold_reproduction.csv",
        "verified" if max_thr_diff < 1e-12 else "mismatch",
        note="acceptance: max_abs_diff < 1e-12",
    )

    # --- 8. Curve residual / simplification bounds ---
    cr_rows = []
    for tsa in TSAS:
        d = pd.read_csv(f"results/cross-tsa/reset_residuals_tsa{tsa.replace('tsa', '')}.csv")
        eco0 = float(attr.loc[tsa, "initial_eco_mtc"]) * 1e6
        net = float(d["phantom_c_tc"].sum())
        cr_rows.append(
            {
                "tsa": tsa,
                "initial_eco_mc": eco0 / 1e6,
                "net_phantom_mc": net / 1e6,
                "net_phantom_pct_initial_eco": 100.0 * net / eco0,
                "direct_residual_min_tc_ha": float(d["direct_residual_tc_ha"].min()),
                "direct_residual_max_tc_ha": float(d["direct_residual_tc_ha"].max()),
                "documented_residual_min_tc_ha": float(d["documented_residual_tc_ha"].min()),
                "documented_residual_max_tc_ha": float(d["documented_residual_tc_ha"].max()),
            }
        )
    cr = pd.DataFrame(cr_rows)
    _write(cr, out_dir, "curve_residual_bounds.csv", tsa="multiple")
    claim(
        "curve_reset_residual_range",
        "curves",
        "first-rotation-to-cycle residual ranges -0.2% to +2.3% of initial ecosystem C",
        f"net phantom {cr.net_phantom_pct_initial_eco.min():.3f}% to "
        f"{cr.net_phantom_pct_initial_eco.max():.3f}% (TSA16 min, TSA08 max)",
        "results/audit/curve_residual_bounds.csv",
        "verified"
        if (
            -0.3 < cr.net_phantom_pct_initial_eco.min() < -0.15
            and 2.2 < cr.net_phantom_pct_initial_eco.max() < 2.4
        )
        else "inspect",
    )
    try:
        import ws3.common as wc

        eps = float(wc.CURVE_EPSILON_DEFAULT)
    except Exception:
        eps = float("nan")
    claim(
        "curve_simplification_tolerance",
        "curves",
        "piecewise-linear simplification relative tolerance 10^-2",
        f"ws3.common.CURVE_EPSILON_DEFAULT={eps}",
        "ws3/common.py; plugin_c_curves uses Curve(simplify=True default)",
        "verified" if abs(eps - 0.01) < 1e-12 else "inspect",
    )

    # --- 9. Model instance provenance ---
    inst_rows = []
    for tsa in TSAS:
        code = tsa.replace("tsa", "")
        p = Path(INSTANCES_ROOT) / f"femic-tsa{code}-instance"
        head = _git(p, "rev-parse", "HEAD")
        status = _git(p, "status", "--porcelain")
        ws3_dir = p / "output" / "ws3"
        curves_prov = json.loads(Path(f"curves/femic-{tsa}/provenance.json").read_text())
        inst_rows.append(
            {
                "tsa": tsa,
                "instance_path": str(p),
                "head_commit": head,
                "expected_campaign_pin": EXPECTED_INSTANCE_PINS[tsa],
                "matches_expected_pin": bool(head == EXPECTED_INSTANCE_PINS[tsa]),
                "worktree_clean": bool(status == ""),
                "ws3_sections_present": all(
                    (ws3_dir / f"tsa{code}.{ext}").exists()
                    for ext in ("act", "are", "lan", "trn", "yld")
                ),
                "curves_provenance_fy_commit": curves_prov.get("fy_commit"),
                "curves_provenance_ws3": curves_prov.get("ws3_version"),
                "curves_provenance_libcbm": curves_prov.get("libcbm_version"),
                "curves_rotation_age": curves_prov.get("rotation_age"),
                "curves_mode": curves_prov.get("mode"),
            }
        )
    inst = pd.DataFrame(inst_rows)
    _write(inst, out_dir, "instance_provenance.csv", tsa="multiple")
    claim(
        "instance_pins",
        "provenance",
        "five femic model instances at campaign-config pins (p113_5 THLB-filtered VRI 2025)",
        f"all match={bool(inst.matches_expected_pin.all())}; "
        f"all clean={bool(inst.worktree_clean.all())}; "
        f"sections present={bool(inst.ws3_sections_present.all())}; heads="
        + ",".join(inst.head_commit.str[:7]),
        "results/audit/instance_provenance.csv",
        "verified"
        if (
            inst.matches_expected_pin.all()
            and inst.worktree_clean.all()
            and inst.ws3_sections_present.all()
        )
        else "mismatch",
    )

    # --- 10. Environment / pins ---
    env_rows = []
    installed = {}
    for mod in (
        "numpy",
        "pandas",
        "scipy",
        "matplotlib",
        "geopandas",
        "rasterio",
        "fiona",
        "libcbm",
        "ws3",
    ):
        try:
            m = __import__(mod)
            installed[mod] = getattr(m, "__version__", "unknown")
        except Exception:
            installed[mod] = "missing"
    try:
        import highspy

        installed["highspy"] = str(highspy.Highs().version())
    except Exception:
        installed["highspy"] = "missing"
    for mod, pin in PINNED.items():
        env_rows.append(
            {
                "component": mod,
                "installed_version": installed.get(mod),
                "pinned_version": pin,
                "matches_pin": bool(installed.get(mod) == pin),
            }
        )
    ws3_inst = Path(
        "/srv/shared-data/gep/jupyterhub02-projects/.venvs/msc_walter_yan_june/lib/python3.12/site-packages/ws3-1.1.0a5.dist-info/direct_url.json"
    )
    ws3_url = json.loads(ws3_inst.read_text()).get("url") if ws3_inst.exists() else ""
    ws3_src_commit = _git("/home/gep/projects/msc_walter_yan/ws3", "rev-parse", "--short", "HEAD")
    env_rows.append(
        {
            "component": "ws3_installed_source",
            "installed_version": ws3_url,
            "pinned_version": "pyproject ws3@a267f02",
            "matches_pin": bool("a267f02" in ws3_url or ws3_src_commit == "a267f02"),
        }
    )
    env_rows.append(
        {
            "component": "ws3_installed_source_commit",
            "installed_version": ws3_src_commit,
            "pinned_version": "a267f02",
            "matches_pin": bool(ws3_src_commit == "a267f02"),
        }
    )
    env_rows.append(
        {
            "component": "fresh-yan",
            "installed_version": fy_version,
            "pinned_version": "archived release v0.1.3 (historical package metadata 0.0.1)",
            "matches_pin": bool(fy_version == "0.0.1"),
        }
    )
    env = pd.DataFrame(env_rows)
    _write(env, out_dir, "environment.csv", tsa="all")
    numeric_ok = bool(env[env.component.isin(PINNED)].matches_pin.all())
    ws3_rows = env[env.component.isin(["ws3_installed_source", "ws3_installed_source_commit"])]
    ws3_ok = bool(ws3_rows.matches_pin.all())
    checked_components = [*PINNED, "ws3_installed_source", "ws3_installed_source_commit"]
    bad_env = env[
        env.component.isin(checked_components) & ~env.matches_pin.astype(bool)
    ]
    env_ok = numeric_ok and ws3_ok
    env_note = (
        "mismatched/unverified: "
        + ", ".join(
            f"{r.component}={r.installed_version} (pin {r.pinned_version})"
            for r in bad_env.itertuples(index=False)
        )
        if len(bad_env)
        else "fresh-yan package version "
        + f"{fy_version} is the candidate identity; archived release is tag v0.1.3 "
        + "(historical package metadata 0.0.1)"
    )
    claim(
        "environment_pins",
        "provenance",
        "current software versions match archived campaign environment pins",
        f"pinned numeric matches={numeric_ok}; ws3 source matches={ws3_ok}; "
        f"ws3 installed source commit={ws3_src_commit}; fresh-yan package/version "
        f"{fy_version} vs release tag v0.1.3",
        "results/audit/environment.csv",
        "verified" if env_ok else "mismatch",
        note=env_note,
    )

    # --- 11. Provenance audit of tracked records ---
    tracked = subprocess.run(
        ["git", "ls-files", "results"], capture_output=True, text=True, check=True
    ).stdout.splitlines()
    prov_rows = []
    for f in sorted(path for path in tracked if path.endswith(".csv")):
        try:
            d = pd.read_csv(
                f,
                usecols=lambda c: c in ("fy_commit", "fy_version", "ws3_version", "libcbm_version"),
                dtype=str,
                keep_default_na=False,
                low_memory=False,
            )
        except Exception as exc:
            prov_rows.append({"file": f, "has_provenance": False, "error": str(exc)})
            continue
        has = all(
            c in d.columns for c in ("fy_commit", "fy_version", "ws3_version", "libcbm_version")
        )
        commits = sorted(set(d["fy_commit"])) if has else []
        prov_rows.append(
            {
                "file": f,
                "has_provenance": bool(has),
                "source_fy_commit": ",".join(commits),
                "source_dirty_flag": any("dirty" in c for c in commits),
                "source_ws3_version": ",".join(sorted(set(d["ws3_version"]))) if has else "",
                "source_libcbm_version": ",".join(sorted(set(d["libcbm_version"]))) if has else "",
                "source_fy_version": ",".join(sorted(set(d["fy_version"]))) if has else "",
            }
        )
    prov = pd.DataFrame(prov_rows)
    _write(prov, out_dir, "provenance_audit.csv", tsa="multiple")
    missing_prov = int((~prov.has_provenance).sum())
    prov_ok = len(prov) > 0 and missing_prov == 0
    claim(
        "tracked_csv_provenance",
        "provenance",
        "all tracked result CSVs carry provenance columns; dirty legacy records flagged",
        f"files={len(prov)}, missing_provenance={missing_prov}, "
        f"dirty_legacy={int(prov.source_dirty_flag.sum())}",
        "results/audit/provenance_audit.csv",
        "verified" if prov_ok else "mismatch",
        note="Dirty files: "
        + ", ".join(prov.loc[prov.source_dirty_flag.fillna(False), "file"].tolist()),
    )

    # --- 12. New WP A/B checks + artifact manifest ---
    ne_rows = []
    near = pd.read_csv("results/near-optimal/near_optimal_summary.csv")
    near_ok = (
        (near.min_solver_status == "optimal").all()
        and (near.max_solver_status == "optimal").all()
        and (near.baseline_solver_status == "optimal").all()
    )
    ne_rows.append(
        {
            "check": "near_opt_all_optimal",
            "value": f"{int((near.min_solver_status == 'optimal').sum())}/"
            f"{int((near.max_solver_status == 'optimal').sum())}/"
            f"{int((near.baseline_solver_status == 'optimal').sum())}",
            "status": "verified" if near_ok else "mismatch",
        }
    )
    base_obj_max = float(near.baseline_obj_vs_committed_diff_tco2.abs().max())
    base_harv_max = float(near.baseline_harvest_vs_committed_diff_m3.abs().max())
    base_repro_ok = base_obj_max < 1e-5 and base_harv_max < 1e-5
    ne_rows.append(
        {
            "check": "near_opt_baseline_reproduction_max_diff",
            "value": f"{base_obj_max:.2e} tCO2; {base_harv_max:.2e} m3",
            "status": "verified" if base_repro_ok else "mismatch",
        }
    )
    exact_width_max = float(
        near[near.tolerance_label == "exact"].interval_width_frac_base.max()
    )
    ne_rows.append(
        {
            "check": "near_opt_exact_width_max_frac",
            "value": f"{exact_width_max:.2e}",
            "status": "verified" if exact_width_max < 1e-6 else "mismatch",
        }
    )
    area = pd.read_csv("results/replay-diagnostics/tsa24_area_ledger.csv")
    area_total_max = float(area.total_area_diff_ha.abs().max())
    area_harvest_max = float(area.harvest_area_diff_ha.abs().max())
    ne_rows.append(
        {
            "check": "replay_area_ledger_max_diffs",
            "value": f"total={area_total_max:.2e} ha; harvest={area_harvest_max:.2e} ha",
            "status": "verified"
            if area_total_max < 1e-6 and area_harvest_max < 1e-6
            else "mismatch",
        }
    )
    rsum = pd.read_csv("results/replay-diagnostics/replay_scenario_summary.csv")
    re0 = rsum[
        (rsum.tsa == "tsa24") & (rsum.scenario == "base_scenario") & (rsum.pool == "ecosystem")
    ].iloc[0]
    re0_mean = float(re0.mean_abs_rel_pct)
    re0_final = float(re0.final_diff_tco2) / 1e6
    re0_ok = abs(re0_mean - 1.38) < 0.01 and abs(re0_final - 79.56) < 0.05
    ne_rows.append(
        {
            "check": "replay_tsa24_base_eco_mean_abs_pct",
            "value": f"{re0_mean:.3f}%; final {re0_final:.2f} MtCO2",
            "status": "verified" if re0_ok else "mismatch",
        }
    )
    mat = pd.read_csv("results/replay-diagnostics/replay_materiality.csv")
    mat_ok = (
        len(mat) == 7
        and mat["tsa"].nunique() == 5
        and {"low_harvest_hl100_df0.5", "high_harvest_hl100_df2.2"}.issubset(
            set(mat["scenario"])
        )
    )
    ne_rows.append(
        {
            "check": "replay_materiality_rows",
            "value": f"{len(mat)} rows",
            "status": "verified" if mat_ok else "mismatch",
        }
    )
    _write(pd.DataFrame(ne_rows), out_dir, "new_experiment_checks.csv", tsa="multiple")

    # artifact manifest
    patterns = [
        ("results/near-optimal", (".csv", ".pdf")),
        ("results/replay-diagnostics", (".csv",)),
        ("results/femic-tsa24/replay", (".csv", ".pdf")),
    ]
    man_rows = []
    for root, _exts in patterns:
        if not os.path.isdir(root):
            continue
        for path in sorted(Path(root).rglob("*")):
            if not path.is_file():
                continue
            if path.name.startswith("replay_stocks"):
                continue  # pre-existing untracked debug artifacts, not part of the record set
            man_rows.append({"path": str(path), "bytes": path.stat().st_size, "sha256": _sha(path)})
    _write(pd.DataFrame(man_rows), out_dir, "artifact_manifest.csv", tsa="multiple")

    _write(pd.DataFrame(claim_rows), out_dir, "claim_checks.csv", tsa="multiple")
    print(f"Wrote audit records to {out_dir}: {len(claim_rows)} claims, {len(man_rows)} artifacts")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", default="results/audit")
    args = parser.parse_args()
    audit(args.out_dir)

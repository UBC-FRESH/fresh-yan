"""Staged harvested-landscape carbon validation diagnostics (handoff WP B, #27).

Runs the staged single-stand diagnostics (no harvest, single harvest, multiple
rotations, multiple dtypes/cohorts), the corrected full TSA 24 base-scenario
replay with cohort/dtype/event attribution, and selected harvested scenarios in
the other TSA instances plus low/high harvest-intensity trade-off schedules.
Writes provenance-carrying records under ``results/replay-diagnostics/``.

Usage:
    python scripts/replay_diagnostics.py \
      --instances-root /srv/shared-data/gep/jupyterhub02-projects/femic/external \
      --out-dir results/replay-diagnostics --workers 6
"""

from __future__ import annotations

import argparse
import multiprocessing as mp
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np
import pandas as pd

from fresh_yan.accounting import track_system_emission_v2
from fresh_yan.base_scenario import solve as base_solve
from fresh_yan.cbm import plugin_c_curves, run_cbm
from fresh_yan.curves import _run_stand, _single_stand_inventory
from fresh_yan.model import (
    build_model,
    disturbance_type_mapping,
    load_curves,
    sum_fluxes,
    sum_pools,
    to_cbm_sit,
)
from fresh_yan.records import with_provenance
from fresh_yan.replay import (
    cbm_cohort_table,
    event_rows,
    replay_tables,
    ws3_cohort_table,
    ws3_curve_values,
    ws3_stock_by_cohort,
)
from fresh_yan.scenario import compile_scenario
from fresh_yan.tradeoff_grid import (
    CREDIT,
    HALF_LIFE_PAPER,
    PROPORTION_SOLID_WOOD,
    UTIL_RATE,
    build_problem,
)

METRICS = ("biomass", "DOM", "ecosystem")
STAGE_DTYPE = ("24", "managed", "2401000", "sbs_sx", "2401000")
EXTRA_TSAS = ("tsa08", "tsa16", "tsa40", "tsa41")
INTENSITY_CELLS = (("low_harvest_hl100_df0.5", 100, 0.5),
                   ("high_harvest_hl100_df2.2", 100, 2.2))


def _load_model_curves(tsa: str, instances_root: str):
    code = tsa.replace("tsa", "")
    model_path = os.path.join(instances_root, f"femic-tsa{code}-instance",
                              "output", "ws3")
    curves_dir = os.path.join("curves", f"femic-{tsa}")
    fm = build_model(model_name=tsa, model_path=model_path, section_units="periods")
    fm.actions["cc"].is_harvest = True
    cp, cf = load_curves(os.path.join(curves_dir, "c_curves_p.pkl"),
                         os.path.join(curves_dir, "c_curves_f.pkl"))
    plugin_c_curves(fm, cp, cf, sum_pools, sum_fluxes)
    return fm, cp, cf


def _clean_sit(fm):
    mapping = disturbance_type_mapping(fm, harvest_acode="cc")
    sit_config, sit_tables = to_cbm_sit(fm, mapping)
    return sit_config, sit_tables


def _curve_value(cp: pd.DataFrame, label: str, age: float, metric: str) -> float:
    max_age = int(cp.index.get_level_values("timestep").max())
    a = int(min(max(round(float(age)), 0), max_age))
    return float(cp.loc[(label, a), metric])


def _staged_single_stand(sit_config, sit_tables, cp: pd.DataFrame) -> list[dict]:
    empty = sit_tables["sit_events"].iloc[0:0]
    label = " ".join(STAGE_DTYPE)
    cases = [
        ("1_no_harvest_age30", 30, []),
        ("1_no_harvest_age100", 100, []),
        ("1_no_harvest_age200", 200, []),
        ("2_single_harvest_age100", 100, [(1, 100)]),
        ("2_reference_rotation_age120", 100, [(3, 120)]),
        ("3_multiple_rotations_age100_120", 100, [(1, 100), (13, 120)]),
    ]
    rows = []
    for case, init_age, harvests in cases:
        inv = _single_stand_inventory(sit_tables, STAGE_DTYPE, age=init_age,
                                      area=1.0, historic_disturbance="fire")
        if harvests:
            sched = [(STAGE_DTYPE, age, 1.0, period) for period, age in harvests]
            events = event_rows(empty, sit_tables, sched, harvest_acode="cc")
        else:
            events = empty
        out = _run_stand(sit_config, sit_tables, inv, events, 200)
        cbm = cbm_cohort_table(out)
        harvest_periods = [p for p, _ in harvests]
        for period in range(1, 21):
            sub = cbm[cbm["timestep"] == 10 * period]
            if len(sub) == 0:
                continue
            past = [h for h in harvest_periods if h <= period]
            if past:
                last_h = max(past)
                idx = 10 * (period - last_h + 1)
            else:
                idx = init_age + 10 * period
            shifted_idx = max(idx - 1, 0)
            for metric in METRICS:
                cbm_val = float(sub[metric].sum())
                ws3_val = _curve_value(cp, label, idx, metric)
                shifted_val = _curve_value(cp, label, shifted_idx, metric)
                rows.append({
                    "stage": case.split("_", 1)[0],
                    "case": case,
                    "dtype_key": label,
                    "initial_age": init_age,
                    "harvest_schedule": ";".join(f"p{p}=age{a}" for p, a in harvests),
                    "period": period,
                    "timestep": 10 * period,
                    "pool": metric,
                    "cbm_stock_tc": cbm_val,
                    "ws3_stock_tc": ws3_val,
                    "ws3_age_shifted_stock_tc": shifted_val,
                    "diff_tc": ws3_val - cbm_val,
                    "diff_tco2": (ws3_val - cbm_val) * 44.0 / 12.0,
                    "rel_pct": 100.0 * (ws3_val - cbm_val) / cbm_val
                    if cbm_val != 0 else np.nan,
                    "shifted_diff_tc": shifted_val - cbm_val,
                    "shifted_diff_tco2": (shifted_val - cbm_val) * 44.0 / 12.0,
                    "shifted_rel_pct": 100.0 * (shifted_val - cbm_val) / cbm_val
                    if cbm_val != 0 else np.nan,
                    "cbm_age": float(sub["age"].iloc[0]) if len(sub) == 1 else np.nan,
                })
    return rows


def _staged_multi_dtype(fm, sit_config, sit_tables, cp):
    ranked = sorted(fm.dtypes.items(),
                    key=lambda kv: -sum(kv[1]._areas[0].values()))
    selected = [k for k, dt in ranked if sum(dt._areas[0].values()) > 0][:2]
    for dtk in selected:
        fm.dt(dtk).compile_action("cc")
    schedule_rows = []
    for dtk in selected:
        for age, area in fm.dt(dtk)._areas[0].items():
            if area > 0 and age > 0:
                schedule_rows.append((dtk, age, float(area), "cc", 1, "_existing"))
    fm.apply_schedule(schedule_rows, force_integral_area=False,
                      override_operability=True, fuzzy_age=False,
                      recourse_enabled=False, verbose=False, compile_c_ycomps=True)
    sched = [(dtk, age, area, period)
             for dtk, age, area, acode, period, *_ in schedule_rows]
    tables = replay_tables(sit_tables, sched, harvest_acode="cc")
    out = run_cbm(sit_config, tables, n_steps=200)
    cbm_full = cbm_cohort_table(out)
    cbm = cbm_full[cbm_full["timestep"] % 10 == 0].copy()
    cbm["period"] = cbm["timestep"] // 10
    cbm["dtk"] = (cbm[["theme0", "theme1", "theme2", "theme3", "theme4"]]
                  .astype(str).agg(" ".join, axis=1))
    ws3 = ws3_stock_by_cohort(ws3_cohort_table(fm), cp, fm=fm)
    rows = []
    selected_labels = [" ".join(k) for k in selected]
    for scope, dt in [("all", None)] + [("dtype", k) for k in selected_labels]:
        wsub = ws3 if dt is None else ws3[ws3["dtk"] == dt]
        csub = cbm if dt is None else cbm[cbm["dtk"] == dt]
        for period in range(1, 21):
            wagg = wsub[wsub["period"] == period]
            cagg = csub[csub["period"] == period]
            for metric in METRICS:
                wv = float(wagg[metric].sum()) if len(wagg) else 0.0
                cv = float(cagg[metric].sum()) if len(cagg) else 0.0
                if wv == 0 and cv == 0:
                    continue
                rows.append({
                    "scope": scope,
                    "dtype_key": dt if dt is not None else "ALL",
                    "period": period,
                    "pool": metric,
                    "ws3_stock_tc": wv,
                    "cbm_stock_tc": cv,
                    "diff_tc": wv - cv,
                    "diff_tco2": (wv - cv) * 44.0 / 12.0,
                    "rel_pct": 100.0 * (wv - cv) / cv if cv != 0 else np.nan,
                })
    return rows, selected


def _detailed_replay(fm, sit_config, sit_tables, cp, tsa: str,
                     schedule: list[tuple], out_dir: str) -> dict:
    def write(df: pd.DataFrame, name: str, tsa_label: str = tsa) -> None:
        with_provenance(df, tsa=tsa_label).to_csv(
            os.path.join(out_dir, name), index=False)

    tables = replay_tables(sit_tables, schedule, harvest_acode="cc")
    out = run_cbm(sit_config, tables, n_steps=fm.horizon * fm.period_length)
    cbm_full = cbm_cohort_table(out)
    cbm_full["dtk"] = (cbm_full[["theme0", "theme1", "theme2", "theme3", "theme4"]]
                       .astype(str).agg(" ".join, axis=1))
    # Detect actual disturbance events from the state time-since-disturbance
    # series: a reset to 1 for a pre-existing identifier at t>0, excluding the
    # initial age-0 cohort's tsl 0 -> 1 transition at t=1.  Splits created by
    # libCBM at event time are new identifiers with tsl == old age (not events).
    cbm_full = cbm_full.sort_values(["identifier", "timestep"]).reset_index(drop=True)
    cbm_full["tsl_prev"] = cbm_full.groupby("identifier")[
        "time_since_last_disturbance"].shift(1)
    cbm_full["is_event"] = (
        (cbm_full["time_since_last_disturbance"] == 1) &
        (cbm_full["timestep"] > 0) &
        ~((cbm_full["timestep"] == 1) & (cbm_full["tsl_prev"] == 0)))
    cbm_full["rotation_count"] = cbm_full.groupby("identifier")["is_event"].cumsum()
    cbm = cbm_full[cbm_full["timestep"] % 10 == 0].copy()
    cbm["period"] = cbm["timestep"] // 10
    ws3_cohorts = ws3_cohort_table(fm)
    ws3 = ws3_stock_by_cohort(ws3_cohorts, cp, fm=fm)
    ws3_raw = ws3_stock_by_cohort(ws3_cohorts, cp, fm=None)

    # Validate ws3 cohort aggregation (model curves and raw pickle) against
    # fm.inventory; raw-vs-direct isolates registered-curve simplification.
    validation_rows = []
    for period in range(1, fm.horizon + 1):
        w = ws3[ws3["period"] == period]
        wr = ws3_raw[ws3_raw["period"] == period]
        for metric in METRICS:
            direct = float(fm.inventory(period, metric))
            agg = float(w[metric].sum())
            raw = float(wr[metric].sum())
            validation_rows.append({
                "period": period, "pool": metric,
                "ws3_inventory_direct_tc": direct,
                "ws3_cohort_agg_tc": agg,
                "diff_tc": agg - direct,
                "rel_pct": 100.0 * (agg - direct) / direct if direct else np.nan,
                "ws3_raw_pickle_agg_tc": raw,
                "raw_pickle_diff_tc": raw - direct,
                "raw_pickle_rel_pct": 100.0 * (raw - direct) / direct
                if direct else np.nan,
            })
    write(pd.DataFrame(validation_rows), "tsa24_ws3_cohort_validation.csv")

    # Area ledger and harvest events
    ws3_area = ws3.groupby(["period", "dtk", "end_age"], as_index=False)["area"].sum()
    cbm_area = cbm.groupby(["period", "dtk", "age"], as_index=False)["area"].sum()
    merged = ws3_area.merge(cbm_area, left_on=["period", "dtk", "end_age"],
                            right_on=["period", "dtk", "age"],
                            how="outer", suffixes=("_ws3", "_cbm")).fillna({
                                "area_ws3": 0.0, "area_cbm": 0.0})
    merged["area_abs_diff"] = (merged["area_ws3"] - merged["area_cbm"]).abs()
    area_rows = []
    harvest_sched = pd.DataFrame(schedule, columns=["dtk", "age", "area", "period"])
    sched_by_period = harvest_sched.groupby("period")["area"].sum()
    # libCBM reset events occur at timestep 10*(p-1)+1
    reset = cbm_full[cbm_full["is_event"]].copy()
    reset["period"] = ((reset["timestep"] - 1) // 10).astype(int) + 1
    reset_by_period = reset.groupby("period")["area"].sum()
    for period in range(1, fm.horizon + 1):
        ms = merged[merged["period"] == period]
        w_tot = float(ws3_area[ws3_area["period"] == period]["area"].sum())
        c_tot = float(cbm_area[cbm_area["period"] == period]["area"].sum())
        area_rows.append({
            "period": period,
            "ws3_total_area_ha": w_tot,
            "cbm_total_area_ha": c_tot,
            "total_area_diff_ha": w_tot - c_tot,
            "age_matched_abs_area_diff_ha": float(ms["area_abs_diff"].sum()) / 2.0,
            "max_cell_area_diff_ha": float(ms["area_abs_diff"].max())
            if len(ms) else 0.0,
            "ws3_harvest_area_ha": float(sched_by_period.get(period, 0.0)),
            "cbm_reset_area_ha": float(reset_by_period.get(period, 0.0)),
            "harvest_area_diff_ha": (float(sched_by_period.get(period, 0.0)) -
                                     float(reset_by_period.get(period, 0.0))),
        })
    write(pd.DataFrame(area_rows), "tsa24_area_ledger.csv")

    # Aggregate stock errors
    wagg = ws3.groupby("period")[list(METRICS)].sum()
    cagg = cbm.groupby("period")[list(METRICS)].sum()
    agg_rows = []
    for period in range(1, fm.horizon + 1):
        for metric in METRICS:
            wv = float(wagg.loc[period, metric])
            cv = float(cagg.loc[period, metric])
            agg_rows.append({
                "tsa": tsa, "scenario": "base_scenario", "period": period,
                "pool": metric, "ws3_stock_tc": wv, "cbm_stock_tc": cv,
                "diff_tc": wv - cv, "diff_tco2": (wv - cv) * 44.0 / 12.0,
                "rel_pct": 100.0 * (wv - cv) / cv if cv else np.nan,
            })
    write(pd.DataFrame(agg_rows), "tsa24_aggregate_stock_errors.csv")

    # Dtype stock errors
    wd = ws3.groupby(["period", "dtk"])[list(METRICS)].sum().reset_index()
    cd = cbm.groupby(["period", "dtk"])[list(METRICS)].sum().reset_index()
    dm = wd.merge(cd, on=["period", "dtk"], suffixes=("_ws3", "_cbm"), how="outer").fillna(0.0)
    dtype_rows = []
    for r in dm.itertuples(index=False):
        for metric in METRICS:
            wv = float(getattr(r, f"{metric}_ws3"))
            cv = float(getattr(r, f"{metric}_cbm"))
            dtype_rows.append({
                "period": int(r.period), "dtk": r.dtk, "pool": metric,
                "ws3_stock_tc": wv, "cbm_stock_tc": cv,
                "diff_tc": wv - cv, "diff_tco2": (wv - cv) * 44.0 / 12.0,
                "rel_pct": 100.0 * (wv - cv) / cv if cv else np.nan,
            })
    write(pd.DataFrame(dtype_rows), "tsa24_dtype_stock_errors.csv")

    # Cohort (dtype x age) stock errors
    wc = ws3.groupby(["period", "dtk", "end_age"], as_index=False)[
        ["area", *METRICS]].sum()
    cc = cbm.groupby(["period", "dtk", "age"], as_index=False).agg(
        area=("area", "sum"), **{m: (m, "sum") for m in METRICS})
    cm = wc.merge(cc, left_on=["period", "dtk", "end_age"],
                  right_on=["period", "dtk", "age"], how="outer",
                  suffixes=("_ws3", "_cbm")).fillna(0.0)
    cohort_rows = []
    for r in cm.itertuples(index=False):
        age = r.end_age if not pd.isna(r.end_age) else r.age
        for metric in METRICS:
            wv = float(getattr(r, f"{metric}_ws3"))
            cv = float(getattr(r, f"{metric}_cbm"))
            if wv == 0 and cv == 0:
                continue
            cohort_rows.append({
                "period": int(r.period), "dtk": r.dtk, "age": float(age),
                "area_ha": float(r.area_ws3),
                "area_cbm_ha": float(r.area_cbm), "pool": metric,
                "ws3_stock_tc": wv, "cbm_stock_tc": cv,
                "diff_tc": wv - cv, "diff_tco2": (wv - cv) * 44.0 / 12.0,
                "rel_pct": 100.0 * (wv - cv) / cv if cv else np.nan,
            })
    write(pd.DataFrame(cohort_rows), "tsa24_cohort_stock_errors.csv")

    # Rotation attribution: group libCBM cohorts by number of harvest events
    # experienced by the identifier up to each period (0 = never harvested,
    # 1 = first post-harvest rotation, 2 = second, ...).
    cbm_c = cbm.copy()
    for metric in METRICS:
        cbm_c[f"ws3_expected_{metric}"] = (
            ws3_curve_values(fm, cbm_c["dtk"], cbm_c["age"], metric)
            * cbm_c["area"].to_numpy())
    group_rows = []
    for (period, rot), sub in cbm_c.groupby(["period", "rotation_count"]):
        for metric in METRICS:
            wv = float(sub[f"ws3_expected_{metric}"].sum())
            cv = float(sub[metric].sum())
            if abs(wv) < 1e-9 and abs(cv) < 1e-9:
                continue
            group_rows.append({
                "period": int(period), "rotation_count": int(rot), "pool": metric,
                "area_ha": float(sub["area"].sum()),
                "ws3_expected_stock_tc": wv, "cbm_stock_tc": cv,
                "diff_tc": wv - cv, "diff_tco2": (wv - cv) * 44.0 / 12.0,
                "rel_pct": 100.0 * (wv - cv) / cv if cv else np.nan,
            })
    write(pd.DataFrame(group_rows), "tsa24_rotation_stock_errors.csv")

    return {"aggregate_rows": agg_rows}


def _scenario_replay_task(args: dict) -> dict:
    tsa = args["tsa"]
    scenario = args["scenario"]
    instances_root = args["instances_root"]
    fm_sit, cp, _cf = _load_model_curves(tsa, instances_root)
    sit_config, sit_tables = _clean_sit(fm_sit)
    fm, _cp, _cf = _load_model_curves(tsa, instances_root)
    extra = {}
    if scenario == "base_scenario":
        base_solve(fm, solver="highs", harvest_acode="cc")
        schedule = [(dtk, age, area, period)
                    for dtk, age, area, acode, period, *_ in fm.compile_schedule()
                    if acode == "cc"]
        extra = {"half_life": np.nan, "displacement_factor": np.nan}
    else:
        hl = float(args["half_life"])
        df = float(args["displacement_factor"])
        fm.add_null_action()
        fm.reset()
        problem = build_problem(fm, hl, df, harvest_acode="cc")
        problem.solver("highs")
        problem.solve()
        if problem.status() != "optimal":
            raise RuntimeError(f"trade-off solve failed for {tsa} {scenario}: "
                               f"{problem.status()}")
        schedule_problem = fm.compile_schedule(problem)
        fm.apply_schedule(schedule_problem, force_integral_area=False,
                          override_operability=False, fuzzy_age=False,
                          recourse_enabled=False, verbose=False,
                          compile_c_ycomps=True)
        schedule = [(dtk, age, area, period)
                    for dtk, age, area, acode, period, *_ in fm.compile_schedule()
                    if acode == "cc"]
        harvest = compile_scenario(fm, harvest_acode="cc")
        emission = track_system_emission_v2(
            fm, hl, HALF_LIFE_PAPER, PROPORTION_SOLID_WOOD, UTIL_RATE, df, CREDIT)
        extra = {"half_life": hl, "displacement_factor": df,
                 "total_harvested_volume_m3": float(harvest["ohv"].sum()),
                 "total_net_system_emission_tco2": float(emission["system"].sum())}
    tables = replay_tables(sit_tables, schedule, harvest_acode="cc")
    out = run_cbm(sit_config, tables, n_steps=fm.horizon * fm.period_length)
    cbm = cbm_cohort_table(out)
    cbm = cbm[cbm["timestep"] % 10 == 0].copy()
    cbm["period"] = cbm["timestep"] // 10
    ws3 = ws3_stock_by_cohort(ws3_cohort_table(fm), cp, fm=fm)
    wagg = ws3.groupby("period")[list(METRICS)].sum()
    cagg = cbm.groupby("period")[list(METRICS)].sum()
    agg_rows, summary_rows = [], []
    for period in range(1, fm.horizon + 1):
        for metric in METRICS:
            wv = float(wagg.loc[period, metric])
            cv = float(cagg.loc[period, metric])
            rel = 100.0 * (wv - cv) / cv if cv else np.nan
            agg_rows.append({
                "tsa": tsa, "scenario": scenario, "period": period, "pool": metric,
                "ws3_stock_tc": wv, "cbm_stock_tc": cv,
                "diff_tc": wv - cv, "diff_tco2": (wv - cv) * 44.0 / 12.0,
                "rel_pct": rel,
            })
    for metric in METRICS:
        sub = [r for r in agg_rows if r["pool"] == metric]
        rels = np.array([abs(r["rel_pct"]) for r in sub], dtype=float)
        diffs_tc = np.array([r["diff_tc"] for r in sub], dtype=float)
        summary_rows.append({
            "tsa": tsa, "scenario": scenario,
            "half_life": extra.get("half_life", np.nan),
            "displacement_factor": extra.get("displacement_factor", np.nan),
            "pool": metric,
            "mean_abs_rel_pct": float(np.nanmean(rels)),
            "max_abs_rel_pct": float(np.nanmax(rels)),
            "mean_abs_diff_tc": float(np.mean(np.abs(diffs_tc))),
            "mean_abs_diff_tco2": float(np.mean(np.abs(diffs_tc)) * 44.0 / 12.0),
            "final_diff_tc": float(diffs_tc[-1]),
            "final_diff_tco2": float(diffs_tc[-1] * 44.0 / 12.0),
            "final_rel_pct": float(sub[-1]["rel_pct"]),
            "harvest_area_ha": float(sum(a for _, _, a, _ in schedule)),
            **extra,
        })
    return {"summary_rows": summary_rows, "aggregate_rows": agg_rows}


def main(instances_root: str, out_dir: str, workers: int = 4) -> None:
    os.makedirs(out_dir, exist_ok=True)
    t_start = time.time()
    print("TSA 24 staged diagnostics + detailed replay", flush=True)
    fm_sit, cp, _cf = _load_model_curves("tsa24", instances_root)
    sit_config, sit_tables = _clean_sit(fm_sit)
    staged = pd.DataFrame(_staged_single_stand(sit_config, sit_tables, cp))
    staged = with_provenance(staged, tsa="tsa24")
    staged.to_csv(os.path.join(out_dir, "staged_single_stand.csv"), index=False)
    staged_summary = (
        staged.groupby(["stage", "case", "pool"]).agg(
            mean_abs_rel_pct=("rel_pct", lambda s: float(np.mean(np.abs(s)))),
            max_abs_rel_pct=("rel_pct", lambda s: float(np.max(np.abs(s)))),
            mean_abs_shifted_rel_pct=("shifted_rel_pct",
                                      lambda s: float(np.mean(np.abs(s)))),
            final_diff_tc=("diff_tc", "last"),
            final_shifted_diff_tc=("shifted_diff_tc", "last"),
        ).reset_index()
    )
    staged_summary = with_provenance(staged_summary, tsa="tsa24")
    staged_summary.to_csv(os.path.join(out_dir, "staged_single_stand_summary.csv"),
                          index=False)
    print(f"  staged single-stand rows: {len(staged)}", flush=True)

    fm_ws3, _cp, _cf = _load_model_curves("tsa24", instances_root)
    multi_rows, selected_dtypes = _staged_multi_dtype(
        fm_ws3, sit_config, sit_tables, cp)
    multi = with_provenance(pd.DataFrame(multi_rows), tsa="tsa24")
    multi.to_csv(os.path.join(out_dir, "staged_multi_dtype.csv"), index=False)
    print(f"  staged multi-dtype ({len(selected_dtypes)} dtypes): {len(multi)} rows",
          flush=True)

    fm_ws3, _cp, _cf = _load_model_curves("tsa24", instances_root)
    base_solve(fm_ws3, solver="highs", harvest_acode="cc")
    sched24 = [(dtk, age, area, period)
               for dtk, age, area, acode, period, *_ in fm_ws3.compile_schedule()
               if acode == "cc"]
    detail = _detailed_replay(fm_ws3, sit_config, sit_tables, cp, "tsa24",
                              sched24, out_dir)
    print(f"  TSA 24 detailed replay done ({len(sched24)} cuts, "
          f"{time.time() - t_start:.1f}s)", flush=True)
    summary_rows, agg_rows = [], list(detail["aggregate_rows"])
    for metric in METRICS:
        sub = [r for r in detail["aggregate_rows"] if r["pool"] == metric]
        rels = np.array([abs(r["rel_pct"]) for r in sub], dtype=float)
        diffs_tc = np.array([r["diff_tc"] for r in sub], dtype=float)
        summary_rows.append({
            "tsa": "tsa24", "scenario": "base_scenario",
            "half_life": np.nan, "displacement_factor": np.nan,
            "pool": metric,
            "mean_abs_rel_pct": float(np.nanmean(rels)),
            "max_abs_rel_pct": float(np.nanmax(rels)),
            "mean_abs_diff_tc": float(np.mean(np.abs(diffs_tc))),
            "mean_abs_diff_tco2": float(np.mean(np.abs(diffs_tc)) * 44.0 / 12.0),
            "final_diff_tc": float(diffs_tc[-1]),
            "final_diff_tco2": float(diffs_tc[-1] * 44.0 / 12.0),
            "final_rel_pct": float(sub[-1]["rel_pct"]),
            "harvest_area_ha": float(sum(a for _, _, a, _ in sched24)),
        })

    tasks = [{"tsa": tsa, "scenario": "base_scenario",
              "instances_root": instances_root} for tsa in EXTRA_TSAS]
    tasks += [{"tsa": "tsa24", "scenario": name, "half_life": hl,
               "displacement_factor": df, "instances_root": instances_root}
              for name, hl, df in INTENSITY_CELLS]
    print(f"Running {len(tasks)} additional replay scenarios with {workers} workers",
          flush=True)
    if workers <= 1:
        results = [_scenario_replay_task(t) for t in tasks]
    else:
        results = []
        with ProcessPoolExecutor(max_workers=workers,
                                 mp_context=mp.get_context("spawn")) as pool:
            futs = {pool.submit(_scenario_replay_task, t): t for t in tasks}
            for done, fut in enumerate(as_completed(futs), start=1):
                res = fut.result()
                results.append(res)
                t = futs[fut]
                print(f"  [{done}/{len(tasks)}] {t['tsa']} {t['scenario']} done "
                      f"({time.time() - t_start:.1f}s)", flush=True)
    for res in results:
        summary_rows.extend(res["summary_rows"])
        agg_rows.extend(res["aggregate_rows"])

    summary = pd.DataFrame(summary_rows)
    summary.to_csv(os.path.join(out_dir, "replay_scenario_summary.csv"), index=False)
    agg = pd.DataFrame(agg_rows)
    agg.to_csv(os.path.join(out_dir, "replay_aggregate_stock_errors.csv"), index=False)
    summary_prov = with_provenance(summary)
    summary_prov.to_csv(os.path.join(out_dir, "replay_scenario_summary.csv"),
                        index=False)
    agg_prov = with_provenance(agg)
    agg_prov.to_csv(os.path.join(out_dir, "replay_aggregate_stock_errors.csv"),
                    index=False)

    # Materiality versus WP A near-optimal tolerances and decision margins
    near_path = os.path.join("results", "near-optimal", "near_optimal_summary.csv")
    near = pd.read_csv(near_path) if os.path.exists(near_path) else None
    material_rows = []
    for r in summary[summary["pool"] == "ecosystem"].itertuples(index=False):
        diffs = [a["diff_tco2"] for a in agg_rows
                 if a["tsa"] == r.tsa and a["scenario"] == r.scenario
                 and a["pool"] == "ecosystem"]
        max_err = float(np.max(np.abs(diffs))) if diffs else np.nan
        row = {
            "tsa": r.tsa, "scenario": r.scenario,
            "final_eco_diff_tco2": abs(float(r.final_diff_tco2)),
            "max_eco_diff_tco2": max_err,
            "mean_abs_eco_rel_pct": float(r.mean_abs_rel_pct),
            "final_eco_rel_pct": float(r.final_rel_pct),
        }
        if near is not None and len(near[near["tsa"] == r.tsa]) > 0:
            sub = near[near["tsa"] == r.tsa]
            for tol in ("rel_0.1pct", "rel_1pct", "rel_5pct"):
                vals = sub[sub["tolerance_label"] == tol]["delta_abs_tco2"]
                med = float(vals.median())
                row[f"near_opt_delta_{tol}_median_tco2"] = med
                row[f"ratio_final_to_{tol}"] = (
                    row["final_eco_diff_tco2"] / med if med > 0 else np.nan)
                row[f"ratio_max_to_{tol}"] = (
                    row["max_eco_diff_tco2"] / med if med > 0 else np.nan)
            ok = sub[(sub["tolerance_label"] == "rel_0.1pct") &
                     (sub["improvement_ratio_flag"] == "ok")]
            if len(ok):
                med_imp = float(ok["improvement_vs_no_harvest_tco2"].median())
                row["median_noharvest_improvement_tco2"] = med_imp
                row["ratio_final_to_noharvest_improvement"] = (
                    row["final_eco_diff_tco2"] / med_imp if med_imp > 0 else np.nan)
            b = sub[sub["half_life"] == 100].drop_duplicates(
                ["displacement_factor"]).sort_values("displacement_factor")
            if len(b) >= 2:
                disp_eff = abs(float(b["baseline_objective_tco2"].iloc[-1]) -
                               float(b["baseline_objective_tco2"].iloc[0]))
                row["displacement_effect_low_high_hl100_tco2"] = disp_eff
                row["ratio_final_to_displacement_effect"] = (
                    row["final_eco_diff_tco2"] / disp_eff if disp_eff > 0 else np.nan)
                row["ratio_max_to_displacement_effect"] = (
                    row["max_eco_diff_tco2"] / disp_eff if disp_eff > 0 else np.nan)
        material_rows.append(row)
    material = with_provenance(pd.DataFrame(material_rows))
    material.to_csv(os.path.join(out_dir, "replay_materiality.csv"), index=False)
    print(f"Wrote replay diagnostics to {out_dir} ({time.time() - t_start:.1f}s)",
          flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instances-root",
                        default="/srv/shared-data/gep/jupyterhub02-projects/femic/external")
    parser.add_argument("--out-dir", default="results/replay-diagnostics")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    main(args.instances_root, args.out_dir, args.workers)

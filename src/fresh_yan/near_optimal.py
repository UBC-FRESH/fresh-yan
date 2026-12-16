"""Near-optimal harvest analysis (handoff WP A, issue #26).

For each selected HWP parameterization, solve the existing emission-minimizing
Model I LP for its baseline optimum, then add one explicit epsilon constraint

    f(x) <= f* + delta

and solve for the minimum and maximum cumulative utilized harvest volume V(x)
over the unchanged feasible set.  The implementation reuses the compiled ws3
prescription tree, constraint matrix and coefficient vectors, and reuses a single
HiGHS model per scenario across all tolerance levels and extrema.

Conventions match ``fresh_yan.accounting`` and ``fresh_yan.tradeoff_grid``:
- objective coefficients ``problem._z`` maximize ``-f`` (negative net system CO2
  emissions); this module works with ``e = -problem._z`` and minimizes ``f = e.x``;
- ``v`` is cumulative utilized harvest volume (``totvol * 0.85`` over harvest
  actions), from each path leaf's compiled per-period ``cflw_hv`` coefficients;
- stocks are end-of-period, HWP is products-only, 50/50 paper/solid allocation,
  paper half-life 2 years, zero paper substitution.
"""

from __future__ import annotations

import math
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from .accounting import track_system_emission_v2, track_system_stock_v2
from .cbm import plugin_c_curves
from .model import (
    build_model,
    load_curves,
    sum_fluxes,
    sum_pools,
)
from .records import with_provenance
from .scenario import compile_scenario
from .tradeoff_grid import (
    CREDIT,
    HALF_LIFE_PAPER,
    PROPORTION_SOLID_WOOD,
    UTIL_RATE,
    build_problem,
)

TSAS_DEFAULT = ("tsa08", "tsa16", "tsa24", "tsa40", "tsa41")
HALF_LIVES_DEFAULT = (30, 100)
DF_LOW = 0.5
DF_HIGH = 2.2
GRID_INCREMENT = 0.1
TOLERANCES = (
    ("exact", 0.0),
    ("rel_0.1pct", 0.001),
    ("rel_1pct", 0.01),
    ("rel_5pct", 0.05),
)
DEFAULT_INSTANCES_ROOT = "/srv/shared-data/gep/jupyterhub02-projects/femic/external"
DEFAULT_THRESHOLDS = "results/cross-tsa/cross_tsa_thresholds.csv"
DEFAULT_BASE_ROOT = "results"
PRIMAL_FEASIBILITY_TOLERANCE = 1e-7
# Absolute feasibility slack for the exact-optimum tolerance: HiGHS row tolerance
# (1e-7) plus roundoff in evaluating the 73k-term objective row leaves an exact
# row at f* numerically infeasible in a few scenarios (observed f* vs solver row
# activity ~1e-7-5e-7 tCO2).  1e-5 tCO2 is ~1e-14 of |f*|.
EXACT_NUMERICAL_SLACK_TCO2 = 1e-5
IMPROVEMENT_ZERO_REL = 1e-9
SOLVE_TIME_LIMIT_S = 120.0


def _round_grid(value: float, increment: float = GRID_INCREMENT) -> float:
    """Round to the nearest existing grid increment (half-up)."""
    n = math.floor(value / increment + 0.5)
    return round(n * increment, 10)


def reference_combinations(
    tsas: tuple[str, ...] | list[str] = TSAS_DEFAULT,
    thresholds_path: str = DEFAULT_THRESHOLDS,
    half_lives: tuple[int, ...] | list[int] = HALF_LIVES_DEFAULT,
) -> pd.DataFrame:
    """Build the deduplicated reference (TSA, half-life, displacement) design.

    Intermediate displacement factors are read from the committed cross-TSA
    threshold record (df50 for the TSA label and half-life) and rounded to the
    nearest 0.1 grid increment.
    """
    thresholds = pd.read_csv(thresholds_path)
    rows: list[dict[str, Any]] = []
    for tsa in tsas:
        label = f"femic-{tsa}"
        for hl in half_lives:
            sub = thresholds[(thresholds["label"] == label) &
                             (thresholds["half_life"] == int(hl))]
            if len(sub) != 1:
                raise ValueError(
                    f"expected one threshold row for {label} hl={hl}, found {len(sub)}")
            df50 = float(sub["df50"].iloc[0])
            if not np.isfinite(df50):
                raise ValueError(f"non-finite df50 for {label} hl={hl}")
            df_mid = _round_grid(df50)
            candidates = [
                ("low", DF_LOW, False),
                ("intermediate", df_mid, True),
                ("high", DF_HIGH, False),
            ]
            seen: dict[float, dict[str, Any]] = {}
            for role, df, is_mid in candidates:
                df = round(float(df), 10)
                if df in seen:
                    # Deduplicate: keep the first row and record both roles.
                    seen[df]["displacement_role"] = (
                        f"{seen[df]['displacement_role']}+{role}")
                    continue
                seen[df] = {
                    "tsa": tsa,
                    "threshold_label": label,
                    "half_life": int(hl),
                    "displacement_factor": df,
                    "displacement_role": role,
                    "df50_raw": df50,
                    "df_intermediate_rounded": df_mid if is_mid else np.nan,
                    "intermediate_rounded_used": bool(is_mid),
                }
            rows.extend(seen.values())
    return pd.DataFrame(rows).sort_values(
        ["tsa", "half_life", "displacement_factor"]).reset_index(drop=True)


@dataclass
class HighsSolve:
    """Result of one HiGHS solve."""

    status: str
    raw_status: str
    x: np.ndarray | None
    objective_min: float | None
    solve_time_s: float
    row_value: np.ndarray | None
    solver_config: str = "default"


class HighsEpsilonLP:
    """HiGHS LP data for one scenario's epsilon-constrained harvest range.

    The constraint matrix and coefficient vectors are built once into a base
    ``HighsLp``; each solve constructs a fresh HiGHS instance from that base model
    (``passModel``), sets the objective vector, and (for extrema) appends the
    single unscaled epsilon row.  A fresh solve avoids the pathological degenerate
    pivoting observed when mutating/reusing a basis across objectives and avoids a
    scaled-row formulation that stalled on some TSA instances.  The compiled ws3
    prescription tree, constraint matrix and coefficient vectors are still reused.
    """

    def __init__(
        self,
        emission_coeffs: np.ndarray,
        volume_coeffs: np.ndarray,
        var_lb: np.ndarray,
        var_ub: np.ndarray,
        row_lb: np.ndarray,
        row_ub: np.ndarray,
        row_indices: list[np.ndarray] | list[list[int]],
        row_values: list[np.ndarray] | list[list[float]],
        row_is_coverage: np.ndarray | None = None,
        threads: int = 1,
        primal_feasibility_tolerance: float = PRIMAL_FEASIBILITY_TOLERANCE,
    ) -> None:
        import highspy

        self._highspy = highspy
        self._e = np.asarray(emission_coeffs, dtype=float)
        self._v = np.asarray(volume_coeffs, dtype=float)
        if len(self._e) != len(self._v):
            raise ValueError("emission and volume coefficient vectors must have equal length")
        self._n = len(self._e)
        self._var_lb = np.asarray(var_lb, dtype=float)
        self._var_ub = np.asarray(var_ub, dtype=float)
        self._row_lb = np.asarray(row_lb, dtype=float)
        self._row_ub = np.asarray(row_ub, dtype=float)
        self._row_is_coverage = (np.asarray(row_is_coverage, dtype=bool)
                                 if row_is_coverage is not None
                                 else np.zeros(len(self._row_lb), dtype=bool))
        self._threads = int(threads)
        self._primal_tol = float(primal_feasibility_tolerance)
        self._eps_row: int | None = None
        self._eps_scale = 1.0
        self._col_index = np.arange(self._n, dtype=np.int32)

        h = highspy.Highs()
        h.setOptionValue("output_flag", False)
        inf = highspy.kHighsInf
        for j in range(self._n):
            lb = self._var_lb[j] if np.isfinite(self._var_lb[j]) else -inf
            ub = self._var_ub[j] if np.isfinite(self._var_ub[j]) else inf
            h.addCol(float(self._e[j]), float(lb), float(ub), 0, [], [])
        for i in range(len(self._row_lb)):
            idx = np.asarray(row_indices[i], dtype=np.int32)
            val = np.asarray(row_values[i], dtype=float)
            lb = self._row_lb[i] if np.isfinite(self._row_lb[i]) else -inf
            ub = self._row_ub[i] if np.isfinite(self._row_ub[i]) else inf
            h.addRow(float(lb), float(ub), len(idx), idx, val)
        self._base_lp = h.getLp()

    def _new_highs(self, overrides: dict[str, Any] | None = None) -> Any:
        h = self._highspy.Highs()
        h.resetGlobalScheduler(True)
        h.setOptionValue("output_flag", False)
        h.setOptionValue("solver", "simplex")
        h.setOptionValue("simplex_strategy", 2)
        h.setOptionValue("simplex_min_concurrency", 2)
        h.setOptionValue("simplex_max_concurrency", 8)
        h.setOptionValue("threads", self._threads)
        h.setOptionValue("primal_feasibility_tolerance", self._primal_tol)
        h.setOptionValue("time_limit", SOLVE_TIME_LIMIT_S)
        if overrides:
            for key, value in overrides.items():
                h.setOptionValue(key, value)
        return h

    def _solve_once(
        self,
        costs: np.ndarray,
        epsilon_rhs: float | None,
        overrides: dict[str, Any] | None = None,
    ) -> HighsSolve:
        h = self._new_highs(overrides)
        h.passModel(self._base_lp)
        if not np.array_equal(costs, self._e):
            h.changeColsCost(self._n, self._col_index,
                             np.asarray(costs, dtype=np.float64))
        if epsilon_rhs is not None:
            self._eps_row = len(self._row_lb)
            h.addRow(-self._highspy.kHighsInf, float(epsilon_rhs), self._n,
                     self._col_index, np.asarray(self._e, dtype=np.float64))
        else:
            self._eps_row = None
        t0 = time.perf_counter()
        h.run()
        elapsed = time.perf_counter() - t0
        raw = h.getModelStatus()
        raw_name = str(raw)
        if raw_name.endswith("kOptimal"):
            status = "optimal"
        elif raw_name.endswith("kInfeasible"):
            status = "infeasible"
        elif raw_name.endswith("kUnbounded"):
            status = "unbounded"
        else:
            status = "other"
        if status == "optimal":
            sol = h.getSolution()
            x = np.asarray(sol.col_value, dtype=float)
            row_value = np.asarray(sol.row_value, dtype=float)
            obj = float(h.getInfo().objective_function_value)
        else:
            x = None
            row_value = None
            obj = None
        return HighsSolve(status=status, raw_status=raw_name, x=x,
                          objective_min=obj, solve_time_s=elapsed, row_value=row_value)

    def _solve_with_fallback(
        self,
        costs: np.ndarray,
        epsilon_rhs: float | None,
    ) -> HighsSolve:
        attempts: list[tuple[str, dict[str, Any] | None]] = [
            ("default", None),
            ("no_matrix_scaling", {"simplex_scale_strategy": 0}),
            ("presolve_off_serial", {"presolve": "off", "simplex_strategy": 1}),
            ("no_scaling_presolve_off",
             {"simplex_scale_strategy": 0, "presolve": "off"}),
        ]
        last: HighsSolve | None = None
        for name, overrides in attempts:
            result = self._solve_once(costs, epsilon_rhs, overrides)
            result.solver_config = name
            if result.status == "optimal":
                return result
            last = result
        assert last is not None
        return last

    def solve_baseline(self) -> HighsSolve:
        return self._solve_with_fallback(self._e, None)

    def solve_extremum(self, delta: float, f_star: float, extremum: str) -> HighsSolve:
        if extremum not in ("min", "max"):
            raise ValueError(f"extremum must be 'min' or 'max', got {extremum!r}")
        costs = self._v if extremum == "min" else -self._v
        return self._solve_with_fallback(costs, float(f_star + delta))

    def residual_metrics(
        self,
        result: HighsSolve,
        f_star: float,
        delta: float,
        f_value: float,
    ) -> dict[str, float]:
        """Numerical feasibility residuals for one solved vector."""
        if result.x is None or result.row_value is None:
            return {
                "max_coverage_residual": np.nan,
                "max_original_constraint_violation": np.nan,
                "max_flow_constraint_violation": np.nan,
                "max_var_bound_violation": np.nan,
                "epsilon_constraint_violation_tco2": np.nan,
            }
        x = result.x
        rv = result.row_value
        n_orig = len(self._row_lb)
        orig_rv = rv[:n_orig]
        finite = np.isfinite(self._row_lb)
        cov_lb_viol = np.where(finite, np.maximum(self._row_lb - orig_rv, 0.0), 0.0)
        finite_ub = np.isfinite(self._row_ub)
        cov_ub_viol = np.where(finite_ub, np.maximum(orig_rv - self._row_ub, 0.0), 0.0)
        orig_viol = np.maximum(cov_lb_viol, cov_ub_viol)
        cov_rows = self._row_is_coverage
        if cov_rows.any():
            cov_res = np.maximum(
                np.abs(orig_rv[cov_rows] - 0.5 * (self._row_lb[cov_rows] +
                                                   self._row_ub[cov_rows])), 0.0)
            max_cov_res = float(np.max(cov_res))
        else:
            max_cov_res = 0.0
        flow_rows = ~cov_rows
        max_flow_viol = float(np.max(orig_viol[flow_rows])) if flow_rows.any() else 0.0
        max_orig_viol = float(np.max(orig_viol)) if len(orig_viol) else 0.0
        var_viol = np.maximum(
            np.maximum(self._var_lb - x, x - self._var_ub), 0.0)
        eps_viol = max(0.0, float(f_value) - (f_star + delta)) \
            if self._eps_row is not None else 0.0
        return {
            "max_coverage_residual": max_cov_res,
            "max_original_constraint_violation": max_orig_viol,
            "max_flow_constraint_violation": max_flow_viol,
            "max_var_bound_violation": float(np.max(var_viol)) if len(x) else 0.0,
            "epsilon_constraint_violation_tco2": eps_viol,
        }

def epsilon_lp_from_problem(problem: Any, threads: int = 1) -> tuple[HighsEpsilonLP, list[str]]:
    """Build a :class:`HighsEpsilonLP` from a compiled ws3 Problem."""
    var_names = list(problem.var_names())
    var_index = {name: i for i, name in enumerate(var_names)}
    emissions = np.array([-float(problem._z.get(name, 0.0)) for name in var_names],
                         dtype=float)
    volume = np.zeros(len(var_names), dtype=float)
    for _tract, tree in problem.trees.items():
        for path in tree.paths():
            leaf = path[-1]
            vname = f"x_{leaf.data('leaf_id')}"
            hv = leaf.data("cflw_hv")
            volume[var_index[vname]] = float(sum(hv.values()))
    var_lb = np.array([float(problem._vars[name].lb) for name in var_names], dtype=float)
    var_ub = np.array([float(problem._vars[name].ub) for name in var_names], dtype=float)
    row_lb, row_ub, row_indices, row_values, row_is_cov = [], [], [], [], []
    for cname in problem.constraint_names():
        con = problem._constraints[cname]
        if con.sense == "=":
            lb, ub = float(con.rhs), float(con.rhs)
        elif con.sense == "<":
            lb, ub = -np.inf, float(con.rhs)
        elif con.sense == ">":
            lb, ub = float(con.rhs), np.inf
        else:
            raise ValueError(f"unknown constraint sense {con.sense!r} on {cname}")
        idx, vals = [], []
        for vname, coef in con.coeffs.items():
            if coef != 0.0:
                idx.append(var_index[vname])
                vals.append(float(coef))
        row_lb.append(lb)
        row_ub.append(ub)
        row_indices.append(idx)
        row_values.append(vals)
        row_is_cov.append(cname.startswith("cov_"))
    lp = HighsEpsilonLP(
        emissions, volume, var_lb, var_ub,
        np.asarray(row_lb), np.asarray(row_ub),
        row_indices, row_values, np.asarray(row_is_cov, dtype=bool),
        threads=threads,
    )
    return lp, var_names


def _trajectory_rows(
    fm: Any,
    problem: Any,
    var_names: list[str],
    x: np.ndarray,
    half_life: float,
    displacement: float,
    tsa: str,
    tolerance_label: str,
    extremum: str,
    harvest_acode: str,
) -> list[dict[str, Any]]:
    """Apply one solution to the model and return per-period trajectories."""
    clipped = np.clip(np.asarray(x, dtype=float), 0.0, 1.0)
    solution = {name: float(val) for name, val in zip(var_names, clipped, strict=True)}
    for name, val in solution.items():
        problem._vars[name].val = val
    problem._solution = solution
    schedule = fm.compile_schedule(problem)
    fm.apply_schedule(schedule, force_integral_area=False, override_operability=False,
                      fuzzy_age=False, recourse_enabled=False, verbose=False,
                      compile_c_ycomps=True)
    harvest = compile_scenario(fm, harvest_acode=harvest_acode)
    stock = track_system_stock_v2(fm, half_life, HALF_LIFE_PAPER,
                                  PROPORTION_SOLID_WOOD, UTIL_RATE)
    emission = track_system_emission_v2(
        fm, half_life, HALF_LIFE_PAPER, PROPORTION_SOLID_WOOD, UTIL_RATE,
        displacement, CREDIT)
    rows = []
    for i in range(len(harvest)):
        rows.append({
            "tsa": tsa,
            "half_life": int(half_life),
            "displacement_factor": float(displacement),
            "tolerance_label": tolerance_label,
            "extremum": extremum,
            "period": int(harvest["period"].iloc[i]),
            "harvested_area_ha": float(harvest["oha"].iloc[i]),
            "utilized_harvest_volume_m3": float(harvest["ohv"].iloc[i]),
            "growing_stock_m3": float(harvest["ogs"].iloc[i]),
            "ecosystem_carbon_tc": float(stock["ecosystem"].iloc[i]),
            "solid_wood_product_carbon_tc": float(stock["solid_wood"].iloc[i]),
            "paper_product_carbon_tc": float(stock["paper"].iloc[i]),
            "system_carbon_tc": float(stock["system"].iloc[i]),
            "ecosystem_emission_tco2": float(emission["ecosystem"].iloc[i]),
            "solid_wood_emission_tco2": float(emission["solid_wood"].iloc[i]),
            "paper_emission_tco2": float(emission["paper"].iloc[i]),
            "substitution_tco2": float(emission["substitution"].iloc[i]),
            "system_emission_tco2": float(emission["system"].iloc[i]),
        })
    return rows


def _no_harvest_objective_tco2(tsa: str, initial_eco_tc: float,
                               base_root: str = DEFAULT_BASE_ROOT) -> float:
    path = os.path.join(base_root, f"femic-{tsa}", "no_harvest",
                        "no_harvest_ws3.csv")
    df = pd.read_csv(path)
    last = df.sort_values("period").iloc[-1]
    e_final = float(last["eco_stock"])
    return float((initial_eco_tc - e_final) * 44.0 / 12.0)


def _run_one_combination(args: dict[str, Any]) -> dict[str, Any]:
    """Worker task: one (tsa, half_life, displacement) scenario."""
    tsa = args["tsa"]
    half_life = float(args["half_life"])
    displacement = float(args["displacement_factor"])
    threads = int(args.get("threads", 1))
    model_path = args["model_path"]
    curves_dir = args["curves_dir"]
    harvest_acode = args.get("harvest_acode", "cc")
    section_units = args.get("section_units", "periods")
    base_root = args.get("base_root", DEFAULT_BASE_ROOT)
    thresholds = args.get("threshold_row", {})

    fm = build_model(model_name=tsa, model_path=model_path,
                     section_units=section_units)
    fm.actions[harvest_acode].is_harvest = True
    c_p, c_f = load_curves(os.path.join(curves_dir, "c_curves_p.pkl"),
                           os.path.join(curves_dir, "c_curves_f.pkl"))
    plugin_c_curves(fm, c_p, c_f, sum_pools, sum_fluxes)
    fm.add_null_action()
    problem = build_problem(fm, half_life, displacement, harvest_acode=harvest_acode)
    lp, var_names = epsilon_lp_from_problem(problem, threads=threads)

    # Baseline solve
    baseline = lp.solve_baseline()
    if baseline.status != "optimal" or baseline.x is None:
        raise RuntimeError(
            f"baseline non-optimal for {tsa} hl={half_life} df={displacement}: "
            f"{baseline.raw_status}")
    e = lp._e
    v = lp._v
    xb = baseline.x
    f_star = float(e @ xb)
    v_star = float(v @ xb)
    base_csv = os.path.join(base_root, f"femic-{tsa}", "base_scenario",
                            "base_scenario.csv")
    base_total = float(pd.read_csv(base_csv)["ohv"].sum())
    initial_eco_tc = float(fm.inventory(0, "ecosystem"))
    initial_eco_tco2 = initial_eco_tc * 44.0 / 12.0
    f_no_harvest = _no_harvest_objective_tco2(tsa, initial_eco_tc, base_root)
    improvement = f_no_harvest - f_star
    improvement_floor = max(1.0, IMPROVEMENT_ZERO_REL * abs(f_star))
    if improvement > improvement_floor:
        improvement_flag = "ok"
    elif abs(improvement) <= improvement_floor:
        improvement_flag = "zero_or_near_zero"
    else:
        improvement_flag = "negative"

    # Baseline tracked verification + trajectories
    base_res = lp.residual_metrics(baseline, f_star, 0.0, f_star)
    base_traj = _trajectory_rows(
        fm, problem, var_names, xb, half_life, displacement, tsa,
        "baseline", "optimal", harvest_acode)
    tracked_v_base = sum(r["utilized_harvest_volume_m3"] for r in base_traj)
    tracked_f_base = sum(r["system_emission_tco2"] for r in base_traj)
    baseline_tracked_diff_f = abs(tracked_f_base - f_star)
    baseline_tracked_diff_v = abs(tracked_v_base - v_star)

    trajectory_rows = list(base_traj)
    summary_rows = []
    baseline_obj_vs_committed = np.nan
    baseline_vol_vs_committed = np.nan
    grid_summary_path = os.path.join(base_root, f"femic-{tsa}", "tradeoff_grid",
                                     "tradeoff_grid_summary.csv")
    if os.path.exists(grid_summary_path):
        grid = pd.read_csv(grid_summary_path)
        match = grid[(grid["half_life"] == int(half_life)) &
                     np.isclose(grid["displacement_factor"], displacement,
                                atol=1e-9)]
        if len(match) == 1:
            baseline_obj_vs_committed = float(
                f_star - float(match["total_net_system_emission_tco2"].iloc[0]))
            baseline_vol_vs_committed = float(
                v_star - float(match["total_harvested_volume_m3"].iloc[0]))

    for tol_label, eps in TOLERANCES:
        delta = (float(eps * abs(f_star)) if eps > 0
                 else float(EXACT_NUMERICAL_SLACK_TCO2))
        numerical_slack = (EXACT_NUMERICAL_SLACK_TCO2 if eps == 0 else 0.0)
        row = {
            "tsa": tsa,
            "threshold_label": thresholds.get("threshold_label", f"femic-{tsa}"),
            "half_life": int(half_life),
            "displacement_factor": displacement,
            "displacement_role": thresholds.get("displacement_role", ""),
            "df50_raw": thresholds.get("df50_raw", np.nan),
            "df_intermediate_rounded": thresholds.get("df_intermediate_rounded", np.nan),
            "tolerance_label": tol_label,
            "tolerance_epsilon": eps,
            "tolerance_definition": (
                "exact optimum: delta = 1e-5 tCO2 numerical feasibility slack "
                "(HiGHS primal feasibility tolerance 1e-7)") if eps == 0 else
                "delta = epsilon * abs(f*)",
            "numerical_feasibility_slack_tco2": numerical_slack,
            "baseline_objective_tco2": f_star,
            "baseline_harvest_volume_m3": v_star,
            "baseline_harvest_frac_base": (v_star / base_total
                                           if base_total > 0 else np.nan),
            "base_scenario_total_volume_m3": base_total,
            "delta_abs_tco2": delta,
            "initial_ecosystem_carbon_tc": initial_eco_tc,
            "initial_ecosystem_carbon_tco2": initial_eco_tco2,
            "no_harvest_objective_tco2": f_no_harvest,
            "improvement_vs_no_harvest_tco2": improvement,
            "delta_frac_initial_carbon": (delta / initial_eco_tco2
                                          if initial_eco_tco2 > 0 else np.nan),
            "delta_frac_improvement": (delta / improvement
                                       if improvement_flag == "ok" else np.nan),
            "improvement_ratio_flag": improvement_flag,
            "baseline_solver_status": baseline.status,
            "baseline_solver_config": baseline.solver_config,
            "baseline_solve_time_s": baseline.solve_time_s,
            "baseline_max_coverage_residual": base_res["max_coverage_residual"],
            "baseline_max_original_constraint_violation":
                base_res["max_original_constraint_violation"],
            "baseline_max_var_bound_violation": base_res["max_var_bound_violation"],
            "baseline_emission_coeff_vs_tracked_diff_tco2": baseline_tracked_diff_f,
            "baseline_harvest_coeff_vs_tracked_diff_m3": baseline_tracked_diff_v,
            "baseline_obj_vs_committed_diff_tco2": baseline_obj_vs_committed,
            "baseline_harvest_vs_committed_diff_m3": baseline_vol_vs_committed,
            "solver_primal_feasibility_tolerance": lp._primal_tol,
            "solver_epsilon_row_scale": lp._eps_scale,
            "solver_threads": threads,
        }
        for extremum in ("min", "max"):
            res = lp.solve_extremum(delta, f_star, extremum)
            prefix = f"{extremum}_"
            row[f"{prefix}solver_status"] = res.status
            row[f"{prefix}solver_config"] = res.solver_config
            row[f"{prefix}solve_time_s"] = res.solve_time_s
            if res.status == "optimal" and res.x is not None:
                x = res.x
                val_v = float(v @ x)
                val_f = float(e @ x)
                row[f"{prefix}harvest_volume_m3"] = val_v
                row[f"{prefix}harvest_frac_base"] = (val_v / base_total
                                                     if base_total > 0 else np.nan)
                row[f"{prefix}actual_objective_tco2"] = val_f
                metrics = lp.residual_metrics(res, f_star, delta, val_f)
                row[f"{prefix}max_coverage_residual"] = metrics[
                    "max_coverage_residual"]
                row[f"{prefix}max_original_constraint_violation"] = metrics[
                    "max_original_constraint_violation"]
                row[f"{prefix}max_flow_constraint_violation"] = metrics[
                    "max_flow_constraint_violation"]
                row[f"{prefix}max_var_bound_violation"] = metrics[
                    "max_var_bound_violation"]
                row[f"{prefix}epsilon_constraint_violation_tco2"] = metrics[
                    "epsilon_constraint_violation_tco2"]
                traj_rows = _trajectory_rows(
                    fm, problem, var_names, x, half_life, displacement, tsa,
                    tol_label, extremum, harvest_acode)
                tracked_v = sum(r["utilized_harvest_volume_m3"] for r in traj_rows)
                tracked_f = sum(r["system_emission_tco2"] for r in traj_rows)
                row[f"{prefix}emission_coeff_vs_tracked_diff_tco2"] = abs(
                    tracked_f - val_f)
                row[f"{prefix}harvest_coeff_vs_tracked_diff_m3"] = abs(
                    tracked_v - val_v)
                trajectory_rows.extend(traj_rows)
            else:
                for col in ("harvest_volume_m3", "harvest_frac_base",
                            "actual_objective_tco2", "max_coverage_residual",
                            "max_original_constraint_violation",
                            "max_flow_constraint_violation",
                            "max_var_bound_violation",
                            "epsilon_constraint_violation_tco2",
                            "emission_coeff_vs_tracked_diff_tco2",
                            "harvest_coeff_vs_tracked_diff_m3"):
                    row[f"{prefix}{col}"] = np.nan
        row["interval_width_m3"] = (
            row["max_harvest_volume_m3"] - row["min_harvest_volume_m3"]
            if not (pd.isna(row.get("max_harvest_volume_m3")) or
                    pd.isna(row.get("min_harvest_volume_m3"))) else np.nan)
        row["interval_width_frac_base"] = (
            row["interval_width_m3"] / base_total if base_total > 0 else np.nan)
        summary_rows.append(row)

    reproduction = {
        "tsa": tsa,
        "half_life": int(half_life),
        "displacement_factor": displacement,
        "baseline_objective_tco2": f_star,
        "baseline_harvest_volume_m3": v_star,
        "baseline_obj_vs_committed_diff_tco2": baseline_obj_vs_committed,
        "baseline_harvest_vs_committed_diff_m3": baseline_vol_vs_committed,
        "baseline_solver_status": baseline.status,
        "baseline_solve_time_s": baseline.solve_time_s,
        "baseline_emission_coeff_vs_tracked_diff_tco2": baseline_tracked_diff_f,
        "baseline_harvest_coeff_vs_tracked_diff_m3": baseline_tracked_diff_v,
    }
    return {
        "summary_rows": summary_rows,
        "trajectory_rows": trajectory_rows,
        "reproduction_row": reproduction,
    }


def _prepare_tasks(
    combos: pd.DataFrame,
    instances_root: str,
    base_root: str,
    repo_root: str = ".",
    section_units: str = "periods",
    harvest_acode: str = "cc",
    threads: int = 1,
) -> list[dict[str, Any]]:
    tasks = []
    for row in combos.to_dict(orient="records"):
        tsa = row["tsa"]
        code = tsa.replace("tsa", "")
        model_path = os.path.join(instances_root, f"femic-tsa{code}-instance",
                                  "output", "ws3")
        curves_dir = os.path.join(repo_root, "curves", f"femic-{tsa}")
        task = dict(row)
        task.update({
            "model_path": model_path,
            "curves_dir": curves_dir,
            "base_root": base_root,
            "section_units": section_units,
            "harvest_acode": harvest_acode,
            "threads": threads,
        })
        tasks.append(task)
    return tasks


def _highs_version() -> str:
    import highspy

    try:
        return str(highspy.Highs().version())
    except Exception:
        return "unknown"


def generate(
    out_dir: str = "results/near-optimal",
    tsas: tuple[str, ...] | list[str] = TSAS_DEFAULT,
    instances_root: str = DEFAULT_INSTANCES_ROOT,
    thresholds_path: str = DEFAULT_THRESHOLDS,
    base_root: str = DEFAULT_BASE_ROOT,
    repo_root: str = ".",
    workers: int = 1,
    threads_per_worker: int = 1,
    half_lives: tuple[int, ...] | list[int] = HALF_LIVES_DEFAULT,
) -> None:
    """Run the near-optimal harvest experiment and write tracked records."""
    combos = reference_combinations(tsas, thresholds_path, half_lives)
    print(f"near-optimal design: {len(combos)} reference combinations "
          f"({len(tsas)} TSAs x {len(half_lives)} half-lives)", flush=True)
    tasks = _prepare_tasks(
        combos, instances_root=instances_root, base_root=base_root,
        repo_root=repo_root, threads=threads_per_worker,
    )
    summary_rows: list[dict[str, Any]] = []
    trajectory_rows: list[dict[str, Any]] = []
    reproduction_rows: list[dict[str, Any]] = []
    os.makedirs(out_dir, exist_ok=True)
    t_start = time.time()

    def collect(task: dict[str, Any], res: dict[str, Any], done: int) -> None:
        summary_rows.extend(res["summary_rows"])
        trajectory_rows.extend(res["trajectory_rows"])
        reproduction_rows.append(res["reproduction_row"])
        # Checkpoint after each completed scenario so an interrupted run does not
        # lose completed work; partial files are removed once final records exist.
        pd.DataFrame(summary_rows).to_csv(
            os.path.join(out_dir, "near_optimal_summary.partial.csv"), index=False)
        pd.DataFrame(trajectory_rows).to_csv(
            os.path.join(out_dir, "near_optimal_trajectories.partial.csv"), index=False)
        pd.DataFrame(reproduction_rows).to_csv(
            os.path.join(out_dir, "near_optimal_baseline_reproduction.partial.csv"),
            index=False)
        print(f"  [{done}/{len(tasks)}] {task['tsa']} "
              f"hl={task['half_life']} df={task['displacement_factor']} done "
              f"({time.time() - t_start:.1f}s)", flush=True)

    if workers <= 1:
        for i, task in enumerate(tasks, start=1):
            collect(task, _run_one_combination(task), i)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_run_one_combination, task): task for task in tasks}
            for done, future in enumerate(as_completed(futures), start=1):
                task = futures[future]
                collect(task, future.result(), done)

    summary = pd.DataFrame(summary_rows).sort_values(
        ["tsa", "half_life", "displacement_factor", "tolerance_epsilon"]
    ).reset_index(drop=True)
    trajectories = pd.DataFrame(trajectory_rows)
    reproduction = pd.DataFrame(reproduction_rows).sort_values(
        ["tsa", "half_life", "displacement_factor"]).reset_index(drop=True)
    highs_version = _highs_version()
    for frame in (summary, trajectories, reproduction):
        frame["highs_version"] = highs_version
    with_provenance(summary, solver="highs").to_csv(
        os.path.join(out_dir, "near_optimal_summary.csv"), index=False)
    with_provenance(trajectories, solver="highs").to_csv(
        os.path.join(out_dir, "near_optimal_trajectories.csv"), index=False)
    with_provenance(reproduction, solver="highs").to_csv(
        os.path.join(out_dir, "near_optimal_baseline_reproduction.csv"), index=False)
    for stem in ("near_optimal_summary", "near_optimal_trajectories",
                 "near_optimal_baseline_reproduction"):
        partial = os.path.join(out_dir, f"{stem}.partial.csv")
        if os.path.exists(partial):
            os.remove(partial)
    print(f"Wrote near-optimal records to {out_dir} "
          f"({len(summary)} scenario-tolerance rows, "
          f"{len(trajectories)} trajectory rows)", flush=True)

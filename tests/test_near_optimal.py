"""Tests for the near-optimal harvest analysis (WP A, issue #26).

Synthetic LP tests use closed-form solutions for positive, zero and negative
objective optima, exact-optimum degeneracy and zero-harvest bounds.  Record-level
checks verify the committed five-TSA experiment against the required invariants.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from fresh_yan.near_optimal import HighsEpsilonLP, reference_combinations


def _lp(emission, volume, rows):
    """Build a tiny :class:`HighsEpsilonLP` from dense (lb, ub, coeffs) rows."""
    e = np.asarray(emission, dtype=float)
    v = np.asarray(volume, dtype=float)
    n = len(e)
    row_lb, row_ub, row_indices, row_values, is_cov = [], [], [], [], []
    for lb, ub, coeffs in rows:
        row_lb.append(lb)
        row_ub.append(ub)
        idx = [j for j, c in enumerate(coeffs) if c != 0.0]
        row_indices.append(idx)
        row_values.append([float(coeffs[j]) for j in idx])
        is_cov.append(lb == ub and ub == 1.0)
    return HighsEpsilonLP(
        e, v, np.zeros(n), np.ones(n), np.asarray(row_lb), np.asarray(row_ub),
        row_indices, row_values, np.asarray(is_cov, dtype=bool), threads=1,
    )


def _solve(lp, delta, f_star):
    out = {}
    for extremum in ("min", "max"):
        res = lp.solve_extremum(delta, f_star, extremum)
        assert res.status == "optimal"
        out[extremum] = res
    return out


def test_synthetic_zero_objective_optimum() -> None:
    # min f = 10*x1 over x1+x2=1 -> f*=0 at (0,1); V=5*x2.
    lp = _lp([10.0, 0.0], [0.0, 5.0], [(1.0, 1.0, [1.0, 1.0])])
    base = lp.solve_baseline()
    assert base.status == "optimal"
    f_star = float(lp._e @ base.x)
    v_star = float(lp._v @ base.x)
    assert f_star == pytest.approx(0.0, abs=1e-12)
    assert v_star == pytest.approx(5.0, abs=1e-12)
    exact = _solve(lp, 0.0, f_star)
    assert float(lp._v @ exact["min"].x) == pytest.approx(5.0, abs=1e-9)
    assert float(lp._v @ exact["max"].x) == pytest.approx(5.0, abs=1e-9)
    res = _solve(lp, 3.0, f_star)
    assert float(lp._v @ res["min"].x) == pytest.approx(3.5, abs=1e-9)
    assert float(lp._v @ res["max"].x) == pytest.approx(5.0, abs=1e-9)
    assert float(lp._e @ res["min"].x) == pytest.approx(3.0, abs=1e-9)


def test_synthetic_negative_objective_optimum() -> None:
    # min f = -10*x1 - 5*x2 over x1+x2=1 -> f*=-10 at (1,0); V=5*x2.
    lp = _lp([-10.0, -5.0], [0.0, 5.0], [(1.0, 1.0, [1.0, 1.0])])
    base = lp.solve_baseline()
    f_star = float(lp._e @ base.x)
    assert f_star == pytest.approx(-10.0, abs=1e-12)
    exact = _solve(lp, 0.0, f_star)
    assert float(lp._v @ exact["min"].x) == pytest.approx(0.0, abs=1e-9)
    assert float(lp._v @ exact["max"].x) == pytest.approx(0.0, abs=1e-9)
    res = _solve(lp, 2.0, f_star)
    assert float(lp._v @ res["min"].x) == pytest.approx(0.0, abs=1e-9)
    assert float(lp._v @ res["max"].x) == pytest.approx(2.0, abs=1e-9)
    assert float(lp._e @ res["max"].x) == pytest.approx(-8.0, abs=1e-9)


def test_synthetic_positive_objective_optimum() -> None:
    # min f = 10*x1 + 5*x2 over x1+x2=1 -> f*=5 at (0,1); V=2*x2.
    lp = _lp([10.0, 5.0], [0.0, 2.0], [(1.0, 1.0, [1.0, 1.0])])
    base = lp.solve_baseline()
    f_star = float(lp._e @ base.x)
    assert f_star == pytest.approx(5.0, abs=1e-12)
    res = _solve(lp, 1.0, f_star)
    assert float(lp._v @ res["min"].x) == pytest.approx(1.6, abs=1e-9)
    assert float(lp._v @ res["max"].x) == pytest.approx(2.0, abs=1e-9)


def test_synthetic_exact_optimum_degeneracy() -> None:
    # min f = 10*x3 over x1+x2+x3=1 -> f*=0 with x3=0 and arbitrary x1+x2=1.
    # V = 5*x2 gives a nontrivial exact-optimal interval [0, 5].
    lp = _lp([0.0, 0.0, 10.0], [0.0, 5.0, 0.0],
             [(1.0, 1.0, [1.0, 1.0, 1.0])])
    base = lp.solve_baseline()
    f_star = float(lp._e @ base.x)
    assert f_star == pytest.approx(0.0, abs=1e-12)
    exact = _solve(lp, 0.0, f_star)
    vmin = float(lp._v @ exact["min"].x)
    vmax = float(lp._v @ exact["max"].x)
    assert vmin == pytest.approx(0.0, abs=1e-9)
    assert vmax == pytest.approx(5.0, abs=1e-9)
    base_v = float(lp._v @ base.x)
    assert vmin - 1e-9 <= base_v <= vmax + 1e-9


def test_synthetic_zero_harvest_case() -> None:
    # min f = 10*x2 over x1+x2=1 -> f*=0 at (1,0), baseline harvest V=0.
    lp = _lp([0.0, 10.0], [0.0, 10.0], [(1.0, 1.0, [1.0, 1.0])])
    base = lp.solve_baseline()
    f_star = float(lp._e @ base.x)
    assert float(lp._v @ base.x) == pytest.approx(0.0, abs=1e-12)
    res = _solve(lp, 1.0, f_star)
    assert float(lp._v @ res["min"].x) == pytest.approx(0.0, abs=1e-9)
    assert float(lp._v @ res["max"].x) == pytest.approx(1.0, abs=1e-9)


def test_synthetic_infeasible_tolerance_reports_status() -> None:
    lp = _lp([10.0, 0.0], [0.0, 5.0], [(1.0, 1.0, [1.0, 1.0])])
    base = lp.solve_baseline()
    f_star = float(lp._e @ base.x)
    # Negative delta tightens below the feasible minimum -> infeasible.
    res = lp.solve_extremum(-1.0, f_star, "min")
    assert res.status == "infeasible"
    assert res.x is None


def test_reference_design_from_committed_thresholds() -> None:
    combos = reference_combinations(
        thresholds_path="results/cross-tsa/cross_tsa_thresholds.csv")
    assert len(combos) == 30
    assert set(combos["tsa"]) == {"tsa08", "tsa16", "tsa24", "tsa40", "tsa41"}
    assert set(combos["half_life"]) == {30, 100}
    for _, row in combos.iterrows():
        assert row["displacement_role"] in {"low", "intermediate", "high"}
        if row["displacement_role"] == "low":
            assert row["displacement_factor"] == 0.5
        elif row["displacement_role"] == "high":
            assert row["displacement_factor"] == 2.2
        else:
            assert row["displacement_factor"] == pytest.approx(
                round(row["df50_raw"] * 10) / 10.0, abs=0.1)


@pytest.fixture(scope="module")
def near_opt_records():
    base = Path("results/near-optimal")
    summary_path = base / "near_optimal_summary.csv"
    if not summary_path.exists():
        pytest.skip("near-optimal records not generated")
    summary = pd.read_csv(summary_path)
    trajectories = pd.read_csv(base / "near_optimal_trajectories.csv")
    reproduction = pd.read_csv(base / "near_optimal_baseline_reproduction.csv")
    return summary, trajectories, reproduction


def test_near_optimal_records_shape_and_provenance(near_opt_records) -> None:
    summary, trajectories, reproduction = near_opt_records
    assert len(summary) == 120  # 30 combinations x 4 tolerances
    assert set(summary["tolerance_label"]) == {
        "exact", "rel_0.1pct", "rel_1pct", "rel_5pct"}
    assert summary["tsa"].nunique() == 5
    assert summary["half_life"].isin([30, 100]).all()
    assert summary["displacement_role"].notna().all()
    assert set(summary["displacement_role"]) == {"low", "intermediate", "high"}
    assert summary["df50_raw"].notna().all()
    assert len(reproduction) == 30
    for frame in (summary, trajectories, reproduction):
        for col in ("fy_commit", "fy_version", "ws3_version", "libcbm_version"):
            assert col in frame.columns and frame[col].notna().all()
    assert (summary["min_solver_status"] == "optimal").all()
    assert (summary["max_solver_status"] == "optimal").all()
    assert (summary["baseline_solver_status"] == "optimal").all()


def test_near_optimal_records_constraints_and_nesting(near_opt_records) -> None:
    summary, _, _ = near_opt_records
    # Extrema obey original constraints, variable bounds and tolerance.
    for col in ("min_max_original_constraint_violation",
                "max_max_original_constraint_violation",
                "min_max_var_bound_violation", "max_max_var_bound_violation"):
        assert (summary[col] <= 1e-6).all(), col
    for col in ("min_epsilon_constraint_violation_tco2",
                "max_epsilon_constraint_violation_tco2"):
        assert (summary[col] <= 1e-4).all(), col
    assert (summary["min_harvest_volume_m3"] <=
            summary["max_harvest_volume_m3"] + 1e-6).all()
    # Baseline lies inside each interval (subject to numerical tolerance).
    assert (summary["min_harvest_volume_m3"] <=
            summary["baseline_harvest_volume_m3"] + 1e-3).all()
    assert (summary["baseline_harvest_volume_m3"] <=
            summary["max_harvest_volume_m3"] + 1e-3).all()
    # Intervals nest monotonically with increasing tolerance.
    summary = summary.sort_values(["tsa", "half_life", "displacement_factor",
                                   "tolerance_epsilon"])
    for _, group in summary.groupby(["tsa", "half_life", "displacement_factor"]):
        group = group.sort_values("tolerance_epsilon")
        assert (group["min_harvest_volume_m3"].diff().dropna() <= 1e-3).all()
        assert (group["max_harvest_volume_m3"].diff().dropna() >= -1e-3).all()
    # Baseline coefficient and tracked values agree with committed grid records.
    rep = pd.read_csv("results/near-optimal/near_optimal_baseline_reproduction.csv")
    assert rep["baseline_obj_vs_committed_diff_tco2"].abs().max() < 1e-3
    assert rep["baseline_harvest_vs_committed_diff_m3"].abs().max() < 1e-2
    assert rep["baseline_emission_coeff_vs_tracked_diff_tco2"].max() < 1e-2
    assert rep["baseline_harvest_coeff_vs_tracked_diff_m3"].max() < 1e-2

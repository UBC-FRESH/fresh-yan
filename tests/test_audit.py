"""Fast checks on WP C audit outputs (tests/test_audit.py)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import pytest


@pytest.fixture(scope="module")
def audit_dir():
    base = Path("results/audit")
    if not (base / "claim_checks.csv").exists():
        pytest.skip("audit records not generated")
    return base


def test_claim_checks_all_verified(audit_dir):
    claims = pd.read_csv(audit_dir / "claim_checks.csv")
    assert len(claims) >= 20
    assert (claims["status"] == "verified").all()
    for col in ("fy_commit", "fy_version", "ws3_version", "libcbm_version"):
        assert col in claims.columns and claims[col].notna().all()


def test_environment_and_instance_provenance(audit_dir):
    env = pd.read_csv(audit_dir / "environment.csv")
    numeric = env[env["component"].isin(
        ["numpy", "pandas", "scipy", "matplotlib", "geopandas", "rasterio",
         "fiona", "highspy", "libcbm", "ws3"])]
    assert numeric["matches_pin"].all()
    ws3_src = env[env["component"] == "ws3_installed_source_commit"].iloc[0]
    assert ws3_src["installed_version"] == "a267f02"
    inst = pd.read_csv(audit_dir / "instance_provenance.csv")
    assert len(inst) == 5
    assert inst["matches_expected_pin"].all()
    assert inst["worktree_clean"].all()
    assert inst["ws3_sections_present"].all()


def test_thresholds_denominators_and_bounds(audit_dir):
    base = pd.read_csv(audit_dir / "base_denominators.csv")
    assert len(base) == 5
    assert (base["total_ohv_m3"] > 0).all()
    assert (base["periods"] == 20).all()
    thr = pd.read_csv(audit_dir / "threshold_reproduction.csv")
    diff_cols = [c for c in thr.columns if c.startswith("max_abs_diff")]
    assert thr[diff_cols].to_numpy().max() < 1e-12
    cr = pd.read_csv(audit_dir / "curve_residual_bounds.csv")
    assert cr["net_phantom_pct_initial_eco"].min() < 0
    assert cr["net_phantom_pct_initial_eco"].max() > 2.2


def test_no_harvest_zero_harvest_and_robustness(audit_dir):
    nh = pd.read_csv(audit_dir / "no_harvest_checks.csv")
    assert len(nh) == 5
    assert nh["mean_abs_paired_flux_diff_tc"].min() > 1.3e4
    assert nh["mean_abs_paired_flux_diff_tc"].max() < 1.44e5
    zh = pd.read_csv(audit_dir / "zero_harvest_checks.csv").set_index("tsa")
    assert int(zh.loc["tsa16", "zero_cells"]) == 1446
    assert zh.loc["tsa16", "max_zero_df"] == 1.1
    assert int(zh.loc["tsa08", "zero_cells"]) == 0
    rob = pd.read_csv(audit_dir / "robustness_checks.csv")
    assert len(rob) == 6
    assert "baseline" in set(rob["variant"])


def test_provenance_and_artifact_manifest(audit_dir):
    prov = pd.read_csv(audit_dir / "provenance_audit.csv")
    assert prov["has_provenance"].all()
    dirty = set(prov.loc[prov["source_dirty_flag"].fillna(False), "file"])
    assert dirty == {"results/base_scenario/base_scenario.csv",
                     "results/cross-tsa/figures/five_tsa_attributes.csv"}
    # new records carry clean provenance keys
    near = prov[prov["file"].str.startswith("results/near-optimal/")]
    replay = prov[prov["file"].str.startswith("results/replay-diagnostics/")]
    assert (near["source_fy_commit"] == "bfa77a6").all()
    assert (replay["source_fy_commit"] == "7fcef65").all()
    manifest = pd.read_csv(audit_dir / "artifact_manifest.csv")
    assert len(manifest) > 20
    assert manifest["sha256"].str.len().eq(64).all()
    ne = pd.read_csv(audit_dir / "new_experiment_checks.csv")
    assert (ne["status"] == "verified").all()


def test_audit_statuses_follow_measured_checks(tmp_path, monkeypatch):
    repo = Path(__file__).resolve().parents[1]
    script = repo / "scripts" / "repro_audit.py"
    spec = importlib.util.spec_from_file_location("repro_audit_test", script)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    monkeypatch.chdir(repo)

    orig_thresholds = module.thresholds_for

    def perturbed_thresholds(grid, base_total):
        out = orig_thresholds(grid, base_total)
        out["df50"] = out["df50"] + 0.5
        return out

    monkeypatch.setattr(module, "thresholds_for", perturbed_thresholds)
    monkeypatch.setattr(module, "PINNED", {**module.PINNED, "numpy": "0.0.0"})
    orig_read_csv = module.pd.read_csv
    nh24_path = "results/femic-tsa24/no_harvest/no_harvest_ws3.csv"

    def perturbed_read_csv(filepath, *args, **kwargs):
        df = orig_read_csv(filepath, *args, **kwargs)
        if str(filepath) == nh24_path and "eco_stock" in df.columns:
            df = df.copy()
            df["eco_stock"] = df["eco_stock"] * 1.02
        return df

    monkeypatch.setattr(module.pd, "read_csv", perturbed_read_csv)
    module.audit(out_dir=str(tmp_path))
    claims = orig_read_csv(tmp_path / "claim_checks.csv").set_index("claim_id")
    assert claims.loc["threshold_interpolation_reproduction", "status"] == "mismatch"
    assert claims.loc["environment_pins", "status"] == "mismatch"
    assert claims.loc["no_harvest_table_values", "status"] == "mismatch"
    assert claims.loc["tsa24_final_nh_diffs", "status"] == "mismatch"

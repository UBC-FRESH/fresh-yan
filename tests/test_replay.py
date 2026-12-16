"""Unit and record-invariant tests for harvested-landscape replay helpers (WP B)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from fresh_yan.replay import event_rows, replay_tables

THEMES = ["theme0", "theme1", "theme2", "theme3", "theme4"]
EVENT_COLUMNS = THEMES + [
    "species", "using_age_class",
    "min_softwood_age", "max_softwood_age", "min_hardwood_age", "max_hardwood_age",
    "MinYearsSinceDist", "MaxYearsSinceDist", "LastDistTypeID",
    "MinTotBiomassC", "MaxTotBiomassC", "MinSWMerchBiomassC", "MaxSWMerchBiomassC",
    "MinHWMerchBiomassC", "MaxHWMerchBiomassC", "MinTotalStemSnagC", "MaxTotalStemSnagC",
    "MinSWStemSnagC", "MaxSWStemSnagC", "MinHWStemSnagC", "MaxHWStemSnagC",
    "MinTotalStemSnagMerchC", "MaxTotalStemSnagMerchC", "MinSWMerchStemSnagC",
    "MaxSWMerchStemSnagC", "MinHWMerchStemSnagC", "MaxHWMerchStemSnagC",
    "efficiency", "sort_type", "target_type", "target", "disturbance_type",
    "disturbance_year",
]


def _sit_tables():
    inv = pd.DataFrame([{
        "theme0": "24", "theme1": "managed", "theme2": "2401000",
        "theme3": "sbs_sx", "theme4": "2401000", "species": "softwood",
        "age": 1, "area": 1.138,
    }])
    events = pd.DataFrame([dict.fromkeys(EVENT_COLUMNS, 0)])
    transitions = pd.DataFrame([{"disturbance_type": "cc", "percent": 100}])
    return {
        "sit_inventory": inv,
        "sit_events": events,
        "sit_transitions": transitions,
    }


def test_event_rows_follow_pinned_conventions() -> None:
    sit = _sit_tables()
    empty = sit["sit_events"].iloc[0:0]
    dtk = ("24", "managed", "2401000", "sbs_sx", "2401000")
    events = event_rows(empty, sit, [(dtk, 120, 3.5, 2)], harvest_acode="cc")
    assert len(events) == 1
    row = events.iloc[0]
    assert row["disturbance_year"] == 11  # 10*(period-1)+1
    assert row["min_softwood_age"] == row["max_softwood_age"] == 120
    assert row["min_hardwood_age"] == row["max_hardwood_age"] == 120
    assert row["target"] == pytest.approx(3.5)
    assert row["disturbance_type"] == "cc"
    assert row["theme4"] == "2401000"
    assert list(events.columns) == EVENT_COLUMNS


def test_replay_tables_discards_schedule_derived_events() -> None:
    sit = _sit_tables()
    sit["sit_events"].loc[0, "disturbance_year"] = 20  # stale schedule-export row
    sit["sit_events"].loc[0, "target"] = 999.0
    dtk = ("24", "managed", "2401000", "sbs_sx", "2401000")
    tables = replay_tables(sit, [(dtk, 100, 2.0, 1)], harvest_acode="cc")
    assert len(tables["sit_events"]) == 1
    assert tables["sit_events"].iloc[0]["disturbance_year"] == 1
    assert tables["sit_events"].iloc[0]["target"] == pytest.approx(2.0)
    assert len(tables["sit_transitions"]) == 0
    # input tables are not mutated
    assert len(sit["sit_events"]) == 1
    assert len(sit["sit_transitions"]) == 1


@pytest.fixture(scope="module")
def replay_records():
    base = Path("results/replay-diagnostics")
    if not (base / "replay_scenario_summary.csv").exists():
        pytest.skip("replay diagnostics not generated")
    return base


def test_replay_records_area_and_event_ledgers(replay_records) -> None:
    area = pd.read_csv(replay_records / "tsa24_area_ledger.csv")
    assert area["total_area_diff_ha"].abs().max() < 1e-6
    assert area["age_matched_abs_area_diff_ha"].max() < 1e-6
    assert area["harvest_area_diff_ha"].abs().max() < 1e-6
    assert area["ws3_harvest_area_ha"].sum() == pytest.approx(
        area["cbm_reset_area_ha"].sum(), abs=1e-5)


def test_replay_records_cover_all_scenarios(replay_records) -> None:
    summary = pd.read_csv(replay_records / "replay_scenario_summary.csv")
    assert set(summary["tsa"]) == {"tsa08", "tsa16", "tsa24", "tsa40", "tsa41"}
    assert set(summary["pool"]) == {"biomass", "DOM", "ecosystem"}
    assert set(summary["scenario"]) >= {
        "base_scenario", "low_harvest_hl100_df0.5", "high_harvest_hl100_df2.2"}
    mat = pd.read_csv(replay_records / "replay_materiality.csv")
    assert "ratio_max_to_rel_5pct" in mat.columns
    assert mat["tsa"].nunique() == 5
    for frame in (summary, mat):
        for col in ("fy_commit", "fy_version", "ws3_version", "libcbm_version"):
            assert col in frame.columns and frame[col].notna().all()

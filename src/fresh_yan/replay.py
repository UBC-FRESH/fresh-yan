"""Reusable harvested-landscape replay helpers (handoff WP B, issue #27).

The replay converts a ws3 action schedule into explicit libCBM SIT events with
the pinned conventions:

- event year = ``10 * (period - 1) + 1`` (first year of the scheduled period);
- age window ``min = max = schedule age``;
- ``sit_events`` is rebuilt from scratch (any events exported from a model with
  an applied schedule are discarded; keeping them duplicates/offsets events);
- ``sit_transitions`` is emptied so libCBM does not generate spontaneous
  off-schedule disturbances.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .curves import _single_stand_inventory
from .model import biomass_pools, dom_pools, ecosystem_pools


def event_rows(
    base_events: pd.DataFrame,
    sit_tables: dict[str, pd.DataFrame],
    schedule: list[tuple],
    harvest_acode: str = "cc",
) -> pd.DataFrame:
    """Build explicit age-bounded libCBM events from a ws3 harvest schedule.

    ``base_events`` is used only for its column schema (normally an empty frame).
    ``schedule`` rows are ``(dtype_key, age, area, period)``.
    """
    rows = []
    columns = list(base_events.columns)
    theme_cols = [c for c in columns if c.startswith("theme")]
    for dtk, age, area, period in schedule:
        r = _single_stand_inventory(sit_tables, dtk).iloc[0]
        row = {c: r[c] for c in theme_cols}
        row.update({
            "species": r["species"],
            "using_age_class": "FALSE",
            "min_softwood_age": age,
            "max_softwood_age": age,
            "min_hardwood_age": age,
            "max_hardwood_age": age,
        })
        mid = columns[columns.index("MinYearsSinceDist"):
                       columns.index("efficiency")]
        for c in mid:
            row[c] = -1
        row.update({
            "efficiency": 1,
            "sort_type": 3,
            "target_type": "A",
            "target": area,
            "disturbance_type": harvest_acode,
            "disturbance_year": 10 * (period - 1) + 1,
        })
        rows.append(row)
    if not rows:
        return base_events.iloc[0:0].copy()
    return pd.DataFrame(rows)[columns]


def replay_tables(
    sit_tables: dict[str, pd.DataFrame],
    schedule: list[tuple],
    harvest_acode: str = "cc",
) -> dict[str, pd.DataFrame]:
    """Return a copy of SIT tables with only the explicit replay events/transitions."""
    empty_events = sit_tables["sit_events"].iloc[0:0]
    tables = dict(sit_tables)
    tables["sit_events"] = event_rows(empty_events, sit_tables, schedule,
                                      harvest_acode=harvest_acode)
    tables["sit_transitions"] = sit_tables["sit_transitions"].iloc[0:0]
    return tables


def add_rotation_counts(
    cbm_full: pd.DataFrame, area_tol: float = 1e-6
) -> pd.DataFrame:
    """Add ``is_event``, ``parent_identifier`` and lineage-aware ``rotation_count``.

    libCBM splits an identifier when a harvest event removes only part of a stand:
    the existing identifier keeps the harvested portion (age/tsl reset to 1) and a
    new identifier carries the unharvested remainder with its old age plus one.
    The new identifier must inherit the parent's harvest count from *before* the
    split event (the remainder was not harvested at that event).  A naive
    ``groupby('identifier').cumsum()`` resets the count to zero on split
    identifiers and falsely inflates the never-harvested population.
    """
    theme_cols = [c for c in cbm_full.columns if c.startswith("theme")]
    df = cbm_full.sort_values(["timestep", "identifier"]).reset_index(drop=True).copy()
    prev_tsl = df.groupby("identifier")["time_since_last_disturbance"].shift(1)
    prev_t = df.groupby("identifier")["timestep"].shift(1)
    is_existing = prev_t == df["timestep"] - 1
    df["is_event"] = (
        (df["timestep"] > 0)
        & (df["time_since_last_disturbance"] == 1)
        & is_existing
        & ~((df["timestep"] == 1) & (prev_tsl == 0))
    )
    by_t = {int(t): g.set_index("identifier")
            for t, g in df.groupby("timestep", sort=True)}
    counts: dict[int, int] = {}
    rot_lookup: dict[tuple[int, int], int] = {}
    parent_lookup: dict[tuple[int, int], int | None] = {}
    for t in sorted(by_t):
        curr = by_t[t]
        if t == 0:
            for ident in curr.index:
                counts[int(ident)] = 0
                rot_lookup[(t, int(ident))] = 0
                parent_lookup[(t, int(ident))] = None
            continue
        prev = by_t[t - 1]
        prev_counts = {int(ident): counts[int(ident)] for ident in prev.index}
        for ident in prev.index:
            ident = int(ident)
            if ident in curr.index:
                event = bool(curr.loc[ident, "is_event"])
                counts[ident] = prev_counts[ident] + (1 if event else 0)
        new_ids = [int(ident) for ident in curr.index if ident not in prev.index]
        if new_ids:
            residual = {
                int(pid): float(prev.loc[pid, "area"] - curr.loc[pid, "area"])
                for pid in prev.index if pid in curr.index
            }
            for nid in sorted(new_ids,
                              key=lambda i: (-float(curr.loc[i, "area"]), i)):
                nr = curr.loc[nid]
                n_area = float(nr["area"])
                cands = []
                for pid in prev.index:
                    if pid not in curr.index:
                        continue
                    pr = prev.loc[pid]
                    cr = curr.loc[pid]
                    if any(str(pr[tc]) != str(nr[tc]) for tc in theme_cols):
                        continue
                    if float(pr["age"]) != float(nr["age"]) - 1:
                        continue
                    if (float(pr["time_since_last_disturbance"]) !=
                            float(nr["time_since_last_disturbance"]) - 1):
                        continue
                    if str(pr["last_disturbance_type"]) != str(
                            nr["last_disturbance_type"]):
                        continue
                    if not bool(cr["is_event"]):
                        continue
                    if residual[int(pid)] + area_tol < n_area:
                        continue
                    cands.append(int(pid))
                if not cands:
                    raise ValueError(
                        f"no split parent found for new identifier {nid} at t={t}")
                pid = min(cands,
                          key=lambda p: (abs(residual[p] - n_area), p))
                residual[pid] -= n_area
                counts[nid] = prev_counts[pid]
                parent_lookup[(t, nid)] = pid
        for ident in curr.index:
            ident = int(ident)
            rot_lookup[(t, ident)] = counts[ident]
            if (t, ident) not in parent_lookup:
                parent_lookup[(t, ident)] = None
    keys = list(zip(df["timestep"].astype(int), df["identifier"].astype(int),
                    strict=False))
    df["rotation_count"] = [rot_lookup[k] for k in keys]
    df["parent_identifier"] = [parent_lookup.get(k) for k in keys]
    return df


def cbm_cohort_table(out) -> pd.DataFrame:
    """Merge libCBM pools, classifiers, area and state into one cohort table."""
    pools = out.pools.to_pandas()
    classifiers = out.classifiers.to_pandas()
    area = out.area.to_pandas()
    state = out.state.to_pandas()
    m = pools.merge(classifiers, on=["identifier", "timestep"], how="left")
    m = m.merge(area, on=["identifier", "timestep"], how="left")
    m = m.merge(state, on=["identifier", "timestep"], how="left")
    m["biomass"] = m[biomass_pools].sum(axis=1)
    m["DOM"] = m[dom_pools].sum(axis=1)
    m["ecosystem"] = m[ecosystem_pools].sum(axis=1)
    keep = ["identifier", "timestep", "theme0", "theme1", "theme2", "theme3",
            "theme4", "species", "area", "age", "time_since_last_disturbance",
            "last_disturbance_type", "biomass", "DOM", "ecosystem"]
    return m[keep].copy()


def ws3_cohort_table(fm) -> pd.DataFrame:
    """End-of-period ws3 area by development type and stored age class."""
    rows = []
    for period in fm.periods:
        for dtk in fm.dtypes:
            dt = fm.dt(dtk)
            for age, area in dt._areas[period].items():
                if area > 0.0:
                    rows.append({
                        "period": period,
                        "dtk": " ".join(dtk),
                        "theme4": dtk[4],
                        "age_stored": age,
                        "end_age": age + fm.period_length,
                        "area": float(area),
                    })
    return pd.DataFrame(rows)


def ws3_curve_values(fm, dtk_values, ages, metric: str) -> np.ndarray:
    """Evaluate the model's registered (simplified) ws3 curve for each row.

    ``fm`` must carry the curves plugged in by ``plugin_c_curves``; using the
    registered curves reproduces ``fm.inventory`` rather than the unsimplified
    pickle (ws3 simplifies registered curves on creation).
    """
    dtk_values = list(dtk_values)
    ages = np.asarray(ages, dtype=float)
    out = np.zeros(len(ages), dtype=float)
    by_dtype: dict[str, list[int]] = {}
    for i, dtk in enumerate(dtk_values):
        by_dtype.setdefault(str(dtk), []).append(i)
    for dtk, idx in by_dtype.items():
        dt = fm.dt(tuple(dtk.split()))
        ycomp = dt.ycomp(metric) if dt is not None else None
        if ycomp is None:
            continue
        ymax = getattr(ycomp, "xmax", None)
        for i in idx:
            age = ages[i]
            lookup = min(age, ymax) if ymax is not None else age
            out[i] = float(ycomp[lookup])
    return out


def ws3_stock_by_cohort(cohorts: pd.DataFrame, c_curves_p: pd.DataFrame,
                        metrics: tuple[str, ...] = ("biomass", "DOM", "ecosystem"),
                        fm=None) -> pd.DataFrame:
    """Attach ws3 curve stocks (tC) to a ``ws3_cohort_table`` frame."""
    out = cohorts.copy()
    if fm is not None:
        for metric in metrics:
            out[metric] = (ws3_curve_values(fm, out["dtk"], out["end_age"], metric)
                           * out["area"].to_numpy())
        return out
    max_index = int(c_curves_p.index.get_level_values("timestep").max())
    out["curve_age"] = out["end_age"].clip(upper=max_index)
    mi = pd.MultiIndex.from_arrays([out["dtk"], out["curve_age"]])
    vals = c_curves_p[list(metrics)].reindex(mi)
    for metric in metrics:
        out[metric] = vals[metric].to_numpy() * out["area"].to_numpy()
    return out

"""Figures for the near-optimal harvest analysis (handoff WP A, issue #26).

Reads records from ``results/near-optimal/`` and writes vector PDF figures:
- near_optimal_intervals.pdf: faceted baseline / exact / 0.1% / 1% / 5% harvest
  intervals normalized by each TSA's volume-maximizing base scenario;
- near_optimal_pareto_extrema.pdf: harvest-volume vs emissions-degradation
  extrema for the intermediate displacement-factor case at half-life 100;
- near_optimal_tolerance_context.pdf: normalized tolerance interpretations
  (delta / initial ecosystem carbon; delta / improvement over no harvest).

Usage:
    python scripts/near_optimal_figures.py --records-dir results/near-optimal \
        --out-dir results/near-optimal/figures
"""

from __future__ import annotations

import argparse
import os

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

TSA_NAMES = {
    "tsa08": "TSA 08", "tsa16": "TSA 16", "tsa24": "TSA 24",
    "tsa40": "TSA 40", "tsa41": "TSA 41",
}
ROLE_ORDER = ["low", "intermediate", "high"]
ROLE_LABEL = {"low": "low", "intermediate": "df50", "high": "high"}
TOL_ORDER = ["exact", "rel_0.1pct", "rel_1pct", "rel_5pct"]
TOL_LABEL = {
    "exact": "exact optimum",
    "rel_0.1pct": "0.1% of |f*|",
    "rel_1pct": "1% of |f*|",
    "rel_5pct": "5% of |f*|",
}
TOL_COLOR = {
    "exact": "#333333",
    "rel_0.1pct": "#9ecae1",
    "rel_1pct": "#4292c6",
    "rel_5pct": "#08519c",
}
TOL_OFFSET = {
    "exact": -0.27,
    "rel_0.1pct": -0.09,
    "rel_1pct": 0.09,
    "rel_5pct": 0.27,
}


def _fmt_df(value: float) -> str:
    return f"{value:.1f}"


def plot_intervals(summary: pd.DataFrame, out_path: str) -> None:
    tsas = sorted(summary["tsa"].unique())
    half_lives = sorted(summary["half_life"].unique())
    fig, axes = plt.subplots(len(tsas), len(half_lives), figsize=(7.2, 10.4),
                             sharey=True, sharex=False)
    for r, tsa in enumerate(tsas):
        for c, hl in enumerate(half_lives):
            ax = axes[r, c]
            sub = summary[(summary["tsa"] == tsa) & (summary["half_life"] == hl)]
            df_map = {}
            for role in ROLE_ORDER:
                role_sub = sub[sub["displacement_role"] == role]
                if len(role_sub) == 0:
                    continue
                df_map[role] = float(role_sub["displacement_factor"].iloc[0])
                x = ROLE_ORDER.index(role)
                base_frac = float(role_sub["baseline_harvest_frac_base"].iloc[0])
                for tol in TOL_ORDER:
                    row = role_sub[role_sub["tolerance_label"] == tol].iloc[0]
                    ymin = float(row["min_harvest_frac_base"])
                    ymax = float(row["max_harvest_frac_base"])
                    xpos = x + TOL_OFFSET[tol]
                    if tol == "exact":
                        ax.vlines(xpos, ymin, ymax, color=TOL_COLOR[tol], lw=2.4,
                                  zorder=3)
                    else:
                        ax.vlines(xpos, ymin, ymax, color=TOL_COLOR[tol], lw=2.4,
                                  alpha=0.9, zorder=2)
                        ax.hlines([ymin, ymax], xpos - 0.045, xpos + 0.045,
                                  color=TOL_COLOR[tol], lw=1.2, zorder=3)
                ax.plot(x, base_frac, marker="o", ms=4.2, mfc="white", mec="black",
                        mew=1.0, zorder=6)
            ax.set_xticks(range(len(ROLE_ORDER)))
            ax.set_xticklabels(
                [f"{ROLE_LABEL[role]}\n{_fmt_df(df_map[role])}"
                 for role in ROLE_ORDER], fontsize=7)
            ax.set_xlim(-0.5, 2.5)
            ax.set_ylim(0.0, 1.05)
            ax.grid(axis="y", color="0.85", lw=0.5, zorder=0)
            ax.tick_params(axis="y", labelsize=7)
            ax.set_title(f"{TSA_NAMES[tsa]} — half-life {int(hl)} yr", fontsize=8.5)
            if c == 0:
                ax.set_ylabel("harvest / base-scenario volume", fontsize=8)
            if r == len(tsas) - 1:
                ax.set_xlabel("displacement factor (tC/tC)", fontsize=8)
    handles = [Line2D([0], [0], color=TOL_COLOR[t], lw=2.4, label=TOL_LABEL[t])
               for t in TOL_ORDER]
    handles.append(Line2D([0], [0], marker="o", color="none", mfc="white",
                          mec="black", ms=5, label="baseline optimum"))
    fig.legend(handles=handles, loc="upper center", ncol=5, fontsize=7.5,
               frameon=False, bbox_to_anchor=(0.5, 1.005))
    fig.tight_layout(rect=(0, 0, 1, 0.975))
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out_path}", flush=True)


def plot_pareto_extrema(summary: pd.DataFrame, out_path: str) -> None:
    tsas = sorted(summary["tsa"].unique())
    fig, axes = plt.subplots(2, 3, figsize=(7.2, 5.4))
    axes = axes.ravel()
    for ax, tsa in zip(axes, tsas, strict=False):
        sub = summary[(summary["tsa"] == tsa) & (summary["half_life"] == 100) &
                      (summary["displacement_role"] == "intermediate")]
        sub = sub.sort_values("tolerance_epsilon")
        if len(sub) == 0:
            ax.set_visible(False)
            continue
        base_frac = float(sub["baseline_harvest_frac_base"].iloc[0])
        init_tco2 = float(sub["initial_ecosystem_carbon_tco2"].iloc[0])
        min_x, min_y, max_x, max_y = [0.0], [base_frac], [0.0], [base_frac]
        for tol in TOL_ORDER[1:]:
            row = sub[sub["tolerance_label"] == tol].iloc[0]
            f_star = float(row["baseline_objective_tco2"])
            min_deg = max(0.0, (float(row["min_actual_objective_tco2"]) - f_star)
                          / init_tco2 * 100.0)
            max_deg = max(0.0, (float(row["max_actual_objective_tco2"]) - f_star)
                          / init_tco2 * 100.0)
            min_x.append(min_deg)
            min_y.append(float(row["min_harvest_frac_base"]))
            max_x.append(max_deg)
            max_y.append(float(row["max_harvest_frac_base"]))
        ax.fill(np.concatenate([min_x, max_x[::-1]]),
                np.concatenate([min_y, max_y[::-1]]),
                color="#c6dbef", alpha=0.45, zorder=1)
        ax.plot(min_x, min_y, "-o", color="#d95f02", ms=3.5, lw=1.4,
                label="V_min branch")
        ax.plot(max_x, max_y, "-o", color="#1f78b4", ms=3.5, lw=1.4,
                label="V_max branch")
        ax.plot([0.0], [base_frac], marker="o", ms=4.2, mfc="white", mec="black",
                mew=1.0, zorder=6)
        df_val = float(sub["displacement_factor"].iloc[0])
        ax.set_title(f"{TSA_NAMES[tsa]} (hl=100, df={_fmt_df(df_val)})", fontsize=7.8)
        ax.set_xlabel("emission degradation (% of initial C, tCO$_2$)", fontsize=7)
        ax.set_ylabel("harvest / base-scenario volume", fontsize=7)
        ax.tick_params(labelsize=6.5)
        ax.grid(color="0.88", lw=0.5)
    for ax in axes[len(tsas):]:
        ax.set_visible(False)
    handles = [
        Line2D([0], [0], color="#d95f02", marker="o", ms=3.5, lw=1.4,
               label="minimum-harvest branch"),
        Line2D([0], [0], color="#1f78b4", marker="o", ms=3.5, lw=1.4,
               label="maximum-harvest branch"),
        Line2D([0], [0], marker="o", color="none", mfc="white", mec="black",
               ms=4.5, label="baseline optimum"),
    ]
    fig.legend(handles=handles, loc="upper center", ncol=3, fontsize=7.2,
               frameon=False, bbox_to_anchor=(0.5, 1.01))
    fig.tight_layout(rect=(0, 0, 1, 0.945))
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out_path}", flush=True)


def plot_tolerance_context(summary: pd.DataFrame, out_path: str) -> None:
    tsas = sorted(summary["tsa"].unique())
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.4))
    colors = {"tsa08": "#1b9e77", "tsa16": "#d95f02", "tsa24": "#7570b3",
              "tsa40": "#e7298a", "tsa41": "#66a61e"}
    x_eps = np.array([0.001, 0.01, 0.05])
    for tsa in tsas:
        sub = summary[summary["tsa"] == tsa]
        med_c = []
        med_i = []
        for eps in x_eps:
            rows = sub[np.isclose(sub["tolerance_epsilon"], eps)]
            med_c.append(float(rows["delta_frac_initial_carbon"].median()))
            valid = rows[rows["improvement_ratio_flag"] == "ok"]
            med_i.append(float(valid["delta_frac_improvement"].median())
                         if len(valid) else np.nan)
        axes[0].plot(x_eps * 100, np.asarray(med_c) * 100, marker="o", ms=3.5,
                     color=colors[tsa], label=TSA_NAMES[tsa])
        axes[1].plot(x_eps * 100, med_i, marker="o", ms=3.5,
                     color=colors[tsa], label=TSA_NAMES[tsa])
    axes[0].set_yscale("log")
    axes[0].set_ylabel("delta / initial ecosystem C (%)", fontsize=7.5)
    axes[0].set_title("Tolerance relative to initial ecosystem carbon", fontsize=8)
    axes[1].set_yscale("log")
    axes[1].axhline(1.0, color="black", lw=0.9, ls="--")
    axes[1].set_ylabel("delta / (f_no_harvest - f*)", fontsize=7.5)
    axes[1].set_title("Tolerance relative to improvement over no harvest",
                      fontsize=8)
    for ax in axes:
        ax.set_xlabel("objective tolerance, % of |f*|", fontsize=7.5)
        ax.set_xticks([0.1, 1, 5])
        ax.set_xticklabels(["0.1", "1", "5"])
        ax.grid(color="0.88", lw=0.5)
        ax.tick_params(labelsize=7)
    handles = [Line2D([0], [0], color=colors[t], marker="o", ms=3.5, lw=1.2,
                      label=TSA_NAMES[t]) for t in tsas]
    fig.legend(handles=handles, loc="upper center", ncol=5, fontsize=7,
               frameon=False, bbox_to_anchor=(0.5, 1.02))
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {out_path}", flush=True)


def main(records_dir: str, out_dir: str) -> None:
    os.makedirs(out_dir, exist_ok=True)
    summary = pd.read_csv(os.path.join(records_dir, "near_optimal_summary.csv"))
    plot_intervals(summary, os.path.join(out_dir, "near_optimal_intervals.pdf"))
    plot_pareto_extrema(summary, os.path.join(out_dir,
                                               "near_optimal_pareto_extrema.pdf"))
    plot_tolerance_context(summary, os.path.join(out_dir,
                                                 "near_optimal_tolerance_context.pdf"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--records-dir", default="results/near-optimal")
    parser.add_argument("--out-dir", default="results/near-optimal/figures")
    args = parser.parse_args()
    main(args.records_dir, args.out_dir)

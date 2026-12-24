"""IA-PLOT frozen frontiers: achieved HOLD null risk against ALT recall and capped loss, from aggregate tables only."""
import argparse
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

KEYS = ["rho0", "arm", "alpha", "profile", "stratum"]
RISK = ["risk", "wilson_lower", "wilson_upper"]
METRICS = {"recall": "Useful recall", "loss": "Mean capped loss (days)"}
VALUES = [f"{metric}_{name}" for metric in METRICS for name in ("estimate", "lower", "upper")]
ALPHAS, SIZES = (.01, .025, .05, .075), (4., 5.5, 7., 8.5)
PROFILES = {"COMPOSITE": "-", "CLEAN_ONLY": "--"}
GROUPS = {"Historical arms": {"ANGULAR_FIT": ("#0072B2", "o"), "ANGULAR_EWMA": ("#56B4E9", "s"),
                              "KENDALL64": ("#009E73", "^")},
          "Other arms": {"EWMA_PRODUCT": ("#E69F00", "D"), "ROBUST_ANGULAR32": ("#D55E00", "v"),
                         "KENDALL_BANK": ("#CC79A7", "P")}}
ARMS = {arm: style for arms in GROUPS.values() for arm, style in arms.items()}


def load(bundle, rho0, j, stratum, global_risk):
    """Joined cells of the plotted arms in CAL nominal order; global_risk reads risk at the recorded worst stratum."""
    risk = pd.read_csv(bundle / "RISK.csv", float_precision="round_trip",
                       usecols=[*KEYS, "threshold", *RISK, "worst_stratum"])
    power = pd.read_csv(bundle / "POWER.csv", float_precision="round_trip",
                        usecols=[*KEYS, "j", "threshold", *VALUES])
    if global_risk:
        worst = risk.loc[risk["stratum"] == risk["worst_stratum"], KEYS[:-1] + RISK]
        risk = risk.drop(columns=RISK).merge(worst, on=KEYS[:-1], validate="many_to_one")
    chosen = ((power["rho0"] == rho0) & (power["j"] == j) & (power["stratum"] == stratum)
              & power["arm"].isin(list(ARMS)) & power["profile"].isin(list(PROFILES)))
    cells = power[chosen].merge(risk, on=KEYS, validate="many_to_one", suffixes=("_power", "_risk"))
    cells = cells.sort_values("alpha")
    found = {pair: tuple(group) for pair, group in cells.groupby(["arm", "profile"])["alpha"]}
    missing = [pair for pair in product(ARMS, PROFILES) if found.get(pair) != ALPHAS]
    if missing:
        raise ValueError(f"need the CAL nominal points {ALPHAS} exactly once for {missing}")
    if (cells["threshold_power"] != cells["threshold_risk"]).any():
        raise ValueError("RISK and POWER were read at different frozen thresholds")
    return cells


def legend_handles():
    """Arms by group, then marker size by CAL nominal point, then the interval style."""
    handles = []
    for title, arms in GROUPS.items():
        handles.append(Line2D([], [], linestyle="none", label=title))
        handles += [Line2D([], [], color=color, marker=marker, label=arm) for arm, (color, marker) in arms.items()]
    handles.append(Line2D([], [], linestyle="none", label="CAL nominal risk"))
    handles += [Line2D([], [], color="0.3", linestyle="none", marker="o", markersize=size, label=f"{alpha:g}")
                for alpha, size in zip(ALPHAS, SIZES)]
    return handles + [Line2D([], [], color="0.3", alpha=.5, linewidth=.9, label="95% intervals, pointwise")]


def render(cells, rho0, j, stratum, global_risk):
    """One row per profile and one column per ALT metric; intervals are drawn on the COMPOSITE row only."""
    figure = Figure(figsize=(12, 8), layout="constrained")
    axes = figure.subplots(2, 2, sharex="row", sharey="col")
    for (profile, line), row in zip(PROFILES.items(), axes):
        composite = profile == "COMPOSITE"
        for (metric, label), axis in zip(METRICS.items(), row):
            for arm, (color, marker) in ARMS.items():
                cell = cells[(cells["arm"] == arm) & (cells["profile"] == profile)]
                x, y = cell["risk"], cell[f"{metric}_estimate"]
                axis.plot(x, y, line, color=color, linewidth=1.2)
                axis.scatter(x, y, s=np.square(SIZES), marker=marker, edgecolors=color,
                             facecolors=color if composite else "white", zorder=3)
                if composite:
                    axis.hlines(y, cell["wilson_lower"], cell["wilson_upper"], colors=color, linewidth=.9, alpha=.5)
                    axis.vlines(x, cell[f"{metric}_lower"], cell[f"{metric}_upper"], colors=color, linewidth=.9,
                                alpha=.5)
            axis.set(title=f"{profile} cutoffs", ylabel=label,
                     xlabel="Worst-stratum HOLD null risk" if global_risk else f"HOLD null risk on {stratum}")
            axis.grid(alpha=.25)
    figure.suptitle(f"Cutoffs frozen on CAL; ALT {stratum}, {j} direction pair, rho0 = {rho0:g}")
    figure.legend(handles=legend_handles(), loc="outside right upper", frameon=False)
    return figure


def main(argv=None):
    """Command-line entry point: render one PNG/PDF pair from an existing aggregate bundle."""
    parser = argparse.ArgumentParser(description="IA-PLOT frozen aggregate risk frontiers.")
    parser.add_argument("--input", type=Path, required=True, help="bundle directory holding RISK.csv and POWER.csv")
    parser.add_argument("--output", type=Path, required=True, help="figure stem; .png and .pdf are appended")
    parser.add_argument("--rho0", type=float, default=.4)
    parser.add_argument("--j", default="WEAK")
    parser.add_argument("--stratum", default="SCALE_AXIS_X2")
    parser.add_argument("--global-risk", action="store_true", help="plot the worst-stratum HOLD risk on x")
    args = parser.parse_args(argv)
    targets = [Path(f"{args.output}{suffix}") for suffix in (".png", ".pdf")]
    if any(target.exists() for target in targets):
        parser.error("need a new figure stem")
    settings = args.rho0, args.j, args.stratum, args.global_risk
    figure = render(load(args.input, *settings), *settings)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    for target in targets:
        figure.savefig(target, dpi=200)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

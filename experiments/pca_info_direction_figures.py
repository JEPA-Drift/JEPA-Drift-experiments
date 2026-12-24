"""IA-M4 figures of the direction study, drawn from published aggregate tables only.

Reading limits:
- Nothing is simulated, refitted or reweighted; every marker is one stored aggregate row.
- Attained HOLD risks differ between arms, so a common nominal level is not a certified risk match.
"""
import argparse
import sys
import textwrap
from itertools import product
from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

WIDTHS, DRIFT, J_WEAK, J_STRONG = (20, 97), "SPARSE_UNKNOWN", 0.05, 0.2231435513
ONSET, ANCHORS, WINDOWS = 126, (126, 142, 158, 190, 250), (16, 32, 64, 128)
FILLED = {0.025: False, 0.05: True}
ALPHAS = tuple(FILLED)
REFERENCES, UNSHRUNK = ("INFO_MIX_W128", "PREFIX_MIX_W128"), "LR_MEAN_UNSHRUNK"
CONTROLS = (*REFERENCES, "FULL_MIX")
FAMILIES = {"LR_JS": ("#D55E00", "D"), "LR_MEAN": ("#CC79A7", "P"), "LR_INFO": ("#000000", "X"),
            "LR_SOFT0.5": ("#7F3C8D", "<"), "LR_SOFT1": ("#8C564B", ">"), UNSHRUNK: ("#E69F00", "v")}
STYLES = {"INFO_MIX_W128": ("#0072B2", "o"), "PREFIX_MIX_W128": ("#56B4E9", "s"), "FULL_MIX": ("#009E73", "^"),
          **FAMILIES}
BACKGROUNDS, STRATA = ("GAUSSIAN", "GARCH_T7", "BLOCK_BOOT_T7"), ("CLEAN", "SCALE_X2")
GEOMETRIES, PREFIXES = {"FULL_PCA": 97, "RESIDUAL_PCA": 96}, (1, 2, 4, 8, 16, 32, 64)
TARGETS = {"MARKET": ("#882255", "o"), "RESIDUAL": ("#117733", "s")}
INTERVAL = ("estimate", "lower", "upper")
LOSS = [f"capped_loss_{name}" for name in INTERVAL]
LOSS_LABEL = "Base-averaged capped first-hit loss (trading days)"
GAIN, FRACTION = "drift_gain", "projected_information_fraction"


def completed(folder):
    """Whether a run finished; both runners write DESIGN.json last. Any other folder is reported and skipped."""
    done = (folder / "DESIGN.json").is_file()
    if not done:
        print(f"skipped {folder}: no completed run (DESIGN.json absent)", file=sys.stderr)
    return done


def load(path, fixed, keys, values):
    """Rows at the fixed column values; every combination of the key values must occur once with defined values."""
    table = pd.read_csv(path, float_precision="round_trip")
    columns = [*fixed, *keys, *values]
    missing = [name for name in columns if name not in table.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    table = table[columns]
    for name, value in fixed.items():
        table = table[table[name] == value]
    found = list(table[list(keys)].itertuples(index=False, name=None))
    wanted = list(product(*keys.values()))
    bad = [key for key in wanted if found.count(key) != 1]
    if bad:
        raise ValueError(f"{path}: need exactly one row per {tuple(keys)} at {fixed}; failing cells {bad}")
    table = table[[key in wanted for key in found]]
    if table.isna().to_numpy().any():
        raise ValueError(f"{path}: undefined values in required cells at {fixed}")
    return table


def m1_cells(root, K, j, arms):
    """ALT loss joined to HOLD risk of one M1 cell; both tables must refer to the same frozen cutoffs."""
    folder, keys = root / f"gaussian_k{K}", dict(arm=arms, nominal_alpha=ALPHAS)
    hold = load(folder / "HOLD.csv", dict(K=K), keys, ["cutoff", "risk", "wilson_lower", "wilson_upper"])
    loss = load(folder / "OUTCOMES.csv", dict(K=K, drift=DRIFT, j=j), keys, ["cutoff", *LOSS])
    cells = loss.merge(hold, on=["K", *keys], suffixes=("", "_hold"), validate="one_to_one")
    if (cells["cutoff"] != cells["cutoff_hold"]).any():
        raise ValueError(f"{folder}: HOLD and OUTCOMES were read at different frozen cutoffs")
    return cells


def face(arm, alpha):
    """Scatter style: colour and shape give the arm, an open or filled face gives the CAL nominal level."""
    color, marker = STYLES[arm]
    return dict(marker=marker, edgecolors=color, facecolors=color if FILLED[alpha] else "white", s=45, zorder=3)


def point_handles(arms):
    """Legend of the arms, the two nominal levels and the interval style."""
    handles = [Line2D([], [], color=STYLES[arm][0], marker=STYLES[arm][1], linestyle="none", label=arm)
               for arm in arms]
    handles += [Line2D([], [], color="0.3", marker="o", linestyle="none", label=f"CAL nominal {alpha:g}",
                       markerfacecolor="0.3" if filled else "white") for alpha, filled in FILLED.items()]
    return handles + [Line2D([], [], color="0.3", alpha=.5, linewidth=.9, label="95% intervals, pointwise")]


def finish(figure, title, handles, caption):
    """Figure with its title, one shared legend on the right and a wrapped caption below."""
    figure.suptitle(title)
    figure.legend(handles=handles, loc="outside right upper", frameon=False)
    figure.supxlabel(textwrap.fill(caption, int(13 * figure.get_figwidth())), fontsize=8)
    return figure


def draw_points(axis, cells, risk):
    """Loss against the named risk column; only the single-null M1 risk has a stored Wilson interval."""
    for alpha in ALPHAS:
        axis.axvline(alpha, color="0.7", linestyle=":", linewidth=.9)
    for cell in cells.itertuples():
        color, x, y = STYLES[cell.arm][0], getattr(cell, risk), cell.capped_loss_estimate
        if risk == "risk":
            axis.hlines(y, cell.wilson_lower, cell.wilson_upper, colors=color, linewidth=.9, alpha=.5)
        axis.vlines(x, cell.capped_loss_lower, cell.capped_loss_upper, colors=color, linewidth=.9, alpha=.5)
        axis.scatter(x, y, **face(cell.arm, cell.nominal_alpha))
    axis.grid(alpha=.25)


def risk_loss_figure(root, panels, families):
    """M1 attained HOLD risk against ALT capped loss, one panel per (K, J)."""
    arms = (*CONTROLS, *families)
    figure = Figure(figsize=(4.6 * len(panels) + 2.6, 5.2), layout="constrained")
    axes = figure.subplots(1, len(panels), sharex=True, sharey=True, squeeze=False)[0]
    for (K, j), axis in zip(panels, axes):
        draw_points(axis, m1_cells(root, K, j, arms), "risk")
        axis.set_title(f"K = {K}, {DRIFT}, J = {j:.3g} nats/day", fontsize=10)
        axis.set(xlabel="Attained HOLD null risk (Gaussian null)", ylabel=LOSS_LABEL)
        axis.label_outer()
    return finish(figure, "Attained null risk and detection loss", point_handles(arms),
                  "Cutoffs are frozen on CAL. Dotted verticals mark the nominal levels 0.025 and 0.05. Attained risks "
                  "differ between arms, so points at one nominal level are not risk-matched.")


def paired_figure(root, panels, families):
    """M1 paired capped-loss differences of each family minus INFO and PREFIX at a common nominal level."""
    keys = dict(arm=families, reference=REFERENCES, nominal_alpha=ALPHAS)
    rows = list(product(*keys.values()))
    figure = Figure(figsize=(5.6 * len(panels) + 2.6, 2.4 + .6 * len(rows)), layout="constrained")
    for (K, j), axis in zip(panels, figure.subplots(1, len(panels), sharex=True, squeeze=False)[0]):
        cells = load(root / f"gaussian_k{K}" / "PAIRED.csv", dict(K=K, drift=DRIFT, j=j, outcome="CAPPED_LOSS"), keys,
                     [*INTERVAL, "arm_hold_risk", "reference_hold_risk"])
        cells = cells.set_index(list(keys)).loc[rows].reset_index()
        axis.axvline(0.0, color="0.3", linewidth=.9)
        for y, cell in enumerate(cells.itertuples()):
            axis.hlines(y, cell.lower, cell.upper, colors=STYLES[cell.arm][0], linewidth=.9, alpha=.5)
            axis.scatter(cell.estimate, y, **face(cell.arm, cell.nominal_alpha))
        axis.set_yticks(range(len(rows)), [
            f"vs {cell.reference}\nHOLD risk {cell.arm_hold_risk:.3f} vs {cell.reference_hold_risk:.3f}"
            for cell in cells.itertuples()], fontsize=8)
        axis.invert_yaxis()
        axis.set_title(f"K = {K}, {DRIFT}, J = {j:.3g} nats/day", fontsize=10)
        axis.set_xlabel("Paired capped-loss difference (trading days)")
        axis.grid(alpha=.25)
    return finish(figure, "Direction family minus reference mixture", point_handles(families),
                  "Negative values favour the direction family. Pairs share ALT bases and the nominal level, not the "
                  "attained risk, which is printed for family vs reference. Exploratory.")


def direction_figure(root, widths, families, window):
    """Offline M1 direction quality at the fixed anchor days: expected increment above, projected fraction below."""
    arms = tuple(dict.fromkeys((*families, UNSHRUNK)))
    figure = Figure(figsize=(4.6 * len(widths) + 2.6, 7.4), layout="constrained")
    axes = figure.subplots(2, len(widths), sharex=True, sharey="row", squeeze=False)
    zero_share = dict.fromkeys(arms, 0.0)
    for K, (gain, fraction) in zip(widths, axes.T):
        cells = load(root / f"gaussian_k{K}" / "DIAGNOSTICS.csv", dict(K=K, drift=DRIFT, j=J_STRONG, window=window),
                     dict(arm=arms, day=ANCHORS), [GAIN, FRACTION, "zero_fraction"]).sort_values("day")
        gain.axhline(0.0, color="0.3", linewidth=.9)
        gain.axhline(J_STRONG, color="0.3", linewidth=.9, linestyle="--")
        for arm in arms:
            cell, (color, marker) = cells[cells["arm"] == arm], STYLES[arm]
            zero_share[arm] = max(zero_share[arm], cell["zero_fraction"].max())
            for axis, metric in ((gain, GAIN), (fraction, FRACTION)):
                axis.plot(cell["day"], cell[metric], color=color, marker=marker, linewidth=1.2)
        for axis in (gain, fraction):
            axis.axvline(ONSET, color="0.7", linestyle=":", linewidth=1.2)
            axis.set_xticks(ANCHORS)
            axis.grid(alpha=.25)
        gain.set_title(f"K = {K}, w = {window}", fontsize=10)
        fraction.set_xlabel(f"Anchor day (onset {ONSET})")
        fraction.set_ylim(bottom=0.0)
    axes[0, 0].set_ylabel("Expected drift increment (nats/day)")
    axes[1, 0].set_ylabel("Projected information fraction")
    handles = [Line2D([], [], color=STYLES[arm][0], marker=STYLES[arm][1], label=arm) for arm in arms]
    handles += [Line2D([], [], color="0.3", linewidth=.9, label="Zero expected increment"),
                Line2D([], [], color="0.3", linewidth=.9, linestyle="--", label="J, true direction known"),
                Line2D([], [], color="0.7", linewidth=1.2, linestyle=":", label=f"Onset, day {ONSET}")]
    shares = ", ".join(f"{arm} {share:.1%}" for arm, share in zero_share.items())
    return finish(figure, f"Offline direction estimates, {DRIFT}, J = {J_STRONG:.3g} nats/day", handles,
                  "Zero estimates stay in both means, with projected fraction 0 and increment 0; largest zero share "
                  f"over the plotted anchors: {shares}. Values are path means at five fixed anchor days and lines only "
                  f"join them. A {window}-day window is entirely post-onset from day {ONSET + window}.")


def transfer_figure(root, background, families, stratum):
    """M2 maximum attained risk at COMPOSITE cutoffs against ALT loss, one panel per target and projection."""
    arms = (*CONTROLS, *(family for family in families if family != UNSHRUNK))
    cells = load(root / f"transfer_{background.lower()}" / "POWER.csv",
                 dict(background=background, calibration="COMPOSITE", stratum=stratum, j=J_WEAK),
                 dict(target=TARGETS, geometry=GEOMETRIES, arm=arms, nominal_alpha=ALPHAS),
                 ["max_stratum_hold_risk", *LOSS])
    figure = Figure(figsize=(11.8, 8.6), layout="constrained")
    axes = figure.subplots(len(TARGETS), len(GEOMETRIES), sharex=True, sharey=True)
    for (target, geometry), axis in zip(product(TARGETS, GEOMETRIES), axes.flat):
        chosen = (cells["target"] == target) & (cells["geometry"] == geometry)
        draw_points(axis, cells[chosen], "max_stratum_hold_risk")
        axis.set_title(f"{background}, {target} target, {geometry}", fontsize=10)
        axis.set(xlabel="Maximum attained HOLD null risk across strata", ylabel=LOSS_LABEL)
        axis.label_outer()
    return finish(figure, f"Transfer at COMPOSITE cutoffs, loss on ALT {stratum}", point_handles(arms),
                  f"The horizontal value is the larger attained HOLD risk over {' and '.join(STRATA)}; no interval is "
                  f"drawn for this maximum. The raw shift has J = {J_WEAK:g} nats/day under a clean Gaussian reference. "
                  "Dotted verticals mark the nominal levels. Synthetic data, conditional on one FIT draw.")


def geometry_figure(root):
    """M2 exact clean-Gaussian retention of fixed fitted prefixes beside their share of population variance."""
    figure = Figure(figsize=(11.8, 5.0), layout="constrained")
    axes = figure.subplots(1, len(GEOMETRIES), sharey=True)
    for (geometry, K), axis in zip(GEOMETRIES.items(), axes):
        depths = (*PREFIXES, K)
        cells = load(root / "transfer_gaussian" / "GEOMETRY.csv",
                     dict(background="GAUSSIAN", stratum="CLEAN", j=J_WEAK, geometry=geometry, K=K),
                     dict(target=TARGETS, d=depths), ["variance_share", "retained_fraction"]).sort_values("d")
        for target, (color, marker) in TARGETS.items():
            cell = cells[cells["target"] == target]
            axis.plot(cell["d"], cell["retained_fraction"], color=color, marker=marker, linewidth=1.2)
        axis.plot(cell["d"], cell["variance_share"], "--", color="0.3", marker=".", linewidth=1.2)
        axis.set_xscale("log", base=2)
        axis.set_xticks(depths, [str(d) for d in depths])
        axis.minorticks_off()
        axis.set_title(f"{geometry}, K = {K}", fontsize=10)
        axis.set_xlabel("Prefix size d (fitted axes, log scale)")
        axis.grid(alpha=.25)
    axes[0].set(ylabel="Fraction of total", ylim=(-.03, 1.03))
    handles = [Line2D([], [], color=color, marker=marker, label=f"Retained KL, {target} target")
               for target, (color, marker) in TARGETS.items()]
    handles.append(Line2D([], [], color="0.3", linestyle="--", marker=".", label="Population variance share"))
    return finish(figure, "Explained variance and retained information, GAUSSIAN CLEAN", handles,
                  "Retained KL is the exact Gaussian value of a fixed fitted prefix, averaged over the ALT targets and "
                  "divided by the full-panel KL. Variance share uses the variance of all fitted axes, PC1 included.")


def main(argv=None):
    """Command-line entry point: render each figure whose aggregate folders are complete into a new directory."""
    parser = argparse.ArgumentParser(description="IA-M4 figures from published aggregate tables.")
    parser.add_argument("--results", type=Path, required=True, help="root holding gaussian_k* and transfer_* folders")
    parser.add_argument("--output", type=Path, required=True, help="new directory for the PNG and PDF files")
    parser.add_argument("--direction-family", nargs="+", choices=list(FAMILIES), default=["LR_JS"],
                        help=f"one or two families; M2 never runs {UNSHRUNK}, so transfer figures leave it out")
    parser.add_argument("--window", type=int, choices=WINDOWS, default=64, help="window of the direction figure")
    parser.add_argument("--weak-panel", action="store_true", help="add the weak K = 97 cell to the M1 loss figures")
    parser.add_argument("--transfer-stratum", choices=STRATA, default="CLEAN", help="ALT stratum of the M2 loss")
    args = parser.parse_args(argv)
    root, families = args.results, tuple(dict.fromkeys(args.direction_family))
    if len(families) > 2 or args.output.exists():
        parser.error("need at most two direction families and a new output directory")
    widths = [K for K in WIDTHS if completed(root / f"gaussian_k{K}")]
    backgrounds = [name for name in BACKGROUNDS if completed(root / f"transfer_{name.lower()}")]
    if not widths and not backgrounds:
        parser.error(f"no completed aggregate folder under {root}")
    figures = {}
    if widths:
        panels = [(K, J_STRONG) for K in widths]
        if args.weak_panel and WIDTHS[-1] in widths:
            panels.append((WIDTHS[-1], J_WEAK))
        figures["m1_risk_loss"] = risk_loss_figure(root, panels, families)
        figures["m1_paired_loss"] = paired_figure(root, panels, families)
        figures["m1_direction_gain"] = direction_figure(root, widths, families, args.window)
    for background in backgrounds:
        figures[f"m2_transfer_{background.lower()}"] = transfer_figure(root, background, families, args.transfer_stratum)
    if "GAUSSIAN" in backgrounds:
        figures["m2_geometry"] = geometry_figure(root)
    args.output.mkdir(parents=True)
    for (stem, figure), suffix in product(figures.items(), (".png", ".pdf")):
        figure.savefig(args.output / f"{stem}{suffix}", dpi=200)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

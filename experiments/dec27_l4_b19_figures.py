"""B19 Article C figures from the reviewed B07, B10 and parity aggregate CSVs.

CLI: python -m experiments.dec27_l4_b19_figures --output-dir DIR [--root DIR]
The parent of DIR must exist and DIR must be new. Any error publishes nothing.

Nothing is fitted, resampled or chosen by outcome, and a missing, repeated or unexpected grid
key is an error. Each emitted CSV has the path, SHA-256 and one-based line of its source rows,
and its figure is drawn from that CSV as written. An interaction is (JEPA minus reference) under
diagonal Page minus the same difference under MEAN_BANK. A parity change is arm minus reference
arm. Both signs are checked against the saved arm means.
"""
import argparse
import hashlib
import io
import textwrap
from collections import Counter
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from experiments import dec26_l4_l05 as l05
from experiments import masked_night_figures as figures
from jepadrift.pipelines import save_fair_csv

ROOT = Path(__file__).resolve().parents[1]
ALPHA, N_PAIRS, N_HOLD, TOLERANCE = 0.05, 128, 1024, 1e-9
CLEAN, PRIVATE = "CLEAN", "PRIVATE_SCALE_X2"
COMPOSITE, KNOWN = "COMPOSITE", "KNOWN_REGIME"
BASE_ANY, POSITIVE = "BASE_ANY", "ORIENTATION_PLUS"
PAGE, ADJACENT = "DIAGONAL_LR_JS", "MEAN_BANK"
WALD = "ASYMPTOTIC_WALD_CONDITIONAL_ON_FIT_CAL_AND_BANK"
CONSTANT = "DEGENERATE_NO_INTERVAL"
PRIMARY, TABLE_ONLY = "PRIMARY", "TABLE_ONLY"
LABELS = {"JEPA": "JEPA8", "RECONSTRUCTION": "reconstruction8",
          "SHUFFLED_JEPA": "shuffled-label JEPA8", "PCA": "PCA8"}
REFERENCES = ("RECONSTRUCTION", "SHUFFLED_JEPA", "PCA")

B10 = {"record": "INTERACTION", "policy": COMPOSITE, "detector": PAGE,
       "reference_detector": ADJACENT}
INTERACTION_SOURCES = {
    101: ("results/dec27_l4_b07/INTERACTION.csv", {"accumulated": PAGE, "two_window": ADJACENT}),
    111: ("results/dec27_l4_b10/W111/alt.csv", B10),
    112: ("results/dec27_l4_b10/W112/alt.csv", B10)}
PARITY_SOURCES = {
    101: ("results/dec27_l4_parity_control", "world_id"),
    113: ("results/dec27_l4_parity_transfer", "return_generator_world_id")}
PAIRS = (*((f"ODD_{view}8", f"RAW_{view}8") for view in LABELS), ("RAW_PCA4", "RAW_PCA8"))
ARMS = tuple(dict.fromkeys(arm for pair in PAIRS for arm in pair))
CELL = ("endpoint", "policy", "condition")
CELLS = tuple(product((BASE_ANY, POSITIVE), (COMPOSITE, KNOWN), (PRIVATE, CLEAN)))
PANELS = ((COMPOSITE, PRIVATE), (KNOWN, CLEAN))

LINEAGE = ("source_path", "source_sha256", "source_line")
CONTRAST = ("status", "n_pairs", "delta", "se", "lo95", "hi95", "interval", "interval_scope",
            "risk_equivalence")
FOUR = ("jepa_accumulated", "reference_accumulated", "jepa_two_window", "reference_two_window")
MEANS = tuple(f"{arm}_mean" for arm in FOUR)
RISKS = tuple(f"{arm}_hold_risk_base_any" for arm in FOUR)
INTERACTION_COPIED = (
    "world_id", "condition", "alpha", "metric", "view", "reference_view", *MEANS, *RISKS,
    *CONTRAST)
INTERACTION_COLUMNS = (
    *LINEAGE, "policy", "page_detector", "adjacent_detector", *INTERACTION_COPIED)
PASSES = "encoder_passes_per_raw_row"
PARITY_COPIED = (
    "alpha", "metric", *CELL, "regime_input", "view", "arm", "reference_arm", PASSES,
    f"reference_{PASSES}", "hold_risk", "reference_hold_risk", *CONTRAST)
PARITY_COLUMNS = (
    *LINEAGE, "hold_source_path", "hold_source_sha256", "hold_source_line",
    "reference_hold_source_line", "world_id", "panel", *PARITY_COPIED, "mean_loss",
    "reference_mean_loss", "n_hold_alarm", "reference_n_hold_alarm", "n_hold")

INTERACTION, PARITY = "articlec_interaction", "articlec_parity"
CAPTIONS = {
    INTERACTION: (
        "Paired capped-loss interaction in ticks on persistent MEAN ALT under PRIVATE_SCALE_X2: "
        "(JEPA8 minus reference) under diagonal Page, minus (JEPA8 minus reference) under the "
        "adjacent-window MEAN_BANK. Every arm uses its composite cutoff at nominal 0.05. Positive "
        "values mean that Page raises the loss of JEPA8 relative to the reference. Bars are "
        "pointwise 95% intervals over 128 ALT bases, conditional on one fitted world and its "
        "realized CAL. They are neither simultaneous nor inference across worlds. The columns at "
        "the right are the separate attained base-any HOLD risks of the four arms. These risks "
        "differ, and equal population risk is not established. W101 is the screened world (B07). "
        "W111 and W112 are fresh fits (B10), where shuffled-label JEPA8 is a diagnostic "
        "reference."),
    PARITY: (
        "Paired change in capped loss on persistent MEAN ALT at nominal 0.05 with the diagonal "
        "Page detector. The first four pairs are odd minus raw at width eight. The last is the "
        "width control, raw PCA4 minus raw PCA8. Base-any averages both signs of a base at a "
        "cutoff ranked on the maximum over signs. Positive orientation uses the predesignated "
        "sign at its own separately ranked cutoff. CLEAN known-regime cutoffs are privileged: "
        "they use the declared regime, which the composite does not receive. Raw codes cost one "
        "encoder pass per monitored row and direct odd codes cost two. Bars are pointwise 95% "
        "intervals over 128 bases, conditional on the frozen fits and realized CAL. Open "
        "diamonds mark a difference that is constant over bases and has no interval. HOLD "
        "columns are attained alarms per 1,024 bases of each arm. Changes are read at these "
        "attained risks and are not an equal-population-risk comparison. W113 returns are "
        "scored with the frozen W101 encoders. The CSV also has the other two policy and regime "
        "cells.")}


def read_table(root, path, columns):
    """(table, SHA-256) of one aggregate CSV that has the columns and one line per row."""
    data = (Path(root) / path).read_bytes()
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip", low_memory=False)
    missing = [name for name in columns if name not in table.columns]
    if missing:
        raise ValueError(f"{path} lacks the columns {missing}")
    if len(table) + 1 != len(data.splitlines()):
        raise ValueError(f"{path} does not have one line per row")
    return table, hashlib.sha256(data).hexdigest()


def select(table, where, fixed, keys, grid):
    """Rows with the fixed values in grid order, each grid key exactly once and no other key."""
    chosen = np.ones(len(table), dtype=bool)
    for name, value in fixed.items():
        if isinstance(value, float):
            chosen &= np.isclose(table[name], value, rtol=0.0, atol=TOLERANCE)
        else:
            chosen &= (table[name] == value).to_numpy()
    rows = table[chosen]
    found = list(rows[list(keys)].itertuples(index=False, name=None))
    missing, extra = Counter(grid) - Counter(found), Counter(found) - Counter(grid)
    if missing or extra:
        raise ValueError(f"{where}: missing keys {dict(missing)}, unexpected keys {dict(extra)}")
    order = {key: place for place, key in enumerate(grid)}
    return rows.iloc[sorted(range(len(found)), key=lambda place: order[found[place]])]


def check_contrast(row, expected, where):
    """Raise unless the sign, the pair count and the interval of one contrast are consistent."""
    if row["status"] != "COMPLETE" or row["n_pairs"] != N_PAIRS:
        raise ValueError(f"{where}: status {row['status']!r}, {row['n_pairs']} pairs")
    if not np.isclose(row["delta"], expected, rtol=0.0, atol=TOLERANCE):
        raise ValueError(f"{where}: delta {row['delta']} but the arm means give {expected}")
    limits = np.array([row["se"], row["lo95"], row["hi95"]], dtype=float)
    if row["interval"] == CONSTANT:
        valid = np.isnan(limits).all()
    else:
        valid = (row["interval"] == WALD and np.isfinite(limits).all() and limits[0] > 0.0
                 and limits[1] <= row["delta"] <= limits[2])
    if not valid:
        raise ValueError(f"{where}: limits {limits} do not fit interval {row['interval']!r}")


def load_interaction(root):
    """(rows, digests) of the three references in each of the three worlds."""
    rows, digests = [], {}
    for world, (path, detectors) in INTERACTION_SOURCES.items():
        table, digests[path] = read_table(root, path, (*INTERACTION_COPIED, *detectors))
        fixed = {"world_id": world, "alpha": ALPHA, "condition": PRIVATE, "metric": "LOSS",
                 "view": "JEPA", **detectors}
        chosen = select(table, path, fixed, ("reference_view",), [(name,) for name in REFERENCES])
        for index, row in zip(chosen.index, chosen.to_dict("records")):
            where = f"{path} line {index + 2}"
            means = [row[name] for name in MEANS]
            check_contrast(row, (means[0] - means[1]) - (means[2] - means[3]), where)
            if not all(0.0 <= row[name] <= 1.0 for name in RISKS):
                raise ValueError(f"{where}: a HOLD risk is missing or out of range")
            rows.append({
                "source_path": path, "source_sha256": digests[path], "source_line": index + 2,
                "policy": COMPOSITE, "page_detector": PAGE, "adjacent_detector": ADJACENT,
                **{name: row[name] for name in INTERACTION_COPIED}})
    return rows, digests


def _arms(table, path, world):
    """Every arm row of one table by (arm, *CELL), with its one-based source line."""
    keys = ("arm", *CELL)
    grid = [(arm, *cell) for arm, cell in product(ARMS, CELLS)]
    chosen = select(table, path, {"record": "ARM", "alpha": ALPHA, **world}, keys, grid)
    return {tuple(row[name] for name in keys): {"line": index + 2, **row}
            for index, row in zip(chosen.index, chosen.to_dict("records"))}


def load_parity(root):
    """(rows, digests) of all five pairs in every endpoint, policy and regime of both worlds."""
    rows, digests = [], {}
    grid = [(*pair, *cell) for pair, cell in product(PAIRS, CELLS)]
    for number, (directory, column) in PARITY_SOURCES.items():
        path, hold_path, world = f"{directory}/ALT.csv", f"{directory}/HOLD.csv", {column: number}
        table, digests[path] = read_table(
            root, path, (*PARITY_COPIED, column, "record", "mean_loss", "hold_csv_sha256"))
        hold, digests[hold_path] = read_table(
            root, hold_path, ("arm", *CELL, column, "record", "alpha", "n_alarm_base", "n_base"))
        if set(table["hold_csv_sha256"]) != {digests[hold_path]}:
            raise ValueError(f"{path} was not produced from this {hold_path}")
        losses, alarms = _arms(table, path, world), _arms(hold, hold_path, world)
        fixed = {"record": "CONTRAST", "metric": "LOSS", "alpha": ALPHA, **world}
        chosen = select(table, path, fixed, ("arm", "reference_arm", *CELL), grid)
        for index, row in zip(chosen.index, chosen.to_dict("records")):
            where, cell = f"{path} line {index + 2}", tuple(row[name] for name in CELL)
            sides = [(row[f"{prefix}arm"], *cell) for prefix in ("", "reference_")]
            loss, reference_loss = (losses[side]["mean_loss"] for side in sides)
            check_contrast(row, loss - reference_loss, where)
            for prefix, side in zip(("", "reference_"), sides):
                count, n_base = alarms[side]["n_alarm_base"], alarms[side]["n_base"]
                if n_base != N_HOLD or not np.isclose(
                        count / n_base, row[f"{prefix}hold_risk"], rtol=0.0, atol=TOLERANCE):
                    raise ValueError(f"{where}: {side} HOLD count {count} of {n_base} differs")
                if row[f"{prefix}{PASSES}"] != (2 if side[0].startswith("ODD_") else 1):
                    raise ValueError(f"{where}: unexpected encoder passes for {side[0]}")
            rows.append({
                "source_path": path, "source_sha256": digests[path], "source_line": index + 2,
                "hold_source_path": hold_path, "hold_source_sha256": digests[hold_path],
                "hold_source_line": alarms[sides[0]]["line"],
                "reference_hold_source_line": alarms[sides[1]]["line"], "world_id": number,
                "panel": PRIMARY if cell[1:] in PANELS else TABLE_ONLY,
                **{name: row[name] for name in PARITY_COPIED},
                "mean_loss": loss, "reference_mean_loss": reference_loss,
                "n_hold_alarm": int(alarms[sides[0]]["n_alarm_base"]),
                "reference_n_hold_alarm": int(alarms[sides[1]]["n_alarm_base"]),
                "n_hold": N_HOLD})
    return rows, digests


def _beside(ax, x, y, text, **style):
    """Text at an axes-fraction x and a data y, outside the right edge of the axes."""
    ax.text(x, y, text, transform=ax.get_yaxis_transform(), va="center", fontsize=7, **style)


def _header(ax, x, text, **style):
    ax.text(x, 1.01, text, transform=ax.transAxes, va="bottom", fontsize=7, **style)


def _color(view):
    return figures.COLORS.get(view, "0.35")


def _draw_contrast(ax, y, row, marker, gid):
    """One estimate with its saved interval, or an open diamond for a constant difference."""
    delta, color = row["delta"], _color(row["color_view"])
    if row["interval"] == CONSTANT:
        point, = ax.plot(delta, y, marker="D", markersize=7, fillstyle="none", linestyle="none",
                         color=color)
        text = f"{delta:+.2f} constant, no interval"
    else:
        point = ax.errorbar(
            delta, y, xerr=figures._bars(delta, row["lo95"], row["hi95"]), marker=marker,
            markersize=5, linestyle="none", capsize=2.5, color=color)[0]
        text = f"{delta:+.2f} [{row['lo95']:+.2f}, {row['hi95']:+.2f}]"
    point.set_gid(gid)
    _beside(ax, 1.02, y, text)


def _finish(ax, labels, group):
    """Row labels from top to bottom, a zero line and light separators between groups."""
    ax.axvline(0.0, color="0.5", linewidth=0.8, zorder=0)
    for edge in range(group, len(labels), group):
        ax.axhline(edge - 0.5, color="0.85", linewidth=0.6, zorder=0)
    ax.set_ylim(len(labels) - 0.5, -0.5)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels)
    ax.tick_params(labelsize=7)


def draw_interaction(table):
    """Nine interactions with the four attained HOLD risks beside each point."""
    fig = Figure(figsize=(13.0, 6.0))
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0.20, 0.27, 0.32, 0.56))
    places = (1.55, 1.73, 1.91, 2.09)
    for y, row in enumerate(table.to_dict("records")):
        row["color_view"] = row["reference_view"]
        _draw_contrast(ax, y, row, "o", f"{INTERACTION}:{y + 2}")
        for x, name in zip(places, RISKS):
            _beside(ax, x, y, f"{100.0 * row[name]:.2f}", ha="center")
    labels = [f"W{world}  JEPA8 vs {LABELS[view]}"
              for world, view in zip(table["world_id"], table["reference_view"])]
    _finish(ax, labels, len(REFERENCES))
    _header(ax, 1.02, "ticks [95% interval]")
    for x, text in zip(places, ("Page\nJEPA8", "Page\nreference", "Adjacent\nJEPA8",
                                "Adjacent\nreference")):
        _header(ax, x, text, ha="center")
    ax.text(np.mean(places), 1.12, "Attained HOLD risk, base-any (%)", ha="center", va="bottom",
            transform=ax.transAxes, fontsize=8)
    ax.set_title("Page-by-representation interaction in capped loss\n"
                 "PRIVATE_SCALE_X2, composite calibration, nominal 0.05", fontsize=8)
    ax.set_xlabel("Difference of differences (ticks), positive is worse for JEPA8 under Page\n"
                  "Pointwise 95% intervals conditional on a fitted world and CAL", fontsize=7)
    return fig


def draw_parity(table):
    """Two worlds by two primary conditions, each with all five pairs at both endpoints."""
    fig = Figure(figsize=(13.4, 9.4))
    FigureCanvasAgg(fig)
    axes = fig.subplots(len(PARITY_SOURCES), len(PANELS), sharex=True, squeeze=False)
    fig.subplots_adjust(left=0.165, right=0.83, top=0.92, bottom=0.20, wspace=0.76, hspace=0.24)
    titles = {PANELS[0]: "PRIVATE_SCALE_X2, composite cutoff",
              PANELS[1]: "CLEAN, known-regime cutoff (privileged)"}
    names = {BASE_ANY: "base-any", POSITIVE: "positive"}
    for (i, world), (j, panel) in product(enumerate(PARITY_SOURCES), enumerate(PANELS)):
        ax, labels = axes[i, j], []
        chosen = table[(table["world_id"] == world) & (table["policy"] == panel[0])
                       & (table["condition"] == panel[1])]
        for y, (index, row) in enumerate(zip(chosen.index, chosen.to_dict("records"))):
            row["color_view"] = row["view"]
            marker = "o" if row["endpoint"] == BASE_ANY else "s"
            _draw_contrast(ax, y, row, marker, f"{PARITY}:{index + 2}")
            _beside(ax, 1.57, y, f"{row['n_hold_alarm']} | {row['reference_n_hold_alarm']}",
                    ha="center")
            pair = f"{LABELS[row['view']]} odd - raw"
            if (row["arm"], row["reference_arm"]) == PAIRS[-1]:
                pair = "raw PCA4 - raw PCA8"
            labels.append(f"{pair}, {names[row['endpoint']]}")
        _finish(ax, labels if j == 0 else [""] * len(labels), 2)
        _header(ax, 1.02, "ticks [95% interval]")
        _header(ax, 1.57, f"HOLD / {N_HOLD:,}\narm | ref.", ha="center")
        ax.set_title(f"W{world}, {titles[panel]}", fontsize=8)
        ax.set_xlabel("Change in capped loss (ticks), negative favors the first arm", fontsize=7)
    return fig


FIGURES = {INTERACTION: (load_interaction, INTERACTION_COLUMNS, draw_interaction),
           PARITY: (load_parity, PARITY_COLUMNS, draw_parity)}


def publish(root, output):
    """Verify the inputs and publish both figures and their CSVs in one new directory."""
    with l05._publish(output) as (staged, metadata):
        counts, sources = {}, {}
        for name, (load, columns, draw) in FIGURES.items():
            rows, digests = load(root)
            sources.update(digests)
            save_fair_csv(pd.DataFrame(rows, columns=list(columns)), staged / f"{name}.csv")
            table = pd.read_csv(staged / f"{name}.csv", float_precision="round_trip")
            counts[name], fig = len(table), draw(table)
            fig.text(0.03, 0.012, textwrap.fill(CAPTIONS[name], 190), fontsize=7, va="bottom")
            fig.savefig(staged / f"{name}.png", dpi=150,
                        metadata={"Title": name, "Description": CAPTIONS[name]})
            fig.savefig(staged / f"{name}.pdf", metadata={
                "Title": name, "Subject": CAPTIONS[name], "CreationDate": None})
        metadata.update(rows=counts, sources=sources)
    return metadata


def main(argv=None):
    """Publish the figures and return the process exit status."""
    parser = argparse.ArgumentParser(description="B19 Article C evidence figures")
    parser.add_argument("--output-dir", type=Path, required=True, help="new directory")
    parser.add_argument("--root", type=Path, default=ROOT, help="directory that holds results/")
    args = parser.parse_args(argv)
    metadata = publish(args.root, args.output_dir)
    for name, digest in metadata["files"].items():
        print(f"{args.output_dir / name} sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

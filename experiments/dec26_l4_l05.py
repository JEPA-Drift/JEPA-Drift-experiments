"""L05 synthesis of the primary L03 core: unit evidence, equal-world summary and risk curves.

CLI: python -m experiments.dec26_l4_l05 synthesize --l03 CSV [CSV ...] --output-dir DIR
     python -m experiments.dec26_l4_l05 plot --points CSV --scenario KEY [KEY ...]
     --output-dir DIR
The parent of DIR must exist and DIR must be new. Any error publishes nothing.

Input: unchanged L03 tables, one per (world_id, init_id, cell), in any order and under any name.
Columns, row keys, labels, sizes and the recipe digest must be those of L03 on an L01 unit. Smoke
and L04 factorial tables and repeated runs are refused, as are runs of one world and cell that
observed different rows. The setup digest of L03 is carried but cannot be recomputed here.

Files: points.csv has one row per run, arm, bank, CAL level, target and stratum, with attained
HOLD risk beside the ALT first-hit outcomes. contrasts.csv has every L03 contrast row with its
base-paired delta, counts and interval. Its HOLD rows have no target and no scenario. Both name
the source file, digest and line. synthesis.csv has one row per declared comparison, including
those without any estimate, and metadata.json lists sources, fit statuses and missing runs.

Synthesis: usable initializations are averaged within a world, then worlds are weighted equally.
An ARM initialization is usable if its HOLD risk and all ALT outcomes are measured, a CONTRAST
one if the HOLD and all ALT deltas are. One failed value leaves out that whole initialization,
so all values of a row rest on the same units. units_unavailable names the others with a reason.
ARM rows of two arms can rest on different units, so compare arms on CONTRAST rows only. Arms
with uses_init False repeat one fit across init_ids. The world minimum and maximum are observed
values, not an interval. The two cells of a world share source draws and are one replicate.

Labels: core_coverage describes the supplied runs and evidence the units behind one row. One
world is PILOT_DESCRIPTIVE, and anything else short of all declared units is PARTIAL_CORE.
Unit intervals condition on one world and fit. Equal nominal alphas are not equal attained risks.

Plot: scenarios are chosen by key only. Every measured CAL level of every arm and run is one
point. Points are neither joined nor averaged, and failed ones are named in their panel.
"""
import argparse
import io
import json
import os
import tempfile
import textwrap
from contextlib import contextmanager
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from experiments import dec26_l4_l03 as l03
from experiments import masked_night_figures as figures
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL, Unit
from experiments.masked_night_data import ALT, CAL, HOLD
from experiments.masked_night_monitor import BANKS
from jepadrift.pipelines import save_fair_csv

ARM, CONTRAST = r0.ARM, r0.CONTRAST
FULL_CORE, PARTIAL_CORE = "FULL_CORE", "PARTIAL_CORE"
PILOT_DESCRIPTIVE, UNAVAILABLE = "PILOT_DESCRIPTIVE", "UNAVAILABLE"
NOT_SUPPLIED, CURVES = "NOT_SUPPLIED", "curves"
POINTS, CONTRASTS, SYNTHESIS = "points.csv", "contrasts.csv", "synthesis.csv"

RUN_KEY = ("world_id", "init_id", "cell")
UNITS = tuple((unit.world_id, unit.init_id) for unit in PROTOCOL.units)
CORE = tuple((*unit, cell) for unit, cell in product(UNITS, PROTOCOL.cells))
SIDES = {arm.name: {
    "readout": l03.READOUT.name if arm.readouts else l03.DIRECT, "arm": arm.name,
    "dim": arm.dim, "dim_matched": arm.dim == l03.READOUT.dim, "uses_init": arm.uses_init}
    for arm in PROTOCOL.arms}
LABELS = {"source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME, "scope": l03.PROSPECTIVE}
DRAWS = ("pretrain_sha256", "pre_dev_sha256", "norm_sha256")
SHARED = tuple(dict.fromkeys((
    *LABELS, *l03.IDENTITY, "init_id", "setup_sha256", "recipe_sha256", *DRAWS)))
LOCATED = ("bank", "alpha", "role", "target_kind", "kl_alt_null", "stratum")
KEYS = {
    l03.FIT: ("readout", "arm"), ARM: ("readout", "arm", *LOCATED),
    CONTRAST: ("readout", "arm", "reference_readout", "reference_arm", *LOCATED, "metric")}
SCENARIO_FIELDS = ("cell", "target_kind", "kl_alt_null", "bank", "stratum")
ARM_VALUES = ("hold_risk", "useful_recall", "prealarm_rate", "mean_loss")
PAIR_VALUES = (
    "hold_risk", "reference_hold_risk", "alarm_delta", "useful_delta", "prealarm_delta",
    "loss_delta")

HOLD_FIELDS = tuple(f"hold_{name}" for name in (
    "n_alarm", "n_base", "n_invalid", "risk", "lo95", "hi95"))
EVIDENCE = (
    "core_coverage", "scenario", "source_file", "source_sha256", "source_line", *SHARED, "record",
    *LOCATED, "rows_sha256", "status", "usable", "reason", "n_base", *HOLD_FIELDS)
POINT_COLUMNS = (
    *EVIDENCE, "readout", "arm", "dim", "dim_matched", "uses_init", "state_sha256", "boundary",
    "n_invalid", "n_alarm", "n_prealarm", "n_useful", "n_late", "n_no_alarm", "useful_recall",
    "useful_lo95", "useful_hi95", "prealarm_rate", "mean_loss")
CONTRAST_COLUMNS = (
    *EVIDENCE, "readout", "arm", "reference_readout", "reference_arm", "metric",
    *(f"reference_{name}" for name in HOLD_FIELDS), "n_pairs", "delta", "se", "lo95", "hi95",
    "interval", "discordant_up", "discordant_down")
SYNTHESIS_COLUMNS = (
    "record", "core_coverage", "evidence", "scenario", *SCENARIO_FIELDS, "alpha", "readout", "arm",
    "dim", "dim_matched", "uses_init", "reference_readout", "reference_arm", "n_worlds",
    "n_init_pairs", "units_used", "units_unavailable",
    *(f"{name}{suffix}" for name in dict.fromkeys((*ARM_VALUES, *PAIR_VALUES))
      for suffix in ("", "_world_min", "_world_max")))
FILLS = dict(zip(PROTOCOL.init_ids, ("full", "none")))
CAPTION = (
    "Each point is one run, arm and nominal CAL level at its attained HOLD risk. Points are "
    "neither joined nor averaged, and equal nominal levels are not equal attained risks. Bars are "
    "pointwise exact 95% binomial intervals over the base paths of one run. Dotted lines mark "
    "nominal CAL levels. xN marks N coincident points. Black outline: unmatched dimension. "
    "The two cells of a world share source draws and are one replicate.")


def scenario_key(cell, kind, kl, bank, stratum):
    """Explicit scenario key; the two cells of a world never share one."""
    return f"{cell}/{kind}/{float(kl)!r}/{bank}/{stratum}"


SCENARIOS = {scenario_key(*values): dict(zip(SCENARIO_FIELDS, values)) for values in (
    (cell, *target, bank, stratum) for cell, target, bank, stratum
    in product(PROTOCOL.cells, PROTOCOL.targets, BANKS, PROTOCOL.strata))}


def _expected_keys():
    """Every row key of one L03 table, by record."""
    heldout = [(HOLD, None, None), *((ALT, *target) for target in PROTOCOL.targets)]
    arms = [(side["readout"], name) for name, side in SIDES.items()]
    return {
        l03.FIT: arms,
        ARM: [(*arm, bank, alpha, *cohort, stratum) for arm, bank, alpha, cohort, stratum
              in product(arms, BANKS, PROTOCOL.alphas, [(CAL, None, None), *heldout],
                         PROTOCOL.strata)],
        CONTRAST: [(*left, *right, bank, alpha, *cohort, stratum, metric)
                   for (left, right), bank, alpha, cohort, stratum
                   in product(l03.PAIRS, BANKS, PROTOCOL.alphas, heldout, PROTOCOL.strata)
                   for metric in r0.METRICS[cohort[0]]]}


SCHEMA = figures.Contract(l03.COLUMNS, KEYS, _expected_keys(), sizes={}, setup_sha256="")


def _expect(path, identity, expected):
    for name, value in expected.items():
        if identity[name] != value:
            raise ValueError(f"{path} {name} is {identity[name]!r}, expected {value!r}")


def load_run(path):
    """Read and verify one primary L03 table; any departure from its contract raises."""
    path = Path(path)
    data = path.read_bytes()
    try:
        table = pd.read_csv(io.BytesIO(data), float_precision="round_trip", low_memory=False)
    except pd.errors.EmptyDataError:
        raise ValueError(f"{path} is empty") from None
    if tuple(table.columns) != l03.COLUMNS:
        changed = sorted(set(l03.COLUMNS) ^ set(table.columns)) or "their order"
        raise ValueError(f"{path} does not have the primary L03 columns, check {changed}")
    varying = [name for name in SHARED if table[name].nunique(dropna=False) != 1]
    if varying or table[list(SHARED)].iloc[0].isna().any():
        raise ValueError(f"{path} identity is missing or not constant, check {varying}")
    identity = {name: figures._plain(table[name].iloc[0]) for name in SHARED}
    _expect(path, identity, LABELS)
    unit = Unit(identity["world_id"], identity["init_id"])
    screen = l03.screen_for(unit)
    recipe = json.dumps(e0.recipe_payload(screen.profile), sort_keys=True)
    sizes = {name: getattr(screen, name) for name in ("n_norm", "n_cal", "n_hold", "n_alt")}
    _expect(path, identity, {"profile": screen.profile.name, "seed": PROTOCOL.seed, **sizes,
                             "recipe_sha256": e0._sha256(recipe.encode())})
    if identity["cell"] not in PROTOCOL.cells:
        raise ValueError(f"{path} has unknown cell {identity['cell']!r}")
    figures._check_keys(path, table, SCHEMA)
    fits = table[table["record"] == l03.FIT]
    if dict(zip(fits["arm"], fits["dim"])) != {arm: side["dim"] for arm, side in SIDES.items()}:
        raise ValueError(f"{path} arm dimensions are not those of L01")
    return figures.Source("L03", path, e0._sha256(data), table, identity, SCHEMA)


def load_runs(paths):
    """Verified sources in L01 order, one per run key and one set of draws per world and cell."""
    sources, drawn = {}, {}
    for path in paths:
        source = load_run(path)
        key = tuple(source.identity[name] for name in RUN_KEY)
        if key in sources:
            raise ValueError(f"{path} repeats the run {key} of {sources[key].path}")
        sources[key] = source
        draws = (*(source.identity[name] for name in DRAWS),
                 frozenset(source.table["rows_sha256"].dropna()))
        if drawn.setdefault((key[0], key[2]), draws) != draws:
            raise ValueError(f"{path} observed other rows than another run of its world and cell")
    return [sources[key] for key in CORE if key in sources]


def _coverage(found, declared):
    """Label of the declared keys that were found; the first entry of a key is its world."""
    if not found:
        return UNAVAILABLE
    if set(found) == set(declared):
        return FULL_CORE
    return PILOT_DESCRIPTIVE if len({key[0] for key in found}) == 1 else PARTIAL_CORE


def _evidence(source, index, row, measured):
    """One producer row with its lineage, scenario and checked measurements."""
    usable, reason = measured.pop("plotted"), measured.pop("reason")
    scenario = scenario_key(*row[list(SCENARIO_FIELDS)]) if row["role"] == ALT else None
    return {**row.to_dict(), **measured, "source_file": source.path.name,
            "source_sha256": source.sha256, "source_line": index + 2, "scenario": scenario,
            "usable": usable, "reason": reason}


def unit_rows(source):
    """(points, contrasts) of one run, including every row without a measurement."""
    table, points, contrasts = source.table, [], []
    for index, row in table[table["role"].isin((HOLD, ALT))].iterrows():
        where = f"{source.path} line {index + 2}"
        if row["record"] == CONTRAST:
            measured = figures._paired(
                row, row["se"], row["lo95"], row["hi95"], row["interval"], where)
            contrasts.append(_evidence(source, index, row, measured))
        elif row["role"] == ALT:
            measured = figures._operating_point(row, row["n_useful"], row["useful_recall"],
                                                row["mean_loss"], figures.TABLED_COUNT, where)
            if "useful_recall" in measured:
                figures._rate(row["n_prealarm"], row["n_base"], row["prealarm_rate"], where)
            points.append({**_evidence(source, index, row, measured), **SIDES[row["arm"]]})
    return points, contrasts


def _pair_estimates(contrasts):
    """One estimate per run, contrast, CAL level and scenario: its ALARM and three ALT deltas."""
    shared = (*RUN_KEY, "bank", "alpha", "stratum", "reference_arm")
    alarms, pairs = {}, {}
    for row in contrasts:
        key = tuple(row[name] for name in shared)
        if row["role"] == HOLD:
            alarms[key] = row
        else:
            pairs.setdefault((key, row["scenario"]), []).append(row)
    for (key, _), rows in pairs.items():
        rows = [alarms[key], *rows]
        reasons = dict.fromkeys(row["reason"] for row in rows if not row["usable"])
        yield {**rows[-1], "usable": not reasons, "reason": "+".join(reasons) or None,
               **{f"{row['metric'].lower()}_delta": row["delta"] for row in rows}}


def _summarize(rows, names):
    """Equal-world mean and world range of the usable units in {(world_id, init_id): estimate}."""
    worlds, used, unavailable = {}, {}, []
    for unit in UNITS:
        row, label = rows.get(unit), "{}:{}".format(*unit)
        if row is not None and row["usable"]:
            used[unit] = label
            worlds.setdefault(unit[0], []).append([row[name] for name in names])
        else:
            unavailable.append(f"{label}={row['reason'] if row else NOT_SUPPLIED}")
    fields = {"evidence": _coverage(used, UNITS), "n_worlds": len(worlds),
              "n_init_pairs": len(used), "units_used": " ".join(used.values()),
              "units_unavailable": " ".join(unavailable)}
    if worlds:
        means = np.array([np.mean(values, axis=0) for values in worlds.values()], dtype=float)
        for suffix, values in (("", means.mean(axis=0)), ("_world_min", means.min(axis=0)),
                               ("_world_max", means.max(axis=0))):
            fields.update((f"{name}{suffix}", value) for name, value in zip(names, values))
    return fields


def synthesis_rows(points, contrasts, core):
    """One row per declared arm or contrast, CAL level and scenario, measured or not."""
    arms = [(arm, None) for arm in SIDES]
    pairs = [(pair.minuend, pair.subtrahend) for pair in PROTOCOL.contrasts]
    for record, estimates, methods, names in (
            (ARM, points, arms, ARM_VALUES),
            (CONTRAST, _pair_estimates(contrasts), pairs, PAIR_VALUES)):
        groups = {}
        for row in estimates:
            reference = row["reference_arm"] if record == CONTRAST else None
            key = row["scenario"], row["alpha"], row["arm"], reference
            groups.setdefault(key, {})[row["world_id"], row["init_id"]] = row
        for scenario, alpha, (arm, reference) in product(SCENARIOS, PROTOCOL.alphas, methods):
            yield {"record": record, "core_coverage": core, "scenario": scenario,
                   **SCENARIOS[scenario], "alpha": alpha, **SIDES[arm], "reference_arm": reference,
                   "reference_readout": reference and SIDES[reference]["readout"],
                   **_summarize(groups.get((scenario, alpha, arm, reference), {}), names)}


@contextmanager
def _publish(output):
    """Yield a staging directory and its metadata, renamed to output when the block succeeds."""
    output, metadata = Path(output), {}
    e0._check_new(output)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".l05-") as staging:
        staged = Path(staging) / output.name
        staged.mkdir()
        yield staged, metadata
        metadata["files"] = {path.name: e0._sha256(path.read_bytes())
                             for path in sorted(staged.iterdir())}
        text = json.dumps(metadata, indent=2, sort_keys=True)
        (staged / figures.METADATA).write_text(text + "\n")
        os.rename(staged, output)


def publish_synthesis(paths, output):
    """Verify the runs and publish the three tables in one new directory; returns the metadata."""
    with _publish(output) as (staged, metadata):
        sources = load_runs(paths)
        found = [tuple(source.identity[name] for name in RUN_KEY) for source in sources]
        core = _coverage(found, CORE)
        points, contrasts = [], []
        for source in sources:
            for rows, new in zip((points, contrasts), unit_rows(source)):
                rows.extend({**row, "core_coverage": core} for row in new)
        tables = {POINTS: (points, POINT_COLUMNS), CONTRASTS: (contrasts, CONTRAST_COLUMNS),
                  SYNTHESIS: (synthesis_rows(points, contrasts, core), SYNTHESIS_COLUMNS)}
        for name, (rows, columns) in tables.items():
            save_fair_csv(pd.DataFrame(list(rows), columns=list(columns)), staged / name)
        fits = [source.table[source.table["record"] == l03.FIT] for source in sources]
        metadata.update(
            core_coverage=core, missing_runs=[list(key) for key in CORE if key not in found],
            weighting="usable initializations averaged within a world, then worlds weighted equally",
            sources=[{"file": source.path.name, "sha256": source.sha256, "identity": source.identity,
                      "fit_status": dict(zip(fit["arm"], fit["status"]))}
                     for source, fit in zip(sources, fits)])
    return metadata


def read_points(path):
    """(points, sha256) of one emitted points.csv."""
    data = Path(path).read_bytes()
    points = pd.read_csv(io.BytesIO(data), float_precision="round_trip", low_memory=False)
    if tuple(points.columns) != POINT_COLUMNS:
        raise ValueError(f"{path} does not have the columns of an L05 {POINTS}")
    return points.astype({"usable": bool, "dim_matched": bool}), e0._sha256(data)


def _outline(arm):
    """Marker outline: the arm color, or black for an arm whose dimension is not matched."""
    return figures.COLORS[arm] if SIDES[arm]["dim_matched"] else "black"


def _legends(fig, height):
    """Color, marker and fill keys; an unmatched arm is labeled with its dimension."""
    def key(label, color="0.3", marker="o", **style):
        return Line2D([], [], color=color, marker=marker, linestyle="none", label=label, **style)

    arms = [key(arm if side["dim_matched"] else f"{arm} ({side['dim']} columns, unmatched)",
                figures.COLORS[arm], markeredgecolor=_outline(arm)) for arm, side in SIDES.items()]
    groups = (
        (0.04, 2, "Color: arm", arms),
        (0.60, 1, "Marker: nominal CAL level", [
            key(f"{alpha:g}", marker=marker) for alpha, marker in figures.MARKERS.items()]),
        (0.80, 1, "Fill: init_id", [
            key(str(init), fillstyle=fill) for init, fill in FILLS.items()]))
    for x, columns, title, handles in groups:
        fig.legend(handles=handles, title=title, ncol=columns, loc="upper left",
                   bbox_to_anchor=(x, 1.65 / height), fontsize=7, title_fontsize=7, frameon=False)


def draw_curves(points, scenarios):
    """Agg figure with one row per scenario key and one column per world in the points."""
    part = points[points["scenario"].isin(scenarios)]
    part = part.assign(
        plotted=part["usable"], point_id=part.index, marker_representation=part["arm"],
        marker_semantics=None, method=part["arm"] + " init " + part["init_id"].astype(str))
    worlds = sorted(part["world_id"].unique())
    width, height = max(9.0, 3.7 * len(worlds)), 2.5 * len(scenarios) + 3.0
    fig = Figure(figsize=(width, height))
    FigureCanvasAgg(fig)
    axes = fig.subplots(len(scenarios), len(worlds), squeeze=False, sharey="row")
    for (i, scenario), (j, world) in product(enumerate(scenarios), enumerate(worlds)):
        ax = axes[i, j]
        panel = part[(part["scenario"] == scenario) & (part["world_id"] == world)]
        label = figures._draw_panel(ax, panel, figures.RECALL)
        for line in filter(lambda line: line.get_gid(), ax.lines):
            row = panel.loc[int(line.get_gid().split(":")[0])]
            line.set_fillstyle(FILLS[row["init_id"]])
            line.set_markeredgecolor(_outline(row["arm"]))
        absent = [str(init) for init in FILLS if init not in set(panel["init_id"])]
        if absent:
            ax.text(0.01, 0.98, f"init {', '.join(absent)}: {NOT_SUPPLIED}", va="top",
                    transform=ax.transAxes, fontsize=5)
        ax.set_title(f"world {world}\n{scenario}", fontsize=6)
        if j == 0:
            ax.set_ylabel(label, fontsize=7)
    fig.subplots_adjust(left=0.07, right=0.99, top=1.0 - 0.75 / height, bottom=2.2 / height,
                        hspace=0.6, wspace=0.08)
    fig.suptitle(f"L03 attained risk and ALT recall, {part['core_coverage'].iloc[0]}",
                 fontsize=10, y=1.0 - 0.1 / height)
    _legends(fig, height)
    fig.text(0.04, 0.08 / height, textwrap.fill(CAPTION, int(15 * width)), fontsize=7,
             va="bottom")
    return fig


def plot_curves(points_csv, scenarios, output):
    """Draw the named scenarios of one points.csv as PNG and PDF in one new directory."""
    points, digest = read_points(points_csv)
    unknown = sorted(set(scenarios) - set(points["scenario"]))
    if unknown:
        raise ValueError(f"{points_csv} has no points for {unknown}")
    if len(set(scenarios)) != len(scenarios):
        raise ValueError("a scenario key is repeated")
    with _publish(output) as (staged, metadata):
        fig = draw_curves(points, scenarios)
        fig.savefig(staged / f"{CURVES}.png", dpi=150,
                    metadata={"Title": CURVES, "Description": CAPTION})
        fig.savefig(staged / f"{CURVES}.pdf",
                    metadata={"Title": CURVES, "Subject": CAPTION, "CreationDate": None})
        metadata.update(points_sha256=digest, scenarios=list(scenarios))
    return metadata


def main(argv=None):
    """Publish the synthesis or selected curves and return the process exit status."""
    parser = argparse.ArgumentParser(description="L05 synthesis of the primary L03 core")
    commands = parser.add_subparsers(dest="command", required=True)
    tables = commands.add_parser("synthesize", help="verify L03 tables and summarize them")
    tables.add_argument("--l03", nargs="+", type=Path, required=True, metavar="CSV",
                        help="primary L03 tables, one per world, init and cell")
    plot = commands.add_parser("plot", help="draw scenarios named by key")
    plot.add_argument("--points", type=Path, required=True, help=f"emitted {POINTS}")
    plot.add_argument("--scenario", nargs="+", required=True, metavar="KEY",
                      help=f"values of the scenario column of {POINTS}")
    for command in (tables, plot):
        command.add_argument("--output-dir", type=Path, required=True, help="new directory")
    args = parser.parse_args(argv)
    if args.command == "synthesize":
        metadata = publish_synthesis(args.l03, args.output_dir)
        print(f"core_coverage={metadata['core_coverage']} missing={metadata['missing_runs']}")
    else:
        metadata = plot_curves(args.points, args.scenario, args.output_dir)
    for name, digest in metadata["files"].items():
        print(f"{args.output_dir / name} sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

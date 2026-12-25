"""IA-day W0 figures of the P2 and B1 runs, drawn from their stored aggregate tables only.

Reading limits:
- Nothing is simulated, refitted or pooled; a marker is one stored row, or a difference of two stored HOLD risks.
- Each loss is joined to the HOLD risk of its own null stratum, arm and frozen cutoff; any disagreement raises.
- Arms at one nominal alpha differ in attained risk, so these risks and their differences are always shown.
"""
import argparse
import math
from itertools import product
from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from experiments.pca_info_direction_figures import finish

P2, B1, ALPHAS = "p2_gaussian_k97", "b1_readout_factorial_k20", (0.01, 0.025, 0.05)
SCENARIOS = {"CLEAN_CONTROL": "CLEAN", "RAW_FIXED": "QUARTER_X2", "GAUSSIAN_EQUAL_J": "QUARTER_X2"}
VIEWS = ("CLEAN_CONTROL", "RAW_FIXED")
EDGES = {
    "NORMALIZER_AT_G0": ("DYNAMIC_G0", "STATIC_G0"), "NORMALIZER_AT_G1": ("DYNAMIC_G1", "STATIC_G1"),
    "GEOMETRY_AT_STATIC": ("STATIC_G1", "STATIC_G0"), "GEOMETRY_AT_DYNAMIC": ("DYNAMIC_G1", "DYNAMIC_G0")}
COMPARISON = "COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK"
TARGETS = {"LOC": "LOCATION_CHANGE", "SHAPE": "COVARIANCE_CHANGE"}
REPRESENTATIONS = {"IDENTITY": "o", "PCA": "s", "RANDOM": "^"}
READOUTS = {"MEAN": "#0072B2", "ENERGY": "#D55E00", "DIRECTIONAL": "#000000"}
FACTORIAL = {"STATIC_G0": ("#0072B2", "o", True), "STATIC_G1": ("#56B4E9", "s", True),
             "DYNAMIC_G0": ("#D55E00", "D", True), "DYNAMIC_G1": ("#E69F00", "P", True)}
CONTROLS = (("#000000", "^", False), ("#009E73", "v", False), ("#CC79A7", "<", False), ("#7F3C8D", ">", False))
EFFECTS = {"NORMALIZER": ("#D55E00", "D", True), "GEOMETRY": ("#0072B2", "s", True)}
COUNTS = ("count_early", "count_useful", "count_late", "count_absent")
CUT, ARM = ("nominal_alpha", "cutoff", "attainable"), ("geometry", "normalizer", "role")
PROVENANCE = ("input_width", "retained_dimension", "fit_variance_share", "projection_seed", "upstream", "contract",
              "timing")
RISK = ("risk", "wilson_lower", "wilson_upper")
LOSS = ("capped_loss_estimate", "capped_loss_lower", "capped_loss_upper")
NULL_COLUMNS = (*CUT, "n_hold", "events", *RISK, *COUNTS)
ALT_COLUMNS = (*CUT, "declared_j", "hold_risk", "n_base", "n_paths", *COUNTS, *LOSS)
LOSS_CAP, TOLERANCE = 125, 1e-9
LOSS_LABEL, RISK_LABEL = "Base-averaged capped loss (days)", "Attained HOLD risk (probability per epoch)"


def require(condition, message):
    """Raise ValueError unless the stored tables satisfy a condition."""
    if not condition:
        raise ValueError(message)


def ordered(value, lower, upper):
    """Whether a finite estimate lies inside its finite interval, up to rounding."""
    return all(map(math.isfinite, (value, lower, upper))) and lower - TOLERANCE <= value <= upper + TOLERANCE


def load(path, columns, keys, alpha):
    """{key: record} at one nominal alpha; keys must be defined and unique over the whole table."""
    table = pd.read_csv(path, float_precision="round_trip")
    missing = [name for name in (*keys, *columns) if name not in table.columns]
    require(not missing, f"{path}: missing columns {missing}")
    identity = table[["nominal_alpha", *keys]]
    require(not identity.isna().to_numpy().any(), f"{path}: undefined keys")
    require(not identity.duplicated().any(), f"{path}: duplicate keys")
    require(identity["nominal_alpha"].isin(ALPHAS).all(), f"{path}: unsupported nominal alpha")
    require(table["attainable"].dtype == bool, f"{path}: attainable must be True or False")
    table = table[table["nominal_alpha"] == alpha]
    require(len(table) > 0, f"{path}: no rows at nominal alpha {alpha:g}")
    return {tuple(record[name] for name in keys): record for record in table.to_dict("records")}


def check_hold(rows, path):
    """Counts, attained risk, Wilson interval and cutoff status of every HOLD row must agree."""
    for key, row in rows.items():
        n = row["n_hold"]
        valid = (n > 0 and sum(row[name] for name in COUNTS) == n and n - row["count_absent"] == row["events"]
                 and row["risk"] == row["events"] / n and ordered(*(row[name] for name in RISK))
                 and row["attainable"] == math.isfinite(row["cutoff"]))
        require(valid, f"{path}: counts, risk, interval or cutoff disagree at {key}")


def check_alt(rows, path):
    """Both signs of every base must be counted and the capped loss must lie in its range and interval."""
    for key, row in rows.items():
        valid = (row["n_paths"] == 2 * row["n_base"] > 0 and sum(row[name] for name in COUNTS) == row["n_paths"]
                 and 0 < row[LOSS[0]] <= LOSS_CAP and ordered(*(row[name] for name in LOSS)))
        require(valid, f"{path}: counts or capped loss are invalid at {key}")


def single(rows, name, path):
    """The one value of a column that every row must share."""
    values = {row[name] for row in rows.values()}
    require(len(values) == 1, f"{path}: {name} must be the same in every row, got {sorted(values)}")
    return values.pop()


def join(hold, alt, keys, shared, path):
    """({key: joined record}, {key: reason it is not drawn}) for keys = {key: (HOLD key, ALT key)}.

    shared maps HOLD columns to the ALT columns that must hold the same value; undefined values match each other.
    """
    cells, gaps = {}, {}
    for key, (null_key, alt_key) in keys.items():
        null, row = hold.get(null_key), alt.get(alt_key)
        if null is None or row is None:
            absent = [name for name, side in (("HOLD", null), ("ALT", row)) if side is None]
            gaps[key] = f"{' and '.join(absent)} row missing"
            continue
        wrong = [name for name, other in shared.items()
                 if null[name] != row[other] and not (pd.isna(null[name]) and pd.isna(row[other]))]
        require(not wrong, f"{path}: HOLD and ALT disagree on {wrong} at {key}")
        if null["attainable"]:
            cells[key] = {**null, **row}
        else:
            gaps[key] = "cutoff unattainable"
    return cells, gaps


def common(hold, alt, path):
    """Denominators and declared J, which must be common to every row of a run."""
    return dict(n_hold=single(hold, "n_hold", path), n_base=single(alt, "n_base", path),
                j=single(alt, "declared_j", path))


def p2_cells(root, alpha):
    """(cells, gaps, arm styles, sizes) of P2, keyed by (scenario, arm) for the two drawn scenarios."""
    folder = root / P2
    hold = load(folder / "HOLD.csv", (*ARM, *NULL_COLUMNS, "max_stratum_risk"), ("arm", "stratum"), alpha)
    alt = load(folder / "OUTCOMES.csv", (*ARM, *ALT_COLUMNS, "null_stratum", "max_stratum_hold_risk"),
               ("arm", "scenario"), alpha)
    check_hold(hold, folder / "HOLD.csv")
    check_alt(alt, folder / "OUTCOMES.csv")
    require(all(stratum in SCENARIOS.values() for _, stratum in hold), f"{folder}: unknown HOLD stratum")
    require(all(SCENARIOS.get(scenario) == row["null_stratum"] for (_, scenario), row in alt.items()),
            f"{folder}: a scenario is not matched to its null stratum")
    names = {arm for arm, _ in (*hold, *alt)}
    for arm in names:
        role = "FACTORIAL" if arm in FACTORIAL else "POST_PROJECTION_CONTROL"
        rows = [row for (name, _), row in (*hold.items(), *alt.items()) if name == arm]
        require(all(row["role"] == role for row in rows), f"{folder}: {arm} must have role {role}")
        require(len({row["cutoff"] for row in rows}) == 1, f"{folder}: {arm} must have one frozen cutoff")
    controls = sorted(names - set(FACTORIAL))
    require(len(controls) <= len(CONTROLS), f"{folder}: no style left for controls {controls}")
    styles = {**FACTORIAL, **dict(zip(controls, CONTROLS))}
    shared = {name: name for name in (*ARM, *CUT)}
    shared.update(risk="hold_risk", max_stratum_risk="max_stratum_hold_risk")
    keys = {(scenario, arm): ((arm, SCENARIOS[scenario]), (arm, scenario))
            for scenario, arm in product(VIEWS, styles)}
    return *join(hold, alt, keys, shared, folder), styles, common(hold, alt, folder)


def p2_effects(root, alpha, cells, gaps):
    """(effects, gaps) of the four factorial edges keyed by (scenario, edge), checked against both joined arms."""
    path = root / P2 / "PAIRED.csv"
    columns = ("arm", "reference", "null_stratum", "attainable", "n_base", "estimate", "lower", "upper",
               "arm_hold_risk", "reference_hold_risk", "comparison")
    rows = load(path, columns, ("scenario", "edge", "outcome"), alpha)
    for (scenario, edge, _), row in rows.items():
        stored = row["arm"], row["reference"], row["null_stratum"], row["comparison"]
        known = scenario in SCENARIOS and edge in EDGES
        require(known and stored == (*EDGES[edge], SCENARIOS[scenario], COMPARISON), f"{path}: wrong labels {stored}")
    effects, missing = {}, {}
    for scenario, (edge, pair) in product(VIEWS, EDGES.items()):
        row = rows.get((scenario, edge, "CAPPED_LOSS"))
        absent = ["PAIRED row missing"] if row is None else []
        absent += [f"{arm}: {gaps[scenario, arm]}" for arm in pair if (scenario, arm) in gaps]
        if absent:
            missing[scenario, edge] = "\n".join(absent)
            continue
        arm, reference = (cells[scenario, name] for name in pair)
        moved, fixed = ("normalizer", "geometry") if edge.startswith("NORMALIZER") else ("geometry", "normalizer")
        valid = (arm[moved] != reference[moved] and arm[fixed] == reference[fixed] and row["attainable"]
                 and (row["arm_hold_risk"], row["reference_hold_risk"]) == (arm["risk"], reference["risk"])
                 and row["n_base"] == arm["n_base"] and ordered(row["estimate"], row["lower"], row["upper"])
                 and abs(row["estimate"] - (arm[LOSS[0]] - reference[LOSS[0]])) <= TOLERANCE)
        require(valid, f"{path}: {scenario} {edge} disagrees with HOLD or OUTCOMES")
        effects[scenario, edge] = dict(row, risk_difference=arm["risk"] - reference["risk"])
    return effects, missing


def b1_cells(root, alpha):
    """(cells, gaps, retained dimensions, sizes) of B1, keyed by (LOC, SHAPE or HOLD, representation, readout)."""
    folder, keys = root / B1, ("representation", "readout")
    columns, grid = (*PROVENANCE, "cohort_digest"), list(product(REPRESENTATIONS, READOUTS))
    hold, alt = load(folder / "HOLD.csv", (*columns, *NULL_COLUMNS), keys, alpha), {}
    check_hold(hold, folder / "HOLD.csv")
    digests = {single(hold, "cohort_digest", folder / "HOLD.csv")}
    for target, endpoint in TARGETS.items():
        path = folder / f"{target}.csv"
        rows = load(path, (*columns, *ALT_COLUMNS, "target", "endpoint"), keys, alpha)
        check_alt(rows, path)
        require(all((row["target"], row["endpoint"]) == (target, endpoint) for row in rows.values()),
                f"{path}: wrong target or endpoint label")
        digests.add(single(rows, "cohort_digest", path))
        alt.update({(target, *cell): row for cell, row in rows.items()})
    require(len(digests) == 1 + len(TARGETS), f"{folder}: HOLD, LOC and SHAPE must be three different cohorts")
    dimensions = {}
    for row in (*hold.values(), *alt.values()):
        name, size = row["representation"], row["retained_dimension"]
        require((name, row["readout"]) in grid and row["input_width"] == 20, f"{folder}: unknown cell or input width")
        require(dimensions.setdefault(name, size) == size, f"{folder}: {name} must have one retained dimension")
    pairs = {(target, *cell): (cell, (target, *cell)) for target, cell in product(TARGETS, grid)}
    shared = {name: name for name in (*PROVENANCE, *CUT)}
    cells, gaps = join(hold, alt, pairs, {**shared, "risk": "hold_risk"}, folder)
    for cell in grid:
        if cell in hold and hold[cell]["attainable"]:
            cells[("HOLD", *cell)] = hold[cell]
        else:
            gaps[("HOLD", *cell)] = "cutoff unattainable" if cell in hold else "HOLD row missing"
    return cells, gaps, dimensions, common(hold, alt, folder)


def mark(axis, x, y, style, across=None, up=None):
    """One marker with its stored horizontal and vertical intervals."""
    color, marker, filled = style
    if across:
        axis.hlines(y, *across, colors=color, linewidth=1.2, alpha=.6)
    if up:
        axis.vlines(x, *up, colors=color, linewidth=1.2, alpha=.6)
    axis.plot([x], [y], color=color, marker=marker, linestyle="none", markersize=7, zorder=3,
              markerfacecolor=color if filled else "white")


def note(axis, y, reason):
    """Reason in the row of a cell that has no marker."""
    axis.text(.5, y, f"Not drawn: {reason}", transform=axis.get_yaxis_transform(), ha="center", va="center",
              fontsize=7, bbox=dict(facecolor="white", edgecolor="0.7", pad=2))


def handle(label, color="0.3", marker="none", linestyle="none", face=None):
    """Legend entry; face defaults to the line color."""
    return Line2D([], [], color=color, marker=marker, linestyle=linestyle, markerfacecolor=face or color, label=label)


def guides(alpha=None):
    """Legend entries of the intervals and, when it is drawn, of the nominal level."""
    entries = [handle("95% intervals, pointwise", linestyle="-")]
    if alpha is not None:
        entries.append(handle(f"Nominal alpha {alpha:g}", "0.5", linestyle=":"))
    return entries


def risk_loss_figure(cells, gaps, styles, size, alpha):
    """P2 capped loss against the attained HOLD risk of the matching null stratum, one panel per scenario."""
    figure = Figure(figsize=(12.8, 5.8), layout="constrained")
    for scenario, axis in zip(VIEWS, figure.subplots(1, len(VIEWS), sharex=True, sharey=True)):
        axis.axvline(alpha, color="0.5", linestyle=":", linewidth=1.2)
        for arm, style in styles.items():
            cell = cells.get((scenario, arm))
            if cell:
                mark(axis, cell["risk"], cell[LOSS[0]], style, [cell[name] for name in RISK[1:]],
                     [cell[name] for name in LOSS[1:]])
        notes = [f"Not drawn: {arm}: {gaps[scenario, arm]}" for arm in styles if (scenario, arm) in gaps]
        axis.set_title("\n".join([f"{scenario}, {SCENARIOS[scenario]} null stratum", *notes]), fontsize=10)
        axis.set(xlabel=RISK_LABEL, ylabel=LOSS_LABEL)
        axis.grid(alpha=.25)
        axis.label_outer()
    handles = [handle(arm, color, marker, face=None if filled else "white")
               for arm, (color, marker, filled) in styles.items()]
    return finish(figure, f"P2, K = 97: attained null risk and capped loss at nominal alpha {alpha:g}",
                  [*handles, *guides(alpha)],
                  f"Loss: {size['n_base']} ALT bases, both signs averaged first, declared J = {size['j']:.3g} nats/day, "
                  f"cap {LOSS_CAP} days. Risk: {size['n_hold']} HOLD paths of the panel's own stratum. One cutoff "
                  "per arm is frozen on CAL for both strata. Points are not risk-matched. GAUSSIAN_EQUAL_J is not drawn.")


def effects_figure(effects, gaps, size, alpha):
    """P2 paired loss differences of the four factorial edges beside the matching HOLD risk differences."""
    figure = Figure(figsize=(12.8, 7.6), layout="constrained")
    axes = figure.subplots(len(VIEWS), 2, sharex="col")
    for scenario, (loss, risk) in zip(VIEWS, axes):
        attained = []
        for axis in (loss, risk):
            axis.axvline(0.0, color="0.3", linewidth=.9)
            axis.grid(alpha=.25)
            axis.set_ylim(len(EDGES) - .5, -.5)
        for y, edge in enumerate(EDGES):
            effect, style = effects.get((scenario, edge)), EFFECTS[edge.split("_")[0]]
            if effect is None:
                note(loss, y, gaps[scenario, edge])
                note(risk, y, gaps[scenario, edge])
                attained.append("")
                continue
            mark(loss, effect["estimate"], y, style, (effect["lower"], effect["upper"]))
            mark(risk, effect["risk_difference"], y, style)
            attained.append(f"{effect['arm_hold_risk']:.4f} - {effect['reference_hold_risk']:.4f}")
        loss.set_yticks(range(len(EDGES)), [f"{edge}\n{arm} - {reference}"
                                            for edge, (arm, reference) in EDGES.items()], fontsize=8)
        risk.yaxis.tick_right()
        risk.set_yticks(range(len(EDGES)), attained, fontsize=8)
        loss.set_title(f"{scenario}: paired loss difference", fontsize=10)
        risk.set_title(f"{scenario}: HOLD risk difference, {SCENARIOS[scenario]} null stratum", fontsize=10)
    axes[-1, 0].set_xlabel("Arm minus reference capped loss (days)")
    axes[-1, 1].set_xlabel("Arm minus reference HOLD risk (probability per epoch)")
    handles = [handle(f"{name.capitalize()} effect", color, marker) for name, (color, marker, _) in EFFECTS.items()]
    return finish(figure, f"P2, K = 97: normalizer and geometry effects at nominal alpha {alpha:g}",
                  [*handles, *guides()],
                  f"Loss differences pair {size['n_base']} ALT bases, both signs averaged first; negative favours the arm. "
                  f"Risks use {size['n_hold']} HOLD paths per stratum; the right labels give arm - reference. No paired "
                  "interval is stored for the risk difference. The nominal alpha is common, the attained risk is not.")


def targets_figure(cells, gaps, dimensions, size, alpha):
    """B1 capped loss of the location and covariance targets in separate panels, beside their common HOLD risk."""
    grid = list(product(REPRESENTATIONS, READOUTS))
    figure = Figure(figsize=(14.2, 6.8), layout="constrained")
    axes = figure.subplots(1, 3, sharey=True)
    axes[1].sharex(axes[0])
    for panel, axis in zip((*TARGETS, "HOLD"), axes):
        value, *interval = RISK if panel == "HOLD" else LOSS
        for y, (kind, readout) in enumerate(grid):
            cell = cells.get((panel, kind, readout))
            if cell is None:
                note(axis, y, gaps[panel, kind, readout])
            else:
                mark(axis, cell[value], y, (READOUTS[readout], REPRESENTATIONS[kind], True),
                     [cell[name] for name in interval])
        for y in range(len(READOUTS), len(grid), len(READOUTS)):
            axis.axhline(y - .5, color="0.8", linewidth=.8)
        axis.set_title(f"{panel}: {TARGETS.get(panel, 'risk shared by both targets')}", fontsize=10)
        axis.set_xlabel(RISK_LABEL if panel == "HOLD" else LOSS_LABEL)
        axis.grid(axis="x", alpha=.25)
    axes[0].set_ylim(len(grid) - .5, -.5)
    axes[0].set_yticks(range(len(grid)), [f"{kind} (d = {dimensions.get(kind, 'unknown')})\n{readout}"
                                          for kind, readout in grid], fontsize=8)
    axes[2].axvline(alpha, color="0.5", linestyle=":", linewidth=1.2)
    handles = [handle(name, color, "o") for name, color in READOUTS.items()]
    handles += [handle(name, marker=marker) for name, marker in REPRESENTATIONS.items()]
    return finish(figure, f"B1, K = 20: location and covariance targets at nominal alpha {alpha:g}",
                  [*handles, *guides(alpha)],
                  f"Loss: {size['n_base']} ALT bases per target, both signs averaged first, declared J = {size['j']:.3g} "
                  f"nats/day, cap {LOSS_CAP} days. Risk: {size['n_hold']} HOLD paths at the cutoff that serves both "
                  "targets. LOC and SHAPE share noise and are dependent. Cells are not risk-matched and none is selected.")


def build(root, alpha):
    """{file stem: Figure} of one campaign root at one nominal alpha; every table is checked before drawing."""
    cells, gaps, styles, size = p2_cells(root, alpha)
    effects, missing = p2_effects(root, alpha, cells, gaps)
    targets = b1_cells(root, alpha)
    return dict(p2_risk_loss=risk_loss_figure(cells, gaps, styles, size, alpha),
                p2_paired_effects=effects_figure(effects, missing, size, alpha),
                b1_target_families=targets_figure(*targets, alpha))


def main(argv=None):
    """Command-line entry point: write the three figures as PNG and PDF to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day figures from the stored P2 and B1 aggregate tables.")
    parser.add_argument("--results", type=Path, required=True, help=f"campaign results root holding {P2} and {B1}")
    parser.add_argument("--output", type=Path, required=True, help="new directory for the PNG and PDF files")
    parser.add_argument("--alpha", type=float, choices=ALPHAS, required=True, help="nominal alpha of every panel")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("need a new output directory")
    figures = build(args.results, args.alpha)
    args.output.mkdir(parents=True)
    for (stem, figure), suffix in product(figures.items(), (".png", ".pdf")):
        figure.savefig(args.output / f"{stem}{suffix}", dpi=200)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

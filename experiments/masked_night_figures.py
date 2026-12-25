"""V0 attained-risk and detection figures from the R0 and Y2 aggregate tables.

CLI: python -m experiments.masked_night_figures --r0 CSV CSV --y2 CSV CSV
     --output-dir DIR [--head KIND] [--budget ROWS]
Each source takes one CSV per cell. The parent of DIR must exist and DIR must be new.

Checks: exact producer columns, the full set of row keys, the setup digest of the producer
code, and one E0 run behind both sources. Any mismatch raises and nothing is published.

Files: location, covariance and conditional as PNG and PDF, points.csv and metadata.json.
Figures are drawn from points.csv as written. Its row_key, source_line and source_sha256
name the producer row of each point, and metadata.json declares what was left out.

Axes: x is attained HOLD risk. Recall and loss panels show every method at every CAL level.
Contrast panels show JEPA minus one reference, at the attained HOLD risk of that reference.
marker_representation and marker_semantics describe the drawn arm, the reference in contrasts.
A row without a measurement stays in points.csv with plotted False and a reason, and its
panel names it. No operating point is selected, moved or recalibrated here.

Uncertainty: HOLD risk and useful recall get exact 95% binomial intervals, one at a time.
Y2 publishes recall as a mean, so its count is mean times bases and must be an integer.
Loss means get no interval because the tables hold none. Contrasts carry the R0 95% Wald
interval or one Y2 SEM, each valid only for its own reference and CAL level.
"""
import argparse
import io
import json
import math
import os
import tempfile
import textwrap
from collections import Counter
from dataclasses import dataclass
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import NullLocator
from scipy.stats import beta

from experiments import masked_night_conditional_screen as y2
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_conditional_run import ENDPOINTS, SCALAR, VECTOR, X_ONLY
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, COVARIANCE, HOLD, KL_LEVELS, MEAN, TARGET_KINDS)
from experiments.masked_night_heads import BUDGETS, KINDS, LOGISTIC
from experiments.masked_night_linear import RAW
from experiments.masked_night_monitor import (
    ALPHAS, BANKS, LOSS_CAP, MEAN_BANK, SECOND_MOMENT_BANK, STRATA)
from experiments.masked_night_reconstruction import JEPA
from jepadrift.pipelines import save_fair_csv

R0, Y2 = "R0", "Y2"
ARM, CONTRAST, COMPLETE = r0.ARM, r0.CONTRAST, r0.COMPLETE
ORACLE, JOINT, FIXED_SHARED = y2.ORACLE, y2.JOINT, y2.FIXED_SHARED
LOCATION, COVARIANCE_SHIFT, CONDITIONAL = "location", "covariance", "conditional"
FAMILIES = {LOCATION: (MEAN, MEAN_BANK), COVARIANCE_SHIFT: (COVARIANCE, SECOND_MOMENT_BANK),
            CONDITIONAL: None}
DEFAULT_HEAD, DEFAULT_BUDGET = LOGISTIC, 8192
HOLD_INVALID, ALT_INVALID = "HOLD_INVALID", "ALT_INVALID"
ONE_SEM, NO_INTERVAL = "PLUS_MINUS_ONE_PRODUCER_SEM", "DEGENERATE_NO_INTERVAL"
TABLED_COUNT, DERIVED_COUNT = "TABLED", "MEAN_TIMES_BASES"
ALL_BLOCKS = "ALL"
POINTS_CSV, METADATA = "points.csv", "metadata.json"

ACCESS = {SCALAR: "LABELS_AND_FITTED_HEAD", VECTOR: "LABELS_AND_FITTED_HEAD",
          X_ONLY: "X_WITHOUT_LABELS", ORACLE: "PRIVILEGED_P0_P1_WITHOUT_ONSET"}
POINT_COLUMNS = (
    "point_id", "figure", "record", "source", "source_sha256", "source_line", "row_key",
    "profile", "cell", "kl", "block", "stratum", "bank", "wiring", "head", "budget", "method",
    "access", "reference_method", "reference_access", "marker_representation",
    "marker_semantics", "feature_state_sha256", "predictor_state_sha256", "head_sha256",
    "alpha", "rank_level", "status", "plotted", "reason", "hold_n_alarm", "hold_n_base",
    "hold_risk", "hold_lo95", "hold_hi95", "reference_hold_n_alarm", "reference_hold_n_base",
    "reference_hold_risk", "reference_hold_lo95", "reference_hold_hi95", "n_useful", "n_alt",
    "useful_recall", "useful_lo95", "useful_hi95", "useful_count_source", "mean_loss",
    "delta_loss", "delta_se", "delta_lo", "delta_hi", "delta_interval")

RECALL, LOSS, DELTA = "RECALL", "LOSS", "DELTA"
QUANTITIES = {
    RECALL: (ARM, "hold", "useful_recall", "useful_lo95", "useful_hi95", "Useful ALT recall"),
    LOSS: (ARM, "hold", "mean_loss", None, None, "Mean capped ALT loss\n(lower is better)"),
    DELTA: (CONTRAST, "reference_hold", "delta_loss", "delta_lo", "delta_hi",
            "JEPA minus reference\ncapped loss")}
COLORS = dict(zip((*e0.ARMS, X_ONLY, ORACLE), (
    "#0072B2", "#D55E00", "#009E73", "#E69F00", "#56B4E9", "#CC79A7", "#8C564B", "#7F7F7F",
    "#000000")))
MARKERS = dict(zip(ALPHAS, "os^"))
FILLS = {"OUTCOME_RESIDUAL": "none", "RAW_VECTOR_RESIDUAL": "left",
         "LATENT_VECTOR_RESIDUAL": "full"}
RISK_TICKS = (0.0, *ALPHAS, 0.1, 0.25, 0.5, 1.0)


@dataclass(frozen=True)
class Contract:
    """Columns, row keys, sizes and setup digest that a producer gives one profile."""
    columns: tuple
    keys: dict
    expected: dict
    sizes: dict
    setup_sha256: str
    budgets: tuple = ()


@dataclass(frozen=True, eq=False)
class Source:
    """One verified producer table with the digest of its bytes."""
    name: str
    path: Path
    sha256: str
    table: pd.DataFrame
    identity: dict
    contract: Contract


def _r0_keys(alphas):
    cohorts = [(HOLD, None, None), *((ALT, *pair) for pair in product(TARGET_KINDS, KL_LEVELS))]
    located = ("bank", "alpha", "role", "target_kind", "kl_alt_null", "stratum")
    keys = {ARM: ("arm", *located), CONTRAST: ("arm", "reference_arm", *located, "metric")}
    expected = {
        ARM: [(arm, bank, alpha, *cohort, stratum) for arm, bank, alpha, cohort, stratum
              in product(e0.ARMS, BANKS, alphas, [(CAL, None, None), *cohorts], STRATA)],
        CONTRAST: [(JEPA, arm, bank, alpha, *cohort, stratum, metric)
                   for arm, bank, alpha, cohort, stratum
                   in product(r0.REFERENCES, BANKS, alphas, cohorts, STRATA)
                   for metric in r0.METRICS[cohort[0]]]}
    return keys, expected


def _y2_keys(alphas, budgets):
    targets, arms = y2.y0.KL_TARGETS, y2.score_arms(budgets)
    paths = [(CAL, None), (HOLD, None), *((ALT, kl) for kl in targets)]
    identity, located = y2.Arm._fields, ("alpha", "role", "stratum", "kl_target")
    keys = {y2.HEAD: ("wiring", "predictor", "head", "budget"), ARM: (*identity, *located),
            CONTRAST: (*identity, *(f"reference_{name}" for name in identity), *located,
                       "endpoint")}
    users = [(FIXED_SHARED, RAW), *((JOINT, arm) for arm in e0.ARMS)]
    oracle = product([y2.ORACLE_ARM], alphas, product((CAL, HOLD, ALT), targets))
    expected = {
        y2.HEAD: [(*user, head, budget) for user, head, budget in product(users, KINDS, budgets)],
        ARM: [(*arm, alpha, role, CLEAN, kl) for arm, alpha, (role, kl)
              in (*product([*arms, y2.X_ONLY_ARM], alphas, paths), *oracle)],
        CONTRAST: [(*left, *right, alpha, ALT, CLEAN, kl, endpoint)
                   for (left, right), alpha, kl, endpoint
                   in product(y2.comparisons(arms), alphas, targets, ENDPOINTS)]}
    return keys, expected


def contract(name, profile):
    """Contract of one R0 or Y2 table, built from the producer's own definitions."""
    runs = {R0: (r0.PRIMARY, r0.SMOKE), Y2: (y2.PRIMARY, y2.SMOKE)}[name]
    for run in runs:
        screen = run if name == R0 else run.screen
        if screen.profile.name == profile:
            break
    else:
        raise ValueError(f"unknown {name} profile {profile!r}")
    module, budgets = (r0, ()) if name == R0 else (y2, tuple(run.budgets))
    keys, expected = (_r0_keys(screen.alphas) if name == R0
                      else _y2_keys(screen.alphas, budgets))
    setup = json.dumps(module.setup_payload(run), sort_keys=True)
    sizes = {size: getattr(screen, size) for size in ("n_norm", "n_cal", "n_hold", "n_alt")}
    return Contract(module.COLUMNS, keys, expected, sizes, e0._sha256(setup.encode()), budgets)


def _plain(value):
    if pd.isna(value):
        return None
    return value.item() if isinstance(value, np.generic) else value


def _check_keys(path, table, spec):
    if set(table["record"]) != set(spec.keys):
        raise ValueError(f"{path} records are {set(table['record'])}, expected {set(spec.keys)}")
    for record, names in spec.keys.items():
        rows = table.loc[table["record"] == record, list(names)]
        found = Counter(tuple(map(_plain, row)) for row in rows.itertuples(index=False, name=None))
        expected = Counter(spec.expected[record])
        missing, extra = expected - found, found - expected
        if missing or extra:
            raise ValueError(
                f"{path} {record} row keys: {sum(missing.values())} missing and "
                f"{sum(extra.values())} unexpected or repeated, for example "
                f"{next(iter(missing or extra))}")


def load_source(name, path):
    """Read and verify one producer CSV; any departure from its contract raises ValueError."""
    data = Path(path).read_bytes()
    try:
        table = pd.read_csv(io.BytesIO(data), float_precision="round_trip", low_memory=False)
    except pd.errors.EmptyDataError:
        raise ValueError(f"{path} is empty") from None
    columns = {R0: r0.COLUMNS, Y2: y2.COLUMNS}[name]
    if tuple(table.columns) != columns:
        changed = sorted(set(columns) ^ set(table.columns)) or "their order"
        raise ValueError(f"{path} does not have the {name} columns, check {changed}")
    if table.empty:
        raise ValueError(f"{path} has no rows")
    shared = table[list(columns[:columns.index("record")])]
    varying = [column for column in shared if shared[column].nunique(dropna=False) != 1]
    if varying or shared.iloc[0].isna().any():
        raise ValueError(f"{path} identity is missing or not constant, check {varying}")
    identity = {column: _plain(shared[column].iloc[0]) for column in shared}
    spec = contract(name, identity["profile"])
    for column, value in {**spec.sizes, "setup_sha256": spec.setup_sha256}.items():
        if identity[column] != value:
            raise ValueError(f"{path} {column} is {identity[column]!r}, expected {value!r}")
    _check_keys(path, table, spec)
    return Source(name, Path(path), e0._sha256(data), table, identity, spec)


def load_sources(r0_csvs, y2_csvs):
    """Both cells of both producers, all from one E0 run per cell."""
    sources = [load_source(name, path) for name, paths in ((R0, r0_csvs), (Y2, y2_csvs))
               for path in paths]
    found = sorted((source.name, source.identity["cell"]) for source in sources)
    if found != sorted(product((R0, Y2), e0.CELLS)):
        raise ValueError(f"expected one {R0} and one {Y2} table per cell, got {found}")
    linked = {}
    for source in sources:
        identity = source.identity
        recipe = identity["recipe_sha256" if source.name == R0 else "e0_recipe_sha256"]
        links = {"run": (identity["profile"], identity["seed"], identity["world_id"], recipe),
                 f"E0 table of {identity['cell']}": identity["e0_csv_sha256"]}
        for link, value in links.items():
            if linked.setdefault(link, value) != value:
                raise ValueError(f"{source.path} has another {link}: {value}")
    return sources


def binomial_interval(count, n):
    """Exact (Clopper-Pearson) 95% interval of count successes in n independent bases."""
    low = float(beta.ppf(0.025, count, n - count + 1)) if count else 0.0
    high = float(beta.ppf(0.975, count + 1, n - count)) if count < n else 1.0
    return low, high


def _counts(count, n, where):
    """Event and base counts as integers, once both are finite, whole and in range."""
    whole = float(count).is_integer() and float(n).is_integer()
    if not (whole and 0 <= count <= n and n > 0):
        raise ValueError(f"{where}: {count} of {n} needs whole counts, 0 <= count <= n, n > 0")
    return int(count), int(n)


def _rate(count, n, rate, where):
    count, n = _counts(count, n, where)
    if not math.isclose(count / n, rate, abs_tol=1e-12):
        raise ValueError(f"{where}: rate {rate} does not match {count} of {n}")
    return count, n, rate, *binomial_interval(count, n)


def _attained(row, prefix, where):
    """HOLD fields of one arm: counts, and a risk with its interval if every base is valid."""
    names = [f"{prefix}hold_{name}" for name in ("n_alarm", "n_base", "risk", "lo95", "hi95")]
    count, n, risk = row[names[:3]]
    invalid = row[f"{prefix}hold_n_invalid"]
    if pd.isna([count, n, invalid]).all() and pd.isna(risk) and row["status"] != COMPLETE:
        return {}
    if invalid > 0 and pd.isna(risk):
        _counts(invalid, n, where)
        return dict(zip(names, _counts(count, n, where)))
    if invalid != 0:
        raise ValueError(f"{where}: {prefix}hold counts and risk disagree")
    return dict(zip(names, _rate(count, n, risk, where)))


def _status(row, values, where):
    """Producer status, which must be COMPLETE whenever a row carries measurements."""
    status = row["status"]
    if not isinstance(status, str) or (status != COMPLETE and pd.notna(values).any()):
        raise ValueError(f"{where}: status {status!r} does not fit the measurements")
    return status


def _operating_point(row, count, recall, loss, count_source, where):
    """Recall, loss and HOLD risk of one arm, with the reason if it cannot be plotted."""
    status, fields = _status(row, [recall, loss], where), _attained(row, "", where)
    reason = None if status == COMPLETE else status
    if reason is None and pd.isna([recall, loss]).all() and row["n_invalid"] > 0:
        reason = ALT_INVALID
    elif reason is None:
        if not 0 < loss <= LOSS_CAP:
            raise ValueError(f"{where}: loss {loss} is outside (0, {LOSS_CAP}]")
        names = "n_useful", "n_alt", "useful_recall", "useful_lo95", "useful_hi95"
        fields.update(zip(names, _rate(count, row["n_base"], recall, where)))
        fields.update(mean_loss=loss, useful_count_source=count_source)
        reason = None if "hold_risk" in fields else HOLD_INVALID
    return {**fields, "plotted": reason is None, "reason": reason}


def _paired(row, se, low, high, interval, where):
    """JEPA minus reference loss with the producer's uncertainty and both HOLD risks."""
    delta = row["delta"]
    status = _status(row, [delta, se], where)
    fields = {**_attained(row, "", where), **_attained(row, "reference_", where)}
    reason = None if status == COMPLETE else status
    if reason is None:
        bounded = pd.isna([se, low, high]).all() or (se > 0 and low <= delta <= high)
        if not (abs(delta) <= LOSS_CAP and bounded):
            raise ValueError(f"{where}: delta {delta} does not fit its uncertainty")
        fields.update(delta_loss=delta, delta_se=se, delta_lo=low, delta_hi=high,
                      delta_interval=interval)
        if not {"hold_risk", "reference_hold_risk"} <= set(fields):
            reason = HOLD_INVALID
    return {**fields, "plotted": reason is None, "reason": reason}


def _located(source, figure, index, row):
    """Fields that lead from one point back to its producer row."""
    names = "cell", "record", *source.contract.keys[row["record"]]
    key = json.dumps({name: _plain(row[name]) for name in names}, sort_keys=True)
    copied = "record", "profile", "cell", "stratum", "alpha", "rank_level", "status"
    return {"figure": figure, "source": source.name, "source_sha256": source.sha256,
            "source_line": index + 2, "row_key": key, **{name: row[name] for name in copied}}


def _r0_points(source, figure, kind, bank):
    table = source.table
    rows = table[(table["role"] == ALT) & (table["target_kind"] == kind) & (table["bank"] == bank)
                 & ((table["record"] == ARM) | (table["metric"] == r0.LOSS))]
    for index, row in rows.iterrows():
        where, paired = f"{source.path} line {index + 2}", row["record"] == CONTRAST
        if paired:
            measured = _paired(row, row["se"], row["lo95"], row["hi95"], row["interval"], where)
        else:
            measured = _operating_point(row, row["n_useful"], row["useful_recall"],
                                        row["mean_loss"], TABLED_COUNT, where)
        yield {**_located(source, figure, index, row), "kl": row["kl_alt_null"],
               "block": row["stratum"], "bank": bank, "method": row["arm"],
               "access": "FROZEN_FEATURES", "reference_method": row["reference_arm"],
               "reference_access": "FROZEN_FEATURES" if paired else None,
               "marker_representation": row["reference_arm" if paired else "arm"],
               "marker_semantics": bank, "feature_state_sha256": row["state_sha256"], **measured}


def _y2_arm(row, prefix, arms, where):
    arm = arms[tuple(_plain(row[prefix + name]) for name in y2.Arm._fields)]
    found = _plain(row[f"{prefix}semantics"]), _plain(row[f"{prefix}source"])
    if found != (arm.semantics, y2._source_name(arm.source)):
        raise ValueError(f"{where}: {prefix}semantics and source {found} do not fit {arm}")
    return arm


def method_label(arm):
    """Stable name of one Y2 arm, with the representation whose head gives p after the bar."""
    if arm.form in (X_ONLY, ORACLE):
        return arm.form
    feature = f"[{arm.feature}]" if arm.feature else ""
    return f"{arm.form}{feature}|{arm.predictor}"


def _representation(arm):
    if arm.form in (X_ONLY, ORACLE):
        return arm.form
    return arm.predictor if arm.feature in (None, RAW) else arm.feature


def _y2_points(source, figure, head, budget):
    table, budgets = source.table, source.contract.budgets
    if budget not in budgets:
        raise ValueError(f"{source.path} has budgets {budgets}, not {budget}")
    arms = {arm: arm for arm in (*y2.score_arms(budgets), y2.X_ONLY_ARM, y2.ORACLE_ARM)}
    selected = (table["head"] == head) & (table["budget"] == budget)
    rows = table[(table["role"] == ALT) & (selected | (table["wiring"] == y2.NO_HEAD))
                 & ((table["record"] == ARM) | (table["endpoint"] == "loss"))]
    for index, row in rows.iterrows():
        where, paired = f"{source.path} line {index + 2}", row["record"] == CONTRAST
        arm = _y2_arm(row, "", arms, where)
        reference = _y2_arm(row, "reference_", arms, where) if paired else None
        block = ALL_BLOCKS if arm.wiring == y2.NO_HEAD else arm.wiring
        if paired:
            delta, sem = row["delta"], row["sem"]
            kind = None if pd.isna(delta) else NO_INTERVAL if pd.isna(sem) else ONE_SEM
            measured = _paired(row, sem, delta - sem, delta + sem, kind, where)
        else:
            recall, n = row["useful"], row["n_base"]
            count = np.rint(recall * n)
            measured = _operating_point(row, count, recall, row["loss"], DERIVED_COUNT, where)
            block = f"{JOINT} {arm.semantics}" if arm.wiring == JOINT else block
        drawn = reference or arm
        yield {**_located(source, figure, index, row), "kl": row["kl_target"], "block": block,
               "wiring": arm.wiring, "head": arm.head, "budget": arm.budget,
               "method": method_label(arm), "access": ACCESS[arm.form],
               "reference_method": reference and method_label(reference),
               "reference_access": reference and ACCESS[reference.form],
               "marker_representation": _representation(drawn),
               "marker_semantics": drawn.semantics,
               **{name: row[name] for name in (
                   "feature_state_sha256", "predictor_state_sha256", "head_sha256")}, **measured}


def build_points(sources, head=DEFAULT_HEAD, budget=DEFAULT_BUDGET):
    """One row per displayed producer row, including those that cannot be plotted."""
    rows = []
    for figure, design in FAMILIES.items():
        for source in sources:
            if design and source.name == R0:
                rows.extend(_r0_points(source, figure, *design))
            elif not design and source.name == Y2:
                rows.extend(_y2_points(source, figure, head, budget))
    for number, row in enumerate(rows):
        row["point_id"] = f"{row['figure']}-{number:05d}"
    return pd.DataFrame(rows, columns=list(POINT_COLUMNS))


def read_points(path):
    """Points table as the figures use it."""
    return pd.read_csv(path, float_precision="round_trip").astype({"plotted": bool})


def panel_rows(figure):
    """(block, quantity) of each panel row; NO_HEAD references appear in every arm block."""
    if figure != CONDITIONAL:
        return list(product(STRATA, QUANTITIES))
    joint = [(f"{JOINT} {semantics}", quantity)
             for semantics, quantity in product(FILLS, (RECALL, LOSS))]
    return [*product((FIXED_SHARED,), QUANTITIES), *joint, (JOINT, DELTA)]


def _bars(value, low, high):
    return None if pd.isna(low) else [[max(0.0, value - low)], [max(0.0, high - value)]]


def _omissions(panel, name):
    """Text that names each method without a point, by reason."""
    lines, levels = [], panel["alpha"].nunique()
    for reason, rows in panel[~panel["plotted"]].groupby("reason"):
        names = []
        for method, group in rows.groupby(name):
            at = "" if len(group) == levels else "@" + ",".join(f"{a:g}" for a in group["alpha"])
            names.append(method + at)
        lines.append(textwrap.fill(f"{reason}: {', '.join(names)}", 62))
    return "\n".join(lines)


def _draw_panel(ax, panel, quantity):
    record, risk, value, low, high, label = QUANTITIES[quantity]
    panel = panel[panel["record"] == record]
    for alpha in ALPHAS:
        ax.axvline(alpha, color="0.75", linestyle=":", linewidth=0.7, zorder=0)
    shown = panel[panel["plotted"]]
    for row in shown.to_dict("records"):
        color, x, y = COLORS[row["marker_representation"]], row[f"{risk}_risk"], row[value]
        drawn = ax.errorbar(
            x, y, xerr=_bars(x, row[f"{risk}_lo95"], row[f"{risk}_hi95"]),
            yerr=_bars(y, row[low], row[high]) if low else None, linestyle="none",
            marker=MARKERS[row["alpha"]], markersize=5, color=color, ecolor=to_rgba(color, 0.4),
            elinewidth=0.6, fillstyle=FILLS.get(row["marker_semantics"], "full"))
        drawn[0].set_gid(f"{row['point_id']}:{quantity}")
    for (x, y), n in shown.groupby([f"{risk}_risk", value]).size().items():
        if n > 1:
            ax.annotate(f"x{n}", (x, y), xytext=(4, 4), textcoords="offset points", fontsize=6)
    if quantity == DELTA:
        ax.axhline(0.0, color="0.5", linewidth=0.6, zorder=0)
    else:
        ax.set_ylim(*((-0.04, 1.04) if quantity == RECALL else (0.0, 1.05 * LOSS_CAP)))
    text = _omissions(panel, "reference_method" if quantity == DELTA else "method")
    if shown.empty:
        text = f"no measured points\n{text}"
    ax.text(0.99, 0.02, text, transform=ax.transAxes, ha="right", va="bottom", fontsize=5)
    ax.set_xscale("symlog", linthresh=max(ALPHAS))
    ax.set_xlim(-0.003, 1.1)
    ax.set_xticks(RISK_TICKS)
    ax.set_xticklabels([f"{tick:g}" for tick in RISK_TICKS])
    ax.xaxis.set_minor_locator(NullLocator())
    ax.tick_params(labelsize=6)
    owner = " of the reference" if quantity == DELTA else ""
    ax.set_xlabel(f"Attained HOLD risk{owner}", fontsize=7)
    return label


def _legends(fig, figure, height):
    arms = {arm: arm for arm in e0.ARMS}
    fills, title = {}, "Color: representation"
    if figure == CONDITIONAL:
        arms.update({X_ONLY: "X_ONLY (X only, never sees labels)",
                     ORACLE: "ORACLE (privileged: knows p0 and p1, not the onset)"})
        fills, title = FILLS, "Color: latent feature, else the representation whose head gives p"
    groups = (
        (0.04, 3, title, [Line2D([], [], color=COLORS[arm], marker="o", linestyle="none",
                                 label=label) for arm, label in arms.items()]),
        (0.60, 1, "Marker: nominal CAL level", [
            Line2D([], [], color="0.3", marker=marker, linestyle="none", label=f"{alpha:g}")
            for alpha, marker in MARKERS.items()]),
        (0.75, 1, "Fill: score", [
            Line2D([], [], color="0.3", marker="o", linestyle="none", fillstyle=fill, label=name)
            for name, fill in fills.items()]))
    for x, columns, name, handles in groups:
        if handles:
            fig.legend(handles=handles, title=name, ncol=columns, loc="upper left",
                       bbox_to_anchor=(x, 1.4 / height), fontsize=7, title_fontsize=7,
                       frameon=False)


def draw_figure(points, figure, caption):
    """Agg figure of one family, drawn only from the points table."""
    part, rows = points[points["figure"] == figure], panel_rows(figure)
    columns = list(product(e0.CELLS, sorted(part["kl"].unique())))
    height = 2.5 * len(rows) + 2.7
    fig = Figure(figsize=(3.7 * len(columns), height))
    FigureCanvasAgg(fig)
    axes = fig.subplots(len(rows), len(columns), squeeze=False, sharey="row")
    for (i, (block, quantity)), (j, (cell, kl)) in product(enumerate(rows), enumerate(columns)):
        ax, blocks = axes[i, j], (block, ALL_BLOCKS)
        label = _draw_panel(ax, part[(part["cell"] == cell) & (part["kl"] == kl)
                                     & part["block"].isin(blocks)], quantity)
        ax.set_title(f"{cell}, KL {kl:.3g}\n{block}", fontsize=7)
        if j == 0:
            ax.set_ylabel(label, fontsize=7)
    fig.subplots_adjust(left=0.05, right=0.99, top=1.0 - 0.75 / height, bottom=1.95 / height,
                        hspace=0.6, wspace=0.08)
    fig.suptitle(f"{figure}: attained HOLD risk and ALT detection", fontsize=11,
                 y=1.0 - 0.1 / height)
    _legends(fig, figure, height)
    fig.text(0.04, 0.08 / height, textwrap.fill(caption, 230), fontsize=7, va="bottom")
    return fig


def display_choices(source, head, budget):
    """What each figure shows and leaves out, given one Y2 source, for metadata.json."""
    chosen = {
        figure: {"target_kind": design[0], "bank": design[1],
                 "omitted_banks": [bank for bank in BANKS if bank != design[1]],
                 "strata": STRATA}
        for figure, design in FAMILIES.items() if design}
    budgets = source.contract.budgets
    chosen[CONDITIONAL] = {
        "head": head, "budget": budget,
        "is_predeclared_default": (head, budget) == (DEFAULT_HEAD, DEFAULT_BUDGET),
        "omitted_heads": [kind for kind in KINDS if kind != head],
        "omitted_budgets": [size for size in budgets if size != budget],
        "wirings": [FIXED_SHARED, JOINT], "references_in_every_block": [X_ONLY, ORACLE]}
    return chosen


def _caption(figure, profile, display):
    if figure == CONDITIONAL:
        shown = (f"{display['head']} head on {display['budget']} labels, other heads and budgets "
                 "omitted; contrast bars are one producer SEM")
    else:
        shown = f"{display['bank']} only; contrast bars are the producer 95% Wald interval"
    return (f"{profile} profile. {shown}. HOLD risk and recall bars are pointwise exact 95% "
            "binomial intervals. Loss means have no interval in the tables. Each contrast holds "
            "for its reference and CAL level only. Dotted lines mark nominal CAL levels. xN marks "
            "N coincident points. Points share bases and the two cells share source draws, so "
            "they are dependent.")


def render(r0_csvs, y2_csvs, output, *, head=DEFAULT_HEAD, budget=DEFAULT_BUDGET):
    """Verify the sources and publish every file in one new directory; returns its metadata."""
    output = Path(output)
    e0._check_new(output)
    sources = load_sources(r0_csvs, y2_csvs)
    profile = sources[0].identity["profile"]
    display = display_choices(sources[-1], head, budget)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".v0-") as staging:
        staged = Path(staging) / output.name
        staged.mkdir()
        save_fair_csv(build_points(sources, head, budget), staged / POINTS_CSV)
        points = read_points(staged / POINTS_CSV)
        counts = {}
        for figure in FAMILIES:
            caption = _caption(figure, profile, display[figure])
            fig = draw_figure(points, figure, caption)
            fig.savefig(staged / f"{figure}.png", dpi=150,
                        metadata={"Title": figure, "Description": caption})
            fig.savefig(staged / f"{figure}.pdf",
                        metadata={"Title": figure, "Subject": caption, "CreationDate": None})
            part = points[points["figure"] == figure]
            counts[figure] = {"rows": len(part), "plotted": int(part["plotted"].sum()),
                              "not_plotted": Counter(part["reason"].dropna())}
        metadata = {
            "profile": profile, "display": display, "points": counts,
            "displayed_rows": "ALT rows with their attained HOLD risk",
            "contrasts": "capped loss only, other endpoints omitted",
            "sources": [{"source": source.name, "file": source.path.name, "sha256": source.sha256,
                         "rows": len(source.table), "identity": source.identity}
                        for source in sources],
            "files": {path.name: e0._sha256(path.read_bytes())
                      for path in sorted(staged.iterdir())}}
        (staged / METADATA).write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")
        os.rename(staged, output)
    return metadata


def main(argv=None):
    """Render the figures from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="V0 attained-risk and detection figures")
    parser.add_argument("--r0", nargs=2, type=Path, required=True, metavar="CSV",
                        help="published R0 tables, one per cell")
    parser.add_argument("--y2", nargs=2, type=Path, required=True, metavar="CSV",
                        help="published Y2 tables, one per cell")
    parser.add_argument("--head", choices=KINDS, default=DEFAULT_HEAD, help="Y2 head to show")
    parser.add_argument("--budget", type=int, choices=BUDGETS, default=DEFAULT_BUDGET,
                        help="Y2 head label budget to show")
    parser.add_argument("--output-dir", type=Path, required=True, help="new directory")
    args = parser.parse_args(argv)
    metadata = render(
        args.r0, args.y2, args.output_dir, head=args.head, budget=args.budget)
    for figure, count in metadata["points"].items():
        print(f"{figure} rows={count['rows']} plotted={count['plotted']}")
    print(f"{args.output_dir} points_sha256={metadata['files'][POINTS_CSV]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

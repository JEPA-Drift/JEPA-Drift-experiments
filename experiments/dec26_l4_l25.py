"""L25 article evidence matrix and two figures from the saved L4 aggregate tables.

CLI: python -m experiments.dec26_l4_l25 --output-dir DIR [--root DIR]
The parent of the output DIR must exist and DIR must be new. Any error publishes nothing.

Input: the seven CSV aggregates in SOURCES, read below the repository root and never changed.
Retained rows need the relevant producer columns, every declared row key exactly once, the
declared scope and values that fit their status. Nothing is fitted, resampled or interpolated.

Files: evidence.csv has one row per retained source row, with the path, SHA-256 and one-based
line of its origin. Source columns keep their names and values, and are empty where a source has
none. The NOTES columns are annotations of this module. ck1_risk and temp_innov are drawn from
evidence.csv as written, as PNG and PDF, and metadata.json has digests and omission counts.

Reading: sources are neither pooled nor matched in risk. The _world_min and _world_max columns
of L05 are ranges over worlds, not intervals. CK1 is a diagnostic on the screened world 0 with
gate NOT_MET: the final epoch raised the paired loss over the selected checkpoint in both cells.
In L11, observed-X Bayes rows and true-latent rows are known-generator benchmarks, not learners.
"""
import argparse
import csv
import io
import textwrap
from collections import Counter
from dataclasses import dataclass
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import NullLocator

from experiments import dec26_l4_innov as innov
from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l05 as l05
from experiments import dec26_l4_l11 as l11
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l18 as l18
from experiments import dec26_l4_risk as risk
from experiments import dec26_l4_temp as temp
from experiments import masked_night_checkpoint_ablation as ck1
from experiments import masked_night_figures as figures
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_data import (
    ALT, COVARIANCE, LINEAR_SHARED, NONLINEAR_SHARED, PRIVATE_SCALE_X2)
from experiments.masked_night_monitor import LOSS_CAP, SECOND_MOMENT_BANK, STRATA
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, SHUFFLED_JEPA
from jepadrift.pipelines import save_fair_csv

ARM, CONTRAST, COMPLETE = r0.ARM, r0.CONTRAST, r0.COMPLETE
CK1, CORE, RISK, TEMP, INNOV, LABELS = (
    "CK1_HELDOUT", "L05_CORE", "L4_RISK", "L4_TEMP", "L4_INNOV", "L11_LABELS")
CK1_DIR = "results/masked_night_l4_resume_20261225T181147Z"
ALPHA, KL, TOLERANCE = 0.05, 0.2231435513142, 1e-12
FINAL_JEPA = (ck1.FINAL_EPOCH, JEPA)
CK1_REFERENCES = ((ck1.SELECTED, JEPA), (ck1.FINAL_EPOCH, SHUFFLED_JEPA))
TRAINED = (JEPA, RECONSTRUCTION, SHUFFLED_JEPA)
VIEWS = tuple(view[1] for view in temp.VIEWS)
NOT_MET, NOT_APPLICABLE, INVALID_PATHS = "NOT_MET", "NOT_APPLICABLE", "INVALID_PATHS"
KNOWN_AR = "ORACLE_KNOWN_AR_COEFFICIENT"
ACCESS = {
    (l11.HEAD, l11.OBSERVED_X): "LABELED_HEAD_ON_FROZEN_FEATURES",
    (l11.BAYES_RISK, l11.OBSERVED_X): "OBSERVED_X_BAYES_KNOWN_GENERATOR",
    (l11.BAYES_RISK, l11.PRIVILEGED_LATENT): "TRUE_LATENT_KNOWN_GENERATOR",
    (l11.PAIRED_REGRET, l11.PRIVILEGED_LATENT): "OBSERVED_X_BAYES_SCORED_BY_TRUE_LATENT"}

EVIDENCE = "evidence.csv"
LINEAGE = ("source_group", "source_path", "source_sha256", "source_line")
NOTES = (
    "evidence_status", "confirmation_gate", "support", "annotated_readout",
    "checkpoint_protocol", "reference_checkpoint_protocol", "access_class", "range_semantics")
HOLD_RISKS = tuple(dict.fromkeys((
    "hold_n_base", "hold_n_alarm", "hold_n_invalid", "hold_risk", *l12.RISK, *l18.RISK)))
RELEVANT = tuple(dict.fromkeys((
    "record", "source", "protocol", "design", "scope", "profile", "cell", "seed", "world_id",
    "data_world_id", "init_id", "status", "composite_status", "rule_status", "cut_status",
    "filter_status", "role", "cohort", "condition", "stratum", "null_condition", "ar_phi",
    "comparison", "target_kind", "kl_alt_null", "iid_tick_kl", "raw_block_kl", "shift_added_to",
    "kl_comparison", "pairing", "bank", "bank_target", "alpha", "risk_equivalence", "checkpoint",
    "reference_checkpoint", "checkpoint_rule", "checkpoint_epoch", "readout", "arm", "control",
    "dim", "width", "dim_matched", "reference_readout", "reference_arm", "rule", "rule_class",
    "uses_condition_label", "reference_rule", "filter", "filter_class", "coefficient_source",
    "lag_coefficient", "reference_filter", "contrast", "n_cal", "n_hold", "n_alt", *HOLD_RISKS,
    *(f"reference_{name}" for name in HOLD_RISKS), "n_base", "n_failed", "n_invalid", "n_alarm",
    "n_prealarm", "n_useful", "n_late", "n_no_alarm", "useful_recall", "prealarm_rate",
    "mean_loss", "mean_delay", *l18.SEMS.values(), "metric", "n_pairs", "deff", "delta", "se",
    "lo95", "hi95", "interval", *l05.SYNTHESIS_COLUMNS, "family", "task", "access",
    "truth_access", "head", "train_labels", "dev_labels", "n_diag", "input_dim", *l11.MEASURES)))
NUMERIC = (
    "alpha", "kl_alt_null", "n_base", "n_invalid", "n_useful", "n_prealarm", "useful_recall",
    "prealarm_rate", "mean_loss", "n_pairs", "delta", "se", "lo95", "hi95", *l05.PAIR_VALUES,
    *l11.MEASURES)
SHAPES = "os^x"
VIEW_MARKERS = dict(zip((view[1] for view in risk.VIEWS), SHAPES))
RULE_MARKERS = dict(zip(temp.RULES, SHAPES))
FILTER_MARKERS = dict(zip(innov.FILTERS, SHAPES))
CK1_RISK, TEMP_INNOV = "ck1_risk", "temp_innov"
CAPTIONS = {
    CK1_RISK: (
        "Left: paired capped-loss difference in ticks on the shared ALT bases of world 0, with "
        "saved 95% intervals. The two cells share source draws. CK1 is a post hoc diagnostic and "
        "its confirmation gate is NOT_MET. Right: each point is one frozen view of world 101 and "
        "initialization 0 at its attained HOLD risk. Views share the HOLD and ALT bases. Equal "
        "nominal alpha does not equate risks. xN marks N coincident points."),
    TEMP_INNOV: (
        "Each point is one frozen view of world 101 and initialization 0 under one predeclared "
        "rule or filter, at its attained HOLD risk on the AR null. Points of a panel share bases "
        "and no frontier is fitted. SOURCE_KNOWN rules are told the condition, COMPOSITE is not. "
        "RAW_ORACLE is given the true AR coefficient. The two shifts are not matched in "
        "information. Dotted lines mark nominal alpha. xN marks N coincident points.")}


@dataclass(frozen=True)
class Spec:
    """One source: producer columns, retained keys by record, fixed identity and notes."""
    group: str
    path: str
    columns: tuple
    keys: dict
    expected: dict
    measured: dict
    fixed: dict
    notes: dict

    @property
    def names(self):
        """Relevant columns that the producer declares, all of which the file must have."""
        return [name for name in RELEVANT if name in self.columns]


def _ck1_specs():
    renamed = {"mode": "checkpoint", "reference_mode": "reference_checkpoint"}
    columns = tuple(renamed.get(name, name) for name in a1.HELDOUT_COLUMNS)
    world = e0.PRIMARY.world_id
    notes = {"evidence_status": f"WORLD_{world}_POST_HOC_DIAGNOSTIC",
             "confirmation_gate": NOT_MET, "support": f"ONE_WORLD_{world}",
             "annotated_readout": "MEAN"}
    return [Spec(
        CK1, f"{CK1_DIR}/CK1_HELDOUT_{label}.csv", columns,
        {ARM: ("checkpoint", "arm"), CONTRAST: ("reference_checkpoint", "reference_arm")},
        {ARM: [FINAL_JEPA, *CK1_REFERENCES], CONTRAST: list(CK1_REFERENCES)},
        {CONTRAST: ("delta",)}, {"cell": cell, "world_id": world}, notes)
        for label, cell in (("LINEAR", LINEAR_SHARED), ("NONLINEAR", NONLINEAR_SHARED))]


def _core_spec():
    levels = list(product(l05.SCENARIOS, PROTOCOL.alphas))
    pairs = [(pair.minuend, pair.subtrahend) for pair in PROTOCOL.contrasts]
    return Spec(
        CORE, "results/dec26_l4_core/synthesis.csv", l05.SYNTHESIS_COLUMNS,
        {ARM: ("scenario", "alpha", "arm"),
         CONTRAST: ("scenario", "alpha", "arm", "reference_arm")},
        {ARM: [(*level, arm) for level, arm in product(levels, l05.SIDES)],
         CONTRAST: [(*level, *pair) for level, pair in product(levels, pairs)]},
        {ARM: l05.ARM_VALUES, CONTRAST: l05.PAIR_VALUES}, {},
        {"support": "SEE_UNITS_USED", "range_semantics": "BETWEEN_WORLD_MIN_MAX_NOT_AN_INTERVAL"})


def _frozen_spec(group, module, directory, fields, pair_fields, arms, pairs):
    """Spec of one run on the frozen views; its contrast keys get every metric of their role."""
    role, plan = pair_fields.index("role"), module.FINAL
    return Spec(
        group, f"results/{directory}/W101_LINEAR.csv", module.COLUMNS,
        {ARM: fields, CONTRAST: (*pair_fields, "metric")},
        {ARM: arms, CONTRAST: [(*pair, metric) for pair in pairs
                               for metric in r0.METRICS[pair[role]]]},
        {CONTRAST: ("delta",)},
        {"scope": plan.scope, "data_world_id": plan.world_id, "alpha": module.ALPHA},
        {"support": f"ONE_WORLD_{plan.world_id}_ONE_INIT_{module.PRIMARY.init_id}"})


def _sources():
    """Specs of the seven inputs, with row keys built from the producer definitions."""
    finals = [(bank, role, kind, name) for ((role, kind, _), bank), name
              in product(risk.FINALS, STRATA)]
    fields = "arm", "bank", "role", "target_kind", "condition"
    risk_spec = _frozen_spec(
        RISK, risk, "dec26_l4_risk", fields, ("reference_arm", *fields),
        [(arm, *final) for arm, final in product(VIEW_MARKERS, finals)],
        [(right[1], left[1], *final) for (left, right), final in product(risk.PAIRS, finals)])
    fields, rules = ("arm", "rule", "condition", "role"), tuple(temp.RULES)
    temp_spec = _frozen_spec(
        TEMP, temp, "dec26_l4_temp", fields, fields,
        list(product(VIEWS, rules, temp.CONDITIONS, temp.FINALS)),
        list(product(VIEWS, rules[1:], temp.CONDITIONS, temp.FINALS)))
    fields, filters = ("arm", "filter", "role", "cohort"), tuple(innov.FILTERS)
    innov_spec = _frozen_spec(
        INNOV, innov, "dec26_l4_innov", fields, fields,
        [(*key, *final) for *key, final in product(VIEWS, filters, innov.FINALS)],
        [(*key, *final) for *key, final in product(VIEWS, filters[1:], innov.FINALS)])
    return (*_ck1_specs(), _core_spec(), risk_spec, temp_spec, innov_spec, _label_spec())


def _label_spec():
    tasks, seen = [str(number) for number in range(l11.PRIMARY.n_tasks)], l11.OBSERVED_X
    budgets, latent, pilot = l11.PRIMARY.budgets, l11.PRIVILEGED_LATENT, PROTOCOL.pilot
    benchmark = ("family", "task", "access", "truth_access")
    records = (l11.HEAD, l11.BAYES_RISK, l11.PAIRED_REGRET)
    return Spec(
        LABELS, "results/dec26_l4_sample_efficiency/W101_LINEAR.csv", l11.COLUMNS,
        {l11.HEAD: ("readout", "arm", "train_labels", *benchmark),
         l11.BAYES_RISK: benchmark, l11.PAIRED_REGRET: benchmark},
        {l11.HEAD: [(*owner, *key, l11.HEAD_ACCESS, seen) for owner, *key in product(
            l11.OWNERS, budgets, l11.FAMILIES, (*tasks, l11.AVERAGE))],
         l11.BAYES_RISK: [
             *((family, task, seen, seen) for family, task in product(l11.FAMILIES, tasks)),
             *((l11.SHARED, task, latent, latent) for task in tasks)],
         l11.PAIRED_REGRET: [(l11.SHARED, task, seen, latent) for task in tasks]},
        dict.fromkeys(records, l11.MEASURES),
        {"scope": l03.PILOT_MECHANISTIC, "cell": LINEAR_SHARED, "world_id": pilot.world_id,
         "init_id": pilot.init_id},
        {"support": f"ONE_WORLD_{pilot.world_id}_ONE_INIT_{pilot.init_id}"})


SOURCES = _sources()
COLUMNS = (*LINEAGE, *NOTES, *(
    name for name in RELEVANT if any(name in spec.columns for spec in SOURCES)))


def _ck1_rows(table):
    """Three arms and the two LOSS contrasts of final-epoch JEPA in the one declared setting."""
    located = np.isclose(table["alpha"], ALPHA, rtol=0.0, atol=TOLERANCE)
    located &= np.isclose(table["kl_alt_null"], KL, rtol=0.0, atol=TOLERANCE)
    for name, value in (("bank", SECOND_MOMENT_BANK), ("target_kind", COVARIANCE),
                        ("stratum", PRIVATE_SCALE_X2), ("role", ALT)):
        located &= (table[name] == value).to_numpy()
    names = ["record", "metric", "checkpoint", "arm", "reference_checkpoint", "reference_arm"]
    chosen = [
        (record == ARM and left in (FINAL_JEPA, *CK1_REFERENCES))
        or (record == CONTRAST and metric == r0.LOSS and left == FINAL_JEPA
            and right in CK1_REFERENCES)
        for record, metric, *sides in table[names].itertuples(index=False, name=None)
        for left, right in [(tuple(sides[:2]), tuple(sides[2:]))]]
    return table[located & np.array(chosen, dtype=bool)]


def _reason(row, where):
    """Why an ALT row cannot be plotted, or None; values that do not fit its status raise."""
    if row["record"] == CONTRAST:
        return figures._paired(
            row, row["se"], row["lo95"], row["hi95"], row["interval"], where)["reason"]
    status, attained, loss = row["status"], row["hold_risk"], row["mean_loss"]
    measured = pd.notna([loss, row["useful_recall"]])
    if status != COMPLETE:
        if not isinstance(status, str) or measured.any():
            raise ValueError(f"{where}: status {status!r} does not fit the measurements")
        return status
    if pd.isna(attained) or not measured.all():
        if any(row.get(name, 0) > 0 for name in ("n_invalid", "hold_n_invalid")):
            return INVALID_PATHS
        raise ValueError(f"{where}: a {COMPLETE} row has no measurements")
    if not (0.0 <= attained <= 1.0 and 0.0 < loss <= LOSS_CAP):
        raise ValueError(f"{where}: HOLD risk {attained} or loss {loss} is out of range")
    figures._rate(row["n_useful"], row["n_base"], row["useful_recall"], where)
    figures._rate(row["n_prealarm"], row["n_base"], row["prealarm_rate"], where)
    counts = row.get("hold_n_alarm"), row.get("hold_n_base")
    if pd.notna(list(counts)).all():
        figures._rate(*counts, attained, where)
    return None


def _check_values(path, rows, spec):
    """Raise for infinite values, and for measurements that do not fit the status of a row."""
    numbers = rows[spec.names].select_dtypes("number").to_numpy(dtype=float)
    if np.isinf(numbers).any():
        raise ValueError(f"{path} has an infinite value")
    usable = rows["evidence"] != l05.UNAVAILABLE if spec.group == CORE else (
        rows["status"] == COMPLETE)
    for record, names in spec.measured.items():
        chosen = rows["record"] == record
        found, complete = rows.loc[chosen, list(names)].notna(), usable[chosen]
        wrong = np.where(complete, ~found.all(axis=1), found.any(axis=1))
        if wrong.any():
            line = found.index[wrong][0] + 2
            raise ValueError(f"{path} line {line}: {record} values do not fit the row status")
    if spec.group in (CORE, LABELS):
        return
    for index, row in rows[rows["role"] == ALT].iterrows():
        if row["record"] == ARM or spec.group == CK1:
            _reason(row, f"{path} line {index + 2}")


def load_source(root, spec):
    """(spec, SHA-256, retained rows) of one verified input, indexed by source row."""
    path = Path(root) / spec.path
    data = path.read_bytes()
    lines = data.splitlines()
    header = next(csv.reader([lines[0].decode()])) if lines else []
    missing = [name for name in spec.names if name not in header]
    repeated = [name for name, n in Counter(header).items() if n > 1]
    if missing or repeated:
        raise ValueError(f"{path} columns: missing {missing}, repeated {repeated}")
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip", low_memory=False)
    if len(table) + 1 != len(lines):
        raise ValueError(f"{path} does not have one line per row")
    text = [name for name in NUMERIC if name in spec.names
            and not pd.api.types.is_numeric_dtype(table[name])]
    if text:
        raise ValueError(f"{path} columns {text} are not numeric")
    rows = _ck1_rows(table) if spec.group == CK1 else table[table["record"].isin(list(spec.keys))]
    figures._check_keys(path, rows, spec)
    for name, value in spec.fixed.items():
        if set(rows[name]) != {value}:
            raise ValueError(f"{path} {name} is {set(rows[name])}, expected {value!r}")
    _check_values(path, rows, spec)
    if spec.group == CK1:
        increase = rows.loc[rows["reference_checkpoint"] == ck1.SELECTED, "delta"]
        if not (increase > 0.0).all():
            raise ValueError(f"{path} contradicts the recorded gate {NOT_MET}: {list(increase)}")
    return spec, e0._sha256(data), rows


def _notes(spec, row):
    """Annotations of one row; they add to the source values and never replace one."""
    notes = dict(spec.notes)
    if spec.group == CORE:
        for prefix in ("", "reference_"):
            arm = row[f"{prefix}arm"]
            if pd.notna(arm):
                protocol = ck1.FINAL_EPOCH if arm in TRAINED else NOT_APPLICABLE
                notes[f"{prefix}checkpoint_protocol"] = protocol
    elif spec.group == LABELS:
        notes["access_class"] = ACCESS[row["record"], row["truth_access"]]
    elif spec.group == INNOV and row["filter"] == innov.RAW_ORACLE:
        notes["access_class"] = KNOWN_AR
    return notes


def evidence_rows(loaded):
    """One projected row per retained source row, with its origin and annotations."""
    for spec, digest, rows in loaded:
        for index, row in zip(rows.index, rows[spec.names].to_dict("records")):
            yield {"source_group": spec.group, "source_path": spec.path, "source_sha256": digest,
                   "source_line": index + 2, **_notes(spec, row), **row}


def read_evidence(path):
    """Emitted evidence as the figures use it."""
    evidence = pd.read_csv(path, float_precision="round_trip", low_memory=False)
    if tuple(evidence.columns) != COLUMNS:
        raise ValueError(f"{path} does not have the columns of an L25 {EVIDENCE}")
    return evidence


def _pick(table, **values):
    for name, value in values.items():
        table = table[table[name] == value]
    return table


def _omission_note(ax, omitted, n):
    """Write how many rows of one panel have no point, and return the count for metadata."""
    reasons = "".join(f"\n{reason}: {count}" for reason, count in omitted.items())
    ax.text(0.01, 0.01, f"omitted {sum(omitted.values())} of {n}{reasons}", va="bottom",
            transform=ax.transAxes, fontsize=6)
    return {"rows": n, "omitted": dict(omitted)}


def _draw_points(ax, panel, column, markers):
    """Attained HOLD risk against ALT capped loss of every measured row of one panel."""
    omitted, places = Counter(), Counter()
    for index, row in panel.iterrows():
        reason = _reason(row, f"{EVIDENCE} line {index + 2}")
        if reason is not None:
            omitted[reason] += 1
            continue
        place = row["hold_risk"], row["mean_loss"]
        places[place] += 1
        ax.plot(*place, linestyle="none", marker=markers[row[column]], markersize=7,
                fillstyle="none", color=figures.COLORS[row["arm"]], gid=f"evidence:{index + 2}")
    for place, n in places.items():
        if n > 1:
            ax.annotate(f"x{n}", place, xytext=(5, 5), textcoords="offset points", fontsize=6)
    return _omission_note(ax, omitted, len(panel))


def _draw_ck1(ax, panel):
    """Both paired loss contrasts of final-epoch JEPA in each cell, with their saved intervals."""
    omitted = Counter()
    for index, row in panel.iterrows():
        reason = _reason(row, f"{EVIDENCE} line {index + 2}")
        if reason is not None:
            omitted[reason] += 1
            continue
        reference, delta = (row["reference_checkpoint"], row["reference_arm"]), row["delta"]
        place = e0.CELLS.index(row["cell"]) + 0.3 * CK1_REFERENCES.index(reference) - 0.15
        drawn = ax.errorbar(
            place, delta, yerr=figures._bars(delta, row["lo95"], row["hi95"]), capsize=3,
            linestyle="none", marker="os"[CK1_REFERENCES.index(reference)], markersize=6,
            color=figures.COLORS[row["reference_arm"]])
        drawn[0].set_gid(f"evidence:{index + 2}")
        ax.annotate(f"{delta:+.2f}\nn={row['n_pairs']:g}", (place, delta), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=7)
    ax.axhline(0.0, color="0.5", linewidth=0.8, zorder=0)
    ax.set_xlim(-0.5, len(e0.CELLS) - 0.3)
    ax.set_xticks(range(len(e0.CELLS)))
    ax.set_xticklabels(e0.CELLS)
    ax.tick_params(labelsize=7)
    ax.set_ylabel("Paired capped ALT loss difference (ticks)\nJEPA FINAL_EPOCH minus reference, "
                  "positive is worse", fontsize=7)
    ax.set_title(f"CK1, world 0 diagnostic, MEAN readout\nconfirmation gate {NOT_MET}", fontsize=8)
    handles = [_key(f"reference {arm} {label}", marker, figures.COLORS[arm], "full")
               for (label, arm), marker in zip(CK1_REFERENCES, "os")]
    ax.legend(handles=handles, fontsize=7, loc="best", frameon=False)
    return _omission_note(ax, omitted, len(panel))


def _key(label, marker="o", color="0.3", fill="none"):
    return Line2D([], [], color=color, marker=marker, linestyle="none", fillstyle=fill,
                  label=label)


def _legend(fig, x, y, title, handles, columns=1):
    fig.legend(handles=handles, title=title, ncol=columns, loc="upper left",
               bbox_to_anchor=(x, y), fontsize=7, title_fontsize=7, frameon=False)


def _risk_axis(ax, title):
    ax.axvline(ALPHA, color="0.75", linestyle=":", linewidth=0.8, zorder=0)
    ax.set_title(title, fontsize=8)
    ax.set_xlabel("Attained HOLD risk (fraction of null paths)", fontsize=7)
    ax.set_ylabel("Capped ALT loss (ticks, lower is better)", fontsize=7)
    ax.tick_params(labelsize=7)


def draw_ck1_risk(evidence):
    """CK1 contrasts beside the four L4-RISK panels; returns the figure and panel counts."""
    fig = Figure(figsize=(12.0, 7.4))
    FigureCanvasAgg(fig)
    grid = fig.add_gridspec(2, 3, left=0.07, right=0.985, top=0.93, bottom=0.25, wspace=0.28,
                            hspace=0.42, width_ratios=(1.25, 1.0, 1.0))
    contrasts = _pick(evidence, source_group=CK1, record=CONTRAST)
    counts, shared = {CK1: _draw_ck1(fig.add_subplot(grid[:, 0]), contrasts)}, None
    arms = _pick(evidence, source_group=RISK, record=ARM, role=ALT)
    for (i, (kind, bank)), (j, name) in product(
            enumerate(risk.BANK_OF.items()), enumerate(STRATA)):
        ax = fig.add_subplot(grid[i, j + 1], sharex=shared, sharey=shared)
        shared = shared or ax
        panel = _pick(arms, target_kind=kind, bank=bank, condition=name)
        counts[f"{RISK} {kind} {name}"] = _draw_points(ax, panel, "arm", VIEW_MARKERS)
        _risk_axis(ax, f"L4-RISK, {kind} target, {name}\n{bank}")
    _legend(fig, 0.42, 0.19, f"L4-RISK view, width {risk.WIDTH}", [
        _key(arm, marker, figures.COLORS[arm]) for arm, marker in VIEW_MARKERS.items()], 4)
    return fig, counts


def draw_temp_innov(evidence):
    """Every L4-TEMP rule on the AR source beside every L4-INNOV filter under both shifts."""
    fig = Figure(figsize=(13.0, 6.6))
    FigureCanvasAgg(fig)
    axes = fig.subplots(1, 3, sharey=True)
    fig.subplots_adjust(left=0.05, right=0.985, top=0.92, bottom=0.37, wspace=0.12)
    arms = _pick(evidence, record=ARM, role=ALT)
    filtered = _pick(arms, source_group=INNOV)
    panels = [(f"L4-TEMP, AR source, {temp.RAW_FIXED} step", "rule", RULE_MARKERS,
               _pick(arms, source_group=TEMP, condition=l18.AR))]
    panels += [(f"L4-INNOV, {cohort}", "filter", FILTER_MARKERS, _pick(filtered, cohort=cohort))
               for cohort in (innov.OBSERVED_STEP, innov.INNOVATION_SHIFT)]
    counts = {}
    for ax, (title, column, markers, panel) in zip(axes, panels):
        counts[title] = _draw_points(ax, panel, column, markers)
        _risk_axis(ax, title)
        ax.set_xscale("symlog", linthresh=max(figures.ALPHAS))
        ax.set_xlim(-0.003, 1.1)
        ax.set_xticks(figures.RISK_TICKS)
        ax.set_xticklabels([f"{tick:g}" for tick in figures.RISK_TICKS])
        ax.xaxis.set_minor_locator(NullLocator())
    _legend(fig, 0.05, 0.28, f"Color: view, width {temp.WIDTH}", [
        _key(arm, "o", figures.COLORS[arm]) for arm in VIEWS])
    _legend(fig, 0.27, 0.28, "L4-TEMP marker: rule (class)", [
        _key(f"{name} ({temp.RULES[name].rule_class})", marker)
        for name, marker in RULE_MARKERS.items()])
    _legend(fig, 0.62, 0.28, "L4-INNOV marker: filter (class)", [
        _key(f"{name} ({innov.FILTERS[name].filter_class})", marker)
        for name, marker in FILTER_MARKERS.items()])
    return fig, counts


FIGURES = {CK1_RISK: draw_ck1_risk, TEMP_INNOV: draw_temp_innov}


def publish(root, output):
    """Verify the inputs and publish every file in one new directory; returns the metadata."""
    with l05._publish(output) as (staged, metadata):
        loaded = [load_source(root, spec) for spec in SOURCES]
        table = pd.DataFrame(list(evidence_rows(loaded)), columns=list(COLUMNS))
        save_fair_csv(table, staged / EVIDENCE)
        evidence, counts = read_evidence(staged / EVIDENCE), {}
        for name, draw in FIGURES.items():
            fig, counts[name] = draw(evidence)
            fig.text(0.04, 0.012, textwrap.fill(CAPTIONS[name], 190), fontsize=7, va="bottom")
            fig.savefig(staged / f"{name}.png", dpi=150,
                        metadata={"Title": name, "Description": CAPTIONS[name]})
            fig.savefig(staged / f"{name}.pdf", metadata={
                "Title": name, "Subject": CAPTIONS[name], "CreationDate": None})
        metadata.update(
            panels=counts, rows=len(evidence), sources=[
                {"group": spec.group, "path": spec.path, "sha256": digest, "rows": len(rows)}
                for spec, digest, rows in loaded])
    return metadata


def main(argv=None):
    """Publish the evidence and figures and return the process exit status."""
    parser = argparse.ArgumentParser(description="L25 article evidence matrix and figures")
    parser.add_argument("--output-dir", type=Path, required=True, help="new directory")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                        help="directory that holds results/, by default this repository")
    args = parser.parse_args(argv)
    metadata = publish(args.root, args.output_dir)
    for name, digest in metadata["files"].items():
        print(f"{args.output_dir / name} sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

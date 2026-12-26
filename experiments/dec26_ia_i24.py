"""I24 evidence matrix and descriptive risk-power figures, read from six published IA aggregate folders only.

Reading limits:
- Nothing is simulated, pooled or interpolated; a row is one stored OUTCOMES row beside the HOLD row of its own key.
- Nondominance flags describe observed points within one group; they select no arm and show no matched risk.
- Intervals are pointwise. Table paths are relative to --results and line numbers count the header as line 1.
"""
import argparse
import math
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from experiments.ia_day_figures import (
    COUNTS, LOSS, LOSS_LABEL, RISK_LABEL, check_hold, guides, handle, mark, ordered, require)
from experiments.pca_info_direction_figures import finish
from jepadrift.pipelines import save_fair_csv

THRESHOLD, INTERVAL = 25.0, ("estimate", "lower", "upper")
COUNTED = ("events", "n", *INTERVAL)


def fields(stems, parts=INTERVAL):
    """Column names of every part of every stem."""
    return [f"{stem}_{part}" for stem in stems for part in parts]


def same(*names):
    """Mapping of columns that keep their source name."""
    return {name: name for name in names}


def prefixed(side, *names):
    """Mapping of columns that describe one evaluation cohort to names that carry it."""
    return {name: f"{side}_{name}" for name in names}


DELAY, RECALL, EARLY = "mean_delay_given_useful", fields(["useful_recall"]), fields(["early_share"])
FIRST_HITS = dict(zip(COUNTS, (*COUNTS[:3], "count_missed")))
RISKS = {"events": "hold_events", "n_hold": "hold_n", "risk": "hold_risk", "wilson_lower": "hold_wilson_lower",
         "wilson_upper": "hold_wilson_upper"}
HOLD = {**RISKS, **{name: f"hold_{out}" for name, out in FIRST_HITS.items()}}
ALT = {**same("n_base", "n_paths"), **FIRST_HITS, **same(*RECALL, *LOSS, *EARLY, DELAY)}
WORST = {"max_stratum_risk": "max_stratum_hold_risk"}
FIXED_PAIRS = {"cutoff": "cutoff", **RISKS}
GRID_PAIRS = {**same("cutoff", "attainable"), **WORST,
              **{name: RISKS[name] for name in ("risk", "wilson_lower", "wilson_upper")}}
PREALARM = dict(zip(fields(["prealarm"]), EARLY))
SPELLING = {"count_missed": "count_absent", "threshold": "cutoff"}
FIXED_NAMES = ({**dict(zip(fields(["observed_risk"], COUNTED), RISKS)), **SPELLING},
               {**dict(zip(fields(["hold_risk"], COUNTED), RISKS.values())), **SPELLING, **PREALARM})
COHORT, COVERAGE = ("cohort", "planned_bases", "actual_bases"), ("ball_coverage", "projection_coverage")
READS = ("evidence_class", "reference_vectors_distinct", "reference_vector_path_reads")
GRID_KEYS = {"background": "law", **same("stratum", "arm", "nominal_alpha")}
FLAGS = {"covariance_state": "representation", **same("access", "privileged", "deployable")}
SIGNAL = same("declared_j", "j_meaning")
CAL_LABELS = dict(monitor="FIRST_HIT_OF_ARM_STATISTIC",
                  risk_caveat="POINTWISE_CONDITIONAL_ON_FROZEN_CAL_CUTOFF_NOT_MATCHED_RISK",
                  paired_scope="POINTWISE_PAIRED_INTERVALS_AT_COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK")
PILOT_LABELS = dict(CAL_LABELS, evidence_status="HISTORICAL_SYNTHETIC_PILOT", target="STRONG_SPARSE_RAW_FIXED",
                    calibration="CAL256_STRICT_COMPOSITE_KNOWN_BACKGROUND_MAX_OF_CLEAN_AND_QUARTER_X2")
FIXED_LABELS = dict(monitor="FIRST_HIT_OF_ARM_STATISTIC", calibration="ANALYTIC_FIXED_THRESHOLD_WITHOUT_CAL",
                    paired_scope="POINTWISE_PAIRED_INTERVALS_AT_COMMON_FIXED_THRESHOLD_NOT_MATCHED_RISK")
GRID = dict(keys=GRID_KEYS, each={}, equal=GRID_PAIRS, shared=FLAGS, hold=WORST, alt=SIGNAL, absent=(),
            renames=({}, {}), primary=False, hold_only=0)
FIXED = dict(each={}, equal=FIXED_PAIRS, absent=(), renames=FIXED_NAMES, primary=True, hold_only=0)
STUDIES = {
    "I02": dict(GRID, folder="i02_diagonal_k20", rows=72, labels=PILOT_LABELS),
    "IA-RISK": dict(
        GRID, folder="ia_risk_final_k20", rows=24,
        shared={**FLAGS, **same("alpha_role", "source_access", "stratum_access")},
        hold={**WORST, **prefixed("hold", *COHORT)},
        alt={**SIGNAL, **same("target", "j_covariance"), **prefixed("alt", *COHORT)},
        labels=dict(CAL_LABELS, evidence_status="PROSPECTIVE_SYNTHETIC_FINALIST",
                    calibration="CAL_NULL2048_STRICT_COMPOSITE_WITHIN_SOURCE_OVER_TWO_STRATA")),
    "IA-SCHUR": dict(
        GRID, folder="ia_schur_final_k20", rows=144, each=same("target"), absent=("n_hold",),
        keys={"source": "law", **same("stratum", "arm", "nominal_alpha")},
        shared={"channel": "representation", **same("components", "alpha_role")},
        hold={**WORST, "target": "hold_target", **prefixed("hold", *COHORT)},
        alt={**same("clean_daily_j", "hold_useful_window_share"), **prefixed("alt", *COHORT[:2])},
        renames=({}, {"actual_bases": "n_base", **PREALARM}),
        labels=dict(CAL_LABELS, evidence_status="PROSPECTIVE_SYNTHETIC_COVARIANCE_STEP_BOUNDARY",
                    calibration="CAL_NULL2048_STRICT_COMPOSITE_OVER_FOUR_SCHEDULES_AFTER_ARM_MAXIMUM")),
    "I19": dict(
        GRID, folder="i19_short_episodes_k20", rows=54, each=same("duration"), absent=(DELAY, *EARLY),
        hold={**WORST, **prefixed("hold", "source", "role")},
        alt={**SIGNAL, **prefixed("alt", "source", "role"),
             **same("last_shift_day", "hold_window_rate", "count_useful_by_offset", "count_useful_after_offset",
                    *fields(["detected_by_offset"]))},
        labels=PILOT_LABELS),
    "IA-CENTER": dict(
        FIXED, folder="ia_center_final_k20", rows=4, keys=same("arm", "reading"),
        shared=same("reading_role", "access", "correction", "multiplier", "guarantee", "bound_given_covered_fit",
                    "bound_unconditional"),
        hold=prefixed("hold", *fields(("observed_risk_given_ball_covered", "observed_risk_given_projection_covered",
                                       *COVERAGE), COUNTED)),
        alt=prefixed("alt", "ball_covered_n_base", "projection_covered_n_base", *fields(COVERAGE, COUNTED),
                     *fields(("capped_loss_given_ball_covered", "useful_recall_given_ball_covered",
                              "capped_loss_given_projection_covered", "useful_recall_given_projection_covered"))),
        labels=dict(FIXED_LABELS, evidence_status="PROSPECTIVE_SYNTHETIC_FIXED_DIRECTION", law="GAUSSIAN_IID",
                    target="FIXED_DIRECTION_LOCATION", representation="FIXED_DIRECTION",
                    risk_caveat="POINTWISE_OVER_FIT_DRAWS_BOUND_NEEDS_THE_STATED_GUARANTEE")),
    "IA-PAIR": dict(
        FIXED, folder="ia_pair_final_k20", rows=6, hold_only=1,
        keys={"population": "source_condition", **same("arm", "reading")},
        shared=same("reading_role", "access", "correction", "multiplier", "guarantee", "failed_assumptions",
                    "bound_unconditional", "fit_vectors_per_base", "reference_vectors_per_path"),
        hold=prefixed("hold", "n_base", "n_paths", *READS), alt=prefixed("alt", *READS),
        labels=dict(FIXED_LABELS, evidence_status="PROSPECTIVE_SYNTHETIC_REFERENCE_CONTROL", law="IID",
                    target="LOCATION", representation="ARM_DEFINED_REFERENCE",
                    risk_caveat="POINTWISE_GUARANTEE_NEEDS_IID_DATA_AND_NO_FAILED_ASSUMPTION"))}
CORE = (
    "study", "evidence_status", "row_type", "law", "target", "stratum", "source_condition", "duration", "arm",
    "reading", "representation", "components", "monitor", "access", "access_class", "privileged", "deployable",
    "calibration", "alpha_role", "nominal_alpha", "cutoff", "analytic_threshold", "attainment", *HOLD.values(),
    "max_stratum_hold_risk", "risk_caveat", *ALT.values(), "frontier_risk_recall", "frontier_risk_loss", "row_key",
    "outcome_table", "outcome_line", "hold_table", "hold_line", "paired_table", "paired_scope")
GROUP = ("study", "law", "target", "stratum", "duration", "calibration", "access_class")
ENDPOINTS = ((RECALL, "Base-averaged useful recall (probability)"), (LOSS, LOSS_LABEL))
STYLES = (("#0072B2", "o"), ("#D55E00", "s"), ("#009E73", "^"))


def read(path, spec, side):
    """{key: record} of HOLD (side 0) or OUTCOMES (side 1) with file line numbers; keys must be defined and unique."""
    keys = (*spec["keys"], *(spec["each"] if side else ()))
    columns = (*ALT, *spec["alt"], *spec["equal"].values()) if side else (*HOLD, *spec["hold"], *spec["equal"])
    table = pd.read_csv(path, float_precision="round_trip", keep_default_na=False, na_values=["NaN", ""])
    table = table.rename(columns=spec["renames"][side]).assign(source_line=range(2, len(table) + 2))
    missing = [name for name in (*keys, *spec["shared"], *columns)
               if name not in table.columns and name not in spec["absent"]]
    require(not missing, f"{path}: missing columns {missing}")
    if spec["primary"]:
        table = table[table["reading_role"] == "PRIMARY"]
    identity = table[list(keys)]
    require(not identity.isna().to_numpy().any(), f"{path}: undefined keys")
    require(not identity.duplicated().any(), f"{path}: duplicate keys")
    return {tuple(record[name] for name in keys): record for record in table.to_dict("records")}


def check_alt(rows, path):
    """Both signs of every base must be counted; an interval must hold its estimate or be missing as a whole."""
    for key, row in rows.items():
        spans = [[row[name] for name in names] for names in (RECALL, LOSS)]
        valid = (row["n_paths"] == 2 * row["n_base"] > 0 and sum(row[name] for name in COUNTS) == row["n_paths"]
                 and all(ordered(*span) or all(map(math.isnan, span)) for span in spans))
        require(valid, f"{path}: signed paths, first hits or intervals are invalid at {key}")


def window_risk(null, row, path):
    """Stored HOLD risk of the window that matches one episode duration."""
    names = fields([f"window_{row['duration']:g}"], ("events", "rate", "wilson_lower", "wilson_upper"))
    events, rate, lower, upper = (null.get(name, math.nan) for name in names)
    valid = rate == row["hold_window_rate"] == events / null["n_hold"] and ordered(rate, lower, upper)
    require(valid, f"{path}: window risk disagrees with HOLD at duration {row['duration']}")
    return dict(hold_window_events=events, hold_window_wilson_lower=lower, hold_window_wilson_upper=upper)


def access_class(null):
    """Access class from the source flags; a table without flags is labelled rather than guessed."""
    if "privileged" not in null:
        return "NOT_FLAGGED_IN_SOURCE"
    require(all(isinstance(null[name], bool) for name in ("privileged", "deployable")), "undefined access flags")
    return "PRIVILEGED" if null["privileged"] else "DEPLOYABLE" if null["deployable"] else "NOT_DEPLOYABLE"


def compose(study, null, row=None):
    """One normalized row; without an outcome its target and every ALT field stay missing."""
    spec = STUDIES[study]
    folder, keys, source = spec["folder"], spec["keys"], null
    record = {**dict.fromkeys(CORE, math.nan), **spec["labels"], "study": study}
    record.update({out: null[name] for name, out in {**keys, **HOLD, **spec["shared"], **spec["hold"]}.items()})
    if spec["primary"]:
        record.update(analytic_threshold=null["cutoff"], attainment="FIXED_THRESHOLD")
    else:
        record.update(cutoff=null["cutoff"], attainment="ATTAINED" if null["attainable"] else "CUTOFF_UNATTAINABLE")
    if row is None:
        record.update(row_type="HOLD_ONLY_FAILURE_CONTROL", target=math.nan)
    else:
        keys, source = {**keys, **spec["each"]}, row
        record.update({out: row[name] for name, out in {**ALT, **spec["each"], **spec["alt"]}.items()
                       if name not in spec["absent"]})
        record.update(row_type="HOLD_AND_ALT", outcome_table=f"{folder}/OUTCOMES.csv", outcome_line=row["source_line"])
    record.update(access_class=access_class(null), row_key=";".join(f"{name}={source[name]}" for name in keys),
                  hold_table=f"{folder}/HOLD.csv", hold_line=null["source_line"], paired_table=f"{folder}/PAIRED.csv")
    return record


def evidence(root, study):
    """Every OUTCOMES row of one study beside its one HOLD row, then its declared HOLD-only control, if any."""
    spec = STUDIES[study]
    hold_path, alt_path, paired_path = (root / spec["folder"] / f"{name}.csv"
                                        for name in ("HOLD", "OUTCOMES", "PAIRED"))
    require(paired_path.is_file(), f"{paired_path}: paired table missing")
    hold, alt = read(hold_path, spec, 0), read(alt_path, spec, 1)
    for null in hold.values():
        null.setdefault("n_hold", sum(null[name] for name in COUNTS))
        null.setdefault("attainable", True)
        require(null["cutoff"] == THRESHOLD or not spec["primary"], f"{hold_path}: threshold is not {THRESHOLD:g}")
        require("target" not in spec["hold"] or null["target"] == "NO_SHIFT", f"{hold_path}: target is not NO_SHIFT")
    check_hold(hold, hold_path)
    check_alt(alt, alt_path)
    require(len(alt) == spec["rows"], f"{alt_path}: expected {spec['rows']} rows, got {len(alt)}")
    owners = {key: key[:len(spec["keys"])] for key in alt}
    lost = [key for key, owner in owners.items() if owner not in hold]
    require(not lost, f"{alt_path}: no HOLD row for {lost}")
    spare = [key for key in hold if key not in owners.values()]
    require(len(spare) == spec["hold_only"], f"{hold_path}: {len(spare)} HOLD rows without an outcome")
    pairs, rows = {**spec["equal"], **same(*spec["shared"])}, []
    for key, row in alt.items():
        null = hold[owners[key]]
        wrong = [name for name, other in pairs.items()
                 if null[name] != row[other] and not (pd.isna(null[name]) and pd.isna(row[other]))]
        require(not wrong, f"{alt_path}: HOLD and OUTCOMES disagree on {wrong} at {key}")
        rows.append(compose(study, null, row))
        if "duration" in spec["each"]:
            rows[-1].update(window_risk(null, row, alt_path))
    return rows + [compose(study, hold[key]) for key in spare]


def frontier(table, endpoint, sign):
    """Nondominance of attained risk against one endpoint within GROUP; sign is 1 if larger is better, else -1."""
    flags = pd.Series("UNAVAILABLE", index=table.index)
    usable = (table["attainment"] == "ATTAINED") & table[["hold_risk", endpoint]].notna().all(axis=1)
    for _, group in table[usable].groupby(list(GROUP), dropna=False):
        risk, gain = group["hold_risk"].to_numpy(), sign * group[endpoint].to_numpy()
        no_worse = (risk[:, None] <= risk) & (gain[:, None] >= gain)
        better = (risk[:, None] < risk) | (gain[:, None] > gain)
        flags.loc[group.index] = np.where((no_worse & better).any(axis=0), "DOMINATED", "NONDOMINATED")
    return flags


def build(root):
    """Evidence matrix of the whole roster with separate recall and loss nondominance flags."""
    table = pd.DataFrame([row for study in STUDIES for row in evidence(root, study)])
    table["frontier_risk_recall"] = frontier(table, RECALL[0], 1)
    table["frontier_risk_loss"] = frontier(table, LOSS[0], -1)
    return table


def risk_power_figure(rows, title):
    """Attained HOLD risk against useful recall above and capped loss below, one column per law and schedule."""
    arms, laws = (list(rows[name].drop_duplicates()) for name in ("arm", "law"))
    levels, styles = sorted(rows["nominal_alpha"].unique()), dict(zip(arms, STYLES))
    panels = sorted(rows[["law", "stratum"]].drop_duplicates().itertuples(index=False, name=None),
                    key=lambda panel: (laws.index(panel[0]), panel[1] != "CLEAN"))
    complete = (len(arms) == len(STYLES) and len(levels) == 2 and len(rows) == len(panels) * len(arms) * len(levels)
                and all((law, "CLEAN") in panels for law in laws))
    require(complete, f"{title}: need three arms at two nominal levels in every panel, CLEAN included; got {arms}")
    figure = Figure(figsize=(3.4 * len(panels) + 2.8, 7.4), layout="constrained")
    axes = figure.subplots(len(ENDPOINTS), len(panels), sharex=True, sharey="row", squeeze=False)
    for ((value, *interval), label), line in zip(ENDPOINTS, axes):
        for (law, stratum), axis in zip(panels, line):
            notes = []
            for level in levels:
                axis.axvline(level, color="0.5", linestyle=":", linewidth=1.2)
            for cell in rows[(rows["law"] == law) & (rows["stratum"] == stratum)].to_dict("records"):
                attained = cell["attainment"] == "ATTAINED"
                if not attained or math.isnan(cell[value]):
                    reason = "endpoint missing" if attained else "cutoff unattainable"
                    notes.append(f"Not drawn: {cell['arm']} at {cell['nominal_alpha']:g}: {reason}")
                    continue
                style = (*styles[cell["arm"]], cell["nominal_alpha"] == levels[-1])
                mark(axis, cell["hold_risk"], cell[value], style,
                     (cell["hold_wilson_lower"], cell["hold_wilson_upper"]), [cell[name] for name in interval])
            axis.set_title("\n".join([f"{law}, {stratum}", *notes]), fontsize=9)
            axis.set(xlabel=RISK_LABEL, ylabel=label)
            axis.xaxis.label.set_size(9)
            axis.grid(alpha=.25)
            axis.label_outer()
    handles = [handle(arm, *style) for arm, style in styles.items()]
    handles += [handle(f"CAL nominal {level:g}", marker="o", face=None if level == levels[-1] else "white")
                for level in levels]
    handles += [*guides(), handle("Nominal levels", "0.5", linestyle=":")]
    bases, paths, nulls = ("/".join(f"{size:.0f}" for size in rows[name].drop_duplicates())
                           for name in ("n_base", "n_paths", "hold_n"))
    target = "/".join(rows["target"].drop_duplicates())
    return finish(figure, f"{title}, {target} target: attained HOLD risk, useful recall and capped loss", handles,
                  f"Recall and loss: {bases} ALT bases and {paths} signed paths per cell. Risk: {nulls} HOLD paths of "
                  f"the panel's own stratum at the frozen cutoff of {rows['calibration'].iloc[0]}. "
                  "Attained risks differ between arms, so points are not risk-matched; they are not joined and none "
                  "is selected. Synthetic data.")


def figures(table):
    """{file stem: Figure} of the IA-RISK finalists and of the IA-SCHUR bank arms on the market target."""
    risk = table[table["study"] == "IA-RISK"]
    schur = table[(table["study"] == "IA-SCHUR") & (table["target"] == "MARKET") & table["arm"].str.contains("BANK")]
    return dict(r1_risk_power=risk_power_figure(risk, "IA-RISK finalists, K = 20"),
                schur_market_risk_power=risk_power_figure(schur, "IA-SCHUR banks, K = 20"))


def main(argv=None):
    """Command-line entry point: write the evidence matrix and the two figures to a new directory."""
    parser = argparse.ArgumentParser(description="I24 evidence matrix and risk-power figures from stored aggregates.")
    parser.add_argument("--results", type=Path, required=True, help="campaign root holding the six study folders")
    parser.add_argument("--output", type=Path, required=True, help="new directory for the matrix and the figures")
    args = parser.parse_args(argv)
    if args.output.exists():
        parser.error("need a new output directory")
    table = build(args.results)
    drawn = figures(table)
    args.output.mkdir(parents=True)
    save_fair_csv(table, args.output / "EVIDENCE.csv")
    for (stem, figure), suffix in product(drawn.items(), (".png", ".pdf")):
        figure.savefig(args.output / f"{stem}{suffix}", dpi=200)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

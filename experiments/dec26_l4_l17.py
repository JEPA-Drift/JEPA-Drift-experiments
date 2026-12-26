"""L17 transport of a fixed composite threshold to private scale changes outside its CAL.

CLI: python -m experiments.dec26_l4_l17 --checkpoint-dir DIR --source-csv CSV --device cuda:0
     --output CSV
Exit status is 0 for a published table, even when a view failed, so read the status column. Any
identity, digest, threshold or NORM mismatch raises before CAL, HOLD or ALT is drawn. Nothing is
trained, selected or overwritten, and no checkpoint path or row is exported.

Views: TOKEN_PCA at width 8 of the four L13 encoders, PCA at width 8 of the inputs, and RAW with
all 64 inputs, a dimension-unmatched diagnostic. L12 verifies and freezes every state.

Conditions: CLEAN, PRIVATE_SCALE_X2, PRIVATE_SCALE_X3 and PRIVATE_SCALE_X3_EVEN. A change scales
its private columns from zero-based tick 125 to the last tick, and the even support is columns
48, 50, ..., 62. All conditions of a role are derived once from the same base rows, so they are
paired and are not independent replicates. They also share one encoded prefix.

Procedures: OLD_COMPOSITE is the L05 cutoff over CLEAN and PRIVATE_SCALE_X2, read from the L05
CAL rows and never refitted. NEW_COMPOSITE is the largest of four strict rank cutoffs, one per
condition, on a separate CAL cohort. Both use the L05 NORM reference and MEAN_BANK, are sealed
before HOLD or ALT is drawn, and read the same score arrays.

Cohorts: NORM is replicate 1 and must reproduce its L05 digest. Base b is replicate 82000 + b of
CAL and 83000 + b of HOLD or ALT. ALT is the MEAN target at KL_LEVELS[1].

Table: FIT rows identify the views, CUT rows hold each component cutoff, and ARM rows hold the
outcomes of one procedure and condition. CONTRAST rows are NEW minus OLD on shared bases, so a
negative LOSS delta favors NEW. Read them beside both attained HOLD risks. base_sha256 covers
the rows before the change and rows_sha256 the rows after it. L05 published only the former.

Reading: the X3 conditions are unseen by OLD but belong to the CAL of NEW, so TRANSPORT labels
them relative to L05. LEGACY conditions are context.

Design effect: a contrast holds one difference per independent base, so deff is the fixed R0
value 1.0. Intervals condition on one world, the fits, both thresholds and the condition. Rows
share bases and are dependent. This world was screened before, so the scope is
PILOT_MECHANISTIC and not a new replicate.
"""
import argparse
import io
import json
import math
from dataclasses import asdict, dataclass, replace
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.masked_night_conditional_run import calibrate_scores, hold_risk
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, NORM, OBS_DIM, ONSET, PRETRAIN, PRIVATE_COLUMNS, PRIVATE_SCALE_X2,
    TICKS, make_target, make_world, sample_pair, sample_rows)
from experiments.masked_night_linear import PCA, RAW
from experiments.masked_night_monitor import (
    MEAN_BANK, OK, STRATA, Reference, Threshold, first_alarms, fit_reference, score_paths)
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device

PRIMARY = l12.PRIMARY
FIRST_REPLICATE = {CAL: 82000, HOLD: 83000, ALT: 83000}
AUDITED = (HOLD, ALT)
PRIVATE_SCALE_X3, PRIVATE_SCALE_X3_EVEN = "PRIVATE_SCALE_X3", "PRIVATE_SCALE_X3_EVEN"
OLD, NEW = "OLD_COMPOSITE", "NEW_COMPOSITE"
ORIGIN = {OLD: "L05_PUBLISHED", NEW: "L17_CAL"}
CUT, DESIGN = "CUT", "PRIVATE_SCALE_TRANSPORT"
LEGACY, TRANSPORT, NO_COLUMNS = "LEGACY", "TRANSPORT", "NONE"
VIEWS = (*((l12.TOKEN, arm, l12.DIMS[0]) for arm in l12.ENCODERS),
         (l12.DIRECT, PCA, l12.DIMS[0]), (l12.DIRECT, RAW, OBS_DIM))
SOURCE_COLUMNS = (
    "record", "bank", "role", "readout", "arm", "alpha", "stratum", "status", "dim", "n_active",
    "state_sha256", "norm_sha256", "norm_replicate", "n_norm", "n_cal", "n_base", "rows_sha256",
    "rank_level", "boundary", "stratum_boundary", "binding")
PROVENANCE = (
    "profile", "cell", "seed", "world_id", "init_id", "device", "recipe_sha256",
    "source_csv_sha256", "manifest_sha256", "n_pretrain", "pretrain_sha256", "n_pre_dev",
    "pre_dev_sha256")
COLUMNS = (
    "source", "protocol", "scope", "design", *PROVENANCE, "setup_sha256", "thresholds_sha256",
    "norm_sha256", "norm_replicate", "n_norm", "n_cal", "n_hold", "n_alt", "bank", *l12.HORIZON,
    "record", "arm", "readout", "width", "dim_matched", "rank", "control", *l03.OWNED,
    "initial_encoder_sha256", "checkpoint_epoch", "updates", "budget_updates", "n_active",
    "alpha", "rule", "reference_rule", "threshold_source", "condition", "condition_set",
    "scale_factor", "scaled_columns", "scale_onset_index", "role", "n_base", "first_replicate",
    "base_sha256", "rows_sha256", "target_kind", "kl_alt_null", "metric", "status", "rank_level",
    "boundary", "reference_boundary", "calibration_strata", "binding_strata", "stratum_boundary",
    "binding", "n_failed", "n_invalid", "n_alarm", "n_prealarm", "n_useful", "n_late",
    "n_no_alarm", "useful_recall", "prealarm_rate", "mean_loss", "mean_delay", *l12.RISK,
    *(f"reference_{name}" for name in l12.RISK), "n_pairs", "deff", "delta", "se", "lo95",
    "hi95", "discordant_up", "discordant_down", "interval")


@dataclass(frozen=True)
class Condition:
    """One private scale change: the factor on its source columns from ONSET on."""
    factor: float
    columns: tuple


CONDITIONS = {
    CLEAN: Condition(1.0, ()),
    PRIVATE_SCALE_X2: Condition(r0.PRIVATE_SCALE, PRIVATE_COLUMNS),
    PRIVATE_SCALE_X3: Condition(3.0, PRIVATE_COLUMNS),
    PRIVATE_SCALE_X3_EVEN: Condition(3.0, PRIVATE_COLUMNS[::2])}


class Source(NamedTuple):
    """L05 thresholds of one view by alpha, as monitors without hits, and its active columns."""
    monitors: dict
    n_active: float


class Sealed(NamedTuple):
    """One view fixed before HOLD and ALT are drawn.

    strata, failed and cuts describe the new CAL by condition, and rules holds one monitor
    without hits per (rule, alpha). status says why a view has no usable reference.
    """
    status: str
    reference: Reference
    strata: dict
    failed: dict
    cuts: dict
    rules: dict


def derive(paths):
    """{condition: (n, 375, 64) rows} from the same base rows, with every prefix unchanged."""
    found = {}
    for name, condition in CONDITIONS.items():
        rows = paths
        if condition.columns:
            rows = paths.copy()
            rows[:, ONSET:, list(condition.columns)] *= condition.factor
        found[name] = rows
    return found


def draw(world, role, n, target=None):
    """{condition: rows} of the fixed replicates of CAL, HOLD or ALT."""
    bases = range(FIRST_REPLICATE[role], FIRST_REPLICATE[role] + n)
    if role == ALT:
        return derive(np.stack([sample_pair(world, target, replicate=b)[1] for b in bases]))
    return derive(np.stack([sample_rows(world, role, TICKS, replicate=b) for b in bases]))


def import_threshold(arm, rows, alpha, n_base):
    """Monitor with the published L05 threshold of one view and alpha, from its CAL rows."""
    status = rows[0]["status"]
    l12._match(f"source {arm} status", [row["status"] for row in rows], [status] * len(rows))
    if status != COMPLETE:
        return r0.Monitor(status)
    cuts = {row["stratum"]: float(row["stratum_boundary"]) for row in rows}
    boundary = max(cuts.values())
    published = [row["boundary"] for row in rows]
    l12._match(f"source {arm} composite boundary", published, [boundary] * len(rows))
    binding = tuple(stratum for stratum in cuts if cuts[stratum] == boundary)
    flagged = tuple(row["stratum"] for row in rows if str(row["binding"]) == "True")
    l12._match(f"source {arm} binding strata", flagged, binding)
    expected, level = rank_boundary(np.arange(n_base), alpha)[1], float(rows[0]["rank_level"])
    if not all(math.isclose(row["rank_level"], expected, rel_tol=1e-9) for row in rows):
        raise ValueError(f"source {arm} rank level does not match alpha {alpha}")
    return r0.Monitor(
        COMPLETE, Threshold(boundary, alpha, level, binding, cuts, n_base, TICKS))


def import_source(path, study, views):
    """({view: Source}, {digest name: value}) of the L05 CAL rows of the frozen views."""
    data, screen = Path(path).read_bytes(), study.screen
    l12._match("source CSV sha256", e0._sha256(data), study.source_sha256)
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    l12._match("missing source columns", sorted(set(SOURCE_COLUMNS) - set(table)), [])
    table = table[(table["record"] == r0.ARM) & (table["bank"] == MEAN_BANK)
                  & (table["role"] == CAL)]
    shared = {"norm_replicate": r0.NORM_REPLICATE, "n_norm": screen.n_norm,
              "n_cal": screen.n_cal, "n_base": screen.n_cal}
    old, used = {}, []
    for key, fields in views.items():
        readout, arm, width = key
        rows = table[(table["readout"] == readout) & (table["arm"] == arm)].to_dict("records")
        strata = [(row["alpha"], row["stratum"]) for row in rows]
        l12._match(f"source {arm} CAL rows", strata, list(product(screen.alphas, STRATA)))
        expected = {**shared, "dim": width, "state_sha256": fields["state_sha256"]}
        for row, (name, value) in product(rows, expected.items()):
            l12._match(f"source {arm} {name}", row[name], value)
        monitors = {alpha: import_threshold(
            arm, [row for row in rows if row["alpha"] == alpha], alpha, screen.n_cal)
            for alpha in screen.alphas}
        old[key] = Source(monitors, rows[0]["n_active"])
        used.extend(rows)
    digests = {}
    for name in ("norm_sha256", "rows_sha256"):
        values = {row[name] for row in used}
        l12._match(f"number of source {name} values", len(values), 1)
        digests[name] = values.pop()
    return old, digests


def fit_references(family, norm, old):
    """{view: (status, Reference or None)} from NORM, which must agree with the L05 screen."""
    features, found = family.encode(norm), {}
    for key, view in family.views.items():
        rows, reference, status = view.project(features), None, r0.NORM_NONFINITE
        if np.isfinite(rows).all():
            reference = fit_reference(rows, NORM)
            status = COMPLETE if reference.active.any() else r0.NORM_CONSTANT
            n_active = int(reference.active.sum())
            l12._match(f"{key} n_active", n_active, old[key].n_active)
        published = {monitor.status for monitor in old[key].monitors.values()}
        expected = published & {r0.NORM_NONFINITE, r0.NORM_CONSTANT} or {COMPLETE}
        l12._match(f"{key} NORM status", {status}, expected)
        found[key] = status, reference
    return found


def score_conditions(family, references, cohort):
    """{(view, condition): ((n, 375) mean-bank scores, (n,) path status)} of one cohort.

    Batches match R0. CLEAN comes first and lends its encoded prefix to every other condition.
    """
    parts = {}
    for start in range(0, len(cohort[CLEAN]) if references else 0, r0.PATH_BATCH):
        clean = None
        for name, paths in cohort.items():
            batch = paths[start:start + r0.PATH_BATCH]
            features = family.encode(batch.reshape(-1, OBS_DIM)).reshape(*batch.shape[:2], -1)
            clean = features if name == CLEAN else clean
            shared = np.concatenate([clean[:, :ONSET], features[:, ONSET:]], axis=1)
            flat = shared.reshape(-1, shared.shape[-1])
            for key, reference in references.items():
                rows = family.views[key].project(flat).reshape(*batch.shape[:2], -1)
                scores, status = score_paths(reference, rows)
                parts.setdefault((key, name), []).append((scores[MEAN_BANK], status))
    return {key: tuple(map(np.concatenate, zip(*found))) for key, found in parts.items()}


def calibrate_composite(scores, strata, alpha):
    """({condition: cutoff}, monitor without hits) of CAL scores, withheld after any failure.

    calibrate_scores accepts only the strata names of R0, so each condition is one CLEAN call.
    """
    found = {name: calibrate_scores({CLEAN: scores[name]}, np.arange(len(scores[name])),
                                    role=CAL, alpha=alpha)
             for name, status in strata.items() if status == COMPLETE}
    cuts = {name: threshold.boundary for name, threshold in found.items()}
    failed = [status for status in strata.values() if status != COMPLETE]
    if failed:
        return cuts, r0.Monitor(failed[0])
    boundary = max(cuts.values())
    binding = tuple(name for name in cuts if cuts[name] == boundary)
    return cuts, r0.Monitor(COMPLETE, replace(
        found[CLEAN], boundary=boundary, binding=binding, stratum_boundaries=cuts))


def _usable(states):
    """{view: Reference} of the views whose (status, reference, ...) is COMPLETE."""
    return {key: state[1] for key, state in states.items() if state[0] == COMPLETE}


def seal_family(family, references, cal, old, alphas):
    """{view: Sealed} with the L05 thresholds and the new ones, which read CAL only."""
    scored, sealed = score_conditions(family, _usable(references), cal), {}
    for key, (status, reference) in references.items():
        scores = {name: scored[key, name][0] for name in cal if (key, name) in scored}
        failed = {name: int((scored[key, name][1] != OK).sum()) for name in scores}
        strata = {name: r0._cal_status({CLEAN: rows.max(axis=1)})
                  for name, rows in scores.items()}
        cuts, rules = {}, {}
        for alpha in alphas:
            cuts[alpha], new = {}, r0.Monitor(status)
            if scores:
                cuts[alpha], new = calibrate_composite(scores, strata, alpha)
            rules[OLD, alpha], rules[NEW, alpha] = old[key].monitors[alpha], new
        sealed[key] = Sealed(status, reference, strata, failed, cuts, rules)
    return sealed


def audit(families, sealed, cohorts):
    """({(view, rule, alpha): monitor with hits}, {(view, role, condition): failed paths}).

    Hits are keyed by (role, condition). Both rules read the same score array.
    """
    hits, failed = {}, {}
    for family, (role, cohort) in product(families, cohorts.items()):
        references = _usable({key: sealed[key] for key in family.views})
        for (key, name), (scores, labels) in score_conditions(
                family, references, cohort).items():
            failed[key, role, name] = int((labels != OK).sum())
            for rule, monitor in sealed[key].rules.items():
                if monitor.threshold is not None:
                    hits.setdefault((key, *rule), {})[role, name] = first_alarms(
                        scores, monitor.threshold)
    monitors = {(key, *rule): replace(monitor, hits=hits.get((key, *rule), {}))
                for key, view in sealed.items() for rule, monitor in view.rules.items()}
    return monitors, failed


def cohort_fields(role, cohort):
    """{(role, condition): replicates and digests} of one role, before and after the change."""
    fields = {"role": role, "n_base": len(cohort[CLEAN]),
              "first_replicate": FIRST_REPLICATE[role],
              "base_sha256": array_sha256(cohort[CLEAN])}
    if role == ALT:
        fields.update(target_kind=l12.TARGET_KIND, kl_alt_null=l12.KL)
    return {(role, name): {**fields, "rows_sha256": array_sha256(rows)}
            for name, rows in cohort.items()}


def _describe(name):
    """Scale factor, support and onset of one condition."""
    condition = CONDITIONS[name]
    return {"condition": name, "condition_set": LEGACY if name in STRATA else TRANSPORT,
            "scale_factor": condition.factor,
            "scaled_columns": "/".join(map(str, condition.columns)) or NO_COLUMNS,
            "scale_onset_index": ONSET if condition.columns else None}


def _threshold_fields(monitor):
    """Composite cutoff with its strata, empty without a threshold."""
    threshold = monitor.threshold
    if threshold is None:
        return {}
    return {"rank_level": threshold.rank_level, "boundary": threshold.boundary,
            "calibration_strata": "|".join(threshold.stratum_boundaries),
            "binding_strata": "|".join(threshold.binding)}


def _risk(monitor, name):
    """Attained HOLD risk of one condition, empty without a threshold."""
    hits = monitor.hits.get((HOLD, name))
    if hits is None:
        return {}
    report = hold_risk({CLEAN: hits}, np.arange(len(hits)), role=HOLD)[CLEAN]
    return {f"hold_{key}": value for key, value in report.items()}


def cut_rows(views, sealed, sets, source_sha256, alphas):
    """One row per component cutoff of both rules, with the identity of its CAL cohort."""
    declared = (*((OLD, name) for name in STRATA), *((NEW, name) for name in CONDITIONS))
    for key, alpha, (rule, name) in product(views, alphas, declared):
        view, monitor = sealed[key], sealed[key].rules[rule, alpha]
        row = {"record": CUT, **views[key], "alpha": alpha, "rule": rule,
               "threshold_source": ORIGIN[rule], **_describe(name), "role": CAL,
               "status": monitor.status, **_threshold_fields(monitor)}
        if rule == NEW:
            cuts = view.cuts[alpha]
            row.update(sets[CAL, name], status=view.strata.get(name, view.status),
                       n_failed=view.failed.get(name))
        else:
            cuts = monitor.threshold.stratum_boundaries if monitor.threshold else {}
            row.update(n_base=sets[CAL, name]["n_base"], base_sha256=source_sha256)
        if name in cuts:
            row["stratum_boundary"] = cuts[name]
        if monitor.threshold is not None:
            row["binding"] = name in monitor.threshold.binding
        yield row


def arm_rows(views, audited, failed, sets, alphas):
    """HOLD and ALT outcomes of one rule and condition, with the attained HOLD risk."""
    for key, alpha, name, rule, role in product(views, alphas, CONDITIONS, (OLD, NEW), AUDITED):
        monitor = audited[key, rule, alpha]
        row = {"record": r0.ARM, **views[key], "alpha": alpha, "rule": rule,
               "threshold_source": ORIGIN[rule], **_describe(name), **sets[role, name],
               "status": monitor.status, "n_failed": failed.get((key, role, name)),
               **_threshold_fields(monitor)}
        if monitor.hits:
            row.update(r0._outcome_fields(role, monitor.hits[role, name]))
            row.update(_risk(monitor, name))
        yield row


def contrast_rows(views, audited, sets, alphas):
    """NEW minus OLD on the shared bases of one condition, with the HOLD risk of both."""
    for key, alpha, name, role in product(views, alphas, CONDITIONS, AUDITED):
        new, old = (audited[key, rule, alpha] for rule in (NEW, OLD))
        row = {"record": r0.CONTRAST, **views[key], "alpha": alpha, "rule": NEW,
               "reference_rule": OLD, **_describe(name), **sets[role, name],
               "status": r0.PAIR_UNUSABLE, **_threshold_fields(new), **_risk(new, name)}
        row["reference_boundary"] = old.threshold.boundary if old.threshold else None
        row.update({f"reference_{field}": value for field, value in _risk(old, name).items()})
        pair = [r0._base_values(role, monitor.hits[role, name])
                for monitor in (new, old) if monitor.hits]
        for metric in r0.METRICS[role]:
            measured = r0._contrast(metric, pair) if len(pair) == 2 else {}
            yield {**row, "metric": metric, **measured}


def run(study, source_csv, directory, *, device):
    """Seal both thresholds of every view, then audit them; returns the table and setup."""
    device, screen = resolve_device(device), study.screen
    l12._match("device", str(device), study.device)
    families, provenance = l12.freeze_families(study, source_csv, directory, device)
    families = [family._replace(views={
        key: view for key, view in family.views.items() if key in VIEWS}) for family in families]
    fields = {key: view.fields for family in families for key, view in family.views.items()}
    old, digests = import_source(source_csv, study, {key: fields[key] for key in VIEWS})
    world = make_world(e0.SEED, screen.profile.world_id)
    norm = sample_rows(world, NORM, screen.n_norm, replicate=r0.NORM_REPLICATE)
    l12._match("regenerated NORM sha256", array_sha256(norm), digests["norm_sha256"])
    references = [fit_references(family, norm, old) for family in families]
    cal, sealed = draw(world, CAL, screen.n_cal), {}
    for family, found in zip(families, references):
        sealed.update(seal_family(family, found, cal, old, screen.alphas))
    thresholds = [[*key, *rule, monitor.status, monitor.threshold and asdict(monitor.threshold)]
                  for key in VIEWS for rule, monitor in sealed[key].rules.items()]
    seal = e0._sha256(json.dumps(thresholds, sort_keys=True).encode())
    print(f"sealed views={len(sealed)} thresholds_sha256={seal}", flush=True)
    target = make_target(world, l12.TARGET_KIND, l12.KL)
    cohorts = {HOLD: draw(world, HOLD, screen.n_hold),
               ALT: draw(world, ALT, screen.n_alt, target)}
    audited, failed = audit(families, sealed, cohorts)
    sets = {}
    for role, cohort in {CAL: cal, **cohorts}.items():
        sets.update(cohort_fields(role, cohort))
    views = {key: {**fields[key], "n_active": old[key].n_active} for key in VIEWS}
    fixed = {"norm_replicate": r0.NORM_REPLICATE, "bank": MEAN_BANK, **l12.HORIZON}
    setup = {**asdict(study), **fixed, "cell": l12.CELL, "design": DESIGN, "views": VIEWS,
             "conditions": {name: asdict(found) for name, found in CONDITIONS.items()},
             "rules": ORIGIN, "first_replicates": FIRST_REPLICATE,
             "target_kind": l12.TARGET_KIND, "kl_alt_null": l12.KL, "windows": r0.WIDTHS,
             "path_batch": r0.PATH_BATCH, "row_batch": r0.ROW_BATCH, "deff": r0.DEFF}
    shared = {**provenance, **fixed, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
              "scope": l03.PILOT_MECHANISTIC, "design": DESIGN, "thresholds_sha256": seal,
              "norm_sha256": digests["norm_sha256"], "n_norm": screen.n_norm,
              "n_cal": screen.n_cal, "n_hold": screen.n_hold, "n_alt": screen.n_alt,
              "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode())}
    rows = [*({"record": l03.FIT, **view, "role": PRETRAIN, "status": COMPLETE}
              for view in views.values()),
            *cut_rows(views, sealed, sets, digests["rows_sha256"], screen.alphas),
            *arm_rows(views, audited, failed, sets, screen.alphas),
            *contrast_rows(views, audited, sets, screen.alphas)]
    return pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS)), setup


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L17 private-scale threshold transport")
    parser.add_argument("--checkpoint-dir", type=Path, required=True,
                        help="private L13 directory with the four fitted states")
    parser.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
    parser.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table, setup = run(PRIMARY, args.source_csv, args.checkpoint_dir, device=args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

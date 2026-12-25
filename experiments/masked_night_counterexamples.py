"""S0 private target against shared nuisance on frozen representations, linear cell only.

CLI: python -m experiments.masked_night_counterexamples --cell LINEAR_SHARED --device DEVICE
     --e0-csv CSV --e0-checkpoint-dir DIR --output CSV [--smoke]
Exit status is 0 for a published table and nonzero without a table for any error. The output
parent must exist and nothing is overwritten. NONLINEAR_SHARED requests are refused.

Endpoint: the useful endpoint is always column ENDPOINT, the first observed private coordinate.
PRIVATE_TARGET adds a constant to that coordinate alone, from tick ONSET + 1 to the last tick.
SHARED_NUISANCE is the D0 MEAN change at the same observed KL. It moves shared columns only, so
the endpoint equals its null twin exactly. It is a real change of the observed law and is
irrelevant to this endpoint only. A shared representation that moves is thus no evidence that
the endpoint moved. This is a linear counterexample, not a claim about nonlinear sources.

KL: KL(ALT || null) in nats per changed tick. observed_kl covers all 64 columns. source_kl is in
source_space: the private coordinate, itself an observed independent source, or the four shared
factors z. latent_kl covers z only. PRIVATE_TARGET leaves the law of z unchanged, so its latent_kl
is defined and exactly 0. endpoint_kl covers the endpoint column alone.

Cohorts: NORM, CAL and HOLD reuse the R0 role keys and replicates, without the R0 ALT targets.
ALT base b is replicate b of the ALT role. Both mechanisms change the same null path, so their
rows are dependent. The null twin is not scored and is not HOLD.

Monitor: the R0 mean bank on the R0 clock, never restarted at onset. The threshold is the strict
rank boundary of CLEAN CAL path maxima. hold_risk is the alarm risk of disjoint HOLD paths over
all ticks. DIRECT_ENDPOINT scores the endpoint column with the same kernel. It is told which
coordinate matters, so it is a diagnostic and enters no contrast.

Table: ARM rows cover arm, alpha and mechanism. CONTRAST rows are JEPA minus reference_arm on
shared bases. A first alarm in ticks 126 to 250 is useful under PRIVATE_TARGET and task
irrelevant under SHARED_NUISANCE, which has no recall or loss. The task-irrelevant rate includes
alarms that the null path would have raised anyway. Intervals condition on the fit, CAL and one
world.

Withholding: a path that fails before any alarm is unresolved. It counts in n_invalid or
hold_n_invalid and leaves every rate using it missing. An ARM row with such a HOLD or ALT path
has status WITHHELD and keeps its threshold and counts. A failure after the first alarm leaves
the path resolved: it withholds nothing and, for ALT, still counts in n_failed.
"""
import argparse
import json
import math
import time
from dataclasses import asdict
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import masked_night_conditional_run as y2
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, KL_LEVELS, LINEAR_SHARED, MEAN, NORM, OBS_DIM, ONSET, PRETRAIN,
    PRIVATE_COLUMNS, PRIVATE_SD, TICKS, gaussian_kl, make_target, make_world, sample_pair,
    sample_rows, target_moments)
from experiments.masked_night_linear import RAW
from experiments.masked_night_monitor import (
    FIRST_TICK, LOSS_CAP, MEAN_BANK, OK, USEFUL_FIRST, USEFUL_LAST, WIDTHS, first_alarms,
    fit_reference)
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256
from experiments.masked_night_train import COMPLETE, resolve_device

PRIVATE_TARGET, SHARED_NUISANCE = "PRIVATE_TARGET", "SHARED_NUISANCE"
MECHANISMS = (PRIVATE_TARGET, SHARED_NUISANCE)
ENDPOINT, KL_TARGET = PRIVATE_COLUMNS[0], KL_LEVELS[1]
PRIVATE_SHIFT = PRIVATE_SD * math.sqrt(2.0 * KL_TARGET)
OBSERVED_X, PRIVATE_COORDINATE = "OBSERVED_X", "PRIVATE_COORDINATE"
SHARED_FACTORS = "SHARED_FACTORS"
DEFINED = "DEFINED"
DIRECT_ENDPOINT, TASK_IRRELEVANT = "DIRECT_ENDPOINT", "TASK_IRRELEVANT"
METRICS = {PRIVATE_TARGET: (r0.USEFUL, r0.LOSS), SHARED_NUISANCE: (TASK_IRRELEVANT,)}
REFERENCES = (RECONSTRUCTION, RAW)
CONTROLS = {**{arm: e0.CONTROLS[arm][0] for arm in (JEPA, *REFERENCES)},
            DIRECT_ENDPOINT: "DIAGNOSTIC_ONLY"}
ARMS = tuple(CONTROLS)
COMMON_FIELDS = ("n_invalid", "n_alarm", "n_no_alarm", "n_prealarm", "n_late", "prealarm_rate")

COLUMNS = (
    "profile", "cell", "seed", "world_id", "device", "setup_sha256", "recipe_sha256",
    "e0_csv_sha256", "norm_replicate", "n_norm", "n_cal", "n_hold", "n_alt", "norm_sha256",
    "cal_sha256", "hold_sha256", "null_twin_sha256", "record", "arm", "reference_arm", "control",
    "dim", "n_active", "state_sha256", "bank", "stratum", "alpha", "mechanism",
    "endpoint_column", "endpoint_shift", "endpoint_kl", "kl_target", "observed_space",
    "observed_kl", "source_space", "source_kl", "latent_space", "latent_kl", "latent_status",
    "rows_sha256", "n_base", "metric", "status", "rank_level", "boundary", "n_failed",
    "n_invalid", "n_alarm", "n_prealarm", "n_late", "n_no_alarm", "prealarm_rate", "n_useful",
    "useful_recall", "mean_loss", "mean_delay", "n_task_irrelevant", "task_irrelevant_rate",
    "hold_n_base", "hold_n_alarm", "hold_n_invalid", "hold_risk", "reference_hold_n_base",
    "reference_hold_n_alarm", "reference_hold_n_invalid", "reference_hold_risk", "n_pairs",
    "deff", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down", "interval")


def _shared_target(world):
    """The D0 MEAN change at KL_TARGET, refused for a nonlinear world."""
    if world.nonlinear:
        raise ValueError(f"S0 is a linear counterexample and needs a {LINEAR_SHARED} world")
    return make_target(world, MEAN, KL_TARGET)


def mechanism_facts(world):
    """Generator-side: {mechanism: exact KLs with their spaces and the endpoint shift}."""
    target = _shared_target(world)
    shared, covariance = target_moments(world, target)
    private, null = np.zeros((2, OBS_DIM))
    private[ENDPOINT] = PRIVATE_SHIFT
    private_kl = (PRIVATE_SHIFT / PRIVATE_SD) ** 2 / 2.0
    factor_kl = target.strength ** 2 / 2.0
    facts = {}
    for name, shift, space, source_kl, latent_kl in (
            (PRIVATE_TARGET, private, PRIVATE_COORDINATE, private_kl, 0.0),
            (SHARED_NUISANCE, shared, SHARED_FACTORS, factor_kl, factor_kl)):
        facts[name] = {
            "mechanism": name, "endpoint_column": ENDPOINT, "endpoint_shift": shift[ENDPOINT],
            "endpoint_kl": (shift[ENDPOINT] / PRIVATE_SD) ** 2 / 2.0, "kl_target": KL_TARGET,
            "observed_space": OBSERVED_X,
            "observed_kl": gaussian_kl(shift, covariance, null, covariance),
            "source_space": space, "source_kl": source_kl, "latent_space": SHARED_FACTORS,
            "latent_kl": latent_kl, "latent_status": DEFINED}
    return facts


def draw_null_cohorts(world, screen):
    """NORM rows and {CAL, HOLD: (n, 375, 64)} null paths, each from its own R0 role key."""
    norm = sample_rows(world, NORM, screen.n_norm, replicate=r0.NORM_REPLICATE)
    cohorts = {}
    for role, n in ((CAL, screen.n_cal), (HOLD, screen.n_hold)):
        cohorts[role] = np.stack(
            [sample_rows(world, role, TICKS, replicate=base) for base in range(n)])
    return norm, cohorts


def draw_twins(world, n):
    """ALT null paths (n, 375, 64) and {mechanism: changed copies of those same paths}."""
    target = _shared_target(world)
    pairs = [sample_pair(world, target, replicate=base) for base in range(n)]
    null, shared = (np.stack(side) for side in zip(*pairs))
    private = null.copy()
    private[:, ONSET:, ENDPOINT] += PRIVATE_SHIFT
    return null, {PRIVATE_TARGET: private, SHARED_NUISANCE: shared}


def endpoint_rows(rows):
    """The useful endpoint of observed rows as one column, (n, 1)."""
    return rows[:, [ENDPOINT]]


def setup_payload(screen):
    """Every fixed choice of one run type, as JSON types."""
    return {**asdict(screen), "seed": e0.SEED, "norm_replicate": r0.NORM_REPLICATE,
            "ticks": TICKS, "onset": ONSET, "window": (USEFUL_FIRST, USEFUL_LAST),
            "first_tick": FIRST_TICK, "widths": WIDTHS, "loss_cap": LOSS_CAP, "bank": MEAN_BANK,
            "stratum": CLEAN, "mechanisms": MECHANISMS, "endpoint_column": ENDPOINT,
            "kl_target": KL_TARGET, "private_shift": PRIVATE_SHIFT, "arms": ARMS,
            "references": REFERENCES, "path_batch": r0.PATH_BATCH, "row_batch": r0.ROW_BATCH,
            "deff": r0.DEFF}


def _measure(encode, fields, norm, cohorts, alphas):
    """ArmScreen of one encoder, with its reference from NORM and thresholds from CLEAN CAL."""
    embedding = encode(norm)
    if not np.isfinite(embedding).all():
        return r0.ArmScreen(r0.NORM_NONFINITE, fields)
    reference = fit_reference(embedding, NORM)
    fields = {**fields, "n_active": int(reference.active.sum())}
    if not reference.active.any():
        return r0.ArmScreen(r0.NORM_CONSTANT, fields)
    scores, failed, monitors = {}, {}, {}
    for name, paths in cohorts.items():
        banks, labels = r0._score(encode, reference, paths, CLEAN, False)
        scores[name], failed[name] = banks[MEAN_BANK], int((labels != OK).sum())
    status = r0._cal_status({CLEAN: scores[CAL].max(axis=1)})
    bases = np.arange(len(scores[CAL]))
    for alpha in alphas:
        if status != COMPLETE:
            monitors[MEAN_BANK, alpha] = r0.Monitor(status)
            continue
        threshold = y2.calibrate_scores({CLEAN: scores[CAL]}, bases, role=CAL, alpha=alpha)
        hits = {name: first_alarms(scores[name], threshold) for name in cohorts if name != CAL}
        monitors[MEAN_BANK, alpha] = r0.Monitor(COMPLETE, threshold, hits)
    return r0.ArmScreen(COMPLETE, fields, failed, monitors)


def _screen_arm(arm, e0_table, directory, pretrain, norm, cohorts, alphas, device):
    """ArmScreen of the endpoint diagnostic or of one verified frozen E0 arm."""
    if arm == DIRECT_ENDPOINT:
        return _measure(endpoint_rows, {"dim": 1}, norm, cohorts, alphas)
    tabled = e0_table[e0_table["arm"] == arm]
    fields = {"dim": int(tabled["dim"].iloc[0]),
              "state_sha256": tabled["state_sha256"].iloc[0]}
    rejected = tabled.loc[tabled["status"] != COMPLETE, "status"]
    if len(rejected):
        return r0.ArmScreen(rejected.iloc[0], fields)
    encode = r0._restore(arm, directory, pretrain, fields["state_sha256"], device)
    return _measure(encode, fields, norm, cohorts, alphas)


def _base_values(mechanism, hits):
    """{metric: (n,) values} per ALT base, NaN for a path that failed before any alarm."""
    values = r0._base_values(ALT, hits)
    if mechanism == SHARED_NUISANCE:
        return {TASK_IRRELEVANT: values[r0.USEFUL]}
    return {metric: values[metric] for metric in METRICS[mechanism]}


def _outcome_fields(mechanism, hits):
    """R0 ALT outcomes, with window flags renamed and recall, loss and delay dropped for nuisance."""
    fields = r0._outcome_fields(ALT, hits)
    if mechanism == PRIVATE_TARGET:
        return fields
    return {**{name: fields[name] for name in COMMON_FIELDS},
            "n_task_irrelevant": fields["n_useful"],
            "task_irrelevant_rate": fields["useful_recall"]}


def _hold_fields(monitor):
    """Attained CLEAN HOLD risk, empty when the monitor has no threshold."""
    if not monitor.hits:
        return {}
    hits = monitor.hits[HOLD]
    report = y2.hold_risk({CLEAN: hits}, np.arange(len(hits)), role=HOLD)[CLEAN]
    return {f"hold_{name}": value for name, value in report.items()}


def _arm_rows(arm, screened, facts, alphas):
    for alpha, name in product(alphas, MECHANISMS):
        monitor = screened.monitor(MEAN_BANK, alpha)
        row = {"record": r0.ARM, "arm": arm, "control": CONTROLS[arm], **screened.fields,
               **facts[name], "alpha": alpha, "status": monitor.status,
               "n_failed": screened.failed.get(name), **_hold_fields(monitor)}
        if monitor.threshold is not None:
            row.update(rank_level=monitor.threshold.rank_level,
                       boundary=monitor.threshold.boundary,
                       **_outcome_fields(name, monitor.hits[name]))
            if row["n_invalid"] or row["hold_n_invalid"]:
                row["status"] = y2.WITHHELD
        yield row


def _contrast_rows(screens, facts, alphas):
    """JEPA minus each reference within one mechanism, with the attained HOLD risk of both."""
    for alpha, name, reference in product(alphas, MECHANISMS, REFERENCES):
        monitors = [screens[arm].monitor(MEAN_BANK, alpha) for arm in (JEPA, reference)]
        row = {"record": r0.CONTRAST, "arm": JEPA, "reference_arm": reference, **facts[name],
               "alpha": alpha, "status": r0.PAIR_UNUSABLE, **_hold_fields(monitors[0])}
        for field, value in _hold_fields(monitors[1]).items():
            row[f"reference_{field}"] = value
        pair = [_base_values(name, monitor.hits[name]) for monitor in monitors if monitor.hits]
        for metric in METRICS[name]:
            measured = r0._contrast(metric, pair) if len(pair) == 2 else {}
            yield {**row, "metric": metric, **measured}


def run_cell(cell, screen, csv, directory, *, device):
    """Compare both mechanisms on the retained arms; returns the long table and the setup."""
    device, profile = resolve_device(device), screen.profile
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell != LINEAR_SHARED)
    facts = mechanism_facts(world)
    e0_table, manifest = r0.load_e0(csv, directory, cell, profile)
    pretrain = sample_rows(world, PRETRAIN, profile.recipe.n_pretrain)
    if array_sha256(pretrain) != manifest["sets"][PRETRAIN]["sha256"]:
        raise ValueError("PRETRAIN rows do not reproduce the E0 digest")
    norm, cohorts = draw_null_cohorts(world, screen)
    null, twins = draw_twins(world, screen.n_alt)
    cohorts.update(twins)
    for name, paths in twins.items():
        facts[name].update(n_base=len(paths), rows_sha256=array_sha256(paths))
    setup = setup_payload(screen)
    identity = {"profile": profile.name, "cell": cell, "seed": e0.SEED,
                "world_id": profile.world_id, "device": str(device),
                "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
                "recipe_sha256": manifest["recipe_sha256"],
                "e0_csv_sha256": manifest["csv_sha256"], "norm_replicate": r0.NORM_REPLICATE,
                "n_norm": screen.n_norm, "n_cal": screen.n_cal, "n_hold": screen.n_hold,
                "n_alt": screen.n_alt, "norm_sha256": array_sha256(norm),
                "cal_sha256": array_sha256(cohorts[CAL]), "hold_sha256": array_sha256(cohorts[HOLD]),
                "null_twin_sha256": array_sha256(null), "bank": MEAN_BANK, "stratum": CLEAN}
    screens, rows = {}, []
    for arm in ARMS:
        started = time.perf_counter()
        screens[arm] = _screen_arm(arm, e0_table, directory, pretrain, norm, cohorts,
                                   screen.alphas, device)
        measured = list(_arm_rows(arm, screens[arm], facts, screen.alphas))
        rows.extend(measured)
        statuses = sorted({row["status"] for row in measured})
        print(f"{arm} status={','.join(statuses)} "
              f"seconds={time.perf_counter() - started:.1f}", flush=True)
    rows.extend(_contrast_rows(screens, facts, screen.alphas))
    table = pd.DataFrame([{**identity, **row} for row in rows], columns=list(COLUMNS))
    return table, setup


def main(argv=None):
    """Run the linear cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="S0 private target against shared nuisance")
    parser.add_argument("--cell", choices=e0.CELLS, required=True,
                        help=f"only {LINEAR_SHARED} is supported")
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--e0-csv", type=Path, required=True, help="published E0 table")
    parser.add_argument("--e0-checkpoint-dir", type=Path, required=True,
                        help="private E0 directory of the same run")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true", help="small run on the E0 smoke world")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table, setup = run_cell(
        args.cell, r0.SMOKE if args.smoke else r0.PRIMARY, args.e0_csv, args.e0_checkpoint_dir,
        device=args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"columns={','.join(table)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

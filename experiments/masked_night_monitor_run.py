"""R0 frozen representation location and covariance screen, one cell per invocation.

CLI: python -m experiments.masked_night_monitor_run --cell CELL --device DEVICE
     --e0-csv CSV --e0-checkpoint-dir DIR --output CSV [--smoke]
Exit status is 0 for a published table and nonzero without a table for any error. The output
parent must exist and nothing is overwritten. An unavailable device raises.

Input: the E0 CSV and private directory of the same cell and profile. Identity, recipe digest,
input counts, CSV digest and state digests are checked, and no neural arm is trained. Linear
controls are refitted on the E0 PRETRAIN rows and must reproduce state_sha256. The two cells
share source draws, so they are paired and not independent replicates.

Cohorts: NORM is replicate NORM_REPLICATE, which E0 never draws. CAL and HOLD base b is one
null path at replicate b of that role. ALT base b is the changed twin of sample_pair at
replicate b, shared by all targets and strata. The null twin is not scored and is not HOLD.

Strata: PRIVATE_SCALE_X2 doubles the private source scale from tick ONSET + 1 to the last tick
of every CAL, HOLD and ALT path. Encoders and monitors get rows only, never onset or support.

Table: ARM rows cover arm, bank, alpha, cohort and stratum. An unusable arm keeps its rows with
a status and NaN measurements. CONTRAST rows are JEPA minus reference_arm on shared bases, so
a negative LOSS delta favors JEPA. LOSS counts a prealarm, late or missing alarm as LOSS_CAP.
Read it beside hold_risk and reference_hold_risk, the attained HOLD risks in that stratum.
Intervals condition on the fit, CAL and one world.

Design effect: each contrast row holds one matched difference per independent base, so deff is
fixed at 1.0 and not estimated. sqrt(deff) scales the paired SEM and the Wald half-widths, and a
degenerate variance still gets no interval. This covers one row at a time. The same bases serve
every reference arm, bank, alpha, metric and stratum, and ALT bases also serve every covariance
and mean target, so table rows are dependent. The two E0 cells transform the same source draws,
so their tables are dependent too.

Counts: n_failed is the paths that turn nonfinite or constant at any tick, and n_invalid those
that do so before an alarm. An invalid path withholds every rate, risk, mean delay or contrast
using it.

Devices: neural encoders run on the chosen device, one arm at a time. Linear controls and the
monitor kernel are NumPy on the CPU. Digests can differ between devices and library versions.
"""
import argparse
import io
import json
import time
from dataclasses import asdict, dataclass, field
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import masked_night_run as e0
from experiments.jepa_cond.audit_metrics import paired_contrast
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, KL_LEVELS, NONLINEAR_SHARED, NORM, OBS_DIM, ONSET, PRE_DEV,
    PRETRAIN, PRIVATE_SCALE_X2, SHARED_DIM, TARGET_KINDS, TICKS, make_target, make_world,
    sample_pair, sample_rows)
from experiments.masked_night_monitor import (
    ALPHAS, BANKS, FIRST_TICK, INVALID, LOSS_CAP, NO_ALARM, OK, STRATA, WIDTHS, Threshold,
    alarm_outcomes, calibrate, first_alarms, fit_reference, horizon_risk, score_paths)
from experiments.masked_night_reconstruction import JEPA, array_sha256, state_sha256
from experiments.masked_night_train import COMPLETE, _encode, _inputs, resolve_device

NORM_REPLICATE, PRIVATE_SCALE, DEFF = 1, 2.0, 1.0
PATH_BATCH, ROW_BATCH = 32, 1024
ARM, CONTRAST = "ARM", "CONTRAST"
ALARM, LOSS, USEFUL, PREALARM = "ALARM", "LOSS", "USEFUL", "PREALARM"
METRICS = {HOLD: (ALARM,), ALT: (LOSS, USEFUL, PREALARM)}
NORM_NONFINITE, NORM_CONSTANT = "NORM_NONFINITE", "NORM_CONSTANT"
CAL_INVALID, CAL_DEGENERATE = "CAL_INVALID", "CAL_DEGENERATE"
PAIR_UNUSABLE, PAIR_INVALID = "PAIR_UNUSABLE", "PAIR_INVALID"
CAL_COHORT, HOLD_COHORT = (CAL, None, None), (HOLD, None, None)
REFERENCES = tuple(arm for arm in e0.ARMS if arm != JEPA)

COLUMNS = (
    "profile", "cell", "seed", "world_id", "device", "setup_sha256", "recipe_sha256",
    "e0_csv_sha256", "norm_sha256", "norm_replicate", "n_norm", "n_cal", "n_hold", "n_alt",
    "record", "arm", "reference_arm", "control", "dim", "n_active", "state_sha256", "bank",
    "alpha", "role", "target_kind", "kl_alt_null", "stratum", "metric", "status", "n_base",
    "rows_sha256", "rank_level", "boundary", "stratum_boundary", "binding", "n_failed",
    "n_invalid", "n_alarm", "n_prealarm", "n_useful", "n_late", "n_no_alarm", "useful_recall",
    "prealarm_rate", "mean_loss", "mean_delay", "hold_n_base", "hold_n_alarm",
    "hold_n_invalid", "hold_risk", "reference_hold_n_base", "reference_hold_n_alarm",
    "reference_hold_n_invalid", "reference_hold_risk", "n_pairs", "deff", "delta", "se", "lo95",
    "hi95", "discordant_up", "discordant_down", "interval")


@dataclass(frozen=True)
class Screen:
    """E0 profile, cohort sizes in rows or base paths, and CAL levels of one run type."""
    profile: e0.Profile
    n_norm: int
    n_cal: int
    n_hold: int
    n_alt: int
    alphas: tuple


PRIMARY = Screen(e0.PRIMARY, 4096, 128, 256, 64, ALPHAS)
SMOKE = Screen(e0.SMOKE, 64, 19, 4, 2, (0.05,))


@dataclass(frozen=True, eq=False)
class Monitor:
    """One arm, bank and alpha: first hits by (cohort, stratum), empty without a threshold."""
    status: str
    threshold: Threshold = None
    hits: dict = field(default_factory=dict)


@dataclass(frozen=True, eq=False)
class ArmScreen:
    """One arm: status, table fields, failed path counts and monitors by (bank, alpha)."""
    status: str
    fields: dict
    failed: dict = field(default_factory=dict)
    monitors: dict = field(default_factory=dict)

    def monitor(self, bank, alpha):
        """The built monitor, or an empty one that carries the status of an unusable arm."""
        return self.monitors.get((bank, alpha), Monitor(self.status))


def setup_payload(screen):
    """Every fixed choice of one run type, as JSON types."""
    return {**asdict(screen), "seed": e0.SEED, "norm_replicate": NORM_REPLICATE,
            "ticks": TICKS, "onset": ONSET, "private_scale": PRIVATE_SCALE, "strata": STRATA,
            "target_kinds": TARGET_KINDS, "kl_levels": KL_LEVELS, "banks": BANKS,
            "widths": WIDTHS, "first_tick": FIRST_TICK, "loss_cap": LOSS_CAP,
            "references": REFERENCES, "path_batch": PATH_BATCH, "row_batch": ROW_BATCH,
            "deff": DEFF}


def load_e0(csv, directory, cell, profile):
    """Verified E0 (table, manifest) of one cell; any identity or digest mismatch raises."""
    data, recipe = Path(csv).read_bytes(), profile.recipe
    manifest = json.loads((Path(directory) / e0.MANIFEST).read_text())
    payload = json.dumps(e0.recipe_payload(profile), sort_keys=True)
    identity = {"profile": profile.name, "cell": cell, "seed": e0.SEED,
                "world_id": profile.world_id, "recipe_sha256": e0._sha256(payload.encode())}
    counts = {PRETRAIN: recipe.n_pretrain, PRE_DEV: recipe.n_pre_dev, NORM: profile.n_norm}
    expected = {**identity, "csv_sha256": e0._sha256(data), "counts": counts}
    found = {**manifest, "counts": {role: s["n"] for role, s in manifest["sets"].items()}}
    for name, value in expected.items():
        if found.get(name) != value:
            raise ValueError(f"E0 manifest {name} is {found.get(name)!r}, expected {value!r}")
    table = pd.read_csv(io.BytesIO(data), float_precision="round_trip")
    if list(zip(table["arm"], table["role"])) != list(product(e0.ARMS, e0.EVAL_ROLES)):
        raise ValueError("E0 table does not hold one row per arm and role")
    shared = {**identity, "n_pretrain": recipe.n_pretrain,
              "pretrain_sha256": manifest["sets"][PRETRAIN]["sha256"]}
    for name, value in shared.items():
        if set(table[name]) != {value}:
            raise ValueError(f"E0 table {name} does not match its manifest")
    return table, manifest


def _restore(arm, directory, pretrain, expected, device):
    """Encode function of one frozen arm whose state matches the E0 table digest."""
    if arm in e0.LEARNED_ARMS:
        record, checkpoint, model = e0.load_private_arm(directory, arm, device=device)
        digests, state = record["digests"], state_sha256(checkpoint.state)
        found = state, checkpoint.epoch, array_sha256(pretrain)
        if found != (digests["checkpoint"], record["selected_epoch"], digests["pretrain"]):
            raise ValueError(f"{arm} checkpoint does not match its manifest identity")

        def encode(rows):
            return _encode(model, *_inputs(checkpoint.normalizer, rows, device), ROW_BATCH)
    else:
        fields, encode = e0._linear(arm, pretrain)
        state = fields["state_sha256"]
    if state != expected:
        raise ValueError(f"{arm} state does not match the E0 table")
    return encode


def _draw(world, screen):
    """NORM rows and {(role, target kind, KL): (n, 375, 64)} observed base paths."""
    norm = sample_rows(world, NORM, screen.n_norm, replicate=NORM_REPLICATE)
    cohorts = {}
    for cohort, n in ((CAL_COHORT, screen.n_cal), (HOLD_COHORT, screen.n_hold)):
        cohorts[cohort] = np.stack(
            [sample_rows(world, cohort[0], TICKS, replicate=base) for base in range(n)])
    for kind, kl in product(TARGET_KINDS, KL_LEVELS):
        target = make_target(world, kind, kl)
        cohorts[ALT, kind, kl] = np.stack(
            [sample_pair(world, target, replicate=base)[1] for base in range(screen.n_alt)])
    return norm, cohorts


def apply_stratum(paths, stratum, nonlinear):
    """Observed (n, 375, 64) paths, with twice the private source scale from ONSET if asked.

    Nonlinear odd private columns observe asinh(source), so the source is what gets scaled.
    """
    if stratum == CLEAN:
        return paths
    if stratum != PRIVATE_SCALE_X2:
        raise ValueError(f"unknown stratum {stratum!r}, expected one of {STRATA}")
    scaled = paths.copy()
    scaled[:, ONSET:, SHARED_DIM:] *= PRIVATE_SCALE
    if nonlinear:
        odd = slice(SHARED_DIM + 1, None, 2)
        source = np.sinh(paths[:, ONSET:, odd])
        scaled[:, ONSET:, odd] = np.arcsinh(PRIVATE_SCALE * source)
    return scaled


def _score(encode, reference, paths, stratum, nonlinear):
    """{bank: (n, 375)} scores and (n,) path status of one cohort, encoded in path batches."""
    scores, status = [], []
    for start in range(0, len(paths), PATH_BATCH):
        batch = apply_stratum(paths[start:start + PATH_BATCH], stratum, nonlinear)
        rows = encode(batch.reshape(-1, OBS_DIM)).reshape(*batch.shape[:2], -1)
        part, labels = score_paths(reference, rows)
        scores.append(part)
        status.append(labels)
    banks = {bank: np.concatenate([part[bank] for part in scores]) for bank in BANKS}
    return banks, np.concatenate(status)


def _cal_status(maxima):
    if not all(np.isfinite(values).all() for values in maxima.values()):
        return CAL_INVALID
    if any(values.min() == values.max() for values in maxima.values()):
        return CAL_DEGENERATE
    return COMPLETE


def _measure(encode, fields, norm, cohorts, nonlinear, alphas):
    """ArmScreen of one encoder, with its reference from NORM and thresholds from CAL only."""
    embedding = encode(norm)
    if not np.isfinite(embedding).all():
        return ArmScreen(NORM_NONFINITE, fields)
    reference = fit_reference(embedding, NORM)
    fields = {**fields, "n_active": int(reference.active.sum())}
    if not reference.active.any():
        return ArmScreen(NORM_CONSTANT, fields)
    scores, failed, monitors = {}, {}, {}
    for key in product(cohorts, STRATA):
        scores[key], labels = _score(encode, reference, cohorts[key[0]], key[1], nonlinear)
        failed[key] = int((labels != OK).sum())
    bases = np.arange(len(cohorts[CAL_COHORT]))
    for bank in BANKS:
        maxima = {stratum: scores[CAL_COHORT, stratum][bank].max(axis=1) for stratum in STRATA}
        status = _cal_status(maxima)
        for alpha in alphas:
            if status != COMPLETE:
                monitors[bank, alpha] = Monitor(status)
                continue
            threshold = calibrate(maxima, bases, role=CAL, alpha=alpha)
            hits = {key: first_alarms(banks[bank], threshold)
                    for key, banks in scores.items() if key[0] != CAL_COHORT}
            monitors[bank, alpha] = Monitor(COMPLETE, threshold, hits)
    return ArmScreen(COMPLETE, fields, failed, monitors)


def _base_values(role, hits):
    """{metric: (n,) values} per base, NaN for a path that failed before any alarm."""
    if role == HOLD:
        values = {ALARM: hits > 0}
    else:
        outcome = alarm_outcomes(hits)
        values = {LOSS: outcome["loss"], USEFUL: outcome["useful"],
                  PREALARM: outcome["prealarm"]}
    return {metric: np.where(hits == INVALID, np.nan, v) for metric, v in values.items()}


def _outcome_fields(role, hits):
    fields = {"n_invalid": int((hits == INVALID).sum()), "n_alarm": int((hits > 0).sum()),
              "n_no_alarm": int((hits == NO_ALARM).sum())}
    if role == HOLD:
        return fields
    outcome, values = alarm_outcomes(hits), _base_values(role, hits)
    useful = outcome["useful"]
    timed = useful.any() and not fields["n_invalid"]
    return {**fields, "n_prealarm": int(outcome["prealarm"].sum()),
            "n_useful": int(useful.sum()), "n_late": int(outcome["late"].sum()),
            "useful_recall": values[USEFUL].mean(), "prealarm_rate": values[PREALARM].mean(),
            "mean_loss": values[LOSS].mean(),
            "mean_delay": outcome["delay"][useful].mean() if timed else None}


def _hold_fields(monitor, stratum):
    """Attained HOLD risk of one stratum, empty when the monitor has no threshold."""
    if not monitor.hits:
        return {}
    hits = {name: monitor.hits[HOLD_COHORT, name] for name in STRATA}
    report = horizon_risk(hits, np.arange(len(hits[stratum])), role=HOLD)[stratum]
    return {f"hold_{name}": value for name, value in report.items()}


def _locate(bank, alpha, cohort, stratum, sets):
    role, kind, kl = cohort
    return {"bank": bank, "alpha": alpha, "role": role, "target_kind": kind,
            "kl_alt_null": kl, "stratum": stratum, **sets[cohort]}


def _arm_rows(arm, screened, sets, alphas):
    for bank, alpha, cohort, stratum in product(BANKS, alphas, sets, STRATA):
        monitor = screened.monitor(bank, alpha)
        row = {"record": ARM, "arm": arm, "control": e0.CONTROLS[arm][0], **screened.fields,
               **_locate(bank, alpha, cohort, stratum, sets), "status": monitor.status,
               "n_failed": screened.failed.get((cohort, stratum))}
        if monitor.threshold is not None:
            threshold = monitor.threshold
            row.update(rank_level=threshold.rank_level, boundary=threshold.boundary,
                       stratum_boundary=threshold.stratum_boundaries[stratum],
                       binding=stratum in threshold.binding)
        if (cohort, stratum) in monitor.hits:
            row.update(_outcome_fields(cohort[0], monitor.hits[cohort, stratum]))
            row.update(_hold_fields(monitor, stratum))
        yield row


def _contrast(metric, pair):
    """Paired contrast of one metric, with SEM and interval half-widths scaled by sqrt(DEFF).

    The bounds move by an increment, so DEFF = 1.0 reproduces paired_contrast exactly.
    """
    left, right = (values[metric] for values in pair)
    n_pairs = int((np.isfinite(left) & np.isfinite(right)).sum())
    if n_pairs < len(left):
        return {"status": PAIR_INVALID, "n_pairs": n_pairs}
    fields = {"status": COMPLETE, "deff": DEFF,
              **paired_contrast(left, right, binary=metric != LOSS)}
    if fields["se"] is not None:
        scale = DEFF ** 0.5
        extra = (scale - 1.0) * (fields["hi95"] - fields["delta"])
        fields.update(se=scale * fields["se"], lo95=fields["lo95"] - extra,
                      hi95=fields["hi95"] + extra)
    return fields


def _contrast_rows(screens, sets, alphas, *, pairs=tuple((JEPA, arm) for arm in REFERENCES)):
    """First minus second arm of each pair on shared bases, with the attained HOLD risk of both."""
    cohorts = [cohort for cohort in sets if cohort != CAL_COHORT]
    for (arm, reference), bank, alpha, cohort, stratum in product(
            pairs, BANKS, alphas, cohorts, STRATA):
        role, key = cohort[0], (cohort, stratum)
        monitors = [screens[name].monitor(bank, alpha) for name in (arm, reference)]
        row = {"record": CONTRAST, "arm": arm, "reference_arm": reference,
               "status": PAIR_UNUSABLE, **_locate(bank, alpha, cohort, stratum, sets),
               **_hold_fields(monitors[0], stratum)}
        for name, value in _hold_fields(monitors[1], stratum).items():
            row[f"reference_{name}"] = value
        pair = [_base_values(role, monitor.hits[key]) for monitor in monitors if monitor.hits]
        for metric in METRICS[role]:
            measured = {}
            if len(pair) == 2:
                measured = {"rank_level": monitors[0].threshold.rank_level,
                            **_contrast(metric, pair)}
            yield {**row, "metric": metric, **measured}


def run_cell(cell, screen, csv, directory, *, device):
    """Screen every E0 arm of one cell; returns the long table and the setup payload.

    The encoder is never named here, so each model is freed before the next one loads.
    """
    device, profile = resolve_device(device), screen.profile
    e0_table, manifest = load_e0(csv, directory, cell, profile)
    world = make_world(e0.SEED, profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    pretrain = sample_rows(world, PRETRAIN, profile.recipe.n_pretrain)
    if array_sha256(pretrain) != manifest["sets"][PRETRAIN]["sha256"]:
        raise ValueError("PRETRAIN rows do not reproduce the E0 digest")
    norm, cohorts = _draw(world, screen)
    sets = {cohort: {"n_base": len(paths), "rows_sha256": array_sha256(paths)}
            for cohort, paths in cohorts.items()}
    setup = setup_payload(screen)
    identity = {"profile": profile.name, "cell": cell, "seed": e0.SEED,
                "world_id": profile.world_id, "device": str(device),
                "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
                "recipe_sha256": manifest["recipe_sha256"],
                "e0_csv_sha256": manifest["csv_sha256"], "norm_sha256": array_sha256(norm),
                "norm_replicate": NORM_REPLICATE, "n_norm": screen.n_norm,
                "n_cal": screen.n_cal, "n_hold": screen.n_hold, "n_alt": screen.n_alt}
    screens, rows = {}, []
    for arm in e0.ARMS:
        started, tabled = time.perf_counter(), e0_table[e0_table["arm"] == arm]
        fields = {"dim": int(tabled["dim"].iloc[0]),
                  "state_sha256": tabled["state_sha256"].iloc[0]}
        rejected = tabled.loc[tabled["status"] != COMPLETE, "status"]
        if len(rejected):
            screens[arm] = ArmScreen(rejected.iloc[0], fields)
        else:
            screens[arm] = _measure(
                _restore(arm, directory, pretrain, fields["state_sha256"], device),
                fields, norm, cohorts, world.nonlinear, screen.alphas)
        rows.extend(_arm_rows(arm, screens[arm], sets, screen.alphas))
        print(f"{arm} status={screens[arm].status} "
              f"seconds={time.perf_counter() - started:.1f}", flush=True)
    rows.extend(_contrast_rows(screens, sets, screen.alphas))
    table = pd.DataFrame([{**identity, **row} for row in rows], columns=list(COLUMNS))
    return table, setup


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="R0 frozen representation screen of one cell")
    parser.add_argument("--cell", choices=e0.CELLS, required=True)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--e0-csv", type=Path, required=True, help="published E0 table")
    parser.add_argument("--e0-checkpoint-dir", type=Path, required=True,
                        help="private E0 directory of the same run")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true", help="small run on the E0 smoke world")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table, setup = run_cell(
        args.cell, SMOKE if args.smoke else PRIMARY, args.e0_csv, args.e0_checkpoint_dir,
        device=args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"columns={','.join(table)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

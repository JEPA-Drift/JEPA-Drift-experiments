"""L08 known static masks against complete inputs on the L04 pilot, one cell per run.

CLI: python -m experiments.dec26_l4_l08 --cell CELL --device DEVICE --output CSV [--smoke]
Production runs the L01 pilot unit only. --smoke uses the reserved smoke world with reduced
sizes and one alpha. Exit status is 0 for a published table, even when an arm failed, so read
the status column. An error or interrupt publishes nothing, and nothing is overwritten.

Patterns: PATTERN_0 is the S1 pattern of the world and PATTERN_1 the same rule at code 1. Both
are drawn before any fit, keyed by world only and equal in both cells. The columns are known
and absent at every tick of every role. An unexpected mask is out of scope.

Encoders: each neural arm gets one L03 final fit on complete rows. That restored encoder and
its normalizer serve every condition and readout. With a pattern, only the observed columns
enter the encoder, as in S1: MEAN pools their latents, and TOKEN_PCA is refitted on those of
PRETRAIN. The FIT rows of NO_ABSENCE carry the digests to compare with L04.

Monitor: each condition takes its reference from NORM and its thresholds from CLEAN CAL, on the
mean bank. L04 thresholds also cover PRIVATE_SCALE_X2, so boundaries and losses are not those
of L04. All conditions share the NORM, CAL, HOLD and ALT draws. HOLD and ALT select nothing.

Table: FIT rows, ARM rows with the ALT outcomes and HOLD risk of one condition, then one
INTERACTION row and its BASE rows per pattern, readout, reference arm and alpha. The arm is
JEPA. The interaction_loss of one ALT base is (arm_masked - arm_full) minus (reference_masked -
reference_full) in capped loss, so a positive value means the mask costs JEPA more. delta is
its mean, with the R0 paired interval at deff 1.0. Hit -1 is a missed change, 0 a failed path.

Withheld: PAIR_UNUSABLE is a side without a threshold and PAIR_INVALID a path that failed before
an alarm. delta is then empty, and n_pairs counts the usable bases.

Headroom: n_cap counts losses equal to LOSS_CAP, which are prealarm, late and missed paths and a
useful alarm at the last useful tick. n_headroom counts bases where a complete side is below
the cap. Without one the row is labeled NO_HEADROOM, and its delta is only descriptive.

Limits: one world, one initialization and two patterns. Rows share bases and JEPA sides, the two
cells share source draws, and intervals are not adjusted for the number of rows.
"""
import argparse
import json
from dataclasses import asdict
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import masked_night_conditional_run as y2
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_missing_stress as s1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import MEAN_8, PROTOCOL, READOUTS
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, KL_LEVELS, NONLINEAR_SHARED, NORM, OBS_DIM, PRE_DEV, PRETRAIN, TICKS,
    _rng, make_target, make_world, sample_pair, sample_rows)
from experiments.masked_night_data import MEAN as MEAN_DRIFT
from experiments.masked_night_monitor import (
    FIRST_TICK, LOSS_CAP, MEAN_BANK, OK, WIDTHS, alarm_outcomes, first_alarms, fit_reference)
from experiments.masked_night_readout_ablation import fit_token_pca
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256, fit_arm, restore_arm)
from experiments.masked_night_train import (
    COMPLETE, INCOMPLETE_INTERRUPTED, _chunks, _inputs, resolve_device)

ARMS = (JEPA, RECONSTRUCTION, FROZEN_RANDOM, SHUFFLED_JEPA)
COMPARATORS = ARMS[1:]
NO_ABSENCE, PATTERN_0, PATTERN_1 = s1.NO_ABSENCE, "PATTERN_0", "PATTERN_1"
NORM_REPLICATE, PATH_REPLICATE = 4, 30000
KL = KL_LEVELS[1]
DESIGN, BASE, INTERACTION = "KNOWN_MASK_INTERACTION", "BASE", "INTERACTION"
HEADROOM, NO_HEADROOM = "HEADROOM", "NO_HEADROOM"
SIDES = ("arm_masked", "arm_full", "reference_masked", "reference_full")
OUTCOMES = ("prealarm", "useful", "late", "no_alarm", "invalid")
SIDE_FIELDS = (
    "n_useful", "n_prealarm", "n_late", "n_no_alarm", "n_invalid", "n_cap", "mean_loss",
    "hold_n_alarm", "hold_n_invalid", "hold_risk")
DESCRIBED = ("dim", "n_active", "state_sha256", "readout_sha256")
COLUMNS = (
    "source", "protocol", "design", "scope", "profile", "cell", "seed", "world_id", "init_id",
    "device", "setup_sha256", "recipe_sha256", "pretrain_sha256", "pre_dev_sha256",
    "norm_sha256", "cal_sha256", "hold_sha256", "alt_sha256", "norm_replicate",
    "path_replicate_start", "n_norm", "n_cal", "n_hold", "n_alt", "target_kind", "kl_alt_null",
    "stratum", "bank", "record", "pattern", "absent_columns", "readout", "arm", "reference_arm",
    "control", "loss_units", "encoder_fit_role", "readout_fit_role", *DESCRIBED,
    "normalizer_sha256", "fitted_pretrain_sha256", "initial_encoder_sha256", "checkpoint_rule",
    "checkpoint_epoch", "updates", "budget_updates", "epochs_scored", "last_mse",
    "last_target_variance", "alpha", "role", "status", "rank_level", "boundary", "cal_n_failed",
    "hold_n_failed", "alt_n_failed", "n_alarm", "n_useful", "n_prealarm", "n_late",
    "n_no_alarm", "n_invalid", "n_cap", "useful_recall", "prealarm_rate", "mean_loss",
    "mean_delay", "hold_n_base", "hold_n_alarm", "hold_n_invalid", "hold_risk", "n_pairs",
    "deff", "delta", "se", "lo95", "hi95", "interval", "arm_n_both_cap",
    "reference_n_both_cap", "n_all_cap", "n_headroom", "headroom",
    *(f"{side}_{name}" for side in SIDES for name in ("status", *SIDE_FIELDS)),
    "base", "interaction_loss",
    *(f"{side}_{name}" for side in SIDES for name in ("hit", "outcome", "loss")))


def mask_patterns(world_id):
    """{pattern: sorted absent columns} of one world, raising if the two patterns coincide."""
    rng = _rng(e0.SEED, s1._PATTERN_KEY, world_id, 1)
    second = tuple(sorted(rng.choice(OBS_DIM, s1.N_ABSENT, replace=False).tolist()))
    patterns = {PATTERN_0: s1.absent_columns(world_id), PATTERN_1: second}
    if len(set(patterns.values())) < len(patterns):
        raise ValueError(f"the mask patterns of world {world_id} are duplicates")
    return patterns


def fit_encoder(arm, rows, profile, init_id, device):
    """(FIT fields, restored model, normalizer) of one L03 final fit, None twice if it failed."""
    # ponytail: repeats l03._neural, which hides its model; share it if another run needs one.
    result = fit_arm(arm, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN,
                     pre_dev_role=PRE_DEV, seed=e0.SEED, world_id=profile.world_id,
                     recipe=profile.recipe, architecture=e0.ARCHITECTURE, device=device,
                     init_id=init_id, final=True)
    fit, digests = result.fit, result.digests
    if fit.status == INCOMPLETE_INTERRUPTED:
        raise KeyboardInterrupt(f"{arm} was interrupted")
    l03.check_final(result, profile.recipe)
    fields = {"status": fit.status, "checkpoint_epoch": result.selected_epoch,
              "updates": fit.updates, "budget_updates": fit.budget,
              "epochs_scored": len(fit.scores),
              "fitted_pretrain_sha256": digests["fitted_pretrain"],
              "initial_encoder_sha256": digests["initial_encoder"],
              "state_sha256": digests["checkpoint"]}
    if fit.budget:
        fields["checkpoint_rule"] = PROTOCOL.checkpoint_rule
    if fit.scores:
        last = fit.scores[-1]
        fields.update(last_mse=last.mse, last_target_variance=last.target_variance)
    if fit.status != COMPLETE:
        return fields, None, None
    normalizer = fit.checkpoint.normalizer
    moments = array_sha256(normalizer.mean) + array_sha256(normalizer.scale)
    fields["normalizer_sha256"] = e0._sha256(moments.encode())
    return fields, restore_arm(arm, fit.checkpoint, device=device), normalizer


def absent_readout(readout, fields, model, normalizer, pretrain, absent, device):
    """FIT fields and encode of one readout of the observed columns, None if it is unusable."""
    encoder = getattr(model, "online", model)
    observed = np.setdiff1d(np.arange(OBS_DIM), absent)

    @torch.no_grad()
    def latents(rows):
        """Online latents (n, 48, 8) of the observed columns, without any absent value."""
        inputs = _inputs(normalizer, s1._blank(rows, absent), device)
        parts = [encoder(*chunk, observed) for chunk in _chunks(*inputs, r0.ROW_BATCH)]
        return torch.cat(parts).cpu().numpy()

    fitted = latents(pretrain)
    if not np.isfinite(fitted).all():
        return {**fields, "status": l03.READOUT_NONFINITE}, None
    if readout == MEAN_8:
        return fields, lambda rows: latents(rows).mean(axis=1)
    center, basis = fit_token_pca(fitted.reshape(len(fitted), -1))
    state = array_sha256(center) + array_sha256(basis)
    fields = {**fields, "readout_sha256": e0._sha256(state.encode())}
    return fields, lambda rows: (latents(rows).reshape(len(rows), -1) - center) @ basis


def freeze_conditions(cell, profile, init_id, conditions, *, device):
    """{(condition, readout, arm): (FIT fields, encode)}, from one fit per arm."""
    rows, frozen = a1._fit_rows(cell, profile), {}
    digests = {"pretrain_sha256": array_sha256(rows[PRETRAIN]),
               "pre_dev_sha256": array_sha256(rows[PRE_DEV])}
    for arm in ARMS:
        fitted, model, normalizer = fit_encoder(arm, rows, profile, init_id, device)
        control, loss_units = e0.CONTROLS[arm]
        for (condition, absent), readout in product(conditions.items(), READOUTS):
            encode, fields = None, {
                "dim": readout.dim, "control": control, "loss_units": loss_units,
                "encoder_fit_role": PRETRAIN,
                "readout_fit_role": l03.READOUT_FIT_ROLES[readout.name], **fitted, **digests}
            if model is not None:
                owner = readout, fields, model, normalizer, rows[PRETRAIN]
                fields, encode = (absent_readout(*owner, absent, device) if absent
                                  else l03._freeze_readout(*owner, device))
            frozen[condition, readout.name, arm] = fields, encode
            print(f"{condition} {readout.name} {arm} fit={fields['status']}", flush=True)
    if len({fields["initial_encoder_sha256"] for fields, _ in frozen.values()}) != 1:
        raise ValueError("encoder arms do not share one initial encoder")
    return frozen


def draw_paths(cell, screen):
    """NORM rows and {role: (n, 375, 64) observed paths}, shared by every condition."""
    world = make_world(e0.SEED, screen.profile.world_id, nonlinear=cell == NONLINEAR_SHARED)
    norm = sample_rows(world, NORM, screen.n_norm, replicate=NORM_REPLICATE)
    paths = {role: np.stack([sample_rows(world, role, TICKS, replicate=PATH_REPLICATE + base)
                             for base in range(n)])
             for role, n in ((CAL, screen.n_cal), (HOLD, screen.n_hold))}
    target = make_target(world, MEAN_DRIFT, KL)
    paths[ALT] = np.stack([sample_pair(world, target, replicate=PATH_REPLICATE + base)[1]
                           for base in range(screen.n_alt)])
    return norm, paths


def measure(encode, fields, norm, paths, nonlinear, alphas):
    """ArmScreen of one condition: reference from NORM, thresholds from its CLEAN CAL."""
    embedding = encode(norm)
    if not np.isfinite(embedding).all():
        return r0.ArmScreen(r0.NORM_NONFINITE, fields)
    reference = fit_reference(embedding, NORM)
    fields = {**fields, "n_active": int(reference.active.sum())}
    if not reference.active.any():
        return r0.ArmScreen(r0.NORM_CONSTANT, fields)
    scores, failed, monitors = {}, {}, {}
    for role, cohort in paths.items():
        banks, labels = r0._score(encode, reference, cohort, CLEAN, nonlinear)
        scores[role], failed[role] = banks[MEAN_BANK], int((labels != OK).sum())
    status = r0._cal_status({CLEAN: scores[CAL].max(axis=1)})
    for alpha in alphas:
        monitors[MEAN_BANK, alpha] = r0.Monitor(status)
        if status == COMPLETE:
            threshold = y2.calibrate_scores(
                {CLEAN: scores[CAL]}, np.arange(len(scores[CAL])), role=CAL, alpha=alpha)
            hits = {role: first_alarms(scores[role], threshold) for role in (HOLD, ALT)}
            monitors[MEAN_BANK, alpha] = r0.Monitor(COMPLETE, threshold, hits)
    return r0.ArmScreen(COMPLETE, fields, failed, monitors)


def classify(hits):
    """First-hit class of every ALT path, as an upper-case name of OUTCOMES."""
    outcome = alarm_outcomes(hits)
    return np.select([outcome[name] for name in OUTCOMES],
                     [name.upper() for name in OUTCOMES], default="")


def _side_fields(monitor):
    """ALT outcome counts, loss-cap count and attained HOLD risk of one built monitor."""
    hits, held = monitor.hits[ALT], monitor.hits[HOLD]
    loss = r0._base_values(ALT, hits)[r0.LOSS]
    risk = y2.hold_risk({CLEAN: held}, np.arange(len(held)), role=HOLD)[CLEAN]
    return {**r0._outcome_fields(ALT, hits), "n_cap": int((loss == LOSS_CAP).sum()),
            **{f"hold_{name}": value for name, value in risk.items()}}


def compare(monitors, n_base):
    """(INTERACTION fields, BASE rows) of the four SIDES monitors at one alpha."""
    fields, columns = {}, {"base": np.arange(n_base)}
    losses = {side: np.full(n_base, np.nan) for side in SIDES}
    for side in SIDES:
        monitor = monitors[side]
        fields[f"{side}_status"] = monitor.status
        if not monitor.hits:
            continue
        hits, measured = monitor.hits[ALT], _side_fields(monitor)
        if len(hits) != n_base:
            raise ValueError(f"{side} does not cover the {n_base} shared ALT bases")
        losses[side] = r0._base_values(ALT, hits)[r0.LOSS]
        columns.update({f"{side}_hit": hits, f"{side}_outcome": classify(hits),
                        f"{side}_loss": losses[side]})
        fields.update({f"{side}_{name}": measured[name] for name in SIDE_FIELDS})
    arm, reference = (losses[f"{owner}_masked"] - losses[f"{owner}_full"]
                      for owner in ("arm", "reference"))
    interaction = arm - reference
    usable = np.isfinite(interaction)
    fields.update({"n_pairs": int(usable.sum()),
                   **r0._contrast(r0.LOSS, ({r0.LOSS: arm}, {r0.LOSS: reference}))})
    if not all(monitor.hits for monitor in monitors.values()):
        fields["status"] = r0.PAIR_UNUSABLE
    cap = {side: loss == LOSS_CAP for side, loss in losses.items()}
    for owner in ("arm", "reference"):
        sides = f"{owner}_masked", f"{owner}_full"
        if all(monitors[side].hits for side in sides):
            fields[f"{owner}_n_both_cap"] = int((cap[sides[0]] & cap[sides[1]]).sum())
    if fields["status"] == COMPLETE:
        room = ~(cap["arm_full"] & cap["reference_full"])
        fields.update(n_all_cap=int(np.all(list(cap.values()), axis=0).sum()),
                      n_headroom=int(room.sum()),
                      headroom=HEADROOM if room.any() else NO_HEADROOM)
    columns.update(status=np.where(usable, COMPLETE, fields["status"]),
                   interaction_loss=interaction)
    return fields, [dict(zip(columns, values)) for values in zip(*columns.values())]


def _locate(key, conditions):
    """Key columns of one (condition, readout, arm)."""
    condition, readout, arm = key
    absent = "/".join(map(str, conditions[condition])) or NO_ABSENCE
    return {"pattern": condition, "absent_columns": absent, "readout": readout, "arm": arm}


def _arm_row(screened, alpha):
    """ARM measurements of one condition at one alpha, empty without a threshold."""
    monitor = screened.monitor(MEAN_BANK, alpha)
    row = {"record": r0.ARM, "role": ALT, "alpha": alpha, "status": monitor.status,
           **{name: screened.fields.get(name) for name in DESCRIBED},
           **{f"{role.lower()}_n_failed": count for role, count in screened.failed.items()}}
    if monitor.hits:
        row.update(rank_level=monitor.threshold.rank_level,
                   boundary=monitor.threshold.boundary, **_side_fields(monitor))
    return row


def _comparison_rows(screens, conditions, screen):
    """The INTERACTION row of every fixed comparison, each followed by its BASE rows."""
    patterns = [name for name in conditions if name != NO_ABSENCE]
    for pattern, readout, reference, alpha in product(
            patterns, READOUTS, COMPARATORS, screen.alphas):
        owners = product((JEPA, reference), (pattern, NO_ABSENCE))
        monitors = {side: screens[condition, readout.name, arm].monitor(MEAN_BANK, alpha)
                    for side, (arm, condition) in zip(SIDES, owners)}
        located = {**_locate((pattern, readout.name, JEPA), conditions),
                   "reference_arm": reference, "alpha": alpha, "role": ALT}
        fields, bases = compare(monitors, screen.n_alt)
        yield {"record": INTERACTION, **located, **fields}
        yield from ({"record": BASE, **located, **row} for row in bases)


def run_cell(cell, *, device, smoke=False):
    """Fit, freeze, then screen one cell of the pilot or smoke world; returns table and setup."""
    if cell not in PROTOCOL.cells:
        raise ValueError(f"unknown cell {cell!r}, expected one of {PROTOCOL.cells}")
    screen = l03.screen_for(None if smoke else PROTOCOL.pilot)
    device, profile, init_id = resolve_device(device), screen.profile, PROTOCOL.pilot.init_id
    conditions = {NO_ABSENCE: (), **mask_patterns(profile.world_id)}
    frozen = freeze_conditions(cell, profile, init_id, conditions, device=device)
    norm, paths = draw_paths(cell, screen)
    screens, rows = {}, []
    for key, (fields, encode) in frozen.items():
        rows.append({"record": l03.FIT, "role": PRETRAIN, **_locate(key, conditions), **fields})
        screens[key] = r0.ArmScreen(fields["status"], fields)
        if encode is not None:
            screens[key] = measure(
                encode, fields, norm, paths, cell == NONLINEAR_SHARED, screen.alphas)
        print(f"{' '.join(key)} status={screens[key].status}", flush=True)
    rows.extend({**_locate(key, conditions), **_arm_row(screened, alpha)}
                for (key, screened), alpha in product(screens.items(), screen.alphas))
    rows.extend(_comparison_rows(screens, conditions, screen))
    setup = {**asdict(screen), "seed": e0.SEED, "init_id": init_id, "design": DESIGN,
             "conditions": conditions, "readouts": [readout.name for readout in READOUTS],
             "arms": ARMS, "comparators": COMPARATORS, "norm_replicate": NORM_REPLICATE,
             "path_replicate_start": PATH_REPLICATE, "target_kind": MEAN_DRIFT,
             "kl_alt_null": KL, "stratum": CLEAN, "bank": MEAN_BANK, "widths": WIDTHS,
             "first_tick": FIRST_TICK, "ticks": TICKS, "loss_cap": LOSS_CAP, "deff": r0.DEFF,
             "path_batch": r0.PATH_BATCH, "row_batch": r0.ROW_BATCH,
             "checkpoint_rule": PROTOCOL.checkpoint_rule}
    recipe = json.dumps(e0.recipe_payload(profile), sort_keys=True)
    identity = {"source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME, "design": DESIGN,
                "scope": l03.SMOKE_ONLY if smoke else l03.PILOT_MECHANISTIC,
                "profile": profile.name, "cell": cell, "seed": e0.SEED,
                "world_id": profile.world_id, "init_id": init_id, "device": str(device),
                "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
                "recipe_sha256": e0._sha256(recipe.encode()),
                "pretrain_sha256": rows[0]["pretrain_sha256"],
                "pre_dev_sha256": rows[0]["pre_dev_sha256"], "norm_sha256": array_sha256(norm),
                **{f"{role.lower()}_sha256": array_sha256(x) for role, x in paths.items()},
                "norm_replicate": NORM_REPLICATE, "path_replicate_start": PATH_REPLICATE,
                "n_norm": screen.n_norm, "n_cal": screen.n_cal, "n_hold": screen.n_hold,
                "n_alt": screen.n_alt, "target_kind": MEAN_DRIFT, "kl_alt_null": KL,
                "stratum": CLEAN, "bank": MEAN_BANK}
    table = pd.DataFrame([{**identity, **row} for row in rows], columns=list(COLUMNS))
    return table, setup


def main(argv=None):
    """Run one cell from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L08 known-mask loss interaction of one cell")
    parser.add_argument("--cell", choices=PROTOCOL.cells, required=True)
    parser.add_argument("--device", required=True, help="cpu or cuda[:index], never a fallback")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    parser.add_argument("--smoke", action="store_true", help="reduced run on the smoke world")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table, setup = run_cell(args.cell, device=args.device, smoke=args.smoke)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

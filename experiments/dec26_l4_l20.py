"""L20 REG token toggle of the compact masked JEPA on one linear world.

CLI: python -m experiments.dec26_l4_l20 --source-csv CSV --checkpoint-dir DIR --device cuda:0
     --output CSV
Exit status is 0 for a published table, even when the REG-off fit failed, so read the status
columns. An identity or digest mismatch or an interrupt publishes nothing, and nothing is
overwritten. The table is aggregate: no state, path or data row is written.

Published method: T-JEPA (Thimonier et al., ICLR 2025, sections 3, 4.1, 5.2 and Appendix H) has
a masked context, an EMA teacher that encodes the full row before target selection, and a REG
token in both encoders that is dropped from the predictor input and the target. Its REG ablation
is on Jannis, with validation linear probes and a task-adapted downstream projection. Official
code revision: 98dda991dd5e5d12266b3557aa80a33c4e0a6606.

Model here: masked_night_jepa keeps the masked context, the target order and the EMA teacher. It
has one shared numeric tokenizer, one mask pair per batch, a compact predictor that queries
online column identities, 8 latents per token, a fixed last epoch and an unsupervised TOKEN_PCA
readout. The table asks whether the published REG effect transfers to this model and world. It
is a fixed-world architecture diagnostic and neither reproduces nor refutes the paper.

Toggle: REG_ON is the L13 JEPA state, verified through L12 against the exact L05 table. REG_OFF
is one new fit with use_reg=False and no other change. REG enters the attention sequences of
REG_ON only, and neither arm outputs a REG feature. All other initial parameters must be
bit-identical before the fit starts. schedule_sha256 covers the row order and masks of every
update and dev_masks_sha256 the scoring masks, both replayed from the shared recipe.
recipe_sha256 is the L05 payload with REG on, so architecture_sha256 is given for each arm.

Status: a finite fit keeps its last state whatever its score, and a nonfinite one keeps its
status. checkpoint_status is COMPLETE only for a viable PRE_DEV score and a TOKEN_PCA rank of 8.
Any other state is reported without a monitor, so its pairs are PAIR_UNUSABLE. An unviable state
gets no readout. Both final states are scored here by one function. embedding_rank is of the
pooled PRE_DEV latents, token_rank of their 512 column tokens, and rank is that of the readout.
REG_OFF_TRAJECTORY rows are the logged PRE_DEV scores of the new fit only. No REG_ON trajectory
was retained, so none is given, and source_mse is the last score that L05 logged for REG_ON.

Cohorts: NORM is replicate 8, and base b of CAL, HOLD or ALT is replicate 86000 + b of its role.
NORM sets each reference and CAL each threshold, per arm, before HOLD and ALT are drawn.

Table: FIT, ARM and CONTRAST rows follow L12. An alarm before onset_tick is the first hit of its
path and costs the full loss_cap. CONTRAST rows are REG_OFF minus REG_ON on shared bases, so a
negative LOSS delta favors REG_OFF. Read them beside both attained HOLD risks. Intervals
condition on one world, one initialization, both fits and CAL, and rows are dependent.
"""
import argparse
import json
from dataclasses import asdict
from functools import partial
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l19 as l19
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1
from experiments.dec26_l4_l13 import pair_sha256
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, NORM, PRE_DEV, PRETRAIN, TICKS, make_target, make_world, sample_pair,
    sample_rows)
from experiments.masked_night_jepa import MaskedJEPA
from experiments.masked_night_monitor import MEAN_BANK, OK, first_alarms
from experiments.masked_night_readout_ablation import column_latents
from experiments.masked_night_reconstruction import JEPA, array_sha256, state_sha256
from experiments.masked_night_train import COMPLETE

STUDY, WIDTH = l12.PRIMARY, l12.DIMS[0]
REG_ON, REG_OFF = "REG_ON", "REG_OFF"
VARIANTS, PAIR = (REG_ON, REG_OFF), (REG_OFF, REG_ON)
ARCHITECTURES = {REG_ON: dict(e0.ARCHITECTURE), REG_OFF: {**e0.ARCHITECTURE, "use_reg": False}}
REG_PARAMETERS = ("online.reg", "teacher.reg")
CONTROLS = {REG_ON: e0.CONTROLS[JEPA][0], REG_OFF: "REG_ABLATION"}
ORIGINS = {REG_ON: "L13_STATE", REG_OFF: "NEW_FIT"}
NORM_REPLICATE, FIRST_REPLICATE = 8, 86000
DESIGN, TRAJECTORY = "REG_TOGGLE", "REG_OFF_TRAJECTORY"
SCORE_NONFINITE = "SCORE_NONFINITE"
COLLAPSED_TARGET, COLLAPSED_PREDICTION = "COLLAPSED_TARGET", "COLLAPSED_PREDICTION"
DIGESTS = ("state_sha256", "normalizer_sha256", "readout_sha256")
SIDE = (
    "variant", "use_reg", "arm", "readout", "rank", "control", "state_origin",
    "architecture_sha256", "checkpoint_epoch", "updates", "checkpoint_status", *l03.OWNED)
COLUMNS = (
    "source", "protocol", "scope", "design", "profile", "cell", "seed", "world_id", "init_id",
    "device", "setup_sha256", "recipe_sha256", "source_csv_sha256", "manifest_sha256",
    "n_pretrain", "pretrain_sha256", "n_pre_dev", "pre_dev_sha256", "common_init_sha256",
    "n_common_init", "schedule_sha256", "dev_masks_sha256", "norm_sha256", "norm_replicate",
    "n_norm", "n_cal", "n_hold", "n_alt", "bank", "stratum", *l12.HORIZON, "record", "width",
    *SIDE, *(f"reference_{name}" for name in SIDE), "initial_encoder_sha256",
    "initial_state_sha256", "fit_status", "fit_updates", "budget_updates", "loss_units",
    "scored_epoch", "scored_updates", *l19.SCORE, "viable", "embedding_rank", "effective_rank",
    "token_rank", "token_effective_rank", "source_mse", "source_target_variance", "role",
    "n_base", "first_replicate", "rows_sha256", "target_kind", "kl_alt_null", "alpha", "metric",
    "status", "n_active", "rank_level", "boundary", "n_failed", "n_invalid", "n_alarm",
    "n_prealarm", "n_useful", "n_late", "n_no_alarm", "useful_recall", "prealarm_rate",
    "mean_loss", "mean_delay", *l12.RISK, *(f"reference_{name}" for name in l12.RISK),
    "n_pairs", "deff", "delta", "se", "lo95", "hi95", "discordant_up", "discordant_down",
    "interval")


def common_initialization(study):
    """Shared digest fields and {variant: digest fields} of both replayed initial models."""
    states, encoders = {}, {}
    for variant, architecture in ARCHITECTURES.items():
        generator = a0.initial_generator(e0.SEED, study.screen.profile.world_id, study.init_id)
        model = MaskedJEPA(generator, **architecture)
        states[variant] = a0._cpu_state(model)
        encoders[variant] = state_sha256(model.online.state_dict())
    on, off = states[REG_ON], states[REG_OFF]
    l12._match("REG_ON initial parameters", sorted(on), sorted([*off, *REG_PARAMETERS]))
    for name, tensor in off.items():
        l12._match(f"REG_OFF initial {name}", array_sha256(tensor), array_sha256(on[name]))
    common = {"common_init_sha256": state_sha256(off), "n_common_init": len(off)}
    return common, {variant: {"initial_encoder_sha256": encoders[variant],
                              "initial_state_sha256": state_sha256(states[variant])}
                    for variant in VARIANTS}


def schedule_digests(profile):
    """Digests of the rows and masks of every update and of the fixed PRE_DEV masks."""
    recipe, world_id = profile.recipe, profile.world_id
    updates = [part for rows, mask in j1.training_batches(recipe, e0.SEED, world_id)
               for part in (rows, mask.context, mask.target)]
    masks = [part for mask in j1.fixed_masks(recipe, e0.SEED, world_id)
             for part in (mask.context, mask.target)]
    return {name: e0._sha256("".join(map(array_sha256, parts)).encode())
            for name, parts in (("schedule_sha256", updates), ("dev_masks_sha256", masks))}


def variant_fields(variant, initial):
    """Identity fields of one arm; only use_reg and what follows from it differ."""
    architecture = ARCHITECTURES[variant]
    payload = json.dumps(architecture, sort_keys=True)
    return {"variant": variant, "use_reg": architecture["use_reg"], "control": CONTROLS[variant],
            "state_origin": ORIGINS[variant], "architecture_sha256": e0._sha256(payload.encode()),
            "loss_units": e0.CONTROLS[JEPA][1], **initial[variant]}


def score_status(score):
    """COMPLETE for a viable score, otherwise an explicit nonfinite or collapsed status."""
    if not j1._finite_score(score):
        return SCORE_NONFINITE
    if score.viable:
        return COMPLETE
    return COLLAPSED_TARGET if score.degenerate_constant else COLLAPSED_PREDICTION


def score_fields(score, recipe):
    """PRE_DEV diagnostics of one scored epoch."""
    return {**{name: getattr(score, name) for name in l19.SCORE}, "viable": score.viable,
            "embedding_rank": score.rank, "effective_rank": score.effective_rank,
            "scored_epoch": score.epoch,
            "scored_updates": score.epoch * (recipe.updates // recipe.epochs)}


def unusable_state(fields, status):
    """State that is reported without a readout and never screened."""
    fields = l12._fields(JEPA, l12.TOKEN, WIDTH, None, **fields)
    return l19.State({**fields, "readout_fit_role": l03.NOT_FITTED, "checkpoint_status": status},
                     None)


def freeze_state(checkpoint, fields, rows, profile, device):
    """State of one final checkpoint, with a family only if its score and readout are usable."""
    recipe, normalizer = profile.recipe, checkpoint.normalizer
    model = a0.restore_arm(JEPA, checkpoint, device=device)
    masks = j1.fixed_masks(recipe, e0.SEED, profile.world_id)
    score = j1.score_checkpoint(
        model, *j1._inputs(normalizer, rows[PRE_DEV], device), masks, epoch=checkpoint.epoch,
        batch_size=recipe.batch_size)
    encode = partial(column_latents, model, normalizer, device=device)
    token_rank, token_effective_rank = j1.embedding_rank(encode(rows[PRE_DEV]))
    fields = {**fields, **score_fields(score, recipe), "token_rank": token_rank,
              "token_effective_rank": token_effective_rank,
              "checkpoint_epoch": checkpoint.epoch, "updates": checkpoint.update,
              "state_sha256": state_sha256(checkpoint.state),
              "normalizer_sha256": pair_sha256(normalizer.mean, normalizer.scale)}
    status = score_status(score)
    if status == COMPLETE and not np.isfinite(encode(rows[PRETRAIN])).all():
        status = l03.READOUT_NONFINITE
    if status != COMPLETE:
        return unusable_state(fields, status)
    family = l19.narrow([l12.token_family(JEPA, encode, rows[PRETRAIN], fields)], JEPA)
    (view,) = family.views.values()
    if view.fields["rank"] < WIDTH:
        return l19.State({**view.fields, "checkpoint_status": l19.RANK_DEFICIENT}, None)
    return l19.State({**view.fields, "checkpoint_status": COMPLETE}, family)


def reuse_reg_on(study, source_csv, directory, rows, initial, device):
    """REG_ON State of the verified L13 checkpoint, with the L12 provenance of both inputs."""
    source = l19.check_source(study, source_csv, rows, device)[JEPA]
    families, provenance = l12.freeze_families(study, source_csv, directory, device)
    (view,) = l19.narrow(families, JEPA).views.values()
    name = "initial_encoder_sha256"
    l12._match("REG_ON initial encoder", initial[REG_ON][name], view.fields[name])
    checkpoint = e0.load_private_arm(directory, JEPA, device=device)[1]
    fields = {**variant_fields(REG_ON, initial), "fit_status": COMPLETE,
              "fit_updates": checkpoint.update, "source_mse": source["last_mse"],
              "source_target_variance": source["last_target_variance"]}
    state = freeze_state(checkpoint, fields, rows, study.screen.profile, device)
    for name in DIGESTS:
        if name in state.fields:
            l12._match(f"REG_ON {name}", state.fields[name], view.fields[name])
    return l19.State({**state.fields, **view.fields}, state.family), provenance


def fit_reg_off(study, rows, initial, device):
    """REG_OFF State after the whole budget and its ArmResult, from the only fit of this run."""
    profile = study.screen.profile
    result = a0.fit_arm(
        JEPA, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV,
        seed=e0.SEED, world_id=profile.world_id, recipe=profile.recipe,
        architecture=ARCHITECTURES[REG_OFF], device=device, init_id=study.init_id, final=True)
    fit, digests = result.fit, result.digests
    if fit.status == j1.INCOMPLETE_INTERRUPTED:
        raise KeyboardInterrupt(f"{REG_OFF} was interrupted")
    l03.check_final(result, profile.recipe)
    l12._match("REG_OFF initial encoder", digests["initial_encoder"],
               initial[REG_OFF]["initial_encoder_sha256"])
    fields = {**variant_fields(REG_OFF, initial), "fit_status": fit.status,
              "fit_updates": fit.updates, "budget_updates": fit.budget,
              "fitted_pretrain_sha256": digests["fitted_pretrain"]}
    if fit.checkpoint is None:
        return unusable_state(fields, fit.status), result
    return freeze_state(fit.checkpoint, fields, rows, profile, device), result


def trajectory_rows(result, fields):
    """Logged PRE_DEV score of every epoch of the REG_OFF fit, which selects nothing."""
    for score in result.fit.scores:
        yield {"record": TRAJECTORY, "arm": JEPA, **fields, **score_fields(score, result.recipe),
               "role": PRE_DEV, "status": score_status(score)}


def _bases(n):
    return range(FIRST_REPLICATE, FIRST_REPLICATE + n)


def _null_paths(world, role, n):
    return np.stack([sample_rows(world, role, TICKS, replicate=base) for base in _bases(n)])


def screen_states(states, world, screen):
    """NORM digest, cohort fields by role and {variant: Detector}.

    NORM and CAL fix every threshold before HOLD and ALT are drawn. The L12 helpers number the
    bases from their own counter, which only has to be unique and enters no measurement.
    """
    norm = sample_rows(world, NORM, screen.n_norm, replicate=NORM_REPLICATE)
    cohorts, fitted = {CAL: _null_paths(world, CAL, screen.n_cal)}, {}
    detectors = {variant: l12.Detector(state.fields["checkpoint_status"])
                 for variant, state in states.items()}
    for variant, state in states.items():
        if state.family is not None:
            fitted[variant] = l12.fit_detectors(state.family, norm, cohorts[CAL], screen.alphas)
            (detectors[variant],) = fitted[variant].values()
    target = make_target(world, l12.TARGET_KIND, l12.KL)
    cohorts[HOLD] = _null_paths(world, HOLD, screen.n_hold)
    cohorts[ALT] = np.stack(
        [sample_pair(world, target, replicate=base)[1] for base in _bases(screen.n_alt)])
    for (variant, found), role in product(fitted.items(), (HOLD, ALT)):
        detector = detectors[variant]
        scored = l12.score_views(states[variant].family, found, cohorts[role])
        for scores, labels in scored.values():
            detector.failed[role] = int((labels != OK).sum())
            for alpha, threshold in detector.thresholds.items():
                detector.hits[role, alpha] = first_alarms(scores, threshold)
    sets = {role: {"role": role, "n_base": len(paths), "first_replicate": FIRST_REPLICATE,
                   "rows_sha256": array_sha256(paths)} for role, paths in cohorts.items()}
    sets[ALT].update(target_kind=l12.TARGET_KIND, kl_alt_null=l12.KL)
    return array_sha256(norm), sets, detectors


def contrast_rows(views, detectors, sets, alphas):
    """REG_OFF minus REG_ON on shared bases, with the attained HOLD risk of both."""
    pair = [detectors[variant] for variant in PAIR]
    for alpha, role in product(alphas, (HOLD, ALT)):
        row = {"record": r0.CONTRAST, "width": WIDTH, **sets[role], "alpha": alpha,
               "status": r0.PAIR_UNUSABLE}
        for prefix, variant, detector in zip(("", "reference_"), PAIR, pair):
            fields = {name: views[variant].get(name) for name in SIDE}
            fields.update(l12._risk(detector, alpha))
            row.update({prefix + name: value for name, value in fields.items()})
        values = [r0._base_values(role, detector.hits[role, alpha])
                  for detector in pair if detector.thresholds]
        for metric in r0.METRICS[role]:
            measured = {}
            if len(values) == 2:
                measured = {"rank_level": pair[0].thresholds[alpha].rank_level,
                            **r0._contrast(metric, values)}
            yield {**row, "metric": metric, **measured}


def run(study, source_csv, directory, *, device):
    """Verify REG_ON, fit REG_OFF, then screen both; returns the table and setup payload."""
    device, screen = j1.resolve_device(device), study.screen
    l12._match("device", str(device), study.device)
    profile, recipe = screen.profile, screen.profile.recipe
    world = make_world(e0.SEED, profile.world_id)
    rows = {role: sample_rows(world, role, n) for role, n in (
        (PRETRAIN, recipe.n_pretrain), (PRE_DEV, recipe.n_pre_dev))}
    common, initial = common_initialization(study)
    states = {}
    states[REG_ON], provenance = reuse_reg_on(
        study, source_csv, directory, rows, initial, device)
    states[REG_OFF], result = fit_reg_off(study, rows, initial, device)
    views = {variant: state.fields for variant, state in states.items()}
    for variant, fields in views.items():
        print(f"{variant} fit={fields['fit_status']} checkpoint={fields['checkpoint_status']}",
              flush=True)
    print(f"{REG_OFF} fit_seconds={result.fit.wall_seconds:.1f}", flush=True)
    norm_sha256, sets, detectors = screen_states(states, world, screen)
    fixed = {"norm_replicate": NORM_REPLICATE, "bank": MEAN_BANK, "stratum": CLEAN, **l12.HORIZON}
    setup = {**asdict(study), **fixed, "cell": l12.CELL, "first_replicate": FIRST_REPLICATE,
             "architectures": ARCHITECTURES, "pair": PAIR, "width": WIDTH,
             "target_kind": l12.TARGET_KIND, "kl_alt_null": l12.KL, "windows": r0.WIDTHS,
             "path_batch": r0.PATH_BATCH, "row_batch": r0.ROW_BATCH, "deff": r0.DEFF}
    shared = {
        **provenance, **fixed, **common, **schedule_digests(profile), "source": l03.SOURCE,
        "protocol": l03.PROTOCOL_NAME, "scope": l03.PILOT_MECHANISTIC, "design": DESIGN,
        "setup_sha256": e0._sha256(json.dumps(setup, sort_keys=True).encode()),
        "norm_sha256": norm_sha256, "n_norm": screen.n_norm, "n_cal": screen.n_cal,
        "n_hold": screen.n_hold, "n_alt": screen.n_alt}
    table = []
    for row in l12.view_rows(views, detectors, sets, screen.alphas):
        if row["record"] == l03.FIT:
            row["status"] = row["checkpoint_status"]
        table.append(row)
    table.extend(trajectory_rows(result, variant_fields(REG_OFF, initial)))
    table.extend(contrast_rows(views, detectors, sets, screen.alphas))
    return pd.DataFrame([{**shared, **row} for row in table], columns=list(COLUMNS)), setup


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L20 REG token toggle of the compact JEPA")
    parser.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
    parser.add_argument("--checkpoint-dir", type=Path, required=True,
                        help="private L13 directory with the REG-on state")
    parser.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    parser.add_argument("--output", type=Path, required=True, help="new CSV path")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    table, setup = run(STUDY, args.source_csv, args.checkpoint_dir, device=args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

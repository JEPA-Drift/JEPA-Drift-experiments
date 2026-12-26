"""L21-R one LeJEPA-inspired SIGReg objective control of the compact masked JEPA.

CLI: python -m experiments.dec26_l4_l21 --source-csv CSV --checkpoint-dir DIR --device cuda:0
     --output CSV [--smoke]
Exit status is 0 for a published table, even when the new fit failed, so read the status columns.
An identity or digest mismatch or an interrupt publishes nothing, and nothing is overwritten.
The table is aggregate: no state, path or data row is written.

Published statistic: SIGReg of Balestriero and LeCun (arXiv:2511.08544v3, sections 4 and 5),
with the constants of the minimal example of galilai-group/lejepa at revision
c293d291ca87cd4fddee9d3fffe4e914c7272052. It is reimplemented here, and only this term and its
weight 0.02 are taken. The EMA teacher, REG token, masks, predictor and optimizer stay those of
the compact JEPA, so the table neither reproduces nor refutes LeJEPA.

Intervention: one new fit from the original world-101, init-0 weights minimizes 0.98 times the
masked MSE plus 0.02 times SIGReg of the mean-pooled online context latents, on the rows and
mask of that update. Projections come from a local CPU generator keyed by the fit identity. The
state is the one after the last epoch, whatever its scores. The original JEPA and RECONSTRUCTION
are the L13 states, verified through L12 against the exact L05 table and never refitted.

Units: mse is in latent units of the teacher of mse_scale_owner, or in standardized raw values
for RECONSTRUCTION, so it compares no two arms. The context_ fields describe the pooled context
latents of both JEPA states on the same PRE_DEV rows, fixed masks and projections, which have
their own stream. context_sigreg averages blocks of the training batch size, because the
statistic is multiplied by the row count. TRAINING rows hold epoch means of the objective terms
on PRETRAIN batches beside the PRE_DEV score of that epoch, which selects nothing.

Screen: L4-RISK at the strong MEAN target and MEAN_BANK only. One composite cutoff per view, the
larger of its CLEAN and PRIVATE_SCALE_X2 cutoffs, is sealed before any HOLD or ALT path is drawn.
An unusable state keeps its rows and status, is never screened, and its pairs are PAIR_UNUSABLE.
CONTRAST rows are SIGREG_JEPA minus one reference on shared bases, so a negative LOSS delta
favors SIGReg. Equal alpha does not make the risks equal, so read both attained HOLD risks.
Intervals condition on one world, the fits and CAL, and rows are dependent.

Smoke: --smoke verifies the same anchors, shortens the one fit and screens the reserved smoke
world at separate counters. Its rows are SMOKE_ONLY and serve to profile the run.
"""
import argparse
import json
import resource
import time
from dataclasses import asdict, replace
from functools import partial
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l17 as l17
from experiments import dec26_l4_l19 as l19
from experiments import dec26_l4_l20 as l20
from experiments import dec26_l4_risk as risk
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1
from experiments.masked_night_conditional_run import WITHHELD
from experiments.masked_night_data import (
    ALT, CAL, HOLD, NORM, PRE_DEV, PRETRAIN, make_target, make_world, sample_rows)
from experiments.masked_night_monitor import MEAN_BANK, STRATA, first_alarms
from experiments.masked_night_reconstruction import (
    JEPA, RECONSTRUCTION, array_sha256, state_sha256)
from experiments.masked_night_tokens import fit_normalizer
from experiments.masked_night_train import COMPLETE

STUDY, ALPHA, WIDTH = l12.PRIMARY, risk.ALPHA, l12.DIMS[0]
EPOCHS, SMOKE_EPOCHS = STUDY.screen.profile.recipe.epochs, 2
PAPER, REVISION = "arXiv:2511.08544v3", "c293d291ca87cd4fddee9d3fffe4e914c7272052"
WEIGHT, PROJECTIONS, KNOTS, LAST_KNOT = 0.02, 256, 17, 3.0
SIGREG_JEPA, TRAINING, DESIGN = "SIGREG_JEPA", "TRAINING", "SIGREG_OBJECTIVE_CONTROL"
FIT_STREAM, DIAGNOSTIC_STREAM = "SIGREG_FIT", "SIGREG_DIAGNOSTIC"
VIEWS = tuple((l12.TOKEN, arm, WIDTH) for arm in (SIGREG_JEPA, JEPA, RECONSTRUCTION))
PAIRS = tuple((VIEWS[0], reference) for reference in VIEWS[1:])
COHORTS = (r0.HOLD_COHORT, (ALT, l12.TARGET_KIND, l12.KL))
PREDICTION_NONFINITE, SIGREG_NONFINITE = "PREDICTION_LOSS", "SIGREG"
UPDATE_NONFINITE, SCORE_NONFINITE = "GRADIENT_OR_PARAMETER", "PRE_DEV_SCORE"
CONTEXT_NONFINITE = "CONTEXT_NONFINITE"
LABELS = {
    "control": "MATCHED_SIGREG_OBJECTIVE", "state_origin": "NEW_FIT",
    "loss_units": e0.CONTROLS[JEPA][1], "mse_scale_owner": SIGREG_JEPA}
TERMS = ("pretrain_prediction_loss", "pretrain_sigreg", "pretrain_objective")
CONTEXT = (
    "context_rank_min", "context_effective_rank", "context_variance", "context_eigenvalue_min",
    "context_eigenvalue_max", "context_mean_norm", "context_sigreg")
SIDE = (*l12.SIDE, "checkpoint_status")
OWNER = (*SIDE, "width", "dim_matched", "norm_status", "n_active", "monitor_reference_sha256")
COLUMNS = (
    *(name for name in risk.COLUMNS if name != "base_csv_sha256"), "fit_recipe_sha256",
    "fit_projection_seed", "diagnostic_projection_seed", "state_origin", "checkpoint_status",
    "reference_checkpoint_status", "fit_status", "fit_updates", "fit_failure", "sigreg_weight",
    "loss_units", "mse_scale_owner", *l19.SCORE, "viable", "embedding_rank", "effective_rank",
    "token_rank", "token_effective_rank", "scored_epoch", "scored_updates", "source_mse",
    "training_epoch", "n_objective_updates", *TERMS, "context_status", *CONTEXT)

FINAL = risk.Plan(
    l03.PILOT_MECHANISTIC, STUDY.screen.profile.world_id,
    {NORM: 4096, CAL: 2048, HOLD: 4096, ALT: 256},
    {NORM: 10, CAL: 280000, HOLD: 285000, ALT: 290000})
SMOKE = risk.Plan(
    l03.SMOKE_ONLY, r0.SMOKE.profile.world_id, {NORM: 4096, CAL: 64, HOLD: 64, ALT: 32},
    {NORM: 920010, CAL: 920000, HOLD: 925000, ALT: 930000})


def projection_seed(stream, world_id, init_id):
    """Integer seed of one projection stream, from a digest of the fit identity and its name."""
    identity = [DESIGN, stream, e0.SEED, world_id, init_id]
    return int(risk._json_sha256(identity)[:15], 16)


def projection_generator(stream, world_id, init_id):
    """Local CPU torch.Generator of one projection stream, apart from every other stream."""
    return torch.Generator().manual_seed(projection_seed(stream, world_id, init_id))


def unit_projections(dim, generator):
    """Next (dim, 256) Gaussian directions of one generator, each scaled to unit length."""
    directions = torch.randn(dim, PROJECTIONS, generator=generator)
    return directions / directions.norm(dim=0)


def sigreg(embedding, directions):
    """SIGReg statistic of (n, d) rows along unit (d, p) directions, averaged over directions.

    With c and s the mean cosine and sine of t times the projected rows and g = exp(-t^2 / 2),
    it is n times the integral of ((c - g)^2 + s^2) g over [-3, 3], by twice the trapezoid rule
    on [0, 3]. Nonfinite rows give a nonfinite value, so the trainer can report them.
    """
    if embedding.ndim != 2 or directions.ndim != 2 or not len(embedding):
        raise ValueError("embedding and directions must be nonempty matrices")
    if embedding.shape[1] != len(directions):
        raise ValueError(f"directions need {embedding.shape[1]} rows, got {len(directions)}")
    knots = torch.linspace(
        0.0, LAST_KNOT, KNOTS, dtype=embedding.dtype, device=embedding.device)
    normal = torch.exp(-0.5 * knots.square())
    angles = (embedding @ directions.to(embedding)).unsqueeze(-1) * knots
    real, imaginary = angles.cos().mean(dim=0), angles.sin().mean(dim=0)
    density = ((real - normal).square() + imaginary.square()) * normal
    integral = 2.0 * torch.trapezoid(density, dx=LAST_KNOT / (KNOTS - 1), dim=-1)
    return len(embedding) * integral.mean()


class SigregObjective:
    """batch_objective of fit_jepa: (1 - weight) masked MSE + weight SIGReg of pooled context.

    The first call checks the untouched online encoder against the L05 initial digest. terms
    keeps the detached prediction loss, SIGReg and objective of every call.
    """

    def __init__(self, weight, generator, initial):
        self.weight, self.generator, self.initial = weight, generator, initial
        self.terms = []

    def __call__(self, prediction_loss, model, values, missing, mask):
        if not self.terms:
            found = state_sha256(model.online.state_dict())
            l12._match(f"{SIGREG_JEPA} starting online state", found, self.initial)
        # The context is encoded again, because fit_jepa passes the loss and not its latents.
        pooled = model.online(values, missing, mask.context).mean(dim=1)
        discrepancy = sigreg(pooled, unit_projections(pooled.shape[1], self.generator))
        objective = (1.0 - self.weight) * prediction_loss + self.weight * discrepancy
        self.terms.append(torch.stack([prediction_loss, discrepancy, objective]).detach())
        return objective


def nonfinite_stage(fit, objective):
    """Where an INCOMPLETE_NONFINITE fit failed, or None for any other status."""
    if fit.status != j1.INCOMPLETE_NONFINITE:
        return None
    if fit.scores and not j1._finite_score(fit.scores[-1]):
        return SCORE_NONFINITE
    prediction, discrepancy, _ = objective.terms[-1].isfinite().tolist()
    if not prediction:
        return PREDICTION_NONFINITE
    return UPDATE_NONFINITE if discrepancy else SIGREG_NONFINITE


@torch.no_grad()
def context_fields(study, checkpoint, pre_dev, device):
    """Moments and fixed-projection SIGReg of the pooled PRE_DEV context of one JEPA state.

    The rank is the smallest over the fixed masks, and every other value is their mean.
    """
    profile, recipe = study.screen.profile, study.screen.profile.recipe
    model = a0.restore_arm(JEPA, checkpoint, device=device)
    inputs = j1._inputs(checkpoint.normalizer, pre_dev, device)
    directions = unit_projections(e0.LATENT_DIM, projection_generator(
        DIAGNOSTIC_STREAM, profile.world_id, study.init_id))
    measured = []
    for mask in j1.fixed_masks(recipe, e0.SEED, profile.world_id):
        blocks = [model.online(*chunk, mask.context).mean(dim=1).cpu().double()
                  for chunk in j1._chunks(*inputs, recipe.batch_size)]
        pooled = torch.cat(blocks).numpy()
        if not np.isfinite(pooled).all():
            return {"context_status": CONTEXT_NONFINITE}
        spectrum = np.linalg.eigvalsh(np.cov(pooled, rowvar=False, bias=True))
        discrepancy = np.mean([sigreg(block, directions).item() for block in blocks])
        measured.append((
            *j1.embedding_rank(pooled), spectrum.mean(), spectrum[0], spectrum[-1],
            np.linalg.norm(pooled.mean(axis=0)), discrepancy))
    ranks, *others = np.array(measured).T
    values = [int(ranks.min()), *(float(part.mean()) for part in others)]
    return {"context_status": COMPLETE, **dict(zip(CONTEXT, values))}


def load_anchors(study, source_csv, directory, rows, device):
    """{view: State} of the verified L13 JEPA and RECONSTRUCTION, with the L12 provenance."""
    source = l19.check_source(study, source_csv, rows, device)
    families, provenance = l12.freeze_families(study, source_csv, directory, device)
    profile, recipe, states = study.screen.profile, study.screen.profile.recipe, {}
    masks = j1.fixed_masks(recipe, e0.SEED, profile.world_id)
    for key in VIEWS[1:]:
        arm, family = key[1], l19.narrow(families, key[1])
        (view,) = family.views.values()
        _, checkpoint, model = e0.load_private_arm(directory, arm, device=device)
        found = state_sha256(checkpoint.state)
        l12._match(f"{arm} scored state", found, view.fields["state_sha256"])
        scorer = j1.score_checkpoint if arm == JEPA else a0.score_reconstruction
        score = scorer(
            model, *j1._inputs(checkpoint.normalizer, rows[PRE_DEV], device), masks,
            epoch=checkpoint.epoch, batch_size=recipe.batch_size)
        status = l20.score_status(score)
        if status == COMPLETE and view.fields["rank"] < WIDTH:
            status = l19.RANK_DEFICIENT
        token_rank, token_effective_rank = j1.embedding_rank(family.encode(rows[PRE_DEV]))
        fields = {
            **view.fields, **l20.score_fields(score, recipe), "state_origin": "L13_STATE",
            "fit_status": COMPLETE, "fit_updates": checkpoint.update, "checkpoint_status": status,
            "loss_units": e0.CONTROLS[arm][1], "mse_scale_owner": arm,
            "source_mse": source[arm]["last_mse"], "token_rank": token_rank,
            "token_effective_rank": token_effective_rank}
        if arm == JEPA:
            fields.update(
                context_fields(study, checkpoint, rows[PRE_DEV], device), sigreg_weight=0.0)
        states[key] = l19.State(fields, family if status == COMPLETE else None)
    return states, provenance


def fit_regularized(study, recipe, rows, initial, device, *, weight=WEIGHT):
    """(last-epoch ArmResult, SigregObjective) of the only fit, checked before its first update."""
    profile, states = study.screen.profile, []
    objective = SigregObjective(
        weight, projection_generator(FIT_STREAM, profile.world_id, study.init_id), initial)
    fit = j1.fit_jepa(
        rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV, seed=e0.SEED,
        world_id=profile.world_id, recipe=recipe, architecture=e0.ARCHITECTURE, device=device,
        on_final=lambda model: states.append(a0._cpu_state(model)), init_id=study.init_id,
        batch_objective=objective)
    if fit.status == j1.INCOMPLETE_INTERRUPTED:
        raise KeyboardInterrupt(f"{SIGREG_JEPA} was interrupted")
    if states:
        checkpoint = j1.Checkpoint(
            fit.scores[-1].epoch, fit.updates, dict(e0.ARCHITECTURE),
            fit_normalizer(rows[PRETRAIN], PRETRAIN), states[0])
        fit = replace(fit, status=COMPLETE, checkpoint=checkpoint)
    digests = {"initial_encoder": initial, "fitted_pretrain": array_sha256(rows[PRETRAIN])}
    result = a0.ArmResult(
        JEPA, fit, recipe, e0.SEED, profile.world_id, digests, study.init_id, True)
    l03.check_final(result, recipe)
    return result, objective


def freeze_regularized(study, result, objective, rows, device):
    """State of the new fit under its own PRETRAIN readout, without a family if unusable."""
    fit, profile = result.fit, replace(study.screen.profile, recipe=result.recipe)
    fields = {
        **LABELS, "sigreg_weight": objective.weight, "fit_status": fit.status,
        "fit_updates": fit.updates, "budget_updates": fit.budget,
        "fit_failure": nonfinite_stage(fit, objective),
        "fitted_pretrain_sha256": result.digests["fitted_pretrain"],
        "initial_encoder_sha256": result.digests["initial_encoder"]}
    if fit.checkpoint is None:
        state = l20.unusable_state(fields, fit.status)
    else:
        fields.update(context_fields(study, fit.checkpoint, rows[PRE_DEV], device))
        state = l20.freeze_state(fit.checkpoint, fields, rows, profile, device)
    fields, family = {**state.fields, "arm": SIGREG_JEPA}, state.family
    if family is not None:
        (view,) = family.views.values()
        family = family._replace(views={VIEWS[0]: view._replace(fields=fields)})
    return l19.State(fields, family)


def training_rows(result, objective):
    """Mean PRETRAIN objective terms and logged PRE_DEV score of every epoch that was started."""
    fit, recipe = result.fit, result.recipe
    size = recipe.updates // recipe.epochs
    terms = torch.stack(objective.terms).cpu().double().numpy()
    for index, start in enumerate(range(0, len(terms), size)):
        part = terms[start:start + size]
        row = {"record": TRAINING, "arm": SIGREG_JEPA, **LABELS, "role": PRE_DEV,
               "sigreg_weight": objective.weight, "fit_status": fit.status, "status": fit.status,
               "training_epoch": index + 1, "n_objective_updates": len(part),
               **dict(zip(TERMS, part.mean(axis=0)))}
        if index < len(fit.scores):
            score = fit.scores[index]
            row.update(l20.score_fields(score, recipe), status=l20.score_status(score))
        yield row


def _families(states):
    return [state.family for state in states.values() if state.family is not None]


def seal(states, draws):
    """L4-RISK references and MEAN_BANK composite cutoffs of usable states, from NORM and CAL."""
    plan, families = draws.plan, _families(states)
    norm = sample_rows(draws.world, NORM, plan.n[NORM], replicate=plan.first[NORM])
    norm_sha256, found = array_sha256(norm), risk.fit_references(families, norm)
    references = l17._usable(found)
    readers = {(key, MEAN_BANK): risk._path_maxima for key in references}
    maxima, sets, failed = risk.scan(families, references, readers, draws, r0.CAL_COHORT)
    fields, cuts = {}, {}
    for key, state in states.items():
        status = state.fields["checkpoint_status"]
        if key in found:
            status, reference = found[key]
            fields[key] = {
                "norm_status": status, "n_active": reference and int(reference.active.sum()),
                "monitor_reference_sha256": risk._reference_sha256(reference)}
        cuts[key] = risk.seal_cut(
            status, {name: maxima.get((key, MEAN_BANK, name)) for name in STRATA})
    digest = risk._json_sha256({
        "alpha": ALPHA, "bank": MEAN_BANK, "norm_sha256": norm_sha256,
        "targets": {kind: asdict(target) for kind, target in draws.targets.items()},
        "references": [[*key, fields.get(key)] for key in states],
        "cal": [sets[r0.CAL_COHORT, name] for name in STRATA],
        "cuts": [[*key, cut.strata, cut.cuts, cut.monitor.status,
                  cut.monitor.threshold and asdict(cut.monitor.threshold)]
                 for key, cut in cuts.items()]})
    print(f"sealed cutoffs={len(cuts)} seal_sha256={digest}", flush=True)
    return risk.Sealed(references, fields, cuts, sets, failed, norm_sha256, digest)


def audit(families, sealed, draws):
    """({view: monitor with hits}, cohort fields, failed path counts) of HOLD, then of ALT."""
    readers = {(key, MEAN_BANK): partial(first_alarms, threshold=cut.monitor.threshold)
               for key, cut in sealed.cuts.items() if cut.monitor.threshold is not None}
    hits, sets, failed = {}, {}, {}
    for cohort in COHORTS:
        found, described, counts = risk.scan(families, sealed.references, readers, draws, cohort)
        sets.update(described)
        failed.update(counts)
        for (key, _, name), values in found.items():
            hits.setdefault(key, {})[cohort, name] = values
    monitors = {key: replace(cut.monitor, hits=hits.get(key, {}))
                for key, cut in sealed.cuts.items()}
    return monitors, sets, failed


def _owner(view):
    return {name: view.get(name) for name in OWNER}


def cut_rows(views, sealed):
    """Both diagnostic component cutoffs of every composite, with the identity of CAL."""
    for key, name in product(VIEWS, STRATA):
        cut = sealed.cuts[key]
        row = {"record": l17.CUT, **_owner(views[key]),
               **risk._where(MEAN_BANK, r0.CAL_COHORT, name, sealed.sets),
               "rule": risk.COMPONENT, "status": cut.strata[name],
               "composite_status": cut.monitor.status,
               "n_failed": sealed.failed.get((r0.CAL_COHORT, key, name)),
               **l17._threshold_fields(cut.monitor)}
        if name in cut.cuts:
            row["stratum_boundary"], row["rank_level"] = cut.cuts[name]
        if cut.monitor.threshold is not None:
            row["binding"] = name in cut.monitor.threshold.binding
        yield row


def arm_rows(views, monitors, sets, failed):
    """HOLD and ALT outcomes of every composite, withheld if a path failed before an alarm."""
    for key, cohort, name in product(VIEWS, COHORTS, STRATA):
        monitor = monitors[key]
        row = {"record": r0.ARM, **_owner(views[key]),
               **risk._where(MEAN_BANK, cohort, name, sets), "rule": risk.COMPOSITE,
               "status": monitor.status, "composite_status": monitor.status,
               "n_failed": failed.get((cohort, key, name)), **l17._threshold_fields(monitor)}
        if monitor.hits:
            row.update(r0._outcome_fields(cohort[0], monitor.hits[cohort, name]))
            row.update(r0._hold_fields(monitor, name))
            if row["n_invalid"]:
                row["status"] = WITHHELD
        yield row


def contrast_rows(views, monitors, sets):
    """SIGREG_JEPA minus each reference on shared bases, with the attained HOLD risk of both."""
    for (left, right), cohort, name in product(PAIRS, COHORTS, STRATA):
        pair = [monitors[key] for key in (left, right)]
        row = {"record": r0.CONTRAST, "width": WIDTH, "dim_matched": True,
               **risk._where(MEAN_BANK, cohort, name, sets), "rule": risk.COMPOSITE,
               "status": r0.PAIR_UNUSABLE, **l17._threshold_fields(pair[0])}
        for prefix, key, monitor in zip(("", "reference_"), (left, right), pair):
            fields = {field: views[key].get(field) for field in SIDE}
            fields.update(r0._hold_fields(monitor, name))
            row.update({prefix + field: value for field, value in fields.items()})
        if pair[1].threshold is not None:
            row["reference_boundary"] = pair[1].threshold.boundary
        values = [r0._base_values(cohort[0], monitor.hits[cohort, name])
                  for monitor in pair if monitor.hits]
        for metric in r0.METRICS[cohort[0]]:
            measured = r0._contrast(metric, values) if len(values) == 2 else {}
            yield {**row, "metric": metric, **measured}


def screen(states, plan):
    """(fields by view, Sealed, CUT, ARM and CONTRAST rows) of one screen at the locked target."""
    world = make_world(e0.SEED, plan.world_id)
    target = make_target(world, l12.TARGET_KIND, l12.KL)
    draws = risk.Draws(world, plan, {l12.TARGET_KIND: target})
    sealed = seal(states, draws)
    monitors, sets, failed = audit(_families(states), sealed, draws)
    views = {key: {**state.fields, **sealed.fields.get(key, {})} for key, state in states.items()}
    return views, sealed, [
        *cut_rows(views, sealed), *arm_rows(views, monitors, sets, failed),
        *contrast_rows(views, monitors, sets)]


def run(study, plan, epochs, source_csv, directory, *, device):
    """Verify the anchors, fit once, then screen; returns the table, setup and fit seconds."""
    device, profile = j1.resolve_device(device), study.screen.profile
    l12._match("device", str(device), study.device)
    recipe, rows = replace(profile.recipe, epochs=epochs), a1._fit_rows(l12.CELL, profile)
    anchors, provenance = load_anchors(study, source_csv, directory, rows, device)
    initial = anchors[VIEWS[1]].fields["initial_encoder_sha256"]
    result, objective = fit_regularized(study, recipe, rows, initial, device)
    states = {VIEWS[0]: freeze_regularized(study, result, objective, rows, device), **anchors}
    for (_, arm, _), state in states.items():
        print(f"{arm} fit={state.fields['fit_status']} "
              f"checkpoint={state.fields['checkpoint_status']}", flush=True)
    views, sealed, screened = screen(states, plan)
    seeds = {stream: f"{projection_seed(stream, profile.world_id, study.init_id):#x}"
             for stream in (FIT_STREAM, DIAGNOSTIC_STREAM)}
    fitted = {
        "recipe": asdict(recipe), "architecture": e0.ARCHITECTURE, "paper": PAPER,
        "revision": REVISION, "weight": WEIGHT, "projections": PROJECTIONS, "knots": KNOTS,
        "last_knot": LAST_KNOT, "projection_seeds": seeds}
    setup = {
        "init_id": study.init_id, "device": study.device, "source_rows": study.source_rows,
        "source_sha256": study.source_sha256, "profile": asdict(profile), "fit": fitted,
        "plan": asdict(plan), "cell": l12.CELL, "design": DESIGN, "alpha": ALPHA,
        "target_kind": l12.TARGET_KIND, "kl": l12.KL, "bank": MEAN_BANK, "views": VIEWS,
        "pairs": PAIRS, "strata": STRATA, "private_scale": r0.PRIVATE_SCALE, **l12.HORIZON,
        "windows": r0.WIDTHS, "path_batch": r0.PATH_BATCH, "row_batch": r0.ROW_BATCH,
        "deff": r0.DEFF}
    shared = {
        **provenance, **l12.HORIZON, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
        "scope": plan.scope, "design": DESIGN, "setup_sha256": risk._json_sha256(setup),
        "fit_recipe_sha256": risk._json_sha256(fitted), "seal_sha256": sealed.sha256,
        "fit_projection_seed": seeds[FIT_STREAM],
        "diagnostic_projection_seed": seeds[DIAGNOSTIC_STREAM], "data_world_id": plan.world_id,
        "norm_sha256": sealed.norm_sha256, "norm_replicate": plan.first[NORM],
        "n_norm": plan.n[NORM], "n_cal": plan.n[CAL], "n_hold": plan.n[HOLD],
        "n_alt": plan.n[ALT], "risk_equivalence": risk.NOT_ESTABLISHED}
    table = [*({"record": l03.FIT, **view, "role": PRETRAIN, "status": view["checkpoint_status"]}
               for view in views.values()),
             *training_rows(result, objective), *screened]
    return (pd.DataFrame([{**shared, **row} for row in table], columns=list(COLUMNS)), setup,
            result.fit.wall_seconds)


def main(argv=None):
    """Publish one table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L21-R SIGReg objective control")
    parser.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
    parser.add_argument("--checkpoint-dir", type=Path, required=True,
                        help="private L13 directory with the original states")
    parser.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    parser.add_argument("--output", type=Path, required=True, help="new aggregate CSV path")
    parser.add_argument("--smoke", action="store_true",
                        help="short fit and small panels on the smoke world, for profiling")
    args = parser.parse_args(argv)
    e0._check_new(args.output)
    plan, epochs = (SMOKE, SMOKE_EPOCHS) if args.smoke else (FINAL, EPOCHS)
    started = time.perf_counter()
    table, setup, fit_seconds = run(
        STUDY, plan, epochs, args.source_csv, args.checkpoint_dir, device=args.device)
    usage = {"seconds": round(time.perf_counter() - started, 1),
             "fit_seconds": round(fit_seconds, 1),
             "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        usage["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"profile={json.dumps(usage, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

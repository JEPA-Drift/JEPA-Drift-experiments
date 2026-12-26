"""L4-RISK finalist comparison at one common composite calibration target.

CLI: python -m experiments.dec26_l4_risk --checkpoint-dir DIR --source-csv CSV --device cuda:0
     --output CSV --base-output CSV [--smoke]
Exit status is 0 for two published tables, even when a view failed, so read the status column.
L12 verifies the L05 table, the L13 manifest and every frozen state and readout, and a mismatch
raises before any evaluation row is drawn. Nothing is trained, selected or overwritten.

Views: TOKEN_PCA at width 8 of JEPA, RECONSTRUCTION and SHUFFLED_JEPA, and PCA at width 8 of the
inputs, all on the one frozen world 101 and initialization 0. PCA has no contrast.

Targets: both L05 targets at KL_LEVELS[1]. MEAN is read by MEAN_BANK and COVARIANCE by
SECOND_MOMENT_BANK, for every view and condition. Both are locked before any path is drawn.

Procedure: one composite cutoff per view and bank covers CLEAN and PRIVATE_SCALE_X2, the R0
stratum that doubles every private column from ONSET on. It is the larger of two strict rank
cutoffs of complete CAL_NULL trajectories. CUT rows hold those two components as diagnostics,
and no outcome is reported for a component alone.

Cohorts: NORM is replicate 9. Base b is replicate 90000 + b of CAL, 95000 + b of HOLD and
100000 + b of ALT. HOLD and ALT are drawn only after the cutoffs are sealed. Views and
conditions share every base, and both targets change the same ALT bases. base_sha256 covers the
rows before any change, the null twins for ALT, and rows_sha256 covers the scored rows.

Memory: paths are drawn, scored and dropped in R0 batches. Only path maxima and first hits stay.

Tables: --output has FIT, CUT, ARM and CONTRAST aggregates. CONTRAST rows are JEPA minus one
control, so a negative LOSS delta favors JEPA. Each holds the attained HOLD risks of both sides
at its bank and condition. --base-output has the first hit of every HOLD and ALT base. It is
published first, and base_csv_sha256 links it, so a run without --output is incomplete.

Reading: equal alpha and equal counts do not make the population risks of two views equal.
Intervals use one difference per independent base with the fixed R0 deff 1.0, and condition on
one world, the fits and CAL. Ticks of a base, the two conditions and the two targets are
dependent, so their rows are kept apart and never pooled.

Smoke: --smoke profiles the same frozen states on small cohorts of the reserved smoke world at
separate counters. Its rows are labeled SMOKE_ONLY and say nothing about world 101.
"""
import argparse
import hashlib
import json
import resource
import time
from dataclasses import asdict, dataclass, replace
from functools import partial
from itertools import product
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l05 as l05
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l17 as l17
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.masked_night_conditional_run import WITHHELD
from experiments.masked_night_data import (
    ALT, CAL, COVARIANCE, HOLD, MEAN, NORM, OBS_DIM, ONSET, PRETRAIN, TICKS, World,
    make_target, make_world, sample_pair, sample_rows)
from experiments.masked_night_linear import PCA
from experiments.masked_night_monitor import (
    BANKS, INVALID, MEAN_BANK, OK, SECOND_MOMENT_BANK, STRATA, calibrate, first_alarms,
    fit_reference, score_paths)
from experiments.masked_night_reconstruction import (
    JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256)
from experiments.masked_night_train import COMPLETE, resolve_device

PRIMARY, ALPHA, KL = l12.PRIMARY, 0.05, l12.KL
BANK_OF = {MEAN: MEAN_BANK, COVARIANCE: SECOND_MOMENT_BANK}
TARGET_OF = {bank: kind for kind, bank in BANK_OF.items()}
FINALS = tuple((cohort, bank) for kind, bank in BANK_OF.items()
               for cohort in (r0.HOLD_COHORT, (ALT, kind, KL)))
LABELS = {CAL: "CAL_NULL", HOLD: "HOLD_FINAL", ALT: "ALT_FINAL"}
WIDTH = l12.DIMS[0]
VIEWS = (*((l12.TOKEN, arm, WIDTH) for arm in (JEPA, RECONSTRUCTION, SHUFFLED_JEPA)),
         (l12.DIRECT, PCA, WIDTH))
PAIRS = tuple((VIEWS[0], control) for control in VIEWS[1:3])
DESIGN, COMPOSITE, COMPONENT = "COMMON_CALIBRATION_RISK", "COMPOSITE", "DIAGNOSTIC_COMPONENT"
BASE, NO_TARGET, NOT_ESTABLISHED = "BASE", "NONE", "NOT_ESTABLISHED"
ALARM, NO_ALARM, PATH_INVALID = "ALARM", "NO_ALARM", "INVALID"
COLUMNS = (
    "source", "protocol", "scope", "design", *l17.PROVENANCE, "setup_sha256", "seal_sha256",
    "base_csv_sha256", "data_world_id", "norm_sha256", "norm_replicate", "n_norm", "n_cal",
    "n_hold", "n_alt", *l12.HORIZON, "risk_equivalence", "record", "width", "dim_matched",
    *l12.SIDE, *(f"reference_{name}" for name in l12.SIDE), "initial_encoder_sha256",
    "checkpoint_epoch", "updates", "budget_updates", "norm_status", "n_active",
    "monitor_reference_sha256", "rule", "bank", "bank_target", "alpha", "role", "cohort",
    "condition", "target_kind", "kl_alt_null", "scenario", "target_sha256", "n_base",
    "first_replicate", "base_sha256", "rows_sha256", "metric", "status", "composite_status",
    "rank_level", "boundary", "reference_boundary", "calibration_strata", "binding_strata",
    "stratum_boundary", "binding", "n_failed", "n_invalid", "n_alarm", "n_prealarm", "n_useful",
    "n_late", "n_no_alarm", "useful_recall", "prealarm_rate", "mean_loss", "mean_delay",
    *l12.RISK, *(f"reference_{name}" for name in l12.RISK), "n_pairs", "deff", "delta", "se",
    "lo95", "hi95", "discordant_up", "discordant_down", "interval")
BASE_COLUMNS = (
    "role", "condition", "target", "bank", "arm", "base_id", "first_hit", "status")


@dataclass(frozen=True)
class Plan:
    """Scope, data world, and cohort sizes and first replicates by role of one run type."""
    scope: str
    world_id: int
    n: dict
    first: dict


FINAL = Plan(l03.PILOT_MECHANISTIC, PRIMARY.screen.profile.world_id,
             {NORM: 4096, CAL: 2048, HOLD: 4096, ALT: 256},
             {NORM: 9, CAL: 90000, HOLD: 95000, ALT: 100000})
SMOKE = Plan(l03.SMOKE_ONLY, r0.SMOKE.profile.world_id,
             {NORM: 4096, CAL: 64, HOLD: 64, ALT: 32},
             {NORM: 900009, CAL: 900000, HOLD: 905000, ALT: 910000})


class Draws(NamedTuple):
    """Everything a cohort is drawn from, with the targets by kind."""
    world: World
    plan: Plan
    targets: dict


class Cut(NamedTuple):
    """CAL result of one view and bank.

    strata has the status of each condition, cuts its (cutoff, rank level) if usable, and monitor
    the composite threshold without hits.
    """
    strata: dict
    cuts: dict
    monitor: r0.Monitor


class Sealed(NamedTuple):
    """Everything fixed before HOLD and ALT are drawn, with its digest."""
    references: dict
    fields: dict
    cuts: dict
    sets: dict
    failed: dict
    norm_sha256: str
    sha256: str


def _json_sha256(value):
    return e0._sha256(json.dumps(value, sort_keys=True).encode())


def _path_digest(n):
    """Running SHA-256 that equals array_sha256 of n stacked paths after the last batch."""
    return hashlib.sha256(f"{np.dtype(np.float64).str}{(n, TICKS, OBS_DIM)}".encode())


def draw(draws, cohort):
    """Yield (base rows, CLEAN rows), each (m, 375, 64), per R0 batch of one cohort.

    The base of an ALT path is its null twin, and a null path is its own base.
    """
    (world, plan, targets), (role, kind, _) = draws, cohort
    first, n = plan.first[role], plan.n[role]
    for start in range(0, n, r0.PATH_BATCH):
        bases = range(first + start, first + min(start + r0.PATH_BATCH, n))
        if role == ALT:
            twins = [sample_pair(world, targets[kind], replicate=base) for base in bases]
            yield tuple(map(np.stack, zip(*twins)))
        else:
            rows = np.stack([sample_rows(world, role, TICKS, replicate=base) for base in bases])
            yield rows, rows


def fit_references(families, norm):
    """{view: (status, Reference or None)} by the R0 rule, from NORM rows only."""
    found = {}
    for family in families:
        features = family.encode(norm)
        for key, view in family.views.items():
            rows, status, reference = view.project(features), r0.NORM_NONFINITE, None
            if np.isfinite(rows).all():
                reference = fit_reference(rows, NORM)
                status = COMPLETE if reference.active.any() else r0.NORM_CONSTANT
            found[key] = status, reference
    return found


def score_batch(family, references, conditions):
    """{(view, condition): ({bank: (m, 375) scores}, (m,) path status)} of one batch.

    As in L17, CLEAN lends its encoded prefix, so both conditions share every prealarm.
    """
    found, clean = {}, None
    for name, rows in conditions.items() if references else ():
        features = family.encode(rows.reshape(-1, OBS_DIM)).reshape(*rows.shape[:2], -1)
        clean = features if clean is None else clean
        shared = np.concatenate([clean[:, :ONSET], features[:, ONSET:]], axis=1)
        flat = shared.reshape(-1, shared.shape[-1])
        for key, reference in references.items():
            embedded = family.views[key].project(flat).reshape(*rows.shape[:2], -1)
            found[key, name] = score_paths(reference, embedded)
    return found


def scan(families, references, readers, draws, cohort):
    """Stream one cohort, keeping only what readers {(view, bank): scores -> (m,)} return.

    Returns {(view, bank, condition): (n,) values}, the cohort fields by (cohort, condition) and
    the failed path counts by (cohort, view, condition).
    """
    (role, kind, _), plan, started = cohort, draws.plan, time.perf_counter()
    digests = {name: _path_digest(plan.n[role]) for name in (BASE, *STRATA)}
    parts, failed = {}, {}
    for base, rows in draw(draws, cohort):
        conditions = {name: r0.apply_stratum(rows, name, False) for name in STRATA}
        for name, batch in {BASE: base, **conditions}.items():
            digests[name].update(batch.tobytes())
        for family in families:
            used = {key: references[key] for key, _ in readers if key in family.views}
            for (key, name), (scores, status) in score_batch(family, used, conditions).items():
                place = cohort, key, name
                failed[place] = failed.get(place, 0) + int((status != OK).sum())
                for bank in BANKS:
                    if (key, bank) in readers:
                        values = readers[key, bank](scores[bank])
                        parts.setdefault((key, bank, name), []).append(values)
    fields = {"cohort": LABELS[role], "n_base": plan.n[role], "first_replicate": plan.first[role],
              "base_sha256": digests[BASE].hexdigest()}
    if role == ALT:
        fields["target_sha256"] = _json_sha256(asdict(draws.targets[kind]))
    sets = {(cohort, name): {**fields, "rows_sha256": digests[name].hexdigest()}
            for name in STRATA}
    print(f"{LABELS[role]} target={kind or NO_TARGET} paths={plan.n[role]} "
          f"seconds={time.perf_counter() - started:.1f}", flush=True)
    return {key: np.concatenate(found) for key, found in parts.items()}, sets, failed


def seal_cut(status, maxima):
    """Cut of one view and bank from its {condition: (n,) CAL maxima}, or its NORM failure."""
    if status != COMPLETE:
        return Cut(dict.fromkeys(STRATA, status), {}, r0.Monitor(status))
    strata = {name: r0._cal_status({name: maxima[name]}) for name in STRATA}
    cuts = {name: rank_boundary(maxima[name], ALPHA)
            for name in STRATA if strata[name] == COMPLETE}
    failed = [found for found in strata.values() if found != COMPLETE]
    if failed:
        return Cut(strata, cuts, r0.Monitor(failed[0]))
    bases = np.arange(len(maxima[STRATA[0]]))
    return Cut(strata, cuts, r0.Monitor(
        COMPLETE, calibrate(maxima, bases, role=CAL, alpha=ALPHA)))


def _path_maxima(scores):
    return scores.max(axis=1)


def _reference_sha256(reference):
    if reference is None:
        return None
    arrays = reference.center, reference.scale, reference.active
    return e0._sha256("".join(map(array_sha256, arrays)).encode())


def seal(families, draws):
    """Sealed references and composite cutoffs, from NORM and CAL_NULL only."""
    plan = draws.plan
    norm = sample_rows(draws.world, NORM, plan.n[NORM], replicate=plan.first[NORM])
    states, norm_sha256 = fit_references(families, norm), array_sha256(norm)
    references = l17._usable(states)
    readers = dict.fromkeys(product(references, BANKS), _path_maxima)
    maxima, sets, failed = scan(families, references, readers, draws, r0.CAL_COHORT)
    cuts = {(key, bank): seal_cut(
        states[key][0], {name: maxima.get((key, bank, name)) for name in STRATA})
        for key, bank in product(VIEWS, BANKS)}
    fields = {key: {"norm_status": status, "monitor_reference_sha256": _reference_sha256(found),
                    "n_active": None if found is None else int(found.active.sum())}
              for key, (status, found) in states.items()}
    digest = _json_sha256({
        "alpha": ALPHA, "banks": BANK_OF, "norm_sha256": norm_sha256,
        "targets": {kind: asdict(target) for kind, target in draws.targets.items()},
        "references": [[*key, fields[key]] for key in VIEWS],
        "cal": [sets[r0.CAL_COHORT, name] for name in STRATA],
        "cuts": [[*key, bank, cut.strata, cut.cuts, cut.monitor.status,
                  cut.monitor.threshold and asdict(cut.monitor.threshold)]
                 for (key, bank), cut in cuts.items()]})
    print(f"sealed cutoffs={len(cuts)} seal_sha256={digest}", flush=True)
    return Sealed(references, fields, cuts, sets, failed, norm_sha256, digest)


def audit(families, sealed, draws):
    """({(view, bank): monitor with hits}, cohort fields, failed counts) of HOLD and ALT."""
    hits, sets, failed = {}, {}, {}
    for cohort in dict.fromkeys(cohort for cohort, _ in FINALS):
        readers = {}
        for key, (owner, bank) in product(VIEWS, FINALS):
            threshold = sealed.cuts[key, bank].monitor.threshold
            if owner == cohort and threshold is not None:
                readers[key, bank] = partial(first_alarms, threshold=threshold)
        found, described, counts = scan(families, sealed.references, readers, draws, cohort)
        sets.update(described)
        failed.update(counts)
        for (key, bank, name), values in found.items():
            hits.setdefault((key, bank), {})[cohort, name] = values
    monitors = {key: replace(cut.monitor, hits=hits.get(key, {}))
                for key, cut in sealed.cuts.items()}
    return monitors, sets, failed


def _where(bank, cohort, name, sets):
    """Bank, cohort and condition of one row, with the L05 scenario key of an ALT row."""
    role, kind, kl = cohort
    scenario = l05.scenario_key(l12.CELL, kind, kl, bank, name) if role == ALT else None
    return {"bank": bank, "bank_target": TARGET_OF[bank], "alpha": ALPHA, "role": role,
            "condition": name, "target_kind": kind, "kl_alt_null": kl, "scenario": scenario,
            **sets[cohort, name]}


def cut_rows(views, sealed):
    """Both diagnostic component cutoffs of every composite, with the identity of CAL_NULL."""
    for key, bank, name in product(VIEWS, BANKS, STRATA):
        cut = sealed.cuts[key, bank]
        row = {"record": l17.CUT, **views[key], **_where(bank, r0.CAL_COHORT, name, sealed.sets),
               "rule": COMPONENT, "status": cut.strata[name],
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
    for key, (cohort, bank), name in product(VIEWS, FINALS, STRATA):
        monitor = monitors[key, bank]
        row = {"record": r0.ARM, **views[key], **_where(bank, cohort, name, sets),
               "rule": COMPOSITE, "status": monitor.status, "composite_status": monitor.status,
               "n_failed": failed.get((cohort, key, name)), **l17._threshold_fields(monitor)}
        if monitor.hits:
            row.update(r0._outcome_fields(cohort[0], monitor.hits[cohort, name]))
            row.update(r0._hold_fields(monitor, name))
            if row["n_invalid"]:
                row["status"] = WITHHELD
        yield row


def contrast_rows(views, monitors, sets):
    """JEPA minus each control on shared bases, beside the attained HOLD risk of both."""
    for (left, right), (cohort, bank), name in product(PAIRS, FINALS, STRATA):
        pair = [monitors[key, bank] for key in (left, right)]
        row = {"record": r0.CONTRAST, "width": WIDTH, "dim_matched": True,
               **_where(bank, cohort, name, sets), "rule": COMPOSITE,
               "status": r0.PAIR_UNUSABLE, **l17._threshold_fields(pair[0]),
               **r0._hold_fields(pair[0], name)}
        for field in l12.SIDE:
            row[field] = views[left].get(field)
            row[f"reference_{field}"] = views[right].get(field)
        for field, value in r0._hold_fields(pair[1], name).items():
            row[f"reference_{field}"] = value
        if pair[1].threshold is not None:
            row["reference_boundary"] = pair[1].threshold.boundary
        values = [r0._base_values(cohort[0], monitor.hits[cohort, name])
                  for monitor in pair if monitor.hits]
        for metric in r0.METRICS[cohort[0]]:
            measured = r0._contrast(metric, values) if len(values) == 2 else {}
            yield {**row, "metric": metric, **measured}


def base_table(monitors, plan):
    """First hit and status of every HOLD and ALT base; a view without a cutoff keeps its rows."""
    parts = []
    for key, (cohort, bank), name in product(VIEWS, FINALS, STRATA):
        (role, kind, _), monitor = cohort, monitors[key, bank]
        hits, status = np.full(plan.n[role], INVALID), monitor.status
        if monitor.hits:
            hits = monitor.hits[cohort, name]
            status = np.where(hits > 0, ALARM, np.where(hits == INVALID, PATH_INVALID, NO_ALARM))
        parts.append(pd.DataFrame({
            "role": role, "condition": name, "target": kind or NO_TARGET, "bank": bank,
            "arm": key[1], "base_id": plan.first[role] + np.arange(len(hits)),
            "first_hit": pd.Series(hits, dtype="Int64").where(hits > 0), "status": status}))
    return pd.concat(parts, ignore_index=True)[list(BASE_COLUMNS)]


def run(study, plan, source_csv, directory, *, device):
    """Verify, seal and audit the four views; returns the table, the base table and the setup."""
    device = resolve_device(device)
    l12._match("device", str(device), study.device)
    families, provenance = l12.freeze_families(study, source_csv, directory, device)
    families = [family._replace(views={
        key: view for key, view in family.views.items() if key in VIEWS}) for family in families]
    families = [family for family in families if family.views]
    frozen = {key: view.fields for family in families for key, view in family.views.items()}
    l12._match("frozen views", sorted(frozen), sorted(VIEWS))
    world = make_world(e0.SEED, plan.world_id)
    targets = {kind: make_target(world, kind, KL) for kind in BANK_OF}
    draws = Draws(world, plan, targets)
    sealed = seal(families, draws)
    monitors, sets, failed = audit(families, sealed, draws)
    views = {key: {**frozen[key], **sealed.fields[key]} for key in VIEWS}
    setup = {
        "init_id": study.init_id, "device": study.device, "source_rows": study.source_rows,
        "source_sha256": study.source_sha256, "profile": asdict(study.screen.profile),
        "plan": asdict(plan), "cell": l12.CELL, "design": DESIGN, "alpha": ALPHA, "kl": KL,
        "banks": BANK_OF, "views": VIEWS, "pairs": PAIRS, "strata": STRATA,
        "private_scale": r0.PRIVATE_SCALE, **l12.HORIZON, "windows": r0.WIDTHS,
        "path_batch": r0.PATH_BATCH, "row_batch": r0.ROW_BATCH, "deff": r0.DEFF}
    shared = {
        **provenance, **l12.HORIZON, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
        "scope": plan.scope, "design": DESIGN, "setup_sha256": _json_sha256(setup),
        "seal_sha256": sealed.sha256, "data_world_id": plan.world_id,
        "norm_sha256": sealed.norm_sha256, "norm_replicate": plan.first[NORM],
        "n_norm": plan.n[NORM], "n_cal": plan.n[CAL], "n_hold": plan.n[HOLD],
        "n_alt": plan.n[ALT], "risk_equivalence": NOT_ESTABLISHED}
    rows = [*({"record": l03.FIT, **view, "role": PRETRAIN, "status": COMPLETE}
              for view in views.values()),
            *cut_rows(views, sealed), *arm_rows(views, monitors, sets, failed),
            *contrast_rows(views, monitors, sets)]
    table = pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS))
    return table, base_table(monitors, plan), setup


def main(argv=None):
    """Publish both tables from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="L4-RISK common calibration comparison")
    parser.add_argument("--checkpoint-dir", type=Path, required=True,
                        help="private L13 directory with the manifest and the fitted states")
    parser.add_argument("--source-csv", type=Path, required=True, help="original L05 table")
    parser.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    parser.add_argument("--output", type=Path, required=True, help="new aggregate CSV path")
    parser.add_argument("--base-output", type=Path, required=True, help="new first-hit CSV path")
    parser.add_argument("--smoke", action="store_true",
                        help="small profiling run on the smoke world at separate counters")
    args = parser.parse_args(argv)
    if args.output.resolve() == args.base_output.resolve():
        parser.error("--output and --base-output must differ")
    for path in (args.output, args.base_output):
        e0._check_new(path)
    started = time.perf_counter()
    table, bases, setup = run(PRIMARY, SMOKE if args.smoke else FINAL, args.source_csv,
                              args.checkpoint_dir, device=args.device)
    usage = {"seconds": round(time.perf_counter() - started, 1),
             "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        usage["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    base_digest = e0.publish(bases, args.base_output)
    table["base_csv_sha256"] = base_digest
    digest = e0.publish(table, args.output)
    print(f"setup={json.dumps(setup, sort_keys=True)}")
    print(f"profile={json.dumps(usage, sort_keys=True)}")
    print(f"torch={torch.__version__} numpy={np.__version__}")
    print(f"{args.base_output.name} rows={len(bases)} csv_sha256={base_digest}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

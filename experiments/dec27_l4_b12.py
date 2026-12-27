"""B12 temporal bridge: causal filters under one Page clock, DEV checks only.

CLI: python -m experiments.dec27_l4_b12 --output CSV
     [--source-csv CSV --checkpoint-dir DIR --device cuda:0]
Exit status is 0 for a published table whose ARM and IDENTITY rows are all COMPLETE, or
VIEW_NOT_SUPPLIED without the optional inputs. A failed check or an unusable filter or geometry of
a supplied view still publishes the table, with exit status 1. Any mismatch raises and publishes
nothing. Nothing is trained, calibrated or overwritten, and no CAL, HOLD or ALT key is drawn. The
table has checks only, without a score, a cutoff or an outcome.

Views: JEPA, RECONSTRUCTION and PCA of L4-INNOV at width 8, which L24 verifies from the three
optional inputs. Without them only PCA is refitted on its PRETRAIN rows, manifest_sha256 is empty
and the neural arms are listed as VIEW_NOT_SUPPLIED.

Arms: UNFILTERED, RAW_FITTED before the encoder and LATENT_FITTED after it, by the L4-INNOV fits
without its coefficient oracle. A filter reads the current and the previous observation. Tick 0
stays in the path unchanged, and a filtered row keeps the tick of its current observation.

Score: DIAGONAL_LR_JS of B03 from tick 65 on for every arm, on codes standardized by the NORM fit
of that arm. score_codes receives this fit and the codes, and no lag, direction, alternative or
onset. The filter lookback does not move this clock.

Cohorts of world 101: base b is replicate 5730000 + b of HEAD_TRAIN for FILTER_FIT, 5740000 + b
of NORM (its first 256 ticks) and 5750000 + b of DIAG for DEV. The DIAG counters are disjoint
from the C04 reservoirs, which are DIAG draws too. All follow the AR(1) null of L18. Filters and
geometry are fixed before DEV is drawn.

DEV alternatives: all change the same null innovations, from tick index 125 on.
    OBSERVED_STEP            adds the frozen L05 MEAN vector delta to the level
    INNOVATION_SHIFT         adds delta to the standardized innovation
    INNOVATION_SHIFT_RAW_KL  adds s delta to the standardized innovation
The first two are the historical pair and differ in raw information. With J the KL of delta per
IID tick and H = 125, s solves H s^2 J = J [1 + (H - 1)(1 - phi)^2] / (1 - phi^2). The raw KL of
the first H changed ticks given the unchanged prefix is then that of OBSERVED_STEP. The three are
locked before any draw. This is a generator-side diagnostic, not an encoded information bound.
It matches neither later ticks nor the shape of the level change.

Table: TARGET rows hold the locked constructions and ARM rows the status and checks of every arm
and cohort. causal_prefix replaces all raw rows from tick index 125 on and compares the earlier
codes and scores. IDENTITY rows compare a zero-lag filter with no filter on the IID innovations.
All comparisons are bit for bit. Wall time is printed only, so a rerun can repeat the CSV digest.

Next stage: trajectory CAL per arm in this regime. Until then no score has a risk, and the arms
are not compared.
"""
import argparse
import json
import math
import time
from functools import partial
from pathlib import Path
from types import MappingProxyType
from typing import NamedTuple

import numpy as np
import pandas as pd

from experiments import dec26_l4_innov as innov
from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l18 as l18
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec26_l4_temp as temp
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    DIAG, HEAD_TRAIN, NORM, OBS_DIM, ONSET, PRETRAIN, TICKS, make_target, make_world,
    target_moments)
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE

PRIMARY, VIEWS = innov.PRIMARY, innov.VIEWS
PLAN = risk.Plan(
    "DEV_ONLY", PRIMARY.screen.profile.world_id, {HEAD_TRAIN: 32, NORM: 16, DIAG: 8},
    {HEAD_TRAIN: 5730000, NORM: 5740000, DIAG: 5750000})
FILTERS = UNFILTERED, RAW, LATENT = innov.UNFILTERED, innov.RAW_FITTED, innov.LATENT_FITTED
MATCHED_SHIFT = "INNOVATION_SHIFT_RAW_KL"
COHORTS = (innov.AR_NULL, innov.OBSERVED_STEP, innov.INNOVATION_SHIFT, MATCHED_SHIFT)
DESIGN, TARGET, LOCKED = "TEMPORAL_BRIDGE_EQUAL_RAW_INFORMATION", "TARGET", "LOCKED"
NOT_SUPPLIED, TOO_FEW_ACTIVE = "VIEW_NOT_SUPPLIED", "NORM_TOO_FEW_ACTIVE"
PASSED = (COMPLETE, NOT_SUPPLIED)
CHECKS = ("first_row_aligned", "finite", "silent_before_first_score", "causal_prefix")
VIEW = ("arm", "readout", "width", "state_sha256", "readout_sha256")
COLUMNS = (
    "source", "protocol", "scope", "design", *b01.SOURCE, "target_lock_sha256", "frozen_sha256",
    "detector", "windows", "radial_cap", *l12.HORIZON, "null_condition", "ar_phi",
    "norm_first_replicate", "n_norm_paths", "norm_ticks", "norm_base_sha256", "norm_rows_sha256",
    "record", *VIEW, "filter", "filter_space", "filter_class", "coefficient_source",
    "filter_lookback_rows", "filter_status", "lag_coefficient", "lag_rank", "filter_fit_role",
    "filter_fit_tag", "n_fit_paths", "n_lag_pairs", "filter_fit_sha256", "filter_sha256",
    "norm_status", "n_active", "monitor_reference_sha256", "role", "cohort", "n_base",
    "first_replicate", "base_sha256", "rows_sha256", "target_kind", "target_sha256",
    "shift_rule", "shift_added_to", "shift_units", "shift_scale", "shift_onset_index",
    "shift_sha256", "level_gain_first", "level_gain_limit", "pairing", "iid_tick_kl",
    "block_kl_ticks", "raw_block_kl", "raw_block_kl_status", "encoded_block_kl_status",
    "kl_comparison", *CHECKS, "n_failed", "codes_equal", "scores_equal",
    "max_code_difference", "status")


class Arm(NamedTuple):
    """One frozen arm: its filter fit, its status and the NORM geometry, if any."""
    filter: innov.Fitted
    status: str
    fit: b02.Fit = None


def load_frozen(source_csv, directory, device):
    """{view: FrozenView} verified by L24, or the refitted PCA alone without a directory."""
    if directory is not None:
        found = l24.load_views(source_csv, directory, device=device)
        return {key: found[key[1]] for key in VIEWS}
    profile, key = PRIMARY.screen.profile, VIEWS[-1]
    pretrain = a1._fit_rows(l12.CELL, profile)[PRETRAIN]
    family = l12.linear_family(pretrain)
    view = family.views[key]
    fields = {**view.fields, "profile": profile.name, "cell": l12.CELL, "seed": e0.SEED,
              "world_id": profile.world_id, "n_pretrain": len(pretrain),
              "pretrain_sha256": array_sha256(pretrain)}
    return {key: l24.FrozenView(MappingProxyType(fields), family.encode, view.project)}


def lock_design(draws):
    """{construction: table fields} of the historical pair and of the raw KL match."""
    locked = innov.lock_targets(draws)
    per_tick, shifted = draws.target.kl_alt_null, locked[innov.INNOVATION_SHIFT]
    ratio = locked[innov.OBSERVED_STEP]["raw_block_kl"] / innov.innovation_block_kl(per_tick)
    scale = math.sqrt(ratio)
    locked = {name: {**fields, "shift_scale": 1.0} for name, fields in locked.items()}
    locked[MATCHED_SHIFT] = {
        **shifted, "shift_scale": scale, "shift_sha256": array_sha256(scale * draws.shift),
        "level_gain_first": scale * shifted["level_gain_first"],
        "level_gain_limit": scale * shifted["level_gain_limit"],
        "iid_tick_kl": ratio * per_tick,
        "raw_block_kl": innov.innovation_block_kl(ratio * per_tick),
        "kl_comparison": "RAW_PATH_KL_MATCHED_SECONDARY"}
    return locked


def draw_dev(draws, locked):
    """(IID innovations, their table fields, {cohort: (rows, table fields)}) of DEV."""
    innovations, fields = innov.collect(draws, DIAG)
    levels = l18.autoregress(innovations)
    cohorts = {innov.AR_NULL: levels}
    for name, chosen in locked.items():
        observed = name == innov.OBSERVED_STEP
        rows = (levels if observed else innovations).copy()
        rows[:, ONSET:] += chosen["shift_scale"] * draws.shift
        cohorts[name] = rows if observed else l18.autoregress(rows)
    return innovations, fields, {
        name: (rows, {**fields, "cohort": name, "rows_sha256": array_sha256(rows)})
        for name, rows in cohorts.items()}


def _encode(view, paths):
    return view(paths.reshape(-1, OBS_DIM)).reshape(*paths.shape[:2], -1)


def _operators(filters):
    return {name: fitted.operator for name, fitted in filters.items()
            if fitted.status == COMPLETE}


def fit_geometry(codes):
    """(status, B02 Fit or None) of the filtered NORM codes (n, T, d) of one arm."""
    rows = codes.reshape(-1, codes.shape[-1])
    if not np.isfinite(rows).all():
        return r0.NORM_NONFINITE, None
    fit = b02.fit_geometry(rows, role=NORM)
    few = fit.reference.active.sum() < kernels.MIN_DIM[kernels.DIAGONAL]
    return TOO_FEW_ACTIVE if fit.status == COMPLETE and few else fit.status, fit


def fit_arms(embed, paths, norm):
    """{(view, filter): Arm} with filters from FILTER_FIT paths, then geometry from NORM paths."""
    raw, arms = innov.fit_raw(paths), {}
    for key, encode in embed.items():
        filters = {UNFILTERED: innov.Fitted(COMPLETE), RAW: raw,
                   LATENT: innov.fit_latent(encode(paths))}
        codes = innov.arm_codes(encode, _operators(filters), norm)
        for name, fitted in filters.items():
            state = fit_geometry(codes[name]) if name in codes else (fitted.status, None)
            arms[key, name] = Arm(fitted, *state)
    return arms


def score_codes(fit, codes):
    """(paths, ticks) B03 DIAGONAL_LR_JS Page scores of codes (paths, ticks, dim) of one arm."""
    return b03.score(kernels.DIAGONAL, fit, b02.diagonal(fit, codes))


def check_arms(encode, arms, rows):
    """{filter: status and check fields} of the arms of one view on one cohort."""
    changed, operators = rows.copy(), _operators({name: arm.filter for name, arm in arms.items()})
    changed[:, ONSET:] = 1.0 - 2.0 * changed[:, ONSET:]
    codes, again = (innov.arm_codes(encode, operators, part) for part in (rows, changed))
    found = {}
    for name, arm in arms.items():
        if arm.status != COMPLETE:
            found[name] = {"status": arm.status}
            continue
        scores, other = (score_codes(arm.fit, part[name]) for part in (codes, again))
        pairs = (codes[name], again[name]), (scores, other)
        checks = {
            "first_row_aligned": codes[name].shape == codes[UNFILTERED].shape and np.array_equal(
                codes[name][:, 0], codes[UNFILTERED][:, 0]),
            "finite": bool(np.isfinite(codes[name]).all() and np.isfinite(scores).all()),
            "silent_before_first_score": not scores[:, :kernels.FIRST_TICK - 1].any(),
            "causal_prefix": all(np.array_equal(
                left[:, :ONSET], right[:, :ONSET], equal_nan=True) for left, right in pairs)}
        found[name] = {
            **checks, "n_failed": int(np.isnan(scores).any(axis=1).sum()),
            "status": COMPLETE if all(checks.values()) else b02.CHECK_FAILED}
    return found


def check_identity(encode, arms, rows):
    """{filter space: fields} of a zero-lag filter against no filter, compared bit for bit."""
    raw, latent = (arms[name].filter.center for name in (RAW, LATENT))
    width, plain = len(latent), arms[UNFILTERED]
    codes = innov.arm_codes(encode, {
        UNFILTERED: None, RAW: innov.LagFilter(raw, 0.0, 1.0),
        LATENT: innov.LagFilter(latent, np.zeros((width, width)), np.ones(width))}, rows)
    levels, found = codes.pop(UNFILTERED), {}
    for name, filtered in codes.items():
        equal = {"codes_equal": np.array_equal(filtered, levels)}
        status = plain.status
        if status == COMPLETE:
            equal["scores_equal"] = np.array_equal(
                *(score_codes(plain.fit, side) for side in (filtered, levels)))
            status = COMPLETE if all(equal.values()) else innov.IDENTITY_FAILED
        found[innov.FILTERS[name].filter_space] = {
            **equal, "max_code_difference": float(np.abs(filtered - levels).max()),
            "status": status}
    return found


def run(views, plan):
    """(table, wall seconds by stage) of all arms, with the design locked before any draw."""
    world = make_world(e0.SEED, plan.world_id)
    for key, view in views.items():
        found = view.fields["seed"], view.fields["world_id"]
        l12._match(f"{key[1]} source world", found, (world.seed, world.world_id))
    clock = l12.HORIZON["ticks"], l12.HORIZON["first_score_tick"]
    l12._match("score clock", (TICKS, kernels.FIRST_TICK), clock)
    target = make_target(world, l12.TARGET_KIND, l12.KL)
    draws = temp.Draws(world, plan, target, target_moments(world, target)[0])
    locked = lock_design(draws)
    lock = risk._json_sha256(locked)
    print(f"locked targets={len(locked)} target_lock_sha256={lock}", flush=True)
    started = time.perf_counter()
    paths, fit_set = innov.collect(draws, HEAD_TRAIN)
    norm, norm_set = innov.collect(draws, NORM, innov.NORM_TICKS)
    embed = {key: partial(_encode, view) for key, view in views.items()}
    arms, fields = fit_arms(embed, paths, norm), {}
    for (key, name), arm in arms.items():
        view = {field: views[key].fields.get(field) for field in VIEW}
        state = arm.status, arm.fit and arm.fit.reference
        fields[key, name] = innov.arm_fields(view, name, arm.filter, state, fit_set)
        fields[key, name]["filter_lookback_rows"] = int(name != UNFILTERED)
    frozen = risk._json_sha256([norm_set, *fields.values()])
    seconds = {"fit": time.perf_counter() - started}
    print(f"frozen arms={len(arms)} frozen_sha256={frozen}", flush=True)
    innovations, iid_set, cohorts = draw_dev(draws, locked)
    rows = [{"record": TARGET, "cohort": name, **chosen, "status": LOCKED}
            for name, chosen in locked.items()]
    for key in VIEWS:
        started = time.perf_counter()
        place = dict(zip(("readout", "arm", "width"), key))
        own = {name: arms[key, name] for name in FILTERS if key in views}
        for cohort, (part, described) in cohorts.items():
            checks = check_arms(embed[key], own, part) if own else {}
            for name in FILTERS:
                rows.append({
                    "record": r0.ARM, **place, "filter": name, **described,
                    **fields.get((key, name), {}),
                    **checks.get(name, {"status": NOT_SUPPLIED})})
        if own:
            for space, checked in check_identity(embed[key], own, innovations).items():
                rows.append({"record": innov.IDENTITY, **place, "filter": innov.ZERO_LAG,
                             "filter_space": space, "lag_coefficient": 0.0, **iid_set, **checked})
            seconds[key[1]] = time.perf_counter() - started
    shared = {
        **{name: next(iter(views.values())).fields.get(name) for name in b01.SOURCE},
        **l12.HORIZON, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME, "scope": plan.scope,
        "design": DESIGN, "target_lock_sha256": lock, "frozen_sha256": frozen,
        "detector": kernels.DIAGONAL, "windows": " ".join(map(str, kernels.WINDOWS)),
        "radial_cap": kernels.RADIAL_CAP, "null_condition": l18.AR, "ar_phi": l18.AR_PHI,
        "norm_first_replicate": norm_set["first_replicate"], "n_norm_paths": norm_set["n_base"],
        "norm_ticks": innov.NORM_TICKS, "norm_base_sha256": norm_set["base_sha256"],
        "norm_rows_sha256": norm_set["rows_sha256"]}
    l12._match("undeclared columns", sorted(set().union(*rows) - set(COLUMNS)), [])
    table = pd.DataFrame([{**shared, **row} for row in rows], columns=list(COLUMNS))
    return table, seconds


def main(argv=None):
    """Publish the DEV check table from the command line and return the process exit status."""
    parser = argparse.ArgumentParser(description="B12 temporal bridge DEV smoke")
    parser.add_argument("--output", type=Path, required=True, help="new check table CSV path")
    parser.add_argument("--source-csv", type=Path, help="original L05 table")
    parser.add_argument("--checkpoint-dir", type=Path,
                        help="private L13 directory with the manifest and the fitted states")
    parser.add_argument("--device", help="cuda:0, the device of both inputs")
    args = parser.parse_args(argv)
    given = [value is not None for value in (args.source_csv, args.checkpoint_dir, args.device)]
    if any(given) and not all(given):
        parser.error("--source-csv, --checkpoint-dir and --device must be given together")
    e0._check_new(args.output)
    started = time.perf_counter()
    views = load_frozen(args.source_csv, args.checkpoint_dir, args.device)
    loaded = time.perf_counter() - started
    table, seconds = run(views, PLAN)
    digest = e0.publish(table, args.output)
    for (record, status), count in table.groupby(["record", "status"], sort=False).size().items():
        print(f"{record} {status} rows={count}")
    seconds = {"load": loaded, **seconds, "total": time.perf_counter() - started}
    rounded = {name: round(value, 3) for name, value in seconds.items()}
    print(f"seconds={json.dumps(rounded)}")
    print(f"numpy={np.__version__}")
    print(f"{args.output.name} rows={len(table)} csv_sha256={digest}")
    checked = table.loc[table["record"] != TARGET, "status"]
    return int(not checked.isin(PASSED).all())


if __name__ == "__main__":
    raise SystemExit(main())

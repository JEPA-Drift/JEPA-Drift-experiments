"""F28-L10-K: the B11 type-blind bank with calibrated channel units, design and FIT/DEV stage.

CLI: python -m experiments.dec28_l4_f28_l10 STAGE [...]
    design  --ready JSON --output JSON: every fixed choice; no row is drawn, no encoder is loaded
    smoke   --output-dir DIR --private-dir DIR: every step on toy codes, on the CPU
    fit     RUN --design-sha256 HEX: FIT.csv, FIT.json and the private MAPS.npz
    dev     RUN --fit-sha256 HEX: DEV.csv and DEV.json
RUN is --source-csv CSV --checkpoint-dir DIR --cache-root DIR --scales JSON --device cuda:0
--code-commit SHA --output-dir DIR --private-dir DIR. Exit status is 0 for a complete stage. Any
mismatch raises. Nothing is trained, selected or overwritten, and a JSON file is written last.

Question: does the starvation of one B11 member come from the units of the two channels, or from
the price of covering both change types?

Channels, per frozen view: RAW_LOCATION and RAW_SECOND_MOMENT are the two accepted B11 members.
ODD_LOCATION is the same Page score on (g(x) - g(-x)) / 2 about a known zero, which is privileged
synthetic information and costs two encoder passes. A bank is one location reading beside
RAW_SECOND_MOMENT, so the covariance channel is the same array in every comparison.

Rules of a bank: FOUR_DEV_MEAN divides each channel by its mean of four DEV_NULL base maxima. The
raw scales are the published B11 ones, repeated bit for bit. The odd scale is a prospective repeat
of that rule on the same four bases and has no history. TAIL_UNIT maps the running maximum of each
channel to -log survival among SCORE_FIT base maxima, through the pinned F28-I04 kernel. Both use
one joint cutoff at alpha. MEMBER_UNION keeps raw scores and one cutoff at alpha / 2 per channel.
ORACLE arms are single channels at alpha for their own change type, privileged and kept apart.

Units: a base with both signs is one epoch. A map entry is the largest score of a base over both
signs and ticks 65 to 375. Each signed path is then read by its own causal running maximum.

Regimes: SCORE_FIT alternates CLEAN and PRIVATE_SCALE_X2 over disjoint bases and pools them into
one map with equal declared weights. No regime, target or onset enters a map call, a score or a
crossing. CAL ranks both regimes apart and keeps the larger cutoff, as B11 did.

Roles: PLANS holds the generator keys, all in REGION. CAL, HOLD and ALT are declared and closed:
no stage here can draw them. The W101 DEV stage computes checks and costs, and no cutoff or
crossing. Only the smoke run ranks cutoffs, on toy roles, to exercise the records of a later
delivery: RISK, TARGET and WORST rows. They are no evidence about an arm.

First crossing: a bank alarms at the first tick at which any member is strictly above its cutoff.
That member is counted as first, and two members at one tick count as a tie and for neither. The
own first tick of every member is kept too, even after the alarm of the bank.

Reading: one world, conditional on the fits, scales and map. A tail unit is neither a p-value of a
single tick nor an e-value. It saturates at log(n + 1), where no strict crossing is possible.
"""
import argparse
import hashlib
import json
import resource
import time
from collections import Counter
from dataclasses import asdict
from functools import partial
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l24 as l24
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b11 as b11
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import dec28_l4_f28_l06 as l06
from experiments import dec28_l4_f28_l07 as l07
from experiments import masked_night_data as d0
from experiments import masked_night_linear as linear
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, COVARIANCE, DIAG, HOLD, MEAN, NORM, ONSET, PRETRAIN, TICKS)
from experiments.masked_night_reconstruction import array_sha256
from experiments.masked_night_train import COMPLETE
from jepadrift.monitors import epoch_tail_bank as tails

SCHEMA, DESIGN = "F28_L10_V1", "TYPE_BLIND_BANK_WITH_CALIBRATED_CHANNEL_UNITS"
PRODUCTION, TOY, FIT, DEV = "W101_FIT_DEV", "TOY_WITNESS_NOT_EVIDENCE", "FIT", "DEV"
SNAPSHOT = "4ae545967094839034b94172359a77c5d6a39665"
PEER = {
    "commit": "2a796c2786acf6fbbc6f91bb8d6a3d2c93d66b0f",
    "kernel_sha256": "86b0ca64f52c9364da331e75a45530e82106bed5b85ff6b21bdc80553d18fb18",
    "ready_sha256": "36d7a34aa83ac0a425dbd7632ceccb7f3532b56f5643c1e0e0050e99e91e961f"}
# Published B11 identities: its scale artifact and both registered targets.
SCALES_SHA256 = "88581ca017858a3d73133782aa45169a52760143d8d1360e003443eeec3f12f3"
TARGET_SHA256 = {
    MEAN: "a169d5d817f1a96214cdb9d10fe20858fe60770f7bc7171fcbca3272c9101759",
    COVARIANCE: "300cf9f48c3ac7c3a1c0e1817a54aad1a6a7ae5c4b58e99c43d7227242854588"}
VIEWS, TARGETS, NONE = b11.VIEWS, (MEAN, COVARIANCE), b01.NO_TARGET
RAW, ODD, SPREAD = pc.RAW, pc.ODD, "RAW_SECOND_MOMENT"
LOCATIONS = {RAW: "RAW_LOCATION", ODD: "ODD_LOCATION"}
CHANNELS = (*LOCATIONS.values(), SPREAD)
KIND = {**dict.fromkeys(LOCATIONS.values(), "location"), SPREAD: "covariance"}
# Channels that are B11 members, and so have a published scale.
MEMBER = {LOCATIONS[RAW]: b11.LOCATION, SPREAD: b11.SPREAD}
HISTORICAL, PROSPECTIVE = "PUBLISHED_B11_SCALE", "PROSPECTIVE_REPEAT_OF_THE_B11_RULE"
SCALED, TAIL, UNION, ORACLE = "FOUR_DEV_MEAN", "TAIL_UNIT", "MEMBER_UNION", "ORACLE"
ALPHA = pc.ALPHA
LEVELS = {SCALED: ALPHA, TAIL: ALPHA, UNION: ALPHA / 2, ORACLE: ALPHA}
START, CHUNK = b11.START, b03.CHUNK
CLOCK = tails.ScoringClock(START + 1, TICKS)
SCORE_FIT, SCALE_DEV = "SCORE_FIT", "SCALE_DEV"
DEV_NULL, DEV_CHANGE, WITNESS = "DEV_NULL", "DEV_CHANGE", "WITNESS"
TOY_CAL, TOY_HOLD, TOY_ALT = "TOY_CAL", "TOY_HOLD", "TOY_ALT"
SCALE, TAIL_MAP, CHECK = "SCALE", "TAIL_MAP", "CHECK"
TIMING, PROJECTION = "TIMING", "PROJECTION"
RISK, TARGET, WORST = "RISK", "TARGET", "WORST"
PARTS, MAPS_FILE, TOY_PRETRAIN = ("DRAW", "ENCODE", "SCORE"), "MAPS.npz", 2048
# No study of the snapshot uses a replicate of this region.
REGION = range(8000000, 8100000)
CLOSED = {CAL: b01.Key(CAL, 8010000, 512), HOLD: b01.Key(HOLD, 8020000, 1024),
          ALT: b01.Key(ALT, 8030000, 128)}
# Fresh keys for the one enlargement that the contract allows, closed as well.
EXPANSION = {CAL: b01.Key(CAL, 8040000, 2048), HOLD: b01.Key(HOLD, 8050000, 4096),
             ALT: b01.Key(ALT, 8060000, 256)}
PLANS = {
    PRODUCTION: {
        SCORE_FIT: b01.Key(DIAG, 8000000, 1024), DEV_NULL: b01.Key(DIAG, 8002000, 16),
        DEV_CHANGE: b01.Key(ALT, 8003000, 4)},
    TOY: {
        NORM: b01.Key(NORM, 8090000, 4), SCALE_DEV: b01.Key(DIAG, 8091000, 4),
        SCORE_FIT: b01.Key(DIAG, 8092000, 40), DEV_NULL: b01.Key(DIAG, 8093000, 2),
        DEV_CHANGE: b01.Key(ALT, 8094000, 2), TOY_CAL: b01.Key(DIAG, 8095000, 40),
        TOY_HOLD: b01.Key(DIAG, 8096000, 4), TOY_ALT: b01.Key(ALT, 8097000, 2)}}
OPEN = {FIT: (NORM, SCALE_DEV, SCORE_FIT), DEV: (DEV_NULL, DEV_CHANGE),
        WITNESS: (TOY_CAL, TOY_HOLD, TOY_ALT)}
GATES = {
    CAL: ["APPROVED_FIT_JSON", "APPROVED_DEV_JSON", "PRIVATE_MAPS_AT_THE_FIT_DIGEST",
          "SEPARATE_DELIVERY"],
    HOLD: ["APPROVED_CAL_JSON_WITH_EVERY_CUTOFF"], ALT: ["APPROVED_HOLD_JSON"]}
CONTRASTS = {
    "UNITS": "TAIL_UNIT_MINUS_FOUR_DEV_MEAN_OF_ONE_BANK",
    "CALIBRATION": "TAIL_UNIT_MINUS_MEMBER_UNION_OF_ONE_BANK",
    "READING": "ODD_BANK_MINUS_RAW_BANK_UNDER_ONE_RULE",
    "SEARCH_COST": "BANK_MINUS_THE_ORACLE_OF_ITS_OWN_CHANNEL_FOR_THAT_TARGET"}
SOURCES = (
    "dec26_l4_l12", "dec26_l4_l24", "dec26_l4_risk", "dec27_l4_b01", "dec27_l4_b02",
    "dec27_l4_b03", "dec27_l4_b03_scores", "dec27_l4_b11", "dec27_l4_f28_l03",
    "dec27_l4_parity", "dec27_l4_parity_control", "dec28_l4_f28_l05_outcomes",
    "dec28_l4_f28_l06", "dec28_l4_f28_l07", "dec28_l4_f28_l10", "jepa_cond/audit_metrics",
    "masked_night_data", "masked_night_linear", "masked_night_monitor",
    "masked_night_monitor_run", "masked_night_run")


class Arm(NamedTuple):
    """Rule of one arm, its channels, and the change type it must know or NONE."""
    rule: str
    channels: tuple
    target: str


class Cell(NamedTuple):
    """One role, its target or NONE, and its null regime."""
    role: str
    target: str
    stratum: str


class Source(NamedTuple):
    """Frozen {view: rows -> codes}, the W101 generator, its targets and their identity."""
    views: dict
    world: d0.World
    targets: dict
    identity: dict


class Reference(NamedTuple):
    """{view: codes} of NORM and of the four scale bases, and the B11 scales or None."""
    norm: dict
    dev: dict
    locked: b11.Locked


class Frozen(NamedTuple):
    """{(view, reading): Fit}, {view: one scale per channel} and {view: EpochTailMap}."""
    fits: dict
    scales: dict
    maps: dict


ARMS = {
    **{f"{part}_{rule}": Arm(rule, (channel, SPREAD), NONE)
       for rule, (part, channel) in product((SCALED, TAIL, UNION), LOCATIONS.items())},
    **{f"{ORACLE}_{channel}": Arm(ORACLE, (channel,), MEAN) for channel in LOCATIONS.values()},
    f"{ORACLE}_{SPREAD}": Arm(ORACLE, (SPREAD,), COVARIANCE)}


def key_bases(key):
    """Replicates of one generator key."""
    return range(key.first, key.first + key.n_base)


def regime_bases(key):
    """{regime: bases} of SCORE_FIT, alternating, so that no base enters the map twice."""
    return {stratum: key_bases(key)[column::len(b01.STRATA)]
            for column, stratum in enumerate(b01.STRATA)}


def columns(arm):
    """Positions of the channels of one arm in CHANNELS."""
    return [CHANNELS.index(channel) for channel in arm.channels]


def check_plans():
    """Raise unless every replicate lies in REGION and belongs to one role alone."""
    used = [base for plan in (*PLANS.values(), CLOSED, EXPANSION) for key in plan.values()
            for base in key_bases(key)]
    l12._match("replicates outside the region", [base for base in used if base not in REGION], [])
    l12._match("number of distinct replicates", len(set(used)), len(used))


def open_key(scope, role, stage):
    """Generator key of a role, if this stage may draw it in this scope."""
    if role not in OPEN[stage] or role not in PLANS[scope]:
        raise ValueError(f"{role} is closed in stage {stage} of {scope}")
    return PLANS[scope][role]


def check_ready(path):
    """Raise unless the pinned F28-I04 READY file names the kernel, clock and operators here."""
    body = json.loads(out.read_exact(path, PEER["ready_sha256"]))
    expected = {
        "status": "READY", "kernel": tails.__name__, "kernel_sha256": PEER["kernel_sha256"],
        "axes": list(tails.AXES), "crossing_operators": dict(tails.OPERATORS),
        "fit_seal_sequence": list(tails.SEQUENCE), "first_scored_tick": CLOCK.first,
        "last_scored_tick": CLOCK.last, "tick_base": 1, "warm_up": tails.WARM_UP}
    l12._match("READY contract", {name: body[name] for name in expected}, expected)


def arm_fields(name):
    """Rule, channels, access and number of cutoffs of one arm."""
    arm = ARMS[name]
    odd, blind = LOCATIONS[ODD] in arm.channels, arm.target == NONE
    return {
        "arm": name, "rule": arm.rule, "channels": " ".join(arm.channels),
        "matched_target": arm.target, "regime_access": "NONE",
        "change_type_access": "NONE" if blind else "KNOWN_CHANGE_TYPE",
        "center_access": "PRIVILEGED_SYNTHETIC_CENTER" if odd else "NORM_ROWS_ONLY",
        "encoder_passes_per_row": 1 + odd, "level_per_cutoff": LEVELS[arm.rule],
        "n_cutoffs": len(arm.channels) if arm.rule == UNION else 1}


def closed_cells(role):
    """Base cells of one closed role: its bases in both regimes and in every target."""
    return len(b01.STRATA) * CLOSED[role].n_base * (len(TARGETS) if role == ALT else 1)


def design():
    """Every fixed choice of the study as strict JSON, with the digests of the files behind it."""
    check_plans()
    out.read_exact(Path(tails.__file__), PEER["kernel_sha256"])
    root = Path(__file__).parent
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "snapshot": SNAPSHOT, "peer": PEER,
        "seed": e0.SEED, "world_id": b01.UNIT.world_id, "init_id": b01.UNIT.init_id,
        "region": [REGION.start, REGION.stop - 1], "plans": {
            scope: {role: key._asdict() for role, key in plan.items()}
            for scope, plan in {**PLANS, "CLOSED": CLOSED, "EXPANSION": EXPANSION}.items()},
        "open": OPEN, "gates": GATES, "views": VIEWS, "width": b01.WIDTH,
        "members": b11.MEMBERS, "channels": CHANNELS, "centers": pc.CENTERS,
        "covariance_channel": "SAME_RAW_SECOND_MOMENT_ARRAY_IN_EVERY_BANK_OF_A_VIEW",
        "arms": [arm_fields(name) for name in ARMS],
        "scales": {
            "rule": "MEAN_OF_FOUR_DEV_NULL_BASE_MAXIMA_OVER_SIGNS_AND_SCORED_TICKS",
            "published_sha256": SCALES_SHA256, "regimes_seen": [CLEAN],
            "origin": {name: HISTORICAL if name in MEMBER else PROSPECTIVE for name in CHANNELS},
            "cutoff": "RANKED_AGAIN_ON_FRESH_CAL_AND_NOT_TAKEN_FROM_THE_B11_SEAL"},
        "tail_map": {
            "epoch": "BASE_MAXIMUM_OVER_BOTH_SIGNS_AND_SCORED_TICKS_PER_VIEW_AND_CHANNEL",
            "regimes": "ALTERNATING_DISJOINT_BASES_POOLED_WITH_EQUAL_WEIGHT",
            "input": "CAUSAL_RUNNING_MAXIMUM_OF_EACH_SIGNED_PATH_AND_NO_LABEL",
            "operators": dict(tails.OPERATORS), "saturation": "LOG_OF_ONE_PLUS_FIT_BASES"},
        "cutoffs": {
            "levels": LEVELS, "unit": "BASE_MAXIMUM_OVER_BOTH_SIGNS_AND_SCORED_TICKS",
            "regimes": "LARGER_OF_BOTH_STRICT_RANK_CUTOFFS_WITHOUT_REGIME_INPUT",
            "saturated": "REPORTED_AS_NO_POSSIBLE_CROSSING_AND_NEVER_LOWERED"},
        "first_crossing": "FIRST_STRICT_MEMBER_CROSSING_WITH_EQUAL_TICKS_COUNTED_AS_TIES",
        "failed_path": "RAISES_HERE_AND_COUNTS_AS_INVALID_IN_A_LATER_ROLE",
        "clock": l12.HORIZON, "regimes": b01.STRATA, "signs": b01.SIGNS, "kl_alt_null": b01.KL,
        "target_sha256": TARGET_SHA256, "change": "PERSISTENT_FROM_THE_ONSET_TICK_AS_IN_B11",
        "denominators": {role: {
            "bases_per_cell": key.n_base, "signed_paths_per_cell": len(b01.SIGNS) * key.n_base,
            "base_cells": closed_cells(role)} for role, key in CLOSED.items()},
        "primary_metric": "LARGER_MEAN_CAPPED_LOSS_OF_BOTH_TARGETS_PER_REGIME",
        "risk": "OWN_HOLD_RISK_OF_EVERY_ARM_AND_REGIME", "contrasts": CONTRASTS,
        "multiplicity": "NOT_CORRECTED", "selection": "NONE_AND_EVERY_ARM_ADVANCES",
        "expansion": "AT_MOST_ONCE_AT_THE_EXPANSION_KEYS_IN_A_SEPARATE_DELIVERY",
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
        "sources": {name: e0._sha256((root / f"{name}.py").read_bytes()) for name in SOURCES}})


def make_source(views, world, identity):
    """Source of the four views with both registered targets at the accepted KL."""
    l12._match("view order", tuple(views), VIEWS)
    targets = {kind: d0.make_target(world, kind, b01.KL) for kind in TARGETS}
    digests = {kind: risk._json_sha256(asdict(target)) for kind, target in targets.items()}
    return Source(views, world, targets, b03._plain({**identity, "target_sha256": digests}))


def load_study(args):
    """(Source, Reference) of W101, if the caches, views, targets and B11 scales all repeat."""
    root = args.cache_root
    locked = b11.load_scales(root, args.scales)
    l12._match("published B11 scales sha256", locked.sha256, SCALES_SHA256)
    found = f28.load_encoders(args.source_csv, args.checkpoint_dir, root, device=args.device)
    source = make_source(found.views, found.source.world, {
        "scales_sha256": locked.sha256,
        **{name: locked.body[name] for name in ("lineage", "norm", "dev", "transforms")}})
    l12._match("registered targets", source.identity["target_sha256"], TARGET_SHA256)
    norm, dev = (b03.open_arrays(root, name, b03.read_manifest(root, name)).arrays
                 for name in (b11.NORM_COHORT, b11.SCALE_COHORT))
    return source, Reference(norm, dev, locked)


def toy_study():
    """(Source, Reference) of three curved toy codes and a PCA, for a run without checkpoints."""
    def view(first, rows):
        """Eight shared columns beside private ones, with an odd and an even part."""
        part = rows[:, first:first + b01.WIDTH] + 0.5 * rows[:, -b01.WIDTH:]
        return np.tanh(part) + 0.2 * part ** 2

    world = d0.make_world(e0.SEED, b01.UNIT.world_id)
    views = {name: partial(view, b01.WIDTH * index) for index, name in enumerate(VIEWS[:3])}
    rows = d0.sample_rows(world, PRETRAIN, TOY_PRETRAIN)
    views[VIEWS[3]] = linear.fit_pca(rows, PRETRAIN, b01.WIDTH).transform
    source, codes = make_source(views, world, {"views": TOY}), []
    for role in (NORM, SCALE_DEV):
        key = open_key(TOY, role, FIT)
        cell = Cell(role, NONE, CLEAN)
        codes.append(l07.encode(views, draw_rows(source, key, cell, key_bases(key))))
    return source, Reference(*codes, None)


def draw_rows(source, key, cell, bases):
    """Observed pairs (base, sign, tick, 64) of one cell: a path after its regime, then -path."""
    if cell.target == NONE:
        paths = [d0.sample_rows(source.world, key.role, TICKS, replicate=base) for base in bases]
    else:
        target = source.targets[cell.target]
        paths = [d0.sample_pair(source.world, target, replicate=base)[1] for base in bases]
    paths = r0.apply_stratum(np.stack(paths), cell.stratum, source.world.nonlinear)
    return np.stack([sign * paths for sign in b01.SIGNS], axis=1)


def channel_scores(fits, view, codes):
    """(base, sign, tick, channel) scores of one view in the order of CHANNELS.

    A failed path raises, as it has no maximum. Odd scores must agree between the signs.
    """
    raw, fit = b11.member_scores(fits[view, RAW], codes), fits[view, ODD]
    paths = b03.map_paths(fit, pc.arm_codes(f"{ODD}_{view}{b01.WIDTH}", codes))
    odd = b03.score(b11.LOCATION, fit, paths).reshape(raw[b11.LOCATION].path.shape)
    scores = np.stack([raw[b11.LOCATION].path, odd, raw[b11.SPREAD].path], axis=-1)
    failed = ~np.isfinite(scores[:, :, START:]).all(axis=(2, 3))
    failed |= raw[b11.SPREAD].status != monitor.OK
    if failed.any():
        raise ValueError(f"{view} has {int(failed.sum())} failed paths, which have no tail unit")
    gap = np.abs(odd[:, 0] - odd[:, 1]).max()
    if not (np.array_equal(paths[1::2], -paths[::2]) and gap <= pc.REFLECTION_RTOL * odd.max()):
        raise ValueError(f"{view} odd codes or scores differ between the signs")
    return scores


def scored_chunks(source, fits, key, cell, bases, seconds):
    """Yield (bases, rows, {view: channel scores}) of one cell; seconds adds up the wall time."""
    for start in range(0, len(bases), CHUNK):
        part, clock = bases[start:start + CHUNK], [time.perf_counter()]
        rows = draw_rows(source, key, cell, part)
        clock.append(time.perf_counter())
        codes = l07.encode(source.views, rows)
        clock.append(time.perf_counter())
        scores = {view: channel_scores(fits, view, found) for view, found in codes.items()}
        clock.append(time.perf_counter())
        for name, left, right in zip(PARTS, clock, clock[1:]):
            seconds[name] += right - left
        yield part, rows, scores


def path_maxima(values):
    """(base, channel) largest value over both signs and the scored ticks."""
    return values[:, :, START:].max(axis=(1, 2))


def fit_anchor(reference):
    """({(view, reading): Fit}, {view: scales}, sealed fields) from NORM and four DEV bases."""
    fits, scales, sealed, locked = {}, {}, {}, reference.locked
    for view in VIEWS:
        for part in LOCATIONS:
            fits[view, part] = pc.fit_arm(f"{part}_{view}{b01.WIDTH}", reference.norm[view])
        maxima = path_maxima(channel_scores(fits, view, reference.dev[view])).T.tolist()
        found = {channel: b11.mean_scale(f"{view} {channel}", values)
                 for channel, values in zip(CHANNELS, maxima)}
        digests = {part: b02.transform_sha256(fits[view, part], b02.DIAGONAL)
                   for part in LOCATIONS}
        if locked is not None:
            published = locked.body["transforms"][view]["transform_sha256"]
            l12._match(f"{view} B11 transform", digests[RAW], published)
            own = {member: found[channel] for channel, member in MEMBER.items()}
            l12._match(f"{view} B11 scales", own, locked.scales[view])
        scales[view] = np.array(list(found.values()))
        sealed[view] = {"transform_sha256": digests, "scales": found,
                        "base_maxima": dict(zip(CHANNELS, maxima))}
    return fits, scales, sealed


def score_fit(source, fits, scope, seconds):
    """({view: EpochTailMap}, {view: (base, channel) maxima}, cohort fields) of SCORE_FIT."""
    key, digest = open_key(scope, SCORE_FIT, FIT), hashlib.sha256()
    paths = {view: np.empty((key.n_base, TICKS, len(CHANNELS))) for view in VIEWS}
    for stratum, bases in regime_bases(key).items():
        cell = Cell(SCORE_FIT, NONE, stratum)
        for part, rows, scores in scored_chunks(source, fits, key, cell, bases, seconds):
            digest.update(rows.tobytes())
            for view, found in scores.items():
                paths[view][np.array(part) - key.first] = found.max(axis=1)
    maps = {view: tails.fit_tail_map(found, CLOCK, CHANNELS) for view, found in paths.items()}
    maxima = {view: tails.epoch_maxima(found, CLOCK) for view, found in paths.items()}
    return maps, maxima, {**key._asdict(), "input_sha256": digest.hexdigest()}


def restore_map(maxima):
    """EpochTailMap of stored (base, channel) maxima, as the kernel fits it."""
    fitted = np.sort(maxima, axis=0)
    fitted.setflags(write=False)
    return tails.EpochTailMap(CLOCK, CHANNELS, fitted)


def tail_paths(tail_map, scores):
    """(base, sign, tick, channel) tail units of the running maxima of each signed path."""
    paths = scores.reshape(-1, *scores.shape[2:])
    return tails.tail_units(paths, tail_map).reshape(scores.shape)


def statistic(rule, frozen, view, scores):
    """Channel values that one rule compares with its cutoffs; it sees scores and frozen maps."""
    if rule == SCALED:
        return scores / frozen.scales[view]
    return tail_paths(frozen.maps[view], scores) if rule == TAIL else scores


def rank_arm(arm, maxima, bases):
    """{channel: composite Threshold} of one arm from {regime: (base, channel) maxima}.

    The union ranks each channel alone at alpha / 2, every other rule its channels together.
    """
    own = {stratum: values[:, columns(arm)] for stratum, values in maxima.items()}
    rank = partial(monitor.calibrate, bases=bases, role=CAL, alpha=LEVELS[arm.rule])
    if arm.rule == UNION:
        return {channel: rank({stratum: values[:, index] for stratum, values in own.items()})
                for index, channel in enumerate(arm.channels)}
    joint = rank({stratum: values.max(axis=1) for stratum, values in own.items()})
    return dict.fromkeys(arm.channels, joint)


def member_hits(values, cutoffs):
    """(base, sign, channel) first one-based tick strictly above each cutoff, else NO_ALARM."""
    crossed = values[:, :, START:] > np.asarray(cutoffs)
    return np.where(crossed.any(axis=2), crossed.argmax(axis=2) + START + 1, monitor.NO_ALARM)


def lead(members):
    """((base, sign) first hit of a bank, mask of the members that cross at that tick)."""
    timed = np.where(members > 0, members, TICKS + 1)
    first = timed.min(axis=2)
    alarm = first <= TICKS
    return (np.where(alarm, first, monitor.NO_ALARM),
            (timed == first[..., None]) & alarm[..., None])


def outcome_fields(arm, role, members):
    """B03 counts, risk or loss of one cell, then first members, ties and member timing.

    members are complete, finite hits. The counts of channels and ties are over signed paths.
    """
    hits, leads = lead(members)
    fields, tie = b03.arm_fields(role, hits), leads.sum(axis=2) > 1
    groups = {"first": hits > 0}
    if role == ALT:
        groups["useful_first"] = (hits > ONSET) & (hits <= monitor.USEFUL_LAST)
    for group, chosen in groups.items():
        fields[f"n_{group}_tie"] = int((tie & chosen).sum())
    for column, kind in enumerate(KIND[channel] for channel in arm.channels):
        for group, chosen in groups.items():
            alone = leads[..., column] & ~tie & chosen
            fields[f"n_{group}_{kind}"] = int(alone.sum())
        own = members[..., column]
        crossed = own > 0
        fields[f"n_cross_{kind}"] = int(crossed.sum())
        fields[f"mean_cross_tick_{kind}"] = float(own[crossed].mean()) if crossed.any() else None
    return {"n_signed_paths": hits.size, **fields}


def cut_fields(arm, frozen, view, cuts):
    """Cutoffs of one arm in their own units and, as a reading aid, in raw scores."""
    fields, tail_map = {}, frozen.maps[view]
    for column, channel in zip(columns(arm), arm.channels):
        cut, kind = cuts[channel], KIND[channel]
        raw = cut.boundary
        if arm.rule == SCALED:
            raw = cut.boundary * frozen.scales[view][column]
        elif arm.rule == TAIL:
            raw = tail_map.raw_cutoffs(cut.boundary)[column]
        fields.update({f"boundary_{kind}": cut.boundary, f"raw_boundary_{kind}": raw,
                       f"binding_{kind}": "+".join(cut.binding)})
    return {**fields, "rank_level": cut.rank_level, "n_cal_base": cut.n_base,
            "saturated_cutoff": arm.rule == TAIL and cut.boundary >= tail_map.levels[0]}


def worst_rows(table):
    """WORST row of every type-blind arm, view and regime: its larger mean loss of two targets."""
    grid, found = {}, []
    for row in table:
        if row["record"] == TARGET and row["matched_target"] == NONE:
            place = row["view"], row["arm"], row["condition"]
            grid.setdefault(place, {})[row["target"]] = row
    for (view, name, stratum), rows in grid.items():
        losses = {target: rows[target]["mean_loss"] for target in TARGETS}
        shared = {
            "record": WORST, "view": view, "condition": stratum, **arm_fields(name),
            "n_base": rows[MEAN]["n_base"], **{field: rows[MEAN][field] for field in b03.RISK}}
        if not np.isfinite(list(losses.values())).all():
            found.append({**shared, "status": risk.WITHHELD})
            continue
        worst = max(losses.values())
        found.append({
            **shared, "status": COMPLETE, "worst_target_loss": worst,
            "worst_target": "+".join(target for target, loss in losses.items() if loss == worst),
            "other_target_loss": min(losses.values())})
    return found


def unit_checks(frozen, view, scores, units):
    """Checks of one scored block against the kernel rules and B11; a failed one raises."""
    tail_map, scored, bank = frozen.maps[view], units[:, :, START:], ARMS[f"{RAW}_{SCALED}"]
    members, scales = {}, {}
    for channel, member in MEMBER.items():
        column = CHANNELS.index(channel)
        status = np.full(scores.shape[:2], monitor.OK)
        members[member] = b11.Scored(scores[..., column], status)
        scales[member] = float(frozen.scales[view][column])
    joint = statistic(SCALED, frozen, view, scores)[..., columns(bank)].max(axis=-1)
    checks = {
        "silent_before_first_score":
            not ((scores[:, :, :START] > 0.0).any() or units[:, :, :START].any()),
        "units_never_fall": (np.diff(scored, axis=2) >= 0.0).all(),
        "units_within_saturation": scored.min() >= 0.0 and scored.max() <= tail_map.levels[0],
        "units_are_causal": np.array_equal(
            tail_paths(tail_map, scores[:, :, :ONSET]), units[:, :, :ONSET]),
        "signs_are_one_base": np.array_equal(
            tails.tail_units(scores.max(axis=1), tail_map), units.max(axis=1)),
        "raw_anchor_is_b11_joint": np.array_equal(
            b11.joint(members, scales).path[..., START:], joint[..., START:])}
    wrong = [name for name, passed in checks.items() if not passed]
    l12._match(f"{view} failed unit checks", wrong, [])
    return {name: bool(passed) for name, passed in checks.items()}


def dev_rows(source, frozen, scope, seconds):
    """(CHECK rows, cohort fields, number of base cells) of every DEV cell, without a cutoff."""
    table, cohorts, n_cells = [], {}, 0
    for role, targets in ((DEV_NULL, (NONE,)), (DEV_CHANGE, TARGETS)):
        key, first = open_key(scope, role, DEV), None
        for cell in (Cell(role, *place) for place in product(targets, b01.STRATA)):
            parts = list(scored_chunks(
                source, frozen.fits, key, cell, key_bases(key), seconds))
            found = {"rows": np.concatenate([rows for _, rows, _ in parts]), **{
                view: np.concatenate([scores[view] for _, _, scores in parts]) for view in VIEWS}}
            first = found if first is None else first
            moved = [name for name, part in found.items()
                     if not np.array_equal(part[:, :, :ONSET], first[name][:, :, :ONSET])]
            l12._match(f"{' '.join(cell)} early differences", moved, [])
            n_cells += key.n_base
            cohorts[" ".join(cell)] = {
                **key._asdict(), "input_sha256": array_sha256(found["rows"])}
            for view in VIEWS:
                started = time.perf_counter()
                units = tail_paths(frozen.maps[view], found[view])
                seconds["MAP"] += time.perf_counter() - started
                table.append({
                    "record": CHECK, "role": role, "target": cell.target,
                    "condition": cell.stratum, "view": view, "n_base": key.n_base,
                    "n_signed_paths": len(b01.SIGNS) * key.n_base, "equal_early_ticks": ONSET,
                    "scores_sha256": array_sha256(found[view]),
                    **unit_checks(frozen, view, found[view], units), "status": l24.PASS})
    return table, cohorts, n_cells


def cost_rows(seconds, n_cells):
    """TIMING rows of the DEV pass and the PROJECTION row of every closed role."""
    table = [{"record": TIMING, "part": part, "seconds": spent, "base_cells": n_cells,
              "seconds_per_base_cell": spent / n_cells} for part, spent in seconds.items()]
    each = sum(seconds.values()) / n_cells
    return table + [{
        "record": PROJECTION, "role": role, "status": "CLOSED_NOT_DRAWN", "n_base": key.n_base,
        "base_cells": closed_cells(role), "projected_seconds": closed_cells(role) * each}
        for role, key in CLOSED.items()]


def witness_rows(source, frozen):
    """RISK, TARGET and WORST rows at toy cutoffs, to exercise the records of a later delivery."""
    maxima, risks, table, seconds = {}, {}, [], Counter()
    key = open_key(TOY, TOY_CAL, WITNESS)
    for stratum in b01.STRATA:
        cell = Cell(TOY_CAL, NONE, stratum)
        for _, _, scores in scored_chunks(
                source, frozen.fits, key, cell, key_bases(key), seconds):
            for view, rule in product(VIEWS, LEVELS):
                found = path_maxima(statistic(rule, frozen, view, scores[view]))
                maxima.setdefault((view, rule, stratum), []).append(found)
    cuts = {(view, name): rank_arm(
        arm, {stratum: np.concatenate(maxima[view, arm.rule, stratum]) for stratum in b01.STRATA},
        np.arange(key.n_base)) for view, (name, arm) in product(VIEWS, ARMS.items())}
    cells = [Cell(TOY_HOLD, NONE, stratum) for stratum in b01.STRATA]
    cells += [Cell(TOY_ALT, *place) for place in product(TARGETS, b01.STRATA)]
    for cell in cells:
        key, hits = open_key(TOY, cell.role, WITNESS), {}
        for _, _, scores in scored_chunks(
                source, frozen.fits, key, cell, key_bases(key), seconds):
            for view, (name, arm) in product(VIEWS, ARMS.items()):
                if NONE in (cell.target, arm.target) or cell.target == arm.target:
                    values = statistic(arm.rule, frozen, view, scores[view])[..., columns(arm)]
                    levels = [cuts[view, name][channel].boundary for channel in arm.channels]
                    hits.setdefault((view, name), []).append(member_hits(values, levels))
        for (view, name), parts in hits.items():
            null, place = cell.target == NONE, (view, name, cell.stratum)
            found = outcome_fields(ARMS[name], HOLD if null else ALT, np.concatenate(parts))
            if null:
                risks[place] = {field: found[field] for field in b03.RISK}
            table.append({
                "record": RISK if null else TARGET, "role": cell.role, "target": cell.target,
                "condition": cell.stratum, "view": view, "n_base": key.n_base, **arm_fields(name),
                **cut_fields(ARMS[name], frozen, view, cuts[view, name]), **found, **risks[place]})
    return table + worst_rows(table)


def map_rows(maps, maxima):
    """TAIL_MAP row of every view and channel, with both regimes of its entries apart."""
    table = []
    for view, (index, channel) in product(VIEWS, enumerate(CHANNELS)):
        values, levels = maxima[view][:, index], maps[view].levels
        regime = np.arange(len(values)) % len(b01.STRATA)
        top = regime[np.argsort(values, kind="stable")[-max(1, len(values) // 20):]]
        row = {
            "record": TAIL_MAP, "view": view, "channel": channel, "n_fit_base": len(values),
            "n_distinct": len(np.unique(values)), "saturation_unit": levels[0],
            "map_sha256": maps[view].sha256(), "x2_share_of_top_5_percent": top.mean()}
        for column, stratum in enumerate(b01.STRATA):
            own, label = values[regime == column], stratum.lower()
            row.update({f"{label}_n_base": len(own), f"{label}_median": np.median(own),
                        f"{label}_q95": np.quantile(own, 0.95), f"{label}_max": own.max()})
        table.append(row)
    return table


def write_stage(args, stage, scope, started, seconds, rows, **fields):
    """Write the table and then the JSON file of one stage; returns the digest of the latter."""
    digest = risk._json_sha256(design())
    shared = {
        "schema": SCHEMA, "design": DESIGN, "scope": scope, "design_sha256": digest,
        "code_commit": args.code_commit, "world_id": b01.UNIT.world_id,
        "init_id": b01.UNIT.init_id, "kl_alt_null": b01.KL, **l12.HORIZON,
        "use": "DEV_AUDIT_NOT_EVIDENCE"}
    table = pd.DataFrame([{**shared, **row} for row in rows])
    published = e0.publish(table, args.output_dir / f"{stage}.csv")
    body = b03._plain({
        "schema": SCHEMA, "stage": stage, "scope": scope, "design_sha256": digest,
        "code_commit": args.code_commit, "versions": out.versions(),
        "closed_roles": list(CLOSED), "rows": len(table), "csv_sha256": published, **fields})
    profile = {"seconds": time.perf_counter() - started, "seconds_by_part": dict(seconds),
               "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        profile["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    output = args.output_dir / f"{stage}.json"
    b03.write_seal({**body, "content_sha256": risk._json_sha256(body), "profile": profile}, output)
    found = e0._sha256(output.read_bytes())
    print(f"{output.name} sha256={found} rows={len(table)} profile={json.dumps(profile)}")
    return found


def run_fit(args, source, reference, scope, started):
    """Fit the odd maps, repeat the scales and seal one tail map per view and channel."""
    seconds = Counter()
    fits, _, anchor = fit_anchor(reference)
    maps, maxima, cohort = score_fit(source, fits, scope, seconds)
    stored = l06.save_private(args.private_dir / MAPS_FILE, maxima)
    table = [{
        "record": SCALE, "view": view, "channel": channel, "scale": scale,
        "scale_origin": TOY if scope == TOY else (
            HISTORICAL if channel in MEMBER else PROSPECTIVE),
        "n_scale_base": len(anchor[view]["base_maxima"][channel])}
        for view in VIEWS for channel, scale in anchor[view]["scales"].items()]
    return write_stage(
        args, FIT, scope, started, seconds, [*table, *map_rows(maps, maxima)],
        study=source.identity, anchor=anchor, score_fit=cohort, maps_file_sha256=stored,
        map_sha256={view: found.sha256() for view, found in maps.items()})


def run_dev(args, source, reference, scope, started):
    """Repeat the approved scales and maps, then publish the checks and costs of DEV."""
    record = json.loads(out.read_exact(args.output_dir / f"{FIT}.json", args.fit_sha256))
    expected = {
        "stage": FIT, "scope": scope, "design_sha256": risk._json_sha256(design()),
        "code_commit": args.code_commit, "versions": out.versions(), "study": source.identity}
    for name, value in expected.items():
        l12._match(f"FIT {name}", record[name], value)
    fits, scales, anchor = fit_anchor(reference)
    out._agree("repeated FIT anchor", b03._plain(anchor), record["anchor"])
    stored = l06.load_private(args.private_dir / MAPS_FILE, record["maps_file_sha256"])
    maps = {view: restore_map(stored[view]) for view in VIEWS}
    found = {view: tail_map.sha256() for view, tail_map in maps.items()}
    l12._match("restored map sha256", found, record["map_sha256"])
    frozen, seconds = Frozen(fits, scales, maps), Counter()
    table, cohorts, n_cells = dev_rows(source, frozen, scope, seconds)
    table += cost_rows(seconds, n_cells)
    if scope == TOY:
        table += witness_rows(source, frozen)
    write_stage(args, DEV, scope, started, seconds, table, study=source.identity,
                fit_sha256=args.fit_sha256, cohorts=cohorts,
                cutoffs="TOY_ONLY_AND_DISCARDED" if scope == TOY else "NONE_COMPUTED")


def _parser():
    """Command line of the four stages."""
    parser = argparse.ArgumentParser(description="F28-L10 channel units, design and FIT/DEV")
    stages = parser.add_subparsers(dest="stage", required=True)
    options = stages.add_parser("design")
    options.add_argument("--ready", type=Path, required=True, help="pinned F28-I04 READY.json")
    options.add_argument("--output", type=Path, required=True, help="new JSON design")
    for stage in ("smoke", "fit", "dev"):
        options = stages.add_parser(stage)
        paths = {"--output-dir": "existing directory of the published files",
                 "--private-dir": "existing local directory of mode 0700, apart from the other"}
        if stage == "smoke":
            options.set_defaults(device="cpu", code_commit=None)
        else:
            paths.update({
                "--source-csv": "original L05 table", "--checkpoint-dir": "private L13 directory",
                "--cache-root": "B03 cache root, read for norm and dev-null alone",
                "--scales": "published B11 SCALES.json"})
            options.add_argument("--device", required=True, help="cuda:0")
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
        if stage == "fit":
            options.add_argument("--design-sha256", type=pc._digest, required=True,
                                 help="design_sha256 of the approved design")
        if stage == "dev":
            options.add_argument("--fit-sha256", type=pc._digest, required=True,
                                 help="approved file SHA-256 of FIT.json")
        for flag, text in paths.items():
            options.add_argument(flag, type=Path, required=True, help=text)
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    args, started = _parser().parse_args(argv), time.perf_counter()
    fixed = design()
    digest = risk._json_sha256(fixed)
    if args.stage == "design":
        check_ready(args.ready)
        e0._check_new(args.output)
        b03.write_seal({**fixed, "design_sha256": digest}, args.output)
        print(f"{args.output.name} design_sha256={digest}")
        return 0
    out.check_private(SimpleNamespace(
        published=args.output_dir, output_dir=args.output_dir, private_dir=args.private_dir))
    paths = [args.output_dir / f"{DEV}.{end}" for end in ("csv", "json")]
    if args.stage != "dev":
        paths += [args.output_dir / f"{FIT}.{end}" for end in ("csv", "json")]
        paths.append(args.private_dir / MAPS_FILE)
    for path in paths:
        e0._check_new(path)
    if args.stage == "fit":
        l12._match("approved design_sha256", digest, args.design_sha256)
    scope = TOY if args.stage == "smoke" else PRODUCTION
    source, reference = toy_study() if scope == TOY else load_study(args)
    if args.stage != "dev":
        args.fit_sha256 = run_fit(args, source, reference, scope, started)
    if args.stage != "fit":
        run_dev(args, source, reference, scope, started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

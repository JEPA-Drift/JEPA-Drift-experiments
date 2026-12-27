"""F28-L05-K: a fixed residual sketch as blind rescue of a private mean, design and DEV.

CLI: python -m experiments.dec28_l4_f28_l05 STAGE [...]
    contract  --output JSON: every fixed choice; no row is drawn and no encoder is loaded
    toy       --output CSV --hits CSV --receipt JSON: the DEV pass on toy codes, on the CPU
    dev       the options of toy, --source-csv CSV --checkpoint-dir DIR --lineage-root DIR
              --device cuda:0 --code-commit SHA: the DEV pass on the frozen W101 views
Exit status is 0 for a complete stage. Any mismatch raises. Nothing is trained, selected or
overwritten. The receipt is written last, so a run without it is incomplete.

Channels: JEPA8 and RECONSTRUCTION8 are the L24 views. The others map the raw row linearly, with
the moments and the full PCA basis of the same PRETRAIN rows. PCA16 has the first 16 directions.
SKETCH8 is one random orthonormal sketch of what the first 8 directions leave, shared by both
hybrids. RANDOM16 is random over all 64 columns. Each random map has its own fixed seed key.

Arms: all codes are odd, (g(x) - g(-x)) / 2 from real encodings of x and -x, about a center of
exactly zero. That zero is the convention of the symmetric synthetic null and no estimate. The
scales come from NORM. A hybrid scores the plain maximum of its two Page scores.

Calibration: one maximum per base over windows, ticks, channels and both signs, then the strict
rank cutoff of each condition, then the larger one. A NESTED reading borrows the cutoff of the
other arm of its pair. It is a diagnostic and no calibrated detector.

Truth: hidden_axis draws the private column of each base. draw_base inserts it, and of all scores
only privileged_scores reads it. That benchmark gives the accepted kernel the one known column,
padded with zeros to the smallest width that the kernel takes.

Law: both means enter the linear source at ticks 126 to 189, before the nuisance. PRIVATE_SCALE_X2
then doubles every private column from tick 126 on, so the private mean doubles with its noise.
Every target thus has the same KL to the null of its own condition.

Roles: KEYS holds the generator coordinates by role and target. All lie in REGION and none
overlap, so the two targets have different bases. The conditions, signs and arms of one
coordinate share theirs. CAL, HOLD and ALT are declared but closed unless a caller passes opened.

Reading: one world, conditional on the fits and cutoffs. An odd arm scores both signs of a base
alike, so its two signed hits are one piece of evidence. No empirical cutoff is anytime valid.
The toy and DEV tables check this code and are no evidence about an arm.
"""
import argparse
import math
import resource
import time
from dataclasses import asdict
from functools import partial
from itertools import product
from pathlib import Path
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
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_parity as parity
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_f28_l03_outcomes as f28r
from experiments import masked_night_data as d0
from experiments import masked_night_linear as linear
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, NORM, OBS_DIM, ONSET, PRETRAIN, SHARED_DIM, TICKS)
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256
from experiments.masked_night_train import COMPLETE

SCHEMA, DESIGN = "F28_L05_V1", "BLIND_PRIVATE_MEAN_RESCUE_BY_RESIDUAL_SKETCH"
TOY, UNAVAILABLE = "TOY_WITNESS_NOT_EVIDENCE", parity.UNAVAILABLE
NONE, SHARED_MEAN, PRIVATE_MEAN = risk.NO_TARGET, "SHARED_MEAN", "PRIVATE_MEAN"
TARGETS, CASE = (SHARED_MEAN, PRIVATE_MEAN), b15.Case("EPISODE_126_64", 126, 64)
OPEN, PAGE = f28.OPEN, kernels.DIAGONAL
C17_COMMIT = "c8ac3fb734cecec2603f68b51902500e5a86768f"
# First and last replicate of this study, and its generator coordinates by (role, target).
REGION = 7100000, 7199999
KEYS = {
    (NORM, NONE): b01.Key(NORM, 7100000, 32),
    (f28.DEV_RANK, NONE): b01.Key(DIAG, 7101000, 40),
    (f28.DEV_RISK, NONE): b01.Key(DIAG, 7101100, 8),
    (f28.DEV_EPISODE, SHARED_MEAN): b01.Key(ALT, 7101200, 4),
    (f28.DEV_EPISODE, PRIVATE_MEAN): b01.Key(ALT, 7101300, 4),
    (CAL, NONE): b01.Key(CAL, 7110000, 512),
    (HOLD, NONE): b01.Key(HOLD, 7120000, 1024),
    (ALT, SHARED_MEAN): b01.Key(ALT, 7130000, 128),
    (ALT, PRIVATE_MEAN): b01.Key(ALT, 7140000, 128)}
JEPA8, RECONSTRUCTION8, SKETCH8 = "JEPA8", "RECONSTRUCTION8", "SKETCH8"
PCA16, RANDOM16, PRIVATE16 = "PCA16", "RANDOM16", "PRIVATE16"
WIDTHS = {JEPA8: 8, RECONSTRUCTION8: 8, SKETCH8: 8, PCA16: 16, RANDOM16: 16, PRIVATE16: 16}
# Local seed keys, apart from the small domain numbers of the masked-night streams.
SEED_KEYS, AXIS_KEY = {SKETCH8: 28051, RANDOM16: 28052}, 28053
REMOVED, ORTHOGONAL_ATOL, TOY_PRETRAIN = 8, 1e-10, 2048
ARMS = {
    "ODD_JEPA8_PLUS_SKETCH8": (JEPA8, SKETCH8),
    "ODD_RECONSTRUCTION8_PLUS_SKETCH8": (RECONSTRUCTION8, SKETCH8),
    "ODD_PCA16": (PCA16,), "ODD_RANDOM16": (RANDOM16,),
    "ODD_JEPA8": (JEPA8,), "ODD_RECONSTRUCTION8": (RECONSTRUCTION8,)}
# The single-code arm inside each hybrid.
CODE_OF = {"ODD_JEPA8_PLUS_SKETCH8": "ODD_JEPA8",
           "ODD_RECONSTRUCTION8_PLUS_SKETCH8": "ODD_RECONSTRUCTION8"}
KNOWN_AXIS = "PRIVILEGED_KNOWN_AXIS"
SCORED = (*ARMS, KNOWN_AXIS)
BLIND = tuple(name for name in WIDTHS if name != PRIVATE16)
ACCESS = {False: "NO_SUPPORT_INPUT", True: "PRIVILEGED_GENERATOR_SUPPORT"}
OWN, NESTED = "OWN_CUTOFF", "NESTED_DIAGNOSTIC"
RISK, RISK_CONTRAST = "RISK", "RISK_CONTRAST"
NO_READOUT = "L24_EXPOSES_WIDTH_8_ONLY_AND_NO_WIDTH_16_READOUT_DIGEST_IS_PINNED_HERE"
MISSING = dict.fromkeys(("ODD_JEPA16", "ODD_RECONSTRUCTION16"), NO_READOUT)
# What must agree between the two conditions of one coordinate.
PAIRED = ("innovation_sha256", "prefix_sha256", "score_prefix_sha256", "axes_sha256")
# Later stages, which need the approved file SHA-256 of every record that they name.
GATES = {
    CAL: {"needs": ["CONTRACT.json", "DEV.json"], "publishes": ["CAL.json"],
          "stops_on": "SOURCE_OR_MAP_MISMATCH_INVALID_PATH_OR_NONPOSITIVE_CUTOFF"},
    HOLD: {"needs": ["CONTRACT.json", "DEV.json", "CAL.json"],
           "publishes": ["HOLD.csv", "HOLD.json"], "stops_on": "ANY_SEAL_MISMATCH"},
    ALT: {"needs": ["CONTRACT.json", "DEV.json", "CAL.json", "HOLD.json"],
          "publishes": ["ALT.csv", "ALT.json"], "stops_on": "ANY_SEAL_OR_HOLD_MISMATCH"}}


class Cell(NamedTuple):
    """One coordinate of KEYS under one condition."""
    role: str
    target: str
    stratum: str

    @property
    def key(self):
        """Generator role, first replicate and number of bases of a declared coordinate."""
        if (self.role, self.target) not in KEYS:
            raise ValueError(f"undeclared coordinate {self[:2]}")
        return KEYS[self.role, self.target]


class Reading(NamedTuple):
    """Scores of one arm read at the cutoff that was calibrated for cutoff_arm."""
    arm: str
    cutoff_arm: str


class Contrast(NamedTuple):
    """Left minus right reading on the same bases, with the question that it answers."""
    question: str
    left: Reading
    right: Reading


class Study(NamedTuple):
    """Frozen maps {channel: rows (n, 64) -> codes}, the W101 source and their identity."""
    views: dict
    source: b15.Source
    identity: dict


def _contrasts():
    """RESCUE is HIGHER_CUTOFF plus ADDED_CHANNEL; both controls have the width of a hybrid."""
    found, own = [], {arm: Reading(arm, arm) for arm in ARMS}
    for joint, code in CODE_OF.items():
        found += [
            Contrast("RESCUE", own[joint], own[code]),
            Contrast("HIGHER_CUTOFF", Reading(code, joint), own[code]),
            Contrast("ADDED_CHANNEL", own[joint], Reading(code, joint)),
            Contrast("UNCORRECTED_SEARCH", Reading(joint, code), own[code]),
            Contrast("PCA_CONTROL", own[joint], own["ODD_PCA16"]),
            Contrast("RANDOM_CONTROL", own[joint], own["ODD_RANDOM16"])]
    return (*found, Contrast("ENCODER", *(own[joint] for joint in CODE_OF)))


CONTRASTS = _contrasts()
READINGS = (*(Reading(arm, arm) for arm in SCORED), *(
    Reading(*pair) for joint, code in CODE_OF.items() for pair in ((code, joint), (joint, code))))


def check_keys(keys):
    """Raise unless every coordinate lies in REGION and no replicate belongs to two of them."""
    spans = sorted((key.first, key.first + key.n_base - 1) for key in keys.values())
    inside = all(REGION[0] <= first <= last <= REGION[1] for first, last in spans)
    if not inside or any(left[1] >= right[0] for left, right in zip(spans, spans[1:])):
        raise ValueError(f"coordinates must be disjoint and lie in {REGION}, got {spans}")


def check_cell(cell, opened):
    """Raise unless this cell is declared, inside the region and open to the caller."""
    strata = (CLEAN,) if cell.role == NORM else b01.STRATA
    if cell.stratum not in strata:
        raise ValueError(f"undeclared condition {cell.stratum!r} of {cell.role}")
    f28.check_role(cell.role, opened, "drawing")
    check_keys(KEYS)


def hidden_axis(source, base):
    """Generator only: the private column, 0 to 15, whose mean can move at this base."""
    world = source.world
    return int(d0._rng(world.seed, AXIS_KEY, world.world_id, 0, base).integers(d0.PRIVATE_DIM))


def private_shift(axis):
    """Generator only: (64,) source mean of one private column with the KL of the shared one."""
    shift = np.zeros(OBS_DIM)
    shift[SHARED_DIM + axis] = math.sqrt(2.0 * b01.KL) * d0.PRIVATE_SD
    return shift


def source_kl(source, shift, stratum):
    """Generator only: KL per changed tick of a source mean to the null of its own condition."""
    gain = r0.apply_stratum(np.ones((1, TICKS, OBS_DIM)), stratum, False)[0, -1]
    covariance = d0.source_covariance(source.world) * np.outer(gain, gain)
    return d0.gaussian_kl(gain * shift, covariance, np.zeros(OBS_DIM), covariance)


def check_kl(source):
    """Raise unless the shared mean and all 16 private ones have the declared KL everywhere."""
    shifts = [source.shift, *(private_shift(axis) for axis in range(d0.PRIVATE_DIM))]
    found = [source_kl(source, *pair) for pair in product(shifts, b01.STRATA)]
    if not np.allclose(found, b01.KL, rtol=1e-9, atol=0.0):
        raise ValueError(f"source KL must be {b01.KL} in every condition, got {found}")


def draw_base(source, cell, base):
    """(unchanged path (375, 64), observed rows (2, 375, 64)) of one base, for x and then -x."""
    key, world = cell.key, source.world
    if not key.first <= base < key.first + key.n_base:
        raise ValueError(f"replicate {base} is outside {cell}")
    if cell.target == SHARED_MEAN:
        return b15.draw_base(source, (CASE, cell.stratum), base)
    if cell.target == NONE:
        null = path = d0.sample_rows(world, key.role, TICKS, replicate=base)
    else:
        null = d0.sample_pair(world, source.target, replicate=base)[0]
        path = null.copy()
        path[CASE.changed] += private_shift(hidden_axis(source, base))
    rows = r0.apply_stratum(path[None], cell.stratum, world.nonlinear)[0]
    return null, np.stack([sign * rows for sign in b01.SIGNS])


def _gaussian(channel):
    """Gaussian (64, width) draw of one random map from its own local seed key."""
    rng = d0._rng(e0.SEED, SEED_KEYS[channel], b01.UNIT.world_id)
    return rng.standard_normal((OBS_DIM, WIDTHS[channel]))


def _orthonormal(matrix):
    """Orthonormal basis of the columns, with the QR signs fixed as for the W101 loadings."""
    basis, upper = np.linalg.qr(matrix)
    return np.ascontiguousarray(basis * np.where(np.diag(upper) < 0, -1.0, 1.0))


def fit_maps(rows, role):
    """{channel: LinearEncoder} of the raw channels, and of PCA8, from PRETRAIN rows alone."""
    mean, gain, root = linear._prepare(rows, role)
    basis, rank = linear._principal(root, OBS_DIM, 1.0)
    l12._match("rank of the observed PRETRAIN basis", rank, OBS_DIM)
    tail = basis[:, REMOVED:]
    weights = {
        risk.PCA: basis[:, :REMOVED].copy(), PCA16: basis[:, :WIDTHS[PCA16]].copy(),
        SKETCH8: _orthonormal(tail @ (tail.T @ _gaussian(SKETCH8))),
        RANDOM16: _orthonormal(_gaussian(RANDOM16)),
        PRIVATE16: np.eye(OBS_DIM)[:, SHARED_DIM:].copy()}
    gaps = [np.abs(part.T @ part - np.eye(part.shape[1])).max() for part in weights.values()]
    gaps.append(np.abs(weights[risk.PCA].T @ weights[SKETCH8]).max())
    if not max(gaps) <= ORTHOGONAL_ATOL:
        raise ValueError(f"raw maps are not orthonormal or touch PCA8, gaps {gaps}")
    return {name: linear.LinearEncoder(name, part.shape[1], mean, gain, part)
            for name, part in weights.items()}


def map_sha256(encoder):
    """Digest of one linear map, by the rule of the frozen PCA8 state."""
    parts = encoder.mean, encoder.gain, encoder.weights
    return e0._sha256("".join(map(array_sha256, parts)).encode())


def make_study(neural, rows, source, identity, pca8=None):
    """Study of two neural views and of the raw channels fitted on these PRETRAIN rows.

    pca8 is the digest of the frozen PCA8 state, which the first 8 directions must reproduce.
    private_energy is the smallest and the largest squared weight of any private column.
    """
    maps = fit_maps(rows, PRETRAIN)
    found = map_sha256(maps.pop(risk.PCA))
    if pca8 is not None:
        l12._match("PCA8 state_sha256", found, pca8)
    views = {**neural, **{name: part.transform for name, part in maps.items()}}
    l12._match("channels", sorted(views), sorted(WIDTHS))
    described = {}
    for name, part in maps.items():
        energy = np.sum(part.weights[SHARED_DIM:] ** 2, axis=1)
        described[name] = {"state_sha256": map_sha256(part),
                           "private_energy": [float(energy.min()), float(energy.max())]}
    return Study(views, source, {
        **identity, "pretrain_sha256": array_sha256(rows), "n_pretrain": len(rows),
        "pca8_state_sha256": found, "maps": described})


def load_study(source_csv, checkpoint_dir, lineage_root, *, device):
    """Study of the frozen W101 views, on the PRETRAIN rows that fitted them."""
    frozen, source = f28.load_encoders(source_csv, checkpoint_dir, lineage_root, device=device)
    fields = frozen[risk.PCA].fields
    rows = d0.sample_rows(source.world, PRETRAIN, fields["n_pretrain"])
    l12._match("PRETRAIN sha256", array_sha256(rows), fields["pretrain_sha256"])
    neural = {JEPA8: frozen[JEPA], RECONSTRUCTION8: frozen[RECONSTRUCTION]}
    names = ("checkpoint_epoch", *l24.DIGESTS[l12.TOKEN])
    identity = {channel: {name: view.fields.get(name) for name in names}
                for channel, view in neural.items()}
    return make_study(neural, rows, source, identity, fields["state_sha256"])


def toy_study():
    """Study of two curved toy views that read shared columns only, for a run without a GPU."""
    def view(first, rows):
        """Codes with an odd and an even part of eight shared columns."""
        part = rows[:, first:first + b01.WIDTH]
        return np.tanh(part) + 0.2 * part ** 2

    source = b15.make_source()
    rows = d0.sample_rows(source.world, PRETRAIN, TOY_PRETRAIN)
    neural = {JEPA8: partial(view, 0), RECONSTRUCTION8: partial(view, b01.WIDTH)}
    return make_study(neural, rows, source, {"neural": TOY})


def encode(views, paths):
    """{channel: (base, sign, tick, width) codes} of observed pairs, in the batches of B01."""
    parts = {name: [] for name in views}
    for rows, kept in b01.encode_batches(path.reshape(-1, OBS_DIM) for path in paths):
        for name, view in views.items():
            parts[name].append(l24._check(f"{name} codes", view(rows), WIDTHS[name])[:kept])
    return {name: np.concatenate(found).reshape(*paths.shape[:3], WIDTHS[name])
            for name, found in parts.items()}


def row_digests(cell):
    """Running digests of the unchanged paths, the common prefix and all rows of one cell."""
    shape = cell.key.n_base, len(b01.SIGNS)
    return {"innovation_sha256": b01._stream_digest((shape[0], TICKS, OBS_DIM)),
            "prefix_sha256": b01._stream_digest((*shape, ONSET, OBS_DIM)),
            "input_sha256": b01._stream_digest((*shape, TICKS, OBS_DIM))}


def encode_cell(study, cell, digests, opened):
    """Yield (bases, {channel: codes}) of one open cell by B03 chunks, and digest its rows."""
    check_cell(cell, opened)
    first, stop = cell.key.first, cell.key.first + cell.key.n_base
    for start in range(first, stop, b03.CHUNK):
        bases = range(start, min(start + b03.CHUNK, stop))
        null, paths = map(np.stack, zip(*(draw_base(study.source, cell, base) for base in bases)))
        for digest, part in zip(digests.values(), (null, paths[:, :, :ONSET], paths)):
            digest.update(part.tobytes())
        yield bases, encode(study.views, paths)


def fit_channels(study):
    """({channel: b02.Fit} of the odd NORM codes about zero, NORM digests); it reads NORM only."""
    cell = Cell(NORM, NONE, CLEAN)
    digests = row_digests(cell)
    chunks = [codes for _, codes in encode_cell(study, cell, digests, OPEN)]
    fits = {}
    for name in study.views:
        codes = np.concatenate([chunk[name] for chunk in chunks])
        fit = fits[name] = parity.fit_parts(codes)[pc.ODD]
        if fit.status != COMPLETE or not fit.reference.active.all() or fit.reference.center.any():
            raise ValueError(f"{name} needs active odd NORM columns about a center of zero")
    return fits, {name: digest.hexdigest() for name, digest in digests.items()}


def page_scores(name, mapped):
    """(base, sign, tick) accepted Page scores of mapped odd pairs, NaN once a path has failed."""
    paths = np.ascontiguousarray(mapped.reshape(-1, *mapped.shape[2:]))
    scores = b03.score(PAGE, None, paths)
    scored, silent = scores[:, f28.START:], scores[:, :f28.START]
    failed, filled = np.isnan(scored), np.nan_to_num(scored)
    gap = np.abs(filled[::2] - filled[1::2]).max()
    checks = {
        "exact negatives": np.array_equal(paths[1::2], -paths[::2]),
        "clock": scores.shape[1] == TICKS and not (silent > 0.0).any(),
        "no infinite score": not np.isinf(scored).any(),
        "equal failures": np.array_equal(failed[1::2], failed[::2]),
        "equal signs": gap <= pc.REFLECTION_RTOL * filled.max()}
    wrong = [check for check, passed in checks.items() if not passed]
    if wrong:
        raise ValueError(f"{name} scores fail {wrong}")
    return scores.reshape(*mapped.shape[:2], TICKS)


def _mapped(fits, codes, name):
    """Odd codes of one channel in NORM scales."""
    return b02.diagonal(fits[name], parity.components(codes[name])[pc.ODD])


def operational_scores(fits, codes):
    """{arm: (base, sign, tick) scores} from blind codes alone, without base, case or axis."""
    found = {name: page_scores(name, _mapped(fits, codes, name)) for name in BLIND}
    return {arm: np.maximum.reduce([found[name] for name in channels])
            for arm, channels in ARMS.items()}


def privileged_scores(fits, codes, axes):
    """{KNOWN_AXIS: scores} of the one private column that the generator names for each base."""
    mapped = _mapped(fits, codes, PRIVATE16)
    known = np.take_along_axis(mapped, np.reshape(axes, (-1, 1, 1, 1)), axis=3)
    padding = np.zeros((*known.shape[:3], kernels.MIN_DIM[PAGE] - 1))
    return {KNOWN_AXIS: page_scores(KNOWN_AXIS, np.concatenate([known, padding], axis=3))}


def scan(study, fits, cell, read, opened):
    """({arm: read(arm, scores) of every base}, identity) of one cell, streamed by chunks."""
    digests, kept, axes = row_digests(cell), {arm: [] for arm in SCORED}, []
    shape = cell.key.n_base, len(b01.SIGNS), ONSET
    early = {arm: b01._stream_digest(shape) for arm in SCORED}
    for bases, codes in encode_cell(study, cell, digests, opened):
        scores = operational_scores(fits, {name: codes[name] for name in BLIND})
        named = [hidden_axis(study.source, base) for base in bases]
        scores.update(privileged_scores(fits, codes, named))
        axes += named
        for arm, part in scores.items():
            early[arm].update(part[..., :ONSET].tobytes())
            kept[arm].append(read(arm, part))
    return {arm: np.concatenate(parts) for arm, parts in kept.items()}, {
        **{name: digest.hexdigest() for name, digest in digests.items()},
        "score_prefix_sha256": {arm: digest.hexdigest() for arm, digest in early.items()},
        "axes_sha256": array_sha256(np.array(axes))}


def scan_pair(study, fits, place, read, opened):
    """({stratum: values}, {stratum: identity}) of one coordinate, if both share their prefix."""
    values, cells = {}, {}
    for stratum in b01.STRATA:
        values[stratum], cells[stratum] = scan(study, fits, Cell(*place, stratum), read, opened)
    for name, stratum in product(PAIRED, cells):
        l12._match(f"{place} {stratum} {name}", cells[stratum][name], cells[CLEAN][name])
    return values, cells


def _path_maxima(_, scores):
    return scores.max(axis=2)


def rank_arms(study, fits, role=f28.DEV_RANK, opened=OPEN):
    """({arm: composite base-any Threshold}, cells); an arm is ranked on its complete score."""
    f28.check_role(role, f28.RANKED, "ranking")
    place = role, NONE
    maxima, cells = scan_pair(study, fits, place, _path_maxima, opened)
    bases = KEYS[place].first + np.arange(KEYS[place].n_base)
    cuts = {arm: pc.calibrate({stratum: part[arm] for stratum, part in maxima.items()},
                              bases)[pc.BASE_ANY] for arm in SCORED}
    for joint, code in CODE_OF.items():
        if cuts[joint].boundary < cuts[code].boundary:
            raise ValueError(f"the cutoff of {joint} is below that of {code}")
    return cuts, cells


def audit(study, fits, cuts, place, opened=OPEN):
    """({(place, reading, stratum): (base, sign) first hits}, cells) of one coordinate."""
    readings = {arm: [one for one in READINGS if one.arm == arm] for arm in SCORED}

    def read(arm, scores):
        """(base, sign, reading) first strict crossings, 0 for a path that failed before one."""
        paths = scores.reshape(-1, TICKS)
        found = [monitor.first_alarms(paths, cuts[one.cutoff_arm]) for one in readings[arm]]
        return np.stack(found, axis=1).reshape(*scores.shape[:2], len(found))

    values, cells = scan_pair(study, fits, place, read, opened)
    return {(place, one, stratum): part[arm][:, :, column]
            for stratum, part in values.items() for arm, ones in readings.items()
            for column, one in enumerate(ones)}, cells


def build_table(shared, cuts, hits, risk_role=f28.DEV_RISK, episode_role=f28.DEV_EPISODE):
    """RISK, ARM, both contrast and UNAVAILABLE rows of every reading; no row is filtered."""
    null, rows = (risk_role, NONE), []

    def where(record, place, stratum):
        """Record, coordinate and condition of one row."""
        key = KEYS[place]
        return {**shared, "record": record, "role": place[0], "target": place[1],
                "condition": stratum, "generator_role": key.role, "first_replicate": key.first,
                "n_base": key.n_base}

    def side(one, stratum):
        """Arm, cutoff and separately attained risk of one reading."""
        cut, known = cuts[one.cutoff_arm], one.arm == KNOWN_AXIS
        channels = (PRIVATE16,) if known else ARMS[one.arm]
        code = CODE_OF.get(one.cutoff_arm, one.cutoff_arm)
        return {**one._asdict(), "reading": OWN if one.arm == one.cutoff_arm else NESTED,
                "access": ACCESS[known], "channels": "+".join(channels),
                "total_width": 1 if known else sum(WIDTHS[name] for name in channels),
                "boundary": cut.boundary, "stratum_boundary": cut.stratum_boundaries[stratum],
                "binding_strata": " ".join(cut.binding), "rank_level": cut.rank_level,
                "n_rank_base": cut.n_base, "cutoff_over_code": cut.boundary / cuts[code].boundary,
                **f28r.null_risk(pc.BASE_ANY, hits[null, one, stratum]), "risk_role": risk_role}

    def pair(contrast, stratum):
        """Question and both sides of one contrast."""
        reference = side(contrast.right, stratum)
        return {"question": contrast.question, **side(contrast.left, stratum),
                **{f"reference_{name}": value for name, value in reference.items()}}

    for one, stratum in product(READINGS, b01.STRATA):
        row = side(one, stratum)
        rows.append({**where(RISK, null, stratum), **row, "status": row["risk_status"]})
    for contrast, stratum in product(CONTRASTS, b01.STRATA):
        values = [b03.base_values(HOLD, hits[null, one, stratum])[b03.ALARM_ANY]
                  for one in contrast[1:]]
        rows.append({**where(RISK_CONTRAST, null, stratum), **pair(contrast, stratum),
                     "metric": b03.ALARM_ANY, **b03.contrast(b03.ALARM_ANY, *values)})
    places = [((episode_role, target), stratum)
              for target, stratum in product(TARGETS, b01.STRATA)]
    for one, (place, stratum) in product(READINGS, places):
        rows.append({**where(r0.ARM, place, stratum), **side(one, stratum),
                     **f28r.arm_fields(CASE, pc.BASE_ANY, hits[place, one, stratum])})
    for contrast, (place, stratum) in product(CONTRASTS, places):
        values = [f28r.base_values(CASE, pc.BASE_ANY, hits[place, one, stratum])
                  for one in contrast[1:]]
        rows.extend({**where(r0.CONTRAST, place, stratum), **pair(contrast, stratum),
                     "metric": metric, **b03.contrast(metric, *(part[metric] for part in values))}
                    for metric in f28.METRICS)
    rows.extend({**shared, "record": UNAVAILABLE, "arm": arm, "status": UNAVAILABLE,
                 "reason": reason} for arm, reason in MISSING.items())
    return pd.DataFrame(rows)


def hits_table(hits):
    """Private rows of both signed first hits of every base: -1 for none, 0 for a failed path."""
    parts = []
    for (place, one, stratum), found in hits.items():
        bases = KEYS[place].first + np.arange(len(found))
        parts.append(pd.DataFrame({
            "role": place[0], "target": place[1], "condition": stratum, **one._asdict(),
            "base_id": np.repeat(bases, len(b01.SIGNS)), "sign": np.tile(b01.SIGNS, len(bases)),
            "first_hit": found.reshape(-1)}))
    return pd.concat(parts, ignore_index=True)


def measure(seconds, device):
    """Resources of the scored DEV cells, and their time projected to the closed stages."""
    def base_cells(role):
        """Number of bases of one role, counted in both conditions and every target."""
        return sum(len(b01.STRATA) * key.n_base for place, key in KEYS.items() if place[0] == role)

    scored = sum(map(base_cells, OPEN[1:]))
    found = {
        "scan_seconds": seconds, "scored_base_cells": scored, "bases_per_chunk": b03.CHUNK,
        "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "projection": "LINEAR_IN_BASE_CELLS_WITHOUT_LOADING_AND_NORM",
        "projected_seconds": {role: seconds / scored * base_cells(role) for role in GATES}}
    if device.startswith("cuda"):
        found["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(device)
    return found


def witness(study, shared, device):
    """(table, private first hits, receipt) of one pass through every open coordinate."""
    fits, norm = fit_channels(study)
    started = time.perf_counter()
    cuts, ranked = rank_arms(study, fits)
    hits, cells = {}, {f28.DEV_RANK: ranked}
    for place in ((f28.DEV_RISK, NONE), *product((f28.DEV_EPISODE,), TARGETS)):
        found, cells[" ".join(place)] = audit(study, fits, cuts, place)
        hits.update(found)
    usage = measure(time.perf_counter() - started, device)
    transforms = {name: b02.transform_sha256(fit, b02.DIAGONAL)
                  for name, fit in fits.items()}
    receipt = b03._plain({
        **shared, "study": study.identity, "norm": norm, "cells": cells, "profile": usage,
        "transforms": transforms, "unavailable": MISSING,
        "cuts": {arm: asdict(cut) for arm, cut in cuts.items()}})
    return build_table(shared, cuts, hits), hits_table(hits), receipt


def contract():
    """Every fixed choice of the study, with the digests of the files behind it."""
    check_keys(KEYS)
    check_kl(b15.make_source())
    files = [Path(part.__file__) for part in (b15, linear, f28, f28r)] + [Path(__file__)]
    sources = {file.name: e0._sha256(file.read_bytes()) for file in files}
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "seed": e0.SEED, "world_id": b01.UNIT.world_id,
        "init_id": b01.UNIT.init_id, "region": REGION, "coordinates": [{
            "role": role, "target": target, "generator_role": key.role, "n_base": key.n_base,
            "replicates": [key.first, key.first + key.n_base - 1],
            "state": "OPEN" if role in OPEN else "CLOSED_IN_THIS_STAGE"}
            for (role, target), key in KEYS.items()],
        "strata": b01.STRATA, "signs": b01.SIGNS, "case": [*CASE, CASE.last],
        "nuisance_first_tick": ONSET + 1, "targets": TARGETS, "axis_key": AXIS_KEY,
        "private_support": "ONE_OF_16_PRIVATE_COLUMNS_DRAWN_PER_BASE",
        "mean_insertion": "LINEAR_SOURCE_BEFORE_THE_NUISANCE_SCALE",
        "kl_to_condition_null": dict.fromkeys(b01.STRATA, b01.KL),
        "kl_private_x2_if_added_after_the_scale": b01.KL / r0.PRIVATE_SCALE ** 2,
        "channels": WIDTHS, "removed_pca_directions": REMOVED, "seed_keys": SEED_KEYS,
        "map_fit_role": PRETRAIN, "scale": "NORM_POPULATION_SD_OF_THE_ODD_CODES",
        "center": pc.CENTERS[pc.ODD], "arms": ARMS, "aggregation": "UNWEIGHTED_MAXIMUM",
        "privileged": {KNOWN_AXIS: ACCESS[True]}, "unavailable": MISSING, "detector": PAGE,
        "windows": kernels.WINDOWS, "memory": f28.MEMORY[PAGE], "clock": f28.CLOCK,
        "endpoint": {pc.BASE_ANY: pc.ENDPOINTS[pc.BASE_ANY]}, "alpha": pc.ALPHA,
        "policy": "COMPOSITE_WITHOUT_CONDITION_INPUT",
        "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY", "readings": READINGS,
        "contrasts": CONTRASTS, "metrics": f28.METRICS, "loss_cap": monitor.LOSS_CAP,
        "gates": GATES, "one_expansion_at_most": {CAL: 2048, HOLD: 4096, ALT: 256},
        "stop_rule": "DIMENSION_MATCHED_CONTROLS_DOMINATE_ALL_PRESPECIFIED_ENDPOINTS",
        "search_cost_reference": {"id": "C17", "commit": C17_COMMIT},
        "sources": {**pc.design(pc.PRIMARY)["sources"], **sources}})


def shared_fields(scope, digest, commit):
    """Provenance, clock and law of every row of one run."""
    return {
        "schema": SCHEMA, "scope": scope, "design": DESIGN, "contract_sha256": digest,
        "code_commit": commit, "world_id": b01.UNIT.world_id, "init_id": b01.UNIT.init_id,
        "detector": PAGE, "endpoint": pc.BASE_ANY, "center": pc.CENTERS[pc.ODD], **f28.CLOCK,
        "case": CASE.name, "target_first_tick": CASE.first, "target_last_tick": CASE.last,
        "nuisance_first_tick": ONSET + 1, "loss_cap": monitor.LOSS_CAP,
        "kl_to_condition_null": b01.KL, "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED}


def _parser():
    """Command line of the three stages."""
    parser = argparse.ArgumentParser(description="F28-L05 blind private rescue, contract and DEV")
    stages = parser.add_subparsers(dest="stage", required=True)
    for stage in ("contract", "toy", "dev"):
        options = stages.add_parser(stage)
        options.add_argument("--output", type=Path, required=True,
                             help="new JSON contract, or new aggregate CSV")
        if stage != "contract":
            options.add_argument("--hits", type=Path, required=True,
                                 help="new private CSV of the signed first hits")
            options.add_argument("--receipt", type=Path, required=True, help="new JSON receipt")
    # options is now the parser of stage dev, the only one that loads the encoders.
    for flag, text in (
            ("--source-csv", "original L05 table"), ("--checkpoint-dir", "private L13 directory"),
            ("--lineage-root", "B03 cache root, of which only norm/READY.json is read")):
        options.add_argument(flag, type=Path, required=True, help=text)
    options.add_argument("--device", required=True, help="cuda:0, the device of both inputs")
    options.add_argument("--code-commit", type=b01._commit, required=True,
                         help="full SHA-1 of the checkout that runs this module")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args, started = parser.parse_args(argv), time.perf_counter()
    outputs = [args.output]
    if args.stage != "contract":
        outputs += [args.hits, args.receipt]
        places = [path.resolve() for path in outputs]
        if len(set(places)) < len(places) or places[0].parent == places[1].parent:
            parser.error("outputs must differ, and the private --hits needs its own directory")
    for path in outputs:
        e0._check_new(path)
    fixed = contract()
    digest = risk._json_sha256(fixed)
    if args.stage == "contract":
        b03.write_seal({**fixed, "contract_sha256": digest}, args.output)
    else:
        if args.stage == "toy":
            study, shared, device = toy_study(), shared_fields(TOY, digest, None), "cpu"
        else:
            device = args.device
            study = load_study(
                args.source_csv, args.checkpoint_dir, args.lineage_root, device=device)
            shared = shared_fields(f28.WITNESS, digest, args.code_commit)
        table, hits, receipt = witness(study, shared, device)
        private, published = e0.publish(hits, args.hits), e0.publish(table, args.output)
        b03.write_seal({**receipt, "csv": args.output.name, "csv_sha256": published,
                        "hits_sha256": private}, args.receipt)
        print(f"{shared['scope']} rows={len(table)} csv_sha256={published}")
        print(f"profile={receipt['profile']}")
    print(f"contract_sha256={digest} seconds={time.perf_counter() - started:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""F28-L09-K: the C08 kernel reference beside the diagonal Page on raw and odd W101 codes.

CLI: python -m experiments.dec28_l4_f28_l09 STAGE [...]
    design  --ready JSON --output JSON: every fixed choice; no row is drawn, no encoder is loaded
    smoke   --output-dir DIR: both stages below on toy codes, on the CPU
    fit     RUN --design-sha256 HEX: FIT.csv and FIT.json
    dev     RUN --fit-sha256 HEX: DEV.csv and DEV.json
RUN is --source-csv CSV --checkpoint-dir DIR --lineage-root DIR --device cuda:0 --code-commit SHA
--output-dir DIR. Exit status is 0 for a complete stage. Any mismatch raises. Nothing is trained,
selected or overwritten, no code or score array is written, and a JSON file is written last.

Question: is the gain of odd over raw codes a repair of the Page score alone, or does a
distribution-sensitive reference gain from it too? The INTERACTION of CONTRASTS answers it.

Arms: raw and odd codes of JEPA8, RECONSTRUCTION8 and PCA8, from the frozen W101 views. An odd
pair is (g(x) - g(-x)) / 2 and its negative. Its center of zero is privileged synthetic
information, and it costs two encoder passes per row.

Observations: one encoding and one map to NORM scales per arm. Both detectors read that same
array. Page needs no other fit. C08 also fits its bandwidth, reference blocks and variances on
KERNEL_ROWS mapped rows of its own clean path, by the accepted calls. A refused variance is fitted
once more with one reference block on the same rows. If that fails too, the arm stays REFUSED.

Clock: both scores start at tick 65, run through tick 375 and never restart. Page reads ticks 1 to
64 as history. C08 does not, and its scores before tick 80 still read clean FIT rows.

Signs: a Page score of odd codes is the same for x and -x. A C08 score is not, as its reference
rows are not reflected, so BASE_ANY is a search over two different paths for every C08 arm.

Law: the registered MEAN and COVARIANCE targets enter the linear source at ticks 126 to 189 only.
PRIVATE_SCALE_X2 doubles the private columns from tick 126 through 375. Both targets share their
bases, so rows, codes and scores before tick 126 must agree across targets and regimes.

Roles: PLANS holds the generator keys, all in REGION. CAL, HOLD and ALT are declared and closed:
no stage here can draw them. DEV computes no cutoff, crossing or ranking. It publishes checks,
costs and the projected cost of the closed roles, by which the batch size is chosen before CAL.
"""
import argparse
import json
import resource
import time
import tracemalloc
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
from experiments import dec27_l4_parity_control as pc
from experiments import dec28_l4_f28_l05_outcomes as out
from experiments import dec28_l4_f28_l07 as l07
from experiments import masked_night_data as d0
from experiments import masked_night_linear as linear
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import (
    ALT, CAL, COVARIANCE, DIAG, HOLD, MEAN, NORM, ONSET, PRETRAIN, PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256
from experiments.masked_night_train import COMPLETE
from jepadrift.monitors import online_kernel_cusum as c08

SCHEMA, DESIGN = "F28_L09_V1", "KERNEL_REFERENCE_ON_RAW_AND_ODD_CODES"
PRODUCTION, TOY, FIT, DEV = "W101_FIT_DEV", "TOY_WITNESS_NOT_EVIDENCE", "FIT", "DEV"
SNAPSHOT = "9a3c0618bc31198dafa640bf1c9d26e72f3317b1"
C08 = {
    "commit": "c4917839d50863d80a2a514235211bbc5f2095e4", "files": {
        "online_kernel_cusum.py":
            "5d85326c3d17b7fe1ef27656436f0c909d1e28189bf0c769bea5c7a852d47a08",
        "online_kernel_cusum.LICENSE":
            "8a3bae20f1af97b6f73eaf8b13624152baf61ea5a6236981da9a05cb7dde9d86"}}
READY = {"commit": "65ef1e8daee819a2f7f8ee72fb5ba50f89abe2c4",
         "sha256": "c10cb06b6b4303b861497e35244446f399f0ad4f4dbd274ffab851a2c00c12cd"}
VIEWS, PAGE, KERNEL = (JEPA, RECONSTRUCTION, linear.PCA), kernels.DIAGONAL, "C08_AUTHOR_MAXIMUM"
ARMS = tuple(f"{part}_{view}{b01.WIDTH}" for view, part in product(VIEWS, (pc.RAW, pc.ODD)))
CENTER_ACCESS = {pc.RAW: "NORM_ROWS_ONLY", pc.ODD: "PRIVILEGED_SYNTHETIC_CENTER"}
PASSES = {pc.RAW: 1, pc.ODD: 2}
# The accepted C08 call; one block is tried only after REFUSAL, on the same rows.
BLOCK_SIZES, BLOCK_BUDGETS, KERNEL_ROWS = (4, 8, 16), (3, 1), 128
REFUSAL = "the author variance estimate is not strictly positive on this FIT"
ACCEPTED, REFUSED = "ACCEPTED", "REFUSED"
TARGETS = {MEAN: "LOCATION", COVARIANCE: "SHARED_COVARIANCE"}
CASE, NONE = b15.Case("EPISODE_126_64", 126, 64), b01.NO_TARGET
START, BATCHES, REPEATS, TOY_PRETRAIN = monitor.FIRST_TICK - 1, (4, 8, 16), 3, 2048
KERNEL_FIT, DEV_NULL, DEV_EPISODE = "KERNEL_FIT", "DEV_NULL", "DEV_EPISODE"
CELL, TIMING, PROJECTION = "CELL", "TIMING", "PROJECTION"
# No study of the snapshot uses a replicate of this region.
REGION = range(7900000, 8000000)
CLOSED = {CAL: b01.Key(CAL, 7910000, 512), HOLD: b01.Key(HOLD, 7920000, 1024),
          ALT: b01.Key(ALT, 7930000, 128)}
PLANS = {
    PRODUCTION: {
        NORM: b01.Key(NORM, 7900000, 32), KERNEL_FIT: b01.Key(NORM, 7901000, 1),
        DEV_NULL: b01.Key(DIAG, 7902000, 16), DEV_EPISODE: b01.Key(ALT, 7903000, 4), **CLOSED},
    TOY: {
        NORM: b01.Key(NORM, 7990000, 4), KERNEL_FIT: b01.Key(NORM, 7991000, 1),
        DEV_NULL: b01.Key(DIAG, 7992000, 4), DEV_EPISODE: b01.Key(ALT, 7993000, 2)}}
OPEN = {FIT: (NORM, KERNEL_FIT), DEV: (DEV_NULL, DEV_EPISODE)}
GATES = {
    CAL: ["APPROVED_FIT_JSON", "APPROVED_DEV_JSON", "BATCH_SIZE_FIXED", "SEPARATE_DELIVERY"],
    HOLD: ["APPROVED_CAL_JSON_WITH_EVERY_CUTOFF"], ALT: ["APPROVED_HOLD_JSON"]}
CONTRASTS = {
    "DETECTOR": "C08_MINUS_PAGE_ON_THE_SAME_CODES_OF_ONE_ARM",
    "REPAIR": "ODD_MINUS_RAW_OF_ONE_VIEW_UNDER_ONE_DETECTOR",
    "INTERACTION": "REPAIR_UNDER_C08_MINUS_REPAIR_UNDER_PAGE_OF_ONE_VIEW"}
SOURCES = (
    "dec26_l4_l12", "dec26_l4_l24", "dec26_l4_risk", "dec27_l4_b01", "dec27_l4_b02",
    "dec27_l4_b03", "dec27_l4_b03_scores", "dec27_l4_b15", "dec27_l4_f28_l03", "dec27_l4_parity",
    "dec27_l4_parity_control", "dec28_l4_f28_l05_outcomes", "dec28_l4_f28_l07",
    "dec28_l4_f28_l09", "jepa_cond/audit_metrics", "masked_night_data", "masked_night_linear",
    "masked_night_monitor", "masked_night_monitor_run", "masked_night_run")


class Cell(NamedTuple):
    """One DEV role, its target or NONE, and its nuisance regime."""
    role: str
    target: str
    stratum: str


class Study(NamedTuple):
    """Frozen {view: rows -> codes}, the W101 generator, its targets and their identity."""
    views: dict
    world: d0.World
    targets: dict
    identity: dict


class Frozen(NamedTuple):
    """FIT state of one arm: its map to NORM scales, and its C08 state or None if refused."""
    transform: b02.Fit
    kernel: c08.KernelCusumFit


class Batch(NamedTuple):
    """Unchanged paths, observed rows, {arm: mapped paths} and {(arm, detector): scores}."""
    null: np.ndarray
    rows: np.ndarray
    paths: dict
    scores: dict


def check_plans():
    """Raise unless every replicate lies in REGION and belongs to one role alone."""
    used = [base for plan in PLANS.values() for key in plan.values()
            for base in range(key.first, key.first + key.n_base)]
    l12._match("replicates outside the region", [base for base in used if base not in REGION], [])
    l12._match("number of distinct replicates", len(set(used)), len(used))


def open_key(scope, role, stage):
    """Generator key of a role, if this stage may draw it."""
    if role not in OPEN[stage]:
        raise ValueError(f"{role} is closed in stage {stage}")
    return PLANS[scope][role]


def check_c08():
    """Raise unless the imported port and the notice beside it are the accepted files."""
    for name, digest in C08["files"].items():
        out.read_exact(Path(c08.__file__).with_name(name), digest)


def check_ready(path):
    """Raise unless the pinned IA READY file names the calls, shapes and clock used here."""
    body = json.loads(out.read_exact(path, READY["sha256"]))
    calls, clock, inputs = body["calls"], body["clock"], body["inputs"]
    found = {
        "status": body["status"], "arguments": calls["fit_arguments"],
        "calls": [calls["fit"], calls["score"]], "fit_shape": inputs["fit"]["shape"],
        "clock": [clock["output_index_0_is_day"], clock["horizon"], clock["reset"]],
        "c08_commit": body["lineage"]["c08_commit"]}
    l12._match("READY contract", found, {
        "status": "READY", "arguments": {
            "bandwidth": None, "block_sizes": list(BLOCK_SIZES),
            "reference_blocks": BLOCK_BUDGETS[0]},
        "calls": [f"{c08.__name__}.{part.__name__}"
                  for part in (c08.fit_kernel_cusum, c08.score_kernel_cusum)],
        "fit_shape": [KERNEL_ROWS, b01.WIDTH], "clock": [monitor.FIRST_TICK, TICKS, "NONE"],
        "c08_commit": C08["commit"]})


def arm_fields(name):
    """Identity, center access and online encoder cost of one arm."""
    view, part, width = pc.ARMS[name]
    return {"arm": name, "view": view, "component": part, "width": width,
            "center": pc.CENTERS[part], "center_access": CENTER_ACCESS[part],
            "encoder_passes_per_row": PASSES[part]}


def base_cells(role):
    """Bases of one closed role, counted in both regimes and every target."""
    return len(b01.STRATA) * CLOSED[role].n_base * (len(TARGETS) if role == ALT else 1)


def design():
    """Every fixed choice of the study as strict JSON, with the digests of the files behind it."""
    check_plans()
    check_c08()
    root = Path(__file__).parent
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "snapshot": SNAPSHOT, "c08": C08, "ready": READY,
        "seed": e0.SEED, "world_id": b01.UNIT.world_id, "init_id": b01.UNIT.init_id,
        "region": [REGION.start, REGION.stop - 1], "plans": {
            scope: {role: key._asdict() for role, key in plan.items()}
            for scope, plan in PLANS.items()},
        "open": OPEN, "closed": list(CLOSED), "gates": GATES,
        "arms": [arm_fields(name) for name in ARMS], "detectors": [PAGE, KERNEL],
        "observations": "BOTH_DETECTORS_READ_THE_SAME_CODES_IN_NORM_SCALES_OF_THE_ARM",
        "page": {"fit": "NONE_BEYOND_THE_NORM_MAP", "windows": kernels.WINDOWS,
                 "memory": f28.MEMORY[PAGE], "history_ticks": [1, START]},
        "kernel": {
            "fit": "BANDWIDTH_BLOCKS_AND_VARIANCE_ON_MAPPED_KERNEL_FIT_ROWS_OF_SIGN_PLUS",
            "fit_rows": KERNEL_ROWS, "block_sizes": BLOCK_SIZES, "block_budgets": BLOCK_BUDGETS,
            "bandwidth": c08.FIT_MEDIAN, "fallback": "AFTER_A_VARIANCE_REFUSAL_ON_SAME_ROWS",
            "refused_arm": "KEPT_AS_REFUSED_WITHOUT_SCORES_REDRAW_FLOOR_OR_RIDGE",
            "unequal_budgets": "CONTRASTS_OF_ARMS_WITH_UNEQUAL_BLOCK_COUNTS_ARE_LABELED",
            "output": "AUTHOR_MAXIMUM_OVER_BLOCK_SIZES",
            "first_tick_without_fit_rows": START + max(BLOCK_SIZES)},
        "clock": f28.CLOCK, "regimes": b01.STRATA, "nuisance_ticks": [ONSET + 1, TICKS],
        "targets": TARGETS, "kl_alt_null": b01.KL, "target_space": "LINEAR_SOURCE_ROWS",
        "case": [*CASE, CASE.last], "useful_window": [CASE.first, CASE.last],
        "loss_cap": monitor.LOSS_CAP, "metrics": f28.METRICS, "primary_metric": f28.USEFUL_LOSS,
        "endpoints": {
            pc.BASE_ANY: ["PRIMARY_HISTORICAL", pc.ENDPOINTS[pc.BASE_ANY]],
            pc.PLUS: ["SEPARATE_READING_WITH_ITS_OWN_CAL_RANK", pc.ENDPOINTS[pc.PLUS]]},
        "alpha": pc.ALPHA, "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY",
        "cutoff": "LARGER_OF_BOTH_REGIME_RANK_CUTOFFS_PER_ARM_DETECTOR_AND_ENDPOINT",
        "risk": "OWN_HOLD_RISK_OF_EVERY_ARM_DETECTOR_ENDPOINT_AND_REGIME",
        "contrasts": CONTRASTS, "multiplicity": "NOT_CORRECTED",
        "selection": "NONE_AND_EVERY_ACCEPTED_ARM_ADVANCES", "batch_candidates": BATCHES,
        "batch_rule": "OWNER_FIXES_ONE_SIZE_FROM_COST_ROWS_BEFORE_CAL_FOR_ALL_CLOSED_ROLES",
        "repeats": REPEATS, "expansion": "AT_MOST_ONCE_AT_FRESH_KEYS_IN_A_SEPARATE_DELIVERY",
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
        "sources": {name: e0._sha256((root / f"{name}.py").read_bytes()) for name in SOURCES}})


def make_study(views, world, identity):
    """Study of three frozen views with both registered targets at the accepted KL."""
    targets = {kind: d0.make_target(world, kind, b01.KL) for kind in TARGETS}
    digests = {kind: risk._json_sha256(asdict(target)) for kind, target in targets.items()}
    return Study(views, world, targets, b03._plain({**identity, "target_sha256": digests}))


def load_study(source_csv, checkpoint_dir, lineage_root, *, device):
    """Study of the frozen W101 views, after every lineage check of L24, B01 and B03."""
    found = f28.load_encoders(source_csv, checkpoint_dir, lineage_root, device=device)
    shared, identities = b01._lineage(found.views, found.source.world)
    return make_study({view: found.views[view] for view in VIEWS}, found.source.world, {
        "lineage": shared, "views": {view: identities[view] for view in VIEWS}})


def toy_study():
    """Study of two curved toy codes and a PCA of few rows, for a run without checkpoints."""
    def view(first, rows):
        """Eight shared columns with an odd and an even part."""
        part = rows[:, first:first + b01.WIDTH]
        return np.tanh(part) + 0.2 * part ** 2

    world = d0.make_world(e0.SEED, b01.UNIT.world_id)
    rows = d0.sample_rows(world, PRETRAIN, TOY_PRETRAIN)
    return make_study({
        JEPA: partial(view, 0), RECONSTRUCTION: partial(view, b01.WIDTH),
        linear.PCA: linear.fit_pca(rows, PRETRAIN, b01.WIDTH).transform}, world, {"views": TOY})


def reflect(rows):
    """Observed pairs (base, sign, tick, 64) of paths (base, tick, 64): x, then -x."""
    return np.stack([sign * rows for sign in b01.SIGNS], axis=1)


def draw_batch(study, key, cell, bases):
    """(unchanged paths (base, 375, 64), observed pairs (base, 2, 375, 64)) of one DEV cell."""
    if cell.target == NONE:
        null = paths = np.stack([
            d0.sample_rows(study.world, key.role, TICKS, replicate=base) for base in bases])
    else:
        twins = [d0.sample_pair(study.world, study.targets[cell.target], replicate=base)
                 for base in bases]
        null, changed = map(np.stack, zip(*twins))
        paths = np.where(CASE.changed[:, None], changed, null)
    return null, reflect(r0.apply_stratum(paths, cell.stratum, study.world.nonlinear))


def map_arm(name, transform, codes):
    """Read-only (path, tick, 8) codes of one arm in NORM scales, which every detector reads."""
    paths = b03.map_paths(transform, pc.arm_codes(name, codes))
    paths.setflags(write=False)
    return paths


def fit_kernel(rows):
    """(C08 state or None, attempts): three blocks, then one after a variance refusal alone."""
    attempts = []
    for blocks in BLOCK_BUDGETS:
        attempt = {"attempt": len(attempts) + 1, "reference_blocks": blocks}
        try:
            state = c08.fit_kernel_cusum(rows, block_sizes=BLOCK_SIZES, reference_blocks=blocks)
        except ValueError as error:
            attempts.append({**attempt, "status": REFUSED, "reason": str(error)})
            if str(error) != REFUSAL:
                break
        else:
            attempts.append({**attempt, "status": ACCEPTED, "reason": "NONE"})
            return state, attempts
    return None, attempts


def kernel_fields(state):
    """Frozen scales, reference rows, memory and digest of one accepted C08 state."""
    count, width, dim = state.blocks.shape
    arrays = np.array([state.bandwidth]), state.variance, state.blocks, state.warm_start
    return {
        "bandwidth": state.bandwidth, "bandwidth_source": state.bandwidth_source,
        **{f"variance_b{size}": float(value)
           for size, value in zip(state.block_sizes, state.variance)},
        "reference_rows": count * width, "warm_start_rows": len(state.warm_start),
        "active_state_floats": (count + 1) * width * dim + (2 * count + 1) * width ** 2,
        "kernel_sha256": e0._sha256("".join(map(array_sha256, arrays)).encode())}


def encode_fit(study, scope):
    """({role: {view: codes}}, cohort fields) of NORM and of the separate clean C08 path."""
    codes, cohorts = {}, {}
    for role, ticks in ((NORM, TICKS), (KERNEL_FIT, KERNEL_ROWS)):
        key = open_key(scope, role, FIT)
        x = reflect(np.stack([
            d0.sample_rows(study.world, key.role, ticks, replicate=base)
            for base in range(key.first, key.first + key.n_base)]))
        codes[role] = l07.encode(study.views, x)
        cohorts[role] = {**key._asdict(), "ticks": ticks, "x_sha256": array_sha256(x)}
    return codes, cohorts


def fit_arms(study, scope):
    """({arm: Frozen}, {arm: sealed fields}, cost rows, cohorts), from the FIT roles alone."""
    codes, cohorts = encode_fit(study, scope)
    frozen, sealed, table, pairs = {}, {}, [], KERNEL_ROWS * (KERNEL_ROWS - 1) // 2
    for name in ARMS:
        view, place = pc.ARMS[name].view, arm_fields(name)
        started = time.perf_counter()
        transform = pc.fit_arm(name, codes[NORM][view])
        mapped = time.perf_counter()
        rows = map_arm(name, transform, codes[KERNEL_FIT][view])[0]
        fitting = time.perf_counter()
        state, attempts = fit_kernel(rows)
        seconds = time.perf_counter() - fitting
        tracemalloc.start()
        fit_kernel(rows)
        traced = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        frozen[name] = Frozen(transform, state)
        shared = {"transform_sha256": b02.transform_sha256(transform, b02.DIAGONAL),
                  "norm_rows_sha256": transform.rows_sha256, "norm_rows": transform.n_rows,
                  "norm_bases": cohorts[NORM]["n_base"]}
        fields = {} if state is None else kernel_fields(state)
        sealed[name] = {**place, **shared, "kernel_rows_sha256": array_sha256(rows),
                        "kernel_status": attempts[-1]["status"], "attempts": attempts, **fields}
        table.append({**place, **shared, "detector": PAGE, "status": COMPLETE,
                      "fit_seconds": mapped - started, "fit_rows": 0, "reference_rows": 0,
                      "history_rows": START})
        for attempt in attempts:
            accepted = attempt["status"] == ACCEPTED
            table.append({
                **place, **shared, "detector": KERNEL, **attempt, **(fields if accepted else {}),
                "fit_seconds": seconds, "fit_rows": KERNEL_ROWS, "history_rows": 0,
                "fit_pairs": pairs, "fit_pair_bytes": 8 * pairs, "fit_traced_bytes": traced})
    return frozen, sealed, table, cohorts


def kernel_scores(state, paths):
    """(path, 375) accepted author maxima from tick 65 on, and -inf before."""
    scores = np.full(paths.shape[:2], -np.inf)
    for kept, path in zip(scores, paths):
        kept[START:] = c08.score_kernel_cusum(state, path[START:])[0]
    return scores


def check_scores(name, paths, page, kernel):
    """Raise unless both scores are finite on the clock, silent before it, and Page is even."""
    odd, found = pc.ARMS[name].component == pc.ODD, [page, *([] if kernel is None else [kernel])]
    checks = {
        "finite": all(np.isfinite(part[:, START:]).all() for part in found),
        "silent before the clock": not any((part[:, :START] > 0.0).any() for part in found),
        "exact negatives": not odd or np.array_equal(paths[1::2], -paths[::2]),
        "equal Page signs": not odd or (
            np.abs(page[1::2] - page[::2]).max() <= pc.REFLECTION_RTOL * page.max())}
    wrong = [check for check, passed in checks.items() if not passed]
    l12._match(f"{name} failed checks", wrong, [])


def run_batch(study, frozen, key, cell, bases, seconds):
    """Batch of some bases of one cell; seconds accumulates {(part, label): wall time}."""
    def timed(part, label, function, *args):
        """Value of one call, with its time added to the clock of its part."""
        started = time.perf_counter()
        value = function(*args)
        spent = time.perf_counter() - started
        seconds[part, label] = seconds.get((part, label), 0.0) + spent
        return value

    null, rows = timed("DRAW", "ALL", draw_batch, study, key, cell, bases)
    codes, paths, scores = {}, {}, {}
    for view, encoder in study.views.items():
        codes.update(timed("ENCODE", view, l07.encode, {view: encoder}, rows))
    for name, (transform, state) in frozen.items():
        own = codes[pc.ARMS[name].view]
        one = paths[name] = timed("MAP", name, map_arm, name, transform, own)
        scores[name, PAGE] = timed(PAGE, name, b03.score, PAGE, None, one)
        if state is not None:
            scores[name, KERNEL] = timed(KERNEL, name, kernel_scores, state, one)
        check_scores(name, one, scores[name, PAGE], scores.get((name, KERNEL)))
    return Batch(null, rows, paths, scores)


def largest_gap(left, right):
    """Largest difference on the clock, over the larger of 1 and the largest right score."""
    left, right = left[:, START:], right[:, START:]
    return float(np.abs(left - right).max() / max(1.0, np.abs(right).max()))


def affine_gap(frozen, scores):
    """{detector: raw to odd gap of PCA8}, whose codes differ by a shift alone."""
    raw, odd = (f"{part}_{linear.PCA}{b01.WIDTH}" for part in (pc.RAW, pc.ODD))
    states = [frozen[name].kernel for name in (raw, odd)]
    same = None not in states and len({len(state.blocks) for state in states}) == 1
    found = {detector: largest_gap(scores[raw, detector], scores[odd, detector])
             for detector in (PAGE, *([KERNEL] if same else []))}
    l12._match("PCA8 shift invariance", max(found.values()) <= l24.CROSS_SHAPE_RTOL, True)
    return found


def cell_rows(study, frozen, scope):
    """(CELL rows, cohort fields): checks of every DEV cell, without a cutoff or a crossing."""
    table, cohorts = [], {}
    for role, targets in ((DEV_NULL, (NONE,)), (DEV_EPISODE, tuple(TARGETS))):
        key, first = open_key(scope, role, DEV), None
        bases = range(key.first, key.first + key.n_base)
        for cell in (Cell(role, *place) for place in product(targets, b01.STRATA)):
            found = run_batch(study, frozen, key, cell, bases, {})
            first = found if first is None else first
            same = {
                "unchanged paths": np.array_equal(found.null, first.null),
                "rows": np.array_equal(found.rows[:, :, :ONSET], first.rows[:, :, :ONSET]),
                **{" ".join(place): np.array_equal(part[:, :ONSET], first.scores[place][:, :ONSET])
                   for place, part in found.scores.items()}}
            l12._match(f"{' '.join(cell)} early differences",
                       [name for name, equal in same.items() if not equal], [])
            gaps = affine_gap(frozen, found.scores)
            cohorts[" ".join(cell)] = {
                **key._asdict(), "innovation_sha256": array_sha256(found.null),
                "input_sha256": array_sha256(found.rows), "pca_shift_gap": gaps}
            for name, detector in product(frozen, (PAGE, KERNEL)):
                scored = (name, detector) in found.scores
                table.append({
                    "record": CELL, **cell._asdict(), **arm_fields(name), "detector": detector,
                    "status": COMPLETE if scored else REFUSED, "n_base": key.n_base,
                    "n_paths": len(found.paths[name]),
                    "mapped_sha256": array_sha256(found.paths[name]),
                    "equal_early_ticks": ONSET if scored else None})
    return table, cohorts


def timing_rows(study, frozen, scope):
    """(TIMING rows, {batch size: largest score gap to the first size}) on one DEV null cell."""
    key, cell = open_key(scope, DEV_NULL, DEV), Cell(DEV_NULL, NONE, PRIVATE_SCALE_X2)
    bases, first = range(key.first, key.first + key.n_base), None
    sizes, traced, table, gaps = [size for size in BATCHES if size <= len(bases)], {}, [], {}
    for size in sizes:
        tracemalloc.start()
        run_batch(study, frozen, key, cell, bases[:size], {})
        traced[size] = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
    for size, repeat in product(sizes, range(REPEATS)):
        seconds, parts = {}, []
        for start in range(0, len(bases), size):
            found = run_batch(study, frozen, key, cell, bases[start:start + size], seconds)
            parts.append(found.scores)
        scores = {place: np.concatenate([part[place] for part in parts]) for place in parts[0]}
        first = scores if first is None else first
        gap = max(largest_gap(part, first[place]) for place, part in scores.items())
        gaps[size] = max(gap, gaps.get(size, 0.0))
        paths = len(bases) * len(b01.SIGNS)
        table += [{
            "record": TIMING, "part": part, "label": label, "batch_bases": size,
            "repeat": repeat, "n_base": len(bases), "n_paths": paths, "seconds": spent,
            "seconds_per_base_cell": spent / len(bases), "seconds_per_path": spent / paths,
            "batch_traced_bytes": traced[size]} for (part, label), spent in seconds.items()]
    l12._match("batch size leaves scores", max(gaps.values()) <= l24.CROSS_SHAPE_RTOL, True)
    return table, gaps


def projection_rows(timings):
    """PROJECTION row of every batch size and closed role, at the slowest repeat of that size."""
    totals = {}
    for row in timings:
        parts = totals.setdefault((row["batch_bases"], row["repeat"]), {})
        parts[row["part"]] = parts.get(row["part"], 0.0) + row["seconds_per_base_cell"]
    table = []
    for size, role in product(dict.fromkeys(size for size, _ in totals), CLOSED):
        slowest = max((parts for (found, _), parts in totals.items() if found == size),
                      key=lambda parts: sum(parts.values()))
        cells = base_cells(role)
        table.append({
            "record": PROJECTION, "role": role, "status": "CLOSED_NOT_DRAWN",
            "batch_bases": size, "n_base": CLOSED[role].n_base, "base_cells": cells,
            "projected_seconds": cells * sum(slowest.values()),
            **{f"projected_{part.lower()}_seconds": cells * spent
               for part, spent in slowest.items()},
            "code_cache_bytes": 8 * cells * len(b01.SIGNS) * TICKS * b01.WIDTH * len(VIEWS)})
    return table


def shared_fields(args, scope, digest):
    """Provenance, law and clock columns of every published row."""
    return {
        "schema": SCHEMA, "design": DESIGN, "scope": scope, "design_sha256": digest,
        "code_commit": args.code_commit, "world_id": b01.UNIT.world_id,
        "init_id": b01.UNIT.init_id, "kl_alt_null": b01.KL, **f28.CLOCK, "case": CASE.name,
        "target_first_tick": CASE.first, "target_last_tick": CASE.last,
        "nuisance_first_tick": ONSET + 1, "nuisance_last_tick": TICKS,
        "loss_cap": monitor.LOSS_CAP, "use": "DEV_AUDIT_NOT_EVIDENCE"}


def write_stage(args, stage, scope, started, rows, **fields):
    """Write the table and then the JSON file of one stage; returns the digest of the latter."""
    digest = risk._json_sha256(design())
    table = pd.DataFrame([{**shared_fields(args, scope, digest), **row} for row in rows])
    published = e0.publish(table, args.output_dir / f"{stage}.csv")
    body = b03._plain({
        "schema": SCHEMA, "stage": stage, "scope": scope, "design_sha256": digest,
        "code_commit": args.code_commit, "versions": out.versions(),
        "closed_roles": list(CLOSED), "rows": len(table), "csv_sha256": published, **fields})
    profile = {"seconds": time.perf_counter() - started,
               "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        profile["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    output = args.output_dir / f"{stage}.json"
    b03.write_seal({**body, "content_sha256": risk._json_sha256(body), "profile": profile}, output)
    found = e0._sha256(output.read_bytes())
    print(f"{output.name} sha256={found} rows={len(table)} profile={json.dumps(profile)}")
    return found


def run_fit(args, study, scope, started):
    """Seal every map and C08 state by digest; returns the file digest of FIT.json."""
    _, sealed, table, cohorts = fit_arms(study, scope)
    refused = [name for name, part in sealed.items() if part["kernel_status"] == REFUSED]
    return write_stage(args, FIT, scope, started, table, study=study.identity, arms=sealed,
                       cohorts=cohorts, refused_kernel_arms=refused)


def run_dev(args, study, scope, started):
    """Repeat the approved FIT exactly, then publish checks, costs and projections."""
    record = json.loads(out.read_exact(args.output_dir / f"{FIT}.json", args.fit_sha256))
    expected = {
        "stage": FIT, "scope": scope, "design_sha256": risk._json_sha256(design()),
        "code_commit": args.code_commit, "versions": out.versions(), "study": study.identity}
    for name, value in expected.items():
        l12._match(f"FIT {name}", record[name], value)
    frozen, sealed, _, fitted = fit_arms(study, scope)
    for name, value in (("arms", sealed), ("cohorts", fitted)):
        out._agree(f"repeated FIT {name}", b03._plain(value), record[name])
    cells, cohorts = cell_rows(study, frozen, scope)
    timings, gaps = timing_rows(study, frozen, scope)
    write_stage(args, DEV, scope, started, [*cells, *timings, *projection_rows(timings)],
                fit_sha256=args.fit_sha256, study=study.identity, cohorts=cohorts,
                batch_score_gaps=gaps, scores="DISCARDED_WITHOUT_CUTOFF_OR_CROSSING")


def _parser():
    """Command line of the four stages."""
    parser = argparse.ArgumentParser(description="F28-L09 kernel reference, design and FIT/DEV")
    stages = parser.add_subparsers(dest="stage", required=True)
    options = stages.add_parser("design")
    options.add_argument("--ready", type=Path, required=True, help="pinned F28-I01 READY.json")
    options.add_argument("--output", type=Path, required=True, help="new JSON design")
    for stage in ("smoke", "fit", "dev"):
        options = stages.add_parser(stage)
        paths = {"--output-dir": "existing directory of the published files"}
        if stage == "smoke":
            options.set_defaults(device="cpu", code_commit=None)
        else:
            paths.update({"--source-csv": "original L05 table",
                          "--checkpoint-dir": "private L13 directory",
                          "--lineage-root": "B03 cache root, read for norm/READY.json alone"})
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
    for stage in (DEV,) if args.stage == "dev" else (FIT, DEV):
        for end in ("csv", "json"):
            e0._check_new(args.output_dir / f"{stage}.{end}")
    if args.stage == "fit":
        l12._match("approved design_sha256", digest, args.design_sha256)
    if args.stage == "smoke":
        scope, study = TOY, toy_study()
    else:
        scope, study = PRODUCTION, load_study(
            args.source_csv, args.checkpoint_dir, args.lineage_root, device=args.device)
    if args.stage != "dev":
        args.fit_sha256 = run_fit(args, study, scope, started)
    if args.stage != "fit":
        run_dev(args, study, scope, started)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

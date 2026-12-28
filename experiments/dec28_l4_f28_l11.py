"""F28-L11-K: private-scale and skewness dose map of four locked methods at the W121 fit.

CLI: python -m experiments.dec28_l4_f28_l11 STAGE [...]
    design  --l04-published DIR --results DIR: DESIGN.json, on the CPU; no row is drawn
    smoke   --output JSON --code-commit SHA: every stage and the replay on toy views, on the CPU
    cal     RUN: CAL.json, the matched-null diagnostic cutoffs
    hold    RUN --cal-sha256 HEX: HOLD.csv and HOLD.json
    alt     RUN --cal-sha256 HEX --hold-sha256 HEX: ALT.csv and ALT.json
    replay  LOCAL --cal-sha256 HEX [--hold-sha256 HEX [--alt-sha256 HEX]]: scores the private
            codes again on the CPU, writes nothing and raises on any difference
LOCAL is --l04-published DIR --l04-private-root DIR --results DIR --private-root DIR
--design-sha256 HEX. RUN is LOCAL with --checkpoint-dir DIR --device cuda:0 --code-commit SHA. A
digest is the approved file SHA-256 of a published JSON record. Exit status is 0 for a complete
stage. Nothing is trained, selected or overwritten. A JSON record is written last, so a stage
without it is incomplete and must be cleared by hand.

Doses: CLEAN and four separate nuisances, never crossed. Two scale the 16 private columns. Two put
the accepted B-PARITY-3 map (z + c (z z - 1)) / sqrt(1 + 2 c c) on the first four private columns,
which keeps their mean and variance and changes their higher moments. Each nuisance starts at tick
126, as the scales of F28-L04 do. B-PARITY-3 mapped every tick, so its risks are no direct match.
The shared columns, the target shift and its ticks 126 to 189 are the same in every condition.

Methods: raw JEPA8, odd JEPA8, odd reconstruction8 and raw PCA8, which is affine. The odd codes
read the true center, a privilege. States, NORM transforms and diagonal Page are those of F28-L04.

Policies: TRANSPORTED, the primary one, is the frozen F28-L04 composite and gets no condition.
MATCHED_NULL_DIAGNOSTIC ranks new CAL bases of the declared condition, a privilege that no deployed
detector has. No cutoff reads a HOLD or ALT row.

Pairing: all conditions and methods of a role share their bases. The generated path is the one
monitored orientation. Its reflection is encoded for the odd codes in the same base, and is scored
only as a witness: an odd code alarms at the same tick on both by arithmetic, under any law, and
that says nothing about its risk. No reflection is counted as a null path.

Tables: REPAIR_GAIN and the two control families compare methods in one condition. NUISANCE_CHANGE
compares one method with itself under CLEAN. risk_state places a Wilson 95% interval of the HOLD
risk beside alpha, given the realized cutoff, so a state can also come from the CAL draw. A path
that fails before an alarm is counted, and every reading that needs it is withheld.

Scope: one world, one fit, one NORM. No finalist for deployment exists, as F28-L02 advanced none.
"""
import argparse
import json
import math
import resource
import tempfile
import time
from dataclasses import asdict
from itertools import product
from pathlib import Path
from typing import NamedTuple, Optional

import numpy as np
import pandas as pd
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_risk as risk
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_asymmetric as pa
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec28_l4_center_outcomes as co
from experiments import dec28_l4_center_risk as cr
from experiments import dec28_l4_f28_l03_outcomes as l03r
from experiments import dec28_l4_f28_l04 as l04
from experiments import dec28_l4_f28_l04_outcomes as out
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, DIAG, HOLD, LINEAR_SHARED, MEAN, NORM, OBS_DIM, ONSET, PRIVATE_COLUMNS,
    PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256

SCHEMA, DESIGN = "F28_L11_V1", "BOUNDED_NUISANCE_DOSE_AND_SKEWNESS_MAP"
SNAPSHOT = "de3317aef8a4fca89e4a87c60f0432f0db5448dd"
# File digests of the published F28-L04 records of W121.
PINNED = {
    NORM: "1d237bf6bfd03532ebece6064281025678aa92c0e7fc6410b3f06de1adaadf98",
    CAL: "fe1f042e6726e1ad732449ccc5f333e27e71c878d99beba904df8001071c86e2",
    HOLD: "f4db861d2063301932d0f744f8b9e435fdde71191175948ef8fb8756f0f0dbc4",
    ALT: "e7d10e5f789a9f10086a54727074b26ed4bcc2f98dda0ab42c53f99bc43ac8a8"}
PRODUCTION, TOY, FREEZE = "PRODUCTION", "TOY_SMOKE", "TOY_FREEZE"
WORLDS = {PRODUCTION: 121, TOY: l04.SMOKE_WORLD}
STAGES, CENTERS = (CAL, HOLD, ALT), (ic.TRUE,)
BAND = range(8500000, 8600000)
KEYS = {
    PRODUCTION: {CAL: b01.Key(CAL, 8500000, 512), HOLD: b01.Key(HOLD, 8510000, 1024),
                 ALT: b01.Key(ALT, 8520000, 128)},
    TOY: {NORM: b01.Key(DIAG, 8590000, 4), FREEZE: b01.Key(DIAG, 8591000, 40),
          CAL: b01.Key(DIAG, 8592000, 40), HOLD: b01.Key(DIAG, 8593000, 8),
          ALT: b01.Key(ALT, 8594000, 4)}}
RAW_JEPA, ODD_JEPA = (JEPA, l04.RAW), (JEPA, l04.KNOWN)
ODD_RECONSTRUCTION, RAW_PCA = (RECONSTRUCTION, l04.KNOWN), (pc.PCA, l04.RAW)
TRACKS = (RAW_JEPA, ODD_JEPA, ODD_RECONSTRUCTION, RAW_PCA)
VIEWS = (JEPA, RECONSTRUCTION, pc.PCA)
TRANSPORTED, MATCHED = "TRANSPORTED", "MATCHED_NULL_DIAGNOSTIC"
POLICIES = {
    TRANSPORTED: "FROZEN_F28_L04_COMPOSITE_WITHOUT_CONDITION_INPUT",
    MATCHED: "DECLARED_CONDITION_PRIVILEGE_NOT_DEPLOYABLE"}
GAIN, CHANGE, WITNESS = "REPAIR_GAIN", "NUISANCE_CHANGE", "n_reflection_changed_base"
PAIRS = (
    (GAIN, ODD_JEPA, RAW_JEPA), ("JEPA_MINUS_RECONSTRUCTION", ODD_JEPA, ODD_RECONSTRUCTION),
    ("JEPA_MINUS_AFFINE_PCA", ODD_JEPA, RAW_PCA))
INTERVALS = "POINTWISE_95_CONDITIONAL_ON_ONE_WORLD_FIT_NORM_AND_REALIZED_CUTOFFS"
LAW_ATOL = 1e-10


class Dose(NamedTuple):
    """One private nuisance: a scale of all private columns and a quadratic skew coefficient."""
    scale: float
    coefficient: float


class Setup(NamedTuple):
    """Frozen source, center, transforms and cutoffs; stages has the F28-L04 receipts."""
    source: tuple
    centers: dict
    fits: dict
    frozen: dict
    states: dict
    transforms: dict
    stages: Optional[dict] = None


DOSES = {
    CLEAN: Dose(1.0, 0.0), "PRIVATE_SCALE_X1_25": Dose(1.25, 0.0),
    "PRIVATE_SCALE_X2_5": Dose(2.5, 0.0), "PRIVATE_SKEW_C0_10": Dose(1.0, 0.1),
    "PRIVATE_SKEW_C0_20": Dose(1.0, 0.2)}
CONDITIONS = tuple(DOSES)
# Every reading: a policy, a condition and a method.
CELLS = tuple(product(POLICIES, CONDITIONS, TRACKS))
CONTRASTS = (
    *((family, (*place, left), (*place, right))
      for place, (family, left, right) in product(product(POLICIES, CONDITIONS), PAIRS)),
    *((CHANGE, (policy, condition, track), (policy, CLEAN, track))
      for policy, condition, track in product(POLICIES, CONDITIONS[1:], TRACKS)))


def quadratic(rows, scales, coefficient):
    """Copy of rows (..., 64) under the map of pa.transform with another coefficient."""
    changed, z = rows.copy(), rows[..., pa.STRESSED] / scales
    z = (z + coefficient * (z * z - 1.0)) / math.sqrt(1.0 + 2.0 * coefficient ** 2)
    changed[..., pa.STRESSED] = scales * z
    return changed


def stress(paths, dose, scales):
    """Copy of linear paths (..., 375, 64) with one dose on private columns from tick 126 on."""
    changed = l04.scale_private(paths, dose.scale)
    if dose.coefficient:
        changed[..., ONSET:, :] = quadratic(changed[..., ONSET:, :], scales, dose.coefficient)
    return changed


def moments(dose):
    """Analytic moments of a standard Gaussian private value under one dose."""
    c, spread = dose.coefficient, math.sqrt(1.0 + 2.0 * dose.coefficient ** 2)
    return {"mean": 0.0, "variance": dose.scale ** 2,
            "skewness": (6.0 * c + 8.0 * c ** 3) / spread ** 3,
            "excess_kurtosis": 48.0 * (c ** 2 + c ** 4) / spread ** 4}


def check_law(name):
    """Raise unless one dose has its analytic moments, support and onset, by exact quadrature."""
    dose, (nodes, weights) = DOSES[name], np.polynomial.hermite_e.hermegauss(16)
    paths = np.repeat(nodes, TICKS * OBS_DIM).reshape(-1, TICKS, OBS_DIM)
    found = stress(paths, dose, np.ones(len(pa.STRESSED)))
    columns = list(PRIVATE_COLUMNS) if dose.scale != 1.0 else pa.STRESSED
    expected = columns if dose != DOSES[CLEAN] else []
    moved = found != paths
    support = np.flatnonzero(moved.any(axis=(0, 1))).tolist()
    l12._match(f"{name} changed columns", support, expected)
    l12._match(f"{name} changed before tick 126", bool(moved[:, :ONSET].any()), False)
    values, weights = found[:, -1, pa.STRESSED[0]], weights / weights.sum()
    mean = weights @ values
    variance, third, fourth = (weights @ (values - mean) ** power for power in (2, 3, 4))
    measured = (mean, variance, third / variance ** 1.5, fourth / variance ** 2 - 3.0)
    for (label, value), own in zip(moments(dose).items(), measured):
        l12._match(f"{name} {label} identity", bool(abs(own - value) <= LAW_ATOL), True)


def check_choices():
    """Raise unless keys are disjoint in the band and every dose is lawful, single and unused."""
    used = [base for keys in KEYS.values() for key in keys.values()
            for base in range(key.first, key.first + key.n_base)]
    l12._match("replicates outside the band", [base for base in used if base not in BAND], [])
    l12._match("number of distinct replicates", len(set(used)), len(used))
    for name in CONDITIONS:
        check_law(name)
    for name, (scale, coefficient) in list(DOSES.items())[1:]:
        crossed = scale != 1.0 and coefficient != 0.0
        tested = scale in set(l04.SCALES.values()) - {1.0} or coefficient == pa.COEFFICIENT
        l12._match(f"{name} crossed or tested before", (crossed, tested), (False, False))


def resources():
    """Production counts: every path is encoded at x and at its reflection."""
    paths = {stage: key.n_base * len(CONDITIONS) for stage, key in KEYS[PRODUCTION].items()}
    rows = sum(paths.values()) * (1 + len(CENTERS)) * TICKS
    return {"paths": paths, "encoder_rows_per_view": rows, "views": len(VIEWS),
            "private_code_bytes": rows * b01.WIDTH * np.dtype(np.float64).itemsize * len(VIEWS)}


def design():
    """Every choice fixed before a new row is drawn, as strict JSON."""
    check_choices()
    files = Path(__file__), Path(pa.__file__)
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "status": "LOCKED_BEFORE_ANY_NEW_DRAW",
        "contracts": ["F28-L11", "B14"], "snapshot": SNAPSHOT,
        "parent": {"design_sha256": out.DESIGN_SHA256, "records_sha256": PINNED,
                   "stage_sha256": out.STAGE_SHA256[WORLDS[PRODUCTION]]},
        "world": {"seed": e0.SEED, "world_id": WORLDS[PRODUCTION], "init_id": l04.INIT_ID,
                  "cell": LINEAR_SHARED},
        "operational_finalist": None, "estimated_centers": l04.PARENTS["F28-L02"],
        "methods": [{"input": view, "width": b01.WIDTH, "arm": arm, "access": l04.ARMS[arm][1],
                     **ic.ARMS[arm]._asdict()} for view, arm in TRACKS],
        "doses": {name: {**dose._asdict(), "columns": list(PRIVATE_COLUMNS) if dose.scale != 1.0
                         else pa.STRESSED if dose.coefficient else [], "moments": moments(dose)}
                  for name, dose in DOSES.items()},
        "nuisance_first_tick": ONSET + 1, "crossing_of_scale_and_skew": "NONE",
        "alternative": out.COMPARISON["alternative"], "detector": out.COMPARISON["detector"],
        "windows": out.COMPARISON["windows"], "clock": l12.HORIZON, "alpha": pc.ALPHA,
        "crossing": out.COMPARISON["crossing"], "endpoint": pc.PLUS, "signs": b01.SIGNS[:1],
        "policies": POLICIES, "primary_policy": TRANSPORTED,
        "primary_readings": [[HOLD, r0.ALARM], [ALT, f28.USEFUL_LOSS, GAIN]],
        "contrasts": CONTRASTS, "metrics": out.METRICS, "interval_scope": INTERVALS,
        "risk_state": "WILSON_95_INTERVAL_OF_THE_HOLD_RISK_AGAINST_ALPHA",
        "invalid_paths": "COUNTED_AND_WITHHELD_NEVER_CAPPED", "roles": {
            scope: {name: key._asdict() for name, key in keys.items()}
            for scope, keys in KEYS.items()}, "resources": resources(),
        "stop": "FOUR_DOSES_NO_SWEEP_NO_SELECTION", "sources": {
            **out.plan(WORLDS[PRODUCTION])["sources"],
            **{file.name: e0._sha256(file.read_bytes()) for file in files}}})


def write_design(results):
    """Publish the design once and return its file digest."""
    output = results / "DESIGN.json"
    b03.write_seal(design(), output)
    return e0._sha256(output.read_bytes())


def read_design(args):
    """Raise unless this code gives every choice of the approved design again."""
    data = co.read_exact("approved DESIGN.json", args.results / "DESIGN.json", args.design_sha256)
    found, expected = json.loads(data), design()
    for name in dict.fromkeys((*expected, *found)):
        l03r._agree(f"design {name}", found.get(name), expected.get(name))


def l04_args(args):
    """Options of the accepted F28-L04 runner for W121 at the pinned CAL seal."""
    return argparse.Namespace(
        world_id=WORLDS[PRODUCTION], published=args.l04_published, results=args.l04_published,
        private_root=args.l04_private_root, checkpoint_dir=args.checkpoint_dir,
        device=args.device, seal_sha256=PINNED[CAL])


def check_parent(args):
    """Stage receipts of F28-L04, if its design, fits and all W121 records are the pinned ones."""
    own = l04_args(args)
    stages = out.approve(own.published)
    for role, digest in PINNED.items():
        out.read_record(own, role, digest)
    return stages


def prepare(args):
    """Setup of the W121 fit from the pinned F28-L04 files, or of the toy views."""
    if args.scope == TOY:
        return toy_setup()
    stages, opened = check_parent(args), out.reopen(l04_args(args))
    l12._match("NORM.json of the CAL seal", opened.norm_sha256, PINNED[NORM])
    transforms = {(row["input"], row["arm"]): row["transform_sha256"]
                  for row in opened.norm["transforms"]}
    return Setup(
        opened.source, {ic.TRUE: opened.centers[ic.TRUE]},
        {track: out.track_fit(opened.fits, track)[0] for track in TRACKS},
        {track: opened.cuts[(*track, pc.PLUS)] for track in TRACKS},
        opened.norm["states"], {track: transforms[track] for track in TRACKS}, stages)


def load_views(args, setup):
    """The three locked views, in their recorded states or as toys."""
    if args.scope == TOY:
        return toy_views()
    views = out.load_views(l04_args(args), setup.stages, setup.states)
    return {view: views[view] for view in VIEWS}


def toy_views():
    """Two curved views that read shared and private columns, and an affine one."""
    views = cr.toy_views()
    return {JEPA: lambda rows: views[JEPA](np.roll(rows, 12, axis=1)),
            RECONSTRUCTION: views[RECONSTRUCTION], pc.PCA: views[pc.PCA]}


def toy_setup():
    """Setup of the toy world, with a NORM fit and an x1 and x2 composite of its own keys."""
    views, source, keys = toy_views(), out.make_source(WORLDS[TOY]), KEYS[TOY]
    centers = {ic.TRUE: ic.true_center(cr.SOURCE)}

    def codes(name, dose):
        """{view: (base, 1, endpoint, tick, 8) codes} of one toy role."""
        return l04.encode(views, np.concatenate(list(draw(source, keys[name], dose))), centers)

    norm, doubled = codes(NORM, DOSES[CLEAN]), Dose(r0.PRIVATE_SCALE, 0.0)
    fits = {(view, arm): ic.fit_arm(arm, norm[view][:, 0], role=NORM) for view, arm in TRACKS}
    cal = {CLEAN: codes(FREEZE, DOSES[CLEAN]), PRIVATE_SCALE_X2: codes(FREEZE, doubled)}
    frozen = {(view, arm): pc.calibrate(
        {name: cr.maxima(arm, fit, part[view], CENTERS) for name, part in cal.items()},
        np.arange(keys[FREEZE].n_base))[pc.PLUS] for (view, arm), fit in fits.items()}
    return Setup(source, centers, fits, frozen, dict.fromkeys(VIEWS, TOY),
                 {track: b02.transform_sha256(fit, b02.DIAGONAL) for track, fit in fits.items()})


def draw(source, key, dose):
    """Yield (base, 1, 375, 64) rows of the generated orientation, its target before its dose."""
    scales, stop = pa.marginal_scales(source.world), key.first + key.n_base
    for start in range(key.first, stop, cr.BLOCK):
        bases = range(start, min(start + cr.BLOCK, stop))
        paths = np.stack([out.episode(source, base) if key.role == ALT else d0.sample_rows(
            source.world, key.role, TICKS, replicate=base) for base in bases])
        yield stress(paths, dose, scales)[:, None]


def streamed(source, key, dose, found):
    """Yield the blocks of draw, and put the digests of all rows and of the prefix into found."""
    streams = {name: b01._stream_digest((key.n_base, 1, ticks, OBS_DIM))
               for name, ticks in out.DIGESTED.items()}
    for rows in draw(source, key, dose):
        for name, ticks in out.DIGESTED.items():
            streams[name].update(rows[:, :, :ticks].tobytes())
        yield rows
    found.update({name: stream.hexdigest() for name, stream in streams.items()})


def identity(scope, stage, condition, source):
    """Every recorded field of one cohort that is fixed before its rows are drawn."""
    key, episode = KEYS[scope][stage], l04.EPISODE if stage == ALT else None
    return b03._plain({
        "stage": stage, "condition": condition, **DOSES[condition]._asdict(),
        "path_role": episode.name if episode else out.NULL_PATH, "signs": b01.SIGNS[:1],
        "centers": CENTERS,
        "generator": {"seed": e0.SEED, "world_id": source.world.world_id, **key._asdict()},
        "target": MEAN if episode else risk.NO_TARGET, "kl_alt_null": b01.KL if episode else None,
        "target_sha256": risk._json_sha256(asdict(source.target)) if episode else None,
        "target_first_tick": episode.first if episode else None,
        "target_last_tick": episode.last if episode else None})


def folder(args, stage, condition):
    """Private directory of the codes of one cohort."""
    return args.private_root / f"{stage}-{condition}".lower()


def encode_role(args, stage, setup, views):
    """(codes as open_codes gives them, {condition: record}) of one freshly drawn role."""
    args.private_root.mkdir(mode=0o700, exist_ok=True)
    (args.private_root / ".gitignore").write_text("*\n")
    key, cohorts = KEYS[args.scope][stage], {}
    shape = key.n_base, 1, 1 + len(CENTERS), TICKS, b01.WIDTH
    for condition, dose in DOSES.items():
        output, done, measured = folder(args, stage, condition), 0, {}
        output.mkdir(mode=0o700)
        arrays = {view: np.lib.format.open_memmap(
            output / f"{view}.npy", mode="w+", dtype=np.float64, shape=shape) for view in VIEWS}
        for rows in streamed(setup.source, key, dose, measured):
            for view, codes in l04.encode(views, rows, setup.centers).items():
                arrays[view][done:done + len(rows)] = codes
            done += len(rows)
        for array in arrays.values():
            array.flush()
        cohorts[condition] = {
            **identity(args.scope, stage, condition, setup.source), **measured,
            "codes_sha256": {view: array_sha256(array) for view, array in arrays.items()}}
    return open_codes(args, stage, setup, cohorts), cohorts


def check_cohorts(args, stage, setup, cohorts):
    """Raise unless a record holds every dose of one role on the same rows before tick 126."""
    l12._match(f"{stage} conditions", list(cohorts), list(CONDITIONS))
    for condition, record in cohorts.items():
        for name, value in identity(args.scope, stage, condition, setup.source).items():
            l12._match(f"{stage} {condition} {name}", record.get(name), value)
        l12._match(f"{stage} {condition} views", list(record["codes_sha256"]), list(VIEWS))
    for name, expected in (("prefix_sha256", 1), ("input_sha256", len(CONDITIONS))):
        found = len({record[name] for record in cohorts.values()})
        l12._match(f"number of distinct {stage} {name}", found, expected)


def open_codes(args, stage, setup, cohorts):
    """{condition: {view: read-only codes}} of one recorded role, with equal digests and prefix."""
    check_cohorts(args, stage, setup, cohorts)
    codes = {condition: {} for condition in CONDITIONS}
    for condition, view in product(CONDITIONS, VIEWS):
        path = folder(args, stage, condition) / f"{view}.npy"
        found = np.load(path, mmap_mode="r", allow_pickle=False)
        l12._match(f"{stage} {condition} {view} codes_sha256", array_sha256(found),
                   cohorts[condition]["codes_sha256"][view])
        early = [part[..., :ONSET, :] for part in (found, codes[CLEAN].get(view, found))]
        l12._match(f"{stage} {condition} {view} prefix", np.array_equal(*early), True)
        codes[condition][view] = found
    return codes


def calibrate(setup, codes):
    """{(condition, input, arm): matched Threshold}, from one maximum per base and condition."""
    cuts = {}
    for (condition, part), (view, arm) in product(codes.items(), TRACKS):
        values = cr.maxima(arm, setup.fits[view, arm], part[view], CENTERS)[:, 0]
        boundary = audit_metrics.rank_boundary(values, pc.ALPHA)[0]
        usable = bool(boundary > 0.0 and values.min() < values.max())
        l12._match(f"{condition} {view} {arm} usable cutoff", usable, True)
        cuts[condition, view, arm] = cr.threshold({condition: boundary}, len(values))
    return cuts


def cut_rows(cuts):
    """Seal rows of the matched cutoffs."""
    return b03._plain([
        {"condition": condition, "input": view, "arm": arm, "policy": MATCHED,
         "cutoff_access": POLICIES[MATCHED], "cut": asdict(cut)}
        for (condition, view, arm), cut in cuts.items()])


def links(args, stage):
    """Approved file digests that a stage depends on."""
    names = "DESIGN", *STAGES[:STAGES.index(stage)]
    return {name: getattr(args, name) for name in (f"{part.lower()}_sha256" for part in names)}


def check_closed(args, stage):
    """Raise if any file of this stage or of a later one exists, private or published."""
    found = [path.name for name in STAGES[STAGES.index(stage):] for path in (
        *args.private_root.glob(f"{name.lower()}*"), *args.results.glob(f"{name}*"))]
    l12._match("files of a stage that must still be closed", found, [])


def read_record(args, stage, setup):
    """Approved record of one stage, if it names this scope, its predecessors and its cohorts."""
    approved = getattr(args, f"{stage.lower()}_sha256")
    record = json.loads(co.read_exact(
        f"approved {stage}.json", args.results / f"{stage}.json", approved))
    expected = {"schema": SCHEMA, "stage": stage, "scope": args.scope, "links": links(args, stage)}
    for name, value in expected.items():
        l12._match(f"{stage}.json {name}", record.get(name), value)
    check_cohorts(args, stage, setup, record["cohorts"])
    return record


def read_cuts(args, setup):
    """{(policy, condition, input, arm): Threshold} of the frozen and the matched cutoffs."""
    rows, n_base = read_record(args, CAL, setup)["cuts"], KEYS[args.scope][CAL].n_base
    own = {(row["condition"], row["input"], row["arm"]): cr.threshold(
        row["cut"]["stratum_boundaries"], n_base) for row in rows}
    places = [(condition, *track) for condition, track in product(CONDITIONS, TRACKS)]
    l12._match("matched cutoffs", list(own), places)
    l12._match("matched regimes", [list(cut.stratum_boundaries) for cut in own.values()],
               [[condition] for condition, _, _ in places])
    l03r._agree("sealed matched cutoffs", rows, cut_rows(own))
    return {**{(TRANSPORTED, *place): setup.frozen[place[1:]] for place in places},
            **{(MATCHED, *place): cut for place, cut in own.items()}}


def first_hits(codes, setup, cuts, read=monitor.first_alarms):
    """{(condition, input, arm): (base, 2, policy) first strict crossings}.

    Column 0 is the generated orientation. Column 1 is its reflection, the witness of symmetry.
    """
    hits = {}
    for (condition, part), (view, arm) in product(codes.items(), TRACKS):
        own = [cuts[policy, condition, view, arm] for policy in POLICIES]
        both = np.concatenate([part[view], part[view][:, :, ::-1]], axis=1)
        hits[condition, view, arm] = co.scan(
            arm, setup.fits[view, arm], both, CENTERS, own, read)
    return hits


def check_first_hits(stage, hits):
    """Raise unless hits are silent, causal and odd where they must be.

    No path alarms before tick 65, a transported hit before tick 126 is the same at every dose,
    and an odd code alarms at the same tick on a path and on its reflection.
    """
    for view, arm in TRACKS:
        parts = [hits[condition, view, arm] for condition in CONDITIONS]
        early = [np.where((part > 0) & (part <= ONSET), part, monitor.NO_ALARM)[:, :, 0]
                 for part in parts]
        checks = {
            "silent": all(((part <= 0) | (part >= monitor.FIRST_TICK)).all() for part in parts),
            "causal": all(np.array_equal(part, early[0]) for part in early),
            "odd": arm == l04.RAW or all(
                np.array_equal(part[:, 0], part[:, 1]) for part in parts)}
        l12._match(f"{stage} {view} {arm} first hits", checks, dict.fromkeys(checks, True))


def at(hits, cell):
    """(base, 2) first hits of one cell."""
    policy, condition, track = cell
    return hits[(condition, *track)][:, :, list(POLICIES).index(policy)]


def risk_fields(part):
    """Attained HOLD risk of the generated orientation, its Wilson interval and its state."""
    found = l03r.null_risk(pc.PLUS, part)
    if found["attained_risk"] is None:
        return {**found, "risk_lo95": None, "risk_hi95": None, "risk_state": risk.WITHHELD}
    n_base, n_alarm, square = len(part), found["risk_n_alarm_base"], co.Z95 ** 2
    middle = (n_alarm + square / 2.0) / (n_base + square)
    half = co.Z95 * math.sqrt(
        n_alarm * (n_base - n_alarm) / n_base + square / 4.0) / (n_base + square)
    low, high = middle - half, middle + half
    state = ("ABOVE_ALPHA" if low > pc.ALPHA else "BELOW_ALPHA" if high < pc.ALPHA
             else "NOT_RESOLVED")
    return {**found, "risk_lo95": low, "risk_hi95": high, "risk_state": state}


def attained(hits):
    """{cell: risk_fields} of the HOLD first hits."""
    return {cell: risk_fields(at(hits, cell)) for cell in CELLS}


def build_table(args, role, setup, cuts, cohorts, hits, risks, code_commit):
    """ARM rows of every cell, then every CONTRAST row; no row is filtered."""
    key = KEYS[args.scope][role]
    shared = {
        "schema": SCHEMA, "scope": args.scope, **links(args, role), "code_commit": code_commit,
        "cell": LINEAR_SHARED, "seed": e0.SEED, "world_id": WORLDS[args.scope],
        "init_id": l04.INIT_ID, **l12.HORIZON, "detector": out.COMPARISON["detector"],
        "windows": " ".join(map(str, out.COMPARISON["windows"])), "alpha": pc.ALPHA,
        "crossing": out.COMPARISON["crossing"], "clock_restart": "NONE",
        "event_times_used_by": "OUTCOME_SCORING_ONLY", "independent_unit": risk.BASE,
        "interval_scope": INTERVALS, "operational_finalist": risk.NO_TARGET,
        "risk_equivalence": risk.NOT_ESTABLISHED, "anytime_validity": risk.NOT_ESTABLISHED,
        "role": role, "generator_role": key.role, "first_replicate": key.first,
        "n_base": key.n_base, "endpoint": pc.PLUS, "reading": pr.READINGS[role, pc.PLUS],
        "nuisance_first_tick": ONSET + 1}
    names = "target", "kl_alt_null", "target_first_tick", "target_last_tick"
    shared.update({name: cohorts[CLEAN][name] for name in names})

    def side(cell):
        """Dose, method, truth access, cutoff and attained HOLD risk of one cell."""
        policy, condition, (view, arm) = cell
        cut, dose, cohort = cuts[policy, condition, view, arm], DOSES[condition], cohorts[condition]
        (arm_role, access), center = l04.ARMS[arm], ic.ARMS[arm]
        return {
            "policy": policy, "cutoff_access": POLICIES[policy], "condition": condition,
            "private_scale": dose.scale, "skew_coefficient": dose.coefficient,
            **{f"stressed_{name}": value for name, value in moments(dose).items()},
            "input_sha256": cohort["input_sha256"], "prefix_sha256": cohort["prefix_sha256"],
            "input": view, "width": b01.WIDTH, "control": e0.CONTROLS[view][0], "arm": arm,
            "arm_role": arm_role, "access": access, "input_center": center.center or risk.NO_TARGET,
            "latent_center": center.latent, "encoder_passes": 1 if center.center is None else 2,
            "state_sha256": setup.states[view], "transform_sha256": setup.transforms[view, arm],
            "codes_sha256": cohort["codes_sha256"][view], "boundary": cut.boundary,
            "binding_strata": " ".join(cut.binding), "rank_level": cut.rank_level,
            "n_cal": cut.n_base, **risks[cell]}

    rows = [{**shared, "record": r0.ARM, **side(cell), **out.arm_reading(role, pc.PLUS, part),
             WITNESS: int((part[:, 0] != part[:, 1]).sum())}
            for cell in CELLS for part in [at(hits, cell)]]
    values = {cell: out.base_values(role, pc.PLUS, at(hits, cell)) for cell in CELLS}
    for family, left, right in CONTRASTS:
        row = {**shared, "record": r0.CONTRAST, "family": family, **side(left),
               **{f"reference_{name}": value for name, value in side(right).items()}}
        rows.extend({
            **row, "metric": metric, "delta_favoring_first": out.FAVORING[metric],
            **b03.contrast(b03.ALARM_ANY if metric == r0.ALARM else metric,
                           values[left][metric], values[right][metric])}
            for metric in out.METRICS[role])
    return pd.DataFrame(rows)


def check_direct(role, hits, table):
    """Raise unless every mean, delay and paired difference follows from a loop over the bases."""
    rows, means = iter(table.to_dict("records")), {}
    for cell in CELLS:
        row, (values, delay) = next(rows), out.direct_values(role, pc.PLUS, at(hits, cell))
        means[cell] = {name: math.fsum(part) / len(part) for name, part in values.items()}
        expected = {out.READ[name]: value for name, value in means[cell].items()}
        expected.update({"mean_delay": delay} if role == ALT else {})
        for name, value in expected.items():
            l12._match(f"direct {role} {cell} {name} agreement",
                       co.agree(row.get(name), value), True)
    for (family, left, right), metric in product(CONTRASTS, out.METRICS[role]):
        row, delta = next(rows), means[left][metric] - means[right][metric]
        found = row["family"], row["metric"], co.agree(row.get("delta"), delta)
        l12._match(f"direct {role} {left} minus {right} {metric}", found, (family, metric, True))
    l12._match("rows after the last contrast", next(rows, None), None)


def hits_file(args, stage):
    """Private first hits of one role."""
    return args.private_root / f"{stage.lower()}_hits.npz"


def table_sha256(table):
    """Digest of a table as the publisher writes it."""
    with tempfile.TemporaryDirectory() as root:
        return e0.publish(table, Path(root) / "table.csv")


def read_role(args, stage, setup, cuts, risks=None):
    """(record, risks) of a published role, if its table follows from its private first hits."""
    record = read_record(args, stage, setup)
    with np.load(hits_file(args, stage), allow_pickle=False) as file:
        hits = {tuple(name.split("/")): file[name] for name in file.files}
    l12._match(f"{stage} first_hits_sha256", co.hits_sha256(hits), record["first_hits_sha256"])
    co.read_exact(f"{stage}.csv", args.results / f"{stage}.csv", record["csv_sha256"])
    risks = risks or attained(hits)
    table = build_table(args, stage, setup, cuts, record["cohorts"], hits, risks,
                        record["code_commit"])
    check_direct(stage, hits, table)
    l12._match(f"{stage}.csv rebuilt from the first hits", table_sha256(table),
               record["csv_sha256"])
    return record, risks


def write_record(args, stage, **fields):
    """Publish the JSON record of one stage once and return the digest that approval must quote."""
    output = args.results / f"{stage}.json"
    profile = {"seconds": round(time.perf_counter() - args.started, 2),
               "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        profile["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "stage": stage, "scope": args.scope, "links": links(args, stage),
        "code_commit": args.code_commit, "versions": out.versions(), **fields,
        "profile": profile}), output)
    digest = e0._sha256(output.read_bytes())
    print(f"{args.scope} {output.name} sha256={digest}", flush=True)
    return digest


def run_stage(args, stage):
    """Open one role after every gate, publish its aggregates and return its record digest."""
    args.started = time.perf_counter()
    check_closed(args, stage)
    read_design(args)
    setup = prepare(args)
    cuts = None if stage == CAL else read_cuts(args, setup)
    risks = read_role(args, HOLD, setup, cuts)[1] if stage == ALT else None
    codes, cohorts = encode_role(args, stage, setup, load_views(args, setup))
    if stage == CAL:
        rows = cut_rows(calibrate(setup, codes))
        return write_record(args, stage, cohorts=cohorts, cuts=rows)
    hits = first_hits(codes, setup, cuts)
    check_first_hits(stage, hits)
    table = build_table(args, stage, setup, cuts, cohorts, hits, risks or attained(hits),
                        args.code_commit)
    check_direct(stage, hits, table)
    co.save_hits(hits, hits_file(args, stage))
    digest = e0.publish(table, args.results / f"{stage}.csv")
    return write_record(args, stage, cohorts=cohorts, rows=len(table), csv_sha256=digest,
                        first_hits_sha256=co.hits_sha256(hits))


def replay_codes(args, stage, setup, cohorts):
    """Private codes of one role whose raw rows, drawn again, have the recorded digests."""
    for condition, dose in DOSES.items():
        found = {}
        for _ in streamed(setup.source, KEYS[args.scope][stage], dose, found):
            pass
        expected = {name: cohorts[condition][name] for name in out.DIGESTED}
        l12._match(f"{stage} {condition} raw rows", found, expected)
    return open_codes(args, stage, setup, cohorts)


def run_replay(args):
    """Score the private codes of CAL and of every role whose digest is given again."""
    read_design(args)
    setup = prepare(args)
    cuts, sealed, risks = read_cuts(args, setup), read_record(args, CAL, setup), None
    codes = replay_codes(args, CAL, setup, sealed["cohorts"])
    l03r._agree("replayed matched cutoffs", cut_rows(calibrate(setup, codes)), sealed["cuts"])
    print(f"{args.scope} {CAL} replayed cutoffs={len(sealed['cuts'])}")
    for stage in (HOLD, ALT):
        if getattr(args, f"{stage.lower()}_sha256") is None:
            return
        record, risks = read_role(args, stage, setup, cuts, risks)
        codes = replay_codes(args, stage, setup, record["cohorts"])
        again = co.hits_sha256(first_hits(codes, setup, cuts, co.direct_alarms))
        l12._match(f"{stage} replayed first hits", again, record["first_hits_sha256"])
        print(f"{args.scope} {stage} replayed rows={record['rows']}")


def run_toy(root, code_commit):
    """(options, {stage: profile}) of every toy stage and the replay, in an empty directory."""
    args = argparse.Namespace(
        scope=TOY, results=root / "results", private_root=root / "private", device="cpu",
        code_commit=code_commit, cal_sha256=None, hold_sha256=None, alt_sha256=None)
    args.results.mkdir()
    args.design_sha256, profiles = write_design(args.results), {}
    for stage in STAGES:
        setattr(args, f"{stage.lower()}_sha256", run_stage(args, stage))
        record = json.loads((args.results / f"{stage}.json").read_bytes())
        profiles[stage] = record["profile"]
    run_replay(args)
    return args, profiles


def run_smoke(args):
    """Publish that the toy run passed; its tables are dropped and are no evidence."""
    e0._check_new(args.output)
    with tempfile.TemporaryDirectory(prefix="f28-l11-") as root:
        own, profiles = run_toy(Path(root), args.code_commit)
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "stage": "SMOKE", "scope": TOY, "design_sha256": own.design_sha256,
        "code_commit": args.code_commit, "versions": out.versions(), "world_id": WORLDS[TOY],
        "roles": {name: key._asdict() for name, key in KEYS[TOY].items()},
        "checks": "ALL_STAGES_AND_THE_REPLAY_PASSED", "outcomes": "DROPPED_NOT_EVIDENCE",
        "profiles": profiles}), args.output)
    print(f"{args.output.name} sha256={e0._sha256(args.output.read_bytes())}")


def _parser():
    """Command line of all stages."""
    parser = argparse.ArgumentParser(description="F28-L11 nuisance dose and skewness map of W121")
    stages = parser.add_subparsers(dest="stage", required=True)
    digests = {"design": (), "smoke": (), "cal": ("design",), "hold": ("design", "cal"),
               "alt": ("design", "cal", "hold"), "replay": ("design", "cal")}
    for stage, needed in digests.items():
        options, paths = stages.add_parser(stage), {}
        options.set_defaults(scope=PRODUCTION, device="cpu", l04_private_root=None,
                             checkpoint_dir=None, cal_sha256=None, hold_sha256=None,
                             alt_sha256=None)
        if stage == "smoke":
            paths["output"] = "new JSON record of the toy run"
        else:
            paths.update({"l04-published": "published F28-L04 directory of DESIGN.json and w121",
                          "results": "directory of the F28-L11 records"})
        if needed:
            paths.update({"l04-private-root": "private F28-L04 directory of w121/norm-clean",
                          "private-root": "local directory of the new codes and first hits"})
        if needed and stage != "replay":
            paths["checkpoint-dir"] = "private directory of the fitted W121 states"
            options.add_argument("--device", required=True, help="cuda:0")
        if stage not in ("design", "replay"):
            options.add_argument("--code-commit", type=b01._commit, required=True,
                                 help="full SHA-1 of the checkout that runs this module")
        for name, text in paths.items():
            options.add_argument(f"--{name}", type=Path, required=True, help=text)
        for name in (*needed, *(("hold", "alt") if stage == "replay" else ())):
            options.add_argument(f"--{name}-sha256", type=pc._digest, required=name in needed,
                                 help="approved file SHA-256 of its JSON record")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.stage == "smoke":
        run_smoke(args)
        return 0
    if args.stage == "design":
        check_parent(args)
        args.results.mkdir(exist_ok=True)
        print(f"DESIGN.json sha256={write_design(args.results)}")
        return 0
    private = args.private_root.resolve()
    for path in (args.results.resolve(), args.l04_private_root.resolve()):
        if path in (private, *private.parents):
            parser.error("--private-root must be outside --results and the F28-L04 root")
    if args.alt_sha256 and not args.hold_sha256:
        parser.error("--alt-sha256 needs --hold-sha256")
    if args.stage == "replay":
        run_replay(args)
    else:
        run_stage(args, args.stage.upper())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""F28-L13-K: bounded lagged RMS by odd projection, twelve frozen pipelines on world 101.

CLI: python -m experiments.dec28_l4_f28_l13 STAGE [...]
    design  --results DIR: DESIGN.json, on the CPU; no row is drawn
    smoke   --output JSON --code-commit SHA: all stages on toy views in a toy world, on the CPU
    fit     RUN: FIT.json, the RMS padding, the NORM transforms and the DEV checks
    cal     RUN --fit-sha256 HEX: CAL.json, one composite cutoff or a status per pipeline
    hold    RUN --fit-sha256 HEX --cal-sha256 HEX: HOLD.csv and HOLD.json
    alt     the options of hold with --hold-sha256 HEX: ALT.csv, ALT_SIGNAL.csv and ALT.json
RUN is --results DIR --private-root DIR --source-csv CSV --checkpoint-dir DIR --device cuda:0
--code-commit SHA --design-sha256 HEX. A digest is the approved file SHA-256 of a JSON record.
Exit status is 0 for a complete stage. Any mismatch raises. Nothing is trained, selected or
overwritten. The JSON record is written last, so a stage without it is incomplete.

Pipelines: the frozen JEPA8, RECONSTRUCTION8 and PCA8, each with RMS OFF or ON before the encoder
and a RAW or ODD code after it. ODD is (g(x) - g(-x)) / 2 and costs a second encoder pass.

RMS: with the true center c = 0, the independent FIT mean square s^2 of each raw column and
v = (x - c) / s, the divisor r[t] is sqrt(max(mean of v^2 over the 32 earlier rows, 1e-6)). Rows
before the path count as v^2 = 1. The encoder gets c + (x[t] - c) / r[t], so the gain 1 / r[t] is
one at the FIT scale, the units stay physical and the frozen encoder normalizer still applies.
r[t] never reads row t. As r is even in x about c, the RMS step commutes with the reflection.

Access: the center zero is the true generator mean, a privilege of every pipeline but RAW without
RMS, which subtracts its NORM mean code. No pipeline reads the condition, onset, offset or shift.

Cohorts: every role draws each raw base once. CLEAN, PRIVATE_SCALE_X2, both RMS settings and both
codes share it. The nuisance and the location episode start together at tick 126, and the episode
ends with tick 189. NORM has CLEAN paths of sign +1 only, while the F28-L03 NORM held both signs.

Cutoffs: each pipeline has its own NORM transform and one composite CAL cutoff, the larger of its
two strict rank cutoffs. A pipeline that NORM or CAL cannot use keeps its status, is never opened
later, and withholds only the contrasts that need it.

Reading: INTERACTION is (ON_ODD - ON_RAW) - (OFF_ODD - OFF_RAW), paired by base. It is a fixed
operational quantity at four attained risks that nothing matches, and no causal effect of scale.
PCA8 is affine, so its ODD and RAW codes differ by the NORM mean alone. ALT_SIGNAL.csv compares
raw ALT rows with their null twins: under RMS the difference also has rescaled noise, and it
lasts for up to 32 ticks after the offset. Intervals condition on one world, the fits and CAL.
"""
import argparse
import json
import re
import resource
import tempfile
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
from experiments import dec26_l4_temp as temp
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03 as b03
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec27_l4_parity_control as pc
from experiments import dec27_l4_parity_outcomes as pr
from experiments import dec28_l4_center_outcomes as co
from experiments import dec28_l4_center_risk as cr
from experiments import dec28_l4_f28_l03_outcomes as l03r
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.jepa_cond import audit_metrics
from experiments.masked_night_data import ALT, CAL, DIAG, HOLD, MEAN, NORM, OBS_DIM, ONSET, TICKS
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION, array_sha256
from experiments.masked_night_train import COMPLETE
from jepadrift.stats.intervals import wilson

SCHEMA, DESIGN = "F28_L13_V1", "BOUNDED_LAGGED_RMS_BY_ODD_PROJECTION"
SNAPSHOT = "31bdc861a5c47e203be606351b7d2ecd672d0b47"
# Published F28-L03 outcome files that fix the encoders, the target and the protocol.
PARENT_DIR = Path(__file__).resolve().parents[1] / "results" / "dec28_l4_f28_l03_outcomes"
PARENT = {
    "CAL.json": "6d720ec18f50bb121144472a5618c1c599cc53c3be9da84abfa865df85d88a5c",
    "HOLD.json": "7a212b0839930065d4354e99839ec490f12549c7ac984bc734c9eca99a91aaa3",
    "HOLD.csv": "c8a5b87bd30a569a39343b667972fe31bebf93e9feb747a8f9674a3187f11b3b",
    "ALT.json": "c0b0991d2bdd6e6312a775cb4283bac9d25804a8ec360d6ee5ef82c193e1e35a",
    "ALT.csv": "8e6ddd830eec6be88df4eb01439622ad04a87f98213286d9bd73454c73ffd5a1"}
PEER = {
    "commit": "f4f65f75195ac8de16e1857c2dfad40dc007c518",
    "path": "experiments/pca_scale_invariant.py", "function": "rolling_rms_rows",
    "sha256": "0105347b2294db9d326d86edcac86fa96601cc2f203c8cd2a81cfa77cd88278b",
    "same": ["32_STRICTLY_EARLIER_ROWS", "FIT_MEAN_SQUARE_PADDING", "MEAN_SQUARE_FLOOR_1E-6"],
    "different": [
        "RAW_64_COLUMNS_OF_A_FROZEN_ENCODER_INPUT_NOT_A_K20_FRAME",
        "DIVISOR_RELATIVE_TO_THE_FIT_SCALE_SO_UNITS_STAY_PHYSICAL",
        "PRIVILEGED_ZERO_CENTER_NOT_A_FIT_MEAN", "CROSSED_WITH_ODD_CODES_NOT_WITH_SCHUR",
        "SIGN_PLUS_ONE_ONLY", "LOSS_CAP_125_NOT_THE_EPISODE_LENGTH",
        "COMPOSITE_OF_CLEAN_AND_PRIVATE_SCALE_X2"]}
PRODUCTION, TOY = "W101_PRODUCTION", "TOY_SMOKE"
WORLDS = {PRODUCTION: b01.UNIT.world_id, TOY: e0.SMOKE.world_id}
FIT, RMS_FIT, DEV, SIGNAL, SMOKE = "FIT", "RMS_FIT", "DEV", "ALT_SIGNAL", "SMOKE"
STAGES = (FIT, CAL, HOLD, ALT)
BAND, LITERAL = range(8700000, 8800000), re.compile(r"(?<![\w.])87\d{2}_?\d{3}(?!\w)")
KEYS = {
    PRODUCTION: {
        RMS_FIT: b01.Key(DIAG, 8701000, 1), NORM: b01.Key(NORM, 8702000, 32),
        DEV: b01.Key(DIAG, 8703000, 4), CAL: b01.Key(CAL, 8710000, 512),
        HOLD: b01.Key(HOLD, 8720000, 1024), ALT: b01.Key(ALT, 8730000, 128)},
    TOY: {
        RMS_FIT: b01.Key(DIAG, 8790000, 1), NORM: b01.Key(DIAG, 8791000, 4),
        DEV: b01.Key(DIAG, 8792000, 2), CAL: b01.Key(DIAG, 8793000, 40),
        HOLD: b01.Key(DIAG, 8794000, 8), ALT: b01.Key(ALT, 8795000, 4)}}
RMS_WINDOW, RMS_FLOOR, RMS_FIT_ROWS = 32, 1e-6, 4096
OFF, ON = RMS = ("RMS_OFF", "RMS_ON")
RAW, ODD = ODDNESS = ("RAW", "ODD")
CODE_ARM, PASSES = {RAW: "RAW", ODD: "ODD_KNOWN"}, {RAW: 1, ODD: 2}
VIEWS, CENTER = (JEPA, RECONSTRUCTION, risk.PCA), ic.true_center(cr.SOURCE)
CASE = b15.Case("EPISODE_126_64", ONSET + 1, 64)
INTERACTION = "RMS_BY_ODD_INTERACTION"
# (RMS, oddness) cells added and subtracted within one base, view and condition.
CONTRASTS = {
    "ODD_MINUS_RAW_AT_RMS_OFF": (((OFF, ODD),), ((OFF, RAW),)),
    "ODD_MINUS_RAW_AT_RMS_ON": (((ON, ODD),), ((ON, RAW),)),
    "RMS_ON_MINUS_OFF_AT_RAW": (((ON, RAW),), ((OFF, RAW),)),
    "RMS_ON_MINUS_OFF_AT_ODD": (((ON, ODD),), ((OFF, ODD),)),
    INTERACTION: (((ON, ODD), (OFF, RAW)), ((ON, RAW), (OFF, ODD)))}
METRICS = {HOLD: (r0.ALARM,), ALT: (f28.USEFUL_LOSS, b15.BEFORE_OFFSET, r0.PREALARM)}
PHASES = {
    "EPISODE": (CASE.first, CASE.last), "FIRST_32": (CASE.first, CASE.first + 31),
    "LAST_32": (CASE.last - 31, CASE.last), "AFTER_OFFSET_32": (CASE.last + 1, CASE.last + 32)}
SIGNALS = ("delivered_norm", "scaled_shift_norm", "aligned_fraction")
READING = "FIXED_OPERATIONAL_INTERACTION_AT_ATTAINED_RISKS_NOT_MATCHED_NOT_CAUSAL"
SHARED = (
    "schema", "scope", "design_sha256", "fit_sha256", "cal_sha256", "hold_sha256", "code_commit",
    "seed", "world_id", *f28.CLOCK, "loss_cap", "nuisance_first_tick", "detector", "windows",
    "alpha", "crossing", "endpoint", "reading", "risk_equivalence", "anytime_validity", "role",
    "generator_role", "first_replicate", "n_base", "case", "target_first_tick",
    "target_last_tick", "n_changed")
SIDE = ("view", "width", "rms", "oddness", "center_access", "encoder_passes", "rms_rows",
        "rms_state_values", "mean_rows", "variance_rows", "state_sha256", "transform_sha256",
        "cal_status", "boundary", "stratum_boundary", "binding_strata", "rank_level", "n_cal")
RISK = ("risk_role", "risk_status", *l03r.COUNTS, "attained_risk", "risk_lo95", "risk_hi95")
CORNERS = tuple((rms, oddness, f"{rms[4:]}_{oddness}".lower())
                for rms, oddness in product(RMS, ODDNESS))
CORNER = ("cal_status", "boundary", *RISK[1:])
ENDS = ("", "_se", "_lo95", "_hi95")
OUTCOME = (
    *(f"n_{part}_pos" for part in (*b15.PARTS, "full_horizon")), "n_delay_base", "mean_delay",
    *(f"{name}{end}" for name, end in product(
        ("useful_loss", *(name for _, name in b15.METRICS.values())), ENDS)))
PAIRED = ("contrast", "metric", "n_pairs", "delta", "se", "lo95", "hi95", "discordant_up",
          "discordant_down", "interval", *(
              f"{label}_{name}" for (_, _, label), name in product(CORNERS, CORNER)))
COLUMNS = {
    **{stage: (*SHARED, "record", "status", "condition", "input_sha256", *SIDE, *RISK, *found,
               *PAIRED) for stage, found in ((HOLD, ()), (ALT, OUTCOME))},
    SIGNAL: (*SHARED, "status", "condition", "rms", "phase", "phase_first_tick",
             "phase_last_tick", "applied_norm", "delivered_over_applied",
             *(f"{name}{end}" for name, end in product(SIGNALS, ENDS)))}


class Arm(NamedTuple):
    """One pipeline: frozen view, RMS setting and code."""
    view: str
    rms: str
    oddness: str


class Study(NamedTuple):
    """Verified encoders, RMS padding, {Arm: Fit, or None if constant in NORM} and identity."""
    source: b15.Source
    views: dict
    mean_square: np.ndarray
    fits: dict
    identity: dict


ARMS = tuple(Arm(*cell) for cell in product(VIEWS, RMS, ODDNESS))


def check_keys():
    """Raise unless all roles are disjoint in the band and no other module names a key in it."""
    used = [base for keys in KEYS.values() for key in keys.values()
            for base in range(key.first, key.first + key.n_base)]
    l12._match("replicates outside the band", [base for base in used if base not in BAND], [])
    l12._match("number of distinct replicates", len(set(used)), len(used))
    own, claimed = Path(__file__).resolve(), []
    for path in sorted(own.parent.rglob("*.py")):
        if path != own:
            found = LITERAL.findall(path.read_text(encoding="utf-8", errors="replace"))
            claimed += [f"{path.name} {value}" for value in found
                        if int(value.replace("_", "")) in BAND[1:]]
    l12._match("keys of other modules inside the band", claimed, [])


def read_parent():
    """{file name: content} of the published F28-L03 JSON records, once all files are exact."""
    found = {name: co.read_exact(name, PARENT_DIR / name, digest)
             for name, digest in PARENT.items()}
    return {name: json.loads(data) for name, data in found.items() if name.endswith(".json")}


def design():
    """Every choice fixed before a new row is drawn, as strict JSON."""
    check_keys()
    read_parent()
    modules = (l12, l24, risk, temp, b01, b02, b03, kernels, b15, f28, ic, pc, pr, co, cr, l03r,
               d0, monitor, r0, e0, audit_metrics)
    files = [Path(__file__), *(Path(module.__file__) for module in modules)]
    return b03._plain({
        "schema": SCHEMA, "design": DESIGN, "status": "LOCKED_BEFORE_ANY_NEW_DRAW",
        "contract": "F28-L13", "snapshot": SNAPSHOT, "parent": PARENT, "peer": PEER,
        "seed": e0.SEED, "worlds": WORLDS, "arms": ARMS, "width": b01.WIDTH,
        "center": {"value": 0.0, "kind": "TRUE_GENERATOR_MEAN", "access": ic.PRIVILEGED,
                   "used_by": ["RMS", "ODD_CODE", "ODD_NORM_TRANSFORM"],
                   "not_used_by": "RAW_CODE_WITHOUT_RMS"},
        "rms": {"window": RMS_WINDOW, "rows": "STRICTLY_EARLIER_PER_RAW_COLUMN",
                "padding": "FIT_MEAN_SQUARE_ABOUT_THE_CENTER", "fit_rows": RMS_FIT_ROWS,
                "mean_square_floor": RMS_FLOOR, "floor_unit": "FIT_MEAN_SQUARE",
                "gain": "ONE_OVER_RELATIVE_RMS_AND_ONE_AT_THE_FIT_SCALE",
                "output": "CENTER_PLUS_GAIN_TIMES_CENTERED_ROW_IN_PHYSICAL_UNITS",
                "order": "RMS_THEN_REFLECTION_THEN_FROZEN_ENCODER_NORMALIZER"},
        "encoder_passes": PASSES, "norm": "OWN_TRANSFORM_PER_PIPELINE_FROM_CLEAN_SIGN_PLUS",
        "conditions": b01.STRATA, "nuisance_first_tick": ONSET + 1, "target": MEAN,
        "kl_alt_null": b01.KL, "case": [*CASE, CASE.last], "clock": f28.CLOCK,
        "detector": kernels.DIAGONAL, "windows": kernels.WINDOWS, "endpoint": pc.PLUS,
        "alpha": pc.ALPHA, "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY",
        "cutoff": "LARGER_OF_TWO_RANK_CUTOFFS_PER_PIPELINE", "contrasts": CONTRASTS,
        "metrics": METRICS, "signals": SIGNALS, "phases": PHASES, "reading": READING,
        "invalid_paths": "WITHHELD_NEVER_CAPPED",
        "unusable_pipeline": "STATUS_KEPT_NEVER_OPENED_AND_ONLY_ITS_CONTRASTS_WITHHELD",
        "expansion": "NONE", "risk_tolerance": "NONE",
        "roles": {scope: {name: key._asdict() for name, key in keys.items()}
                  for scope, keys in KEYS.items()},
        "gates": {stage: STAGES[:place] for place, stage in enumerate(STAGES)},
        "columns": COLUMNS,
        "sources": {file.name: e0._sha256(file.read_bytes()) for file in files}})


def make_source(scope):
    """World, MEAN target and raw shift of one scope; production is the F28-L03 source."""
    world = d0.make_world(e0.SEED, WORLDS[scope])
    target = d0.make_target(world, MEAN, b01.KL)
    return b15.Source(world, target, d0.target_moments(world, target)[0])


def draw(source, key):
    """Yield (n, 375, 64) null paths of one role, a batch of bases at a time."""
    stop = key.first + key.n_base
    for start in range(key.first, stop, r0.PATH_BATCH):
        bases = range(start, min(start + r0.PATH_BATCH, stop))
        yield np.stack([
            d0.sample_pair(source.world, source.target, replicate=base)[0] if key.role == ALT
            else d0.sample_rows(source.world, key.role, TICKS, replicate=base) for base in bases])


def cohorts(stage, source, null):
    """{condition: observed rows} of one batch; ALT alone has the shift, added before the scale."""
    rows = null
    if stage == ALT:
        rows = null.copy()
        rows[:, CASE.changed] += source.shift
    return {condition: r0.apply_stratum(rows, condition, source.world.nonlinear)
            for condition in b01.STRATA}


def relative_rms(rows, mean_square, center=CENTER):
    """(n, T, 64) divisors from the 32 strictly earlier rows, relative to the FIT scale."""
    unit = (rows - center) / np.sqrt(mean_square)
    past = np.concatenate([np.ones((len(rows), RMS_WINDOW, rows.shape[2])), unit[:, :-1] ** 2],
                          axis=1)
    energy = np.lib.stride_tricks.sliding_window_view(past, RMS_WINDOW, axis=1).mean(axis=-1)
    return np.sqrt(np.maximum(energy, RMS_FLOOR))


def transform(rms, rows, mean_square, center=CENTER):
    """(encoder inputs in physical units, divisors) of (n, T, 64) rows; OFF returns the rows."""
    if rms == OFF:
        return rows, np.ones_like(rows)
    l12._match("RMS setting", rms, ON)
    divisor = relative_rms(rows, mean_square, center)
    return center + (rows - center) / divisor, divisor


def fit_mean_square(scope, source):
    """Frozen (64,) mean square about the center of the RMS_FIT rows, which no other role has."""
    key = KEYS[scope][RMS_FIT]
    rows = d0.sample_rows(source.world, key.role, RMS_FIT_ROWS, replicate=key.first)
    found = ((rows - CENTER) ** 2).mean(axis=0)
    l12._match("positive RMS FIT columns", int((found > 0.0).sum()), OBS_DIM)
    found.setflags(write=False)
    return found


def encode(view, paths, n_passes, spent=None):
    """(n, pass, T, 8) codes of x and, in a second pass, of 2c - x; spent collects seconds."""
    parts = []
    for place in range(n_passes):
        started = time.perf_counter()
        rows = ic.reflect(paths, CENTER) if place else paths
        parts.append(ic.encode({"view": view}, rows, {})["view"])
        if spent is not None:
            spent[place] += time.perf_counter() - started
    return np.concatenate(parts, axis=1)


def score(fit, oddness, codes):
    """(n, 375) diagonal Page scores of one pipeline, NaN from the first failed tick on."""
    own = ic.arm_codes(CODE_ARM[oddness], codes)
    return b03.score(kernels.DIAGONAL, fit, b02.diagonal(fit, own))


def fit_arm(oddness, codes):
    """NORM transform of one pipeline, or None if one of its code columns is constant."""
    name = CODE_ARM[oddness]
    own, rows = ic.own_codes(name, codes), ic.arm_codes(name, codes).reshape(-1, b01.WIDTH)
    floor = monitor.CONSTANT_RTOL * np.abs(own).max(axis=(0, 1, 2))
    return ic.fit_arm(name, codes, role=NORM) if (rows.std(axis=0) > floor).all() else None


def load_views(args, source):
    """({view: encoder}, {view: state digest}) with the F28-L03 lineage, or the toy views."""
    if args.scope == TOY:
        views = cr.toy_views()
        return {view: views[view] for view in VIEWS}, dict.fromkeys(VIEWS, TOY)
    parent = read_parent()
    found = l24.load_views(args.source_csv, args.checkpoint_dir, device=args.device)
    shared, identities = b01._lineage(found, source.world)
    lineage = b03._plain({"source": shared, "views": {
        view: {"array": f"{view}.npy", **fields} for view, fields in identities.items()}})
    for part, value in parent["CAL.json"]["lineage"].items():
        l12._match(f"F28-L03 {part}", lineage.get(part), value)
    l12._match("F28-L03 target sha256", risk._json_sha256(asdict(source.target)),
               parent["ALT.json"]["target_sha256"])
    return ({view: found[view] for view in VIEWS},
            {view: identities[view]["state_sha256"] for view in VIEWS})


def prepare(args):
    """Study from the verified views, the RMS FIT and the NORM role alone."""
    source = make_source(args.scope)
    views, states = load_views(args, source)
    mean_square, fits = fit_mean_square(args.scope, source), {}
    norm = np.concatenate(list(draw(source, KEYS[args.scope][NORM])))
    inputs = {rms: transform(rms, norm, mean_square)[0] for rms in RMS}
    for view, rms in product(VIEWS, RMS):
        codes = encode(views[view], inputs[rms], max(PASSES.values()))
        for oddness in ODDNESS:
            fits[Arm(view, rms, oddness)] = fit_arm(oddness, codes)
    return Study(source, views, mean_square, fits, b03._plain({
        "versions": {"torch": str(torch.__version__), "numpy": np.__version__},
        "states": states, "shift_norm": float(np.linalg.norm(source.shift)),
        "rms_fit": {"mean_square_sha256": array_sha256(mean_square),
                    "smallest": float(mean_square.min()), "largest": float(mean_square.max())},
        "norm_sha256": array_sha256(norm),
        "transforms": [[*arm, r0.NORM_CONSTANT if fit is None else COMPLETE,
                        fit and b02.transform_sha256(fit, b02.DIAGONAL)]
                       for arm, fit in fits.items()]}))


def dev_checks(args, study):
    """Checked rows of every RMS setting and pipeline on DEV null paths; a failed check raises."""
    null, rows = np.concatenate(list(draw(study.source, KEYS[args.scope][DEV]))), []
    for (condition, paths), rms in product(cohorts(DEV, study.source, null).items(), RMS):
        later = paths.copy()
        later[:, ONSET:] = 1.0 - 2.0 * later[:, ONSET:]
        (plain, divisor), (changed, other), (mirror, same) = (
            transform(rms, part, study.mean_square)
            for part in (paths, later, ic.reflect(paths, CENTER)))
        gap = np.abs((plain - CENTER) * divisor - (paths - CENTER)).max()
        place = {"condition": condition, "rms": rms}
        checks = {
            "strictly_lagged": np.array_equal(divisor[:, :ONSET + 1], other[:, :ONSET + 1]),
            "fit_padding": bool((divisor[:, 0] == 1.0).all()),
            "physical_units": bool(gap <= 1e-12 * np.abs(paths).max()),
            "commutes_with_reflection": np.array_equal(mirror, ic.reflect(plain, CENTER))
            and np.array_equal(divisor, same)}
        l12._match(f"{condition} {rms} checks", checks, dict.fromkeys(checks, True))
        rows.append({**place, **checks, "median_divisor_after_onset": float(
            np.median(divisor[:, ONSET + RMS_WINDOW:]))})
        for view in VIEWS:
            codes, again, mirrored = (
                encode(study.views[view], part, 2) for part in (plain, changed, mirror))
            for oddness in ODDNESS:
                fit, name = study.fits[Arm(view, rms, oddness)], CODE_ARM[oddness]
                if fit is None:
                    rows.append({**place, "view": view, "oddness": oddness,
                                 "status": r0.NORM_CONSTANT})
                    continue
                scores, repeated = (score(fit, oddness, part) for part in (codes, again))
                own, flipped = (ic.arm_codes(name, part) for part in (codes, mirrored))
                checks = {
                    "finite": bool(np.isfinite(scores).all()),
                    "silent_before_first_score": not scores[:, :kernels.BURN].any(),
                    "causal_prefix": np.array_equal(scores[:, :ONSET], repeated[:, :ONSET]),
                    "odd_under_reflection": oddness == RAW or bool(
                        np.abs(own + flipped).max() <= ic.CODE_RTOL * np.abs(codes).max())}
                l12._match(f"{condition} {view} {rms} {oddness} checks", checks,
                           dict.fromkeys(checks, True))
                rows.append({**place, "view": view, "oddness": oddness, **checks,
                             "status": COMPLETE})
    return rows


def scan(args, study, stage, readers):
    """({(arm, condition): values}, {condition: input digest}, cost) of one role, streamed.

    readers is {arm: scores -> (n,)}, and only what it returns is kept. A view without a reader
    is not encoded, and a view whose ODD pipeline has none gets a single encoder pass.
    """
    key, found, digests = KEYS[args.scope][stage], {}, {}
    spent, paths = {view: [0.0, 0.0] for view in VIEWS}, {view: [0, 0] for view in VIEWS}
    seconds, floored = dict.fromkeys(("rms", *ODDNESS), 0.0), dict.fromkeys(b01.STRATA, 0)
    for null in draw(study.source, key):
        for (condition, rows), rms in product(cohorts(stage, study.source, null).items(), RMS):
            if rms == OFF:
                digests.setdefault(condition, risk._path_digest(key.n_base)).update(rows.tobytes())
            if not any(arm.rms == rms for arm in readers):
                continue
            started = time.perf_counter()
            inputs, divisor = transform(rms, rows, study.mean_square)
            seconds["rms"] += time.perf_counter() - started
            floored[condition] += int((divisor <= np.sqrt(RMS_FLOOR)).sum())
            for view in VIEWS:
                arms = [arm for arm in readers if arm[:2] == (view, rms)]
                n_passes = max((PASSES[arm.oddness] for arm in arms), default=0)
                if not n_passes:
                    continue
                codes = encode(study.views[view], inputs, n_passes, spent[view])
                for place in range(n_passes):
                    paths[view][place] += len(inputs)
                for arm in arms:
                    started = time.perf_counter()
                    values = readers[arm](score(study.fits[arm], arm.oddness, codes))
                    seconds[arm.oddness] += time.perf_counter() - started
                    found.setdefault((arm, condition), []).append(values)
    return ({place: np.concatenate(parts) for place, parts in found.items()},
            {condition: digest.hexdigest() for condition, digest in digests.items()},
            {"encoder_passes": PASSES, "views": encoding_cost(spent, paths),
             "transform_and_score_seconds": seconds, "floored_divisors": floored,
             "rms_state_values": RMS_WINDOW * OBS_DIM})


def encoding_cost(spent, paths):
    """Seconds and paths of each pass, and the cost of an ODD path over that of a RAW path."""
    found = {}
    for view in VIEWS:
        first, second = (used / max(count, 1) for used, count in zip(spent[view], paths[view]))
        found[view] = {
            "seconds_x": spent[view][0], "seconds_reflection": spent[view][1],
            "paths_x": paths[view][0], "paths_reflection": paths[view][1],
            "two_pass_over_one_pass": (first + second) / first if first and second else None}
    return found


def composite(strata, n_cal):
    """Status and composite cutoff of one pipeline from its two CAL conditions."""
    failed = [part["status"] for part in strata.values() if part["status"] != COMPLETE]
    if failed:
        return {"status": failed[0], "boundary": None, "binding": None, "rank_level": None}
    cut = cr.threshold({name: part["boundary"] for name, part in strata.items()}, n_cal)
    return {"status": COMPLETE, "boundary": cut.boundary, "binding": list(cut.binding),
            "rank_level": cut.rank_level}


def calibrate(maxima, n_cal):
    """Seal row of every pipeline from all n_cal maxima per condition.

    A pipeline without maxima was constant in NORM. An unusable one has no cutoff.
    """
    rows = []
    for arm in ARMS:
        strata = {}
        for condition in b01.STRATA:
            values = maxima.get((arm, condition))
            if values is None:
                strata[condition] = {"status": r0.NORM_CONSTANT, "boundary": None}
                continue
            l12._match(f"{arm} {condition} CAL denominator", values.shape, (n_cal,))
            found, finite = temp.fresh_cut(condition, values), values[np.isfinite(values)]
            strata[condition] = {
                "status": found.status, "boundary": found.threshold and found.threshold.boundary,
                "n_nonfinite": n_cal - len(finite), "n_zero": int((finite == 0.0).sum()),
                "smallest": float(finite.min()) if len(finite) else None,
                "largest": float(finite.max()) if len(finite) else None}
        rows.append({**arm._asdict(), "n_cal": n_cal, "conditions": strata,
                     **composite(strata, n_cal)})
    return b03._plain(rows)


def read_cuts(args, record):
    """({arm: Threshold} of the usable pipelines, {arm: status} of all) from the sealed rows."""
    n_cal, cuts, states = KEYS[args.scope][CAL].n_base, {}, {}
    arms = [Arm(row["view"], row["rms"], row["oddness"]) for row in record["cuts"]]
    l12._match("sealed pipelines", arms, list(ARMS))
    for arm, row in zip(arms, record["cuts"]):
        strata = row["conditions"]
        l12._match(f"sealed {arm} conditions", list(strata), list(b01.STRATA))
        expected = {"n_cal": n_cal, **composite(strata, n_cal)}
        l12._match(f"sealed {arm}", {name: row[name] for name in expected}, expected)
        states[arm] = row["status"]
        if row["status"] == COMPLETE:
            cuts[arm] = cr.threshold(
                {name: part["boundary"] for name, part in strata.items()}, n_cal)
    return cuts, states


def with_interval(found):
    """L03 risk fields with a Wilson 95% interval, or without one if the risk is withheld."""
    rates = (None, None) if found["attained_risk"] is None else wilson(
        found["risk_n_alarm_base"], found["risk_n_base"])
    return {**found, "risk_lo95": rates[0], "risk_hi95": rates[1]}


def hold_risks(hits, states):
    """{(arm, condition): risk fields}; a pipeline without a cutoff has its status alone."""
    return {(arm, condition): with_interval(l03r.null_risk(pc.PLUS, hits[arm, condition][:, None]))
            if status == COMPLETE else {"risk_role": HOLD, "risk_status": status}
            for (arm, status), condition in product(states.items(), b01.STRATA)}


def read_risks(record, states):
    """HOLD risks of the approved record, if its counts give every published rate again."""
    risks = {(Arm(*row["arm"]), row["condition"]): row["risk"] for row in record["risks"]}
    l12._match("HOLD risk cells", list(risks), list(product(states, b01.STRATA)))
    for (arm, condition), found in risks.items():
        expected = {"risk_role": HOLD, "risk_status": states[arm]}
        if states[arm] == COMPLETE:
            expected = with_interval(l03r.risk_fields(*(found[name] for name in l03r.COUNTS)))
        l12._match(f"HOLD risk of {arm} {condition}", found, expected)
    return risks


def links(args, stage):
    """Approved file digests that a stage depends on."""
    names = "DESIGN", *STAGES[:STAGES.index(stage)]
    return {name: getattr(args, name) for name in (f"{part.lower()}_sha256" for part in names)}


def shared_fields(args, stage):
    """Fields that every row of one table has."""
    key, changed = KEYS[args.scope][stage], stage == ALT
    fields = {
        "schema": SCHEMA, "scope": args.scope, **links(args, stage),
        "code_commit": args.code_commit, "seed": e0.SEED, "world_id": WORLDS[args.scope],
        **f28.CLOCK, "loss_cap": monitor.LOSS_CAP, "nuisance_first_tick": ONSET + 1,
        "detector": kernels.DIAGONAL, "windows": " ".join(map(str, kernels.WINDOWS)),
        "alpha": pc.ALPHA, "crossing": "SCORE_STRICTLY_ABOVE_BOUNDARY", "endpoint": pc.PLUS,
        "reading": READING, "risk_equivalence": risk.NOT_ESTABLISHED,
        "anytime_validity": risk.NOT_ESTABLISHED, "role": stage, "generator_role": key.role,
        "first_replicate": key.first, "n_base": key.n_base,
        "case": CASE.name if changed else risk.NO_TARGET}
    if changed:
        fields.update(target_first_tick=CASE.first, target_last_tick=CASE.last,
                      n_changed=CASE.n_changed)
    return fields


def side_fields(args, study, arm, condition, cuts, states):
    """Access, memory, cost, transform and cutoff of one pipeline."""
    cut, fit, used = cuts.get(arm), study.fits[arm], RMS_WINDOW if arm.rms == ON else 0
    privileged = arm.rms == ON or arm.oddness == ODD
    fields = {
        **arm._asdict(), "width": b01.WIDTH, "encoder_passes": PASSES[arm.oddness],
        "center_access": ic.PRIVILEGED if privileged else ic.DEPLOYABLE, "rms_rows": used,
        "rms_state_values": used * OBS_DIM, "mean_rows": max(kernels.WINDOWS),
        "variance_rows": kernels.MEMORY, "state_sha256": study.identity["states"][arm.view],
        "transform_sha256": fit and b02.transform_sha256(fit, b02.DIAGONAL),
        "cal_status": states[arm], "n_cal": KEYS[args.scope][CAL].n_base}
    if cut is not None:
        fields.update(
            boundary=cut.boundary, stratum_boundary=cut.stratum_boundaries[condition],
            binding_strata=" ".join(cut.binding), rank_level=cut.rank_level)
    return fields


def corner_fields(view, condition, cuts, states, risks):
    """Cutoffs and all four attained HOLD risks behind one contrast."""
    fields = {}
    for rms, oddness, label in CORNERS:
        arm = Arm(view, rms, oddness)
        found = {"cal_status": states[arm], "boundary": cuts[arm].boundary if arm in cuts else None,
                 **risks[arm, condition]}
        fields.update({f"{label}_{name}": found.get(name) for name in CORNER})
    return fields


def contrast_rows(stage, hits):
    """Paired rows of every view, condition, contrast and metric, one difference per base."""
    values, rows = {}, []
    for place, first in hits.items():
        values[place] = (r0._base_values(HOLD, first) if stage == HOLD
                         else l03r.base_values(CASE, pc.PLUS, first[:, None]))
    for view, condition, (name, sides), metric in product(
            VIEWS, b01.STRATA, CONTRASTS.items(), METRICS[stage]):
        row = {"record": r0.CONTRAST, "status": r0.PAIR_UNUSABLE, "view": view,
               "condition": condition, "contrast": name, "metric": metric}
        needed = [[(Arm(view, *cell), condition) for cell in side] for side in sides]
        if all(place in values for side in needed for place in side):
            left, right = (sum(values[place][metric] for place in side) for side in needed)
            row.update(b03.contrast(metric, left, right))
        rows.append(row)
    return rows


def frame(rows, columns):
    """Table of these columns; a field that the design does not declare raises."""
    l12._match("undeclared columns", sorted(set().union(*rows) - set(columns)), [])
    return pd.DataFrame(rows, columns=list(columns))


def build_table(args, stage, study, cuts, states, digests, hits, risks):
    """ARM rows of all twelve pipelines, then every CONTRAST row; no row is filtered."""
    shared, rows = shared_fields(args, stage), []
    for arm, condition in product(ARMS, b01.STRATA):
        row = {**shared, "record": r0.ARM, "status": states[arm], "condition": condition,
               "input_sha256": digests[condition], **risks[arm, condition],
               **side_fields(args, study, arm, condition, cuts, states)}
        if stage == HOLD:
            row["status"] = row["risk_status"]
        elif (arm, condition) in hits:
            row.update(l03r.arm_fields(CASE, pc.PLUS, hits[arm, condition][:, None]))
        rows.append(row)
    for found in contrast_rows(stage, hits):
        view, condition = found["view"], found["condition"]
        rows.append({**shared, "input_sha256": digests[condition], "width": b01.WIDTH, **found,
                     **corner_fields(view, condition, cuts, states, risks)})
    return frame(rows, COLUMNS[stage])


def signal_table(args, study):
    """Raw shift that the encoder input still has, against the null twin of every ALT base.

    delivered_norm is the length of the row difference of ALT and twin, scaled_shift_norm that of
    the shift over the ALT divisor, and aligned_fraction the part of the shift along itself. Each
    is a mean over the ticks of a phase, then over bases. applied_norm is that of an episode tick.
    """
    shift, parts = study.source.shift, {}
    size = float(np.linalg.norm(shift))
    for null in draw(study.source, KEYS[args.scope][ALT]):
        moved, twins = (cohorts(stage, study.source, null) for stage in (ALT, HOLD))
        for condition, rms in product(b01.STRATA, RMS):
            (rows, divisor), (twin, _) = (transform(rms, part[condition], study.mean_square)
                                          for part in (moved, twins))
            gap, settled = rows - twin, CASE.last + (RMS_WINDOW if rms == ON else 0)
            outside = bool(gap[:, :CASE.first - 1].any() or gap[:, settled:].any())
            l12._match(f"{condition} {rms} shift outside its reach", outside, False)
            scaled = np.where(CASE.changed[:, None], shift / divisor, 0.0)
            found = (np.linalg.norm(gap, axis=2), np.linalg.norm(scaled, axis=2),
                     gap @ shift / size ** 2)
            for (phase, (first, last)), (name, values) in product(
                    PHASES.items(), zip(SIGNALS, found)):
                parts.setdefault((condition, rms, phase, name), []).append(
                    values[:, first - 1:last].mean(axis=1))
    shared, table = shared_fields(args, ALT), []
    for condition, rms, (phase, (first, last)) in product(b01.STRATA, RMS, PHASES.items()):
        row = {**shared, "status": COMPLETE, "condition": condition, "rms": rms, "phase": phase,
               "phase_first_tick": first, "phase_last_tick": last, "applied_norm": size}
        for name in SIGNALS:
            values = np.concatenate(parts[condition, rms, phase, name])
            measured = b03.contrast(name, values, np.zeros(len(values)))
            row.update({f"{name}{end}": measured[part] for end, part in zip(
                ENDS, ("delta", "se", "lo95", "hi95"))})
        row["delivered_over_applied"] = row[SIGNALS[0]] / size
        table.append(row)
    return frame(table, COLUMNS[SIGNAL])


def write_design(results):
    """Publish the design once and return its file digest."""
    output = results / "DESIGN.json"
    b03.write_seal(design(), output)
    return e0._sha256(output.read_bytes())


def read_design(args):
    """Raise unless this code gives every choice of the approved design again."""
    data = co.read_exact("DESIGN.json", args.results / "DESIGN.json", args.design_sha256)
    found, expected = json.loads(data), design()
    for name in dict.fromkeys((*expected, *found)):
        l12._match(f"design {name}", found.get(name), expected.get(name))


def read_record(args, stage):
    """Approved record of one earlier stage, with its own links and its unchanged tables."""
    approved = getattr(args, f"{stage.lower()}_sha256")
    record = json.loads(co.read_exact(
        f"{stage}.json", args.results / f"{stage}.json", approved))
    expected = {"schema": SCHEMA, "stage": stage, "scope": args.scope, "links": links(args, stage)}
    for name, value in expected.items():
        l12._match(f"{stage}.json {name}", record.get(name), value)
    for name, digest in record["tables"].items():
        co.read_exact(name, args.results / name, digest)
    return record


def check_closed(args, stage):
    """Raise if any file of this stage or of a later one exists, private or published."""
    found = [path.name for name in STAGES[STAGES.index(stage):] for path in (
        *args.private_root.glob(f"{name.lower()}_*"), *args.results.glob(f"{name}*"))]
    l12._match("files of a stage that must still be closed", found, [])


def save_private(args, name, values):
    """Write one private {(arm, condition): (n_base,) values} file once and return its digest."""
    args.private_root.mkdir(mode=0o700, exist_ok=True)
    (args.private_root / ".gitignore").write_text("*\n")
    output = args.private_root / f"{name}.npz"
    with open(output, "xb") as file:
        np.savez(file, **{"/".join((*arm, condition)): part
                          for (arm, condition), part in values.items()})
    output.chmod(0o400)
    return e0._sha256(output.read_bytes())


def write_record(args, stage, started, fields, tables=None):
    """Publish the tables and then the JSON record of one stage, and return its file digest."""
    digests = {f"{name}.csv": e0.publish(table, args.results / f"{name}.csv")
               for name, table in (tables or {}).items()}
    output = args.results / f"{stage}.json"
    profile = {"seconds": round(time.perf_counter() - started, 2),
               "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    if args.device.startswith("cuda"):
        profile["peak_cuda_bytes"] = torch.cuda.max_memory_allocated(args.device)
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "stage": stage, "scope": args.scope, "links": links(args, stage),
        "code_commit": args.code_commit, **fields, "tables": digests, "profile": profile}), output)
    digest = e0._sha256(output.read_bytes())
    print(f"{args.scope} {output.name} sha256={digest}", flush=True)
    return digest


def run_stage(args, stage):
    """Open one role after every gate, publish its aggregates and return its record digest."""
    started = time.perf_counter()
    check_closed(args, stage)
    read_design(args)
    records = {name: read_record(args, name) for name in STAGES[:STAGES.index(stage)]}
    cuts, states = read_cuts(args, records[CAL]) if CAL in records else ({}, {})
    risks = read_risks(records[HOLD], states) if HOLD in records else {}
    study = prepare(args)
    if stage == FIT:
        return write_record(args, stage, started, {
            "study": study.identity, "dev": dev_checks(args, study)})
    l12._match("sealed study", study.identity, records[FIT]["study"])
    readers = {arm: partial(monitor.first_alarms, threshold=cut) for arm, cut in cuts.items()}
    if stage == CAL:
        readers = {arm: risk._path_maxima for arm, fit in study.fits.items() if fit is not None}
    values, digests, cost = scan(args, study, stage, readers)
    fields = {"inputs": digests, "cost": cost}
    if stage == CAL:
        fields["cuts"] = calibrate(values, KEYS[args.scope][CAL].n_base)
        read_cuts(args, fields)
        fields["maxima_sha256"] = save_private(args, "cal_maxima", values)
        return write_record(args, stage, started, fields)
    if stage == HOLD:
        risks = hold_risks(values, states)
        fields["risks"] = [{"arm": arm, "condition": condition, "risk": found}
                           for (arm, condition), found in risks.items()]
    tables = {stage: build_table(args, stage, study, cuts, states, digests, values, risks)}
    if stage == ALT:
        tables[SIGNAL] = signal_table(args, study)
    fields["first_hits_sha256"] = save_private(args, f"{stage.lower()}_first_hits", values)
    return write_record(args, stage, started, fields, tables)


def run_toy(root, code_commit):
    """Options of a toy run of every stage, in an empty directory."""
    args = argparse.Namespace(
        scope=TOY, results=root / "results", private_root=root / "private", source_csv=None,
        checkpoint_dir=None, device="cpu", code_commit=code_commit)
    args.results.mkdir()
    args.design_sha256 = write_design(args.results)
    for stage in STAGES:
        setattr(args, f"{stage.lower()}_sha256", run_stage(args, stage))
    return args


def run_smoke(output, code_commit):
    """Publish that the toy run passed; its tables are dropped and are no evidence."""
    e0._check_new(output)
    with tempfile.TemporaryDirectory(prefix="f28-l13-") as root:
        args = run_toy(Path(root), code_commit)
        records = {stage: json.loads((args.results / f"{stage}.json").read_text())
                   for stage in STAGES}
    b03.write_seal(b03._plain({
        "schema": SCHEMA, "stage": SMOKE, "scope": TOY, "design_sha256": args.design_sha256,
        "code_commit": code_commit, "versions": records[FIT]["study"]["versions"],
        "checks": "ALL_STAGES_PASSED", "outcomes": "DROPPED_NOT_EVIDENCE",
        "cal_status": [[row[name] for name in (*Arm._fields, "status")]
                       for row in records[CAL]["cuts"]],
        "cost": {stage: records[stage]["cost"] for stage in STAGES[1:]},
        "profiles": {stage: record["profile"] for stage, record in records.items()}}), output)
    print(f"{output.name} sha256={e0._sha256(output.read_bytes())}")


def _parser():
    """Command line of all stages."""
    parser = argparse.ArgumentParser(description="F28-L13 bounded lagged RMS by odd projection")
    stages = parser.add_subparsers(dest="stage", required=True)
    options = stages.add_parser("design")
    options.add_argument("--results", type=Path, required=True, help="directory of the records")
    options = stages.add_parser("smoke")
    options.add_argument("--output", type=Path, required=True, help="new JSON record")
    options.add_argument("--code-commit", type=b01._commit, required=True,
                         help="full SHA-1 of the checkout that runs this module")
    for place, stage in enumerate(STAGES):
        options = stages.add_parser(stage.lower())
        options.set_defaults(scope=PRODUCTION)
        for name, text in (
                ("results", "directory of DESIGN.json and of the new records"),
                ("private-root", "local directory of maxima and first hits, outside --results"),
                ("source-csv", "original L05 table"),
                ("checkpoint-dir", "private DEC26 L13 directory with the fitted states")):
            options.add_argument(f"--{name}", type=Path, required=True, help=text)
        options.add_argument("--device", required=True, help="cuda:0")
        options.add_argument("--code-commit", type=b01._commit, required=True,
                             help="full SHA-1 of the checkout that runs this module")
        for name in ("design", *(earlier.lower() for earlier in STAGES[:place])):
            options.add_argument(f"--{name}-sha256", type=pc._digest, required=True,
                                 help="approved file SHA-256 of its JSON record")
    return parser


def main(argv=None):
    """Run one stage from the command line and return the process exit status."""
    parser = _parser()
    args = parser.parse_args(argv)
    if args.stage == "design":
        args.results.mkdir(exist_ok=True)
        print(f"DESIGN.json sha256={write_design(args.results)}")
    elif args.stage == "smoke":
        run_smoke(args.output, args.code_commit)
    else:
        private, results = args.private_root.resolve(), args.results.resolve()
        if results in (private, *private.parents) or private in results.parents:
            parser.error("--private-root must be outside --results")
        run_stage(args, args.stage.upper())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""F28-I13: identity, diagonal and shrunk-full LR-JS scores after causal RMS when four raw correlations change sign.

Commands, in two separate invocations:
  python -m experiments.dec28_ia_f28_i13 dev --output DEV
  python -m experiments.dec28_ia_f28_i13 pilot --output PILOT --binding DEV/BINDING.json --binding-sha256 DIGEST
      --design-sha256 DIGEST --max-seconds CEILING --max-rss-mb CEILING
Rows: IID Gaussian K20 days, unit variances, correlation +0.65 in four disjoint pairs. The ROTATION frame negates the
second member of each pair from day 126, which gives -0.65 with the same variances, trace and spectrum.
Scores: the frozen FIT centre and scales, the C15 causal RMS and static map G0, then the unchanged C02 scores.
Shift: one dense raw vector on days 126..189, added after the rotation, with both signs on each base.
Cutoffs: one strict 5% CAL cutoff per frame and score, fitted on the null law of that frame.
Limit: the flip permutes the eigenspaces of the reference covariance, so an exact PCA map turns it into variance
changes alone. Correlations after the map come from FIT error and RMS noise; GEOMETRY.csv gives their size.
"""
import os

for _var, _value in dict(
        OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_CBWR="COMPATIBLE").items():
    os.environ[_var] = _value

import argparse
import hashlib
import json
import math
import platform
import sys
import time
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import dec28_ia_f28_i03 as i03
from experiments.audit_shape_runner import mean_interval
from experiments.dec26_ia_schur import COHORTS, EPOCH_ALARM, NO_SHIFT, PREALARM, UNMATCHED, cohort_columns
from experiments.dec27_ia_c07_run import SIGNS, batches, no_check, write_json
from experiments.dec27_ia_c14_calibration_scope import ARMS, GateError, file_digest, score_arms
from experiments.dec28_ia_f28_i05 import BOTH, sign_groups
from experiments.ia_day_design import K20, CanonicalFit, Observed, Source, read_only
from experiments.ia_day_joint import INPUTS
from experiments.ia_day_large_dimension import Guard, ResourceLimit, peak_rss_mb
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import Operators, fit_operators
from experiments.ia_day_precondition_run import TRUTH_ACCESS
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, ONSET, path_maxima, strict_first_hit
from experiments.pca_info_direction_transfer import FIT_DAYS, Population, retained_kl
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.covariance import eigh_desc
from jepadrift.stats.intervals import wilson

TASK, STAGE = "F28-I13", "IA_DEC28_F28_I13_RESIDUAL_COVARIANCE_BOUNDARY"
ROOT, DIRECTION_SEED, NAMESPACE, ALPHA = 2026122813, 20261228137, 0x4632383133, i03.ALPHA
ROLES = MappingProxyType(dict(DEV_FIT=1, DEV_NULL=2, DEV_ALT=3, FIT=4, CAL=5, HOLD=6, ALT=7))
SIZES = MappingProxyType(dict(n_cal=512, n_hold=1024, n_alt=128))
RHO, PAIRS, SHIFT_NORM = 0.65, ((0, 1), (2, 3), (4, 5), (6, 7)), math.sqrt(2.0 * math.log(1.25))
REFERENCE, ROTATION, INTERACTION = "REFERENCE", "ROTATION", "ROTATION_MINUS_REFERENCE"
FRAMES = MappingProxyType({REFERENCE: RHO, ROTATION: -RHO})
CELLS = tuple(product(FRAMES, ARMS))
EPISODE, WINDOW, LAST_SHIFT_DAY = 64, i03.shifted_days(64), ONSET + 63
SCOPES = MappingProxyType({REFERENCE: (1, 0), ROTATION: (0, 1), INTERACTION: (-1, 1)})
CONTRASTS = MappingProxyType(dict(
    FULL_MINUS_DIAGONAL=(0, -1, 1), FULL_MINUS_IDENTITY=(-1, 0, 1), DIAGONAL_MINUS_IDENTITY=(-1, 1, 0)))
PRIMARY, PRINCIPAL, SECONDARY = ("FULL_MINUS_DIAGONAL", i03.LOSS, BOTH), "PRINCIPAL", "SECONDARY"
RAW, STATIC, DELIVERED = "RAW", "AFTER_STATIC_MAP", "AFTER_CAUSAL_RMS_AND_STATIC_MAP"
STAGES = MappingProxyType({
    RAW: "TRUE COVARIANCE OF A RAW ROW", STATIC: "TRUE COVARIANCE OF THE FROZEN FIT MAP OF A ROW, WITHOUT RMS",
    DELIVERED: "TRUE COVARIANCE OF A SCORED ROW GIVEN ITS PAST, PER NULL PATH AND DAY"})
GEOMETRY_BASES, PROBE_BATCHES, REPEATS = 64, 4, 2
DEV_FILES = ("DESIGN.json", "GEOMETRY.csv", "PROFILE.csv")
WORKLOAD_KEYS = tuple(f"{frame}/{role}" for frame, role in product(FRAMES, COHORTS))
BLOCKED = "BLOCKED_BY_THE_TIME_OR_MEMORY_GATE_BEFORE_ANY_FINAL_DRAW"
NOTICE = "CONDITIONAL ON ONE FIT, ONE FRAME CONTRAST, ONE DIRECTION, THE CAL CUTOFFS AND THE ATTAINED HOLD RISKS"
INTERVAL = "NORMAL_95_OVER_BASES_GIVEN_THE_FIT_AND_THE_CUTOFFS"
KL_SCOPE = "NO EQUAL-KL CLAIM ACROSS FRAMES: ONE RAW SHIFT HAS ANOTHER KL UNDER EACH GENERATOR"
MAP_LIMIT = (
    "THE RAW FLIP PERMUTES THE REFERENCE EIGENSPACES; AN EXACT PCA MAP THEN LEAVES VARIANCE CHANGES ONLY, SO "
    "A SMALL FULL-MINUS-DIAGONAL DIFFERENCE DOES NOT COVER LARGE CORRELATIONS AFTER THE MAP")
CODE = (
    "experiments/dec28_ia_f28_i13.py", "jepadrift/monitors/bridge_scores.py",
    "experiments/dec27_ia_c14_calibration_scope.py", "experiments/dec27_ia_c07_run.py",
    "experiments/dec28_ia_f28_i05.py", "experiments/ia_day_large_dimension.py", "jepadrift/pipelines.py", *i03.CODE)


@dataclass(frozen=True, eq=False)
class World:
    """Generator truth (laws from day 126, raw shift) beside the method side (one FIT source and its frozen maps)."""
    laws: MappingProxyType
    shift: np.ndarray
    source: Source
    operators: Operators


def make_laws():
    """{frame: Population} of a raw day from day 126 on; both frames follow the REFERENCE law before that day."""
    laws = {}
    for frame, rho in FRAMES.items():
        sigma = np.eye(K20)
        for first, second in PAIRS:
            sigma[first, second] = sigma[second, first] = rho
        values, vectors = eigh_desc(sigma)
        laws[frame] = Population(vectors, values, read_only(sigma))
    return MappingProxyType(laws)


def raw_shift():
    """(K,) raw mean vector of norm SHIFT_NORM along one dense direction, from a seed that belongs to no role."""
    normal = np.random.default_rng(np.random.SeedSequence([DIRECTION_SEED, NAMESPACE])).standard_normal(K20)
    return read_only(SHIFT_NORM * normal / np.linalg.norm(normal))


def seed_sequence(role, base):
    """SeedSequence of one role and base; frame, score and sign never enter the key."""
    return np.random.SeedSequence([ROOT, NAMESPACE], spawn_key=(ROLES[role], base))


def reference_rows(role, bases, days=LENGTH):
    """(B, days, K) raw rows of the REFERENCE law: the base draws that both frames and all scores share."""
    rows = np.stack([np.random.default_rng(seed_sequence(role, base)).standard_normal((days, K20)) for base in bases])
    for first, second in PAIRS:
        rows[..., second] = RHO * rows[..., first] + math.sqrt(1.0 - RHO ** 2) * rows[..., second]
    return rows


def rotate(rows):
    """Copy of raw rows with the second member of each pair negated from day 126 to the last day."""
    rotated = rows.copy()
    rotated[:, ONSET - 1:, [second for _, second in PAIRS]] *= -1.0
    return rotated


def background(world, frame, role, bases):
    """(B, LENGTH, K) null rows of one frame in the units of the frozen FIT; no label or day is returned."""
    rows = reference_rows(role, bases)
    return world.source.fit.canonical(rotate(rows) if frame == ROTATION else rows)


def make_world(role):
    """World of one FIT role, drawn once under the REFERENCE law; its centre, scales and maps are never updated."""
    laws, panel = make_laws(), reference_rows(role, (0,), FIT_DAYS)[0]
    center, scale = panel.mean(axis=0), panel.std(axis=0)
    fit = CanonicalFit(*map(read_only, ((panel - center) / scale, center, scale)))
    return World(laws, raw_shift(), Source(ROOT, K20, laws[REFERENCE], fit), fit_operators(fit))


def arm_scores(operators, observed):
    """{arm: (paths, LENGTH) C02 path} of the accepted causal RMS rows, read about zero with unit scale."""
    if observed.fit is not operators.fit:
        raise ValueError("operators were fitted on another FIT")
    return score_arms(INPUTS["RMS"](operators, observed.rows))


def null_cohort(world, frame, role, n, read, check=no_check):
    """{(frame, arm): (n,) read values} of one frame and null role."""
    values = {}
    for bases in batches(n, BATCH_PATHS):
        check(role)
        observed = Observed(read_only(background(world, frame, role, bases)), world.source.fit)
        for arm, path in arm_scores(world.operators, observed).items():
            values.setdefault((frame, arm), []).append(read((frame, arm), path))
    return joined(values)


def alt_cohort(world, frame, role, n, read, check=no_check):
    """({(frame, arm): (2 signs, n) read values}, {(frame, rms): {quantity: (2, n)}}) of one frame and ALT role."""
    values, signal = {}, {}
    for bases in batches(n, BATCH_PATHS // 2):
        check(role)
        observed = i03.episode_paths(world.source, background(world, frame, role, bases), world.shift, EPISODE)
        for arm, path in arm_scores(world.operators, observed).items():
            values.setdefault((frame, arm), []).append(read((frame, arm), path).reshape(len(SIGNS), len(bases)))
        for rms, group in i03.signal_terms(world, observed, EPISODE).items():
            for name, terms in group.items():
                signal.setdefault((frame, rms), {}).setdefault(name, []).append(terms)
    return joined(values), {key: joined(group) for key, group in signal.items()}


WORKLOADS = MappingProxyType(dict(
    CAL=(null_cohort, "DEV_NULL", BATCH_PATHS), HOLD=(null_cohort, "DEV_NULL", BATCH_PATHS),
    ALT=(alt_cohort, "DEV_ALT", BATCH_PATHS // 2)))


def maxima(cell, path):
    """(paths,) maxima over days 65..375, the same rule for every cell."""
    return path_maxima(path)


def freeze_cuts(cal):
    """Read-only {(frame, arm): (strict cutoff, rank)} of the CAL maxima of that same frame and score."""
    return MappingProxyType({cell: strict_cutoff(values, ALPHA) for cell, values in cal.items()})


def reader(cuts):
    """read(cell, path): (paths,) first strict hit days at the frozen cutoff of one cell, else -1."""
    def read(cell, path):
        return strict_first_hit(path, cuts[cell][0])

    return read


def geometry_columns(covariances, reference):
    """Sizes of covariances (n, K, K) and of their change from the reference ones, diagonal and off-diagonal apart."""
    off, variance = 1.0 - np.eye(K20), np.diagonal(covariances, axis1=1, axis2=2)
    deviation, spectrum, change = np.sqrt(variance), np.linalg.eigvalsh(covariances), covariances - reference
    correlation = off * covariances / (deviation[:, :, None] * deviation[:, None])

    def norm(matrices):
        return float(np.linalg.norm(matrices, axis=(1, 2)).mean())

    return dict(
        n_matrices=len(covariances), mean_trace=float(variance.sum(axis=1).mean()),
        mean_smallest_variance=float(variance.min(axis=1).mean()),
        mean_largest_variance=float(variance.max(axis=1).mean()),
        mean_smallest_eigenvalue=float(spectrum[:, 0].mean()), mean_largest_eigenvalue=float(spectrum[:, -1].mean()),
        mean_largest_abs_correlation=float(np.abs(correlation).max(axis=(1, 2)).mean()),
        mean_offdiagonal_norm=norm(off * covariances), mean_diagonal_change_norm=norm((1.0 - off) * change),
        mean_offdiagonal_change_norm=norm(off * change),
        offdiagonal_change_norm_of_the_mean=norm(off * change.mean(axis=0, keepdims=True)),
        largest_spectrum_change=float(np.abs(spectrum - np.linalg.eigvalsh(reference)).max()))


def geometry_rows(world, role, n):
    """One offline row per stage and frame: raw law, its static FIT image, then the scored rows on days 126..189."""
    A, parts = world.operators.fitted["G0"].whitener / world.source.fit.scale, {frame: [] for frame in FRAMES}
    for bases, (frame, law) in product(batches(n, BATCH_PATHS), world.laws.items()):
        divisors = world.operators.transform("DYNAMIC_G0", background(world, frame, role, bases))[1][:, WINDOW]
        scaled = (A / divisors[:, :, None]).reshape(-1, K20, K20)
        parts[frame].append(scaled @ law.sigma @ scaled.transpose(0, 2, 1))
    stages = {
        RAW: {frame: law.sigma[None] for frame, law in world.laws.items()},
        STATIC: {frame: (A @ law.sigma @ A.T)[None] for frame, law in world.laws.items()},
        DELIVERED: {frame: np.concatenate(values) for frame, values in parts.items()}}
    return [dict(
        notice=NOTICE, stage=stage, frame=frame, meaning=STAGES[stage],
        null_role=role if stage == DELIVERED else "NONE", n_base=n if stage == DELIVERED else 0,
        **geometry_columns(values, group[REFERENCE]), limit=MAP_LIMIT, access=TRUTH_ACCESS)
        for stage, group in stages.items() for frame, values in group.items()]


def raw_kl(law, shift):
    """Exact Gaussian KL per day, 0.5 d' Sigma^-1 d, of a raw mean shift of either sign under one generator."""
    return float(retained_kl(np.eye(K20), law.sigma, shift[:, None])[0])


def information_rows(world):
    """Exact raw-law KL of the common shift under the generator of each frame, apart from any delivered size."""
    return [dict(
        notice=NOTICE, frame=frame, first_shift_day=ONSET, last_shift_day=LAST_SHIFT_DAY,
        raw_shift_norm=float(np.linalg.norm(world.shift)),
        half_squared_raw_norm=float(0.5 * world.shift @ world.shift), daily_gaussian_kl=raw_kl(law, world.shift),
        episode_gaussian_kl=EPISODE * raw_kl(law, world.shift), per="SIGN", comparison=KL_SCOPE,
        access=TRUTH_ACCESS) for frame, law in world.laws.items()]


def labels(cell):
    """Frame, score and null-law columns of one (frame, arm) cell; the score never receives the frame."""
    frame, arm = cell
    law = "REFERENCE LAW ON ALL DAYS" if frame == REFERENCE else "REFERENCE LAW, THEN FLIPPED FROM DAY 126"
    return dict(frame=frame, arm=arm, metric=ARMS[arm], null_law=law, nominal_alpha=ALPHA)


def cell_name(cell):
    """Lower-case frame and metric of one cell, for column names."""
    return f"{cell[0]}_{ARMS[cell[1]]}".lower()


def calibration_rows(cuts, cal):
    """One CAL row per cell: strict rank, cutoff and the in-sample crossings."""
    rows = []
    for cell, (cutoff, rank) in cuts.items():
        events, n = quiet_risk(cal[cell], cutoff)
        rows.append(dict(
            notice=NOTICE, **cohort_columns("CAL", n, SIZES), **labels(cell), rank_k=rank, attainable=rank <= n,
            cutoff=cutoff, cal_events=events, crossing="SCORE > CUTOFF"))
    return rows


def hold_rows(cuts, hold):
    """One HOLD row per cell: attained epoch risk with Wilson bounds, prealarms and where the null first hits fall."""
    rows = []
    for cell, days in hold.items():
        events, n = int((days > 0).sum()), days.size
        lower, upper = wilson(events, n)
        rows.append(dict(
            notice=NOTICE, **cohort_columns("HOLD", n, SIZES), target=NO_SHIFT, **labels(cell), cutoff=cuts[cell][0],
            hold_events=events, hold_bases=n, hold_risk=events / n, hold_wilson_lower=lower, hold_wilson_upper=upper,
            hold_prealarms=int(((days > 0) & (days < ONSET)).sum()),
            hold_first_hits_in_episode_window=int(((days >= ONSET) & (days <= LAST_SHIFT_DAY)).sum()),
            hold_first_hits_after_episode_window=int((days > LAST_SHIFT_DAY).sum())))
    return rows


def attained_risk(table):
    """{(frame, arm): HOLD columns} of the HOLD rows, repeated beside every ALT reading."""
    return {(row["frame"], row["arm"]): {name: value for name, value in row.items() if name.startswith("hold_")}
            for row in table}


def outcome_rows(cuts, hits, risk):
    """ALT first-hit counts, capped loss and delay given a useful hit, for each sign and for both, per cell."""
    rows = []
    for cell, both in hits.items():
        for sign, days in sign_groups(both):
            rows.append(dict(
                notice=NOTICE, **cohort_columns("ALT", days.shape[1], SIZES), **labels(cell), sign=sign,
                n_paths=days.size, loss_cap=EPISODE, **i03.reading(days, EPISODE), cutoff=cuts[cell][0], **risk[cell],
                **{f"{outcome.lower()}_{stat}": value
                   for outcome, values in i03.episode_values(days, EPISODE).items()
                   for stat, value in mean_interval(values).items()}, interval=INTERVAL, comparison=UNMATCHED))
    return rows


def null_groups(hold):
    """{NO_SHIFT: {outcome: (cells, n)}} of the HOLD hit days, cells in CELLS order."""
    days = np.stack([hold[cell] for cell in CELLS])
    alarm = days > 0
    return {NO_SHIFT: {EPOCH_ALARM: alarm.astype(float), PREALARM: (alarm & (days < ONSET)).astype(float)}}


def alt_groups(hits):
    """{sign: {outcome: (cells, n)}} of the ALT hit days; BOTH averages the two signs within a base first."""
    groups = {}
    for cell in CELLS:
        for sign, days in sign_groups(hits[cell]):
            for outcome, values in i03.episode_values(days, EPISODE).items():
                groups.setdefault(sign, {}).setdefault(outcome, []).append(values)
    return {sign: {outcome: np.stack(values) for outcome, values in group.items()} for sign, group in groups.items()}


def paired_rows(role, groups, risk):
    """Per-base score contrasts in each frame and their rotation interaction, beside all six totals and HOLD counts."""
    rows = []
    for (sign, group), (scope, frames), (contrast, metrics) in product(
            groups.items(), SCOPES.items(), CONTRASTS.items()):
        weights, signs = np.outer(frames, metrics).ravel(), len(SIGNS) if sign == BOTH else 1
        for outcome, values in group.items():
            change = weights @ values
            rows.append(dict(
                notice=NOTICE, **cohort_columns(role, change.size, SIZES), scope=scope, contrast=contrast,
                outcome=outcome, sign=sign, reading=PRINCIPAL if (contrast, outcome, sign) == PRIMARY else SECONDARY,
                n_paths=signs * change.size,
                **{f"total_{cell_name(cell)}": int(signs * row.sum()) for cell, row in zip(CELLS, values)},
                **{f"hold_events_{cell_name(cell)}": risk[cell]["hold_events"] for cell in CELLS},
                hold_bases=risk[CELLS[0]]["hold_bases"], n_bases_larger=int((change > 0).sum()),
                n_bases_smaller=int((change < 0).sum()), **mean_interval(change), interval=INTERVAL,
                comparison=UNMATCHED))
    return rows


def delivered_rows(signal):
    """Size of the shift after the static map alone and after the scored RMS transform, per frame; never a KL."""
    rows = []
    for (frame, rms), group in signal.items():
        n = group[i03.SIGNAL[0]].shape[1]
        rows.append(dict(
            notice=NOTICE, **cohort_columns("ALT", n, SIZES), frame=frame, physical_rms=rms, scored=rms == "ON",
            n_paths=len(SIGNS) * n, first_shift_day=ONSET, last_shift_day=LAST_SHIFT_DAY,
            **{f"{name.lower()}_{stat}": value for name in i03.SIGNAL
               for stat, value in mean_interval(group[name].mean(axis=0)).items()},
            **{f"{sign.lower()}_{name.lower()}": float(values.mean()) for name in i03.SIGNAL
               for sign, values in zip(SIGNS, group[name])},
            signal_unit=i03.SIGNAL_UNIT, signal_meaning=i03.NOT_KL, access=TRUTH_ACCESS))
    return rows


def probe(world, frame, role, read):
    """(readings, PROFILE row) of one final workload of one frame on its DEV keys; the slowest repeat is projected."""
    (cohort, probe_role, bases), planned, seconds = WORKLOADS[role], SIZES[COHORTS[role][1]], []
    for _ in range(REPEATS):
        start = time.perf_counter()
        readings = cohort(world, frame, probe_role, PROBE_BATCHES * bases, read)
        seconds.append(time.perf_counter() - start)
    per_batch, count = max(seconds) / PROBE_BATCHES, -(-planned // bases)
    return readings, dict(
        frame=frame, workload=role, probe_role=probe_role, probe_bases=PROBE_BATCHES * bases, repeats=REPEATS,
        bases_per_batch=bases, seconds_per_batch=per_batch, planned_bases=planned, planned_batches=count,
        projected_seconds=per_batch * count)


def profile_rows(world, setup):
    """Six PROFILE rows, one per frame and final role; DEV cutoffs only exercise the hit reader and are discarded."""
    rows = []
    null_cohort(world, REFERENCE, "DEV_NULL", BATCH_PATHS, maxima)
    for frame in FRAMES:
        cal, row = probe(world, frame, "CAL", maxima)
        read = reader(freeze_cuts(cal))
        rows += [row, probe(world, frame, "HOLD", read)[1], probe(world, frame, "ALT", read)[1]]
    total = math.fsum([setup, *(row["projected_seconds"] for row in rows)])
    return [dict(row, setup_seconds=setup, pilot_projected_seconds=total, peak_rss_mb=peak_rss_mb()) for row in rows]


def design():
    """JSON-ready plan fixed before any draw, sources included; its digest ties a DEV profile to its pilot."""
    shift = raw_shift()
    return dict(
        task=TASK, stage=STAGE, status="EXPLORATORY_SYNTHETIC_PILOT", notice=NOTICE, width=K20, root=ROOT,
        namespace=NAMESPACE, sizes=dict(SIZES), batch_paths=BATCH_PATHS, alpha=ALPHA,
        environment=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__),
        code={name: file_digest(i03.REPO / name) for name in CODE},
        keys=dict(
            roles=dict(ROLES), rule="SEEDSEQUENCE([ROOT, NAMESPACE], SPAWN_KEY=(ROLE, BASE))",
            first_base={role: seed_sequence(role, 0).generate_state(4).tolist() for role in ROLES},
            pairing="FRAME, SCORE AND SIGN ARE ABSENT FROM EVERY KEY, SO THEY SHARE THE DRAWS OF THEIR BASE"),
        generator=dict(
            noise="IID GAUSSIAN DAYS, ZERO MEAN, UNIT VARIANCES", pairs=PAIRS, correlation=RHO, other_correlations=0.0,
            frames={REFERENCE: "THE REFERENCE LAW ON EVERY DAY",
                    ROTATION: "SECOND MEMBER OF EACH PAIR NEGATED FROM DAY 126 TO DAY 375, BEFORE ANY SHIFT"},
            access="GENERATOR ONLY: FRAME, DAY, PAIRS, DIRECTION AND SIGN NEVER REACH A SCORE"),
        fit=dict(days=FIT_DAYS, law=REFERENCE, draws="ONE PER FIT ROLE; DEV_FIT SERVES DEV AND FIT SERVES THE PILOT"),
        scorer=dict(
            arms=dict(ARMS), source="JEPADRIFT.MONITORS.BRIDGE_SCORES.LR_JS_SCORES, CENTRE ZERO AND SCALE ONE",
            rows="V = (X - M0) / D0, THEN V / R_T, THEN G0; R_T IS THE RMS OF DAYS T - 32..T - 1, PADDED FROM THE FIT",
            access="CANONICAL ROWS AND THE FROZEN FIT"),
        alternative=dict(
            direction_seed=DIRECTION_SEED, raw_shift=shift.tolist(), raw_norm=SHIFT_NORM,
            days=(ONSET, LAST_SHIFT_DAY), signs=SIGNS, order="ADDED TO THE RAW ROWS AFTER THE ROTATION",
            daily_gaussian_kl={frame: raw_kl(law, shift) for frame, law in make_laws().items()}, kl_scope=KL_SCOPE),
        clock=dict(length=LENGTH, score_start=SCORE_START, onset=ONSET, useful_last=LAST_SHIFT_DAY, loss_cap=EPISODE,
                   loss="DAY - 125 FOR A FIRST HIT ON DAYS 126..189, ELSE 64", onset_reset=False),
        calibration="PER FRAME AND SCORE: K = CEIL((N + 1)(1 - ALPHA)) OF ITS OWN CAL MAXIMA, ALARM IF SCORE > CUTOFF",
        contrasts=dict(
            metrics=dict(CONTRASTS), frames=dict(SCOPES), principal=PRIMARY, comparison=UNMATCHED, interval=INTERVAL,
            multiplicity="NONE"),
        geometry=dict(stages=dict(STAGES), null_bases=GEOMETRY_BASES, days=(ONSET, LAST_SHIFT_DAY), limit=MAP_LIMIT),
        profile=dict(batches=PROBE_BATCHES, repeats=REPEATS, roles=("DEV_FIT", "DEV_NULL", "DEV_ALT")),
        order=("DESIGN", "FIT", "CAL", "CALIBRATION", "HOLD", "HOLD_PAIRED", "SEAL", "ALT"),
        not_run=("K239", "OTHER CORRELATIONS", "OTHER DIRECTIONS", "LARGER COHORTS"))


def design_hash():
    """SHA-256 of the canonical JSON plan."""
    return hashlib.sha256(json.dumps(design(), sort_keys=True).encode("utf-8")).hexdigest()


def reviewed_binding(path, digest, design_digest):
    """The reviewed BINDING.json of an intact DEV run of this exact reviewed plan; GateError on anything else."""
    if not path.is_file() or file_digest(path) != digest:
        raise GateError("the binding is missing or is not the reviewed file")
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        files, workloads = dict(record["files"]), dict(record["workloads"])
        costs = [record["setup_seconds"], *workloads.values()]
        figures = [float(value) for value in (*costs, record["projected_seconds"], record["peak_rss_mb"])]
        identity = record["status"], record["task"], record["design_hash"]
        agrees = math.isclose(math.fsum(costs), record["projected_seconds"], rel_tol=1e-9)
    except (KeyError, TypeError, ValueError) as error:
        raise GateError("the binding is malformed") from error
    if identity != (i03.DEV_COMPLETE, TASK, design_hash()):
        raise GateError("the binding has another design, code, environment, key or size plan")
    if set(workloads) != set(WORKLOAD_KEYS) or not agrees or not all(0.0 < value < math.inf for value in figures):
        raise GateError("the binding lacks a finite projection of every frame and role")
    found = i03.file_digests(path.parent)
    if set(files) != set(DEV_FILES) or any(found.get(name) != value for name, value in files.items()):
        raise GateError("a DEV file is missing or changed after the binding was written")
    if files["DESIGN.json"] != design_digest:
        raise GateError("the design is not the reviewed file")
    return record


def resource_gate(guard, binding):
    """Time and memory decision before any final draw, from the DEV projection and the larger DEV or present peak."""
    elapsed, memory = guard.elapsed(), max(binding["peak_rss_mb"], peak_rss_mb())
    return dict(
        elapsed_seconds=elapsed, projected_seconds=binding["projected_seconds"], max_seconds=guard.seconds,
        projected_rss_mb=memory, max_rss_mb=guard.rss_mb,
        passed=elapsed + binding["projected_seconds"] <= guard.seconds and memory <= guard.rss_mb)


def merged(parts):
    """One dictionary of the per-frame dictionaries, in frame order."""
    return {key: value for part in parts for key, value in part.items()}


def run_dev(output, save, begun):
    """Draw DEV roles only, then write BINDING.json, whose presence marks a completed profile."""
    world = make_world("DEV_FIT")
    save("GEOMETRY", geometry_rows(world, "DEV_NULL", min(GEOMETRY_BASES, SIZES["n_cal"])))
    rows = profile_rows(world, time.perf_counter() - begun)
    save("PROFILE", rows)
    first = rows[0]
    write_json(output / "BINDING.json", dict(
        status=i03.DEV_COMPLETE, task=TASK, design_hash=design_hash(),
        workloads={f"{row['frame']}/{row['workload']}": row["projected_seconds"] for row in rows},
        setup_seconds=first["setup_seconds"], projected_seconds=first["pilot_projected_seconds"],
        peak_rss_mb=peak_rss_mb(), files=i03.file_digests(output)))


def run_pilot(output, save, check):
    """Save the cutoffs and both null panels of both frames, seal them, and only then draw ALT."""
    costs = []

    def staged(role, read):
        found, n = [], SIZES[COHORTS[role][1]]
        for frame in FRAMES:
            start = time.perf_counter()
            found.append(WORKLOADS[role][0](world, frame, role, n, read, check))
            costs.append(dict(
                frame=frame, role=role, n_base=n, seconds=time.perf_counter() - start, peak_rss_mb=peak_rss_mb()))
        return found

    check("FIT")
    world = make_world("FIT")
    save("INFORMATION", information_rows(world))
    save("GEOMETRY", geometry_rows(world, "CAL", min(GEOMETRY_BASES, SIZES["n_cal"])))
    cal = merged(staged("CAL", maxima))
    cuts = freeze_cuts(cal)
    read = reader(cuts)
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold = merged(staged("HOLD", read))
    table = hold_rows(cuts, hold)
    risk = attained_risk(table)
    save("HOLD", table)
    save("HOLD_PAIRED", paired_rows("HOLD", null_groups(hold), risk))
    write_json(output / "SEAL.json", dict(
        status="CUTOFFS_AND_NULL_PANELS_SAVED_BEFORE_ALT", design_hash=design_hash(),
        cutoffs={cell_name(cell): cutoff for cell, (cutoff, _) in cuts.items()}, files=i03.file_digests(output)))
    hits, signal = map(merged, zip(*staged("ALT", read)))
    save("OUTCOMES", outcome_rows(cuts, hits, risk))
    save("PAIRED", paired_rows("ALT", alt_groups(hits), risk))
    save("DELIVERED", delivered_rows(signal))
    save("COST", costs)


def main(argv=None):
    """Command-line entry point: 0 completed, 3 blocked before any final draw, 4 stopped at a resource limit."""
    begun = time.perf_counter()
    parser = argparse.ArgumentParser(description="F28-I13 score metrics after causal RMS under a correlation flip.")
    modes = parser.add_subparsers(dest="mode", required=True)
    dev = modes.add_parser("dev", help="time every frame and role on DEV keys and write the binding")
    pilot = modes.add_parser("pilot", help="draw FIT, CAL, HOLD and ALT behind a reviewed design and binding")
    for command in (dev, pilot):
        command.add_argument("--output", type=Path, required=True, help="new output directory")
    pilot.add_argument("--binding", type=Path, required=True, help="BINDING.json of the reviewed DEV run")
    pilot.add_argument("--binding-sha256", required=True, help="digest of the binding that was reviewed")
    pilot.add_argument("--design-sha256", required=True, help="digest of the DEV DESIGN.json that was reviewed")
    pilot.add_argument("--max-seconds", type=float, required=True, help="ceiling on elapsed plus projected seconds")
    pilot.add_argument("--max-rss-mb", type=float, required=True, help="ceiling on peak resident memory in MiB")
    args = parser.parse_args(argv)
    final, gate, invocation = args.mode == "pilot", None, dict(mode=args.mode)
    if args.output.exists():
        parser.error("need a new output directory")
    if final:
        if not all(0.0 < limit < math.inf for limit in (args.max_seconds, args.max_rss_mb)):
            parser.error("--max-seconds and --max-rss-mb must be finite and positive")
        try:
            binding = reviewed_binding(args.binding, args.binding_sha256, args.design_sha256)
        except GateError as error:
            parser.error(str(error))
        guard = Guard(args.max_seconds, args.max_rss_mb, begun)
        gate = resource_gate(guard, binding)
        invocation.update(binding_sha256=args.binding_sha256, design_sha256=args.design_sha256)
    args.output.mkdir(parents=True)
    write_json(args.output / "DESIGN.json", dict(design(), design_hash=design_hash()))

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status, code, stopped = i03.COMPLETE if final else i03.DEV_COMPLETE, 0, None
    try:
        if not final:
            run_dev(args.output, save, begun)
        elif gate["passed"]:
            run_pilot(args.output, save, lambda role: guard.check())
        else:
            status, code = BLOCKED, 3
    except ResourceLimit as limit:
        status, code, stopped = "STOPPED_AT_A_RESOURCE_LIMIT", 4, str(limit)
    write_json(args.output / "STATUS.json", dict(
        status=status, gate=gate, stopped=stopped, invocation=invocation, peak_rss_mb=peak_rss_mb(),
        elapsed_seconds=time.perf_counter() - begun, files=i03.file_digests(args.output)))
    if not final:
        for name in ("DESIGN.json", "BINDING.json"):
            print(f"{name} sha256 {file_digest(args.output / name)}", file=sys.stderr, flush=True)
    print(status, file=sys.stderr, flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

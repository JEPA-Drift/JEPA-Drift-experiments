"""December 28 IA F28-I03: the C15 RMS x Schur banks on two fresh K20 frames under weaker and shorter shifts.

Commands, in two separate invocations:
  python -m experiments.dec28_ia_f28_i03 profile --output DEV
  python -m experiments.dec28_ia_f28_i03 pilot --output PILOT --binding DEV/BINDING.json
      --binding-sha256 DIGEST --max-seconds CEILING
Scores: the four C15 banks, unchanged. One frozen FIT centre and one static map G0 per frame serve all four arms.
RMS: the divisors of day t read days t - 32..t - 1 only, padded with FIT mean squares.
Schur: the covariance is estimated on days 1..64 of the rows each arm really reads and is frozen before day 65. Under
START those days already carry the nuisance, so that covariance is not a clean one.
Scopes: BROAD5 takes the largest strict cutoff over CLEAN, START and the steps on days 96, 126 and 158. C15_SUBSET3
takes the last three only, from the same CAL paths, so CLEAN and START lie outside its null scope.
Shift: one MIXED vector per frame, half the C15 vector, on days 126..157 or 126..189, with both signs on each base.
Limits: synthetic Gaussian rows; the two frames share the spectrum and the market axis, and differ in the residual
axes, FIT, shift direction and keyed roles. Frames are never pooled, and nothing is chosen on HOLD or ALT.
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

from experiments import dec27_ia_c15 as c15
from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.dec26_ia_schur import design_record as schur_design
from experiments.dec26_ia_schur import (
    CLEAN, COHORTS, EPOCH_ALARM, NO_SHIFT, PREALARM, START, UNMATCHED, cohort_columns, maxima, target_shifts,
    unshifted_rows)
from experiments.dec27_ia_c05 import DECISION, KEY_ROLES, PROBE_ALT, PROBE_NULL, SYNCHRONOUS
from experiments.dec27_ia_c05 import study_cells as c05_cells
from experiments.dec27_ia_c07_run import WallCeilingError, WallClock, no_check, write_json
from experiments.dec27_ia_c14_calibration_scope import GateError, file_digest
from experiments.ia_day_design import K20, STREAMS, STRONG_J, Observed, Source, daily_j, read_only, root_seed
from experiments.ia_day_large_dimension import peak_rss_mb
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import Operators
from experiments.ia_day_precondition_run import TRUTH_ACCESS, calibrate
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, ONSET, day_counts
from experiments.pca_info_direction_transfer import first_hits
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

TASK, STAGE, ALPHA = "F28-I03", "IA_DEC28_F28_I03_RMS_SCHUR_FRESH_FRAMES", c15.ALPHA
FRAMES = MappingProxyType(dict(FRAME_1=202612280301, FRAME_2=202612280302))
SIZES = MappingProxyType(dict(n_cal=512, n_hold=1024, n_alt=128))
SCHEDULES, ALT_SCHEDULES = (CLEAN, START, *c15.SCHEDULES), (CLEAN, START, SYNCHRONOUS)
BROAD, SUBSET = "BROAD5", "C15_SUBSET3"
SCOPES = MappingProxyType({BROAD: SCHEDULES, SUBSET: c15.SCHEDULES})
NULL_SCOPE = MappingProxyType({
    BROAD: "CLEAN, DAY-1 NUISANCE AND NUISANCE STEPS ON DAYS 96, 126 AND 158",
    SUBSET: "NUISANCE STEPS ON DAYS 96, 126 AND 158 ONLY; CLEAN AND DAY-1 NUISANCE ARE NOT COVERED"})
TARGET, AMPLITUDE, DURATIONS, NO_EPISODE = "MIXED", 0.5, (32, 64), 0
PROBE_BATCHES, PROBES = 4, MappingProxyType(dict(
    CAL=(PROBE_NULL, BATCH_PATHS, len(SCHEDULES)), HOLD=(PROBE_NULL, BATCH_PATHS, len(SCHEDULES)),
    ALT=(PROBE_ALT, BATCH_PATHS // 2, 2 * len(DURATIONS) * len(ALT_SCHEDULES))))
RECALL, LOSS = "USEFUL_RECALL", "CAPPED_LOSS"
HASHES = ("frame_sha256", "fit_sha256", "map_sha256", "shift_sha256")
TRANSFORMS = MappingProxyType(dict(OFF="STATIC_G0", ON="DYNAMIC_G0"))
SIGNAL = ("DELIVERED_SHIFT_NORM", "LAST_DAY_SHIFT_NORM", "ALIGNED_SHIFT", "PAIRED_HALF_DIFFERENCE_NORM")
SIGNAL_UNIT = "STATIC_G0 COORDINATES: ONE UNIT IS ONE WHITENED FIT SD PER DAY; RMS ROWS ARE V / R_T IN THE SAME MAP"
NOT_KL = "MEAN SHIFT SIZE, NOT A KL; IT IGNORES THE NOISE COVARIANCE OF ITS STREAM AND IS NOT INFORMATION"
KL_MEANING = "GAUSSIAN KL IN NATS PER DAY UNDER THE TRUE COVARIANCE; GIVEN THE PAST, EQUAL FOR RAW AND RMS ROWS"
NOTICE = "CONDITIONAL ON ONE FRAME, ONE FIT, ONE SHIFT DIRECTION AND THE FROZEN CAL CUTOFFS; FRAMES ARE NOT POOLED"
DEV_COMPLETE, COMPLETE = "DEV_PROFILE_COMPLETE", "COMPLETE"
BLOCKED = "BLOCKED_BY_THE_RUNTIME_GATE_BEFORE_ANY_FINAL_DRAW"
REFUSED = "REFUSED_FRAME_OR_FIT_DIFFERS_FROM_THE_BINDING"
REPO = Path(__file__).resolve().parents[1]
CODE = (
    "experiments/dec28_ia_f28_i03.py", "experiments/dec27_ia_c15.py", "experiments/dec27_ia_c05.py",
    "experiments/dec27_ia_c06.py", "experiments/dec26_ia_schur.py", "experiments/dec26_ia_i15.py",
    "experiments/ia_day_joint.py", "experiments/ia_day_precondition.py", "experiments/ia_day_precondition_run.py",
    "experiments/ia_day_design.py", "experiments/pca_info_direction.py", "experiments/pca_info_direction_run.py",
    "experiments/pca_info_direction_transfer.py", "experiments/pca_joint_channel_run.py",
    "experiments/pca_scale_invariant.py", "experiments/pca_scale_invariant_run.py",
    "experiments/pca_ia_continuous.py", "experiments/audit_shape_runner.py", "jepadrift/sim.py",
    "jepadrift/stats/covariance.py", "jepadrift/stats/intervals.py")


@dataclass(frozen=True, eq=False)
class Frame:
    """One frame: C15 source and operators, the five null cells and the raw (K,) half shift of generator truth."""
    name: str
    source: Source
    operators: Operators
    cells: MappingProxyType
    shift: np.ndarray

    @property
    def study(self):
        """(Source, Operators, cells) in the argument order of the C15 cohort."""
        return self.source, self.operators, self.cells


def study_cells():
    """{schedule: cell} of the five null schedules, each cell exactly as C05 declares it."""
    cells = c05_cells()
    return MappingProxyType({name: cells[name] for name in SCHEDULES})


def make_frame(name, seed):
    """Frame of one seed; its shift is half the C15 MIXED vector at base 0 of the FRAME target key."""
    source, operators, _ = c15.make_study(seed)
    cells = study_cells()
    strong = target_shifts(source, cells[CLEAN], "FRAME", (0,))[TARGET][0]
    return Frame(name, source, operators, cells, read_only(AMPLITUDE * strong))


def array_digest(*arrays):
    """SHA-256 of the shapes and little-endian float64 bytes of some arrays, in order."""
    digest = hashlib.sha256()
    for array in arrays:
        values = np.ascontiguousarray(array, dtype="<f8")
        digest.update(repr(values.shape).encode() + values.tobytes())
    return digest.hexdigest()


def frame_rows(frames):
    """One row per frame: digests of population, FIT, static map and shift, then the centre and amplitude rules."""
    rows = []
    for name, frame in frames.items():
        population, fit, operators = frame.source.population, frame.source.fit, frame.operators
        unscaled = np.ones((1, LENGTH, frame.source.width))
        rows.append(dict(
            frame=name, seed=frame.source.seed, width=frame.source.width, fit_days=len(fit.rows),
            frame_sha256=array_digest(population.vectors, population.values),
            fit_sha256=array_digest(fit.rows, fit.center, fit.scale),
            map_sha256=array_digest(operators.fitted["G0"].whitener, operators.initial["DYNAMIC"]),
            shift_sha256=array_digest(frame.shift), centre=c15.FIT_CENTRE,
            centre_rule="SCORES AND RMS USE V = (X - M0) / D0 ABOUT ZERO; NO MONITORED DAY MOVES THE CENTRE",
            canonical_fit_mean_max_abs=float(np.abs(fit.rows.mean(axis=0)).max()), target=TARGET,
            shift_amplitude=AMPLITUDE, shift_clean_kl_per_day=float(
                daily_j(population, frame.shift[None], unscaled)[0, ONSET - 1]),
            c15_clean_kl_per_day=STRONG_J, shift_access=TRUTH_ACCESS))
    return rows


def make_frames():
    """({name: Frame}, FRAMES rows) of the declared seeds; a digest shared by two frames raises."""
    frames = {name: make_frame(name, seed) for name, seed in FRAMES.items()}
    table = frame_rows(frames)
    for column in HASHES:
        if len({row[column] for row in table}) != len(table):
            raise ValueError(f"two frames share their {column}")
    return frames, table


def frame_digests(table):
    """{frame: {digest name: value}} of the FRAMES rows, as stored in the binding."""
    return {row["frame"]: {name: row[name] for name in HASHES} for row in table}


def shifted_days(duration):
    """Index slice of the shifted days 126..125 + duration."""
    return slice(ONSET - 1, ONSET - 1 + duration)


def episode_paths(source, rows, shift, duration):
    """Observed plus then minus paths: one raw (K,) shift on the episode days only, added after the nuisance scale."""
    change, both, days = shift / source.fit.scale, np.concatenate([rows, rows]), shifted_days(duration)
    both[:len(rows), days] += change
    both[len(rows):, days] -= change
    return Observed(read_only(both), source.fit)


def null_readings(frame, role, n, read, check=no_check):
    """{(schedule, arm): read(arm, path), bases last} of one null role through the unchanged C15 cohort and banks."""
    return c15.null_readings(*frame.study, role, n, read, check)


def signal_terms(frame, observed, duration):
    """{rms: {quantity: (2 signs, B)}} of the shift that reaches each stream through the divisors of its own path."""
    whitener, days = frame.operators.fitted["G0"].whitener, shifted_days(duration)
    change, terms = frame.shift / frame.source.fit.scale, {}
    axis = whitener @ change / np.linalg.norm(whitener @ change)
    for rms, transform in TRANSFORMS.items():
        rows, divisors = frame.operators.transform(transform, observed.rows)
        delivered = (change / divisors[:, days]) @ whitener.T
        size, (plus, minus) = np.linalg.norm(delivered, axis=2), np.split(rows[:, days], 2)
        half = np.linalg.norm(plus - minus, axis=2).mean(axis=1) / 2.0
        values = (size.mean(axis=1), size[:, -1], (delivered @ axis).mean(axis=1), np.concatenate([half, half]))
        terms[rms] = {name: value.reshape(2, -1) for name, value in zip(SIGNAL, values)}
    return terms


def alt_readings(frame, role, n, read, check=no_check):
    """({(schedule, days, arm): (scopes, 2 signs, n)}, {(schedule, days, rms): {quantity: (2, n)}}) of one ALT role."""
    hits, signal, (source, operators, cells) = {}, {}, frame.study
    for start, schedule in product(range(0, n, BATCH_PATHS // 2), ALT_SCHEDULES):
        check(role)
        bases = range(start, min(start + BATCH_PATHS // 2, n))
        rows, truth = unshifted_rows(source, cells[schedule], role, bases)
        information = daily_j(source.population, np.tile(frame.shift, (len(bases), 1)), truth.scale)
        for duration in DURATIONS:
            observed = episode_paths(source, rows, frame.shift, duration)
            for arm, path in c15.arm_paths(operators, observed, role).items():
                values = read(arm, path).reshape(-1, 2, len(bases))
                hits.setdefault((schedule, duration, arm), []).append(values)
            kl = information[:, shifted_days(duration)].mean(axis=1)
            for rms, group in signal_terms(frame, observed, duration).items():
                store = signal.setdefault((schedule, duration, rms), {})
                for name, values in dict(group, KL=np.stack([kl, kl])).items():
                    store.setdefault(name, []).append(values)
    return joined(hits), {key: joined(group) for key, group in signal.items()}


def freeze_cuts(cal):
    """{arm: {scope: the 5% cut record}}: per scope, the largest strict schedule cutoff of the same CAL maxima."""
    return MappingProxyType({arm: MappingProxyType({
        scope: next(record for record in calibrate({name: cal[name, arm] for name in schedules})
                    if record["nominal_alpha"] == ALPHA)
        for scope, schedules in SCOPES.items()}) for arm in c15.ARMS})


def reader(cuts):
    """read(arm, path): (scopes, paths) first strict hit days of one bank at both frozen cutoffs."""
    def read(arm, path):
        return first_hits(path, tuple(cuts[arm].values()))

    return read


def scope_columns(scope, record):
    """Calibration scope with its null scope, cutoff and every schedule that binds it."""
    binding = [name for name in SCOPES[scope] if record[f"cutoff_{name.lower()}"] == record["cutoff"]]
    return dict(
        scope=scope, null_scope=NULL_SCOPE[scope], nominal_alpha=ALPHA, cutoff=record["cutoff"],
        attainable=record["attainable"], binding_schedules="+".join(binding))


def calibration_rows(name, cuts, cal):
    """One CAL row per arm and scope: events on all five schedules, the frozen cutoff and its change across scopes."""
    rows = []
    for arm, records in cuts.items():
        broad, subset = (records[scope] for scope in SCOPES)
        for scope, record in records.items():
            rows.append(dict(
                notice=NOTICE, frame=name, **cohort_columns("CAL", record["n_cal"], SIZES), **c15.labels(arm),
                **{f"cal_events_{key.lower()}": quiet_risk(cal[key, arm], record["cutoff"])[0] for key in SCHEDULES},
                **scope_columns(scope, record), rank_k=record["rank_k"], decision=DECISION,
                **{f"cutoff_{key.lower()}": broad[f"cutoff_{key.lower()}"] for key in SCHEDULES},
                broad_minus_subset_cutoff=broad["cutoff"] - subset["cutoff"]))
    return rows


def hold_rows(name, cuts, hold):
    """One HOLD row per schedule, arm and scope: first-hit counts, then attained risk with Wilson bounds."""
    rows = []
    for (schedule, arm), blocks in hold.items():
        for scope, days in zip(SCOPES, blocks):
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            rows.append(dict(
                notice=NOTICE, frame=name, **cohort_columns("HOLD", n, SIZES), target=NO_SHIFT, schedule=schedule,
                **c15.labels(arm), events=events, prealarms=int(((days > 0) & (days < ONSET)).sum()),
                **{f"null_first_hits_in_{d}_day_window": int(((days >= ONSET) & (days < ONSET + d)).sum())
                   for d in DURATIONS},
                **scope_columns(scope, cuts[arm][scope]), in_calibration_scope=schedule in SCOPES[scope],
                risk=events / n, wilson_lower=lower, wilson_upper=upper, risk_minus_nominal=events / n - ALPHA))
    return rows


def by_cell(risk):
    """{(scope, schedule, arm): HOLD row} of one frame."""
    return {(row["scope"], row["schedule"], row["arm"]): row for row in risk}


def episode_endpoint(days, duration):
    """(category, loss): USEFUL before the offset with loss day - 125, LATE after it; every other loss is the cap."""
    category, _ = endpoint(days)
    category = np.where((category == "USEFUL") & (days >= ONSET + duration), "LATE", category)
    return category, np.where(category == "USEFUL", days - ONSET + 1, duration)


def episode_values(days, duration):
    """{outcome: (n,)} of hit days (2, n), both signs averaged within their base."""
    category, loss = episode_endpoint(days, duration)
    return {RECALL: (category == "USEFUL").mean(axis=0), LOSS: loss.mean(axis=0),
            PREALARM: (category == "PRE_ONSET").mean(axis=0)}


def reading(days, duration):
    """First-hit partition, total capped loss and delay among useful hits of some hit days."""
    category, loss = episode_endpoint(days, duration)
    useful = category == "USEFUL"
    return dict(
        day_counts(category), total_capped_loss=int(loss.sum()),
        mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan)


def outcome_rows(name, cuts, hits, risk):
    """One ALT row per schedule, duration, arm and scope: pooled and signed counts, HOLD risk, then base estimates."""
    held, rows = by_cell(risk), []
    for (schedule, duration, arm), blocks in hits.items():
        for scope, days in zip(SCOPES, blocks):
            null, signed = held[scope, schedule, arm], zip(("plus", "minus"), days)
            rows.append(dict(
                notice=NOTICE, frame=name, **cohort_columns("ALT", days.shape[1], SIZES), target=TARGET,
                shift_amplitude=AMPLITUDE, schedule=schedule, episode_days=duration, first_shift_day=ONSET,
                last_shift_day=ONSET - 1 + duration, loss_cap=duration, **c15.labels(arm), n_paths=days.size,
                **reading(days, duration),
                **{f"{sign}_{key}": value for sign, part in signed for key, value in reading(part, duration).items()},
                **scope_columns(scope, cuts[arm][scope]), in_calibration_scope=schedule in SCOPES[scope],
                hold_events=null["events"], hold_bases=null["actual_bases"], hold_risk=null["risk"],
                hold_wilson_lower=null["wilson_lower"], hold_wilson_upper=null["wilson_upper"],
                hold_first_hits_in_window=null[f"null_first_hits_in_{duration}_day_window"],
                **{f"{outcome.lower()}_{stat}": value for outcome, values in episode_values(days, duration).items()
                   for stat, value in mean_interval(values).items()}, comparison=UNMATCHED))
    return rows


def hold_cells(hold):
    """{(scope, schedule, no episode): {EPOCH_ALARM: (arms, n)}} of the HOLD hit days."""
    return {(scope, schedule, NO_EPISODE): {
        EPOCH_ALARM: np.stack([(hold[schedule, arm][index] > 0).astype(float) for arm in c15.ARMS])}
        for (index, scope), schedule in product(enumerate(SCOPES), SCHEDULES)}


def alt_cells(hits):
    """{(scope, schedule, days): {outcome: (arms, n)}} of the ALT hit days, signs averaged within a base first."""
    cells = {}
    for (index, scope), schedule, duration in product(enumerate(SCOPES), ALT_SCHEDULES, DURATIONS):
        arms = [episode_values(hits[schedule, duration, arm][index], duration) for arm in c15.ARMS]
        cells[scope, schedule, duration] = {name: np.stack([values[name] for values in arms]) for name in arms[0]}
    return cells


def pairing(role, change):
    """(signs per base, denominator and interval columns) of per-base differences (n,) in one role."""
    signs = 1 if role == "HOLD" else 2
    return signs, dict(
        n_paths=signs * len(change), n_nonzero=int(np.count_nonzero(change)), **mean_interval(change),
        paired_unit="KEYED_BASE" if signs == 1 else "KEYED_BASE_AFTER_SIGN_AVERAGE", status="EXPLORATORY")


def arm_contrasts(name, role, cells, risk):
    """The five paired C15 contrasts per scope, schedule, duration and outcome beside all four arm totals."""
    held, rows = by_cell(risk), []
    for ((scope, schedule, duration), group), (contrast, weights) in product(cells.items(), c15.CONTRASTS.items()):
        for outcome, values in group.items():
            change = np.array(weights) @ values
            signs, columns = pairing(role, change)
            rows.append(dict(
                notice=NOTICE, frame=name, **cohort_columns(role, len(change), SIZES), scope=scope,
                schedule=schedule, episode_days=duration, contrast=contrast, outcome=outcome,
                **{f"total_{arm.lower()}": int(signs * row.sum()) for arm, row in zip(c15.ARMS, values)},
                **{f"hold_events_{arm.lower()}": held[scope, schedule, arm]["events"] for arm in c15.ARMS},
                **columns, comparison=UNMATCHED, reading=c15.READING))
    return rows


def scope_contrasts(name, role, cells, cuts):
    """Paired BROAD5 minus C15_SUBSET3 difference of every arm on the same paths and scores, with both cutoffs."""
    rows = []
    for (schedule, duration), (index, arm) in product(dict.fromkeys(key[1:] for key in cells), enumerate(c15.ARMS)):
        broad, subset = (cells[scope, schedule, duration] for scope in SCOPES)
        for outcome in broad:
            change = broad[outcome][index] - subset[outcome][index]
            signs, columns = pairing(role, change)
            rows.append(dict(
                notice=NOTICE, frame=name, **cohort_columns(role, len(change), SIZES), **c15.labels(arm),
                schedule=schedule, episode_days=duration, contrast=f"{BROAD}_MINUS_{SUBSET}", outcome=outcome,
                schedule_in_subset_scope=schedule in SCOPES[SUBSET],
                total_broad=int(signs * broad[outcome][index].sum()),
                total_subset=int(signs * subset[outcome][index].sum()), **columns,
                broad_cutoff=cuts[arm][BROAD]["cutoff"], subset_cutoff=cuts[arm][SUBSET]["cutoff"]))
    return rows


def duration_rows(name, cells, hits):
    """Paired 64- minus 32-day recall per scope, schedule and arm; hits before the first offset must coincide."""
    rows, (short, long) = [], DURATIONS
    for (row, scope), schedule, (index, arm) in product(enumerate(SCOPES), ALT_SCHEDULES, enumerate(c15.ARMS)):
        recall = [cells[scope, schedule, duration][RECALL][index] for duration in DURATIONS]
        first = [hits[schedule, duration, arm][row] for duration in DURATIONS]
        shared = [np.where(days < ONSET + short, days, -1) for days in first]
        _, columns = pairing("ALT", recall[1] - recall[0])
        rows.append(dict(
            notice=NOTICE, frame=name, **cohort_columns("ALT", len(recall[0]), SIZES), **c15.labels(arm),
            scope=scope, schedule=schedule, contrast=f"DAYS_{long}_MINUS_DAYS_{short}", outcome=RECALL,
            **{f"total_{duration}": int(2 * values.sum()) for duration, values in zip(DURATIONS, recall)},
            n_paths_differing_before_first_offset=int((shared[0] != shared[1]).sum()), **columns,
            loss_note="CAPPED LOSSES HAVE DIFFERENT CAPS AND ARE NOT SUBTRACTED"))
    return rows


def signal_rows(name, signal):
    """One row per schedule, duration and stream: the retained mean shift in G0 units, then the Gaussian KL."""
    rows = []
    for (schedule, duration, rms), group in signal.items():
        reference = signal[schedule, duration, "OFF"][SIGNAL[0]].mean()
        rows.append(dict(
            notice=NOTICE, frame=name, **cohort_columns("ALT", group["KL"].shape[1], SIZES), target=TARGET,
            shift_amplitude=AMPLITUDE, schedule=schedule, episode_days=duration, first_shift_day=ONSET,
            last_shift_day=ONSET - 1 + duration, physical_rms=rms, stream=c15.INPUT[rms], n_paths=group["KL"].size,
            signal_unit=SIGNAL_UNIT, signal_meaning=NOT_KL,
            **{f"{key.lower()}_{stat}": value for key in SIGNAL
               for stat, value in mean_interval(group[key].mean(axis=0)).items()},
            **{f"{sign}_{key.lower()}": float(values.mean()) for key in SIGNAL
               for sign, values in zip(("plus", "minus"), group[key])},
            share_of_raw_shift_norm=float(group[SIGNAL[0]].mean() / reference),
            kl_per_day=float(group["KL"].mean()), kl_meaning=KL_MEANING, access=TRUTH_ACCESS))
    return rows


def probe(frame, role, read):
    """(readings, PROFILE row) of one final role of one frame, timed on its DEV keys."""
    probe_role, bases, copies = PROBES[role]
    cohort, start = alt_readings if role == "ALT" else null_readings, time.perf_counter()
    readings = cohort(frame, probe_role, PROBE_BATCHES * bases, read)
    per_batch, planned = (time.perf_counter() - start) / PROBE_BATCHES, SIZES[COHORTS[role][1]]
    batches = -(-planned // bases)
    return readings, dict(
        frame=frame.name, workload=role, probe_role=probe_role, probe_bases=PROBE_BATCHES * bases,
        bases_per_batch=bases, seconds_per_batch=per_batch, planned_bases=planned, planned_batches=batches,
        planned_scored_paths=planned * copies, workload_projected_seconds=per_batch * batches)


def profile_rows(frames, setup, begun):
    """Six PROFILE rows, one per frame and final role; DEV cutoffs only exercise the hit reader and are discarded."""
    rows = []
    for frame in frames.values():
        null_readings(frame, PROBE_NULL, BATCH_PATHS, maxima)
        cal, row = probe(frame, "CAL", maxima)
        read = reader(freeze_cuts(cal))
        rows += [row, probe(frame, "HOLD", read)[1], probe(frame, "ALT", read)[1]]
    projected = setup + sum(row["workload_projected_seconds"] for row in rows)
    common = dict(
        setup_seconds=setup, pilot_projected_seconds=projected, profile_elapsed_seconds=time.perf_counter() - begun,
        peak_rss_mb=peak_rss_mb())
    return [dict(row, **common) for row in rows]


def design():
    """JSON-ready frozen plan, sources and environment included; its digest ties a DEV profile to its pilot."""
    base = schur_design(next(iter(FRAMES.values())), study_cells(), SIZES, None, True)
    roots = {name: {role: {stream: str(root_seed(seed, K20, role, stream)) for stream in STREAMS}
                    for role in KEY_ROLES} for name, seed in FRAMES.items()}
    flat = [root for frame in roots.values() for group in frame.values() for root in group.values()]
    return dict(
        {name: base[name] for name in ("width", "batch_paths", "data", "cohorts", "fit", "schedules")}, task=TASK,
        stage=STAGE, status="EXPLORATORY_PILOT", frames=dict(FRAMES), sizes=dict(SIZES), notice=NOTICE,
        environment=dict(python=platform.python_version(), numpy=np.__version__, pandas=pd.__version__),
        code={name: file_digest(REPO / name) for name in CODE},
        keys=dict(roots=roots, all_roots_distinct=len(set(flat)) == len(flat), rule=base["keys"]["rule"],
                  pairing="SCHEDULE, DURATION, ARM, SCOPE AND SIGN ARE ABSENT FROM EVERY KEY"),
        scorer=dict(
            arms={arm: c15.labels(arm) for arm in c15.ARMS}, source="experiments/dec27_ia_c15.py arm_paths",
            centre="ONE FROZEN FIT MEAN PER FRAME FOR ALL ARMS; ZERO IN BOTH REPRESENTATIONS",
            rms="COORDINATE RMS OF DAYS T - 32..T - 1, PADDED WITH FIT MEAN SQUARES",
            schur="LEDOIT_WOLF OF DAYS 1..64 OF THE ROWS THE ARM READS, FROZEN BEFORE DAY 65",
            start_prefix="UNDER START THE NUISANCE IS PRESENT FROM DAY 1 AND ENTERS THAT COVARIANCE",
            access="CANONICAL ROWS AND THE FROZEN FIT; NO TRUE COVARIANCE, SCHEDULE, TARGET, ONSET OR OFFSET"),
        calibration=dict(
            alpha=ALPHA, scopes={scope: list(names) for scope, names in SCOPES.items()}, null_scope=dict(NULL_SCOPE),
            rule="PER FRAME, ARM AND SCOPE, THE LARGEST SCHEDULE CUTOFF; K = CEIL((N + 1)(1 - ALPHA))",
            decision=DECISION),
        alternative=dict(
            target=TARGET, amplitude=AMPLITUDE, schedules=ALT_SCHEDULES, onset=ONSET, episode_days=DURATIONS,
            vector="HALF THE C15 MIXED RAW VECTOR AT BASE 0 OF THE FRAME TARGET KEY; ONE VECTOR FOR ALL BASES",
            information="HALF THE VECTOR CARRIES ONE QUARTER OF THE C15 CLEAN DAILY KL",
            pairing="BOTH DURATIONS AND SIGNS SHARE INNOVATIONS, NUISANCE AND RAW SHIFT; THE NUISANCE STAYS ON"),
        endpoints=dict(
            useful="FIRST HIT ON A SHIFTED DAY", prealarm="FIRST HIT ON DAYS 65..125", late="AFTER THE OFFSET",
            loss="DAY - 125 FOR A USEFUL HIT, ELSE THE EPISODE DURATION", delay="MEAN LOSS OF USEFUL HITS ONLY"),
        signal=dict(quantities=SIGNAL, unit=SIGNAL_UNIT, meaning=NOT_KL, kl=KL_MEANING, access=TRUTH_ACCESS),
        contrasts={name: dict(zip(c15.ARMS, weights)) for name, weights in c15.CONTRASTS.items()},
        profile=dict(roles=(PROBE_NULL, PROBE_ALT), probe_batches=PROBE_BATCHES, workloads="EACH FRAME AND ROLE"),
        uncertainty="WILSON 95 ON HOLD; NORMAL 95 OVER BASES AFTER SIGN AVERAGING; NO MULTIPLICITY CORRECTION",
        limits=(
            "FRAMES SHARE THE SPECTRUM AND THE MARKET AXIS; THEY DIFFER IN RESIDUAL AXES, FIT, SHIFT AND ROLES",
            "ONE DIRECTION PER FRAME: INTERVALS DO NOT COVER OTHER DIRECTIONS, FITS OR FRAMES",
            "COMMON NOMINAL RISK IS NOT MATCHED ATTAINED RISK", "GARCH-T7 IS NOT RUN HERE"),
        order="FRAMES, CAL, CALIBRATION, HOLD, HOLD TABLES, ALT, ALT TABLES")


def design_hash():
    """SHA-256 of the canonical JSON plan."""
    return hashlib.sha256(json.dumps(design(), sort_keys=True).encode("utf-8")).hexdigest()


def file_digests(directory):
    """{file name: SHA-256} of the files of one output directory."""
    return {path.name: file_digest(path) for path in sorted(directory.iterdir()) if path.is_file()}


def reviewed_binding(path, digest):
    """The reviewed BINDING.json of an intact DEV profile of this exact plan; GateError on anything else."""
    if not path.is_file() or file_digest(path) != digest:
        raise GateError("the binding is missing or is not the reviewed file")
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("status") != DEV_COMPLETE or record.get("design_hash") != design_hash():
        raise GateError("the binding has another design, code, environment or size plan")
    found = file_digests(path.parent)
    if any(found.get(name) != value for name, value in record["files"].items()):
        raise GateError("a DEV table changed after the binding was written")
    return record


def run_profile(output, save, begun):
    """Draw DEV roles only, then write BINDING.json last, so its presence marks a completed profile."""
    frames, table = make_frames()
    setup = time.perf_counter() - begun
    save("FRAMES", table)
    rows = profile_rows(frames, setup, begun)
    save("PROFILE", rows)
    write_json(output / "BINDING.json", dict(
        status=DEV_COMPLETE, task=TASK, design_hash=design_hash(), frames=frame_digests(table),
        workloads={f"{row['frame']}/{row['workload']}": row["workload_projected_seconds"] for row in rows},
        projected_seconds=rows[0]["pilot_projected_seconds"], files=file_digests(output)))


def run_pilot(binding, save, check):
    """Save CALIBRATION of both frames before any HOLD draw and every HOLD table before any ALT draw."""
    frames, table = make_frames()
    if frame_digests(table) != binding["frames"]:
        raise GateError("a frame, FIT, map or shift differs from the reviewed binding")
    save("FRAMES", table)
    cuts, risk, tables = {}, {}, {}

    def add(name, rows):
        tables.setdefault(name, []).extend(rows)

    def flush():
        while tables:
            name = next(iter(tables))
            save(name, tables.pop(name))

    for name, frame in frames.items():
        cal = null_readings(frame, "CAL", SIZES["n_cal"], maxima, check)
        cuts[name] = freeze_cuts(cal)
        add("CALIBRATION", calibration_rows(name, cuts[name], cal))
    flush()
    for name, frame in frames.items():
        hold = null_readings(frame, "HOLD", SIZES["n_hold"], reader(cuts[name]), check)
        risk[name], cells = hold_rows(name, cuts[name], hold), hold_cells(hold)
        add("HOLD", risk[name])
        add("HOLD_CONTRASTS", arm_contrasts(name, "HOLD", cells, risk[name]))
        add("HOLD_SCOPE", scope_contrasts(name, "HOLD", cells, cuts[name]))
    flush()
    for name, frame in frames.items():
        hits, signal = alt_readings(frame, "ALT", SIZES["n_alt"], reader(cuts[name]), check)
        cells = alt_cells(hits)
        add("OUTCOMES", outcome_rows(name, cuts[name], hits, risk[name]))
        add("ALT_CONTRASTS", arm_contrasts(name, "ALT", cells, risk[name]))
        add("ALT_SCOPE", scope_contrasts(name, "ALT", cells, cuts[name]))
        add("DURATION", duration_rows(name, cells, hits))
        add("SIGNAL", signal_rows(name, signal))
    flush()


def main(argv=None):
    """Command-line entry point: 0 completed, 3 blocked or refused before a final draw, 4 stopped at the ceiling."""
    begun = time.perf_counter()
    parser = argparse.ArgumentParser(description="F28-I03 C15 banks on two fresh frames and short episodes.")
    modes = parser.add_subparsers(dest="mode", required=True)
    profile = modes.add_parser("profile", help="time the DEV roles of both frames and write the binding")
    pilot = modes.add_parser("pilot", help="draw CAL, HOLD and ALT behind a reviewed binding")
    for command in (profile, pilot):
        command.add_argument("--output", type=Path, required=True, help="new output directory")
    pilot.add_argument("--binding", type=Path, required=True, help="BINDING.json of the reviewed DEV profile")
    pilot.add_argument("--binding-sha256", required=True, help="digest of the binding that was reviewed")
    pilot.add_argument("--max-seconds", type=float, required=True, help="ceiling on elapsed plus projected seconds")
    args = parser.parse_args(argv)
    final, invocation, gate, binding = args.mode == "pilot", dict(mode=args.mode), None, None
    if args.output.exists():
        parser.error("need a new output directory")
    if final:
        if not (math.isfinite(args.max_seconds) and args.max_seconds > 0.0):
            parser.error("--max-seconds must be finite and positive")
        try:
            binding = reviewed_binding(args.binding, args.binding_sha256)
        except GateError as error:
            parser.error(str(error))
        invocation.update(binding_sha256=args.binding_sha256, max_seconds=args.max_seconds)
    args.output.mkdir(parents=True)
    write_json(args.output / "DESIGN.json", dict(design(), design_hash=design_hash(), invocation=invocation))

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    status, code = COMPLETE, 0
    try:
        if not final:
            run_profile(args.output, save, begun)
            print(f"BINDING sha256 {file_digest(args.output / 'BINDING.json')}", file=sys.stderr, flush=True)
        else:
            clock = WallClock(begun, args.max_seconds)
            gate = clock.gate(binding["projected_seconds"])
            if gate["passed"]:
                run_pilot(binding, save, clock.check)
            else:
                status, code = BLOCKED, 3
    except GateError as error:
        print(error, file=sys.stderr, flush=True)
        status, code = REFUSED, 3
    except WallCeilingError as stop:
        status, code = f"STOPPED_AT_THE_CEILING_BEFORE_A_{stop}_BATCH", 4
    write_json(args.output / "STATUS.json", dict(
        status=status, gate=gate, elapsed_seconds=time.perf_counter() - begun, peak_rss_mb=peak_rss_mb(),
        files=file_digests(args.output)))
    print(status, file=sys.stderr, flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

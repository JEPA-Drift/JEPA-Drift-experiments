import argparse
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from experiments.jepa_cond.audit_metrics import event_outcomes, first_hits, rank_boundary
from experiments.jepa_cond.robust_signed import epoch_log_wealth, predictable_projections, signed_log_factors
from jepadrift.pipelines import save_fair_csv


DAYS, BURN, ONSET, HORIZON = 375, 32, 126, 125
ALPHA, MAGNITUDE, NULL_SIZE, ALT_SIZE = .05, .50, 512, 192
STRATA = ("CLEAN", "SCALE_SWITCH")
BLOCK_SIZE = 10
LOW_RANK, RIDGE, RESIDUAL_FLOOR = 5, 1e-8, 1e-3
BANK_ARMS = {"DIAGONAL": "FULL_HALF_DIAGONAL_PAST_HALF", "COVARIANCE": "FULL_HALF_COVARIANCE_PAST_HALF",
             "BLOCK": "FULL_HALF_BLOCK_PAST_HALF", "DIAGONAL_TARGET": "FULL_HALF_DIAGONAL_TARGET_PAST_HALF",
             "LOW_RANK_DIAGONAL": "FULL_HALF_LOW_RANK_DIAGONAL_PAST_HALF"}
MATCHED_SHRINKAGE = ("DIAGONAL", "COVARIANCE", "BLOCK")


def _block_solve(matrix, vector, size):
    """Solve each fixed consecutive axis block of a batched matrix against the matching vector slice."""
    n, width = vector.shape
    index = np.arange(width).reshape(width // size, size)
    blocks = matrix[:, index[:, :, None], index[:, None, :]]
    return np.linalg.solve(blocks, vector.reshape(n, width // size, size, 1)).reshape(n, width)


def _covariance_state(covariance):
    """Validate a batched covariance state; return its exactly symmetric part and the fixed relative ridge."""
    covariance = np.asarray(covariance, dtype=float)
    if (covariance.ndim < 2 or not covariance.size or covariance.shape[-1] != covariance.shape[-2]
            or not np.isfinite(covariance).all()):
        raise ValueError("covariance states must be finite, square, and non-empty")
    covariance = .5 * (covariance + np.swapaxes(covariance, -1, -2))
    trace = np.trace(covariance, axis1=-2, axis2=-1)
    if not np.all(trace > 0):
        raise ValueError("covariance states need a positive trace")
    return covariance, np.asarray(RIDGE * trace / covariance.shape[-1])


def diagonal_target_shrinkage(covariance):
    """Return .8 C + .2 (.5 C + .5 diag C) + RIDGE tr(C) / width I, i.e. .9 C + .1 diag C plus the ridge.

    No coefficient is fitted. The symmetric part of C is positive semidefinite and diag C is non-negative,
    so the strictly positive ridge makes the result symmetric positive definite by construction.
    """
    covariance, ridge = _covariance_state(covariance)
    eye = np.eye(covariance.shape[-1])
    variances = np.diagonal(covariance, axis1=-2, axis2=-1)
    target = .5 * covariance + .5 * (variances[..., None, :] * eye)
    return .8 * covariance + .2 * target + ridge[..., None, None] * eye


def low_rank_diagonal_parts(covariance):
    """Return the top-LOW_RANK eigen part, the floored residual variances, and the fixed relative ridge of C.

    The rank is truncated by index from ``np.linalg.eigh``, never by a variance threshold; kept eigenvalues
    are clipped at zero so round-off cannot make the low-rank part indefinite. The residual floor is
    RESIDUAL_FLOOR times the mean variance, so every residual variance is strictly positive.
    """
    covariance, ridge = _covariance_state(covariance)
    width = covariance.shape[-1]
    keep = width - min(LOW_RANK, width)
    values, vectors = np.linalg.eigh(covariance)
    values, vectors = np.maximum(values[..., keep:], 0.), vectors[..., keep:]
    low = (vectors * values[..., None, :]) @ np.swapaxes(vectors, -1, -2)
    low = .5 * (low + np.swapaxes(low, -1, -2))
    variances = np.diagonal(covariance, axis1=-2, axis2=-1)
    floor = RESIDUAL_FLOOR * variances.mean(axis=-1, keepdims=True)
    return low, np.maximum(variances - np.diagonal(low, axis1=-2, axis2=-1), floor), ridge


def low_rank_diagonal_shrinkage(covariance):
    """Return low + diag(residual) + RIDGE tr(C) / width I, symmetric positive definite by construction."""
    low, residual, ridge = low_rank_diagonal_parts(covariance)
    eye = np.eye(low.shape[-1])
    return low + residual[..., None, :] * eye + ridge[..., None, None] * eye


def direction_columns(*, block=None, diagonal_target=False, low_rank_diagonal=False):
    """Name the ``preconditioned_directions`` columns in order; DIAGONAL and COVARIANCE never move."""
    columns = ["DIAGONAL", "COVARIANCE"]
    if block is not None:
        columns.append("BLOCK")
    if diagonal_target:
        columns.append("DIAGONAL_TARGET")
    if low_rank_diagonal:
        columns.append("LOW_RANK_DIAGONAL")
    return tuple(columns)


def preconditioned_directions(paths, *, block=None, diagonal_target=False, low_rank_diagonal=False, timings=None):
    """Form matched diagonal, full, optional fixed-block, and optional regularized dense covariance directions.

    Every column for day d is built from the EWMA state before the day-d update. When ``timings`` is a dict,
    the wall-clock seconds spent forming each column's direction are added under its ``direction_columns``
    name, with the shared .8 C + .2 I shrinkage charged in full to every matched column, and the batch size
    is added under ``"PATHS"``; the shared EWMA update and forecast scaling are not timed.
    """
    paths = np.asarray(paths, dtype=float)
    if paths.ndim != 3 or not paths.size or not np.isfinite(paths).all():
        raise ValueError("directions need finite path-by-time-by-axis inputs")
    n, days, width = paths.shape
    if block is not None and (isinstance(block, (bool, np.bool_)) or not isinstance(block, (int, np.integer))
                              or block < 1 or width % block):
        raise ValueError("block size must be a positive integer dividing the axis width")
    columns = direction_columns(block=block, diagonal_target=diagonal_target, low_rank_diagonal=low_rank_diagonal)
    seconds = dict.fromkeys(columns, 0.)
    eye = np.eye(width)
    covariance = np.broadcast_to(eye, (n, width, width)).copy()
    mean = np.zeros((n, width))
    forecast = np.empty((n, days, len(columns)))
    for day in range(days):
        current = paths[:, day]
        started = perf_counter()
        shrinkage = .8 * covariance + .2 * eye
        shared = perf_counter() - started
        directions = []
        for column in columns:
            started = perf_counter()
            if column == "DIAGONAL":
                direction = mean / np.diagonal(shrinkage, axis1=-2, axis2=-1)
            elif column == "COVARIANCE":
                direction = np.linalg.solve(shrinkage, mean[..., None])[..., 0]
            elif column == "BLOCK":
                direction = _block_solve(shrinkage, mean, block)
            else:
                dense = diagonal_target_shrinkage if column == "DIAGONAL_TARGET" else low_rank_diagonal_shrinkage
                direction = np.linalg.solve(dense(covariance), mean[..., None])[..., 0]
            seconds[column] += perf_counter() - started + (shared if column in MATCHED_SHRINKAGE else 0.)
            directions.append(direction)
        directions = np.stack(directions, axis=1)
        variance = (directions * mean[:, None, :]).sum(axis=-1)
        numerators = (directions * current[:, None, :]).sum(axis=-1)
        forecast[:, day] = np.divide(numerators, np.sqrt(np.maximum(variance, 1e-12)),
                                     out=np.zeros_like(numerators), where=variance > 0)
        covariance = .95 * covariance + .05 * current[:, :, None] * current[:, None, :]
        mean = .95 * mean + .05 * current
    if timings is not None:
        timings["PATHS"] = timings.get("PATHS", 0) + n
        for column, spent in seconds.items():
            timings[column] = timings.get(column, 0.) + spent
    return forecast


def directional_banks(paths, burn=BURN, *, standardized=False, covariance=False, block=None,
                      diagonal_target=False, low_rank_diagonal=False, timings=None):
    """Use past-only raw scaling and a past-direction channel in equal start mixtures."""
    if (block is not None or diagonal_target or low_rank_diagonal) and not covariance:
        raise ValueError("block and regularized directions require the covariance comparison")
    raw, direction = predictable_projections(paths)
    def wealth(projection):
        return epoch_log_wealth(signed_log_factors(projection[:, burn:], soft=.30))

    full = wealth(raw)
    if covariance:
        options = dict(block=block, diagonal_target=diagonal_target, low_rank_diagonal=low_rank_diagonal)
        projected = preconditioned_directions(paths, timings=timings, **options)
        banks = {} if block is not None else {"RAW_FULL": full}
        for index, column in enumerate(direction_columns(**options)):
            banks[BANK_ARMS[column]] = np.logaddexp(full, wealth(projected[..., index:index + 1])) - np.log(2.)
        return banks
    direction, _ = predictable_projections(direction)
    adaptive = wealth(direction)
    if standardized:
        _, standardized_direction = predictable_projections(raw)
        standardized_direction, _ = predictable_projections(standardized_direction)
        adapted = wealth(standardized_direction)
        return {"RAW_FULL": full, "FULL_HALF_PAST_HALF": np.logaddexp(full, adaptive) - np.log(2.),
                "FULL_HALF_STANDARDIZED_PAST_HALF": np.logaddexp(full, adapted) - np.log(2.)}
    spread = np.linspace(0, raw.shape[2] - 1, 8, dtype=int)
    return {"RAW_SPREAD_8": wealth(raw[:, :, spread]), "RAW_FULL": full, "PAST_DIRECTION": adaptive,
            "FULL_HALF_PAST_HALF": np.logaddexp(full, adaptive) - np.log(2.)}


def _draw(width, role, stratum, count, namespace=522, rotation=None, *, student=False):
    for replica in range(count):
        rng = np.random.default_rng(np.random.SeedSequence([20261220, namespace, width, role, stratum, replica]))
        values = rng.normal(size=(DAYS, width))
        if student:
            values /= np.sqrt(rng.chisquare(3, size=(DAYS, 1)))
        if stratum:
            values[ONSET - 1:, :width // 2] *= .5
            values[ONSET - 1:, width // 2:] *= 1.8
            if rotation is not None:
                values[ONSET - 1:] = values[ONSET - 1:] @ rotation.T
        yield values


def _batched(values, count, shifts=None, *, standardized=False, covariance=False, block=None,
             diagonal_target=False, low_rank_diagonal=False, timings=None):
    samples = defaultdict(list)
    for start in range(0, count, 32):
        size = min(32, count - start)
        paths = np.stack([next(values) for _ in range(size)])
        if shifts is not None:
            paths = np.repeat(paths, 2, axis=0)
            paths[::2, ONSET - 1:] += shifts
            paths[1::2, ONSET - 1:] -= shifts
        for arm, scores in directional_banks(paths, standardized=standardized, covariance=covariance, block=block,
                                             diagonal_target=diagonal_target, low_rank_diagonal=low_rank_diagonal,
                                             timings=timings).items():
            samples[arm].append(scores)
    return {arm: np.concatenate(chunks) for arm, chunks in samples.items()}


def run(output, *, standardized=False, covariance=False, student=False, wide_student=False,
        block_covariance=False, diagonal_target=False, low_rank_diagonal=False):
    """Compare directional priors and scaling on role-isolated paths."""
    rows, clocks = [], []
    block = BLOCK_SIZE if block_covariance else None
    wide_student = wide_student or block_covariance
    student = student or wide_student
    covariance = covariance or student
    if (diagonal_target or low_rank_diagonal) and not covariance:
        raise ValueError("regularized dense directions require a covariance mode")
    options = dict(block=block, diagonal_target=diagonal_target, low_rank_diagonal=low_rank_diagonal)
    namespace = (531 if block_covariance else 530 if wide_student else 528 if student else 527 if covariance
                 else 526 if standardized else 522)
    widths = (50,) if wide_student or standardized else (20,) if covariance else (20, 50)
    for width in widths:
        rotation = None
        clock = {}
        if covariance:
            rng = np.random.default_rng(np.random.SeedSequence([20261220, 527, width, 3]))
            rotation = np.linalg.qr(rng.normal(size=(width, width)))[0]

        def score_stratum(role, stratum, count, shift=None):
            return _batched(_draw(width, role, stratum, count, namespace, rotation, student=student), count, shift,
                            standardized=standardized, covariance=covariance, timings=clock, **options)

        cal = [score_stratum(0, s, NULL_SIZE) for s in range(len(STRATA))]
        hold = [score_stratum(1, s, NULL_SIZE) for s in range(len(STRATA))]
        tail = np.zeros(width)
        tail[-1] = MAGNITUDE
        diffuse = np.full(width, MAGNITUDE / np.sqrt(width))
        directions = {"RAW_SPREAD_8": 8, "RAW_FULL": width, "PAST_DIRECTION": 1,
                      "FULL_HALF_PAST_HALF": width + 1, "FULL_HALF_STANDARDIZED_PAST_HALF": width + 1,
                      "FULL_HALF_DIAGONAL_PAST_HALF": width + 1, "FULL_HALF_COVARIANCE_PAST_HALF": width + 1,
                      "FULL_HALF_BLOCK_PAST_HALF": width + 1, "FULL_HALF_DIAGONAL_TARGET_PAST_HALF": width + 1,
                      "FULL_HALF_LOW_RANK_DIAGONAL_PAST_HALF": width + 1}
        targets = (("DIFFUSE", diffuse),) if standardized or covariance else (("TAIL_AXIS", tail), ("DIFFUSE", diffuse))
        strata = ("CLEAN", "ROTATED_SCALE_SWITCH") if covariance else STRATA
        for target, shift in targets:
            for stratum, nuisance in enumerate(strata):
                alt = score_stratum(2, stratum, ALT_SIZE, shift)
                for arm, scores in alt.items():
                    empirical = max(rank_boundary(group[arm].max(axis=1), ALPHA)[0] for group in cal)
                    for rule, cutoff in (("FIXED_1_OVER_ALPHA", -np.log(ALPHA)), ("COMPOSITE_CAL", empirical)):
                        risk = [(group[arm].max(axis=1) > cutoff).mean() for group in hold]
                        first = first_hits(scores, cutoff).reshape(-1, 2)
                        first = np.where(first > 0, first + BURN, -1)
                        event = event_outcomes(first, trajectory_days=DAYS, onset=ONSET, horizon=HORIZON)
                        capped = np.where(event["hit"], event["lag"] + 1, HORIZON)
                        comparison = dict(namespace=namespace, composite_nuisance=strata[1]) if covariance else {}
                        if student:
                            comparison["law"] = "UNIT_COVARIANCE_STUDENT_T3"
                        if block is not None:
                            comparison.update(block_size=block, blocks=width // block)
                        rows.append(dict(width=width, arm=arm, simultaneous_directions=directions[arm],
                                         cutoff_rule=rule, log_cutoff=cutoff, clean_risk=risk[0],
                                         scale_switch_risk=risk[1], worst_risk=max(risk), cal_per_stratum=NULL_SIZE,
                                         hold_per_stratum=NULL_SIZE, target=target, nuisance=nuisance,
                                         raw_mean_l2=MAGNITUDE, alt_bases=ALT_SIZE, monitored_days=DAYS - BURN,
                                         horizon_days=HORIZON, recall=event["hit"].mean(),
                                         prealarm=event["prealarm"].mean(), capped_mean_days=capped.mean(), **comparison))
        if covariance:
            for column in direction_columns(**options):
                clocks.append(dict(width=width, arm=BANK_ARMS[column], direction=column, namespace=namespace,
                                   law="UNIT_COVARIANCE_STUDENT_T3" if student else "GAUSSIAN",
                                   timed_paths=clock["PATHS"], direction_seconds=clock[column],
                                   direction_seconds_per_path=clock[column] / clock["PATHS"]))
    output.parent.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(rows), output)
    if clocks:
        save_fair_csv(pd.DataFrame(clocks), output.with_name(f"{output.stem}_direction_seconds.csv"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--standardized-directions", action="store_true")
    mode.add_argument("--covariance-directions", action="store_true")
    mode.add_argument("--student-covariance-directions", action="store_true")
    mode.add_argument("--wide-student-covariance", action="store_true")
    mode.add_argument("--block-covariance", action="store_true")
    parser.add_argument("--diagonal-target", action="store_true",
                        help="add the .5 C + .5 diag(C) shrinkage-target arm (needs a covariance mode)")
    parser.add_argument("--low-rank-diagonal", action="store_true",
                        help="add the rank-5 plus floored residual diagonal arm (needs a covariance mode)")
    args = parser.parse_args()
    if (args.diagonal_target or args.low_rank_diagonal) and not (
            args.covariance_directions or args.student_covariance_directions or args.wide_student_covariance
            or args.block_covariance):
        parser.error("--diagonal-target and --low-rank-diagonal need a covariance mode")
    run(args.output, standardized=args.standardized_directions, covariance=args.covariance_directions,
        student=args.student_covariance_directions, wide_student=args.wide_student_covariance,
        block_covariance=args.block_covariance, diagonal_target=args.diagonal_target,
        low_rank_diagonal=args.low_rank_diagonal)

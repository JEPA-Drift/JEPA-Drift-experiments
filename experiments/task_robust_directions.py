import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.jepa_cond.audit_metrics import event_outcomes, first_hits, rank_boundary
from experiments.jepa_cond.robust_signed import epoch_log_wealth, predictable_projections, signed_log_factors
from jepadrift.pipelines import save_fair_csv


DAYS, BURN, ONSET, HORIZON = 375, 32, 126, 125
ALPHA, MAGNITUDE, NULL_SIZE, ALT_SIZE = .05, .50, 512, 192
STRATA = ("CLEAN", "SCALE_SWITCH")
BLOCK_SIZE = 10


def _block_solve(matrix, vector, size):
    """Solve each fixed consecutive axis block of a batched matrix against the matching vector slice."""
    n, width = vector.shape
    index = np.arange(width).reshape(width // size, size)
    blocks = matrix[:, index[:, :, None], index[:, None, :]]
    return np.linalg.solve(blocks, vector.reshape(n, width // size, size, 1)).reshape(n, width)


def preconditioned_directions(paths, *, block=None):
    """Form matched diagonal, full, and optional fixed-block covariance directions from the prior EWMA state."""
    paths = np.asarray(paths, dtype=float)
    if paths.ndim != 3 or not paths.size or not np.isfinite(paths).all():
        raise ValueError("directions need finite path-by-time-by-axis inputs")
    n, days, width = paths.shape
    if block is not None and (isinstance(block, (bool, np.bool_)) or not isinstance(block, (int, np.integer))
                              or block < 1 or width % block):
        raise ValueError("block size must be a positive integer dividing the axis width")
    eye = np.eye(width)
    covariance = np.broadcast_to(eye, (n, width, width)).copy()
    mean = np.zeros((n, width))
    forecast = np.empty((n, days, 2 if block is None else 3))
    for day in range(days):
        current = paths[:, day]
        shrinkage = .8 * covariance + .2 * eye
        diagonal = mean / np.diagonal(shrinkage, axis1=-2, axis2=-1)
        full = np.linalg.solve(shrinkage, mean[..., None])[..., 0]
        directions = np.stack((diagonal, full), axis=1)
        if block is not None:
            directions = np.concatenate((directions, _block_solve(shrinkage, mean, block)[:, None]), axis=1)
        variance = (directions * mean[:, None, :]).sum(axis=-1)
        numerators = (directions * current[:, None, :]).sum(axis=-1)
        forecast[:, day] = np.divide(numerators, np.sqrt(np.maximum(variance, 1e-12)),
                                     out=np.zeros_like(numerators), where=variance > 0)
        covariance = .95 * covariance + .05 * current[:, :, None] * current[:, None, :]
        mean = .95 * mean + .05 * current
    return forecast


def directional_banks(paths, burn=BURN, *, standardized=False, covariance=False, block=None):
    """Use past-only raw scaling and a past-direction channel in equal start mixtures."""
    if block is not None and not covariance:
        raise ValueError("block directions require the covariance comparison")
    raw, direction = predictable_projections(paths)
    def wealth(projection):
        return epoch_log_wealth(signed_log_factors(projection[:, burn:], soft=.30))

    full = wealth(raw)
    if covariance:
        projected = preconditioned_directions(paths, block=block)
        if block is not None:
            return {"FULL_HALF_DIAGONAL_PAST_HALF": np.logaddexp(full, wealth(projected[..., :1])) - np.log(2.),
                    "FULL_HALF_COVARIANCE_PAST_HALF": np.logaddexp(full, wealth(projected[..., 1:2])) - np.log(2.),
                    "FULL_HALF_BLOCK_PAST_HALF": np.logaddexp(full, wealth(projected[..., 2:])) - np.log(2.)}
        return {"RAW_FULL": full,
                "FULL_HALF_DIAGONAL_PAST_HALF": np.logaddexp(full, wealth(projected[..., :1])) - np.log(2.),
                "FULL_HALF_COVARIANCE_PAST_HALF": np.logaddexp(full, wealth(projected[..., 1:])) - np.log(2.)}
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


def _batched(values, count, shifts=None, *, standardized=False, covariance=False, block=None):
    samples = defaultdict(list)
    for start in range(0, count, 32):
        size = min(32, count - start)
        paths = np.stack([next(values) for _ in range(size)])
        if shifts is not None:
            paths = np.repeat(paths, 2, axis=0)
            paths[::2, ONSET - 1:] += shifts
            paths[1::2, ONSET - 1:] -= shifts
        for arm, scores in directional_banks(paths, standardized=standardized, covariance=covariance,
                                             block=block).items():
            samples[arm].append(scores)
    return {arm: np.concatenate(chunks) for arm, chunks in samples.items()}


def run(output, *, standardized=False, covariance=False, student=False, wide_student=False,
        block_covariance=False):
    """Compare directional priors and scaling on role-isolated paths."""
    rows = []
    block = BLOCK_SIZE if block_covariance else None
    wide_student = wide_student or block_covariance
    student = student or wide_student
    covariance = covariance or student
    namespace = (531 if block_covariance else 530 if wide_student else 528 if student else 527 if covariance
                 else 526 if standardized else 522)
    widths = (50,) if wide_student or standardized else (20,) if covariance else (20, 50)
    for width in widths:
        rotation = None
        if covariance:
            rng = np.random.default_rng(np.random.SeedSequence([20261220, 527, width, 3]))
            rotation = np.linalg.qr(rng.normal(size=(width, width)))[0]

        def score_stratum(role, stratum, count, shift=None):
            return _batched(_draw(width, role, stratum, count, namespace, rotation, student=student), count, shift,
                            standardized=standardized, covariance=covariance, block=block)

        cal = [score_stratum(0, s, NULL_SIZE) for s in range(len(STRATA))]
        hold = [score_stratum(1, s, NULL_SIZE) for s in range(len(STRATA))]
        tail = np.zeros(width)
        tail[-1] = MAGNITUDE
        diffuse = np.full(width, MAGNITUDE / np.sqrt(width))
        directions = {"RAW_SPREAD_8": 8, "RAW_FULL": width, "PAST_DIRECTION": 1,
                      "FULL_HALF_PAST_HALF": width + 1, "FULL_HALF_STANDARDIZED_PAST_HALF": width + 1,
                      "FULL_HALF_DIAGONAL_PAST_HALF": width + 1, "FULL_HALF_COVARIANCE_PAST_HALF": width + 1,
                      "FULL_HALF_BLOCK_PAST_HALF": width + 1}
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
    output.parent.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(rows), output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--standardized-directions", action="store_true")
    mode.add_argument("--covariance-directions", action="store_true")
    mode.add_argument("--student-covariance-directions", action="store_true")
    mode.add_argument("--wide-student-covariance", action="store_true")
    mode.add_argument("--block-covariance", action="store_true")
    args = parser.parse_args()
    run(args.output, standardized=args.standardized_directions, covariance=args.covariance_directions,
        student=args.student_covariance_directions, wide_student=args.wide_student_covariance,
        block_covariance=args.block_covariance)

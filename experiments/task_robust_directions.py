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


def directional_banks(paths, burn=BURN, *, standardized=False):
    """Use past-only raw scaling and a past-direction channel in equal start mixtures."""
    raw, direction = predictable_projections(paths)
    direction, _ = predictable_projections(direction)
    spread = np.linspace(0, raw.shape[2] - 1, 8, dtype=int)

    def wealth(projection):
        return epoch_log_wealth(signed_log_factors(projection[:, burn:], soft=.30))

    full, adaptive = wealth(raw), wealth(direction)
    if standardized:
        _, standardized_direction = predictable_projections(raw)
        standardized_direction, _ = predictable_projections(standardized_direction)
        adapted = wealth(standardized_direction)
        return {"RAW_FULL": full, "FULL_HALF_PAST_HALF": np.logaddexp(full, adaptive) - np.log(2.),
                "FULL_HALF_STANDARDIZED_PAST_HALF": np.logaddexp(full, adapted) - np.log(2.)}
    return {"RAW_SPREAD_8": wealth(raw[:, :, spread]), "RAW_FULL": full, "PAST_DIRECTION": adaptive,
            "FULL_HALF_PAST_HALF": np.logaddexp(full, adaptive) - np.log(2.)}


def _draw(width, role, stratum, count, namespace=522):
    for replica in range(count):
        rng = np.random.default_rng(np.random.SeedSequence([20261220, namespace, width, role, stratum, replica]))
        values = rng.normal(size=(DAYS, width))
        if stratum:
            values[ONSET - 1:, :width // 2] *= .5
            values[ONSET - 1:, width // 2:] *= 1.8
        yield values


def _batched(values, count, shifts=None, *, standardized=False):
    samples = defaultdict(list)
    for start in range(0, count, 32):
        size = min(32, count - start)
        paths = np.stack([next(values) for _ in range(size)])
        if shifts is not None:
            paths = np.repeat(paths, 2, axis=0)
            paths[::2, ONSET - 1:] += shifts
            paths[1::2, ONSET - 1:] -= shifts
        for arm, scores in directional_banks(paths, standardized=standardized).items():
            samples[arm].append(scores)
    return {arm: np.concatenate(chunks) for arm, chunks in samples.items()}


def run(output, *, standardized=False):
    """Compare directional priors and scaling on role-isolated Gaussian panel paths."""
    rows = []
    namespace = 526 if standardized else 522
    for width in ((50,) if standardized else (20, 50)):
        def score_stratum(role, stratum, count, shift=None):
            return _batched(_draw(width, role, stratum, count, namespace), count, shift, standardized=standardized)

        cal = [score_stratum(0, s, NULL_SIZE) for s in range(len(STRATA))]
        hold = [score_stratum(1, s, NULL_SIZE) for s in range(len(STRATA))]
        tail = np.zeros(width)
        tail[-1] = MAGNITUDE
        diffuse = np.full(width, MAGNITUDE / np.sqrt(width))
        directions = {"RAW_SPREAD_8": 8, "RAW_FULL": width, "PAST_DIRECTION": 1,
                      "FULL_HALF_PAST_HALF": width + 1, "FULL_HALF_STANDARDIZED_PAST_HALF": width + 1}
        targets = (("DIFFUSE", diffuse),) if standardized else (("TAIL_AXIS", tail), ("DIFFUSE", diffuse))
        for target, shift in targets:
            for stratum, nuisance in enumerate(STRATA):
                alt = score_stratum(2, stratum, ALT_SIZE, shift)
                for arm, scores in alt.items():
                    empirical = max(rank_boundary(group[arm].max(axis=1), ALPHA)[0] for group in cal)
                    for rule, cutoff in (("FIXED_1_OVER_ALPHA", -np.log(ALPHA)), ("COMPOSITE_CAL", empirical)):
                        risk = [(group[arm].max(axis=1) > cutoff).mean() for group in hold]
                        first = first_hits(scores, cutoff).reshape(-1, 2)
                        first = np.where(first > 0, first + BURN, -1)
                        event = event_outcomes(first, trajectory_days=DAYS, onset=ONSET, horizon=HORIZON)
                        capped = np.where(event["hit"], event["lag"] + 1, HORIZON)
                        rows.append(dict(width=width, arm=arm, simultaneous_directions=directions[arm],
                                         cutoff_rule=rule, log_cutoff=cutoff, clean_risk=risk[0],
                                         scale_switch_risk=risk[1], worst_risk=max(risk), cal_per_stratum=NULL_SIZE,
                                         hold_per_stratum=NULL_SIZE, target=target, nuisance=nuisance,
                                         raw_mean_l2=MAGNITUDE, alt_bases=ALT_SIZE, monitored_days=DAYS - BURN,
                                         horizon_days=HORIZON, recall=event["hit"].mean(),
                                         prealarm=event["prealarm"].mean(), capped_mean_days=capped.mean()))
    output.parent.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(rows), output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--standardized-directions", action="store_true")
    args = parser.parse_args()
    run(args.output, standardized=args.standardized_directions)

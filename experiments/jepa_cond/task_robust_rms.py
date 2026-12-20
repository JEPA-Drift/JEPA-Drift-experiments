import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from jepadrift.pipelines import save_fair_csv

from .audit_metrics import event_outcomes, first_hits, rank_boundary
from .robust_evidence import RANK, SIGN, SIGN_STAKE, STUDENT, family_log_factors
from .robust_signed import epoch_log_wealth


DAYS, ONSET, HORIZON = 375, 126, 125
ALPHA, SHIFT, NULL_PATHS, ALT_BASES = .05, .28, 512, 192
NAMESPACE, FACTORS = 529, (SIGN, STUDENT, RANK)
STRATA = ('CLEAN', 'SYMMETRIC_CONTAMINATION')


def rms_stake_scale(log_factors, target):
    """Return the convex shrinkage needed to match a smaller positive RMS stake."""
    rms = np.sqrt(np.mean(np.square(np.expm1(log_factors))))
    if not 0 < target <= rms or not np.isfinite(rms):
        raise ValueError(f'RMS stake target {target} cannot shrink {rms}')
    return target / rms


def draw(role, cell, count):
    """Draw independent unit-variance t7 or symmetric contaminated t7 paths."""
    paths = np.empty((count, DAYS))
    for replica, path in enumerate(paths):
        rng = np.random.default_rng(np.random.SeedSequence([20261220, NAMESPACE, role, cell, replica]))
        path[:] = rng.standard_t(7, size=DAYS) * np.sqrt(5 / 7)
        if cell:
            probability, amplitude = .02, 5.
            multipliers = np.where(rng.random(DAYS) < probability, amplitude, 1.)
            path *= multipliers / np.sqrt(1 + probability * (amplitude**2 - 1))
    return paths


def run(output):
    """Compare three reflected factor shapes with the clean DEV RMS stake fixed."""
    fit, dev = draw(0, 0, 64)[..., None], draw(1, 0, 64)[..., None]
    multipliers = {name: rms_stake_scale(family_log_factors(name, dev, fit), SIGN_STAKE)
                   for name in (STUDENT, RANK)} | {SIGN: 1.}

    def score(paths):
        values = {name: np.expm1(family_log_factors(name, paths[..., None], fit)) * multipliers[name]
                  for name in FACTORS}
        return {name: epoch_log_wealth(np.log1p(stakes)) for name, stakes in values.items()}

    cal = [score(draw(2, cell, NULL_PATHS)) for cell in range(len(STRATA))]
    hold = [score(draw(3, cell, NULL_PATHS)) for cell in range(len(STRATA))]
    rows = []
    for cell, nuisance in enumerate(STRATA):
        paths = np.repeat(draw(4, cell, ALT_BASES), 2, axis=0)
        paths[::2, ONSET - 1:] += SHIFT
        paths[1::2, ONSET - 1:] -= SHIFT
        for name, scores in score(paths).items():
            empirical = max(rank_boundary(group[name].max(axis=1), ALPHA)[0] for group in cal)
            for rule, boundary in (('FIXED_1_OVER_ALPHA', -np.log(ALPHA)), ('COMPOSITE_CAL', empirical)):
                threshold = boundary if rule == 'COMPOSITE_CAL' else np.nextafter(boundary, -np.inf)
                risk = [np.mean(first_hits(group[name], threshold) > 0) for group in hold]
                first = first_hits(scores, threshold).reshape(-1, 2)
                event = event_outcomes(first, trajectory_days=DAYS, onset=ONSET, horizon=HORIZON)
                capped = np.where(event['hit'], event['lag'] + 1, HORIZON)
                rows.append(dict(namespace=NAMESPACE, factor=name, nuisance=nuisance, cutoff_rule=rule,
                                 cutoff=boundary, horizon_days=HORIZON, monitored_days=DAYS, shift=SHIFT,
                                 dev_rms_stake=SIGN_STAKE, stake_multiplier=multipliers[name],
                                 cal_paths_per_stratum=NULL_PATHS, hold_paths_per_stratum=NULL_PATHS,
                                 alt_bases=ALT_BASES, clean_risk=risk[0], contamination_risk=risk[1],
                                 worst_risk=max(risk), alt_prealarm=event['prealarm'].mean(),
                                 recall=event['hit'].mean(), capped_mean_days=capped.mean()))
    save_fair_csv(pd.DataFrame(rows), output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run(args.output)

import argparse
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from jepadrift.pipelines import save_fair_csv

from . import next_l2_continuous as law
from .audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary


NAMESPACE = 2026122080
ALPHAS = (.01, .05, .10)


def fit(tails):
    train, dev = law.draw('TRAIN', 64, 512, tails), law.draw('DEV', 32, 512, tails)
    cov = np.cov(train.reshape(-1, law.P), rowvar=False)
    controls, _ = law.fit_controls(train, dev, cov)
    return cov, controls


def outcomes(score, threshold, n, signs):
    event = event_outcomes(first_hits(score, threshold).reshape(n, signs))
    event['delay'] = event['lag'] + 1
    event['loss'] = np.where(event['hit'], event['delay'], law.H)
    return event


def run(output, device, null_paths, alt_bases):
    """Use common Student t7 paths and CAL boundaries for matched and Gaussian forecasts."""
    if null_paths < 99 or alt_bases < 2 or null_paths % law.BATCH or alt_bases % law.BATCH:
        raise ValueError(f'cohorts must be multiples of {law.BATCH}, with at least 99 CAL paths')
    start = perf_counter()
    law._configure(device)
    cov, matched = fit('t7')
    _, frozen = fit('gaussian')
    forecasts = {f'{tail}_{name}': fun for tail, bank in (('T7', matched), ('GAUSSIAN', frozen))
                 for name, fun in bank.items()}
    eigenvalues, vectors = np.linalg.eigh(cov)
    basis = vectors[:, ::-1][:, np.linspace(0, law.P - 1, law.RANK, dtype=int)].copy()
    zero = np.zeros(law.P)

    def score(paths):
        return law._score(paths, zero, forecasts, basis, device)

    def draw(role, n):
        return law.draw(role, n, law.T, 't7', NAMESPACE)

    cal, _ = score(draw('CAL', null_paths))
    hold, qml = score(draw('HOLD', null_paths))
    thresholds = {(key, alpha): rank_boundary(values.max(axis=1), alpha)[0]
                  for key, values in cal.items() for alpha in ALPHAS}
    risk = {(key, alpha): outcomes(hold[key], boundary, null_paths, 1)
            for (key, alpha), boundary in thresholds.items()}
    base = draw('ALT', alt_bases)
    rows, pairs = [], []
    interventions = [(law.LOCATION, .05), (law.LOCATION, .125),
                     (law.SCALE, 0.), (law.CORRELATION, 0.)]
    for target, intensity in interventions:
        shift = np.sqrt(2 * intensity * eigenvalues[-1]) * vectors[:, -1]
        alternative, signs = law.alternative(base, target, shift)
        scored, alt_qml = score(alternative)
        estimates = {(key, alpha): outcomes(scored[key], boundary, alt_bases, signs)
                     for (key, alpha), boundary in thresholds.items() if key[1] == target}
        nuisance = None
        if target != law.LOCATION:
            nuisance = {(key, alpha): outcomes(scored[key], boundary, alt_bases, 1)
                        for (key, alpha), boundary in thresholds.items() if key[1] == law.LOCATION}
        for ((forecast, channel), alpha), event in (estimates | (nuisance or {})).items():
            key = (forecast, channel), alpha
            reference = f'T7_{forecast.split("_", 1)[1]}' if forecast.startswith('GAUSSIAN_') else 'T7_HMM_FULL'
            ref_key = (reference, channel), alpha
            hold_event = risk[key]
            delay = event['delay'][event['hit']]
            row = dict(forecast=forecast, channel=channel, target=target, alpha=alpha,
                       namespace=NAMESPACE, gaussian_j_proxy=intensity if intensity else None,
                       paths=alt_bases, signs=signs, cal_paths=null_paths, hold_paths=null_paths,
                       epoch=law.T, onset=law.ONSET, horizon=law.H, burn=law.CONTEXT,
                       threshold=thresholds[key], hold_risk=hold_event['alarm'].mean(),
                       hold_post_onset_risk=(hold_event['alarm'] & ~hold_event['prealarm']).mean(),
                       hold_gaussian_qml=qml[forecast], alt_gaussian_qml=alt_qml[forecast],
                       prealarm=event['prealarm'].mean(), any_alarm=event['alarm'].mean(),
                       post_onset_alarm=(event['alarm'] & ~event['prealarm']).mean(),
                       recall=event['hit'].mean() if channel == target else None,
                       conditional_delay=delay.mean() if channel == target and len(delay) else None,
                       capped_loss=event['loss'].mean() if channel == target else None)
            rows.append(row)
            if ref_key != key:
                contrast = dict(forecast=forecast, reference=reference, channel=channel, target=target,
                                alpha=alpha, gaussian_j_proxy=row['gaussian_j_proxy'])
                pairs.append(dict(contrast, metric='HOLD_RISK', **paired_contrast(
                    hold_event['alarm'][:, 0], risk[ref_key]['alarm'][:, 0], binary=True)))
                peer = (estimates if channel == target else nuisance)[ref_key]
                if channel == target:
                    pairs.append(dict(contrast, metric='CAPPED_LOSS', **paired_contrast(
                        event['loss'].mean(axis=1), peer['loss'].mean(axis=1))))
                else:
                    pairs.append(dict(contrast, metric='NUISANCE_RISK', **paired_contrast(
                        event['alarm'][:, 0], peer['alarm'][:, 0], binary=True)))

    elapsed = perf_counter() - start
    output.mkdir(parents=True, exist_ok=True)
    for label, records in (('metrics', rows), ('pairs', pairs)):
        save_fair_csv(pd.DataFrame(records).assign(wall_seconds=elapsed), output / f'r2_{label}.csv')


def main():
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cpu')
    parser.add_argument('--null-paths', type=int, default=256)
    parser.add_argument('--alt-bases', type=int, default=64)
    args = parser.parse_args()
    run(args.output, args.device, args.null_paths, args.alt_bases)


if __name__ == '__main__':
    main()

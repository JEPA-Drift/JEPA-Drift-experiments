import argparse
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from jepadrift.pipelines import save_fair_csv

from . import night_run as night
from .audit_metrics import paired_contrast, rank_boundary
from .next_l3_nuisance import CLEAN, ROTATE, bounded_score, nuisance
from .night_info import train_frame
from .night_source import NightSource, signed_alternatives
from .robust_location import NAMESPACE as FIT_NAMESPACE, PANEL, STRATA, _events, _summarize, transform
from .robust_signed import epoch_log_wealth, signed_log_factors
from .temporal import CONTEXT


NAMESPACE, ALPHA, INTENSITY = 2026122094, .05, .125
SIZES = {case: 2048 if case == CLEAN else 1024 for case in STRATA}
ALT_BASES, BATCH = 512, 64
SIGN, SOFT = 'STATIC_SIGN', 'BET_FIXED_SOFT_0.3'


def run(output):
    """Follow up the two preselected TAIL contrasts on fresh independent F3 draws."""
    start = perf_counter()
    night._configure('cpu')
    prior = NightSource(night.F3, PANEL, FIT_NAMESPACE)
    fresh = NightSource(night.F3, PANEL, NAMESPACE)
    train = prior.draw('TRAIN', 64, 512)
    panel = night.Panel(prior, train, prior.draw('VALID', 32, 512), 'cpu', historical=False)
    common = panel.data.common
    basis = panel.bases[night.SPREAD8]
    static = common.covariance
    axes = train_frame(np.cov(train.reshape(-1, train.shape[-1]), rowvar=False))
    weights = np.linalg.solve(static, basis)
    norm = np.sqrt((weights * basis).sum(axis=0))

    def score(paths):
        parts = []
        for offset in range(0, len(paths), BATCH):
            innovation = common.residual(paths[offset:offset + BATCH])[:, CONTEXT:]
            signs = bounded_score(innovation @ weights, signs=True)
            soft = epoch_log_wealth(signed_log_factors(innovation @ (weights / norm), soft=.3))
            parts.append({SIGN: signs, SOFT: soft})
        return {key: np.concatenate([p[key] for p in parts]) for key in (SIGN, SOFT)}

    def strata(role):
        for cell, (case, n) in enumerate(SIZES.items()):
            paths = fresh.draw(role, n, night.T, cell=cell)
            rng = np.random.default_rng(np.random.SeedSequence([NAMESPACE, 3, cell]))
            yield case, score(transform(paths, case, axes, prior.mean_covariance(), rng))

    cal = {case: {arm: rank_boundary(values.max(axis=1), ALPHA)[0] for arm, values in batch.items()}
           for case, batch in strata('CAL')}
    limiting = {arm: max(cal, key=lambda case: cal[case][arm]) for arm in (SIGN, SOFT)}
    boundaries = {arm: cal[limiting[arm]][arm] for arm in limiting}
    identity = dict(panel=PANEL, fit_namespace=FIT_NAMESPACE, draw_namespace=NAMESPACE, alpha=ALPHA,
                    calibration='COMPOSITE_CAL', epoch=night.T, burn=CONTEXT, onset=night.ONSET, horizon=night.H)
    metrics, pairs = [], []

    def collect(role, case, scores, signs, n):
        alt = role == 'ALT'
        info = dict(identity, role=role, case=case, paths=n, signs=signs, support='TAIL' if alt else None,
                    gaussian_j_proxy=INTENSITY if alt else None)
        events = {arm: _events(values, boundaries[arm], signs) for arm, values in scores.items()}
        for arm, row in events.items():
            metrics.append(dict(info, arm=arm, cutoff=boundaries[arm], limiting=limiting[arm],
                                **_summarize(row, delay=alt)))
        if alt:
            difference = paired_contrast(events[SOFT]['loss'].mean(axis=1), events[SIGN]['loss'].mean(axis=1))
        else:
            difference = paired_contrast(events[SOFT]['alarm'][:, 0], events[SIGN]['alarm'][:, 0], binary=True)
        pairs.append(dict(info, arm=SOFT, reference=SIGN, metric='CAPPED_LOSS' if alt else 'RISK', **difference))

    for case, values in strata('HOLD'):
        collect('HOLD', case, values, 1, SIZES[case])
    alt = fresh.draw('ALT', ALT_BASES, night.T)
    delta = prior.delta(INTENSITY, 'TAIL')
    for condition in (CLEAN, ROTATE):
        shifted = signed_alternatives(nuisance(alt, condition, axes), night.ONSET, delta)
        collect('ALT', condition, score(shifted.reshape(-1, *alt.shape[1:])), 2, ALT_BASES)

    elapsed = perf_counter() - start
    output.mkdir(parents=True, exist_ok=True)
    for label, rows in (('metrics', metrics), ('pairs', pairs)):
        save_fair_csv(pd.DataFrame(rows).assign(wall_seconds=elapsed), output / f'r0_f3_fresh_{label}.csv')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    run(parser.parse_args().output)

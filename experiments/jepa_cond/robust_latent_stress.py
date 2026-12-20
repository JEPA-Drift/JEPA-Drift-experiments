from time import perf_counter

import numpy as np
import pandas as pd

from experiments.pca_ia_hapt_bridge import _whiten
from experiments.pca_ia_real_next import _sum_windows
from experiments.robust_hapt import FIRST, _representations
from jepadrift.pipelines import save_fair_csv

from . import next_l2_continuous as law
from .audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary
from .night_source import signed_alternatives
from .temporal import CONTEXT


NAMESPACE, ALPHA, INTENSITY, WINDOW = 2026122092, .05, .125, 10
RAW = ('RAW_SPREAD', 'RAW_ENERGY', 'LAG_PCA')


def _scan(values):
    statistic = (_sum_windows(np.clip(values, -5., 5.), WINDOW) ** 2).sum(axis=-1)
    first = FIRST + 2 * WINDOW - 1
    score = np.pad(statistic, ((0, 0), (first, 0)), constant_values=-np.inf)
    score[:, :CONTEXT] = -np.inf
    return score


def run(output, train, axes, scale, models, n_null, n_alt, dimension):
    """Score current embeddings and residual energy once on a separate continuous t7 cohort."""
    started = perf_counter()
    encode, training = _representations(list(train), np.eye(law.P), dimension, 0, 3, models=models)
    trained = [encode(path) for path in train]
    arms = [arm for arm in trained[0] if arm in RAW or arm.startswith(('EMA_', 'FROZEN_RANDOM', 'MOMENT_CROSS'))]
    whitening = {arm: _whiten(np.concatenate([row[arm] for row in trained]), dimension) for arm in arms}

    def score(raw, signs=1):
        found = [encode(path) for path in ((raw @ axes) / scale)]
        output = {}
        first = law.ONSET - 1 - FIRST
        for arm, (mean, matrix) in whitening.items():
            x = (np.stack([item[arm] for item in found]) - mean) @ matrix
            energy = arm.endswith('_ENERGY')
            early = later = None
            if energy:
                x = (x ** 2).mean(axis=-1, keepdims=True)
            elif signs == 2:
                effect = (x[::2] - x[1::2]) ** 2 / 4
                early = effect[:, first:first + WINDOW].mean()
                later = effect[:, first + WINDOW:first + law.H].mean()
            output[arm] = (_scan(x), early, later)
        return output

    def draw(role, n):
        return law.draw(role, n, law.T, 't7', NAMESPACE)

    def rotate(raw):
        return law.alternative(raw, law.CORRELATION, np.zeros(law.P))[0]

    raw_cal = draw('CAL', n_null)
    clean, rotated = score(raw_cal), score(rotate(raw_cal))
    cuts = {arm: rank_boundary(clean[arm][0].max(axis=1), ALPHA)[0] for arm in arms}
    for arm in arms:
        if not arm.endswith('_ENERGY'):
            cuts[arm] = max(cuts[arm], rank_boundary(rotated[arm][0].max(axis=1), ALPHA)[0])

    metrics, paired = [], []

    def collect(role, case, scores, signs=1):
        events = {arm: event_outcomes(first_hits(values, cuts[arm]).reshape(-1, signs))
                  for arm, (values, _, _) in scores.items()}
        for arm, (values, early, later) in scores.items():
            energy = arm.endswith('_ENERGY')
            if (case == 'ROTATION_TARGET' and not energy) or (case == 'ROTATION_NUISANCE' and energy):
                continue
            event = events[arm]
            alt = role == 'ALT'
            delay = event['lag'] + 1
            loss = np.where(event['hit'], delay, law.H)
            info = dict(arm=arm, role=role, case=case, alpha=ALPHA, cal_paths=n_null, paths=len(values) // signs,
                        signs=signs, namespace=NAMESPACE, burn=CONTEXT, epoch=law.T, onset=law.ONSET, horizon=law.H,
                        threshold=cuts[arm], dimension=dimension, calibration='CLEAN_CAL' if energy else 'COMPOSITE_CAL',
                        endpoint='FORECAST_ENERGY' if energy else 'CURRENT_REPRESENTATION')
            metrics.append(dict(info, any_alarm=event['alarm'].mean(), prealarm=event['prealarm'].mean(),
                                post_onset=(event['alarm'] & ~event['prealarm']).mean(),
                                recall=event['hit'].mean() if alt else None,
                                conditional_delay=np.nanmean(delay) if alt and event['hit'].any() else None,
                                capped_loss=loss.mean() if alt else None, response_at_onset=early, response_after=later,
                                gaussian_j_proxy=INTENSITY if alt and signs == 2 else None))
            reference = 'RAW_ENERGY' if energy else 'RAW_SPREAD'
            if reference == arm:
                continue
            peer = events[reference]
            if alt:
                other = np.where(peer['hit'], peer['lag'] + 1, law.H)
                difference = paired_contrast(loss.mean(axis=1), other.mean(axis=1))
            else:
                difference = paired_contrast(event['alarm'][:, 0], peer['alarm'][:, 0], binary=True)
            paired.append(dict(info, reference=reference, metric='CAPPED_LOSS' if alt else 'RISK', **difference))

    raw_hold = draw('HOLD', n_null)
    collect('HOLD', 'CLEAN', score(raw_hold))
    collect('HOLD', 'ROTATION_NUISANCE', score(rotate(raw_hold)))
    alt = draw('ALT', n_alt)
    direction = np.sqrt(2 * INTENSITY) * scale[-1] * axes[:, -1]
    for label, base in (('TAIL', alt), ('TAIL_ROTATION', rotate(alt))):
        paired_paths = signed_alternatives(base, law.ONSET, direction).reshape(-1, law.T, law.P)
        collect('ALT', label, score(paired_paths, signs=2), signs=2)
    collect('ALT', 'ROTATION_TARGET', score(rotate(alt)))

    elapsed = perf_counter() - started
    for name, rows in (('metrics', metrics), ('pairs', paired), ('training', training)):
        save_fair_csv(pd.DataFrame(rows).assign(stress_wall_seconds=elapsed), output / f'r1_t7_{name}.csv')

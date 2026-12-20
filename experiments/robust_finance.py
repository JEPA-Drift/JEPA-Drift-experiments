import argparse
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from experiments.jepa_cond.audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary
from experiments.jepa_cond.robust_signed import epoch_log_wealth, signed_log_factors
from experiments.jepa_cond.temporal import CONTEXT
from experiments.pca_ia_financial_risk import SOURCES, financial_scenarios, financial_scorer, portable_draw
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _checked_adapter, _public_d1_inputs, pca_scores
from experiments.pca_ia_risk_transport import HUBER, fit_geometry, predictable_scale
from experiments.pca_ia_robust_next import JointNormalizer
from jepadrift.pipelines import save_fair_csv


NAMESPACE, HORIZON = 2026122093, 125
ALPHAS, STRENGTHS = (.01, .05, .10), (.008, .05, .125)
ANY = 'NORMALIZED_JOINT', 'STATIC_TAIL_MOMENTS'
NUISANCE = 'NUISANCE_VOL', 'TARGET_CORRELATION'


def _components(scores):
    return {name: scores[name] for name in ('HUBER_FULL', 'STATIC_TAIL_MOMENTS')}


def _bank(basis, variance, norm):
    raw_score = financial_scorer(basis, variance)
    mix = JointNormalizer.fit(lambda paths: _components(raw_score(paths)), norm)

    def score(paths):
        original = raw_score(paths)
        y = (paths @ basis) / np.sqrt(variance)
        scaled = predictable_scale(y)[0]
        z = np.clip(scaled, -HUBER, HUBER)
        eyes, ones = np.eye(2), np.ones(2)
        levels = {key: original[key] for key in ('FULL', 'HUBER_FULL', 'STATIC_TAIL_MOMENTS')}
        levels['NORMALIZED_JOINT'] = mix.score(lambda _: _components(original), paths)['JOINT']
        for key, x in (('HUBER_HEAD', z[..., :2]), ('HUBER_TAIL', z[..., -2:])):
            levels[key] = pca_scores(x, eyes, ones, arms=('FULL',))['FULL']
        for key, slope in (('BET_SIGN', None), ('BET_SCALE_SOFT', .15)):
            source = y if slope is None else scaled
            levels[key] = np.pad(epoch_log_wealth(signed_log_factors(source[:, CONTEXT:], soft=slope)),
                                 ((0, 0), (CONTEXT, 0)), constant_values=-np.inf)
        return {key: np.pad(value[:, CONTEXT:], ((0, 0), (CONTEXT, 0)), constant_values=-np.inf)
                for key, value in levels.items()}

    return score, mix.scales


def _interventions(raw, basis, variance, *, alt):
    for kind, support, strength, signs, paths in financial_scenarios(raw, basis, variance):
        use_location = alt and kind == 'MEAN' and support in ('HEAD', 'TAIL') and strength in STRENGTHS
        if use_location or kind in NUISANCE or (alt and kind == 'TARGET_VOL'):
            yield kind, support, strength, len(signs), paths.swapaxes(0, 1).reshape(-1, *raw.shape[1:])


def _outcomes(scores, threshold, signs):
    event = event_outcomes(first_hits(scores, threshold).reshape(-1, signs), horizon=HORIZON)
    event['delay'] = event['lag'] + 1
    event['loss'] = np.where(event['hit'], event['delay'], HORIZON)
    return event


def _summarize(event, target):
    hit = event['delay'][event['hit']]
    return dict(alarm=event['alarm'].mean(), prealarm=event['prealarm'].mean(),
                post_onset=(event['alarm'] & ~event['prealarm']).mean(),
                recall=event['hit'].mean() if target else None, capped_loss=event['loss'].mean() if target else None,
                conditional_delay=hit.mean() if len(hit) and target else None)


def run(panel, output, null_paths, alt_bases, norm_paths):
    """Transfer signed and IA location scores to independent portable public paths."""
    if null_paths < 99 or min(alt_bases, norm_paths) < 2:
        raise ValueError('at least 99 CAL paths, two ALT bases and two NORM paths are required')
    _, _, fit = _public_d1_inputs(panel)
    center, basis, variance = fit_geometry(fit)
    metrics, paired, norms = [], [], []
    started = perf_counter()
    for source in SOURCES:
        draw = portable_draw(source, fit - center, basis, variance, namespace=NAMESPACE)
        score, scales = _bank(basis, variance, draw('NORM', norm_paths))
        norms.extend(dict(source=source, role='NORM', component=arm, scale=scale, paths=norm_paths)
                     for arm, scale in scales.items())
        cal_base, hold_base = draw('CAL', null_paths), draw('HOLD', null_paths)
        _checked_adapter(score, cal_base[:3])
        cal = {'CLEAN': score(cal_base)}
        cal.update({kind: score(x) for kind, _, _, _, x in _interventions(cal_base, basis, variance, alt=False)})
        hold = {'CLEAN': score(hold_base)}
        hold.update({kind: score(x) for kind, _, _, _, x in _interventions(hold_base, basis, variance, alt=False)})
        alt = {(kind, support, strength, signs): score(x) for kind, support, strength, signs, x in
               _interventions(draw('ALT', alt_bases), basis, variance, alt=True)}
        thresholds = {}
        for arm in cal['CLEAN']:
            for alpha in ALPHAS:
                boundaries = {kind: rank_boundary(scores[arm].max(axis=1), alpha)[0] for kind, scores in cal.items()}
                thresholds[arm, 'CLEAN_CAL', alpha] = boundaries['CLEAN']
                if arm not in ANY:
                    thresholds[arm, 'COMPOSITE_CAL', alpha] = max(boundaries.values())

        for (arm, mode, alpha), threshold in thresholds.items():
            comparison = 'STATIC_TAIL_MOMENTS' if arm in ANY else 'HUBER_FULL'
            ref_threshold = thresholds[comparison, mode, alpha]
            info = dict(source=source, namespace=NAMESPACE, epoch=LENGTH, burn=CONTEXT, horizon=HORIZON, onset=ONSET,
                        cal_paths=null_paths, arm=arm, endpoint='ANY_CHANGE' if arm in ANY else 'LOCATION',
                        calibration=mode, alpha=alpha, cutoff=threshold)
            for kind, values in hold.items():
                if arm in ANY and kind != 'CLEAN':
                    continue
                event = _outcomes(values[arm], threshold, 1)
                peer = _outcomes(values[comparison], ref_threshold, 1)
                row = dict(info, role='HOLD', case=kind, paths=null_paths, signs=1)
                metrics.append(dict(row, **_summarize(event, False)))
                if comparison != arm:
                    paired.append(dict(row, reference=comparison, metric='RISK', **paired_contrast(
                        event['alarm'][:, 0], peer['alarm'][:, 0], binary=True)))
            for (kind, support, strength, signs), values in alt.items():
                if kind not in ('MEAN', 'TARGET_VOL', 'TARGET_CORRELATION') or (arm not in ANY and kind != 'MEAN'):
                    continue
                event = _outcomes(values[arm], threshold, signs)
                peer = _outcomes(values[comparison], ref_threshold, signs)
                row = dict(info, role='ALT', case=kind, support=support, gaussian_j_proxy=strength,
                           paths=alt_bases, signs=signs)
                metrics.append(dict(row, **_summarize(event, True)))
                if comparison != arm:
                    paired.append(dict(row, reference=comparison, metric='CAPPED_LOSS', **paired_contrast(
                        event['loss'].mean(axis=1), peer['loss'].mean(axis=1))))

    wall = perf_counter() - started
    output.mkdir(parents=True, exist_ok=True)
    for label, rows in (('metrics', metrics), ('paired', paired), ('norm', norms)):
        save_fair_csv(pd.DataFrame(rows).assign(wall_seconds=wall), output / f'r5_finance_{label}.csv')


def main():
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--panel', type=Path, default=Path('data/derived/d1_etf4'))
    parser.add_argument('--null-paths', type=int, default=256)
    parser.add_argument('--alt-bases', type=int, default=64)
    parser.add_argument('--norm-paths', type=int, default=128)
    args = parser.parse_args()
    run(args.panel, args.output, args.null_paths, args.alt_bases, args.norm_paths)


if __name__ == '__main__':
    main()

import argparse
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

from jepadrift.pipelines import save_fair_csv

from . import next_l2_continuous as continuous, next_l3_nuisance as l3
from . import night_run as night
from .audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary
from .next_emissions import full_emission_covariances, full_emission_forecast
from .next_hmm import fit_hmm
from .night_info import train_frame
from .night_source import NightSource, signed_alternatives
from .robust_signed import epoch_log_wealth, predictable_projections, signed_log_factors
from .temporal import CONTEXT


NAMESPACE, PANEL = 2026122081, 16
ALPHAS, SOFTNESS = (.01, .05, .10), (.075, .15, .30)
EARLY_SCALE, SKEW, CENTER = 'EARLY_SCALE', 'MEAN_ZERO_SKEW', 'CENTER_OFFSET'
STRATA = (l3.CLEAN, *l3.NUISANCES, EARLY_SCALE)
STRESS = (SKEW, CENTER)
SCENARIOS = (('HEAD', .125, l3.CLEAN), ('TAIL', .008, l3.CLEAN), ('TAIL', .05, l3.CLEAN),
             ('TAIL', .125, l3.CLEAN), ('DIFFUSE', .125, l3.CLEAN), ('RANDOM', .05, l3.CLEAN),
             ('TAIL', .125, l3.ROTATE))


def transform(paths, case, raw_axes, covariance, rng):
    if case == EARLY_SCALE:
        altered = paths.copy()
        altered[:, 64:] *= 1.5
        return altered
    tail = raw_axes[:, -1]
    unit = tail * np.sqrt(tail @ covariance @ tail)
    if case == SKEW:
        return paths + .85 * (rng.exponential(size=paths.shape[:2]) - 1)[..., None] * unit
    if case == CENTER:
        return paths + .12 * unit
    return l3.nuisance(paths, case, raw_axes)


def _score(paths, residual, static, hmm, basis, device):
    weights = np.linalg.solve(static, basis)
    weights /= np.sqrt((weights * basis).sum(axis=0))
    chunks = []
    for start in range(0, len(paths), l3.BATCH):
        innovation = residual(paths[start:start + l3.BATCH])
        reference = l3.scores(innovation, static, hmm, basis, device)
        projected = innovation @ weights
        scaled, direction = predictable_projections(projected)
        bets = {'BET_SIGN': (projected, None), 'BET_SCALE_SOFT_0.15': (scaled, .15),
                'BET_PAST_DIRECTION_SOFT_0.15': (direction, .15)}
        bets.update({f'BET_FIXED_SOFT_{value:g}': (projected, value) for value in SOFTNESS})
        signed = {arm: epoch_log_wealth(signed_log_factors(values[:, CONTEXT:], soft=soft))
                  for arm, (values, soft) in bets.items()}
        chunks.append({arm: reference[arm] for arm in l3.LOCAL} | signed)
    return {arm: np.concatenate([chunk[arm] for chunk in chunks]) for arm in chunks[0]}


def _events(scores, cutoff, n_signs):
    exits = first_hits(scores, cutoff)
    first = np.where(exits < 0, -1, exits + CONTEXT).reshape(-1, n_signs)
    event = event_outcomes(first)
    event['delay'] = event['lag'] + 1
    event['loss'] = np.where(event['hit'], event['delay'], night.H)
    return event


def run(output, device, null_paths, alt_bases, tail_law):
    """Evaluate signed mixtures and the L3 location references on paired paths."""
    if null_paths < 99 or alt_bases < 2:
        raise ValueError('at least 99 CAL paths and two ALT bases are required')
    start = perf_counter()
    night._configure(device)
    if tail_law:
        namespace = NAMESPACE + 1
        train = continuous.draw('TRAIN', 64, 512, 't7')
        raw_cov = np.cov(train.reshape(-1, continuous.P), rowvar=False)
        axes = train_frame(raw_cov)
        basis = axes[:, np.linspace(0, continuous.P - 1, continuous.RANK, dtype=int)]
        innovation, static = train, raw_cov

        def residual(observed):
            return observed

        def draw(role, n, cell):
            return continuous.draw(role, n, night.T, 't7', namespace + cell)

        scenarios = [item for item in SCENARIOS if item[0] == 'TAIL' and item[1] >= .05]
    else:
        namespace = NAMESPACE
        src = NightSource(night.F3, PANEL, namespace)
        train = src.draw('TRAIN', 64, 512)
        panel = night.Panel(src, train, src.draw('VALID', 32, 512), device, historical=False)
        residual = panel.data.common.residual
        static, basis = panel.data.common.covariance, panel.bases[night.SPREAD8]
        innovation = residual(train)
        raw_cov = src.mean_covariance()
        axes = train_frame(np.cov(train.reshape(-1, train.shape[-1]), rowvar=False))

        def draw(role, n, cell):
            return src.draw(role, n, night.T, cell=cell)

        scenarios = SCENARIOS

    hmm_fit = fit_hmm(innovation, static)
    hmm = full_emission_forecast(hmm_fit, full_emission_covariances(innovation, hmm_fit))

    def score(paths):
        return _score(paths, residual, static, hmm, basis, device)

    def strata(role, cases):
        return {case: score(transform(draw(role, null_paths, cell), case, axes, raw_cov,
                                      np.random.default_rng(np.random.SeedSequence([namespace, 3, cell]))))
                for cell, case in enumerate(cases)}

    cal = strata('CAL', STRATA)
    hold = strata('HOLD', (*STRATA, *STRESS))
    thresholds = {}
    for arm in cal[l3.CLEAN]:
        for alpha in ALPHAS:
            boundaries = {case: rank_boundary(values[arm].max(axis=1), alpha)[0] for case, values in cal.items()}
            thresholds[arm, 'CLEAN_CAL', alpha] = boundaries[l3.CLEAN], l3.CLEAN
            limiting = max(boundaries, key=boundaries.get)
            thresholds[arm, 'COMPOSITE_CAL', alpha] = boundaries[limiting], limiting
            if arm.startswith('BET_'):
                thresholds[arm, 'VILLE', alpha] = -np.log(alpha), 'FINITE_EPOCH'

    alt = draw('ALT', alt_bases, 0)
    random_direction = np.random.default_rng(np.random.SeedSequence([namespace, 4])).standard_normal(alt.shape[-1])
    proxy = np.linalg.solve(raw_cov, random_direction)
    random_direction /= np.sqrt(random_direction @ proxy)
    tail = axes[:, -1]
    tail = tail / np.sqrt(tail @ np.linalg.solve(raw_cov, tail))
    alternatives = {}
    for support, strength, condition in scenarios:
        if support == 'RANDOM' or tail_law:
            shift = np.sqrt(2 * strength) * (tail if tail_law else random_direction)
        else:
            shift = src.delta(strength, support)
        base = l3.nuisance(alt, condition, axes)
        shifted = signed_alternatives(base, night.ONSET, shift)
        alternatives[support, strength, condition] = score(shifted.reshape(-1, *alt.shape[1:]))

    identity = dict(law='F4_ELLIPTICAL_T7' if tail_law else night.F3, panel=None if tail_law else PANEL,
                    namespace=namespace, epoch=night.T, burn=CONTEXT, onset=night.ONSET, horizon=night.H,
                    cal_paths=null_paths, hold_paths=null_paths, alt_bases=alt_bases)
    rows, pairs = [], []
    for (arm, mode, alpha), (cutoff, limiting) in thresholds.items():
        reference_mode = 'COMPOSITE_CAL' if mode == 'VILLE' else mode
        ref_cut, _ = thresholds[l3.SIGN, reference_mode, alpha]
        cases = {case: _events(values[arm], cutoff, 1) for case, values in hold.items()}
        risks = {case: value['alarm'].mean() for case, value in cases.items()}
        row = dict(identity, arm=arm, calibration=mode, alpha=alpha, cutoff=cutoff, limiting=limiting,
                   clean_risk=risks[l3.CLEAN], worst_nuisance=max(risks[case] for case in STRATA[1:]))
        contrast = dict(row, reference=l3.SIGN, reference_calibration=reference_mode)
        for case, event in cases.items():
            ref = _events(hold[case][l3.SIGN], ref_cut, 1)
            rows.append(dict(row, role='HOLD', case=case, signs=1, **_summarize(event, delay=False)))
            pairs.append(dict(contrast, metric='HOLD_RISK', case=case, reference_risk=ref['alarm'].mean(),
                              **paired_contrast(event['alarm'][:, 0], ref['alarm'][:, 0], binary=True)))
        for (support, strength, condition), values in alternatives.items():
            event, ref = _events(values[arm], cutoff, 2), _events(values[l3.SIGN], ref_cut, 2)
            info = dict(case=condition, support=support, gaussian_j_proxy=strength, signs=2)
            rows.append(dict(row, role='ALT', **info, **_summarize(event, delay=True)))
            pairs.append(dict(contrast, metric='CAPPED_LOSS', **info,
                              **paired_contrast(event['loss'].mean(axis=1), ref['loss'].mean(axis=1))))

    elapsed = perf_counter() - start
    label = 'r0_t7' if tail_law else 'r0_f3'
    output.mkdir(parents=True, exist_ok=True)
    for table, records in (('metrics', rows), ('pairs', pairs)):
        save_fair_csv(pd.DataFrame(records).assign(wall_seconds=elapsed), output / f'{label}_{table}.csv')


def _summarize(event, *, delay):
    hits = event['delay'][event['hit']]
    return dict(any_alarm=event['alarm'].mean(), post_onset=(event['alarm'] & ~event['prealarm']).mean(),
                prealarm=event['prealarm'].mean(), recall=event['hit'].mean() if delay else None,
                conditional_delay=hits.mean() if delay and len(hits) else None,
                capped_loss=event['loss'].mean() if delay else None)


def main():
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cpu')
    parser.add_argument('--null-paths', type=int, default=256)
    parser.add_argument('--alt-bases', type=int, default=64)
    parser.add_argument('--t7', action='store_true')
    args = parser.parse_args()
    run(args.output, args.device, args.null_paths, args.alt_bases, args.t7)


if __name__ == '__main__':
    main()

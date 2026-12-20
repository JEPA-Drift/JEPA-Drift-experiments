import argparse
from collections import defaultdict
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.jepa_cond.audit_metrics import first_hits, paired_contrast, rank_boundary
from experiments.jepa_cond.temporal import CONTEXT
from experiments.pca_ia_financial_risk import SOURCES, financial_scenarios, portable_draw
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _checked_adapter, masked_scan, pca_scores
from experiments.pca_ia_risk_transport import fit_geometry, transport_scorer
from experiments.robust_finance import HORIZON, _outcomes, _summarize
from experiments.task_robust_bank_maxima import synthetic_fit
from jepadrift.pipelines import save_fair_csv


NAMESPACE, ALPHA, NORM, CAL, HOLD, ALT = 2026122055, .05, 128, 400, 600, 128
LOCATION, MOMENTS, SCALE, CORRELATION = 'HUBER_FULL', 'STATIC_TAIL_MOMENTS', 'TAIL_SCALE', 'TAIL_CORRELATION'
COMBINED, SPLIT = 'BANK_COMBINED_MOMENTS', 'BANK_SPLIT_MOMENTS'
BANKS = {COMBINED: (LOCATION, MOMENTS), SPLIT: (LOCATION, SCALE, CORRELATION)}
MATCH_SCALE, MATCH_CORRELATION, MATCHED = 'TAIL_SCALE_PRIOR3', 'TAIL_CORRELATION_PRIOR3', 'BANK_SPLIT_PRIOR3'
WEAK_NAMESPACE, WEAK_RHO = 2026122077, .30


def component_scorer(basis, variance, *, matched_prior=False):
    """Use the historical tail-moment streams and scan their two component groups separately."""
    huber = transport_scorer(basis, variance, normalizations=('HUBER',), adaptive_arms=('FULL',))

    def score(paths):
        parts = defaultdict(list)
        for start in range(0, len(paths), 64):
            chunk = paths[start:start + 64]
            tail = np.clip((chunk @ basis[:, -2:]) / np.sqrt(variance[-2:]), -8, 8)
            scale = (tail**2 - 1) / np.sqrt(2)
            corr = (tail[..., 0] * tail[..., 1])[..., None]
            parts[LOCATION].append(huber(chunk)[LOCATION])
            for name, coordinates in ((MOMENTS, np.concatenate((scale, corr), axis=-1)),
                                      (SCALE, scale), (CORRELATION, corr)):
                width = coordinates.shape[-1]
                parts[name].append(pca_scores(coordinates, np.eye(width), np.ones(width), arms=('FULL',))['FULL'])
                if matched_prior and name in (SCALE, CORRELATION):
                    s2 = 2 * np.log(LENGTH / ALPHA) / (LENGTH * 3)
                    parts[f'{name}_PRIOR3'].append(masked_scan(coordinates, np.ones_like(coordinates, dtype=bool), s2)[0])
        return {name: np.concatenate(chunks) for name, chunks in parts.items()}

    return score


def _with_banks(raw, scales, banks):
    normalized = {name: values / scales[name] for name, values in raw.items()}
    joint = {bank: np.maximum.reduce([normalized[name] for name in components])
             for bank, components in banks.items()}
    return {name: np.pad(values[:, CONTEXT:], ((0, 0), (CONTEXT, 0)), constant_values=-np.inf)
            for name, values in (raw | joint).items()}


def global_volatility_break(paths):
    """Apply the declared diffuse 1.5-fold variance increase from the first changed day."""
    changed = paths.copy()
    changed[:, ONSET - 1:] *= np.sqrt(1.5)
    return changed


def angular_cross_product(pair):
    """Return the bounded tail product after removing the common two-axis radius."""
    scale = np.abs(pair).max(axis=-1, keepdims=True)
    unit = np.divide(pair, scale, where=scale > 0, out=np.zeros_like(pair, dtype=float))
    denominator = np.square(unit).sum(axis=-1)
    numerator = 2 * unit[..., 0] * unit[..., 1]
    return np.divide(numerator, denominator, where=denominator > 0, out=np.zeros_like(numerator))


def tail_axis_break(paths, axis):
    """Double one FIT tail coordinate from the first changed day."""
    changed = paths.copy()
    post = changed[:, ONSET - 1:]
    post += (post @ axis)[..., None] * axis
    return changed


def weak_correlation_target(paths, basis, variance, rho=WEAK_RHO):
    """Mix the first FIT-standardized tail axis into the second one from the first changed day.

    The update is a declared transform, not a realized correlation: dependent or non-unit starting
    coordinates do not end with correlation rho or unchanged marginal variance.
    """
    if not 0 < rho < 1:
        raise ValueError('the declared mixing coefficient must lie in (0, 1)')
    changed = np.array(paths, dtype=float)
    post = changed[:, ONSET - 1:]
    first = (post @ basis[:, -2]) / np.sqrt(variance[-2])
    second = (post @ basis[:, -1]) / np.sqrt(variance[-1])
    mixed = np.sqrt(1 - rho**2) * second + rho * first
    post += ((mixed - second) * np.sqrt(variance[-1]))[..., None] * basis[:, -1]
    return changed


def run_angular(output, *, axis_scale=False, weak_target=False):
    """Compare standalone correlation scores under a common volatility nuisance."""
    axis_scale = axis_scale or weak_target
    namespace = WEAK_NAMESPACE if weak_target else 2026122075 if axis_scale else 2026122073
    fit = synthetic_fit(namespace=namespace)
    center, basis, variance = fit_geometry(fit)
    arms = ('SIGN_PRODUCT' if axis_scale else 'CLIPPED_PRODUCT', 'ANGULAR_PRODUCT')

    def disturb(paths):
        return tail_axis_break(paths, basis[:, -1]) if axis_scale else global_volatility_break(paths)

    def streams(paths):
        pair = (paths @ basis[:, -2:]) / np.sqrt(variance[-2:])
        values = np.sign(pair) if axis_scale else np.clip(pair, -8., 8.)
        return values[..., 0] * values[..., 1], angular_cross_product(pair)

    fit_scales = [(values.mean(), values.var()) for values in streams(fit - center)]

    def score(paths):
        return {name: pca_scores((values - mean)[..., None], np.eye(1), np.array([var]),
                                 arms=('FULL',))['FULL'][:, CONTEXT:]
                for name, values, (mean, var) in zip(arms, streams(paths), fit_scales, strict=True)}

    label = 'TARGET_WEAK_CORRELATION' if weak_target else 'TARGET_CORRELATION'
    declared = (dict(target_rho=WEAK_RHO, nuisance_namespace=namespace + 1, onset=ONSET, axis_variance_multiplier=4.)
                if weak_target else {})
    rows = []
    for source in SOURCES:
        draw = portable_draw(source, fit - center, basis, variance, namespace=namespace)
        nuisance_draw = portable_draw(source, fit - center, basis, variance, namespace=namespace + 1)
        clean_cal = score(draw('CAL', CAL))
        vol_cal = score(disturb(nuisance_draw('CAL', CAL)))
        clean_hold = score(draw('HOLD', HOLD))
        vol_hold = score(disturb(nuisance_draw('HOLD', HOLD)))
        if weak_target:
            target = weak_correlation_target(draw('ALT', ALT), basis, variance)
        else:
            target = next(paths[0] for case, _, _, _, paths in financial_scenarios(draw('ALT', ALT), basis, variance)
                          if case == 'TARGET_CORRELATION')
        alternatives = {label: score(target), f'{label}_PLUS_VOL': score(disturb(target))}
        for arm in arms:
            clean_boundary = rank_boundary(clean_cal[arm].max(axis=1), ALPHA)[0]
            composite = max(clean_boundary, rank_boundary(vol_cal[arm].max(axis=1), ALPHA)[0])
            for mode, boundary in (('CLEAN_CAL', clean_boundary), ('COMPOSITE_CAL', composite)):
                clean_risk = (clean_hold[arm].max(axis=1) > boundary).mean()
                vol_risk = (vol_hold[arm].max(axis=1) > boundary).mean()
                for case, values in alternatives.items():
                    scored = np.pad(values[arm], ((0, 0), (CONTEXT, 0)), constant_values=-np.inf)
                    event = _outcomes(scored, boundary, 1)
                    rows.append(dict(source=source, namespace=namespace, **declared, arm=arm, case=case,
                                     calibration=mode, cutoff=boundary, alpha=ALPHA, cal_per_case=CAL, hold_per_case=HOLD,
                                     alt_bases=ALT, horizon_days=HORIZON, monitored_days=LENGTH - CONTEXT,
                                     clean_risk=clean_risk, volatility_risk=vol_risk, **_summarize(event, True)))
    output.mkdir(parents=True, exist_ok=True)
    name = ('c0_weak_correlation.csv' if weak_target else
            'c0_axis_scale_correlation.csv' if axis_scale else 'c0_angular_correlation.csv')
    save_fair_csv(pd.DataFrame(rows), output / name)


def run(output, *, matched_prior=False, fit_stability=False, volatility_nuisance=False):
    """Compare a three-channel covariance bank with the corrected combined-moment bank."""
    matched_prior = matched_prior or fit_stability or volatility_nuisance
    namespaces = (2026122060, 2026122061, 2026122062, 2026122063) if fit_stability else (NAMESPACE + int(matched_prior),)
    banks = BANKS | {MATCHED: (LOCATION, MATCH_SCALE, MATCH_CORRELATION)} if matched_prior else BANKS
    references = ((MATCHED, SPLIT), (MATCHED, COMBINED), (SPLIT, COMBINED)) if matched_prior else ((SPLIT, COMBINED),)
    if volatility_nuisance:
        namespaces = (2026122064,)
        banks = {name: banks[name] for name in (COMBINED, MATCHED)}
        references = ((MATCHED, COMBINED),)
    metrics, scales_rows, pairs = [], [], []
    for namespace, source in product(namespaces, SOURCES):
        fit = synthetic_fit(namespace=namespace)
        center, basis, variance = fit_geometry(fit)
        score = component_scorer(basis, variance, matched_prior=matched_prior)
        draw = portable_draw(source, fit - center, basis, variance, namespace=namespace)
        norm = score(draw('NORM', NORM))
        supported = {name: values[:, CONTEXT:] for name, values in norm.items()}
        if any(values.shape != (NORM, LENGTH - CONTEXT) or not np.isfinite(values).all()
               for values in supported.values()):
            raise ValueError(f'{source}: invalid supported NORM scores')
        scales = {name: float(np.quantile(values.max(axis=1), .95)) for name, values in supported.items()}
        if any(not np.isfinite(value) or value <= 0 for value in scales.values()):
            raise ValueError(f'{source}: invalid positive NORM scales {scales}')
        fit_id = dict(namespace=namespace) if fit_stability else {}
        scales_rows.extend(dict(source=source, component=name, scale=value, norm_paths=NORM, **fit_id)
                           for name, value in scales.items())
        calibration = draw('CAL', CAL)
        _checked_adapter(lambda paths: _with_banks(score(paths), scales, banks), calibration[:3])
        cal = _with_banks(score(calibration), scales, banks)
        cutoffs = {name: rank_boundary(values.max(axis=1), ALPHA)[0] for name, values in cal.items()
                   if not volatility_nuisance or name in banks}
        calibration_rules = {None: cutoffs}
        cases = [('HOLD', 'CLEAN', 1, draw('HOLD', HOLD))]
        if volatility_nuisance:
            nuisance_draw = portable_draw(source, fit - center, basis, variance, namespace=namespace + 1)
            nuisance_cal = _with_banks(score(global_volatility_break(nuisance_draw('CAL', CAL))), scales, banks)
            composite = {name: max(boundary, rank_boundary(nuisance_cal[name].max(axis=1), ALPHA)[0])
                         for name, boundary in cutoffs.items()}
            calibration_rules = {'CLEAN_CAL': cutoffs, 'COMPOSITE_CAL': composite}
            cases.append(('HOLD', 'NUISANCE_VOL', 1, global_volatility_break(nuisance_draw('HOLD', HOLD))))
        for kind, support, strength, signs, paths in financial_scenarios(draw('ALT', ALT), basis, variance):
            if volatility_nuisance and kind != 'TARGET_CORRELATION':
                continue
            if (kind == 'TARGET_CORRELATION' or (kind == 'TARGET_VOL' and not matched_prior)
                    or (kind == 'MEAN' and support == 'TAIL' and strength == .125)):
                paths = paths.swapaxes(0, 1).reshape(-1, LENGTH, len(variance))
                cases.append(('ALT', kind, len(signs), paths))
                if volatility_nuisance:
                    cases.append(('ALT', 'TARGET_CORRELATION_PLUS_VOL', len(signs), global_volatility_break(paths)))
        for role, case, signs, paths in cases:
            raw = score(paths)
            levels = _with_banks(raw, scales, banks)
            identity = dict(source=source, namespace=namespace, role=role, case=case, alpha=ALPHA, cal_paths=CAL,
                            bases=len(paths) // signs, signs=signs, onset=ONSET, first_supported_day=CONTEXT + 1,
                            horizon_days=HORIZON)
            for rule, boundaries in calibration_rules.items():
                if rule:
                    identity.update(calibration=rule, nuisance_variance_multiplier=1.5)
                outcomes = {}
                for name, boundary in boundaries.items():
                    event = outcomes[name] = _outcomes(levels[name], boundary, signs)
                    wins = {}
                    if name in banks:
                        first = first_hits(levels[name], boundary)
                        active = np.flatnonzero(first > 0)
                        labels = banks[name]
                        at = np.column_stack([raw[component][active, first[active] - 1] / scales[component]
                                              for component in labels])
                        winner = at.argmax(axis=1)
                        wins = {f'win_{component}': int((winner == i).sum()) for i, component in enumerate(labels)}
                        wins['win_ties'] = int(((at == at.max(axis=1, keepdims=True)).sum(axis=1) > 1).sum())
                    metrics.append(dict(identity, arm=name, cutoff=boundary, **_summarize(event, role == 'ALT'), **wins))
                key = 'loss' if role == 'ALT' else 'alarm'
                for name, reference in references:
                    left, right = outcomes[name], outcomes[reference]
                    pairs.append(dict(identity, arm=name, reference=reference,
                                      **paired_contrast(left[key].mean(axis=1), right[key].mean(axis=1),
                                                        binary=role == 'HOLD')))
    output.mkdir(parents=True, exist_ok=True)
    prefix = ('c0_volatility_nuisance' if volatility_nuisance else 'c0_fit_stability' if fit_stability else
              'c0_matched_prior' if matched_prior else 'c0_split_bank')
    for label, rows in (('metrics', metrics), ('scales', scales_rows), ('pairs', pairs)):
        save_fair_csv(pd.DataFrame(rows), output / f'{prefix}_{label}.csv')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--matched-prior', action='store_true')
    mode.add_argument('--fit-stability', action='store_true')
    mode.add_argument('--volatility-nuisance', action='store_true')
    mode.add_argument('--angular-correlation', action='store_true')
    mode.add_argument('--axis-scale-correlation', action='store_true')
    mode.add_argument('--weak-correlation-target', action='store_true')
    args = parser.parse_args()
    if args.angular_correlation or args.axis_scale_correlation or args.weak_correlation_target:
        run_angular(args.output, axis_scale=args.axis_scale_correlation, weak_target=args.weak_correlation_target)
    else:
        run(args.output, matched_prior=args.matched_prior, fit_stability=args.fit_stability,
            volatility_nuisance=args.volatility_nuisance)

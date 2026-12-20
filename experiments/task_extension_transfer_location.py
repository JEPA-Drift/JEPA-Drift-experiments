"""C12: the C9 arms re-scored under one common LOCATION statistic, with ANY_CHANGE kept as a separate endpoint."""
import argparse
import math
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.jepa_cond.robust_signed import epoch_log_wealth, predictable_projections, signed_log_factors
from experiments.jepa_cond.temporal import CONTEXT
from experiments.pca_ia_financial_risk import SOURCES, financial_scorer, portable_draw
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _checked_adapter
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.robust_finance import HORIZON, NUISANCE, _interventions, _outcomes, _summarize
from experiments.task_robust_bank_maxima import (
    CHANGE, FIT_SCALE, NAMESPACE, TARGETS, FrozenBank, _cases, select_components, synthetic_fit,
)
from experiments.task_robust_transfer_c9 import (
    CONTROL_ARM, SOFT, case_label, control_scores, transfer_forecast, whiten,
)
from jepadrift.pipelines import save_fair_csv


RAW_ARM, HALF_ARM, ADAPTIVE_ARM, HUBER_ARM, RANK_ARM = (
    'RAW_BANK_LOCATION', 'HALF_RAW_HALF_FULL', 'STANDALONE_ADAPTIVE', 'HUBER_SOFT', 'STUDENT_RANK')
LOCATION_ARMS = (RAW_ARM, HALF_ARM, ADAPTIVE_ARM, HUBER_ARM, RANK_ARM)
LOCATION, ANY_CHANGE = 'LOCATION', 'ANY_CHANGE'
STATISTIC = {LOCATION: 'SOFT30_SIGNED_EPOCH_WEALTH_OF_WHITENED_PROJECTIONS',
             ANY_CHANGE: 'FROZEN_FLAT_Q95_JOINT_BANK_UNCHANGED'}
ARM_NOTE = {
    RAW_ARM: 'FIXED_FIT_WHITENED_AXES_ALONE',
    HALF_ARM: 'HALF_PRIOR_ON_FIXED_AXES_HALF_ON_FULL_COVARIANCE_DIRECTION',
    ADAPTIVE_ARM: 'PAST_MEAN_DIRECTION_ALONE_NO_FIXED_AXES',
    HUBER_ARM: 'SOFT30_TRANSFORM_OF_FULL_COVARIANCE_FORECAST_IDENTICAL_TO_C9_TRANSFER',
    RANK_ARM: 'FIT_RANK_TRANSFORM_OF_FULL_COVARIANCE_FORECAST',
    CONTROL_ARM: 'C9_CONTROL_UNCHANGED_ANY_CHANGE_TARGET_SHAPE_ALARMS_ARE_DETECTIONS',
}
DEFAULTS = dict(norm_paths=32, cal_paths=256, hold_paths=256, alt_bases=96, fit_rows=1260)
ALPHAS = (.05, .125)
GROUP = ('source', 'endpoint', 'arm', 'calibration', 'alpha')


def location_statistic(projection, *, burn=CONTEXT):
    """The one LOCATION statistic: soft-.30 signed epoch wealth of a (path, day, direction) tensor after burn."""
    wealth = epoch_log_wealth(signed_log_factors(np.asarray(projection, dtype=float)[:, burn:], soft=SOFT))
    return np.pad(wealth, ((0, 0), (burn, 0)), constant_values=-np.inf)


def raw_bank_location(z):
    """Fixed raw joint bank under LOCATION: every FIT-whitened axis as a fixed signed direction."""
    return location_statistic(z)


def rank_score(projection, reference):
    """Centred score sqrt(3) sign(v) F(|v|) with F the FIT empirical CDF of |v|; local, no frozen rank helper exists."""
    ordered = np.sort(np.abs(np.asarray(reference, dtype=float)).ravel())
    v = np.asarray(projection, dtype=float)
    rank = (np.searchsorted(ordered, np.abs(v), side='right') + 1) / (len(ordered) + 2)
    return math.sqrt(3.) * np.sign(v) * rank


def fit_values(fit, center, basis, variance):
    """Full-covariance projections of the FIT rows, the only reference the rank transform reads."""
    return transfer_forecast(whiten((np.asarray(fit, dtype=float) - center)[None], basis, variance))[0]


def location_scores(z, reference, arms=LOCATION_ARMS):
    """Score whitened paths with each requested arm under the LOCATION statistic, reading only what that arm needs."""
    z, need = np.asarray(z, dtype=float), set(arms)
    if not need <= set(LOCATION_ARMS):
        raise ValueError(f'arms must be members of {LOCATION_ARMS}')
    raw = raw_bank_location(z) if need & {RAW_ARM, HALF_ARM} else None
    full = transfer_forecast(z)[..., None] if need & {HALF_ARM, HUBER_ARM, RANK_ARM} else None
    huber = location_statistic(full) if need & {HALF_ARM, HUBER_ARM} else None
    table = {RAW_ARM: lambda: raw,
             HALF_ARM: lambda: np.logaddexp(raw, huber) - math.log(2.),
             ADAPTIVE_ARM: lambda: location_statistic(predictable_projections(z)[1]),
             HUBER_ARM: lambda: huber,
             RANK_ARM: lambda: location_statistic(rank_score(full, reference))}
    return {arm: table[arm]() for arm in arms}


def endpoint_scorer(bank, scorer, basis, variance, reference):
    """Score one path array per endpoint: LOCATION for every arm, ANY_CHANGE only for the frozen flat bank."""
    def score(paths):
        paths = np.asarray(paths, dtype=float)
        return {LOCATION: location_scores(whiten(paths, basis, variance), reference),
                ANY_CHANGE: {CONTROL_ARM: control_scores(bank, scorer(paths))}}

    return score


def calibrate(groups, alpha):
    """CLEAN_CAL from the clean CAL group and COMPOSITE_CAL as the maximum over all groups, both on path maxima."""
    bounds = [rank_boundary(np.asarray(group).max(axis=1), alpha)[0] for group in groups]
    return {'CLEAN_CAL': bounds[0], 'COMPOSITE_CAL': max(bounds)}


def metric_row(info, endpoint, arm, event, *, role, kind):
    """Risks, recall and capped delay of one arm, with targets read from the endpoint and never from the arm name."""
    summary, targets = _summarize(event, role == 'ALT'), TARGETS[endpoint]
    nuisance = role == 'HOLD' and kind in NUISANCE and CHANGE[kind] not in targets
    delay = summary['capped_loss']
    return dict(info, endpoint=endpoint, statistic=STATISTIC[endpoint], arm=arm, arm_note=ARM_NOTE.get(arm),
                target=role == 'ALT' and CHANGE[kind] in targets,
                clean_risk=summary['alarm'] if role == 'HOLD' and kind == 'CLEAN' else None,
                nuisance_risk=summary['alarm'] if nuisance else None, recall=summary['recall'],
                capped_mean_delay=delay, capped_loss=None if delay is None else (HORIZON - delay) / HORIZON,
                alarm=summary['alarm'], prealarm=summary['prealarm'])


def with_worst_risk(frame):
    """Attach the worst clean or nuisance HOLD risk over all cases of one source, endpoint, arm, mode and alpha."""
    risk = frame[['clean_risk', 'nuisance_risk']].astype(float).max(axis=1)
    return frame.assign(worst_risk=risk.groupby([frame[key] for key in GROUP]).transform('max'))


def run(output, *, norm_paths, cal_paths, hold_paths, alt_bases, fit_rows, alphas=ALPHAS, sources=SOURCES):
    """Score every arm at one LOCATION objective calibrated on CAL maxima, with ANY_CHANGE as its own endpoint."""
    counts = (norm_paths, cal_paths, hold_paths, alt_bases, fit_rows)
    if (any(isinstance(n, bool) or not isinstance(n, (int, np.integer)) for n in counts)
            or min(norm_paths, hold_paths, alt_bases) < 2 or fit_rows <= 2 * len(FIT_SCALE)):
        raise ValueError('need integer counts, two or more NORM, HOLD and ALT paths and a longer FIT')
    if not alphas or any(not 0 < a < 1 or int(Decimal(str(a)) * (cal_paths + 1)) < 1 for a in alphas):
        raise ValueError('every alpha needs a CAL rank: int(alpha * (cal_paths + 1)) >= 1')
    if not sources or not set(sources) <= set(SOURCES):
        raise ValueError(f'sources must be members of {SOURCES}')
    fit = synthetic_fit(fit_rows)
    center, basis, variance = fit_geometry(fit)
    scorer, reference = financial_scorer(basis, variance), fit_values(fit, center, basis, variance)
    rows = []
    for source in sources:
        draw = portable_draw(source, fit - center, basis, variance, namespace=NAMESPACE)
        bank = FrozenBank.fit_components(select_components(scorer(draw('NORM', norm_paths))))
        score = endpoint_scorer(bank, scorer, basis, variance, reference)
        cal_base = draw('CAL', cal_paths)
        for endpoint in STATISTIC:
            _checked_adapter(lambda paths, e=endpoint: score(paths)[e], cal_base[:3])
        groups = [score(cal_base)]
        groups += [score(paths) for *_, paths in _interventions(cal_base, basis, variance, alt=False)]
        cutoffs = {(endpoint, arm, mode, alpha): cutoff
                   for endpoint, arms in groups[0].items() for arm in arms for alpha in alphas
                   for mode, cutoff in calibrate([group[endpoint][arm] for group in groups], alpha).items()}
        info = dict(source=source, namespace=NAMESPACE, fit='SYNTHETIC_GARCH_T_FIT', fit_rows=fit_rows,
                    width=len(variance), epoch=LENGTH, burn=CONTEXT, onset=ONSET, horizon=HORIZON,
                    delay_definition='LAG_PLUS_ONE', norm_paths=norm_paths, cal_paths=cal_paths,
                    cal_nuisance_groups=len(groups) - 1, hold_paths=hold_paths, alt_bases=alt_bases)
        seen = set()
        for role, kind, support, strength, signs, paths in _cases(draw, basis, variance, hold_paths, alt_bases):
            scored, case = score(paths), case_label(role, kind, support, strength)
            if case in seen:
                raise ValueError(f'duplicate case label {case} for {source}')
            seen.add(case)
            for (endpoint, arm, mode, alpha), cutoff in cutoffs.items():
                row = dict(info, role=role, case=case, kind=kind, change=CHANGE[kind], support=support,
                           gaussian_j_proxy=strength, bases=len(paths) // signs, signs=signs, calibration=mode,
                           alpha=alpha, cutoff=cutoff)
                event = _outcomes(scored[endpoint][arm], cutoff, signs)
                rows.append(metric_row(row, endpoint, arm, event, role=role, kind=kind))
        print(f'{source}: {len(seen)} cases scored at {len(cutoffs)} cutoffs', flush=True)
    frame = with_worst_risk(pd.DataFrame(rows))
    output.mkdir(parents=True, exist_ok=True)
    for endpoint in STATISTIC:
        part = frame[frame['endpoint'] == endpoint].reset_index(drop=True)
        save_fair_csv(part, output / f'c12_{endpoint.lower()}_metrics.csv')


def main(argv=None):
    """Command-line entry: every pilot count, alpha and source is an option."""
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    for name, value in DEFAULTS.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=value)
    parser.add_argument('--alphas', type=float, nargs='+', default=list(ALPHAS))
    parser.add_argument('--sources', nargs='+', choices=SOURCES, default=list(SOURCES))
    args = parser.parse_args(argv)
    run(args.output, alphas=tuple(args.alphas), sources=tuple(args.sources),
        **{name: getattr(args, name) for name in DEFAULTS})


if __name__ == '__main__':
    main()

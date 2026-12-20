"""C9: monitor the frozen dense covariance direction on the public financial runner's own paths.

TRANSFER_FULL_SHRINKAGE applies ``preconditioned_directions`` unchanged (its .95 EWMA and .8 C + .2 I state)
to the FIT-whitened coordinates the source runner already uses for its BET arms, keeps only the COVARIANCE
(full dense solve) column, and forms the same soft-.30 signed epoch wealth as ``directional_banks`` on the
source runner's CONTEXT burn. The control is the source runner's FLAT_Q95_JOINT_ORIGINAL bank, scored by
``FrozenBank.score`` without modification. Both arms are scored on the same path arrays, onsets, role draws
and calibration rules, so every contrast is paired per base. Nothing is refitted on the financial paths.
"""
import argparse
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.jepa_cond.robust_signed import epoch_log_wealth, signed_log_factors
from experiments.jepa_cond.temporal import CONTEXT
from experiments.pca_ia_financial_risk import SOURCES, financial_scorer, portable_draw
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _checked_adapter
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.robust_finance import ALPHAS, HORIZON, NUISANCE, _interventions, _outcomes, _summarize
from experiments.task_robust_bank_maxima import (
    CHANGE, COUNTS, FIT_ROWS, FIT_SCALE, FLAT_BANK, NAMESPACE, SMOKE, TARGETS, FrozenBank, _cases,
    select_components, synthetic_fit,
)
from experiments.task_robust_directions import direction_columns, preconditioned_directions
from jepadrift.pipelines import save_fair_csv


TRANSFER_ARM, CONTROL_ARM = 'TRANSFER_FULL_SHRINKAGE', FLAT_BANK
ARMS = (TRANSFER_ARM, CONTROL_ARM)
ENDPOINT = {TRANSFER_ARM: 'LOCATION', CONTROL_ARM: 'ANY_CHANGE'}
FULL_COLUMN = direction_columns().index('COVARIANCE')
SOFT = .30
KEY = ('source', 'role', 'case', 'calibration', 'alpha')


def whiten(paths, basis, variance):
    """FIT-whitened coordinates of FIT-centred paths, the projection the source runner gives its BET arms."""
    return (np.asarray(paths, dtype=float) @ basis) / np.sqrt(variance)


def transfer_forecast(z, *, directions=preconditioned_directions):
    """Day-d projection on the frozen full-covariance direction formed from the state strictly before day d."""
    forecast = np.asarray(directions(z), dtype=float)
    if forecast.shape != (*np.shape(z)[:2], len(direction_columns())):
        raise ValueError('directions must return the (path, day, column) layout of direction_columns()')
    return forecast[..., FULL_COLUMN]


def transfer_scores(z, *, burn=CONTEXT, directions=preconditioned_directions):
    """Soft-.30 signed epoch wealth of the full column after ``burn``; days before ``burn`` are -inf."""
    column = transfer_forecast(z, directions=directions)[..., None]
    wealth = epoch_log_wealth(signed_log_factors(column[:, burn:], soft=SOFT))
    return np.pad(wealth, ((0, 0), (burn, 0)), constant_values=-np.inf)


def control_scores(bank, raw):
    """The source runner's original flattened-q95 joint bank, unchanged."""
    return bank.score(raw)[CONTROL_ARM]


def paired_scorer(bank, scorer, basis, variance):
    """Score one path array with both arms, so every comparison shares paths, onset and clock."""
    def score(paths):
        paths = np.asarray(paths, dtype=float)
        return {TRANSFER_ARM: transfer_scores(whiten(paths, basis, variance)),
                CONTROL_ARM: control_scores(bank, scorer(paths))}

    return score


def case_label(role, kind, support, strength):
    """Unique case name inside one source: role, intervention, support and Gaussian J proxy."""
    level = 'NA' if strength is None or np.isnan(strength) else f'{strength:g}'
    return f'{role}/{kind}/{support}/{level}'


def metric_row(info, arm, event, *, role, kind):
    """Clean risk, registered nuisance risk, recall and capped delay of one arm on one case."""
    summary = _summarize(event, role == 'ALT')
    targets = TARGETS[ENDPOINT[arm]]
    nuisance = role == 'HOLD' and kind in NUISANCE and CHANGE[kind] not in targets
    return dict(info, arm=arm, endpoint=ENDPOINT[arm], target=role == 'ALT' and CHANGE[kind] in targets,
                clean_risk=summary['alarm'] if role == 'HOLD' and kind == 'CLEAN' else None,
                nuisance_risk=summary['alarm'] if nuisance else None, recall=summary['recall'],
                capped_mean_delay=summary['capped_loss'], conditional_delay=summary['conditional_delay'],
                alarm=summary['alarm'], prealarm=summary['prealarm'])


def paired_report(events):
    """Transfer minus control per base for every KEY holding both arms; differences and counts, no p-value."""
    rows = []
    for key, arms in events.items():
        if TRANSFER_ARM not in arms or CONTROL_ARM not in arms:
            continue
        left, right = arms[TRANSFER_ARM], arms[CONTROL_ARM]
        if left['alarm'].shape != right['alarm'].shape:
            raise ValueError(f'{key}: arms are not scored on identical bases and signs')
        alarm = left['alarm'].any(axis=1).astype(float) - right['alarm'].any(axis=1)
        loss = left['loss'].mean(axis=1) - right['loss'].mean(axis=1)
        row = dict(zip(KEY, key))
        rows.append(dict(row, arm=TRANSFER_ARM, reference=CONTROL_ARM, paired_bases=len(alarm),
                         any_alarm_difference=float(alarm.mean()),
                         capped_loss_difference=float(loss.mean()) if row['role'] == 'ALT' else None))
    return rows


def run(output, *, norm_paths, cal_paths, hold_paths, alt_bases, alphas=ALPHAS, sources=SOURCES,
        fit_rows=FIT_ROWS):
    """Pair the frozen full-covariance direction with the original joint bank on the public synthetic paths."""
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
    scorer = financial_scorer(basis, variance)
    metrics, paired = [], []
    for source in sources:
        draw = portable_draw(source, fit - center, basis, variance, namespace=NAMESPACE)
        bank = FrozenBank.fit_components(select_components(scorer(draw('NORM', norm_paths))))
        score = paired_scorer(bank, scorer, basis, variance)
        cal_base = draw('CAL', cal_paths)
        _checked_adapter(score, cal_base[:3])
        groups = [score(cal_base)]
        groups += [score(paths) for *_, paths in _interventions(cal_base, basis, variance, alt=False)]
        cutoffs = {}
        for arm in ARMS:
            for alpha in alphas:
                bounds = [rank_boundary(group[arm].max(axis=1), alpha)[0] for group in groups]
                cutoffs[arm, 'CLEAN_CAL', alpha], cutoffs[arm, 'COMPOSITE_CAL', alpha] = bounds[0], max(bounds)
        info = dict(source=source, namespace=NAMESPACE, fit='SYNTHETIC_GARCH_T_FIT', fit_rows=fit_rows,
                    width=len(variance), epoch=LENGTH, burn=CONTEXT, first_supported_day=CONTEXT + 1, onset=ONSET,
                    horizon=HORIZON, delay_definition='LAG_PLUS_ONE', transfer_input='FIT_WHITENED',
                    transfer_column=direction_columns()[FULL_COLUMN], norm_paths=norm_paths, cal_paths=cal_paths,
                    cal_nuisance_groups=len(groups) - 1, hold_paths=hold_paths, alt_bases=alt_bases)
        events = {}
        for role, kind, support, strength, signs, paths in _cases(draw, basis, variance, hold_paths, alt_bases):
            scored, case = score(paths), case_label(role, kind, support, strength)
            for (arm, mode, alpha), cutoff in cutoffs.items():
                slot = events.setdefault((source, role, case, mode, alpha), {})
                if arm in slot:
                    raise ValueError(f'duplicate case label {case} for {source}')
                slot[arm] = event = _outcomes(scored[arm], cutoff, signs)
                row = dict(info, role=role, case=case, kind=kind, change=CHANGE[kind], support=support,
                           gaussian_j_proxy=strength, bases=len(paths) // signs, signs=signs, calibration=mode,
                           alpha=alpha, cutoff=cutoff)
                metrics.append(metric_row(row, arm, event, role=role, kind=kind))
        paired.extend(dict(info, **row) for row in paired_report(events))
        print(f'{source}: {len(events)} paired keys', flush=True)
    output.mkdir(parents=True, exist_ok=True)
    for label, rows in (('metrics', metrics), ('paired', paired)):
        save_fair_csv(pd.DataFrame(rows), output / f'c9_transfer_{label}.csv')


def main(argv=None):
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--smoke', action='store_true', help='bounded SMOKE preset of the source runner')
    for name in ('norm_paths', 'cal_paths', 'hold_paths', 'alt_bases'):
        parser.add_argument(f"--{name.replace('_', '-')}", type=int)
    parser.add_argument('--alphas', type=float, nargs='+')
    parser.add_argument('--sources', nargs='+', choices=SOURCES, default=list(SOURCES))
    args = parser.parse_args(argv)
    preset = SMOKE if args.smoke else COUNTS
    options = dict(preset, **{name: getattr(args, name) for name in preset if getattr(args, name) is not None})
    options['alphas'] = tuple(options['alphas'])
    run(args.output, sources=tuple(args.sources), **options)


if __name__ == '__main__':
    main()

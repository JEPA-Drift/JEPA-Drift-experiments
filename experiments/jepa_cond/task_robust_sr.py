import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from jepadrift.monitors.eprocess import first_alarm
from jepadrift.pipelines import save_fair_csv

from . import next_l2_continuous as law
from .audit_metrics import event_outcomes, first_hits, rank_boundary
from .next_l3_nuisance import CLEAN, ROTATE, nuisance
from .robust_evidence import SIGN, SOFT, STUDENT, family_log_factors, unit_weights
from .robust_evidence_sim import _setup
from .robust_signed import epoch_log_wealth, log_sr_wealth


NAMESPACE, GAMMA, ALPHA, HORIZON, CENSOR = 2026122064, 252, .05, 125, 2000
N_CAL, N_HOLD, N_ALT = 512, 768, 192


def run(output):
    """Read ARL at a fixed e-SR boundary and fixed-window risk with independent CAL separately."""
    setup = _setup('f4t7')
    weights = unit_weights(setup['static'], setup['basis'])
    direction = setup['shift']('TAIL', .05, setup['axes'][:, -1])
    factors = (SIGN, SOFT, STUDENT)

    def scores(paths, *, include_epoch):
        parts = defaultdict(list)
        for offset in range(0, len(paths), 32):
            projection = paths[offset:offset + 32] @ weights
            for name in factors:
                increments = family_log_factors(name, projection)
                parts['SR', name].append(log_sr_wealth(increments))
                if include_epoch:
                    parts['EPOCH', name].append(epoch_log_wealth(increments))
        return {key: np.concatenate(chunks) for key, chunks in parts.items()}

    cal = scores(law.draw('CAL', N_CAL, HORIZON, 't7', NAMESPACE), include_epoch=True)
    null_paths = law.draw('HOLD', N_HOLD, CENSOR, 't7', NAMESPACE)
    hold_long = scores(null_paths, include_epoch=False)
    hold_short = scores(null_paths[:, :HORIZON], include_epoch=True)
    alt_base = law.draw('ALT', N_ALT, HORIZON, 't7', NAMESPACE)
    alt_paths = np.repeat(alt_base, 2, axis=0)
    alt_paths[::2] += direction
    alt_paths[1::2] -= direction
    alt = scores(alt_paths, include_epoch=True)
    arl, window = [], []
    for arm, null in hold_long.items():
        _, factor = arm
        first = first_alarm(null, GAMMA)
        first_alt = first_alarm(alt[arm], GAMMA)
        arl.append(dict(namespace=NAMESPACE, accumulator='SR', factor=factor, gamma=GAMMA, hold_paths=N_HOLD,
                        censor_days=CENSOR, alt_bases=N_ALT, alt_horizon_days=HORIZON,
                        restricted_mean_run_length_days=np.where(first >= 0, first + 1, CENSOR).mean(),
                        censor_rate=(first < 0).mean(), observed_alarm_by_125_days=((first >= 0) & (first < HORIZON)).mean(),
                        reset_recall=(first_alt >= 0).mean(),
                        reset_capped_delay_days=np.where(first_alt >= 0, first_alt + 1, HORIZON).mean()))
    for arm, null in hold_short.items():
        accumulator, factor = arm
        cutoff, _ = rank_boundary(cal[arm].max(axis=1), ALPHA)
        first = first_hits(alt[arm], cutoff)
        window.append(dict(namespace=NAMESPACE, accumulator=accumulator, factor=factor, alpha=ALPHA, log_cutoff=cutoff,
                           horizon_days=HORIZON, cal_paths=N_CAL, hold_paths=N_HOLD, alt_bases=N_ALT,
                           horizon_risk=(null.max(axis=1) > cutoff).mean(), reset_recall=(first > 0).mean(),
                           reset_capped_delay_days=np.where(first > 0, first, HORIZON).mean()))
    output.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(arl), output / 'b2_sr_arl.csv')
    save_fair_csv(pd.DataFrame(window), output / 'b2_sr_horizon.csv')


def fixed_window_scores(increments, monitored_days):
    """Use a common causal prefix and the specified finite-epoch normalization."""
    prefix = increments[:, :monitored_days]
    return {'SR': log_sr_wealth(prefix), 'EPOCH': epoch_log_wealth(prefix)}


def run_delayed(output):
    """Compare horizon-specific risk after a delayed onset with Student evidence fixed."""
    setup = _setup('f4t7')
    weights = unit_weights(setup['static'], setup['basis'])
    direction = setup['shift']('TAIL', .05, setup['axes'][:, -1])
    namespace, windows = 2026122071, (60, 250)
    days = law.ONSET - 1 + max(windows)
    cases = (CLEAN, ROTATE)

    def paths(role, count, cell):
        raw = law.draw(role, count, days, 't7', namespace + cell)
        return nuisance(raw, cases[cell], setup['axes'])

    def increments(raw):
        return family_log_factors(STUDENT, raw[:, law.CONTEXT:] @ weights)

    calibration = [increments(paths('CAL', N_CAL, cell)) for cell in range(len(cases))]
    holdout = [increments(paths('HOLD', N_HOLD, cell)) for cell in range(len(cases))]
    alt = np.repeat(paths('ALT', N_ALT, 1), 2, axis=0)
    alt[::2, law.ONSET - 1:] += direction
    alt[1::2, law.ONSET - 1:] -= direction
    alt_increments = increments(alt)
    rows = []
    for window in windows:
        end = law.ONSET - 1 + window
        monitored = end - law.CONTEXT
        cal = [fixed_window_scores(values, monitored) for values in calibration]
        hold = [fixed_window_scores(values, monitored) for values in holdout]
        for arm, scores in fixed_window_scores(alt_increments, monitored).items():
            theoretical = np.log(monitored / ALPHA) if arm == 'SR' else -np.log(ALPHA)
            empirical = max(rank_boundary(group[arm].max(axis=1), ALPHA)[0] for group in cal)
            for rule, boundary in (('THEORETICAL_WINDOW', theoretical), ('COMPOSITE_CAL', empirical)):
                risk = [(group[arm].max(axis=1) > boundary).mean() for group in hold]
                first = first_hits(scores, boundary).reshape(-1, 2)
                first = np.where(first > 0, first + law.CONTEXT, -1)
                event = event_outcomes(first, trajectory_days=end, onset=law.ONSET, horizon=window)
                loss = np.where(event['hit'], event['lag'] + 1, window)
                rows.append(dict(namespace=namespace, accumulator=arm, factor=STUDENT, cutoff_rule=rule,
                                 cutoff=boundary, horizon_days=window, monitored_days=monitored, onset_day=law.ONSET,
                                 clean_risk=risk[0], rotated_risk=risk[1], worst_risk=max(risk), cal_per_case=N_CAL,
                                 hold_per_case=N_HOLD, alt_bases=N_ALT, prealarm=event['prealarm'].mean(),
                                 recall=event['hit'].mean(), capped_mean_days=loss.mean()))
    output.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(rows), output / 'd_sr_delayed_horizons.csv')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--delayed-horizons', action='store_true')
    args = parser.parse_args()
    (run_delayed if args.delayed_horizons else run)(args.output)

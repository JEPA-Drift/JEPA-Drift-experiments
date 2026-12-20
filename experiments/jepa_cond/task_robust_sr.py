import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

from jepadrift.monitors.eprocess import first_alarm
from jepadrift.pipelines import save_fair_csv

from . import next_l2_continuous as law
from .audit_metrics import first_hits, rank_boundary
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


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    run(args.output)

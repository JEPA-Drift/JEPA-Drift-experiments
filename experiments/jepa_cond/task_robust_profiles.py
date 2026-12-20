import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from jepadrift.pipelines import save_fair_csv

from . import next_l2_continuous as law
from .audit_metrics import event_outcomes, first_hits, paired_contrast, rank_boundary
from .next_l3_nuisance import CLEAN, ROTATE, nuisance
from .robust_evidence import SIGN, SOFT, STUDENT, family_log_factors, unit_weights
from .robust_evidence_sim import _setup
from .robust_signed import epoch_log_wealth


NAMESPACE, ALPHA, N_NULL, N_ALT = 2026122054, .05, 512, 128
TRANSIENT_DAYS, RAMP_DAYS = 16, 64


def mean_profiles(days):
    """Return fixed post-onset abrupt, transient and ramp envelopes."""
    elapsed = np.arange(1, days + 1)
    return {"ABRUPT": np.ones(days), "TRANSIENT_16": (elapsed <= TRANSIENT_DAYS).astype(float),
            "RAMP_64": np.minimum(elapsed / RAMP_DAYS, 1.)}


def match_energy(envelope, horizon):
    """Set the sum of squared changes inside the detection window to the unit abrupt sum."""
    envelope = np.asarray(envelope, dtype=float)
    if envelope.ndim != 1 or not 1 <= horizon <= len(envelope) or not np.isfinite(envelope).all():
        raise ValueError("a finite envelope must cover the detection window")
    energy = np.square(envelope[:horizon]).sum()
    if energy == 0:
        raise ValueError("the detection window must contain a change")
    return envelope * np.sqrt(horizon / energy)


def run(output, *, stopped_accounts=False, matched_energy=False):
    """Compare loss for a fixed TAIL direction under three mean-change profiles."""
    setup = _setup('f4t7')
    weights = unit_weights(setup['static'], setup['basis'])
    shift = setup['shift']('TAIL', .05, setup['axes'][:, -1])
    cases = (CLEAN, ROTATE)
    namespace = 2026122066 if matched_energy else 2026122057 if stopped_accounts else NAMESPACE

    def paths(role, n, offset=0):
        return law.draw(role, n, law.T, 't7', namespace + offset)

    def scores(projected):
        if stopped_accounts:
            factors = family_log_factors(STUDENT, projected[:, law.CONTEXT:])
            return {"STUDENT_EPOCH": epoch_log_wealth(factors),
                    "STUDENT_STOP_16": epoch_log_wealth(factors, duration=TRANSIENT_DAYS)}
        factors = (STUDENT,) if matched_energy else (SIGN, SOFT, STUDENT)
        return {factor: epoch_log_wealth(family_log_factors(factor, projected[:, law.CONTEXT:])) for factor in factors}

    cal = {case: scores(nuisance(paths('CAL', N_NULL, i), case, setup['axes']) @ weights)
           for i, case in enumerate(cases)}
    hold = {case: scores(nuisance(paths('HOLD', N_NULL, i), case, setup['axes']) @ weights)
            for i, case in enumerate(cases)}
    base = paths('ALT', N_ALT)
    rows = []
    abrupt_loss = None
    for profile, envelope in mean_profiles(law.T - law.ONSET + 1).items():
        if stopped_accounts and profile == "RAMP_64":
            continue
        if matched_energy:
            envelope = match_energy(envelope, law.H)
        signed = np.repeat(base, 2, axis=0)
        shift_path = envelope[:, None] * shift
        signed[::2, law.ONSET - 1:] += shift_path
        signed[1::2, law.ONSET - 1:] -= shift_path
        alt_scores = scores(signed @ weights)
        for mode in (("COMPOSITE_CAL", "VILLE_CCS") if stopped_accounts else ("COMPOSITE_CAL",)):
            contrasts = []
            for factor, value in alt_scores.items():
                boundary = (-np.log(ALPHA) if mode == "VILLE_CCS" else
                            max(rank_boundary(group[factor].max(axis=1), ALPHA)[0] for group in cal.values()))
                risks = {case: (hold[case][factor].max(axis=1) > boundary).mean() for case in cases}
                first = first_hits(value, boundary).reshape(-1, 2)
                first = np.where(first > 0, first + law.CONTEXT, -1)
                event = event_outcomes(first, trajectory_days=law.T, onset=law.ONSET, horizon=law.H)
                loss = np.where(event['hit'], event['lag'] + 1, law.H)
                summary = dict(profile=profile, factor=factor, alpha=ALPHA, log_cutoff=boundary,
                               clean_risk=risks[CLEAN], rotation_risk=risks[ROTATE], cal_per_case=N_NULL,
                               hold_per_case=N_NULL, alt_bases=N_ALT, horizon_days=law.H, gaussian_j_proxy_peak=.05,
                               recall=event['hit'].mean(),
                               recall_first_16_days=np.mean(event['hit'] & (event['lag'] < TRANSIENT_DAYS)),
                               capped_days=loss.mean(), prealarm=event['prealarm'].mean())
                if stopped_accounts:
                    summary.update(calibration=mode, seed_namespace=namespace)
                if matched_energy:
                    if profile == 'ABRUPT':
                        abrupt_loss = loss.mean(axis=1)
                    summary.update(seed_namespace=namespace, gaussian_j_proxy_peak=.05 * np.square(envelope).max(),
                                   gaussian_j_proxy_integrated=.05 * np.square(envelope[:law.H]).sum(),
                                   monitored_days=law.T - law.CONTEXT,
                                   capped_days_delta_from_abrupt=(loss.mean(axis=1) - abrupt_loss).mean())
                contrasts.append((loss.mean(axis=1), summary))
            for index, (loss, summary) in enumerate(contrasts):
                paired = paired_contrast(loss, contrasts[0][0]) if index else {}
                rows.append(dict(summary, **paired))
    output.parent.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(rows), output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument('output', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--stopped-accounts', action='store_true')
    mode.add_argument('--matched-energy', action='store_true')
    args = parser.parse_args()
    run(args.output, stopped_accounts=args.stopped_accounts, matched_energy=args.matched_energy)

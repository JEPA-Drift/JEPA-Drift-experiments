import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.jepa_cond.robust_signed import epoch_log_wealth, signed_log_factors
from experiments.jepa_cond.audit_metrics import event_outcomes, first_hits
from experiments.pca_ia_continuous import strict_cutoff
from jepadrift.pipelines import save_fair_csv


def moment_log_factors(values, stake, second_moment, mean_bound=0., *, quadratic=False):
    """Return reflected Catoni or quadratic log factors for known conditional moment bounds."""
    values = np.asarray(values, dtype=float)
    if values.ndim != 2 or not values.size or not np.isfinite(values).all():
        raise ValueError("values must be a nonempty finite path-by-time array")
    second_moment = np.broadcast_to(np.asarray(second_moment, dtype=float), values.shape)
    if (not np.isfinite([stake, mean_bound]).all() or stake <= 0 or mean_bound < 0
            or not np.isfinite(second_moment).all() or np.any(second_moment <= 0)):
        raise ValueError("stake and second moment must be positive, mean bound nonnegative")
    half = np.log(2.)
    with np.errstate(divide="ignore"):
        log_abs = np.log(np.abs(values)) + np.log(stake)
        bound = np.logaddexp(np.log(stake) + np.log(mean_bound), 2 * np.log(stake) + np.log(second_moment) - half)
    if quadratic:
        log_even = np.logaddexp(0., 2 * log_abs - half)
        ratio = np.sign(values) * np.exp(log_abs - log_even)
        reflected = np.stack((ratio, -ratio), axis=-1)
        return log_even[..., None] + np.log1p(reflected) - np.logaddexp(0., bound[..., None])
    phi = np.sign(values) * np.logaddexp(np.logaddexp(0., log_abs), 2 * log_abs - half)
    return np.stack((phi, -phi), axis=-1) - np.logaddexp(0., bound[..., None])


def _wealth(values, variance, *, quadratic=False):
    if quadratic:
        return {name: epoch_log_wealth(moment_log_factors(values, .15, 1., quadratic=use_quadratic))
                for name, use_quadratic in (("CATONI_V1", False), ("QUADRATIC_V1", True))}
    if variance is not None:
        return {name: epoch_log_wealth(moment_log_factors(values, .15, bound)) for name, bound in {
            "CATONI_PREDICTABLE_V": variance,
            "CATONI_ENVELOPE_V4": 4.,
            "CATONI_UNDERSTATED_V": .25 * variance,
        }.items()}
    projected = values[..., None]
    return {name: epoch_log_wealth(factors) for name, factors in {
        "SIGN": signed_log_factors(projected, stake=.15),
        "SOFT": signed_log_factors(projected, soft=.30),
        "CATONI_V1": moment_log_factors(values, .15, 1.),
    }.items()}


def asymmetric_contamination(rng, shape, *, student=False):
    """Draw mean-zero, unit-variance observations with rare asymmetric shocks."""
    probability, amplitude = .02, 8.
    shock = (rng.random(shape) < probability) - probability
    base = rng.standard_t(3, size=shape) / np.sqrt(3) if student else rng.normal(size=shape)
    return (base + amplitude * shock) / np.sqrt(1 + amplitude**2 * probability * (1 - probability))


def run(output, *, heteroskedastic=False, contamination=False, quadratic=False):
    """Compare finite-epoch risk under unit-variance normal and skew mean-zero nulls."""
    days, onset, horizon, shift = 250, 100, 125, .20
    alpha, null_size, alt_size = .05, 1024, 256
    cases = ((2, "HETEROSKEDASTIC_CENTERED_EXPONENTIAL"),) if heteroskedastic else (
        (0, "NORMAL"), (1, "CENTERED_EXPONENTIAL"))
    if contamination:
        cases = ((4, "NORMAL"), (5, "ASYMMETRIC_CONTAMINATION"))
    if quadratic:
        cases = ((8, "NORMAL"), (9, "STUDENT_T3_ASYMMETRIC_CONTAMINATION"))
    variance = np.repeat([1., 4., .25], [75, 75, 100]) if heteroskedastic else None

    def draw(law_index, law, role, count):
        rng = np.random.default_rng(np.random.SeedSequence([20261220, 501, law_index, role]))
        shape = (count, days)
        if law == "ASYMMETRIC_CONTAMINATION":
            return asymmetric_contamination(rng, shape)
        if law == "STUDENT_T3_ASYMMETRIC_CONTAMINATION":
            return asymmetric_contamination(rng, shape, student=True)
        values = rng.normal(size=shape) if law == "NORMAL" else rng.exponential(size=shape) - 1.
        return values if variance is None else values * np.sqrt(variance)

    cutoffs = {law: {arm: strict_cutoff(scores.max(axis=1), alpha)[0]
                     for arm, scores in _wealth(draw(i, law, 0, null_size), variance, quadratic=quadratic).items()}
               for i, law in cases}
    rows = []
    for law_index, law in cases:
        hold = _wealth(draw(law_index, law, 1, null_size), variance, quadratic=quadratic)
        bases = draw(law_index, law, 2, alt_size)
        alternatives = np.stack((bases, bases), axis=1)
        alternatives[:, 0, onset:] += shift
        alternatives[:, 1, onset:] -= shift
        alt = _wealth(alternatives.reshape(-1, days), variance, quadratic=quadratic)
        for arm, empirical in cutoffs[law].items():
            rules = [("FIXED_1_OVER_ALPHA", -np.log(alpha))]
            if contamination or quadratic:
                rules.extend((("CLEAN_CAL", cutoffs["NORMAL"][arm]),
                              ("COMPOSITE_CAL", max(cutoff[arm] for cutoff in cutoffs.values()))))
            else:
                rules.append(("EMPIRICAL_CAL", empirical))
            for rule, cutoff in rules:
                if rule == "FIXED_1_OVER_ALPHA":
                    hold_crossed, alt_crossed = hold[arm] >= cutoff, alt[arm] >= cutoff
                else:
                    hold_crossed, alt_crossed = hold[arm] > cutoff, alt[arm] > cutoff
                first = np.where(alt_crossed.any(axis=1), alt_crossed.argmax(axis=1), days).reshape(-1, 2)
                hit = (onset <= first) & (first < onset + horizon)
                capped = np.where(hit, first - onset + 1, horizon)
                rows.append(dict(law=law, arm=arm, cutoff_rule=rule, log_cutoff=cutoff,
                                 horizon_risk=hold_crossed.any(axis=1).mean(), hold_paths=null_size,
                                 alt_bases=alt_size, epoch_days=days, onset_day=onset + 1, horizon_days=horizon,
                                 shift=shift, alt_prealarm_rate=(first < onset).mean(),
                                 capped_mean_days=capped.mean(), recall=hit.mean(),
                                 recall_plus=hit[:, 0].mean(), recall_minus=hit[:, 1].mean()))
    output.parent.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(rows), output)


def run_tolerance(output):
    """Measure the cost of a known nonzero conditional mean tolerance on skew draws."""
    days, onset, horizon, shift = 250, 101, 125, .28
    alpha, tolerance, null_size, alt_size = .05, .12, 2048, 256
    offsets = {"CENTERED": 0., "PLUS_BOUND": tolerance, "MINUS_BOUND": -tolerance}
    second_moment = 1. + tolerance**2

    def draw(role, case, count):
        rng = np.random.default_rng(np.random.SeedSequence([20261220, 501, 3, role, case]))
        return rng.exponential(size=(count, days)) - 1.

    cal = {name: draw(0, i, null_size) + offset for i, (name, offset) in enumerate(offsets.items())}
    hold = {name: draw(1, i, null_size) + offset for i, (name, offset) in enumerate(offsets.items())}
    alternatives = np.repeat(draw(2, 0, alt_size), 2, axis=0)
    alternatives[::2, onset - 1:] += shift
    alternatives[1::2, onset - 1:] -= shift
    rows = []
    for arm, bound in (("CATONI_ZERO_BOUND", 0.), ("CATONI_KNOWN_TOLERANCE", tolerance)):
        def score(values):
            return epoch_log_wealth(moment_log_factors(values, .15, second_moment, bound))

        cal_cutoff = max(strict_cutoff(score(values).max(axis=1), alpha)[0] for values in cal.values())
        maxima = {name: score(values).max(axis=1) for name, values in hold.items()}
        alt_scores = score(alternatives)
        for rule, cutoff in (("FIXED_1_OVER_ALPHA", -np.log(alpha)), ("COMPOSITE_CAL", cal_cutoff)):
            risk = {name: float((values > cutoff).mean()) for name, values in maxima.items()}
            first = first_hits(alt_scores, cutoff).reshape(-1, 2)
            event = event_outcomes(first, trajectory_days=days, onset=onset, horizon=horizon)
            loss = np.where(event["hit"], event["lag"] + 1, horizon)
            rows.append(dict(arm=arm, cutoff_rule=rule, log_cutoff=cutoff, alpha=alpha,
                             nuisance_mean_bound=tolerance, assumed_mean_bound=bound, second_moment=second_moment,
                             risk_centered=risk["CENTERED"], risk_plus=risk["PLUS_BOUND"],
                             risk_minus=risk["MINUS_BOUND"], worst_risk=max(risk.values()), cal_per_cell=null_size,
                             hold_per_cell=null_size, alt_bases=alt_size, epoch_days=days, onset_day=onset,
                             horizon_days=horizon, shift=shift, alt_prealarm_rate=event["prealarm"].mean(),
                             capped_mean_days=loss.mean(), recall=event["hit"].mean(),
                             recall_plus=event["hit"][:, 0].mean(), recall_minus=event["hit"][:, 1].mean()))
    output.parent.mkdir(parents=True, exist_ok=True)
    save_fair_csv(pd.DataFrame(rows), output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=run.__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--heteroskedastic", action="store_true")
    mode.add_argument("--bounded-tolerance", action="store_true")
    mode.add_argument("--contamination", action="store_true")
    mode.add_argument("--quadratic", action="store_true")
    args = parser.parse_args()
    if args.bounded_tolerance:
        run_tolerance(args.output)
    else:
        run(args.output, heteroskedastic=args.heteroskedastic, contamination=args.contamination, quadratic=args.quadratic)

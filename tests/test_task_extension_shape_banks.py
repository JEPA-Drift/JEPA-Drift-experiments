"""Tests for the three-arm half-raw half-shape banks on the frozen C7 harness."""
import numpy as np
import pytest

import experiments.task_extension_shape_banks as banks
import experiments.task_robust_directions as frozen
from experiments.jepa_cond.robust_signed import epoch_log_wealth, predictable_projections, signed_log_factors
from experiments.task_extension_shape_kernel import NAMES, fit_radius, shape_forecasts


def _wealth(projection, burn):
    """Return the frozen soft signed epoch log wealth of ``projection`` after ``burn`` days."""
    return epoch_log_wealth(signed_log_factors(projection[:, burn:], soft=.30))


def _null(rng, n, days, base):
    """Return n zero score paths with one random spike day of base plus 0, 1, 2 at .80, .17, .03."""
    scores = np.zeros((n, days))
    scores[np.arange(n), rng.integers(days, size=n)] = base + rng.choice(3, size=n, p=(.80, .17, .03))
    return {"ARM": scores}


def test_bank_mixes_one_shared_raw_channel_with_each_expert(monkeypatch):
    """Each arm equals logaddexp(full, expert) - log 2, with one raw channel computed once for all arms."""
    rng = np.random.default_rng(0)
    left, right = rng.normal(size=(2, 3, 7))
    assert np.array_equal(banks.mix(left, right), np.logaddexp(left, right) - np.log(2.))
    paths, burn, radius, calls = rng.standard_t(3, size=(5, 60, 6)), 8, 4., []

    def counted(values):
        """Record each raw projection call and defer to the frozen projection."""
        calls.append(values)
        return predictable_projections(values)

    monkeypatch.setattr(banks, "predictable_projections", counted)
    bank = banks.shape_banks(paths, radius=radius, burn=burn)
    full = _wealth(predictable_projections(paths)[0], burn)
    names, forecasts = shape_forecasts(paths, radius=radius)
    assert len(calls) == 1 and names == NAMES
    for index, name in enumerate(names):
        expert = _wealth(forecasts[..., index:index + 1], burn)
        assert np.allclose(bank[banks.ARMS[name]], np.logaddexp(full, expert) - np.log(2.), rtol=0, atol=1e-12)


def test_bank_has_exactly_three_arms_and_rejects_unknown_names():
    """The bank keys are exactly the three FULL_HALF_<arm>_PAST_HALF names; an unknown estimator raises."""
    paths = np.random.default_rng(1).standard_normal((2, 40, 4))
    bank = banks.shape_banks(paths, radius=3., burn=4)
    assert set(bank) == {"FULL_HALF_CLASSICAL_PAST_HALF", "FULL_HALF_WINSOR_RADIAL_PAST_HALF",
                         "FULL_HALF_ANGULAR_PAST_HALF"} and len(bank) == 3
    with pytest.raises(ValueError):
        banks.shape_banks(paths, radius=3., burn=4, arms=("CLASSICAL", "HUBER"))


def test_radius_comes_from_the_fit_draw_only():
    """The radius is fit_radius of the FIT draw; CAL, HOLD, ALT, and magnitude inputs leave it unchanged."""
    sizes = {**banks.SIZES, "FIT": 6, "DAYS": 40, "ONSET": 20}
    with banks.frozen_calendar(40, 20):
        radius = banks.fitted_radius(4, sizes, 614, student=True)
        moved = banks.fitted_radius(4, {**sizes, "CAL": 7, "HOLD": 9, "ALT": 3, "MAGNITUDE": 2.}, 614, student=True)
        refit = banks.fitted_radius(4, {**sizes, "FIT": 7}, 614, student=True)
        fit = np.stack(list(frozen._draw(4, banks.FIT_ROLE, 0, 6, 614, student=True)))
        cal = np.stack(list(frozen._draw(4, banks.CAL_ROLE, 0, 6, 614, student=True)))
    assert fit.shape == (6, 40, 4) and frozen.DAYS == 375
    assert radius == moved == fit_radius(fit)
    assert radius != fit_radius(cal) and radius != refit


def test_cal_maxima_threshold_holds_while_pooled_flat_quantile_is_liberal():
    """The composite CAL rank boundary keeps every HOLD risk <= alpha at n=2000; a pooled flat quantile does not."""
    rng, alpha, n = np.random.default_rng(4), .05, 2000
    cal = [_null(rng, n, 20, base) for base in (0., 1.)]
    hold = [_null(rng, n, 20, base) for base in (0., 1.)]
    cutoff = banks.composite_cutoff(cal, "ARM", alpha)
    pooled = float(np.quantile(np.concatenate([group["ARM"].ravel() for group in cal]), 1 - alpha))
    risks, flat = banks.stratum_risks(hold, "ARM", cutoff), banks.stratum_risks(hold, "ARM", pooled)
    assert cutoff == 2. and max(risks) <= alpha
    assert pooled < cutoff and max(flat) > alpha and all(f >= r for f, r in zip(flat, risks))

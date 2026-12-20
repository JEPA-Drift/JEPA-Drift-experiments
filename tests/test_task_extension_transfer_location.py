import math

import numpy as np
import pytest

from experiments import task_extension_transfer_location as c12
from experiments.jepa_cond.audit_metrics import first_hits, rank_boundary
from experiments.jepa_cond.robust_signed import epoch_log_wealth, predictable_projections, signed_log_factors
from experiments.jepa_cond.temporal import CONTEXT
from experiments.pca_ia_financial_risk import SOURCES, financial_scorer, portable_draw
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.robust_finance import _outcomes
from experiments.task_robust_bank_maxima import NAMESPACE, FrozenBank, select_components, synthetic_fit
from experiments.task_robust_transfer_c9 import (
    CONTROL_ARM, SOFT, control_scores, transfer_forecast, transfer_scores, whiten,
)
from experiments.task_extension_transfer_location import (
    ADAPTIVE_ARM, ANY_CHANGE, HALF_ARM, HUBER_ARM, LOCATION, LOCATION_ARMS, RANK_ARM, RAW_ARM, STATISTIC,
    calibrate, endpoint_scorer, fit_values, location_scores, location_statistic, metric_row, rank_score,
)


def test_every_arm_is_the_location_statistic_and_any_change_keeps_its_own_label():
    """All five arms reproduce the one LOCATION statistic; renaming an arm never moves it to ANY_CHANGE."""
    fit = synthetic_fit(64)
    center, basis, variance = fit_geometry(fit)
    scorer, reference = financial_scorer(basis, variance), fit_values(fit, center, basis, variance)
    draw = portable_draw(SOURCES[0], fit - center, basis, variance, namespace=NAMESPACE)
    bank = FrozenBank.fit_components(select_components(scorer(draw('NORM', 8))))
    paths = draw('HOLD', 3)
    scored = endpoint_scorer(bank, scorer, basis, variance, reference)(paths)
    assert set(scored) == set(STATISTIC) == {LOCATION, ANY_CHANGE} and set(scored[ANY_CHANGE]) == {CONTROL_ARM}
    assert set(scored[LOCATION]) == set(LOCATION_ARMS) and CONTROL_ARM not in LOCATION_ARMS
    np.testing.assert_array_equal(scored[ANY_CHANGE][CONTROL_ARM], control_scores(bank, scorer(paths)))
    z = whiten(paths, basis, variance)
    full = transfer_forecast(z)[..., None]
    single = {RAW_ARM: z, ADAPTIVE_ARM: predictable_projections(z)[1], HUBER_ARM: full,
              RANK_ARM: rank_score(full, reference)}
    for arm, projection in single.items():
        np.testing.assert_array_equal(scored[LOCATION][arm], location_statistic(projection))
    np.testing.assert_array_equal(scored[LOCATION][HUBER_ARM], transfer_scores(z))
    pooled = np.concatenate((signed_log_factors(z[:, CONTEXT:], soft=SOFT),
                             np.tile(signed_log_factors(full[:, CONTEXT:], soft=SOFT), (1, 1, z.shape[-1]))), axis=-1)
    np.testing.assert_allclose(scored[LOCATION][HALF_ARM][:, CONTEXT:], epoch_log_wealth(pooled), rtol=1e-10, atol=1e-12)
    event = _outcomes(np.zeros((6, 375)), 1., 2)
    for endpoint in (LOCATION, ANY_CHANGE):
        for name in (CONTROL_ARM, RAW_ARM, 'RENAMED_ARM'):
            row = metric_row({}, endpoint, name, event, role='HOLD', kind='CLEAN')
            assert (row['endpoint'], row['statistic'], row['arm']) == (endpoint, STATISTIC[endpoint], name)


def test_cal_maxima_cutoff_bounds_hold_risk_and_a_pooled_flat_quantile_is_more_liberal():
    """A CAL rank cutoff on maxima holds fresh null HOLD risk at alpha; the pooled per-day quantile does not."""
    rng, n, days = np.random.default_rng(2000), 2000, CONTEXT + 40
    cal, hold = (location_statistic(rng.standard_normal((n, days, 3))) for _ in range(2))
    for alpha in (.05, .125):
        cut = calibrate([cal], alpha)
        assert cut['CLEAN_CAL'] == cut['COMPOSITE_CAL'] == rank_boundary(cal.max(axis=1), alpha)[0]
        assert calibrate([cal, cal + 1.], alpha)['COMPOSITE_CAL'] == cut['CLEAN_CAL'] + 1.
        risk = (first_hits(hold, cut['CLEAN_CAL']) > 0).mean()
        assert risk <= alpha + 3 * math.sqrt(alpha * (1 - alpha) / n)
        flat = float(np.quantile(cal[:, CONTEXT:], 1 - alpha))
        assert flat < cut['CLEAN_CAL'] and (first_hits(hold, flat) > 0).mean() > risk


def test_huber_and_rank_transforms_are_monotone_fix_zero_and_keep_the_sign():
    """Both transforms are non-decreasing in the projection on a fixed grid, send zero to zero and keep the sign."""
    side = np.linspace(.01, 6., 120)
    grid = np.concatenate((-side[::-1], [0.], side))
    factors = signed_log_factors(grid[None, :, None], soft=SOFT)[0]
    huber, rank = factors[:, 0], rank_score(grid, np.random.default_rng(3).standard_t(4, size=500))
    assert np.all(np.diff(huber) > 0) and np.all(np.diff(rank) >= 0)
    np.testing.assert_array_equal(factors[:, 1], huber[::-1])
    for out in (huber, rank):
        assert out[len(side)] == 0.
        np.testing.assert_array_equal(np.sign(out), np.sign(grid))


def test_raw_bank_is_the_frozen_fixed_bank_and_the_adaptive_arm_never_reads_it(monkeypatch):
    """RAW_BANK_LOCATION is the frozen soft wealth of the fixed axes; STANDALONE_ADAPTIVE never calls the raw bank."""
    rng = np.random.default_rng(4)
    z, reference = rng.standard_t(3, size=(5, CONTEXT + 60, 4)), rng.standard_normal(300)
    every = location_scores(z, reference)
    raw = location_scores(z, reference, arms=(RAW_ARM,))[RAW_ARM]
    np.testing.assert_array_equal(raw, every[RAW_ARM])
    np.testing.assert_array_equal(raw[:, CONTEXT:], epoch_log_wealth(signed_log_factors(z[:, CONTEXT:], soft=SOFT)))
    assert np.isneginf(raw[:, :CONTEXT]).all()

    def forbidden(_):
        raise AssertionError('the raw bank was read')

    monkeypatch.setattr(c12, 'raw_bank_location', forbidden)
    alone = location_scores(z, reference, arms=(ADAPTIVE_ARM,))[ADAPTIVE_ARM]
    np.testing.assert_array_equal(alone, every[ADAPTIVE_ARM])
    expected = epoch_log_wealth(signed_log_factors(predictable_projections(z)[1][:, CONTEXT:], soft=SOFT))
    np.testing.assert_array_equal(alone[:, CONTEXT:], expected)
    with pytest.raises(AssertionError, match='raw bank was read'):
        location_scores(z, reference, arms=(RAW_ARM,))

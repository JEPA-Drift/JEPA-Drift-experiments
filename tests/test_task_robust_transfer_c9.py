import numpy as np

from experiments.jepa_cond.robust_signed import epoch_log_wealth, signed_log_factors
from experiments.pca_ia_financial_risk import SOURCES, financial_scorer, portable_draw
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.pca_ia_robust_next import JointNormalizer
from experiments.robust_finance import _outcomes
from experiments.task_robust_bank_maxima import (
    CONTEXT, FLAT_BANK, NAMESPACE, FrozenBank, bank_scorer, select_components, synthetic_fit,
)
from experiments.task_robust_directions import BURN, preconditioned_directions
from experiments.task_robust_transfer_c9 import (
    CONTROL_ARM, FULL_COLUMN, SOFT, TRANSFER_ARM, control_scores, paired_report, paired_scorer,
    transfer_forecast, transfer_scores, whiten,
)


def _paths(seed, n=3, days=80, width=4):
    return np.random.default_rng(seed).standard_t(3, size=(n, days, width))


def test_transfer_forecast_at_day_d_ignores_day_d_plus_one():
    z = _paths(0)
    base, wealth = transfer_forecast(z), transfer_scores(z)
    for day in (0, CONTEXT, 50, z.shape[1] - 2):
        moved = z.copy()
        moved[:, day + 1] += 10.
        np.testing.assert_array_equal(transfer_forecast(moved)[:, :day + 1], base[:, :day + 1])
        np.testing.assert_array_equal(transfer_scores(moved)[:, :day + 1], wealth[:, :day + 1])
    assert np.isneginf(wealth[:, :CONTEXT]).all() and np.isfinite(wealth[:, CONTEXT:]).all()


def test_transfer_reads_only_the_full_column():
    z = _paths(1)
    real = preconditioned_directions(z)
    others = [column for column in range(real.shape[-1]) if column != FULL_COLUMN]

    def replaced(value):
        def directions(_):
            out = real.copy()
            out[..., others] = value
            return out

        return directions

    np.testing.assert_array_equal(transfer_scores(z, directions=replaced(0.)),
                                  transfer_scores(z, directions=replaced(1e6)))
    expected = epoch_log_wealth(signed_log_factors(real[:, CONTEXT:, FULL_COLUMN:FULL_COLUMN + 1], soft=SOFT))
    np.testing.assert_array_equal(transfer_scores(z)[:, CONTEXT:], expected)
    assert (FULL_COLUMN, SOFT, BURN) == (1, .30, CONTEXT)


def test_control_is_bit_identical_to_the_original_flat_bank_on_a_fixed_seed():
    fit = synthetic_fit(64)
    center, basis, variance = fit_geometry(fit)
    scorer = financial_scorer(basis, variance)
    draw = portable_draw(SOURCES[1], fit - center, basis, variance, namespace=NAMESPACE)
    norm, paths = draw('NORM', 8), draw('HOLD', 3)
    bank = FrozenBank.fit_components(select_components(scorer(norm)))
    control = control_scores(bank, scorer(paths))
    np.testing.assert_array_equal(control, bank_scorer(bank, scorer)(paths)[FLAT_BANK])

    def components(x):
        return select_components(scorer(x))

    original = JointNormalizer.fit(components, norm).score(components, paths)['JOINT']
    np.testing.assert_array_equal(control[:, CONTEXT:], original[:, CONTEXT:])
    both = paired_scorer(bank, scorer, basis, variance)(paths)
    assert CONTROL_ARM == FLAT_BANK and set(both) == {TRANSFER_ARM, CONTROL_ARM}
    np.testing.assert_array_equal(both[CONTROL_ARM], control)
    np.testing.assert_array_equal(both[TRANSFER_ARM], transfer_scores(whiten(paths, basis, variance)))


def _event(day):
    """Six signed paths in three bases, all first alarming on one-based ``day``."""
    scores = np.zeros((6, 375))
    scores[:, day - 1] = 5.
    return _outcomes(scores, 1., 2)


def test_paired_report_keeps_one_row_per_source_and_case():
    events = {}
    for source in SOURCES:
        for role, case in (('HOLD', 'HOLD/CLEAN/NA/NA'), ('ALT', 'ALT/MEAN/HEAD/0.05')):
            events[source, role, case, 'CLEAN_CAL', .05] = {TRANSFER_ARM: _event(130), CONTROL_ARM: _event(200)}
    events['ONLY_TRANSFER', 'ALT', 'ALT/MEAN/TAIL/0.05', 'CLEAN_CAL', .05] = {TRANSFER_ARM: _event(130)}
    rows = paired_report(events)
    keys = [(row['source'], row['case']) for row in rows]
    assert len(keys) == len(set(keys)) == 2 * len(SOURCES)
    assert all(row['paired_bases'] == 3 and row['any_alarm_difference'] == 0. for row in rows)
    for row in rows:
        assert 'p_value' not in row
        expected = (130 - 126) - (200 - 126) if row['role'] == 'ALT' else None
        assert row['capped_loss_difference'] == expected

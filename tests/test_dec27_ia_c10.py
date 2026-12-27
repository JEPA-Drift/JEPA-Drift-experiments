"""C10: one-direction limit, allocated simultaneous bounds, complete bank capital and causal prefixes."""
import math
from dataclasses import FrozenInstanceError
from itertools import product

import numpy as np
import pytest
from scipy.stats import norm

from experiments import dec27_ia_c10 as run

SEED, DELTA = 7, 0.01
COVARIANCE = ((1.0, 0.8), (0.8, 1.0))


def make_bank(**changes):
    """Two-direction K2 bank with a correlated covariance and starts 1, 3 and 6."""
    return run.DirectionBank(**{**dict(
        coefficients=((1.0, 1.0), (1.0, -1.0)), covariance=COVARIANCE, n_fit=100, alpha=0.05, delta=DELTA,
        allocation=(DELTA / 2, DELTA / 2), direction_weights=(0.75, 0.25), direction_source=run.PREDECLARED,
        start_days=(1, 3, 6), start_weights=(0.5, 0.25, 0.25)), **changes})


def test_one_direction_is_the_ia_center_special_case():
    """Both corrections, every signed capital and the first days equal IA-CENTER with the same starts."""
    center, i09 = run.center, run.i09
    bank = run.DirectionBank(
        coefficients=[i09.COEFFICIENT], covariance=i09.SIGMA ** 2 * np.eye(i09.K), n_fit=center.N_FIT,
        alpha=center.ALPHA, delta=center.DELTA, allocation=[center.DELTA], direction_weights=[1.0],
        direction_source=run.PREDECLARED)
    rng = np.random.default_rng(SEED)
    rows, means = rng.standard_normal((4, center.LENGTH, i09.K)), rng.standard_normal((4, i09.K)) / 32.0
    rows[:, center.ONSET - 1:, 0] += 0.5
    paths, days = center.arm_paths(rows, means), center.first_days(rows, means)
    assert bank.threshold == center.THRESHOLD
    for rule, arm in ((run.PROJECTED, center.PROJECTED), (run.ELLIPSOID, center.BALL)):
        np.testing.assert_allclose(run.corrections(bank, rule), [center.corrections()[arm]], rtol=1e-12)
        capital = run.bank_capital(bank, rows, means, rule)
        for reading in center.READINGS:
            np.testing.assert_allclose(capital[reading][0], paths[arm, reading], rtol=0.0, atol=1e-10)
        np.testing.assert_allclose(capital[run.BANK], paths[arm, run.TWO_SIDED], rtol=0.0, atol=1e-10)
        np.testing.assert_array_equal(run.first_days(bank, capital), days[arm, run.TWO_SIDED])


def test_allocation_covers_all_projections_and_follows_the_covariance():
    """Gaussian tails return each budget at its own a' Sigma a scale, and the comparator is the K2 ellipsoid."""
    shares = (DELTA / 2, DELTA / 4, DELTA / 4)
    bank = make_bank(coefficients=((1.0, 1.0), (1.0, -1.0), (0.5, 0.0)), allocation=shares,
                     direction_weights=(0.5, 0.25, 0.25))
    scales = np.sqrt([3.6, 0.4, 0.25]) / 10.0
    np.testing.assert_allclose(2.0 * norm.sf(bank.halfwidths / scales), shares, rtol=1e-9)
    np.testing.assert_allclose(
        run.corrections(bank, run.ELLIPSOID), math.sqrt(-2.0 * math.log(DELTA)) * scales, rtol=1e-9)
    assert bank.threshold == pytest.approx(25.0)
    assert (make_bank(allocation=(DELTA / 4, DELTA / 4)).halfwidths > make_bank().halfwidths).all()
    for excess in ((DELTA, DELTA), (DELTA / 2, DELTA / 2 * (1.0 + 1e-12))):
        with pytest.raises(ValueError, match="allocation"):
            make_bank(allocation=excess)


@pytest.mark.parametrize("share", (1e-12, 1e-17, 1e-100))
def test_small_unequal_allocations_keep_their_survival_tails(share):
    """Budgets lost or distorted in 1 - share return their own tails, and so does the ellipsoid for a small delta."""
    bank, scales = make_bank(allocation=(DELTA / 2, share)), np.sqrt([3.6, 0.4]) / 10.0
    np.testing.assert_allclose(2.0 * norm.sf(bank.halfwidths / scales), (DELTA / 2, share), rtol=1e-9)
    small = make_bank(delta=share, allocation=(share / 2, share / 4))
    np.testing.assert_allclose(2.0 * norm.sf(small.halfwidths / scales), (share / 2, share / 4), rtol=1e-9)
    np.testing.assert_allclose(
        run.corrections(small, run.ELLIPSOID), math.sqrt(-2.0 * math.log(share)) * scales, rtol=1e-9)


@pytest.mark.parametrize("name, values", [
    ("coefficients", (((1.0, 1.0), (0.0, 0.0)), ((1.0, math.nan), (1.0, 0.0)), (1.0, 1.0), ((True, True),) * 2)),
    ("covariance", (np.eye(3), ((1.0, 0.8), (0.2, 1.0)), ((1.0, 2.0), (2.0, 1.0)), ((math.inf, 0.0), (0.0, 1.0)))),
    ("n_fit", (0, True, 9.5)),
    ("delta", (0.05, 0.0, math.nan)),
    ("allocation", ((0.005,), (0.005, 0.0), (0.005, -0.001), (0.005, math.nan), (0.005, 5e-324))),
    ("direction_weights", ((1.0,), (0.5, 0.4), (0.75, 0.5), (1.5, -0.5))),
    ("direction_source", ("CENTER_FIT", None)),
    ("start_days", ((0, 3, 6), (1, 1, 6), (1.0, 3.0, 6.0))),
    ("start_weights", ((0.5, 0.5), (0.5, 0.25, 0.2)))])
def test_invalid_banks_are_refused(name, values):
    """A malformed, nonfinite or inconsistent field raises instead of being repaired."""
    for value in values:
        with pytest.raises(ValueError):
            make_bank(**{name: value})


def test_bank_is_locked_and_monitoring_inputs_are_checked():
    """Later edits of caller arrays change nothing, fields are read-only, and misaligned rows are refused."""
    coefficients = np.array([[1.0, 1.0], [1.0, -1.0]])
    bank = make_bank(coefficients=coefficients, direction_source=run.DISJOINT_FIT)
    coefficients[:] = 9.0
    np.testing.assert_array_equal(bank.coefficients, make_bank().coefficients)
    with pytest.raises(FrozenInstanceError):
        bank.delta = 0.02
    with pytest.raises(ValueError):
        bank.allocation[0] = 0.02
    rows, means = np.zeros((3, 4, 2)), np.zeros((3, 2))
    for bad in ((rows, means[0]), (rows, means[:2]), (rows[0], means), (rows[:, :, :1], means[:, :1]),
                (rows + math.nan, means), (rows, means + math.inf), (rows + 1e308, means - 1e308)):
        with pytest.raises(ValueError):
            run.bank_capital(bank, *bad)
    with pytest.raises(ValueError):
        run.corrections(bank, "BALL")


def test_tiny_bank_equals_the_direct_sum_of_complete_capitals():
    """Plain products over starts, signs and directions give the bank; start 6 keeps its unit capital by day 4."""
    bank, rng = make_bank(), np.random.default_rng(SEED)
    rows, means = rng.standard_normal((2, 4, 2)), np.array([[0.1, -0.2], [0.0, 0.3]])
    capital = run.bank_capital(bank, rows, means)

    def direct(base, day, a, width):
        factors = [(1.0 + math.tanh(a @ (x - means[base]))) / (1.0 + width) for x in rows[base, :day]]
        return 0.5 * math.prod(factors) + 0.25 * math.prod(factors[2:]) + 0.25

    for base, day in product(range(2), range(1, 5)):
        signed = [[direct(base, day, sign * a, width) for sign in (1.0, -1.0)]
                  for a, width in zip(bank.coefficients, bank.halfwidths)]
        for (s, reading), j in product(enumerate((run.PLUS, run.MINUS)), range(2)):
            assert math.exp(capital[reading][j, base, day - 1]) == pytest.approx(signed[j][s], rel=1e-10)
        expected = 0.75 * sum(signed[0]) / 2.0 + 0.25 * sum(signed[1]) / 2.0
        assert math.exp(capital[run.BANK][base, day - 1]) == pytest.approx(expected, rel=1e-10)


def test_starts_past_the_horizon_never_open_and_unsigned_overflow_is_refused():
    """One-start banks keep unit capital on a shorter path; a day beyond int64 is refused before any cast."""
    rows, means, last = np.ones((1, 4, 2)), np.zeros((1, 2)), np.iinfo(np.int64).max
    for dtype, start in product((np.int64, np.uint64), (5, 1000, last)):
        bank = make_bank(start_days=np.array([start], dtype=dtype), start_weights=(1.0,))
        for path in run.bank_capital(bank, rows, means).values():
            np.testing.assert_allclose(path, 0.0, atol=1e-12)
    opened = run.bank_capital(make_bank(start_days=(4,), start_weights=(1.0,)), rows, means)[run.PLUS]
    np.testing.assert_array_equal(opened[..., :3], 0.0)
    assert (np.abs(opened[..., 3]) > 0.1).all()
    for start in (last + 1, 2 ** 64 - 1):
        with pytest.raises(ValueError, match="start_days"):
            make_bank(start_days=np.array([start], dtype=np.uint64), start_weights=(1.0,))


def test_symmetric_null_has_mean_at_most_one_on_the_coverage_boundary():
    """All signs of four rows form an exact null; an error beyond the half-widths breaks the signed bound."""
    bank, mu = make_bank(), np.array([0.3, -0.2])
    signs = 2.0 * ((np.arange(16)[:, None] >> np.arange(4)) & 1) - 1.0
    rows = mu + signs[:, :, None] * (0.1 * np.random.default_rng(SEED).standard_normal((4, 2)))
    error = np.linalg.solve(bank.coefficients, bank.halfwidths)
    for scale, covered in ((1.0, True), (3.0, False)):
        capital = run.bank_capital(bank, rows, np.tile(mu - scale * error, (16, 1)))
        means = {reading: np.exp(path).mean(axis=-2) for reading, path in capital.items()}
        assert all((mean <= 1.0 + 1e-12).all() for mean in means.values()) == covered
        assert covered or (means[run.PLUS][:, -1] > 1.0).all()


def test_later_rows_never_change_an_earlier_capital():
    """Truncated and altered futures keep every prefix, including horizons that end before a start opens."""
    bank, rng = make_bank(), np.random.default_rng(SEED)
    rows, means = rng.standard_normal((3, 10, 2)), np.full((3, 2), 0.1)
    full = run.bank_capital(bank, rows, means)
    for day in (2, 4, 8):
        altered = rows.copy()
        altered[:, day - 1:] = 3.0 - 2.0 * altered[:, day - 1:]
        changed, prefix = run.bank_capital(bank, altered, means), run.bank_capital(bank, rows[:, :day - 1], means)
        for reading, path in full.items():
            for other in (prefix[reading], changed[reading][..., :day - 1]):
                np.testing.assert_allclose(other, path[..., :day - 1], rtol=0.0, atol=1e-12)
            assert np.abs(changed[reading] - path)[..., day - 1:].max() > 1e-3

"""Tests of the finite-direction start mixture, its fixed-start comparator and the nested dictionaries."""
import math

import numpy as np
import pytest

from experiments import dec27_ia_c07 as kernel
from experiments.ia_day_design import STRONG_J, WEAK_J
from experiments.ia_day_prior_lr import FinitePrior, make_prior
from experiments.pca_info_direction_transfer import fit_map

HORIZON = 6
KNOWN = dict(input_tag=kernel.KNOWN_NULL)


def small_directions():
    """Three signed unit directions in two dimensions with unequal weights."""
    return FinitePrior([[0.6, -0.8], [-1.0, 0.0], [0.0, 1.0]], [0.5, 0.2, 0.3])


def small_starts():
    """Three separated starts with unequal weights."""
    return kernel.StartPrior([2, 4, 5], [0.2, 0.5, 0.3], HORIZON)


def normal_rows(paths=4, ticks=HORIZON, width=2, seed=7):
    """Known N(0, I) rows of a fixed test seed."""
    return np.random.default_rng(seed).standard_normal((paths, ticks, width))


def enumerated(rows, directions, starts):
    """Log of the weighted sum over every start and direction, computed term by term."""
    out = np.empty(rows.shape[:2])
    for path, column in np.ndindex(out.shape):
        terms = []
        for start, weight in zip(starts.ticks, starts.weights):
            for shift, mass in zip(directions.shifts, directions.weights):
                exponent = sum(float(shift @ y - 0.5 * shift @ shift) for y in rows[path, start - 1:column + 1])
                terms.append(weight * mass * math.exp(exponent))
        out[path, column] = math.log(math.fsum(terms))
    return out


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_start_mixture_matches_direct_enumeration(sign):
    """The recurrence equals the full double sum on both signs of the rows."""
    rows, directions, starts = sign * normal_rows(), small_directions(), small_starts()
    scores = kernel.start_mixture_score(rows, directions, starts, **KNOWN)
    np.testing.assert_allclose(scores.log_capital, enumerated(rows, directions, starts), rtol=0, atol=1e-12)


@pytest.mark.parametrize("start", [1, 3, HORIZON])
def test_fixed_start_matches_enumeration_and_a_point_start_prior(start):
    """The fixed start equals its enumeration and a start mixture with one start."""
    rows, directions = normal_rows(), small_directions()
    point = kernel.StartPrior([start], [1.0], HORIZON)
    fixed = kernel.fixed_start_score(rows, directions, start, HORIZON, **KNOWN)
    mixture = kernel.start_mixture_score(rows, directions, point, **KNOWN)
    np.testing.assert_allclose(fixed.log_capital, enumerated(rows, directions, point), rtol=0, atol=1e-12)
    np.testing.assert_allclose(fixed.log_capital, mixture.log_capital, rtol=0, atol=1e-12)
    np.testing.assert_array_equal(fixed.log_capital[:, :start - 1], 0.0)
    np.testing.assert_array_equal(fixed.unopened_weight, mixture.unopened_weight)


def test_known_direction_single_start_is_the_closed_form():
    """One direction and one start reduce both arms to theta'S - n |theta|^2 / 2."""
    rows, theta, start = normal_rows(), np.array([0.6, -0.8]), 3
    directions = FinitePrior(theta[None], [1.0])
    expected = np.zeros(rows.shape[:2])
    expected[:, start - 1:] = np.cumsum(rows[:, start - 1:] @ theta - 0.5 * theta @ theta, axis=1)
    fixed = kernel.fixed_start_score(rows, directions, start, HORIZON, **KNOWN)
    mixture = kernel.start_mixture_score(rows, directions, kernel.StartPrior([start], [1.0], HORIZON), **KNOWN)
    np.testing.assert_allclose(fixed.log_capital, expected, rtol=0, atol=1e-12)
    np.testing.assert_allclose(mixture.log_capital, expected, rtol=0, atol=1e-12)


@pytest.mark.parametrize("width", kernel.WIDTHS)
def test_one_step_null_factor_has_analytic_mean_one(width):
    """The affine log factor a + b'Y read off the kernel has Gaussian log mean a + |b|^2 / 2 = 0."""
    probes = np.vstack([np.zeros(width), np.eye(width)])[:, None]
    starts = kernel.StartPrior([1], [1.0], 1)
    for shift in kernel.nested_prior(width, WEAK_J, 16).shifts:
        directions = FinitePrior(shift[None], [1.0])
        for scores in (kernel.start_mixture_score(probes, directions, starts, **KNOWN),
                       kernel.fixed_start_score(probes, directions, 1, 1, **KNOWN)):
            values = scores.log_capital[:, 0]
            slope = values[1:] - values[0]
            np.testing.assert_allclose(slope, shift, rtol=0, atol=1e-12)
            assert abs(values[0] + 0.5 * slope @ slope) < 1e-12


@pytest.mark.parametrize("past", range(1, HORIZON))
def test_capital_is_conditionally_fair_at_every_tick(past):
    """Gaussian quadrature over the next row returns the current capital, whether or not a start opens."""
    nodes, mass = np.polynomial.hermite_e.hermegauss(40)
    grid = np.stack(np.meshgrid(nodes, nodes, indexing="ij"), axis=-1).reshape(-1, 1, 2)
    mass = np.outer(mass, mass).ravel() / (2.0 * math.pi)
    history = np.broadcast_to(normal_rows(paths=1, ticks=past), (len(grid), past, 2))
    rows = np.concatenate([history, grid], axis=1)
    path = kernel.start_mixture_score(rows, small_directions(), small_starts(), **KNOWN).log_capital
    np.testing.assert_allclose(mass @ np.exp(path[:, -1]), math.exp(path[0, -2]), rtol=1e-10)


def test_signed_rows_give_signed_evidence():
    """Rows at plus theta gain J per tick, rows at minus theta lose 3 J, and a joint sign flip changes nothing."""
    theta = np.array([0.6, -0.8])
    directions, days = FinitePrior(theta[None], [1.0]), np.arange(1, HORIZON + 1)
    rows = np.stack([np.tile(theta, (HORIZON, 1)), np.tile(-theta, (HORIZON, 1))])
    path = kernel.fixed_start_score(rows, directions, 1, HORIZON, **KNOWN).log_capital
    np.testing.assert_allclose(path, np.stack([days, -3.0 * days]) * directions.j, rtol=0, atol=1e-12)
    prior, noise = small_directions(), normal_rows()
    flipped = FinitePrior(-prior.shifts, prior.weights)
    np.testing.assert_allclose(
        kernel.start_mixture_score(-noise, flipped, small_starts(), **KNOWN).log_capital,
        kernel.start_mixture_score(noise, prior, small_starts(), **KNOWN).log_capital, rtol=0, atol=1e-12)


def test_unopened_capital_is_unit_monotone_and_never_renormalized():
    """Capital is one before the first start and never falls below the weight that is still unopened."""
    starts = small_starts()
    rows = np.full((1, HORIZON, 2), -50.0)
    directions = FinitePrior([[1.0, 0.0], [0.0, 1.0]], [0.5, 0.5])
    scores = kernel.start_mixture_score(rows, directions, starts, **KNOWN)
    np.testing.assert_allclose(scores.unopened_weight, [1.0, 0.8, 0.8, 0.3, 0.0, 0.0], rtol=0, atol=1e-15)
    assert (np.diff(scores.unopened_weight) <= 0.0).all()
    assert scores.log_capital[0, 0] == 0.0
    np.testing.assert_allclose(scores.log_capital[0, 1:4], np.log([0.8, 0.8, 0.3]), rtol=0, atol=1e-12)
    assert scores.log_capital[0, 4] < -40.0


def test_start_order_does_not_matter():
    """Weights stay attached to their starts when the caller lists starts in another order."""
    rows, directions = normal_rows(), small_directions()
    shuffled = kernel.StartPrior([5, 2, 4], [0.3, 0.2, 0.5], HORIZON)
    np.testing.assert_array_equal(
        kernel.start_mixture_score(rows, directions, shuffled, **KNOWN).log_capital,
        kernel.start_mixture_score(rows, directions, small_starts(), **KNOWN).log_capital)


@pytest.mark.parametrize("ticks", range(1, HORIZON))
def test_scores_are_prefix_causal(ticks):
    """Neither truncating nor changing later rows moves an earlier score, even before a start opens."""
    rows, directions, starts = normal_rows(), small_directions(), small_starts()
    changed = rows.copy()
    changed[:, ticks:] = 9.0
    for score in (lambda y: kernel.start_mixture_score(y, directions, starts, **KNOWN),
                  lambda y: kernel.fixed_start_score(y, directions, 3, HORIZON, **KNOWN)):
        full = score(rows)
        for other in (score(rows[:, :ticks]), score(changed)):
            np.testing.assert_allclose(
                other.log_capital[:, :ticks], full.log_capital[:, :ticks], rtol=0, atol=1e-12)
            np.testing.assert_array_equal(other.unopened_weight[:ticks], full.unopened_weight[:ticks])


@pytest.mark.parametrize("sign, per_tick, mass", [(1.0, 999.5, 0.5), (-1.0, 799.5, 0.3)])
def test_large_evidence_stays_finite_in_logs(sign, per_tick, mass):
    """Capital beyond the floating-point range keeps the log value of its dominant start and direction."""
    directions = small_directions()
    rows = np.tile(sign * 1000.0 * directions.shifts[0], (1, HORIZON, 1))
    path = kernel.start_mixture_score(rows, directions, small_starts(), **KNOWN).log_capital
    assert np.isfinite(path).all() and path[0, 0] == 0.0
    np.testing.assert_allclose(path[0, -1], 5 * per_tick + math.log(0.2 * mass), rtol=1e-12)


@pytest.mark.parametrize("j", [WEAK_J, STRONG_J])
@pytest.mark.parametrize("width", kernel.WIDTHS)
def test_dictionaries_are_nested_with_common_j_and_disjoint_held_out(width, j):
    """The 16 are the first of the 64, every entry has the same J, and held-out entries lie outside both."""
    small, large = kernel.nested_prior(width, j, 16), kernel.nested_prior(width, j, 64)
    np.testing.assert_array_equal(large.shifts, make_prior(width, j, 64).shifts)
    np.testing.assert_array_equal(small.shifts, large.shifts[:16])
    np.testing.assert_array_equal(small.weights, np.full(16, 1.0 / 16))
    np.testing.assert_array_equal(large.weights, np.full(64, 1.0 / 64))
    held_out = kernel.held_out_shifts(width, j)
    np.testing.assert_array_equal(held_out, make_prior(width, j, 256).shifts[64:])
    for shifts in (small.shifts, large.shifts, held_out):
        np.testing.assert_allclose(0.5 * np.sum(shifts ** 2, axis=1), j, rtol=1e-12)
    assert held_out.shape == (192, width) and not held_out.flags.writeable
    assert (held_out @ large.shifts.T).max() < 2.0 * j * (1.0 - 1e-6)


def test_fit_whitened_rows_are_reported_as_a_working_score():
    """Rows whitened by an independent FIT carry their own tag and no exact reading."""
    rng, mixing = np.random.default_rng(11), np.array([[1.0, 0.4], [0.0, 0.7]])
    fitted = fit_map(rng.standard_normal((512, 2)) @ mixing)
    rows = (rng.standard_normal((3, HORIZON, 2)) @ mixing - fitted.center) @ fitted.whitener.T
    scores = kernel.start_mixture_score(rows, small_directions(), small_starts(), input_tag=kernel.FIT_WHITENED)
    assert scores.input_tag == kernel.FIT_WHITENED and scores.reading.startswith("WORKING SCORE")
    assert scores.arm == kernel.START_MIXTURE and np.isfinite(scores.log_capital).all()


def test_arms_and_contract_are_explicit_and_read_only():
    """Arms name their access, and priors, scores and the contract cannot be written."""
    rows, directions, starts = normal_rows(), small_directions(), small_starts()
    fixed = kernel.fixed_start_score(rows, directions, 3, HORIZON, **KNOWN)
    assert fixed.arm == kernel.FIXED_START and "ONSET-PRIVILEGED" in fixed.access
    assert fixed.input_tag == kernel.KNOWN_NULL and "DOES NOT VERIFY" in fixed.reading
    for array in (starts.ticks, starts.weights, fixed.log_capital, fixed.unopened_weight):
        with pytest.raises(ValueError):
            array[0] = 0
    with pytest.raises(TypeError):
        kernel.CONTRACT["weights"] = ""


@pytest.mark.parametrize("ticks, weights, horizon", [
    ([], [], 6), ([0], [1.0], 6), ([7], [1.0], 6), ([2, 2], [0.5, 0.5], 6), ([2.0], [1.0], 6), ([True], [1.0], 6),
    ([[2]], [[1.0]], 6), ([2, 3], [1.0], 6), ([2, 3], [0.5, 0.4], 6), ([2, 3], [1.0, 0.0], 6),
    ([2, 3], [1.5, -0.5], 6), ([2], [math.nan], 6), ([2], [1.0], 0), ([1], [1.0], True), ([2], [1.0], math.inf)])
def test_invalid_start_priors_are_rejected(ticks, weights, horizon):
    """Starts must be distinct in-range integers with positive normalized weights and a finite horizon."""
    with pytest.raises(ValueError):
        kernel.StartPrior(ticks, weights, horizon)


@pytest.mark.parametrize("rows, tag", [
    (np.full((1, 2, 2), math.nan), kernel.KNOWN_NULL), (np.full((1, 2, 2), math.inf), kernel.KNOWN_NULL),
    (np.full((1, 2, 2), 1.5e308), kernel.KNOWN_NULL), (np.zeros((2, 2)), kernel.KNOWN_NULL),
    (np.zeros((0, 2, 2)), kernel.KNOWN_NULL), (np.zeros((1, 0, 2)), kernel.KNOWN_NULL),
    (np.zeros((1, 2, 3)), kernel.KNOWN_NULL), (np.zeros((1, HORIZON + 1, 2)), kernel.KNOWN_NULL),
    (np.zeros((1, 2, 2), dtype=complex), kernel.KNOWN_NULL), (np.zeros((1, 2, 2)), "WHITENED")])
def test_invalid_rows_and_tags_are_rejected(rows, tag):
    """Both arms refuse malformed, nonfinite or overflowing rows and undeclared provenance."""
    with pytest.raises(ValueError):
        kernel.start_mixture_score(rows, small_directions(), small_starts(), input_tag=tag)
    with pytest.raises(ValueError):
        kernel.fixed_start_score(rows, small_directions(), 1, HORIZON, input_tag=tag)


@pytest.mark.parametrize("width, j, size", [(19, 0.1, 16), (20, 0.1, 32), (20, 0.0, 16), (20, math.nan, 64)])
def test_invalid_dictionaries_are_rejected(width, j, size):
    """Only the declared widths, nested sizes and positive finite J are available."""
    with pytest.raises(ValueError):
        kernel.nested_prior(width, j, size)

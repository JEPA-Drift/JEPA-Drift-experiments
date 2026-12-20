"""Tests for the classical, radially winsorised, and angular online scatter kernel."""
import numpy as np

from experiments.task_extension_shape_kernel import (NAMES, RADIUS_QUANTILE, contribution, dispersion_level,
                                                     fit_radius, initial_states, shape_forecasts, shrunk_scatter,
                                                     update_state)


def _states(paths, radius):
    """Run every arm's EWMA over every day of ``paths`` and return the final states."""
    n, days, width = paths.shape
    states = initial_states(n, width)
    for day in range(days):
        states = {name: update_state(state, name, paths[:, day], radius=radius) for name, state in states.items()}
    return states


def test_winsorised_contribution_is_bounded_and_zero_rows_vanish():
    """Winsorised contributions have Frobenius norm min(1, c/|x|^2)|x|^2 <= c; zero rows contribute zero."""
    rows = np.random.default_rng(0).standard_t(2, size=(2000, 6))
    radius = fit_radius(rows)
    squared = (rows * rows).sum(axis=-1)
    assert RADIUS_QUANTILE == .95 and np.isclose(radius, np.quantile(squared, .95), rtol=1e-12, atol=0)
    assert np.any(squared > radius)
    norms = np.linalg.norm(contribution("WINSOR_RADIAL", rows, radius=radius), axis=(-2, -1))
    assert np.allclose(norms, np.minimum(1., radius / squared) * squared, rtol=1e-12, atol=0)
    assert np.all(norms <= radius * (1. + 1e-12))
    zero = np.zeros((3, 6))
    for name in NAMES:
        assert np.array_equal(contribution(name, zero, radius=radius), np.zeros((3, 6, 6)))


def test_arms_share_one_dispersion_level_and_are_symmetric():
    """All three shrunk scatters have trace p * level to 1e-9 and are exactly symmetric."""
    paths = np.random.default_rng(1).standard_t(3, size=(4, 60, 5))
    states = _states(paths, fit_radius(paths[:, :30]))
    level = dispersion_level(states["CLASSICAL"])
    traces = []
    for name in NAMES:
        scatter = shrunk_scatter(states[name], level)
        assert np.array_equal(scatter, np.swapaxes(scatter, -1, -2))
        traces.append(np.trace(scatter, axis1=-2, axis2=-1))
    assert np.allclose(traces, 5 * level, rtol=0, atol=1e-9)
    assert np.allclose(traces[1:], traces[0], rtol=0, atol=1e-9)


def test_repeated_rank_one_shock_stays_positive_definite():
    """A repeated large rank-one shock and a raw zero state still give SPD scatters and finite forecasts."""
    paths = np.broadcast_to(1e3 * np.array([3., -1., 0., 2.]), (2, 400, 4)).copy()
    states = _states(paths, 1.)
    level = dispersion_level(states["CLASSICAL"])
    for name in NAMES:
        assert np.linalg.eigvalsh(shrunk_scatter(states[name], level)).min() > 0
    names, forecasts = shape_forecasts(paths, radius=1.)
    assert names == NAMES and np.isfinite(forecasts).all()
    assert np.allclose(shrunk_scatter(np.zeros((1, 4, 4)), np.array([2.])), 2. * np.eye(4), rtol=0, atol=1e-12)


def test_overwriting_day_d_moves_only_later_forecasts():
    """Editing day d leaves forecasts before d bit-identical and changes every forecast from day d + 1 on."""
    rng = np.random.default_rng(2)
    paths = rng.standard_t(4, size=(3, 50, 5)) + .1
    radius, day, clock = fit_radius(paths[:, :20]), 25, {}
    names, before = shape_forecasts(paths, radius=radius, timings=clock)
    edited = paths.copy()
    edited[:, day] = 5. * rng.standard_t(4, size=(3, 5))
    _, after = shape_forecasts(edited, radius=radius)
    assert np.array_equal(before[:, :day], after[:, :day])
    assert np.all(before[:, day + 1:] != after[:, day + 1:])
    assert clock["PATHS"] == 3 and all(clock[name] >= 0 for name in names)


def test_angular_scale_invariance_and_winsor_below_radius():
    """ANGULAR ignores a common rescaling but not a one-axis one; WINSOR_RADIAL equals CLASSICAL below c."""
    paths = np.random.default_rng(3).standard_normal((2, 40, 4))
    radius = 2. * (paths * paths).sum(axis=-1).max()
    base = _states(paths, radius)
    assert np.allclose(_states(7.5 * paths, radius)["ANGULAR"], base["ANGULAR"], rtol=1e-12, atol=1e-14)
    stretched = paths.copy()
    stretched[..., 0] *= 7.5
    assert not np.allclose(_states(stretched, radius)["ANGULAR"], base["ANGULAR"], rtol=1e-6, atol=0)
    assert np.array_equal(base["WINSOR_RADIAL"], base["CLASSICAL"])
    _, forecasts = shape_forecasts(paths, radius=radius)
    assert np.array_equal(forecasts[..., 1], forecasts[..., 0])

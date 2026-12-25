"""Precondition kernel: strictly causal divisors, shared canonical maps, frozen centers and finite controls."""
from dataclasses import replace
from functools import partial
from itertools import product

import numpy as np
import pytest

from experiments import ia_day_design as design
from experiments import ia_day_precondition as run
from experiments.pca_info_direction_transfer import fit_map
from experiments.pca_scale_invariant import rolling_rms_rows
from experiments.pca_scale_invariant_run import KERNELS, RMS_FLOOR
from experiments.pca_scale_invariant_stress import coordinate_rms_rows

SEED, BASES = 7, range(2)
CELL = next(cell for cell in design.MATRIX if cell.name == "K20_STRONG_QUARTER_X2_RAW")


@pytest.fixture(scope="module")
def source():
    """Small-width source."""
    return design.make_source(SEED, CELL.width)


@pytest.fixture(scope="module")
def operators(source):
    """Operators of the small-width FIT."""
    return run.fit_operators(source.fit)


@pytest.fixture(scope="module")
def alternative(source):
    """(Observed, Truth) of paired ALT paths under the quarter scale step."""
    return design.realize(source, CELL, "ALT", BASES)


@pytest.mark.parametrize("arm", run.ARMS)
def test_divisors_ignore_current_and_future_rows(operators, alternative, arm):
    """Changing rows from one day on keeps every divisor through that day and every earlier output."""
    rows, cut = alternative[0].rows, 150
    changed = rows.copy()
    changed[:, cut:] = 3.0 - 2.0 * changed[:, cut:]
    (before, state), (after, moved) = (operators.transform(arm, values) for values in (rows, changed))
    np.testing.assert_allclose(moved[:, :cut + 1], state[:, :cut + 1], rtol=1e-12)
    np.testing.assert_allclose(after[:, :cut], before[:, :cut], atol=1e-10)
    assert (moved[:, cut + 1] != state[:, cut + 1]).any() == (run.ARMS[arm][1] != run.STATIC)


def test_arms_share_canonical_maps(source, operators, alternative):
    """G0 and G1 come from the static and replayed canonical FIT, and each arm is its declared formula."""
    rows, fit = alternative[0].rows, source.fit.rows
    physical = np.mean(fit * fit, axis=0)
    G0, G1 = (operators.fitted[name].whitener for name in ("G0", "G1"))
    replay = coordinate_rms_rows(fit[None], physical)[0]
    for G, panel in ((G0, fit), (G1, replay)):
        whitener = fit_map(panel).whitener
        np.testing.assert_allclose(G.T @ G, whitener.T @ whitener, atol=1e-8)
    assert np.abs(G0.T @ G0 - G1.T @ G1).max() > 1e-3
    projected, energy = rows @ G0.T, np.mean((fit @ G0.T) ** 2, axis=0)
    scaled = coordinate_rms_rows(rows, physical)
    expected = dict(
        STATIC_G0=projected, STATIC_G1=rows @ G1.T,
        DYNAMIC_G0=scaled @ G0.T, DYNAMIC_G1=scaled @ G1.T,
        POST_COORDINATE_G0=coordinate_rms_rows(projected, energy),
        POST_GLOBAL_G0=rolling_rms_rows(projected, energy.mean(), floor=RMS_FLOOR)[0])
    assert list(expected) == list(run.ARMS)
    for arm, values in expected.items():
        np.testing.assert_allclose(operators.transform(arm, rows)[0], values, atol=1e-10)


def test_centers_stay_frozen(operators):
    """Zero rows stay zero, a constant offset is not learned away and the output FIT mean is only reported."""
    zeros = np.zeros((1, design.LENGTH, CELL.width))
    for arm in run.ARMS:
        assert not operators.transform(arm, zeros)[0].any()
        assert np.linalg.norm(operators.transform(arm, zeros + 1.0)[0][0, -1]) > 0.5
    frozen = (*(item.whitener for item in operators.fitted.values()), *operators.initial.values())
    assert not any(array.flags.writeable for array in frozen)
    for row in run.fit_table(operators):
        size = np.abs(row["transformed_fit_mean"]).max()
        assert size > 1e-6 if row["normalizer"] != run.STATIC else size < 1e-9
        assert np.isfinite(row["replay_condition"]) and min(row["fitted_condition"], row["replay_condition"]) >= 1.0


def test_controls_are_finite_and_use_the_frozen_bank(source, operators, alternative):
    """Every arm is a valid design method on the same LR-JS bank, also on zero rows, and rejects another FIT."""
    observed, zeros = alternative[0], design.Observed(np.zeros_like(alternative[0].rows), source.fit)
    for arm in run.ARMS:
        method = partial(operators.path, arm)
        path = design.apply_method(method, observed)
        assert path.any() and not path[:, :design.SCORE_START - 1].any()
        expected = KERNELS["RAW_LR_JS"](operators.transform(arm, observed.rows)[0])
        np.testing.assert_allclose(path, expected, atol=1e-10)
        assert not design.apply_method(method, zeros).any()
    with pytest.raises(ValueError):
        operators.path("STATIC_G0", observed.rows, replace(source.fit))


def test_exact_j_is_common_to_all_arms(source, operators, alternative):
    """Exact J equals the generator J in every arm, and the shift enters divisors only after the onset day."""
    (observed, truth), sigma = alternative, source.population.sigma
    for arm, day in product(run.ARMS, (design.ONSET, 250)):
        rows, static = run.target_rows(operators, arm, observed, truth, sigma, day), run.ARMS[arm][1] == run.STATIC
        exact, size, clean = (np.array([row[name] for row in rows])
                              for name in ("exact_j", "attenuation", "variance_only_attenuation"))
        np.testing.assert_allclose(exact, np.tile(truth.daily_j[:, day - 1], 2), rtol=1e-8)
        assert (size == 1.0).all() == static
        assert np.allclose(size, clean, rtol=1e-10, atol=0.0) == (static or day == design.ONSET)
    with pytest.raises(ValueError):
        run.target_rows(operators, "STATIC_G0", *design.realize(source, CELL, "CAL", BASES), sigma, 250)

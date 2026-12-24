import numpy as np
import pytest

from experiments import audit_shape_transport as ia1
from experiments import robust_sensors_r1 as r1
from experiments.audit_shape_runner import scan

RHO0, START = .4, ia1.INIT_DAYS


@pytest.fixture(scope="module")
def fitted():
    return r1.fit(ia1.simulate(ia1.innovations("FIT", [0], ia1.FIT_LENGTH), RHO0))


@pytest.fixture(scope="module")
def paths():
    return ia1.simulate(ia1.innovations("DEV", [0, 1, 2]), RHO0, ia1.target_rho(RHO0, ia1.J_TARGETS["STRONG"], -1))


def test_zero_center_sign_invariance_and_its_counterexamples(paths, fitted):
    delivered = np.array(paths.latent)
    gain = np.exp(np.random.default_rng(1).normal(size=delivered.shape))
    base, scaled, shifted = (r1.diagnostics(values, paths, fitted)["SIGN_ZERO_DIAG"]
                             for values in (delivered, gain * delivered, delivered + [0., .5]))
    np.testing.assert_array_equal(scaled, base)
    assert not np.array_equal(shifted[:, START:], base[:, START:])
    pair, center = np.array([1., .1]), np.array([0., .2])
    assert ia1.sign_product(pair - center) == -1
    assert ia1.sign_product(pair * [1., 4.] - center) == 1


@pytest.mark.parametrize("cut", (65, 66, 125, 126, 200))
def test_statistics_are_prefix_causal(paths, fitted, cut):
    delivered = ia1.deliver(paths, "SCALE_AXIS_X2", fitted.reference)
    probe = delivered.copy()
    probe[:, cut:] = 3 + 2 * delivered[::-1, cut:]
    full, changed, short = (r1.statistics(values, fitted) for values in (delivered, probe, delivered[:, :cut]))
    assert tuple(full) == r1.ARMS
    for arm in r1.ARMS:
        np.testing.assert_allclose(changed[arm][:, :cut], full[arm][:, :cut], rtol=1e-10, atol=1e-10)
        np.testing.assert_allclose(short[arm], full[arm][:, :cut], rtol=1e-10, atol=1e-10)
        assert not np.array_equal(changed[arm][:, cut:], full[arm][:, cut:], equal_nan=True)


def test_active_scores_are_finite_and_references_are_preserved(paths, fitted):
    delivered = ia1.deliver(paths, "SCALE_AXIS_X2", fitted.reference)
    result = r1.statistics(delivered, fitted)
    for arm, values in result.items():
        active = values[:, START::2] if arm == r1.PAIRS else values[:, START:]
        assert np.isnan(values[:, :START]).all() and np.isfinite(active).all()
    for arm, stream in ia1.deployable_streams(delivered, fitted.reference).items():
        np.testing.assert_array_equal(result[arm], scan(stream))
    privileged, clean = (r1.diagnostics(values, paths, fitted) for values in (delivered, paths.latent))
    assert tuple(privileged) == r1.DIAGNOSTIC_ARMS
    np.testing.assert_array_equal(privileged["ORACLE_UNDO"], clean["ORACLE_STATE"])
    assert not np.array_equal(privileged["ORACLE_STATE"], clean["ORACLE_STATE"], equal_nan=True)
    assert (r1.rolling_pearson(np.full((1, 40, 2), .1)) == 0).all()


def test_disjoint_pairs_score_only_on_their_calendar_end_day(paths, fitted):
    values = r1.statistics(paths.latent, fitted)[r1.PAIRS]
    days = np.flatnonzero(np.isfinite(values).all(axis=0)) + 1
    np.testing.assert_array_equal(days, np.arange(65, ia1.LENGTH + 1, 2))
    assert np.isnan(values[:, START + 1::2]).all()
    ramp = np.repeat(np.arange(1., 72.)[None, :, None], 2, axis=2)
    within, across = ramp.copy(), ramp.copy()
    within[0, [65, 66], 1] = ramp[0, [66, 65], 1]
    across[0, [64, 65], 1] = ramp[0, [65, 64], 1]
    np.testing.assert_array_equal(r1.pair_concordance(within), [[1, -1, 1, 1]])
    np.testing.assert_array_equal(r1.pair_concordance(across), [[1, 1, 1, 1]])


def test_kendall_bank_fixed_increasing_map_invariance_and_time_varying_counterexample(paths, fitted):
    delivered = np.array(paths.latent)
    first, second = delivered[..., 0], delivered[..., 1]
    mapped = np.stack((np.exp(first), second ** 3 + 2 * second), axis=-1)
    varying = np.stack((first, second * np.where(np.arange(ia1.LENGTH) % 2, 4., 1.)), axis=-1)
    base, fixed, moving = (r1.statistics(v, fitted)[r1.KENDALL_BANK] for v in (delivered, mapped, varying))
    np.testing.assert_array_equal(fixed, base)
    assert not np.array_equal(moving, base, equal_nan=True)

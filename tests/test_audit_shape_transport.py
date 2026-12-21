from dataclasses import replace

import numpy as np
import pytest

from experiments.audit_shape_transport import (
    BURN, DEPLOYABLE_ARMS, FIRST_SCORED, FIT_LENGTH, GARCH_ALPHA, GARCH_BETA, GARCH_OMEGA, INIT_DAYS, J_TARGETS,
    KENDALL_WINDOW, LENGTH, NAMESPACE, NUISANCES, OFFSET_SIZE, OFFSETS, ONSET, ORACLE, PRIVILEGED_ACCESS, RHO0S,
    RHO_BOUND, SIDES, contract, correlation, deliver, deployable_streams, fit_reference, gaussian_kl, innovations,
    matched_paths, oracle_state_stream, rolling_kendall_tau_a, sign_product, simulate, target_grid, target_rho,
)
from experiments.pca_ia_extension_f9 import angular_cross_product

RHO0 = .4


def _recurrence(paths):
    return GARCH_OMEGA + GARCH_ALPHA * paths.latent[:, :-1] ** 2 + GARCH_BETA * paths.variance[:, :-1]


@pytest.fixture(scope="module")
def reference():
    return fit_reference(simulate(innovations("FIT", [0], FIT_LENGTH), RHO0))


@pytest.fixture(scope="module")
def matched():
    return matched_paths(innovations("DEV", [0, 1, 2]), RHO0, target_rho(RHO0, J_TARGETS["WEAK"], 1))


def test_clock_and_onset_index(matched, reference):
    null, alt = matched
    assert (INIT_DAYS, FIRST_SCORED, ONSET, LENGTH) == (64, 65, 126, 375)
    assert null.latent.shape == null.variance.shape == (3, LENGTH, 2) and alt.rho.shape == (LENGTH,)
    assert (null.rho == RHO0).all() and (alt.rho[:ONSET - 1] == RHO0).all() and (alt.rho[ONSET - 1:] != RHO0).all()
    np.testing.assert_array_equal(alt.latent[:, :ONSET - 1], null.latent[:, :ONSET - 1])
    assert (alt.latent[:, ONSET - 1, 1] != null.latent[:, ONSET - 1, 1]).all()
    np.testing.assert_array_equal(alt.variance[:, :ONSET], null.variance[:, :ONSET])
    assert (alt.variance[:, ONSET, 1] != null.variance[:, ONSET, 1]).all()
    for stream in deployable_streams(deliver(alt, "CLEAN", reference), reference).values():
        assert np.isnan(stream[:, :FIRST_SCORED - 1]).all() and np.isfinite(stream[:, FIRST_SCORED - 1:]).all()


def test_observation_uses_forecast_variance_before_its_own_update():
    z = innovations("DEV", [7])
    paths = simulate(z, RHO0)
    h, latent, variance = np.ones(2), [], []
    for t, (z0, z1) in enumerate(z[0]):
        x = np.sqrt(h) * np.array([z0, RHO0 * z0 + np.sqrt(1 - RHO0 ** 2) * z1])
        if t >= BURN:
            latent.append(x)
            variance.append(h)
        h = GARCH_OMEGA + GARCH_ALPHA * x ** 2 + GARCH_BETA * h
    np.testing.assert_allclose(paths.latent[0], latent, rtol=1e-13, atol=0)
    np.testing.assert_allclose(paths.variance[0], variance, rtol=1e-13, atol=0)
    np.testing.assert_allclose(paths.variance[:, 1:], _recurrence(paths), rtol=1e-13)


def test_marginal_variance_paths_are_distinct(matched):
    null, _ = matched
    assert (np.abs(np.log(null.variance[..., 0] / null.variance[..., 1])).max(axis=1) > .05).all()
    np.testing.assert_allclose(null.variance[:, 1:], _recurrence(null), rtol=1e-13)


def test_causal_prefixes_of_paths_and_streams(reference):
    z = innovations("DEV", [0, 1, 2])
    rho1 = target_rho(RHO0, J_TARGETS["STRONG"], -1)
    full = simulate(z, RHO0, rho1)
    for days in (100, 200):
        prefix = simulate(z[:, :BURN + days], RHO0, rho1)
        np.testing.assert_array_equal(prefix.latent, full.latent[:, :days])
        np.testing.assert_array_equal(prefix.variance, full.variance[:, :days])
        np.testing.assert_array_equal(prefix.rho, full.rho[:days])
    cut = 150
    delivered = deliver(full, "SCALE_AXIS_X2", reference)
    streams = deployable_streams(delivered, reference)
    probe = delivered.copy()
    probe[:, cut:] = 3 + 2 * delivered[::-1, cut:]
    changed = deployable_streams(probe, reference)
    short = deployable_streams(delivered[:, :cut], reference)
    alone = deployable_streams(delivered[:1], reference)
    for arm in DEPLOYABLE_ARMS:
        np.testing.assert_array_equal(changed[arm][:, :cut], streams[arm][:, :cut])
        np.testing.assert_array_equal(short[arm], streams[arm][:, :cut])
        np.testing.assert_array_equal(alone[arm], streams[arm][:1])
        assert not np.array_equal(changed[arm][:, cut:], streams[arm][:, cut:])
    prefix = simulate(z[:, :BURN + cut], RHO0, rho1)
    np.testing.assert_array_equal(oracle_state_stream(delivered[:, :cut], prefix, reference),
                                  oracle_state_stream(delivered, full, reference)[:, :cut])


@pytest.mark.parametrize("side", SIDES)
@pytest.mark.parametrize("name", sorted(J_TARGETS))
@pytest.mark.parametrize("rho0", RHO0S)
def test_target_root_is_spd_with_gaussian_kl(rho0, name, side):
    rho1 = target_rho(rho0, J_TARGETS[name], side)
    r0, r1 = correlation(rho0), correlation(rho1)
    assert side * (rho1 - rho0) > 0 and abs(rho1) < RHO_BOUND and np.linalg.eigvalsh(r1).min() > 0
    np.linalg.cholesky(r1)
    kl = .5 * (np.trace(np.linalg.solve(r0, r1)) - 2 + np.log(np.linalg.det(r0) / np.linalg.det(r1)))
    assert kl == pytest.approx(J_TARGETS[name], abs=1e-10)
    assert gaussian_kl(rho1, rho0) == pytest.approx(J_TARGETS[name], abs=1e-12)
    assert target_grid()[rho0, name, side] == rho1
    if rho0 == 0:
        assert abs(rho1) == pytest.approx({"WEAK": .3, "STRONG": .6}[name], abs=1e-9)


def test_target_root_requires_a_bracket():
    with pytest.raises(ValueError):
        target_rho(RHO0, 50., 1)
    with pytest.raises(ValueError):
        target_rho(RHO0, J_TARGETS["WEAK"], 0)


def test_alternative_follows_its_own_recurrence(matched):
    null, alt = matched
    np.testing.assert_allclose(alt.variance[:, 1:], _recurrence(alt), rtol=1e-13)
    np.testing.assert_array_equal(alt.latent[..., 0], null.latent[..., 0])
    assert (alt.variance[:, ONSET:, 1] != null.variance[:, ONSET:, 1]).all()
    innovation = alt.latent[:, ONSET:, 1] / np.sqrt(alt.variance[:, ONSET:, 1])
    borrowed = np.sqrt(null.variance[:, ONSET:, 1]) * innovation
    assert np.abs(borrowed - alt.latent[:, ONSET:, 1]).max() > 1e-3


def test_nuisance_is_applied_after_generation_without_touching_base_state(matched, reference):
    before = [(p.latent.copy(), p.variance.copy(), p.rho.copy()) for p in matched]
    for paths in matched:
        for nuisance in NUISANCES:
            delivered = deliver(paths, nuisance, reference)
            delivered += 1.
        for array in (paths.latent, paths.variance, paths.rho):
            assert not array.flags.writeable
            with pytest.raises(ValueError):
                array[0] = 0.
    for paths, saved in zip(matched, before):
        for array, copy in zip((paths.latent, paths.variance, paths.rho), saved):
            np.testing.assert_array_equal(array, copy)
    null, alt = matched
    scaled = deliver(null, "SCALE_AXIS_X2", reference)
    np.testing.assert_array_equal(scaled[:, :ONSET - 1], null.latent[:, :ONSET - 1])
    np.testing.assert_array_equal(scaled[:, ONSET - 1:, 1], 2 * null.latent[:, ONSET - 1:, 1])
    np.testing.assert_array_equal(scaled[..., 0], null.latent[..., 0])
    for nuisance, size in OFFSETS.items():
        for paths in (null, alt):
            shifted = deliver(paths, nuisance, reference)
            np.testing.assert_allclose(shifted[..., 1] - paths.latent[..., 1], size * reference.scale[1], atol=1e-12)
            np.testing.assert_array_equal(shifted[..., 0], paths.latent[..., 0])
    assert OFFSETS == {"OFFSET_PLUS_0_12": OFFSET_SIZE, "OFFSET_MINUS_0_12": -OFFSET_SIZE}


def test_common_radius_invariance_of_angular_and_sign_at_the_true_center(matched, reference):
    centred = replace(reference, center=np.zeros(2))
    delivered = deliver(matched[1], "CLEAN", centred)
    radius = np.exp(np.random.default_rng(1).normal(size=delivered.shape[:2] + (1,)))
    base, scaled = deployable_streams(delivered, centred), deployable_streams(radius * delivered, centred)
    np.testing.assert_allclose(scaled["ANGULAR_FIT"], base["ANGULAR_FIT"], rtol=0, atol=1e-12)
    np.testing.assert_array_equal(scaled["SIGN_FIT"], base["SIGN_FIT"])


def test_separate_scale_keeps_sign_but_moves_angular_at_the_true_center(matched, reference):
    centred = replace(reference, center=np.zeros(2))
    clean = deployable_streams(deliver(matched[0], "CLEAN", centred), centred)
    scaled = deployable_streams(deliver(matched[0], "SCALE_AXIS_X2", centred), centred)
    np.testing.assert_array_equal(scaled["SIGN_FIT"], clean["SIGN_FIT"])
    np.testing.assert_array_equal(scaled["ANGULAR_FIT"][:, :ONSET - 1], clean["ANGULAR_FIT"][:, :ONSET - 1])
    assert np.abs(scaled["ANGULAR_FIT"][:, ONSET - 1:] - clean["ANGULAR_FIT"][:, ONSET - 1:]).max() > .1
    pair = np.array([[[1., 1.], [1., 2.]]])
    np.testing.assert_allclose(angular_cross_product(pair), [[1., .8]])
    np.testing.assert_array_equal(sign_product(pair * [3., .5]), sign_product(pair))


def test_additive_offset_moves_angular_and_sign_but_not_kendall(matched, reference):
    clean = deployable_streams(deliver(matched[0], "CLEAN", reference), reference)
    for nuisance in OFFSETS:
        shifted = deployable_streams(deliver(matched[0], nuisance, reference), reference)
        for arm in ("ANGULAR_FIT", "SIGN_FIT", "ANGULAR_EWMA"):
            assert (shifted[arm][:, INIT_DAYS:] != clean[arm][:, INIT_DAYS:]).any()
        np.testing.assert_array_equal(shifted["KENDALL64"], clean["KENDALL64"])
    pair = np.array([[[1., -.05], [1., -.05 + OFFSET_SIZE]]])
    np.testing.assert_array_equal(sign_product(pair), [[-1., 1.]])
    assert angular_cross_product(pair)[0, 0] != angular_cross_product(pair)[0, 1]


def test_kendall_tau_a_ties_and_fixed_monotone_invariance(matched, reference):
    delivered = deliver(matched[1], "CLEAN", reference)
    monotone = np.stack((np.exp(delivered[..., 0]), delivered[..., 1] ** 3 + 2 * delivered[..., 1]), axis=-1)
    np.testing.assert_array_equal(deployable_streams(monotone, reference)["KENDALL64"],
                                  deployable_streams(delivered, reference)["KENDALL64"])
    tied = np.round(innovations("DEV", [5], 120)[:, BURN:], 1)
    tau = rolling_kendall_tau_a(tied)
    assert np.isnan(tau[:, :KENDALL_WINDOW - 1]).all() and np.isfinite(tau[:, KENDALL_WINDOW - 1:]).all()
    for end in (KENDALL_WINDOW - 1, KENDALL_WINDOW, 119):
        window = tied[0, end - KENDALL_WINDOW + 1:end + 1]
        assert len(np.unique(window[:, 0])) < KENDALL_WINDOW
        sign = np.sign(window[:, None] - window[None])
        expected = np.triu(sign[..., 0] * sign[..., 1], 1).sum() / (KENDALL_WINDOW * (KENDALL_WINDOW - 1) / 2)
        assert tau[0, end] == expected
    assert (rolling_kendall_tau_a(np.zeros((1, 80, 2)))[:, KENDALL_WINDOW - 1:] == 0).all()


def test_scored_streams_are_finite_and_nondegenerate_and_oracle_is_privileged(matched, reference):
    assert ORACLE not in DEPLOYABLE_ARMS and contract()["privileged_arm"] == ORACLE
    assert contract()["privileged_access"] == PRIVILEGED_ACCESS
    for paths in matched:
        for nuisance in NUISANCES:
            delivered = deliver(paths, nuisance, reference)
            streams = deployable_streams(delivered, reference)
            streams[ORACLE] = oracle_state_stream(delivered, paths, reference)
            assert set(streams) == {*DEPLOYABLE_ARMS, ORACLE}
            for stream in streams.values():
                assert stream.shape == (3, LENGTH) and np.isnan(stream[:, :INIT_DAYS]).all()
                assert np.isfinite(stream[:, INIT_DAYS:]).all() and (stream[:, INIT_DAYS:].std(axis=1) > 0).all()


def test_rng_is_keyed_by_namespace_role_and_replicate_without_global_state():
    state = np.random.get_state()
    z = innovations("CAL", [0, 1, 2], 10)
    assert z.shape == (3, BURN + 10, 2)
    np.testing.assert_array_equal(innovations("CAL", [2], 10)[0], z[2])
    assert not np.array_equal(innovations("HOLD", [2], 10)[0], z[2])
    assert not np.array_equal(innovations("CAL", [2], 10, namespace=NAMESPACE + 1)[0], z[2])
    fitted = fit_reference(simulate(innovations("FIT", [0], FIT_LENGTH), RHO0))
    paths = simulate(z, RHO0)
    deployable_streams(deliver(paths, "OFFSET_PLUS_0_12", fitted), fitted)
    after = np.random.get_state()
    assert after[0] == state[0] and np.array_equal(after[1], state[1]) and after[2:] == state[2:]

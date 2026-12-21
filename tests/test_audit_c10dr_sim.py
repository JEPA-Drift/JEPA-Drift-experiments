"""Deterministic tests for experiments/audit_c10dr_sim.py; no Monte Carlo benchmark."""
import hashlib
import math

import numpy as np
import pytest

from experiments import audit_c10dr_sim as S

BASE = dict(namespace='ns-a', source='GAUSSIAN', replicate=0, role='DEV', base=0)
EIGHT = tuple((a, a + 1) for a in range(1, 17, 2))


def test_residual_pairs_and_constants():
    assert len(S.RESIDUAL_PAIRS) == len(set(S.RESIDUAL_PAIRS)) == 171
    assert all(0 < a < b < 20 for a, b in S.RESIDUAL_PAIRS)
    assert (S.WIDTH, S.DAYS, S.ONSET_DAY, S.BURN) == (20, 375, 126, 32)
    assert S.SOURCES == ('GAUSSIAN', 'GARCH11_T7') and S.ROLES == ('FIT', 'DEV', 'NORM', 'CAL', 'HOLD', 'ALT')


def test_supports_over_bases_are_uniform_valid_and_disjoint():
    ones = [S.draw_support(**{**BASE, 'base': b}, size='ONE') for b in range(200)]
    eights = [S.draw_support(**{**BASE, 'base': b}, size='EIGHT') for b in range(200)]
    assert all(len(s) == 1 and s[0] in S.RESIDUAL_PAIRS for s in ones) and len(set(ones)) > 50
    for support in eights:
        assert len(support) == 8 and all(0 < a < b < 20 for a, b in support)
        assert len({c for pair in support for c in pair}) == 16
        S.covariance_target(support, .3)
    assert len(set(eights)) == 200 and {c for s in eights for p in s for c in p} == set(range(1, 20))


def test_path_support_role_namespace_source_and_fit_isolation():
    path, support = S.draw_path(**BASE), S.draw_support(**BASE, size='EIGHT')
    for key, value in (('namespace', 'ns-b'), ('source', 'GARCH11_T7'), ('replicate', 1), ('role', 'FIT'), ('base', 1)):
        other = {**BASE, key: value}
        assert not np.array_equal(S.draw_path(**other), path)
        assert S.draw_support(**other, size='EIGHT') != support
    assert not np.array_equal(S.stream(**BASE, purpose='PATH').random(4), S.stream(**BASE, purpose='SUPPORT').random(4))
    fit = {**BASE, 'role': 'FIT'}
    assert S.draw_path(**fit, rows=600).shape == (600, 20) and S.draw_path(**fit).shape == (375, 20)
    assert np.array_equal(S.draw_path(**fit, rows=600), S.draw_path(**fit, rows=600))
    with pytest.raises(ValueError):
        S.draw_path(**BASE, rows=600)


def test_draws_are_order_independent():
    bases = (3, 0, 2, 1)
    paths = {b: S.draw_path(**{**BASE, 'base': b}) for b in bases}
    supports = {b: S.draw_support(**{**BASE, 'base': b}, size='EIGHT') for b in bases}
    for b in sorted(bases, reverse=True):
        assert np.array_equal(S.draw_path(**{**BASE, 'base': b}), paths[b])
        assert S.draw_support(**{**BASE, 'base': b}, size='EIGHT') == supports[b]


@pytest.mark.parametrize('bad', ({'namespace': ''}, {'namespace': 3}, {'role': 'TEST'}, {'source': 'x'},
                                 {'base': True}, {'base': -1}, {'replicate': 1.5}))
def test_trust_boundary_rejects_bad_keys(bad):
    with pytest.raises(ValueError):
        S.draw_path(**{**BASE, **bad})
    with pytest.raises(ValueError):
        S.draw_support(**{**BASE, **bad})


def test_uint32_bounds_keep_admitted_streams_and_reject_aliases():
    top = 2**32 - 1
    words = np.frombuffer(hashlib.sha256(b'ns-a').digest()[:16], '<u4').tolist()
    expected = np.random.default_rng(np.random.SeedSequence([*words, 0, top, 1, top, 0]))
    got = S.stream(**{**BASE, 'replicate': top, 'base': top}, purpose='PATH')
    assert S.UINT32_MAX == top and np.array_equal(got.random(4), expected.random(4))
    for field in ('replicate', 'base'):
        with pytest.raises(ValueError):
            S.stream(**{**BASE, field: top + 1}, purpose='PATH')
    for replicate, role, base in ((0, 'DEV', 2 + 3 * 2**32), (2**32, 'NORM', 3)):
        with pytest.raises(ValueError):
            S.draw_path(**{**BASE, 'replicate': replicate, 'role': role, 'base': base})


def test_fit_geometry_and_known_geometry():
    fit = S.draw_path('ns-a', 'GARCH11_T7', 0, 'FIT', 0, rows=600)
    geometry = S.fit_geometry(fit)
    z = S.to_coordinates(fit, geometry)
    assert np.all(np.diff(geometry.values) <= 0) and np.allclose(z.mean(0), 0, atol=1e-10)
    assert np.allclose(np.cov(z, rowvar=False), np.eye(20), atol=1e-8)
    x = S.draw_path(**BASE)
    assert np.allclose(S.to_coordinates(x, S.known_identity_geometry()), x)
    assert not np.allclose(S.to_coordinates(x, geometry), x)
    for call in (lambda: S.fit_geometry(fit[:20]), lambda: S.to_coordinates(x, tuple(geometry))):
        with pytest.raises(ValueError):
            call()


def test_covariance_map_keeps_prefix_pc1_and_is_linear_on_a_basis():
    x = S.draw_path(**BASE)
    before = x.copy()
    plus, minus = S.intervene_covariance(x, EIGHT, .6), S.intervene_covariance(x, EIGHT, -.6)
    assert np.array_equal(x, before)
    for y in (plus, minus):
        assert np.array_equal(y[:125], x[:125]) and np.array_equal(y[:, 0], x[:, 0])
        assert not np.allclose(y[125:], x[125:])
    basis = np.zeros((375, 20))
    basis[125:145] = np.eye(20)
    out = S.intervene_covariance(basis, EIGHT, -.6)[125:145]
    target = S.covariance_target(EIGHT, -.6)
    assert np.allclose(out, S.intervention_map(EIGHT, -.6).T) and np.allclose(out.T @ out, target)
    assert np.allclose(np.diag(target), 1) and all(target[a, b] < 0 for a, b in EIGHT)
    assert np.array_equal(target[0], np.eye(20)[0])
    with pytest.raises(ValueError):
        S.covariance_target(((0, 1),), .3)
    with pytest.raises(ValueError):
        S.intervene_covariance(x[:300], EIGHT, .3)


@pytest.mark.parametrize('rho', (.3, -.6))
def test_target_kl_matches_one_pair_gaussian_kl(rho):
    one, eight = S.target_kl(((5, 11),), rho), S.target_kl(EIGHT, rho)
    assert math.isclose(one, -.5 * math.log1p(-rho * rho), rel_tol=1e-9)
    assert math.isclose(eight, one, rel_tol=1e-9)


def test_scale_nuisance_is_positive_post_onset_and_clean_is_identity():
    x = S.draw_path(**BASE)
    before = x.copy()
    clean, scaled = S.apply_nuisance(x), S.apply_nuisance(x, 'SCALE_LAST_RESIDUAL_X2')
    assert S.NUISANCE == 2 and np.array_equal(clean, x) and clean is not x and np.array_equal(x, before)
    assert np.array_equal(scaled[:125], x[:125]) and np.array_equal(scaled[:, :-1], x[:, :-1])
    assert np.allclose(scaled[125:, -1], 2 * x[125:, -1])
    with pytest.raises(ValueError):
        S.apply_nuisance(x, 'OTHER')


def test_garch_is_reproducible_finite_with_per_coordinate_recurrence():
    key = ('ns-a', 'GARCH11_T7', 2, 'ALT', 5)
    x = S.draw_path(*key)
    assert x.shape == (375, 20) and np.isfinite(x).all() and np.array_equal(x, S.draw_path(*key))
    eps = S.stream(*key, 'PATH').standard_t(7., (375 + 32, 20)) * math.sqrt(5 / 7)
    for j in (0, 7, 19):
        var, out = 1., []
        for t in range(375 + 32):
            out.append(math.sqrt(var) * eps[t, j])
            var = 1 - .05 - .90 + .05 * out[-1] ** 2 + .90 * var
        assert np.allclose(out[32:], x[:, j])
    assert not np.allclose(x[:, 0], x[:, 1]) and not np.array_equal(x, S.draw_path('ns-a', 'GAUSSIAN', 2, 'ALT', 5))

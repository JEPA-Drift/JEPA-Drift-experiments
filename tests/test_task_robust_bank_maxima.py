import numpy as np
import pytest

from experiments.jepa_cond.audit_metrics import first_hits
from experiments.pca_ia_financial_risk import financial_scorer
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.pca_ia_robust_next import JointNormalizer
from experiments.task_robust_bank_maxima import (
    ARMS, COMPONENTS, CONTEXT, FLAT_BANK, PATH_BANK, FrozenBank, bank_scorer, flat_scales, path_max_scales,
    select_components, synthetic_fit,
)


HUBER, STATIC = COMPONENTS


def _toy(n=40, extra=10):
    """Flat level .1/.2 with one spike per path: path maxima and flattened quantiles disagree."""
    huber = np.full((n, CONTEXT + extra), .1)
    huber[np.arange(n), CONTEXT + np.arange(n) % extra] = np.arange(1., n + 1)
    static = np.full((n, CONTEXT + extra), .2)
    static[:, -1] = 3.
    return {HUBER: huber, STATIC: static}


def test_path_maximum_scale_differs_from_original_flattened_scale():
    components = _toy()
    bank = FrozenBank.fit_components(components)
    assert dict(bank.path) == pytest.approx({HUBER: np.quantile(np.arange(1., 41), .95), STATIC: 3.})
    assert dict(bank.flat) == pytest.approx({HUBER: .1, STATIC: .2})
    assert dict(bank.flat) == pytest.approx(JointNormalizer.fit(lambda _: components, ()).scales)
    with pytest.raises(TypeError):
        bank.path[HUBER] = 1.
    out = bank.score(components)
    for name, scales in ((PATH_BANK, bank.path), (FLAT_BANK, bank.flat)):
        expected = np.maximum(components[HUBER] / scales[HUBER], components[STATIC] / scales[STATIC])
        np.testing.assert_allclose(out[name][:, CONTEXT:], expected[:, CONTEXT:])
    np.testing.assert_array_equal(out[HUBER][:, CONTEXT:], components[HUBER][:, CONTEXT:])


def test_unsupported_prefix_is_ignored_and_first_supported_day_counts():
    clean = _toy()
    noisy = {name: values.copy() for name, values in clean.items()}
    noisy[HUBER][:, :CONTEXT] = 1e6
    noisy[STATIC][:, :CONTEXT] = -np.inf
    assert path_max_scales(noisy) == path_max_scales(clean)
    prefix = {HUBER: noisy[HUBER].copy(), STATIC: clean[STATIC]}
    prefix[HUBER][0, 0] = 1e6
    assert flat_scales(prefix)[HUBER] == 1e6
    edge = {name: values.copy() for name, values in clean.items()}
    edge[STATIC][:, CONTEXT - 1] = 50.
    assert path_max_scales(edge)[STATIC] == 3.
    edge[STATIC][:, CONTEXT] = 5.
    assert path_max_scales(edge)[STATIC] == 5.
    out = FrozenBank.fit_components(clean).score(noisy)
    assert all(np.isneginf(out[arm][:, :CONTEXT]).all() for arm in ARMS)
    assert all(np.isfinite(out[arm][:, CONTEXT:]).all() for arm in ARMS)


@pytest.mark.parametrize('day, value', [(0, np.nan), (CONTEXT, np.nan), (-1, np.inf)])
def test_invalid_supported_input_is_rejected(day, value):
    components = _toy()
    components[HUBER][3, day] = value
    with pytest.raises(ValueError, match=r'NaN or \+inf'):
        path_max_scales(components)
    with pytest.raises(ValueError, match=r'NaN or \+inf'):
        FrozenBank.fit_components(_toy()).score(components)


def test_path_without_supported_finite_maximum_is_rejected():
    components = _toy()
    components[STATIC][5, CONTEXT + 1] = -np.inf
    with pytest.raises(ValueError, match='finite scores'):
        path_max_scales(components)
    components[STATIC][5, CONTEXT:] = -np.inf
    with pytest.raises(ValueError, match='finite scores'):
        path_max_scales(components)
    components = _toy()
    components[STATIC] = -components[STATIC]
    with pytest.raises(ValueError, match='not positive'):
        path_max_scales(components)
    with pytest.raises(ValueError, match='finite and positive'):
        FrozenBank(flat={HUBER: 1., STATIC: 1.}, path={HUBER: 1., STATIC: 0.})


def test_shape_contract():
    components = _toy()
    out = FrozenBank.fit_components(components).score({**components, 'FULL': np.zeros(3)})
    assert tuple(out) == ARMS and all(values.shape == components[HUBER].shape for values in out.values())
    assert tuple(select_components({STATIC: 1, HUBER: 2, 'FULL': 3})) == COMPONENTS
    huber, static = components[HUBER], components[STATIC]
    for bad in ({HUBER: huber}, {HUBER: huber, STATIC: static[:, :-1]}, {HUBER: huber[0], STATIC: static[0]},
                {HUBER: huber[:, :CONTEXT], STATIC: static[:, :CONTEXT]}, {HUBER: huber > 0, STATIC: static > 0}):
        with pytest.raises(ValueError):
            path_max_scales(bad)


@pytest.fixture(scope='module')
def real():
    _, basis, variance = fit_geometry(synthetic_fit(rows=240))
    scorer = financial_scorer(basis, variance)
    geometry = np.sqrt(variance)[:, None] * basis.T
    rng = np.random.default_rng(np.random.SeedSequence(7))
    norm = rng.standard_t(7, size=(8, CONTEXT + 24, len(variance))) @ geometry
    paths = rng.standard_t(7, size=(5, CONTEXT + 24, len(variance))) @ geometry
    return scorer, FrozenBank.fit(scorer, norm), norm, paths


def test_bank_scores_are_causal_with_unsupported_prefix(real):
    scorer, bank, _, paths = real
    score, cut = bank_scorer(bank, scorer), CONTEXT + 12
    changed = paths.copy()
    changed[:, cut:] = 1 + 3 * paths[::-1, cut:]
    before, after = score(paths), score(changed)
    for arm in ARMS:
        assert np.isneginf(before[arm][:, :CONTEXT]).all() and np.isfinite(before[arm][:, CONTEXT:]).all()
        np.testing.assert_allclose(after[arm][:, :cut], before[arm][:, :cut], rtol=1e-12, atol=0)
    assert not np.allclose(after[PATH_BANK][:, cut:], before[PATH_BANK][:, cut:])


def test_scores_and_scales_do_not_depend_on_other_paths(real):
    scorer, bank, norm, paths = real
    score = bank_scorer(bank, scorer)
    together, flipped = score(paths), score(paths[::-1])
    for i in range(len(paths)):
        alone = score(paths[i:i + 1])
        for arm in ARMS:
            np.testing.assert_allclose(alone[arm][0], together[arm][i], rtol=1e-12, atol=0)
            np.testing.assert_allclose(flipped[arm][len(paths) - 1 - i], together[arm][i], rtol=1e-12, atol=0)
    refit = FrozenBank.fit(scorer, norm[::-1])
    assert dict(refit.path) == pytest.approx(dict(bank.path), rel=1e-12)
    assert dict(refit.flat) == pytest.approx(dict(bank.flat), rel=1e-12)


def test_winning_channel_at_first_alarm_has_deterministic_ties():
    huber, static = np.zeros((3, CONTEXT + 4)), np.zeros((3, CONTEXT + 4))
    huber[0, CONTEXT + 1], static[0, CONTEXT + 1] = 2., 4.
    huber[1, CONTEXT + 1], static[1, CONTEXT + 1] = 1., 8.
    bank = FrozenBank(flat={HUBER: 1., STATIC: 1.}, path={HUBER: 2., STATIC: 4.})
    components = {STATIC: static, HUBER: huber}
    first = first_hits(bank.score(components)[PATH_BANK], .9)
    assert first.tolist() == [CONTEXT + 2, CONTEXT + 2, -1]
    names, tied, at = bank.winners(components, first, PATH_BANK)
    assert names.tolist() == [HUBER, STATIC, 'NONE'] and tied.tolist() == [True, False, False]
    np.testing.assert_allclose(at[:2], [[1., 1.], [.5, 2.]])
    assert np.isnan(at[2]).all()
    with pytest.raises(ValueError):
        bank.winners(components, np.array([CONTEXT, -1, -1]), PATH_BANK)

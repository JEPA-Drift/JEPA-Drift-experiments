"""Focused C0 linear control checks; run `python -m pytest` from the repository root."""
import numpy as np
import pytest

from experiments import masked_night_data as d0
from experiments import masked_night_linear as c0

SEED, RIDGE = 20261225, 0.1
FITS = {
    "raw": lambda rows, role=d0.PRETRAIN: c0.fit_raw(rows, role),
    "pca4": lambda rows, role=d0.PRETRAIN: c0.fit_pca(rows, role, 4),
    "pca8": lambda rows, role=d0.PRETRAIN: c0.fit_pca(rows, role, 8),
    "ridge4": lambda rows, role=d0.PRETRAIN: c0.fit_masked_ridge(rows, role, 4, ridge=RIDGE),
    "ridge8": lambda rows, role=d0.PRETRAIN: c0.fit_masked_ridge(rows, role, 8, ridge=RIDGE),
}
WIDTHS = {"raw": 64, "pca4": 4, "pca8": 8, "ridge4": 4, "ridge8": 8}


@pytest.fixture(scope="module")
def world():
    return d0.make_world(SEED, 0)


@pytest.fixture(scope="module")
def train(world):
    return d0.sample_rows(world, d0.PRETRAIN, 2000)


@pytest.fixture(scope="module")
def held(world):
    return d0.sample_rows(world, d0.PRE_DEV, 1000)


@pytest.mark.parametrize("name", FITS)
def test_fit_is_deterministic_frozen_and_rowwise(name, train, held):
    rows = train.copy()
    encoder = FITS[name](rows)
    first = encoder.transform(held)
    rows[:] = 0.0
    assert first.shape == (len(held), WIDTHS[name]) and first.dtype == np.float64
    assert encoder.rank == WIDTHS[name]
    assert np.array_equal(first, encoder.transform(held))
    assert np.array_equal(first, FITS[name](train).transform(held))
    order = np.random.default_rng(0).permutation(len(held))[:37]
    np.testing.assert_allclose(encoder.transform(held[order]), first[order], atol=1e-12)
    assert encoder.transform(held[:0]).shape == (0, WIDTHS[name])
    with pytest.raises(ValueError):
        encoder.weights[0, 0] = 1.0


def test_raw_and_compression_conventions(train):
    raw = c0.fit_raw(train, d0.PRETRAIN).transform(train)
    np.testing.assert_allclose(raw, (train - train.mean(axis=0)) / train.std(axis=0), atol=1e-12)
    ridge = FITS["ridge8"](train)
    for name, source in (("pca", raw), ("ridge", ridge.forecast(train))):
        small, large = (FITS[name + dim](train).transform(train) for dim in "48")
        np.testing.assert_allclose(small, large[:, :4], atol=1e-10)
        top = np.linalg.eigvalsh(source.T @ source / len(source))[::-1][:8]
        np.testing.assert_allclose(large.T @ large / len(large), np.diag(top), atol=1e-10)


def test_ridge_matches_correlation_normal_equations(train):
    encoder = FITS["ridge8"](train)
    corr = np.corrcoef(train, rowvar=False)
    for start, group in zip(range(0, 48, 8), d0.GROUPS):
        others = [c for c in range(d0.OBS_DIM) if c not in group]
        gram = corr[np.ix_(others, others)] + RIDGE * np.eye(len(others))
        expected = np.linalg.solve(gram, corr[np.ix_(others, group)])
        block = encoder.group_weights[:, start:start + 8]
        np.testing.assert_allclose(block[others], expected, atol=1e-10)
        assert not block[list(group)].any()


def test_forecasts_never_read_their_own_group(train, held):
    encoder = FITS["ridge8"](train)
    base = encoder.forecast(held).reshape(len(held), 6, 8)
    for index, group in enumerate(d0.GROUPS):
        moved = held.copy()
        moved[:, list(group)] += 5.0
        change = np.abs(encoder.forecast(moved).reshape(base.shape) - base).max(axis=(0, 2))
        assert change[index] == 0.0 and (np.delete(change, index) > 0.0).all()
    moved = held.copy()
    moved[:, list(d0.PRIVATE_COLUMNS)] += 5.0
    assert not np.array_equal(encoder.forecast(moved).reshape(base.shape), base)


def test_linear_mtab_forecasts_beat_zero_prediction(train, held):
    target = c0.fit_raw(train, d0.PRETRAIN).transform(held)[:, np.ravel(d0.GROUPS)]
    residual = target - FITS["ridge4"](train).forecast(held)
    model, zero = ((x ** 2).reshape(-1, 6, 8).mean(axis=(0, 2)) for x in (residual, target))
    assert model.mean() < 0.5 * zero.mean() and (model < 0.8 * zero).all()


@pytest.mark.parametrize("ridge", [1e-300, 1e-3, 1e3])
def test_constant_and_rank_deficient_fits_report_true_rank(ridge):
    rng = np.random.default_rng(1)
    low = rng.standard_normal((30, 3)) @ rng.standard_normal((3, 64))
    low[:, [0, 50]] = 0.1, 7.3
    for rows, rank in ((low, 3), (low[:2], 1), (np.full((5, 64), 0.1), 0)):
        fits = [c0.fit_raw(rows, d0.PRETRAIN)]
        for dim in c0.DIMS:
            fits += [c0.fit_pca(rows, d0.PRETRAIN, dim),
                     c0.fit_masked_ridge(rows, d0.PRETRAIN, dim, ridge=ridge)]
        probe = rng.standard_normal((9, 64))
        for encoder in fits:
            out = encoder.transform(probe)
            assert encoder.rank == rank and np.isfinite(out).all()
            if encoder.method == c0.RAW:
                assert out.shape == (9, 64) and not out[:, [0, 50]].any()
            else:
                assert np.count_nonzero(out.any(axis=0)) == rank
                assert not out[:, rank:].any()


@pytest.mark.parametrize("name", FITS)
def test_invalid_rows_and_roles_are_rejected(name, train):
    for role in (*d0.ROLES[1:], "pretrain", None):
        with pytest.raises(ValueError):
            FITS[name](train, role)
    bad = [train[:, :63], train[0], train.astype(complex), train.astype(str), train > 0,
           np.where(train > 3.0, np.nan, train), np.full((4, 64), np.inf)]
    for rows in [*bad, train[:1]]:
        with pytest.raises(ValueError):
            FITS[name](rows)
    encoder = FITS[name](train)
    for rows in bad:
        with pytest.raises(ValueError):
            encoder.transform(rows)


def test_invalid_settings_are_rejected(train):
    def masked(dim=4, ridge=RIDGE, groups=d0.GROUPS):
        return c0.fit_masked_ridge(train, d0.PRETRAIN, dim, ridge=ridge, groups=groups)

    rest = d0.GROUPS[1:]
    calls = [lambda: FITS["pca4"](train).forecast(train)]
    for dim in (0, 3, 64, 4.0, True, "4", None):
        calls += [lambda dim=dim: masked(dim=dim),
                  lambda dim=dim: c0.fit_pca(train, d0.PRETRAIN, dim)]
    calls += [lambda ridge=ridge: masked(ridge=ridge)
              for ridge in (0.0, -1.0, float("nan"), float("inf"), True, "1", None)]
    calls += [lambda groups=groups: masked(groups=groups)
              for groups in (None, rest, ((), *rest), ((8,), *rest), ((64,), *rest),
                             ((-1,), *rest), ((0.0,), *rest), (0, *rest))]
    for call in calls:
        with pytest.raises(ValueError):
            call()

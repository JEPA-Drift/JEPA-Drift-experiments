import numpy as np
import pytest

from experiments.pca_ia_financial_risk import financial_scenarios, financial_scorer, portable_draw, SOURCES
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _checked_adapter, evaluate, pca_scores
from experiments.pca_ia_risk_transport import FLOOR, MASKS, fit_geometry, predictable_scale, transport_scorer


def _fit(seed=5, p=4):
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    _, basis, variance = fit_geometry(rng.normal(size=(200, p)) @ rng.normal(size=(p, p)))
    return rng, basis, variance


def test_scores_are_prefix_causal_and_independent_across_paths():
    rng, basis, variance = _fit()
    paths = rng.normal(size=(3, 40, 4)) * np.sqrt(variance.max())
    score = transport_scorer(basis, variance)
    out = score(paths)
    assert set(out) == {*MASKS, *(f"{n}_{m}" for n in ("EWMA", "HUBER") for m in MASKS)}
    changed = paths.copy()
    changed[:, 20:] = 5 + 3 * paths[::-1, 20:]
    later, prefix, alone = score(changed), score(paths[:, :20]), score(paths[1:2])
    for arm, w in out.items():
        assert w.shape == (3, 40) and np.isfinite(w).all()
        np.testing.assert_allclose(later[arm][:, :20], w[:, :20])
        np.testing.assert_allclose(prefix[arm], w[:, :20])
        np.testing.assert_allclose(alone[arm], w[1:2])
    for arm, w in pca_scores(paths, basis, variance).items():
        np.testing.assert_array_equal(out[arm], w)
    _checked_adapter(score, rng.normal(size=(2, LENGTH, 4)) * np.sqrt(variance.max()))


def test_predictable_scale_anchor_adaptation_floor_and_failures():
    signs = np.where(np.arange(1500) % 2, -1.0, 1.0)
    y, u = predictable_scale(2.0 * np.broadcast_to(signs[None, :, None], (2, 1500, 3)))
    np.testing.assert_allclose(u[:, 0], 1.0)
    np.testing.assert_allclose(y[:, 0], 2.0)
    np.testing.assert_allclose(np.abs(y[:, -1]), 1.0, rtol=1e-5)
    quiet = np.zeros((1, 1000, 3))
    quiet[0, -1, 0] = 1.0
    y, u = predictable_scale(quiet)
    np.testing.assert_array_equal(u, predictable_scale(np.zeros_like(quiet))[1])
    assert (u[:, -1] == FLOOR).all() and y[0, -1, 0] == pytest.approx(FLOOR ** -0.5)
    rng, basis, variance = _fit()
    with pytest.raises(ValueError, match="singular"):
        fit_geometry(np.c_[rng.normal(size=(50, 3)), np.ones(50)])
    with pytest.raises(ValueError, match="FIT geometry"):
        transport_scorer(basis, np.r_[variance[:3], 0.0])
    with pytest.raises(ValueError, match="channel count"):
        transport_scorer(basis, variance)(np.zeros((2, 10, 3)))


def test_strict_quiet_risk_and_portable_paired_path_contract():
    fit = np.random.default_rng(np.random.SeedSequence(19)).normal(size=(80, 4))
    center, basis, variance = fit_geometry(fit)
    draw = portable_draw(SOURCES[1], fit - center, basis, variance)
    base = draw("ALT", 2)
    np.testing.assert_array_equal(draw("ALT", 1)[0], base[0])
    assert not np.array_equal(draw("CAL", 1)[0], base[0])
    correlation = list(financial_scenarios(base, basis, variance))[-1]
    assert correlation[0] == "TARGET_CORRELATION"
    np.testing.assert_array_equal(correlation[-1][0, :, :ONSET - 1], base[:, :ONSET - 1])
    score = financial_scorer(basis, variance)
    _checked_adapter(score, base)

    def tied(role, n):
        assert role in ("CAL", "HOLD")
        return np.zeros((n, LENGTH, 4))

    report = evaluate("TIED", tied, lambda x: {"FULL": x[:, :, 0]}, basis, variance, 20, 2, 0, strict=True)
    assert (report.iloc[0].cal_ties, report.iloc[0].hold_ties, report.iloc[0].hold_hits) == (20, 2, 0)

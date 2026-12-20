import numpy as np

from experiments.pca_ia_financial_risk import financial_scorer
from experiments.task_robust_covariance_bank import (
    CORRELATION, LOCATION, MATCH_CORRELATION, MATCH_SCALE, MOMENTS, ONSET, SCALE,
    component_scorer, global_volatility_break,
)


def test_split_covariance_channels_preserve_history_and_causal_prefix():
    rng = np.random.default_rng(np.random.SeedSequence(6255))
    values = rng.standard_t(7, size=(2, 60, 4))
    changed = values.copy()
    changed[:, 42:, -1] *= 12
    score = component_scorer(np.eye(4), np.ones(4))
    original, altered = score(values), score(changed)
    historical = financial_scorer(np.eye(4), np.ones(4))(values)
    for name in (LOCATION, MOMENTS):
        np.testing.assert_array_equal(original[name], historical[name])
    for name in (SCALE, CORRELATION):
        assert original[name].shape == (2, 60) and np.isfinite(original[name]).all()
        np.testing.assert_array_equal(original[name][:, :42], altered[name][:, :42])
    matched = component_scorer(np.eye(4), np.ones(4), matched_prior=True)(values)
    np.testing.assert_array_equal(matched[MOMENTS], original[MOMENTS])
    assert not np.array_equal(matched[MATCH_CORRELATION], original[CORRELATION])
    assert np.isfinite(matched[MATCH_SCALE]).all()


def test_global_volatility_break_preserves_correlations_and_history():
    rng = np.random.default_rng(np.random.SeedSequence(6264))
    original = rng.normal(size=(1, ONSET + 32, 4))
    raw = original.copy()
    changed = global_volatility_break(raw)
    np.testing.assert_array_equal(raw, original)
    np.testing.assert_array_equal(changed[:, :ONSET - 1], original[:, :ONSET - 1])
    after = original[0, ONSET - 1:]
    np.testing.assert_allclose(np.cov(changed[0, ONSET - 1:].T), 1.5 * np.cov(after.T))

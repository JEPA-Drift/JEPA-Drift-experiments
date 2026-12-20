import numpy as np
import pytest

from experiments.pca_ia_financial_risk import SOURCES, _stationary_fit, portable_draw
from experiments.pca_ia_matched_transfer import _checked_adapter
from experiments.pca_ia_robust_next import JointNormalizer, financial_joint_normalizer
from experiments.pca_ia_risk_transport import fit_geometry


def test_joint_uses_per_path_maxima_and_allows_burn():
    paths = np.array([[0, 1, 0, 0], [0, 9, 0, 0]], dtype=float)[..., None]

    def scorer(x):
        return {"A": np.where(x[..., 0] == 0, -np.inf, x[..., 0])}

    normalizer = JointNormalizer.fit(scorer, paths)
    assert normalizer.scales["A"] == pytest.approx(8.6)
    np.testing.assert_allclose(normalizer.score(scorer, paths)["JOINT"], scorer(paths)["A"] / 8.6)
    with pytest.raises(ValueError):
        JointNormalizer.fit(scorer, np.zeros_like(paths))
    with pytest.raises(ValueError):
        JointNormalizer.fit(lambda x: {"A": x[:, 0]}, paths)


def test_financial_bank_preserves_historical_stream_and_is_causal():
    fit = np.random.default_rng(np.random.SeedSequence(19)).normal(size=(80, 4))
    center, basis, variance = fit_geometry(fit)
    source = SOURCES[1]
    legacy = portable_draw(source, fit - center, basis, variance)
    campaign = portable_draw(source, fit - center, basis, variance, namespace=20261220)
    for role_id, role in enumerate(("CAL", "HOLD", "ALT")):
        rng = np.random.default_rng(np.random.SeedSequence(20261219, spawn_key=(1, role_id, 0)))
        np.testing.assert_array_equal(legacy(role, 1)[0], _stationary_fit(fit - center, rng))
        assert not np.array_equal(campaign(role, 1), legacy(role, 1))
        assert not np.array_equal(campaign(role, 1), campaign("NORM", 1))
    joint, scorer = financial_joint_normalizer(basis, variance, campaign, 4)
    assert set(joint.scales) == {"HUBER_FULL", "STATIC_TAIL_MOMENTS"}
    paths = campaign("HOLD", 2)
    out = _checked_adapter(lambda x: joint.score(scorer, x), paths)
    for arm, scores in scorer(paths).items():
        np.testing.assert_array_equal(out[arm], scores)

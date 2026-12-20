import numpy as np

from experiments.pca_ia_l4_location_transfer import BURN, location_scores
from experiments.pca_ia_matched_transfer import LENGTH, _checked_adapter


def test_pinned_location_scores_share_clock_and_use_only_prefix():
    rng = np.random.default_rng(np.random.SeedSequence(11))
    x = rng.standard_t(5, size=(3, LENGTH, 4))
    scores = _checked_adapter(lambda a: location_scores(a, np.eye(4), np.ones(4)), x)
    assert set(scores) == {"HUBER_FULL", "L4_SIGN", "L4_SOFT_ADAPTIVE"}
    for values in scores.values():
        assert np.isneginf(values[:, :BURN]).all()
        assert np.isfinite(values[:, BURN:]).all()

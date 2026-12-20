import numpy as np

from experiments.pca_ia_l4_direction_transfer import BURN, SWITCH, directional_scores, scale_readings
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _checked_adapter


def test_directions_share_causal_support_and_only_postswitch_axes_change():
    rng = np.random.default_rng(np.random.SeedSequence(85))
    paths = rng.normal(size=(3, LENGTH, 4))
    strata = scale_readings(paths)
    switched = strata["SCALE_SWITCH"]
    np.testing.assert_array_equal(paths[:, :ONSET - 1], switched[:, :ONSET - 1])
    np.testing.assert_array_equal(paths[:, ONSET - 1:] * SWITCH, switched[:, ONSET - 1:])
    scores = _checked_adapter(directional_scores, paths)
    for values in scores.values():
        assert np.isneginf(values[:, :BURN]).all()
        assert np.isfinite(values[:, BURN:]).all()
    assert not np.array_equal(scores["FULL_HALF_PAST_HALF"], scores["FULL_HALF_STANDARDIZED_PAST_HALF"])

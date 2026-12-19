from types import SimpleNamespace

import numpy as np

from experiments.pca_ia_continuous import ScoredStream
from experiments.pca_ia_pamap2_coverage import _features, bin_samples, common_support, feature_bins
from experiments.pca_ia_real_next import feature_segments


def test_pamap2_grid_missing_floor_and_causal_prefix():
    t = np.r_[np.arange(60), np.arange(90, 130)] / 100
    x = np.repeat(np.arange(100.0)[:, None], 27, axis=1)
    x[4:8, 0] = np.nan
    x[24:29, 0] = np.nan
    raw = list(bin_samples(t, x))
    historical = list(feature_segments(SimpleNamespace(values=x, timestamps=t, rate_hz=100)))
    complete, breaks = _features(raw, np.arange(27), 1)
    assert len(complete) == len(historical) == 2 and breaks == [2]
    for actual, expected in zip(complete, historical):
        np.testing.assert_array_equal(actual[0], expected[0])
        np.testing.assert_array_equal(actual[1], expected[1])
    means, counts, valid = feature_bins(raw[0][1], np.arange(9), 0.8)
    np.testing.assert_array_equal(counts[:, 0], [16, 15, 20])
    np.testing.assert_array_equal(valid, [True, False, True])
    assert means[0, 0] == np.nanmean(x[:20, 0])
    changed = x.copy()
    changed[20:] += 1e4
    altered = list(bin_samples(t, changed))
    new, _, _ = feature_bins(altered[0][1], np.arange(9), 0.8)
    np.testing.assert_array_equal(means[0], new[0])
    np.testing.assert_array_equal(raw[1][0], [1.09, 1.29])


def test_shared_support_same_runs_and_unchanged_scores():
    t = np.arange(6.0)
    a = ScoredStream(t, t, np.array([True, True, True, False, True, True]), np.zeros(6), np.arange(6))
    b = ScoredStream(t, 2 * t, np.array([False, True, True, True, True, True]), np.zeros(6), np.arange(6))
    result = common_support({"a": a, "b": b}, 1)
    for key, scale in (("a", 1), ("b", 2)):
        np.testing.assert_array_equal(result[key].times, [1, 2, 4, 5])
        np.testing.assert_array_equal(result[key].score, np.array([1, 2, 4, 5]) * scale)
        np.testing.assert_array_equal(result[key].run, [0, 0, 1, 1])
        np.testing.assert_array_equal(result[key].offset, [0, 1, 0, 1])

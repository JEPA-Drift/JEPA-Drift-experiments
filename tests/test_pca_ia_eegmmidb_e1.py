import numpy as np
import pytest

from experiments.pca_ia_eegmmidb_e1 import post_prefix_scores, subject_maximum


def test_subject_max_uses_five_complete_blocks_and_keeps_unsupported_subjects_missing():
    maxima = np.array([200, 1, 2, 3, 4, 5, 100])
    support = np.array([3, 4, 4, 4, 4, 4, 4])
    assert subject_maximum(maxima, support) == 5
    assert np.isnan(subject_maximum(maxima[:5], support[:5]))


def test_e1_common_prefix_exclusion_and_no_future_feature_dependence():
    times = np.arange(159, 9_600, 80) / 160
    x = np.random.default_rng(np.random.SeedSequence(83)).normal(size=(len(times), 4))
    changed = x.copy()
    changed[70:] += 25
    frame = np.zeros(4), np.ones(4), np.eye(4)
    first, later = (dict(post_prefix_scores(times, values, frame)) for values in (x, changed))
    for key, stream in first.items():
        assert stream.times[0] == pytest.approx(3279 / 160)
        np.testing.assert_array_equal(stream.supported, first["FIT_FROZEN"].supported)
        before = stream.times < times[70]
        np.testing.assert_array_equal(stream.score[before], later[key].score[before])

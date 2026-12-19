from zipfile import ZipFile

import numpy as np
import pytest

from experiments.pca_ia_real_next import alarm_times, feature_segments, match_events, score_epochs
from experiments.pca_ia_recordings import HAPT_SPLITS, PAMAP2_SPLITS, iter_hapt


def test_hapt_archive(tmp_path):
    collection = tmp_path / "source.zip"
    with ZipFile(collection, "w") as archive:
        for sensor in ("acc", "gyro"):
            archive.writestr(f"RawData/{sensor}_exp01_user01.txt", "1 2 3\n" * 20)
        archive.writestr("RawData/labels.txt", "1 1 7 11 12\n")
    (record,) = iter_hapt(collection, "FIT")
    assert record.values.shape == (20, 6)
    assert not list(iter_hapt(collection, "EVAL"))
    np.testing.assert_array_equal(record.intervals, [[7, 11, 13]])
    (t, x), = feature_segments(record)
    np.testing.assert_allclose(t, [0.18, 0.38])
    assert t[0] < record.timestamps[11] < t[1]
    np.testing.assert_array_equal(x[0], [1, 2, 3, 1, 2, 3])
    for splits, expected in ((HAPT_SPLITS, 30), (PAMAP2_SPLITS, 9)):
        subjects = [s for subjects in splits.values() for s in subjects]
        assert len(set(subjects)) == len(subjects) == expected


def test_alarm_denominators_and_matching():
    t = np.arange(10)
    alarms = alarm_times(t, np.array([4, 4, 0, 0, 4, 4, 0, 4, 0, 4]), 3)
    np.testing.assert_array_equal(alarms, [0, 4, 7, 9])
    assert match_events([3, 4, 6], alarms, 2) == [1, 1]


def test_scores_prefix_invariance_and_nonfinite_rejection():
    rng = np.random.default_rng(np.random.SeedSequence(13))
    y = rng.normal(size=(1, 50, 6))
    a = score_epochs(y, (2, 4))
    b = score_epochs(y[:, :31], (2, 4))
    assert a.keys() == b.keys()
    for arm in a:
        np.testing.assert_allclose(a[arm][:, :31], b[arm])
    y[0, 0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        score_epochs(y, (2, 4))

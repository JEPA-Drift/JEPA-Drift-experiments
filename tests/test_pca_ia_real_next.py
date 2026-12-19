from zipfile import ZipFile

import numpy as np
import pytest

from experiments.pca_ia_real_next import alarm_times, feature_segments, match_events, score_epochs, topd_masks
from experiments.pca_ia_recordings import (
    HAI_CHANNELS, HAI_FILES, HAPT_SPLITS, PAMAP2_SPLITS, iter_hai, iter_hapt, iter_pamap2,
)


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
    assert match_events([3, 4, 6], alarms, 2) == ([1, 1], 0, 0)
    assert match_events([3], [0, 2, 4, 5, 6], 2) == ([1], 1, 1)


def test_pamap2_axes_and_missing_gap(tmp_path):
    collection = tmp_path / "source.zip"
    x = np.tile(np.arange(54, dtype=float), (65, 1))
    x[:, 0] = np.arange(len(x)) / 100
    x[:, 1] = 4
    x[20, 4] = np.nan
    with ZipFile(collection, "w") as archive:
        archive.writestr("PAMAP2_Dataset/Protocol/subject101.dat",
                         "\n".join(" ".join(map(str, row)) for row in x))
    (record,) = iter_pamap2(collection, "FIT")
    assert record.values.shape == (65, 27)
    np.testing.assert_array_equal(record.values[0, :9], [4, 5, 6, 10, 11, 12, 13, 14, 15])
    assert np.isnan(record.values[20, 0])
    segments = [t for t, _ in feature_segments(record)]
    np.testing.assert_allclose(np.concatenate(segments), [0.19, 0.59])
    assert len(segments) == 2


def test_hai_excludes_annotation_from_readouts(tmp_path):
    names = HAI_FILES["EVAL"]
    header = ",".join(("timestamp", "Attack", *HAI_CHANNELS))
    body = "\n".join(f"2022-01-01 01:00:0{i},{int(i == 1)}," + ",".join(["0.5"] * len(HAI_CHANNELS))
                     for i in range(3))
    for name in names:
        (tmp_path / f"{name}.csv").write_text(f"{header}\n{body}\n")
    records = list(iter_hai(tmp_path, "EVAL"))
    assert [r.unit_id for r in records] == list(names)
    np.testing.assert_array_equal(records[0].intervals, [[0, 0, 1], [1, 1, 2], [0, 2, 3]])
    np.testing.assert_array_equal(records[0].values, np.full((3, len(HAI_CHANNELS)), 0.5))


@pytest.mark.parametrize("reader", [iter_hapt, iter_pamap2, iter_hai])
def test_unknown_role_is_rejected_before_reading(tmp_path, reader):
    with pytest.raises(ValueError, match="unknown split role"):
        list(reader(tmp_path / "absent", "TEST"))


def test_scores_prefix_invariance_and_nonfinite_rejection():
    rng = np.random.default_rng(np.random.SeedSequence(13))
    y = rng.normal(size=(1, 50, 6))
    a, _ = score_epochs(y, (2, 4))
    b, _ = score_epochs(y[:, :31], (2, 4))
    assert a.keys() == b.keys()
    for arm in a:
        np.testing.assert_allclose(a[arm][:, :31], b[arm])
    y[0, 0, 0] = np.nan
    with pytest.raises(ValueError, match="finite"):
        score_epochs(y, (2, 4))


def test_fixed_cardinality_uses_only_previous_rows():
    y = np.array([[[0.0, 0.0, -4.0], [0.0, 20.0, 0.0], [0.0, 0.0, 0.0]]])
    masks = topd_masks(y, 2, 1)
    np.testing.assert_array_equal(masks[0], [[1, 1, 0], [1, 0, 1], [1, 1, 0]])
    np.testing.assert_array_equal(topd_masks(y[:, :2], 2, 1), masks[:, :2])

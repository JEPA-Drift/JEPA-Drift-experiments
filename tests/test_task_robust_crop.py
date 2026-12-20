from io import BytesIO
from zipfile import ZipFile

import numpy as np

from experiments.pca_ia_pamap2_coverage import common_support
from experiments.task_robust_crop import average_lag_weights, crop_distance, match_covariance_spectrum, score_segments
from experiments.task_robust_geometry import centered_distance, distance_correlation, radial_squared
from experiments.task_robust_mhealth import MOTION_ACC, iter_mhealth, mhealth_annotations


def test_geometry_decomposes_adjacent_crops():
    z = np.array([[1., 0.], [2., 0.], [0., 2.], [0., 3.]])
    radial = radial_squared(z, 1)
    unit_z = z / np.linalg.norm(z, axis=1, keepdims=True)
    angular = np.linalg.norm(z[1:], axis=1) * np.linalg.norm(z[:-1], axis=1)
    angular *= np.square(np.diff(unit_z, axis=0)).sum(axis=1)
    np.testing.assert_array_equal(radial + angular, np.square(np.diff(z, axis=0)).sum(axis=1))
    np.testing.assert_array_equal(radial[:2], radial_squared(z[:3], 1))
    d = centered_distance(radial)
    np.testing.assert_allclose(distance_correlation(d, centered_distance(3 * radial + 1)), 1.)


def test_spectrum_match_keeps_the_source_mean_and_principal_axes():
    source = np.array([[1., 1.], [1., 3.], [4., 1.], [4., 3.], [5., 5.]])
    target = np.array([[1., 3.], [3., 1.], [-1., 0.], [4., 2.], [0., 0.]])
    mapping, offset = match_covariance_spectrum(source, target)
    matched = source @ mapping + offset
    np.testing.assert_allclose(matched.mean(axis=0), source.mean(axis=0))
    _, axes = np.linalg.eigh(np.cov(source, rowvar=False))
    variance = np.linalg.eigvalsh(np.cov(target, rowvar=False))
    np.testing.assert_allclose(axes.T @ np.cov(matched, rowvar=False) @ axes, np.diag(variance), atol=1e-12)


def test_uniform_lags_preserve_constant_crops_and_ignore_lag_order():
    weights = np.arange(24, dtype=float).reshape(8, 3)
    uniform = average_lag_weights(weights, 4)
    constant = np.tile([2., 1.], 4)
    np.testing.assert_array_equal(constant @ weights, constant @ uniform)
    crop = np.arange(8).reshape(4, 2)
    np.testing.assert_array_equal(crop.ravel() @ uniform, crop[::-1].ravel() @ uniform)


def test_crop_prefix_clock_and_gap():
    times = np.arange(6) * .2
    coordinates = np.arange(10, dtype=float).reshape(5, 2)
    prefix = crop_distance([(times[:5], coordinates[:4])], 2, False)
    raw = crop_distance([(times, coordinates), (times + 3, coordinates)], 2, False)
    sphere = crop_distance([(times, coordinates), (times + 3, coordinates)], 2, True)
    np.testing.assert_array_equal(prefix.score, raw.score[:5])
    np.testing.assert_array_equal(raw.times[raw.supported], np.r_[times[3:], times[3:] + 3])
    np.testing.assert_array_equal(raw.supported, sphere.supported)
    np.testing.assert_array_equal(raw.score[raw.supported], np.full(6, 32.))
    weighted = crop_distance([(times, coordinates), (times + 3, coordinates)], 2, False, weights=[2., -.25])
    weighted_prefix = crop_distance([(times[:5], coordinates[:4])], 2, False, weights=[2., -.25])
    np.testing.assert_array_equal(weighted_prefix.score, weighted.score[:5])
    np.testing.assert_array_equal(weighted.supported, raw.supported)
    np.testing.assert_array_equal(weighted.score[weighted.supported], np.full(6, 28.))


def test_common_support_preserves_policy_with_no_valid_input():
    times = np.arange(6) * .2
    native = crop_distance([(times, np.arange(10, dtype=float).reshape(5, 2))], 2, False)
    transforms = (np.zeros(2), np.ones(2), {"RAW_HEAD_MEAN": np.eye(2)}, {})
    absent = score_segments([], 2, transforms)["RAW_HEAD_MEAN", "EUCLIDEAN"]
    shared = common_support({"COMPLETE": native, "REDUCED": absent}, .2)
    assert set(shared) == {"COMPLETE", "REDUCED"}
    assert all(not len(s.times) for s in shared.values())


def test_mhealth_retains_unlabeled_clock_and_start_types(tmp_path):
    rows = np.zeros((151, 24))
    rows[:, :23] = np.arange(23)
    rows[25:140, -1] = 4
    rows[140:, -1] = 5
    body = BytesIO()
    np.savetxt(body, rows)
    archive = tmp_path / "sample.zip"
    with ZipFile(archive, "w") as zipped:
        zipped.writestr("MHEALTHDATASET/mHealth_subject4.log", body.getvalue())
    record, = iter_mhealth(archive, "DEV")
    motion, = iter_mhealth(archive, "DEV", motion=True)
    np.testing.assert_array_equal(record.values[0], [0, 1, 2, 5, 6, 7, 14, 15, 16])
    np.testing.assert_array_equal(motion.values[0], [0, 1, 2, *range(5, 23)])
    np.testing.assert_array_equal(motion.values[:, MOTION_ACC], record.values)
    np.testing.assert_array_equal(motion.timestamps, record.timestamps)
    np.testing.assert_array_equal(motion.intervals, record.intervals)
    np.testing.assert_array_equal(record.timestamps, np.arange(151) / 50)
    starts, direct, quiet = mhealth_annotations(record)
    np.testing.assert_array_equal(starts, [25 / 50, 140 / 50])
    np.testing.assert_array_equal(direct, [False, True])
    np.testing.assert_array_equal(quiet, [[75 / 50, 89 / 50]])

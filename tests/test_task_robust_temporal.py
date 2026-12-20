import numpy as np

from experiments.task_robust_temporal import crop_triplets, fit_temporal


def test_temporal_map_uses_same_run_triplets_and_finite_rank():
    rng = np.random.default_rng(np.random.SeedSequence(147))
    left = rng.normal(size=(27, 3))
    right = rng.normal(size=(41, 3)) + 12
    alone = list(crop_triplets([left], 3))
    split = list(crop_triplets([left, right], 3))
    np.testing.assert_array_equal(alone[0][0], split[0][0])
    np.testing.assert_array_equal(alone[0][1], split[0][1])
    np.testing.assert_array_equal(split[0][1][0, 0], left[3:6].ravel())
    np.testing.assert_array_equal(split[0][1][0, 1], left[12:15].ravel())
    center, maps, count, ridge = fit_temporal([left, right], 3, 4)
    assert center.shape == (9,) and count == 40 and ridge > 0
    assert all(v.shape == (9, 4) and np.isfinite(v).all() for v in maps.values())


def test_sfa_selects_the_slow_direction_at_fixed_projected_scale():
    clock = np.arange(120)
    values = np.column_stack((np.sin(clock / 14), 3 * (-1.)**clock))
    _, maps, _, _ = fit_temporal([values], 1, 1, include_sfa=True)
    sfa = np.diff(values @ maps["SFA_RIDGE"], axis=0)
    lag_pca = np.diff(values @ maps["LAG_PCA"], axis=0)
    assert np.square(sfa).mean() < .01 * np.square(lag_pca).mean()

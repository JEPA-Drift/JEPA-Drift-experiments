import numpy as np
import pytest

import experiments.pca_ia_extension_f10a as f10a
from experiments.pca_ia_extension_f10a import (
    DEV_ROLE, NAMESPACE, POLICIES, STRESS, freeze_weights, measure_v32, measured_scores, pilot, window_variance,
)
from experiments.pca_ia_financial_risk import SOURCES, portable_draw
from experiments.pca_ia_l4_prefix_centering import (
    PREFIX, SCORES, SHRINK_BOUND, SHRINK_WEIGHT, STRATA, centering_scores, prefix_coordinates,
)
from experiments.pca_ia_matched_transfer import LENGTH, ONSET
from experiments.pca_ia_risk_transport import fit_geometry

ARMS = {f"{score}_{policy}" for score in SCORES for policy in POLICIES}
COUNTS, N_DEV = (32, 6, 3), 8
FIT = np.random.default_rng(np.random.SeedSequence(23)).normal(size=(80, 4))


def _paths(seed):
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    basis, _ = np.linalg.qr(rng.normal(size=(4, 4)))
    variance = np.array([4., 2., 1., .5])
    return rng.standard_t(5, size=(3, LENGTH, 4)) + .12 * np.sqrt(variance[-1]) * basis[:, -1], basis, variance


@pytest.fixture(scope="module")
def run():
    events, real = [], (f10a.portable_draw, f10a.measure_v32, f10a.freeze_weights)

    def draw(*args, **kwargs):
        inner = real[0](*args, **kwargs)
        return lambda role, n: events.append(role) or inner(role, n)

    def measure(*args):
        return events.append("MEASURED") or real[1](*args)

    def freeze(v32):
        return events.append("FROZEN") or real[2](v32)

    with pytest.MonkeyPatch.context() as patch:
        for name, fake in (("portable_draw", draw), ("measure_v32", measure), ("freeze_weights", freeze)):
            patch.setattr(f10a, name, fake)
        out = pilot(SOURCES[1], FIT, COUNTS, N_DEV)
    return (*out, events)


def test_v32_is_measured_once_on_the_dev_draw_and_equals_the_sliding_32_day_mean_variance(run):
    _, _, _, measurement, events = run
    assert events.count(DEV_ROLE) == events.count("MEASURED") == 1 and DEV_ROLE not in ("CAL", "HOLD", "ALT")
    center, basis, variance = fit_geometry(FIT)
    dev = portable_draw(SOURCES[1], FIT - center, basis, variance, namespace=NAMESPACE)(DEV_ROLE, N_DEV)
    z = (dev @ basis[:, -1]) / np.sqrt(variance[-1])
    means = np.stack([z[:, t:t + PREFIX].mean(axis=1) for t in range(LENGTH - PREFIX + 1)], axis=1)
    assert measurement["v32"] > 0 and measurement["v32"] == pytest.approx(means.var(), rel=1e-12)
    assert measurement["misspecification_ratio"] == pytest.approx(PREFIX * measurement["v32"], rel=1e-14)
    signs = np.repeat([[.5], [-.5]], 40, axis=1)
    assert window_variance(signs) == .25 and window_variance(np.arange(40.)[None]) == pytest.approx(80 / 12, rel=1e-12)
    paths = np.stack([np.full((2, 40), 7.), np.zeros((2, 40)), np.zeros((2, 40)), signs], axis=-1)
    assert measure_v32(paths, np.eye(4), np.array([3., 2., 1.5, 1.])) == .25
    pytest.raises(ValueError, measure_v32, np.zeros((2, 40, 4)), np.eye(4), np.ones(4))


def test_measured_weight_is_exact_below_f8_beyond_iid_and_frozen_before_the_first_cal_path(run):
    b2 = SHRINK_BOUND * SHRINK_BOUND
    for v32 in (1 / PREFIX, 2 / PREFIX, .5):
        weights = freeze_weights(v32)
        assert dict(weights) == {"FIXED": 0., "SHRUNK_F8": SHRINK_WEIGHT, "SHRUNK_MEASURED": b2 / (b2 + v32)}
        with pytest.raises(TypeError):
            weights["SHRUNK_MEASURED"] = SHRINK_WEIGHT
    assert freeze_weights(1 / PREFIX)["SHRUNK_MEASURED"] == pytest.approx(SHRINK_WEIGHT, rel=1e-14)
    assert freeze_weights(2 / PREFIX)["SHRUNK_MEASURED"] < SHRINK_WEIGHT
    rows, cuts, _, measurement, events = run
    assert events[:4] == [DEV_ROLE, "MEASURED", "FROZEN", "CAL"] and events.count("FROZEN") == 1
    w = b2 / (b2 + measurement["v32"])
    assert (measurement["shrink_weight_measured"], measurement["shrink_weight_f8"]) == (w, SHRINK_WEIGHT)
    assert (w < SHRINK_WEIGHT) == (measurement["v32"] > 1 / PREFIX)
    pairs = {("FIXED", 0.), ("SHRUNK_F8", SHRINK_WEIGHT), ("SHRUNK_MEASURED", w)}
    assert all(set(zip(frame.centering, frame.weight)) == pairs for frame in (rows, cuts))


def test_shrunk_f8_reproduces_the_f8_score_exactly_on_identical_paths():
    paths, basis, variance = _paths(43)
    ours, estimate = measured_scores(paths, basis, variance, freeze_weights(.07))
    f8 = centering_scores(paths, basis, variance, ("FIXED", "SHRUNK"))
    np.testing.assert_array_equal(estimate, prefix_coordinates(paths, basis, variance, ("SHRUNK",))[1])
    assert set(ours) == ARMS
    for score in SCORES:
        np.testing.assert_array_equal(ours[f"{score}_SHRUNK_F8"], f8[f"{score}_SHRUNK"])
        np.testing.assert_array_equal(ours[f"{score}_FIXED"], f8[f"{score}_FIXED"])
        assert not np.array_equal(ours[f"{score}_SHRUNK_MEASURED"], f8[f"{score}_SHRUNK"])


@pytest.mark.parametrize("row", [PREFIX, ONSET + 16])
def test_six_arms_share_denominators_and_rows_after_day_32_leave_earlier_scores_unchanged(run, row):
    rows, cuts, errors, _, _ = run
    assert set(cuts.arm) == ARMS and len(cuts) == 6 and cuts.rank_k.nunique() == 1 and cuts.n_cal.eq(32).all()
    for _, group in rows.groupby(["role", "nuisance"]):
        assert set(group.arm) == ARMS and len(group) == 6 and group.n_paths.nunique() == group.n_base.nunique() == 1
    assert rows.loc[rows.role.eq("ALT") & rows.arm.eq("HUBER_FULL_FIXED"), "loss_diff_vs_huber_fixed"].eq(0).all()
    assert set(rows[rows.role.eq("HOLD")].nuisance) == set(errors.nuisance) == {*STRATA, *STRESS}
    (paths, basis, variance), weights = _paths(47), freeze_weights(.05)
    before, estimate = measured_scores(paths, basis, variance, weights)
    changed = paths.copy()
    changed[:, row] = 1 + 2 * paths[::-1, row]
    after, moved = measured_scores(changed, basis, variance, weights)
    np.testing.assert_array_equal(moved, estimate)
    for arm, values in before.items():
        assert np.isneginf(values[:, :PREFIX]).all() and np.isfinite(values[:, PREFIX:]).all()
        np.testing.assert_array_equal(after[arm][:, :row], values[:, :row])
    assert any(not np.array_equal(after[arm][:, row], values[:, row]) for arm, values in before.items())

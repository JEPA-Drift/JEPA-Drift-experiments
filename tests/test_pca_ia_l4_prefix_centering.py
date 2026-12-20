import numpy as np
import pytest

from experiments.pca_ia_financial_risk import SOURCES
from experiments.pca_ia_l4_location_transfer import BURN, location_scores
from experiments.pca_ia_l4_prefix_centering import (
    BACKGROUNDS, POLICIES, PREFIX, SCORES, STRATA, centering_scores, pilot, prefix_coordinates,
)
from experiments.pca_ia_matched_transfer import LENGTH, ONSET

ARMS = {f"{score}_{policy}" for score in SCORES for policy in POLICIES}


def _geometry(seed):
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    basis, _ = np.linalg.qr(rng.normal(size=(4, 4)))
    return rng, basis, np.array([4., 2., 1., .5])


@pytest.mark.parametrize("row", [BURN, BURN + 45, ONSET + 16])
def test_prefix_correction_is_frozen_before_the_first_scored_row(row):
    rng, basis, variance = _geometry(17)
    paths = rng.standard_t(5, size=(3, LENGTH, 4)) + .3 * np.sqrt(variance[-1]) * basis[:, -1]
    changed = paths.copy()
    changed[:, row] = 1 + 2 * paths[::-1, row]
    _, estimate = prefix_coordinates(paths, basis, variance)
    _, moved = prefix_coordinates(changed, basis, variance)
    assert PREFIX == BURN <= row
    np.testing.assert_array_equal(moved, estimate)
    before, after = centering_scores(paths, basis, variance), centering_scores(changed, basis, variance)
    assert set(before) == set(after) == ARMS
    for arm, values in before.items():
        assert np.isneginf(values[:, :BURN]).all() and np.isfinite(values[:, BURN:]).all()
        np.testing.assert_array_equal(after[arm][:, :row], values[:, :row])
    assert any(not np.array_equal(after[arm][:, row], values[:, row]) for arm, values in before.items())


def test_fixed_policy_reproduces_f5_scores_and_prefix_absorbs_a_constant_last_axis_offset():
    rng, basis, variance = _geometry(19)
    paths = rng.standard_t(5, size=(2, LENGTH, 4))
    scores = centering_scores(paths, basis, variance)
    reference = location_scores(paths, basis, variance, student_transfer=True)
    shifted = centering_scores(paths + .12 * np.sqrt(variance[-1]) * basis[:, -1], basis, variance)
    for score in SCORES:
        np.testing.assert_array_equal(scores[f"{score}_FIXED"], reference[score])
        np.testing.assert_allclose(shifted[f"{score}_PREFIX"], scores[f"{score}_PREFIX"], rtol=1e-9, atol=1e-9)
        assert not np.allclose(shifted[f"{score}_FIXED"], scores[f"{score}_FIXED"])


def test_pilot_calibrates_each_policy_on_the_five_f5_strata_with_shared_copies():
    rng = np.random.default_rng(np.random.SeedSequence(23))
    rows, cuts = pilot(SOURCES[1], rng.normal(size=(80, 4)), (32, 6, 3))
    assert set(cuts.arm) == ARMS and len(cuts) == len(ARMS) and np.isfinite(cuts.threshold).all()
    assert cuts.threshold.eq(cuts[[f"cutoff_{name.lower()}" for name in STRATA]].max(axis=1)).all()
    for role, wanted, n_paths in (("HOLD", STRATA, 6), ("ALT", BACKGROUNDS, 6)):
        block = rows[rows.role.eq(role)]
        assert block.n_paths.eq(n_paths).all()
        assert all(set(group.nuisance) == set(wanted) for _, group in block.groupby("arm"))
        assert set(block.arm) == ARMS
    alt = rows[rows.role.eq("ALT")]
    assert alt.n_signs.eq(2).all() and alt.loc[alt.centering.eq("FIXED"), "loss_diff_vs_fixed"].eq(0).all()

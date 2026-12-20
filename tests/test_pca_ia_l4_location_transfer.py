import numpy as np

from experiments.pca_ia_financial_risk import SOURCES
from experiments.pca_ia_l4_location_transfer import BURN, location_scores, pilot
from experiments.pca_ia_l4_student import student_shift_log_factors
from experiments.pca_ia_matched_transfer import LENGTH, _checked_adapter


def test_pinned_location_scores_share_clock_and_use_only_prefix():
    rng = np.random.default_rng(np.random.SeedSequence(11))
    x = rng.standard_t(5, size=(3, LENGTH, 4))
    scores = _checked_adapter(lambda a: location_scores(a, np.eye(4), np.ones(4)), x)
    assert set(scores) == {"HUBER_FULL", "L4_SIGN", "L4_SOFT_ADAPTIVE"}
    for values in scores.values():
        assert np.isneginf(values[:, :BURN]).all()
        assert np.isfinite(values[:, BURN:]).all()
    enhanced = _checked_adapter(lambda a: location_scores(a, np.eye(4), np.ones(4), student_transfer=True), x)
    assert set(enhanced) == set(scores) | {"L4_STUDENT7"}
    for arm, values in scores.items():
        np.testing.assert_array_equal(enhanced[arm], values)
    assert np.isneginf(enhanced["L4_STUDENT7"][:, :BURN]).all()


def test_student_factor_is_fair_under_reflection_and_finite_for_large_inputs():
    projected = np.array([[[0., -3., .2, 1e150]]])
    plus, minus = np.split(np.exp(student_shift_log_factors(projected)), 2, axis=-1)
    np.testing.assert_allclose(plus + minus, 2., rtol=0., atol=1e-14)
    assert plus[0, 0, 2] > 1. > plus[0, 0, 1]


def test_offset_calibration_adds_both_fixed_signs_on_the_same_cohorts():
    rng = np.random.default_rng(np.random.SeedSequence(13))
    fit = rng.normal(size=(80, 4))
    rows, cuts = pilot(SOURCES[1], fit, 32, 6, 3, offset_calibration=True)
    hold = rows[rows.role.eq("HOLD") & rows.nuisance.str.startswith("CENTER_OFFSET")]
    assert set(hold.nuisance) == {"CENTER_OFFSET_PLUS", "CENTER_OFFSET_MINUS"}
    assert hold.calibrated.eq(hold["mode"].eq("OFFSET_COMPOSITE_CAL")).all()
    risk = hold.pivot(index=["arm", "nuisance"], columns="mode", values="alarm_rate")
    assert risk.OFFSET_COMPOSITE_CAL.le(risk.COMPOSITE_CAL).all()
    threshold = cuts.pivot(index="arm", columns="mode", values="threshold")
    assert threshold.OFFSET_COMPOSITE_CAL.ge(threshold.COMPOSITE_CAL).all()

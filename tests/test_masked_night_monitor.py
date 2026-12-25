import numpy as np
import pytest

from experiments.masked_night_data import (
    CAL, CLEAN, HOLD, NORM, PRE_DEV, PRIVATE_SCALE_X2, TICKS)
from experiments.masked_night_monitor import (
    BANKS, DEAD, INVALID, MEAN_BANK, NONFINITE, OK, SATURATED, SECOND_MOMENT_BANK, Reference,
    alarm_outcomes, calibrate, first_alarms, fit_reference, horizon_risk, score_paths)

BASES = np.arange(19)
RAMP = np.arange(1.0, 20.0)


def _normal(seed, *shape):
    return np.random.default_rng(seed).standard_normal(shape)


def _identity(dim):
    return Reference(np.zeros(dim), np.ones(dim), np.ones(dim, dtype=bool))


def _direct(z, tick):
    dim, mean, second = z.shape[1], [], []
    for width in (16, 32, 64):
        if tick >= 2 * width:
            new, old = z[tick - width:tick], z[tick - 2 * width:tick - width]
            shift = new.mean(axis=0) - old.mean(axis=0)
            spread = (new.T @ new - old.T @ old) / width
            mean.append(width * (shift @ shift) / (2 * dim))
            second.append(width * (spread ** 2).sum() / (2 * dim * (dim + 1)))
    return max(mean), max(second)


def _threshold(clean=RAMP, scaled=RAMP):
    return calibrate({CLEAN: clean, PRIVATE_SCALE_X2: scaled}, BASES, role=CAL, alpha=0.05)


@pytest.mark.parametrize("role", (CAL, HOLD, PRE_DEV, "norm", None))
def test_reference_accepts_norm_role_only(role):
    with pytest.raises(ValueError, match="expected role"):
        fit_reference(_normal(0, 8, 2), role)


@pytest.mark.parametrize("rows", (np.empty((0, 2)), np.ones((1, 2)), np.full((4, 2), np.nan)))
def test_reference_rejects_unusable_rows(rows):
    with pytest.raises(ValueError):
        fit_reference(rows, NORM)


def test_constant_norm_column_is_dropped():
    rows, paths = 3.0 + 2.0 * _normal(1, 256, 3), _normal(2, 2, 140, 3)
    rows[:, 1] = 0.1
    reference = fit_reference(rows, NORM)
    assert reference.active.tolist() == [True, False, True]
    full, status = score_paths(reference, paths)
    kept, _ = score_paths(fit_reference(rows[:, [0, 2]], NORM), paths[:, :, [0, 2]])
    assert status.tolist() == [OK, OK]
    for bank in BANKS:
        np.testing.assert_allclose(full[bank], kept[bank], rtol=1e-9)


def test_fully_constant_norm_yields_no_scores():
    reference = fit_reference(np.full((16, 2), 0.1), NORM)
    scores, status = score_paths(reference, _normal(3, 19, 140, 2))
    assert status.tolist() == [DEAD] * 19
    assert all(np.isnan(scores[bank]).all() for bank in BANKS)
    with pytest.raises(ValueError):
        _threshold(scaled=scores[MEAN_BANK].max(axis=1))


@pytest.mark.parametrize("dim", (1, 3, 64))
def test_scores_match_direct_windows(dim):
    paths = _normal(4, 2, TICKS, dim)
    scores, _ = score_paths(_identity(dim), paths)
    assert all(scores[bank].shape == (2, TICKS) for bank in BANKS)
    for tick in (65, 127, 128, 250, TICKS):
        mean, second = _direct(paths[1], tick)
        assert scores[MEAN_BANK][1, tick - 1] == pytest.approx(mean, rel=1e-9)
        assert scores[SECOND_MOMENT_BANK][1, tick - 1] == pytest.approx(second, rel=1e-9)


def test_window_availability_and_suppression():
    tick = np.arange(1, 201)
    path = (tick > 64) + 0.5 * (-1.0) ** tick
    scores, status = score_paths(_identity(1), path[None, :, None])
    assert status.tolist() == [OK]
    for bank in BANKS:
        assert np.isneginf(scores[bank][0, :64]).all()
        assert np.isfinite(scores[bank][0, 64:]).all()
    assert scores[MEAN_BANK][0, 126] == pytest.approx(1 / 64)
    assert scores[MEAN_BANK][0, 127] == pytest.approx(32.0)


@pytest.mark.parametrize("ticks", (10, 65, 128, 200))
def test_prefix_scores_are_causal(ticks):
    paths = _normal(5, 2, TICKS, 4)
    changed = paths.copy()
    changed[:, ticks:] = 50.0 * _normal(6, 2, TICKS - ticks, 4)
    full, _ = score_paths(_identity(4), paths)
    later, _ = score_paths(_identity(4), changed)
    short, status = score_paths(_identity(4), paths[:, :ticks])
    assert status.tolist() == [OK, OK]
    for bank in BANKS:
        np.testing.assert_allclose(later[bank][:, :ticks], full[bank][:, :ticks], rtol=1e-9)
        np.testing.assert_allclose(short[bank], full[bank][:, :ticks], rtol=1e-9)


def test_twins_score_identically_until_they_differ():
    null = _normal(7, 1, TICKS, 8)
    alt = null.copy()
    first, _ = score_paths(_identity(8), null)
    twin, _ = score_paths(_identity(8), alt)
    alt[:, 125:] += 1.0
    moved, _ = score_paths(_identity(8), alt)
    for bank in BANKS:
        np.testing.assert_array_equal(first[bank], twin[bank])
        np.testing.assert_array_equal(first[bank][:, :125], moved[bank][:, :125])
        assert first[bank][0, 125] != moved[bank][0, 125]


def test_invalid_paths_are_labelled_and_scored_until_failure():
    good = _normal(8, 200, 3)
    missing, frozen = good.copy(), good.copy()
    missing[150, 1], frozen[100:140] = np.nan, good[100]
    batch = np.stack([good, missing, np.ones((200, 3)), frozen, 1e200 * good])
    scores, status = score_paths(_identity(3), batch)
    assert status.tolist() == [OK, NONFINITE, DEAD, SATURATED, NONFINITE]
    alone, _ = score_paths(_identity(3), good[None])
    for bank in BANKS:
        np.testing.assert_array_equal(scores[bank][0], alone[bank][0])
        for row, valid in ((0, 200), (1, 150), (2, 31), (3, 131), (4, 0)):
            np.testing.assert_array_equal(np.isnan(scores[bank][row]), np.arange(200) >= valid)


@pytest.mark.parametrize("factor, label, lag", (
    (np.nan, NONFINITE, 0), (np.inf, NONFINITE, 0), (1e200, NONFINITE, 0), (0.0, SATURATED, 31)))
def test_prefix_scores_ignore_a_poisoned_suffix(factor, label, lag):
    clean = _normal(9, 1, TICKS, 4)
    poisoned = clean.copy()
    poisoned[:, 200:] *= factor
    full, _ = score_paths(_identity(4), clean)
    cut, status = score_paths(_identity(4), poisoned)
    assert status.tolist() == [label]
    for bank in BANKS:
        np.testing.assert_array_equal(cut[bank][:, :200], full[bank][:, :200])
        np.testing.assert_array_equal(np.isnan(cut[bank][0]), np.arange(TICKS) >= 200 + lag)


@pytest.mark.parametrize("shape", ((0, 80, 3), (2, 0, 3), (2, 80, 4), (80, 3)))
def test_unusable_batches_raise(shape):
    with pytest.raises(ValueError):
        score_paths(_identity(3), np.zeros(shape))


def test_composite_boundary_reports_binding_stratum():
    threshold = _threshold(scaled=RAMP + 10.0)
    assert threshold.boundary == 29.0
    assert threshold.binding == (PRIVATE_SCALE_X2,)
    assert threshold.stratum_boundaries == {CLEAN: 19.0, PRIVATE_SCALE_X2: 29.0}
    assert (threshold.rank_level, threshold.n_base) == (0.05, 19)
    assert _threshold().binding == (CLEAN, PRIVATE_SCALE_X2)


def test_calibration_rejects_invalid_cohorts():
    maxima = {CLEAN: RAMP, PRIVATE_SCALE_X2: RAMP}
    short = {stratum: values[:18] for stratum, values in maxima.items()}
    for cohort, bases, role in (
            (maxima, BASES, HOLD), (maxima, np.zeros(19), CAL), ({CLEAN: RAMP}, BASES, CAL),
            (short, BASES[:18], CAL), (short, BASES, CAL),
            ({**maxima, CLEAN: np.ones(19)}, BASES, CAL),
            ({**maxima, CLEAN: np.full(19, -np.inf)}, BASES, CAL)):
        with pytest.raises(ValueError):
            calibrate(cohort, bases, role=role, alpha=0.05)


def test_first_alarm_is_strict_and_keeps_invalid_apart():
    threshold = _threshold()
    scores = np.full((3, TICKS), -np.inf)
    scores[:2, 69] = threshold.boundary
    scores[1, 79] = np.nextafter(threshold.boundary, np.inf)
    scores[2] = np.nan
    assert first_alarms(scores, threshold).tolist() == [-1, 80, INVALID]
    with pytest.raises(ValueError, match="calibrated horizon"):
        first_alarms(np.zeros((1, TICKS + 1)), threshold)


def test_alarm_before_failure_is_kept():
    threshold = _threshold()
    scores = np.full((5, TICKS), -np.inf)
    scores[:4, 79] = threshold.boundary + 1.0
    scores[0, 80:] = scores[1, 79:] = scores[2, 60] = scores[4, 90:] = np.nan
    hits = first_alarms(scores, threshold)
    assert hits.tolist() == [80, INVALID, INVALID, 80, INVALID]
    strata = {CLEAN: hits[[0, 3]], PRIVATE_SCALE_X2: hits[[0, 1]]}
    report = horizon_risk(strata, np.arange(2), role=HOLD)
    assert [report[stratum]["risk"] for stratum in (CLEAN, PRIVATE_SCALE_X2)] == [1.0, None]


def test_scored_alarm_survives_later_failure():
    shifted = _normal(10, 1, TICKS, 4)
    shifted[:, 125:] += 5.0
    failed = shifted.copy()
    failed[:, 200:] = np.nan
    scores, status = score_paths(_identity(4), np.concatenate([shifted, failed]))
    assert status.tolist() == [OK, NONFINITE]
    for bank in BANKS:
        hits = first_alarms(scores[bank], _threshold())
        assert hits[0] == hits[1] and 126 <= hits[0] <= 200
        with pytest.raises(ValueError):
            _threshold(clean=np.append(RAMP[:18], scores[bank][1].max()))


def test_event_endpoints_delay_and_loss():
    outcome = alarm_outcomes(np.array([125, 126, 250, 251, -1, INVALID]))
    groups = ("prealarm", "useful", "useful", "late", "no_alarm", "invalid")
    for i, group in enumerate(groups):
        assert [name for name in set(groups) if outcome[name][i]] == [group]
    nan = np.nan
    np.testing.assert_array_equal(outcome["delay"], [nan, 1, 125, nan, nan, nan])
    np.testing.assert_array_equal(outcome["loss"], [125, 1, 125, 125, 125, nan])
    with pytest.raises(ValueError, match="at least 250"):
        alarm_outcomes(np.array([-1]), ticks=249)


def test_hold_risk_is_per_stratum_and_withheld_when_invalid():
    clean, scaled = np.array([-1, 130, -1, -1]), np.array([70, 80, -1, -1])
    report = horizon_risk({CLEAN: clean, PRIVATE_SCALE_X2: scaled}, np.arange(4), role=HOLD)
    assert [report[stratum]["risk"] for stratum in (CLEAN, PRIVATE_SCALE_X2)] == [0.25, 0.5]
    scaled[3] = INVALID
    report = horizon_risk({CLEAN: clean, PRIVATE_SCALE_X2: scaled}, np.arange(4), role=HOLD)
    assert report[CLEAN]["risk"] == 0.25
    assert report[PRIVATE_SCALE_X2] == {"n_base": 4, "n_alarm": 2, "n_invalid": 1, "risk": None}
    with pytest.raises(ValueError, match="expected role"):
        horizon_risk({CLEAN: clean, PRIVATE_SCALE_X2: scaled}, np.arange(4), role=CAL)

import math

import numpy as np
import pytest

from experiments import masked_night_conditional_data as y0
from experiments.masked_night_conditional_run import (
    SCALAR, VECTOR, WITHHELD, X_ONLY, NullProbabilities, PairGate, alt_contrast, alt_report,
    calibrate_scores, conditional_scores, fit_kernel, hold_risk, oracle_increments,
    oracle_scores, pair_gate, score_rows)
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HEAD_TRAIN, HOLD, NORM, ONSET, PRIVATE_SCALE_X2, TICKS, make_world)
from experiments.masked_night_monitor import (
    INVALID, NONFINITE, OK, Reference, first_alarms)

SHARED = "SHARED_RAW"
FIELDS = {SCALAR: ("labels", "probabilities"), X_ONLY: ("representation",),
          VECTOR: ("representation", "labels", "probabilities")}
BASES = np.arange(19)
RAMP = np.arange(1.0, 20.0)


def _null(seed, *shape, dim=3):
    rng = np.random.default_rng(seed)
    z = rng.standard_normal((*shape, dim))
    p = 1.0 / (1.0 + np.exp(-0.8 * np.tanh(z[..., 0])))
    y = (rng.random(shape) < p).astype(np.int64)
    return {"representation": z, "labels": y, "probabilities": NullProbabilities(SHARED, p)}


def _fit(kind, data, role=NORM):
    return fit_kernel(kind, role, **{name: data[name] for name in FIELDS[kind]})


def _score(kernel, data):
    return conditional_scores(kernel, **{name: data[name] for name in FIELDS[kernel.kind]})


def _paths(maxima):
    scores = np.full((len(maxima), TICKS), -np.inf)
    scores[:, 64:] = 0.0
    scores[:, 299] = maxima
    return scores


def _threshold():
    return calibrate_scores({CLEAN: _paths(RAMP)}, BASES, role=CAL, alpha=0.05)


def _gate(n):
    return PairGate(n, (), ())


def test_residual_products_are_bounded_and_match_direct_values():
    identity = Reference(np.zeros(3), np.ones(3), np.ones(3, dtype=bool))
    z = np.array([[0.0, 30.0, -1.5], [1e300, -1e300, 3.0]])
    p = NullProbabilities(SHARED, np.array([0.25, 1.0]))
    y = np.array([1, 0])
    expected = [[0.75, 0.0, 0.75, -0.375], [-1.0, -1.0, 1.0, -1.0]]
    np.testing.assert_allclose(score_rows(VECTOR, identity, z, y, p), expected)
    np.testing.assert_allclose(score_rows(SCALAR, None, None, y, p), [[0.75], [-1.0]])
    np.testing.assert_allclose(score_rows(X_ONLY, identity, z, None, None),
                               [[0.0, 1.0, -0.5], [1.0, -1.0, 1.0]])


def test_vector_scores_match_direct_windows():
    kernel, data = _fit(VECTOR, _null(0, 2048)), _null(1, 2, TICKS)
    scores, status = _score(kernel, data)
    rows = score_rows(VECTOR, kernel.feature, *(data[name] for name in FIELDS[VECTOR]))
    z = (rows[1] - kernel.score.center) / kernel.score.scale
    assert status.tolist() == [OK, OK] and np.isneginf(scores[:, :64]).all()
    for tick in (65, 128, TICKS):
        shifts = [w * (z[tick - w:tick].mean(axis=0) - z[tick - 2 * w:tick - w].mean(axis=0)) ** 2
                  for w in (16, 32, 64) if tick >= 2 * w]
        direct = max(shift.sum() / (2 * z.shape[1]) for shift in shifts)
        assert scores[1, tick - 1] == pytest.approx(direct, rel=1e-9)


@pytest.mark.parametrize("role", (CAL, HOLD, ALT, HEAD_TRAIN, None))
def test_normalizers_accept_norm_role_only(role):
    for kind in FIELDS:
        with pytest.raises(ValueError, match="expected role"):
            _fit(kind, _null(2, 64), role)


def test_each_kind_takes_exactly_its_inputs():
    data = _null(3, 64)
    for kind in (SCALAR, X_ONLY):
        with pytest.raises(ValueError, match="takes"):
            fit_kernel(kind, NORM, **data)
    with pytest.raises(ValueError, match="takes"):
        fit_kernel(VECTOR, NORM, representation=data["representation"])


@pytest.mark.parametrize("change", (
    {"labels": np.full((2, TICKS), 2)}, {"labels": np.zeros((2, TICKS))},
    {"labels": np.zeros((2, TICKS - 1), dtype=int)},
    {"probabilities": NullProbabilities(SHARED, np.full((2, TICKS), 1.5))},
    {"probabilities": NullProbabilities(SHARED, np.zeros((2, TICKS), dtype=int))},
    {"probabilities": NullProbabilities("JOINT/FROZEN", np.full((2, TICKS), 0.5))},
    {"representation": np.zeros((2, TICKS, 4))}, {"representation": np.zeros((2, 9, 3))}))
def test_malformed_paths_raise(change):
    with pytest.raises(ValueError):
        _score(_fit(VECTOR, _null(4, 256)), {**_null(5, 2, TICKS), **change})


def test_short_clock_and_unusable_norm_raise():
    with pytest.raises(ValueError, match="exactly 375"):
        _score(_fit(SCALAR, _null(4, 256)), _null(5, 2, TICKS - 1))
    for value in (np.nan, 1.0):
        with pytest.raises(ValueError):
            _fit(VECTOR, {**_null(4, 256), "representation": np.full((256, 3), value)})


@pytest.mark.parametrize("value", (np.nan, np.inf))
def test_missing_input_invalidates_its_path_from_that_tick(value):
    kernel, data = _fit(VECTOR, _null(6, 2048)), _null(7, 2, TICKS)
    clean, _ = _score(kernel, data)
    broken = data["representation"].copy()
    broken[0, 200, 1] = value
    p = data["probabilities"].values.copy()
    p[0, 200] = np.nan
    for change in ({"representation": broken}, {"probabilities": NullProbabilities(SHARED, p)}):
        scores, status = _score(kernel, {**data, **change})
        assert status.tolist() == [NONFINITE, OK]
        assert np.isnan(scores[0, 200:]).all()
        np.testing.assert_allclose(scores[0, :200], clean[0, :200], atol=1e-9)
        np.testing.assert_allclose(scores[1], clean[1], atol=1e-9)
        assert first_alarms(scores, _threshold())[0] == INVALID


def test_paths_are_scored_independently_and_causally():
    kernel, data = _fit(VECTOR, _null(8, 2048)), _null(9, 3, TICKS)
    batch, _ = _score(kernel, data)
    probabilities = NullProbabilities(SHARED, data["probabilities"].values[1:2])
    alone, _ = _score(kernel, {"representation": data["representation"][1:2],
                               "labels": data["labels"][1:2], "probabilities": probabilities})
    np.testing.assert_allclose(alone[0], batch[1], atol=1e-9)
    labels = data["labels"].copy()
    labels[1, 200:] = 1 - labels[1, 200:]
    later, _ = _score(kernel, {**data, "labels": labels})
    np.testing.assert_allclose(later[1, :200], batch[1, :200], atol=1e-9)
    np.testing.assert_allclose(later[[0, 2]], batch[[0, 2]], atol=1e-9)
    assert later[1, 200] != batch[1, 200]


def test_oracle_matches_direct_likelihood_ratio_cusum():
    rng = np.random.default_rng(10)
    p0, p1 = rng.uniform(0.04, 0.96, (2, 2, TICKS))
    y = (rng.random((2, TICKS)) < p0).astype(np.int64)
    increments, (scores, status) = oracle_increments(y, p0, p1), oracle_scores(y, p0, p1)
    assert status.tolist() == [OK, OK] and np.isneginf(scores[:, :64]).all()
    for i in range(2):
        total = 0.0
        for t in range(TICKS):
            q0, q1 = (p[i, t] if y[i, t] else 1.0 - p[i, t] for p in (p0, p1))
            assert increments[i, t] == pytest.approx(math.log(q1 / q0), abs=1e-12)
            total = max(0.0, total + math.log(q1 / q0))
            assert t < 64 or scores[i, t] == pytest.approx(total, abs=1e-9)


def test_oracle_keeps_early_evidence_and_first_alarms_at_tick_65():
    y, p0, p1 = np.ones((1, TICKS), dtype=int), np.full((1, TICKS), 0.3), np.full((1, TICKS), 0.7)
    scores, _ = oracle_scores(y, p0, p1)
    step = math.log(0.7 / 0.3)
    for tick in (65, ONSET, ONSET + 1, TICKS):
        assert scores[0, tick - 1] == pytest.approx(tick * step)
    assert 64 * step > _threshold().boundary
    assert first_alarms(scores, _threshold()).tolist() == [65]


def test_oracle_rejects_probabilities_outside_the_open_interval():
    y, half = np.zeros((1, TICKS), dtype=int), np.full((1, TICKS), 0.5)
    for value in (0.0, 1.0, np.nan):
        for pair in ((np.full((1, TICKS), value), half), (half, np.full((1, TICKS), value))):
            with pytest.raises(ValueError, match="oracle probabilities"):
                oracle_scores(y, *pair)
    with pytest.raises(ValueError, match="exactly 375"):
        oracle_scores(y[:, 1:], half[:, 1:], half[:, 1:])


def test_x_only_twins_match_and_any_difference_withholds_the_cell():
    concept = y0.make_concept(make_world(3, 0), 0.02, n_fit=4096, n_audit=4096)
    twins = [y0.sample_pair(concept, replicate=i) for i in range(2)]
    x_null, x_alt = (np.stack([pair[k][0] for pair in twins]) for k in (0, 1))
    labels = [np.stack([pair[k][1] for pair in twins]) for k in (0, 1)]
    x, y = y0.sample_labeled(concept, NORM, 1024)
    control = fit_kernel(X_ONLY, NORM, representation=x)
    null, alt = (conditional_scores(control, representation=r)[0] for r in (x_null, x_alt))
    assert (labels[0] != labels[1]).any(axis=1).all()
    assert pair_gate(x_null, x_alt, null, alt) == PairGate(2, (), ())
    with pytest.raises(ValueError, match="vacuous"):
        pair_gate(x_null, x_alt, null, null)
    moved = x_alt.copy()
    moved[1, 300, 5] = np.nextafter(moved[1, 300, 5], np.inf)
    assert pair_gate(x_null, moved, null, alt).x_failed == (1,)
    half = [NullProbabilities(SHARED, np.full(s, 0.5)) for s in (1024, (2, TICKS))]
    kernel = fit_kernel(VECTOR, NORM, representation=x, labels=y, probabilities=half[0])
    leaky = [conditional_scores(kernel, representation=x_null, labels=k,
                                probabilities=half[1])[0] for k in labels]
    gate = pair_gate(x_null, x_alt, *leaky)
    assert gate.score_failed == (0, 1) and not gate.valid
    hits = np.array([126, 130])
    report = alt_report(hits, np.arange(2), gate, role=ALT)
    assert report["status"] == WITHHELD and report["loss"] is None
    contrast = alt_contrast(hits, hits + 1, np.arange(2), gate, role=ALT)
    assert contrast["status"] == WITHHELD and contrast["delta"] is None


def test_pair_gate_rejects_nonfinite_x_and_off_clock_scores():
    x, scores = np.zeros((3, TICKS, 2)), _paths([1.0, 2.0, 3.0])
    assert pair_gate(x, x.copy(), scores, scores.copy()) == PairGate(3, (), ())
    for value in (np.inf, -np.inf, np.nan):
        broken = x.copy()
        broken[1, 300, 0] = value
        gate = pair_gate(broken, broken.copy(), scores, scores.copy())
        assert gate == PairGate(3, (1,), ()) and not gate.valid
    for tick, value in ((1, 0.0), (64, 0.0), (64, np.nan), (65, -np.inf), (TICKS, np.inf)):
        broken = scores.copy()
        broken[2, tick - 1] = value
        for twins in ((broken, broken.copy()), (scores, broken), (broken, scores)):
            gate = pair_gate(x, x.copy(), *twins)
            assert gate == PairGate(3, (), (2,)) and not gate.valid


@pytest.mark.parametrize("alpha, boundary", ((0.01, 198.0), (0.025, 195.0), (0.05, 190.0)))
def test_clean_only_calibration_uses_the_strict_rank_cutoff(alpha, boundary):
    maxima = np.arange(1.0, 200.0)
    threshold = calibrate_scores({CLEAN: _paths(maxima)}, np.arange(199), role=CAL, alpha=alpha)
    assert (threshold.boundary, threshold.rank_level) == (boundary, pytest.approx(alpha))
    assert threshold.stratum_boundaries == {CLEAN: boundary}
    tied, above = _paths([boundary]), _paths([np.nextafter(boundary, np.inf)])
    assert first_alarms(np.concatenate([tied, above]), threshold).tolist() == [-1, 300]


def test_calibration_covers_supplied_strata_and_rejects_invalid_cohorts():
    both = {CLEAN: _paths(RAMP), PRIVATE_SCALE_X2: _paths(RAMP + 10.0)}
    threshold = calibrate_scores(both, BASES, role=CAL, alpha=0.05)
    assert (threshold.boundary, threshold.binding) == (29.0, (PRIVATE_SCALE_X2,))
    good, failed = _paths(RAMP), _paths(RAMP)
    early = good.copy()
    failed[3, 200:], early[0, 10] = np.nan, 0.0
    for scores, bases, role, alpha in (
            (good, BASES, HOLD, 0.05), (good, BASES, NORM, 0.05), (good, BASES, CAL, 0.1),
            (good, np.zeros(19), CAL, 0.05), (good[:18], BASES[:18], CAL, 0.05),
            (good[:, :-1], BASES, CAL, 0.05), (failed, BASES, CAL, 0.05),
            (early, BASES, CAL, 0.05), (_paths(np.ones(19)), BASES, CAL, 0.05)):
        with pytest.raises(ValueError):
            calibrate_scores({CLEAN: scores}, bases, role=role, alpha=alpha)
    for cohort in ({}, {"OTHER": good}):
        with pytest.raises(ValueError, match="strata"):
            calibrate_scores(cohort, BASES, role=CAL, alpha=0.05)


def test_calibration_needs_a_finite_score_at_every_eligible_tick():
    for tick in (65, 200, TICKS):
        scores = _paths(RAMP)
        scores[3, tick - 1] = -np.inf
        np.testing.assert_array_equal(scores.max(axis=1), RAMP)
        with pytest.raises(ValueError, match="finite from it on"):
            calibrate_scores({CLEAN: scores}, BASES, role=CAL, alpha=0.05)


def test_hold_risk_is_strict_and_withheld_when_invalid():
    bases, hits = np.arange(4), np.array([-1, 130, -1, 65])
    report = hold_risk({CLEAN: hits}, bases, role=HOLD)
    assert report == {CLEAN: {"n_base": 4, "n_alarm": 2, "n_invalid": 0, "risk": 0.5}}
    report = hold_risk({CLEAN: np.array([-1, 130, INVALID, 65])}, bases, role=HOLD)
    assert report[CLEAN]["risk"] is None
    for values, ids, role in ((hits, bases, CAL), (hits, bases, ALT), (hits, np.zeros(4), HOLD),
                              (np.array([-1, 130, -1, 64]), bases, HOLD)):
        with pytest.raises(ValueError):
            hold_risk({CLEAN: values}, ids, role=role)


def test_alt_endpoints_and_independent_base_contrast():
    hits = np.array([125, 126, 250, 251, -1])
    report = alt_report(hits, np.arange(5), _gate(5), role=ALT)
    assert report == {"status": OK, "n_base": 5, "n_invalid": 0, "loss": pytest.approx(100.2),
                      "useful": 0.4, "prealarm": 0.2, "late": 0.2, "no_alarm": 0.2,
                      "delay": 63.0, "delay_status": OK}
    left, right = np.array([126, 130, -1]), np.array([130, 130, 250])
    contrast = alt_contrast(left, right, np.arange(3), _gate(3), role=ALT)
    assert contrast["delta"] == pytest.approx(-4 / 3)
    assert (contrast["sem"], contrast["deff"]) == (pytest.approx(4 / 3), 1.0)
    useful = alt_contrast(left, right, np.arange(3), _gate(3), role=ALT, endpoint="useful")
    assert useful["delta"] == pytest.approx(-1 / 3)
    left[2] = INVALID
    withheld = alt_contrast(left, right, np.arange(3), _gate(3), role=ALT, endpoint="useful")
    assert (withheld["status"], withheld["n_invalid"], withheld["delta"]) == (WITHHELD, 1, None)
    for ids, role in ((np.zeros(3), ALT), (np.arange(3), HOLD)):
        with pytest.raises(ValueError):
            alt_contrast(left, right, ids, _gate(3), role=role)


def test_delay_covers_useful_alarms_only_and_is_withheld_explicitly():
    hits = np.array([126, 130, -1])
    for values, gate, status, loss in (
            (np.array([125, 251, -1]), _gate(3), OK, 125.0),
            (np.array([126, INVALID, -1]), _gate(3), WITHHELD, None),
            (hits, PairGate(3, (1,), ()), WITHHELD, None),
            (hits, PairGate(3, (), (1,)), WITHHELD, None)):
        report = alt_report(values, np.arange(3), gate, role=ALT)
        assert (report["status"], report["loss"]) == (status, loss)
        assert (report["delay_status"], report["delay"]) == (WITHHELD, None)


def test_single_pair_contrast_returns_its_difference_without_sem():
    left, right = np.array([130]), np.array([-1])
    for endpoint, delta in (("loss", -120.0), ("useful", 1.0), ("no_alarm", -1.0)):
        contrast = alt_contrast(left, right, np.arange(1), _gate(1), role=ALT, endpoint=endpoint)
        assert contrast == {"status": OK, "endpoint": endpoint, "n_base": 1, "n_invalid": 0,
                            "delta": delta, "sem": None, "deff": 1.0}
    for other, gate in ((np.array([INVALID]), _gate(1)), (right, PairGate(1, (0,), ()))):
        contrast = alt_contrast(left, other, np.arange(1), gate, role=ALT)
        assert (contrast["status"], contrast["delta"], contrast["sem"]) == (WITHHELD, None, None)

import numpy as np
import pytest

from experiments.pca_ia_angular_financial import (
    ANY, ARMS, CHANNELS, D0, ENDPOINTS, HOLD_READINGS, NAMESPACE, SCALE, SHAPE, ZERO_RADIUS_Z, AngularScorer,
    alarm_window, angular_bank, angular_direction, channel_labels, log_radius, null_reading, pilot,
    stratified_cutoff, stress_readings,
)
from experiments.pca_ia_continuous import strict_cutoff
from experiments.pca_ia_financial_risk import SOURCES, portable_draw
from experiments.pca_ia_matched_transfer import ONSET, _checked_adapter, _first
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.pca_ia_robust_financial import STRENGTHS
from experiments.pca_ia_robust_next import financial_joint_normalizer

READINGS = {"LOCATION", "TAIL_VARIANCE", "TAIL_CORRELATION", "GLOBAL_VAR_UP", "GLOBAL_VAR_DOWN",
            "LOCATION_PLUS_TAIL_VARIANCE", "SPARSE_CONTAMINATION", "SPARSE_OFFSET"}


def _setup(seed=2026122002, p=4):
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    fit = rng.standard_t(5, size=(300, p)) @ rng.normal(size=(p, p)) + rng.normal(size=p)
    center, basis, variance = fit_geometry(fit)
    return rng, fit, fit - center, basis, variance


def test_direction_is_positive_scale_invariant_with_explicit_zero_policy():
    rng = np.random.default_rng(np.random.SeedSequence(7))
    z = rng.standard_t(3, size=(3, 50, 4))
    z[0, 7], z[1, 0] = 0.0, -0.0
    zero = np.abs(z).max(axis=-1) == 0
    u = angular_direction(z)
    assert zero.sum() == 2 and np.isfinite(u).all()
    np.testing.assert_array_equal(u[zero], 0.0)
    np.testing.assert_allclose(np.linalg.norm(u[~zero], axis=-1), 1.0, rtol=1e-14)
    for c in (2.0 ** -900, 2.0 ** 900):
        np.testing.assert_array_equal(angular_direction(c * z), u)
    rows = np.exp(rng.normal(scale=40.0, size=(3, 50, 1)))
    np.testing.assert_allclose(angular_direction(rows * z), u, rtol=0, atol=1e-14)
    tiny, huge, half = 5e-324, 1e308, 2 ** -0.5
    edge = np.array([[tiny, 0, 0, 0], [tiny, -tiny, 0, 0], [huge, huge, 0, 0], [0, 0, 0, 0]])
    expected = [[1, 0, 0, 0], [half, -half, 0, 0], [half, half, 0, 0], [0, 0, 0, 0]]
    np.testing.assert_allclose(angular_direction(edge), expected, rtol=1e-15, atol=0)
    radius, nonzero = log_radius(edge)
    np.testing.assert_array_equal(nonzero, [True, True, True, False])
    assert radius[2] == pytest.approx(np.log(huge) + 0.5 * np.log(2)) and radius[3] == -np.inf
    np.testing.assert_array_equal(angular_direction(np.zeros((2, 5, 4)) * 1e300), 0.0)


def test_angular_shape_ignores_positive_rescaling_but_shape_and_scale_arms_respond():
    rng, _, centred, basis, variance = _setup()
    scorer = AngularScorer.fit(basis, variance, centred)
    paths = rng.standard_t(4, size=(3, 80, 4)) @ (np.sqrt(variance)[:, None] * basis.T)
    paths[0, 10] = 0.0
    paths[2, :5] = 0.0
    out = scorer(paths)
    assert np.unique(out[SHAPE]).size > out[SHAPE].size // 2 and np.isfinite(out[SCALE]).all()
    rows = np.exp(rng.normal(scale=3.0, size=(3, 80, 1)))
    for scaled in (rows * paths, 2.0 ** -600 * paths, 1e250 * paths):
        np.testing.assert_allclose(scorer(scaled)[SHAPE], out[SHAPE], rtol=1e-9, atol=1e-9)
    tail = basis[:, -2:]
    assert np.abs(scorer(paths + 2.0 * ((paths @ tail) @ tail.T))[SHAPE] - out[SHAPE]).max() > 1
    assert np.abs(scorer(4.0 * paths)[SCALE] - out[SCALE]).max() > 1
    z = (paths @ basis) / np.sqrt(variance)
    assert scorer.scale_feature(z)[0, 10] == ZERO_RADIUS_Z
    zero = scorer(np.zeros((1, 30, 4)))
    assert np.isfinite(zero[SHAPE]).all() and np.isfinite(zero[SCALE]).all()
    np.testing.assert_array_equal(scorer(1e300 * np.zeros((1, 30, 4)))[SHAPE], zero[SHAPE])


def test_bank_preserves_d0_joint_and_is_causal_per_path():
    _, _, centred, basis, variance = _setup(19)
    draw = portable_draw(SOURCES[0], centred, basis, variance, namespace=NAMESPACE)
    score, d0, any_change, _ = angular_bank(basis, variance, centred, draw, 4)
    reference, financial = financial_joint_normalizer(basis, variance, draw, 4)
    assert d0.scales == reference.scales and set(any_change.scales) == set(CHANNELS.values())
    paths = draw("HOLD", 3)
    out = _checked_adapter(score, paths)
    np.testing.assert_array_equal(out[D0], reference.score(financial, paths)["JOINT"])
    for arm, values in financial(paths).items():
        np.testing.assert_array_equal(out[arm], values)
    expected = np.maximum.reduce([out[arm] / scale for arm, scale in any_change.scales.items()])
    np.testing.assert_array_equal(out[ANY], expected)
    changed = paths.copy()
    changed[:, 40:] = 1.0 + 3.0 * paths[::-1, 40:]
    later, alone = score(changed), score(paths[2:])
    for arm in ARMS:
        np.testing.assert_allclose(later[arm][:, :40], out[arm][:, :40])
        np.testing.assert_allclose(alone[arm], out[arm][2:])

    def leaky(x):
        return score(x - x.mean(axis=(0, 1)))

    with pytest.raises(ValueError, match="causal"):
        _checked_adapter(leaky, paths)


def test_stratified_cutoff_binding_and_simultaneous_channel_record():
    clean = np.arange(1.0, 40.0)
    strata = {"CLEAN": clean, "NUISANCE_VOL": clean + 5, "NUISANCE_SHAPE": clean}
    fitted = stratified_cutoff(strata, ("CLEAN", "NUISANCE_VOL"), 0.05)
    assert fitted["threshold"] == strict_cutoff(clean + 5, 0.05)[0] == 43.0
    assert (fitted["binding_stratum"], fitted["binding_ties"]) == ("NUISANCE_VOL", 1)
    assert fitted["cutoff_clean"] == 38.0 and fitted["cutoff_nuisance_shape"] == 38.0
    tied = stratified_cutoff(strata, ("CLEAN", "NUISANCE_SHAPE"), 0.05)
    assert (tied["binding_stratum"], tied["binding_ties"]) == ("CLEAN", 2)
    with pytest.raises(ValueError):
        stratified_cutoff({"CLEAN": clean}, ("CLEAN", "NUISANCE_VOL"), 0.05)
    a = np.array([[[0.0, 1.0, 6.0, 0.0], [0.0, 0.0, 0.0, 0.0], [0.0, 3.0, 0.0, 0.0]]])
    b = np.array([[[0.0, 1.0, 3.0, 0.0], [0.0, 0.0, 0.0, 0.0], [0.0, 1.0, 9.0, 0.0]]])
    scales = {"A": 2.0, "B": 1.0}
    first = _first(np.maximum(a / 2.0, b), 1.0, strict=True)
    np.testing.assert_array_equal(first, [[3, -1, 2]])
    labels = channel_labels({"A": a, "B": b}, scales, {"X": "A", "Y": "B"}, 1.0, first)
    np.testing.assert_array_equal(labels, [["X+Y", "NONE", "X"]])
    with pytest.raises(ArithmeticError):
        channel_labels({"A": a, "B": b}, scales, {"Y": "B"}, 1.0, first)
    window = alarm_window([[-1, 1, ONSET, ONSET + 124, ONSET + 125]])
    np.testing.assert_array_equal(window, [["NONE", "PREALARM", "TARGET", "TARGET", "LATE"]])


def test_common_bases_independent_namespace_and_pilot_contract():
    _, fit, centred, basis, variance = _setup(19)
    draw = portable_draw(SOURCES[1], centred, basis, variance, namespace=NAMESPACE)
    for old in (20261220, 2026122001):
        legacy = portable_draw(SOURCES[1], centred, basis, variance, namespace=old)
        for role in ("NORM", "CAL", "HOLD", "ALT"):
            assert not np.array_equal(draw(role, 1), legacy(role, 1))
    base = draw("ALT", 2)
    readings = list(stress_readings(base, basis, variance))
    assert {reading[0] for reading in readings} == READINGS
    assert {(r[1], r[2]) for r in readings if r[0] == "LOCATION"} == {
        (support, j) for support in ("HEAD", "TAIL", "DIFFUSE") for j in STRENGTHS}
    for _, _, _, signs, paths in readings:
        prefix = paths[:, :, :ONSET - 1]
        assert paths.shape == (len(signs), *base.shape)
        np.testing.assert_array_equal(prefix, np.broadcast_to(base[:, :ONSET - 1], prefix.shape))
        assert not np.allclose(paths[:, :, ONSET - 1:], base[:, ONSET - 1:])
    location = next(r[-1] for r in readings if r[:3] == ("LOCATION", "DIFFUSE", 0.05))
    mixed = next(r[-1] for r in readings if r[0] == "LOCATION_PLUS_TAIL_VARIANCE")
    shaped = next(r[-1] for r in readings if r[0] == "TAIL_VARIANCE")[0]
    np.testing.assert_allclose(mixed - shaped, location - base, rtol=1e-9, atol=1e-12)
    angular = AngularScorer.fit(basis, variance, centred)
    clean = angular(base)
    for name in HOLD_READINGS:
        changed = null_reading(base, basis, variance, name)
        np.testing.assert_array_equal(changed[:, :ONSET - 1], base[:, :ONSET - 1])
        if name in ("NUISANCE_VOL", "NUISANCE_VOL_DOWN"):
            np.testing.assert_allclose(angular(changed)[SHAPE], clean[SHAPE], rtol=1e-9, atol=1e-9)
            assert np.abs(angular(changed)[SCALE] - clean[SCALE]).max() > 1
    tables, spec = pilot(SOURCES[1], fit, n_norm=4, n_cal=20, n_hold=2, n_alt=1)
    results, thresholds, attribution = tables["results"], tables["thresholds"], tables["attribution"]
    assert spec["namespace"] == NAMESPACE == 2026122002
    assert set(results.endpoint) == set(ENDPOINTS) and set(results.arm) == set(ARMS)
    alt = results[results.role == "ALT"]
    assert set(alt.scenario) == READINGS and alt.recall.notna().all()
    for endpoint, (_, strata) in ENDPOINTS.items():
        rows = thresholds[thresholds.endpoint == endpoint]
        assert set(rows.binding_stratum) <= set(strata)
        cutoffs = rows[[f"cutoff_{name.lower()}" for name in strata]].max(axis=1)
        np.testing.assert_array_equal(rows.threshold.to_numpy(), cutoffs.to_numpy())
    keys = ["source", "role", "scenario", "support", "j_proxy", "sign", "alpha", "endpoint", "arm"]
    totals = attribution.groupby(keys, dropna=False).agg(count=("count", "sum"), n_paths=("n_paths", "first"))
    assert (totals["count"] == totals["n_paths"]).all()
    labels = attribution[(attribution.arm == ANY) & (attribution.channels != "NONE")].channels
    assert all(set(label.split("+")) <= set(CHANNELS) for label in labels)

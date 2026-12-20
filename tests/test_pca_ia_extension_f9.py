import copy
import importlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import experiments.pca_ia_extension_f9 as producer
import experiments.pca_ia_l4_prefix_centering as f7
import experiments.pca_ia_matched_transfer as matched
from experiments.pca_ia_financial_risk import SOURCES, financial_scenarios
from experiments.pca_ia_extension_f9 import (
    ARMS, CAL_STRATA, REFERENCE, TARGETS, angular_cross_product, global_volatility_break, pilot, products,
    stratum_reading,
)
from experiments.pca_ia_risk_transport import fit_geometry, predictable_scale


def _geometry(seed):
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    basis, _ = np.linalg.qr(rng.normal(size=(4, 4)))
    return rng, basis, np.array([4., 2., 1., .5])


def _pair(seed):
    return np.random.default_rng(np.random.SeedSequence(seed)).standard_t(3, size=(4, 80, 2))


def _marginal(pair):
    return angular_cross_product(predictable_scale(pair)[0])


def test_sign_product_is_exactly_invariant_under_positive_per_axis_rescaling():
    pair = _pair(53)
    reference = products(pair)["SIGN_PRODUCT"]
    assert set(np.unique(reference)) <= {-1., 0., 1.}
    for factors in ((.3, 7.), (11., .002), (2.5, 2.5)):
        np.testing.assert_array_equal(products(pair * np.array(factors))["SIGN_PRODUCT"], reference)


def test_angular_product_is_invariant_under_a_common_scale_only():
    pair = _pair(59)
    reference = angular_cross_product(pair)
    for scale in (.25, 4., 1024.):
        np.testing.assert_array_equal(angular_cross_product(scale * pair), reference)
    np.testing.assert_allclose(angular_cross_product(3.7 * pair), reference, rtol=0, atol=1e-14)
    unit, stretched = angular_cross_product(np.array([[1., 1.], [2., 1.]]))
    assert unit == 1. and stretched == pytest.approx(.8, abs=1e-15)
    assert not np.allclose(angular_cross_product(pair * np.array([2., 1.])), reference)
    np.testing.assert_array_equal(_marginal(4. * pair)[:, 0], _marginal(pair)[:, 0])
    assert not np.allclose(_marginal(4. * pair), _marginal(pair))


def test_marginal_standardization_is_strictly_predictable():
    pair = _pair(61)
    y, u = predictable_scale(pair)
    for day in (1, 33, 60):
        changed = pair.copy()
        changed[:, day:] = 5 + 3 * pair[::-1, day:]
        moved, scale = predictable_scale(changed)
        np.testing.assert_array_equal(scale[:, :day + 1], u[:, :day + 1])
        np.testing.assert_array_equal(moved[:, :day], y[:, :day])
        assert not np.array_equal(moved[:, day], y[:, day])
        np.testing.assert_array_equal(_marginal(changed)[:, :day], _marginal(pair)[:, :day])


def test_four_arms_share_denominators_and_the_angular_reference_pairs_to_zero():
    fit = np.random.default_rng(np.random.SeedSequence(43)).normal(size=(80, 4))
    center, basis, variance = fit_geometry(fit)
    paths = np.random.default_rng(np.random.SeedSequence(47)).normal(size=(3, 80, 4))
    scored = producer.correlation_scorer(fit - center, basis, variance)(paths)
    assert list(scored) == list(ARMS)
    for arm in ARMS:
        assert scored[arm].shape == (3, 80) and np.isneginf(scored[arm][:, :producer.BURN]).all()
        assert np.isfinite(scored[arm][:, producer.BURN:]).all()
    rows, cuts = pilot(SOURCES[1], fit, (32, 6, 3))
    assert list(cuts.arm) == list(ARMS) and cuts.n_cal.eq(32).all() and np.isfinite(cuts.threshold).all()
    assert cuts.threshold.eq(cuts[[f"cutoff_{name.lower()}" for name in CAL_STRATA]].max(axis=1)).all()
    for (role, _), group in rows.groupby(["role", "reading"], sort=False):
        assert list(group.arm) == list(ARMS) and group.n_paths.nunique() == 1
        assert group.n_paths.iloc[0] == group.n_base.iloc[0] == {"CAL": 32, "HOLD": 6, "ALT": 3}[role]
    assert set(rows[rows.role.eq("HOLD")].reading) == set(CAL_STRATA)
    alt = rows[rows.role.eq("ALT")]
    assert set(alt.reading) == set(TARGETS) and alt.recall.between(0, 1).all()
    reference = alt[alt.arm.eq(REFERENCE)]
    assert reference.loss_diff_vs_angular.eq(0).all() and reference.recall_diff_vs_angular.eq(0).all()
    for _, group in alt.groupby("reading"):
        loss = group.set_index("arm")
        np.testing.assert_allclose(loss.loss_diff_vs_angular,
                                   loss.capped_loss_days - loss.capped_loss_days[REFERENCE], rtol=0, atol=1e-9)


def test_contract_readings_cli_defaults_and_f7_modes_are_fixed(tmp_path, monkeypatch):
    modes = copy.deepcopy(f7.MODES)
    importlib.reload(producer)
    assert f7.MODES == modes and list(modes) == ["F7", "F8"]
    assert [modes[mode]["namespace"] for mode in modes] == [f7.NAMESPACE, f7.SHRUNK_NAMESPACE]
    assert (producer.BURN, producer.ONSET, producer.CAP, producer.COHORTS) == (32, 126, 125, (256, 512, 64))
    assert producer.ALPHA is matched.ALPHA and matched.ALPHA == .05 and producer.NAMESPACE == 2026122012
    rng, basis, variance = _geometry(67)
    base = rng.standard_t(5, size=(2, matched.LENGTH, 4))
    pinned = next(paths[0] for kind, *_, paths in financial_scenarios(base, basis, variance)
                  if kind == "TARGET_CORRELATION")
    strong = stratum_reading(base, basis, variance, "CORRELATION_STRONG")
    np.testing.assert_allclose(strong, pinned, rtol=0, atol=1e-12)
    common = stratum_reading(base, basis, variance, "NUISANCE_VOL_COMMON")
    np.testing.assert_array_equal(common, global_volatility_break(base))
    seen = []
    monkeypatch.setattr(producer, "_public_d1_inputs", lambda path: seen.append(path) or (None, None, np.zeros((5, 4))))
    monkeypatch.setattr(producer, "pilot", lambda source, fit: (pd.DataFrame([dict(source=source)]),) * 2)
    with pytest.raises(SystemExit):
        producer.main([])
    producer.main([str(tmp_path)])
    assert seen == [Path("data/derived/d1_etf4")]
    wanted = {f"f9_{kind}_{source.lower()}.csv" for source in SOURCES for kind in ("correlation", "thresholds")}
    assert {path.name for path in tmp_path.iterdir()} == wanted | {"f9_contract.csv"}
    row = pd.read_csv(tmp_path / "f9_contract.csv", float_precision="round_trip").iloc[0]
    assert (row.l4_pin, row.namespace, row.burn_days, row.first_scored_day) == (producer.L4_PIN, 2026122012, 32, 33)
    assert row.l4_pin == "142a92936c1df4deff34928c82aa478c57d91a66" and row.length == matched.LENGTH
    assert (row.onset, row.loss_cap_days, row.alpha, row.n_cal, row.n_hold, row.n_alt) == (126, 125, .05, 256, 512, 64)
    assert (row.mixing_rho_weak, row.mixing_rho_strong, row.arm_selection, row.independence) == (
        .3, .6, "NONE", "PER_SOURCE")
    assert row.mixing_target_kind == "DECLARED_TRANSFORM" and row.mixing_definition == producer.MIXING_DEFINITION
    assert row.mixing_assumptions == producer.MIXING_ASSUMPTIONS and "rho_weak" not in row
    assert (row.arms, row.cal_strata) == ("+".join(ARMS), "+".join(CAL_STRATA))

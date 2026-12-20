import copy
import importlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import experiments.pca_ia_extension_f9 as f9
import experiments.pca_ia_extension_f11 as f11
import experiments.pca_ia_extension_f12 as producer
from experiments.pca_ia_extension_f12 import (
    ARMS, FIRST_SCORED, LAGS, REFERENCE, STRATA, TARGETS, lagged_difference, tail_pair, target_reading,
)
from experiments.pca_ia_financial_risk import SOURCES
from experiments.pca_ia_matched_transfer import ALPHA, LENGTH, ONSET
from experiments.pca_ia_risk_transport import fit_geometry


def _setup(seed):
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    fit = rng.normal(size=(120, 4))
    center, basis, variance = fit_geometry(fit)
    return rng, fit - center, basis, variance


def test_constant_offset_from_day_one_leaves_diff_1_exactly_unchanged_and_moves_the_centred_reference():
    rng, centred, basis, variance = _setup(43)
    score = producer.difference_scorer(centred, basis, variance)
    paths = rng.integers(-256, 257, size=(3, LENGTH, 4)) / 64.  # dyadic grid: offset and difference are exact
    offset = np.array([.75, -.5, .25, 1.])
    before, after = score(paths), score(paths + offset)
    np.testing.assert_array_equal(lagged_difference(paths + offset, 1), lagged_difference(paths, 1))
    np.testing.assert_array_equal(after["ANGULAR_DIFF_1"], before["ANGULAR_DIFF_1"])
    assert not np.array_equal(after["ANGULAR_CENTRED"], before["ANGULAR_CENTRED"])


def test_every_arm_is_causal_and_minus_inf_before_day_65():
    rng, centred, basis, variance = _setup(47)
    score = producer.difference_scorer(centred, basis, variance)
    paths = rng.standard_t(5, size=(3, LENGTH, 4))
    before = score(paths)
    assert list(before) == list(ARMS) and FIRST_SCORED == 65
    for values in before.values():
        assert np.isneginf(values[:, :FIRST_SCORED - 1]).all() and np.isfinite(values[:, FIRST_SCORED - 1:]).all()
    for day in (3, 60, FIRST_SCORED, ONSET, ONSET + 16):
        changed = paths.copy()
        changed[:, day:] = 1 + 2 * paths[::-1, day:]
        after = score(changed)
        for arm in ARMS:
            np.testing.assert_array_equal(after[arm][:, :day], before[arm][:, :day])
            assert not np.array_equal(after[arm], before[arm])


def test_diff_1_dependence_is_declared_and_recorded_not_assumed_away(record_property):
    """The DIFF_1 contrast is MA(1), lag-1 autocorrelation -1/2; its sign product inherits +1/9 on Gaussian rows."""
    rng, centred, basis, variance = _setup(53)
    paths = rng.normal(size=(64, LENGTH, 4)) @ (np.sqrt(variance)[:, None] * basis.T)
    contrast = tail_pair(lagged_difference(paths, 1), basis, variance)
    streams = producer.stream_standardizer(centred, basis, variance)(paths)
    series = {"diff_1_contrast_u0": contrast[..., 0], "diff_1_contrast_u1": contrast[..., 1],
              **{f"{arm.lower()}_stream": streams[arm] for arm in ARMS}}
    readings = {name: np.corrcoef(x[:, 1:].ravel(), x[:, :-1].ravel())[0, 1] for name, x in series.items()}
    for name, value in readings.items():
        record_property(f"lag1_acf_{name}", round(float(value), 4))
    assert readings["diff_1_contrast_u0"] < -.4 and readings["diff_1_contrast_u1"] < -.4
    assert readings["sign_diff_1_stream"] > .05 and abs(readings["angular_centred_stream"]) < .05


def test_five_arms_share_base_counts_and_the_reference_pairs_to_exact_zero():
    fit = np.random.default_rng(np.random.SeedSequence(59)).normal(size=(80, 4))
    rows, cuts = producer.pilot(SOURCES[1], fit, (32, 6, 3))
    assert list(cuts.arm) == list(ARMS) and cuts.binding_stratum.isin(STRATA).all()
    for (role, _), group in rows.groupby(["role", "reading"], sort=False):
        assert list(group.arm) == list(ARMS) and group.n_base.nunique() == 1
        assert group.n_paths.iloc[0] == group.n_base.iloc[0] == {"CAL": 32, "HOLD": 6, "ALT": 3}[role]
    assert set(rows.reading) == set(STRATA) | set(TARGETS) and set(rows[rows.role.eq("ALT")].reading) == set(TARGETS)
    alt = rows[rows.role.eq("ALT")]
    assert alt.attained_risk.isna().all() and rows[~rows.role.eq("ALT")].recall.isna().all()
    reference = alt[alt.arm.eq(REFERENCE)]
    assert reference.loss_diff_vs_angular_centred.eq(0).all() and reference.recall_diff_vs_angular_centred.eq(0).all()
    for _, group in alt.groupby("reading"):
        loss = group.set_index("arm")
        np.testing.assert_allclose(loss.loss_diff_vs_angular_centred,
                                   loss.capped_loss_days - loss.capped_loss_days[REFERENCE], rtol=0, atol=1e-9)


def test_contract_lags_cli_defaults_and_untouched_f9_f11b(tmp_path, monkeypatch):
    frozen = {(module, name): copy.deepcopy(getattr(module, name)) for module, names in (
        (f9, ("ARMS", "CAL_STRATA", "TARGETS", "PRODUCTS", "NAMESPACE")),
        (f11, ("ARMS", "STRATA", "OFFSETS", "TARGETS", "NAMESPACE", "COHORTS"))) for name in names}
    importlib.reload(producer)
    assert all(getattr(module, name) == value for (module, name), value in frozen.items())
    assert producer.products is f9.products and producer.stratum_reading is f11.stratum_reading
    assert producer.ALPHA is ALPHA and producer.OFFSET_SIZE == .12 and list(LAGS.values()) == [0, 1, 4, 0, 1]
    rng, _, basis, variance = _setup(61)
    paths = rng.normal(size=(2, LENGTH, 4))
    for lag in (1, 4):
        np.testing.assert_array_equal(lagged_difference(paths, lag), paths[:, lag:] - paths[:, :-lag])
        moved = lagged_difference(target_reading(paths, basis, variance, "OFFSET_AT_ONSET"), lag)
        pulse = np.abs(moved - lagged_difference(paths, lag)).max(axis=(0, 2)) > 1e-9  # index j is day j + lag + 1
        np.testing.assert_array_equal(np.flatnonzero(pulse), np.arange(ONSET - 1 - lag, ONSET - 1))
    seen = []
    monkeypatch.setattr(producer, "_public_d1_inputs", lambda path: seen.append(path) or (None, None, np.zeros((5, 4))))
    monkeypatch.setattr(producer, "pilot", lambda source, fit: (pd.DataFrame([dict(source=source)]),) * 2)
    with pytest.raises(SystemExit):
        producer.main([])
    producer.main([str(tmp_path)])
    assert seen == [Path("data/derived/d1_etf4")]
    wanted = {f"f12_{kind}_{source.lower()}.csv" for source in SOURCES for kind in ("difference", "thresholds")}
    assert {path.name for path in tmp_path.iterdir()} == wanted | {"f12_contract.csv"}
    row = pd.read_csv(tmp_path / "f12_contract.csv", float_precision="round_trip").iloc[0]
    assert (row.reference_arm, row.reference_lag, row.difference_lags) == (REFERENCE, 0, "1+4")
    assert row.lags == "+".join(f"{arm}={lag}" for arm, lag in LAGS.items()) and row.arms == "+".join(ARMS)
    assert "ANGULAR_DIFF_4=ANGULAR_PRODUCT(TAIL_PAIR(X_t-X_{t-4}))" in row.constructions
    assert (row.support_days, row.first_scored_day, row.onset, row.loss_cap_days) == ("1..64", 65, 126, 125)
    assert (row.n_cal, row.n_hold, row.n_alt, row.alpha, row.namespace) == (256, 512, 96, .05, 2026122016)
    assert (row.mixing_rho_strong, row.martingale, row.guarantee) == (.6, "NONE", "NONE_DESCRIPTIVE")

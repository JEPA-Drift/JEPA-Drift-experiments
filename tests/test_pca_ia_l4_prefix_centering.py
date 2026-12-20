import numpy as np
import pandas as pd
import pytest

import experiments.pca_ia_l4_prefix_centering as producer
from experiments.pca_ia_financial_risk import SOURCES
from experiments.pca_ia_l4_location_transfer import BURN, OFFSET_SIZE, location_scores
from experiments.pca_ia_l4_prefix_centering import (
    BACKGROUNDS, MODES, NAMESPACE, POLICIES, PREFIX, SCORES, SHRINK_BOUND, SHRINK_WEIGHT, SHRUNK_NAMESPACE,
    SHRUNK_POLICIES, STRATA, WEIGHTS, centering_scores, pilot, prefix_coordinates,
)
from experiments.pca_ia_matched_transfer import LENGTH, ONSET

ARMS = {f"{score}_{policy}" for score in SCORES for policy in POLICIES}
SHRUNK_ARMS = {f"{score}_{policy}" for score in SCORES for policy in SHRUNK_POLICIES}
F7_CONTRACT = [
    "l4_pin", "student_pin", "student_nu", "student_delta", "namespace", "burn_days", "first_scored_day",
    "prefix_sessions", "prefix_axis", "prefix_axis_source", "prefix_statistic", "prefix_frozen", "prefix_state_reuse",
    "scores", "centering", "length", "onset", "loss_cap_days", "n_cal", "n_hold", "n_alt", "alpha", "cal_strata",
    "alt_backgrounds", "alt_support", "j_proxy", "center_offset_size", "center_offset_axis", "center_offset_first_day",
]
SHRINK_CONTRACT = [
    "shrink_policy", "shrink_weight", "shrink_bound", "shrink_bound_source", "shrink_n", "shrink_weight_formula",
    "shrink_weight_design", "shrink_weight_guarantee", "shrink_frozen_day", "arm_selection",
]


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


def test_shrink_weight_is_the_declared_minimax_linear_weight():
    n, b = PREFIX, SHRINK_BOUND
    assert (n, b) == (32, OFFSET_SIZE) == (32, .12)
    assert SHRINK_WEIGHT == n * b * b / (1 + n * b * b)
    assert SHRINK_WEIGHT == pytest.approx(288 / 913, rel=1e-14)
    assert WEIGHTS == {"FIXED": 0., "PREFIX": 1., "SHRUNK": SHRINK_WEIGHT}

    def worst(w):
        return (1 - w) ** 2 * b * b + w * w / n

    assert worst(SHRINK_WEIGHT) < min(worst(SHRINK_WEIGHT - 1e-6), worst(SHRINK_WEIGHT + 1e-6))
    assert (NAMESPACE, SHRUNK_NAMESPACE) == (2026122010, 2026122011)
    assert [MODES[mode]["namespace"] for mode in ("F7", "F8")] == [NAMESPACE, SHRUNK_NAMESPACE]
    assert MODES["F7"]["policies"] == POLICIES and MODES["F8"]["policies"] == SHRUNK_POLICIES == (*POLICIES, "SHRUNK")


@pytest.mark.parametrize("row", [BURN, BURN + 45, ONSET + 16])
def test_shrunk_correction_uses_the_f7_prefix_support_and_freezes_at_day_33(row):
    rng, basis, variance = _geometry(29)
    paths = rng.standard_t(5, size=(3, LENGTH, 4)) + OFFSET_SIZE * np.sqrt(variance[-1]) * basis[:, -1]
    coordinates, estimate = prefix_coordinates(paths, basis, variance, SHRUNK_POLICIES)
    fixed = coordinates["FIXED"]
    assert PREFIX == BURN <= row and list(coordinates) == list(SHRUNK_POLICIES)
    np.testing.assert_array_equal(estimate, fixed[:, :PREFIX, -1].mean(axis=1))
    np.testing.assert_array_equal(coordinates["SHRUNK"][..., :-1], fixed[..., :-1])
    np.testing.assert_array_equal(coordinates["SHRUNK"][..., -1], fixed[..., -1] - SHRINK_WEIGHT * estimate[:, None])
    inside = paths.copy()
    inside[:, PREFIX - 1] += basis[:, -1]
    assert (prefix_coordinates(inside, basis, variance, SHRUNK_POLICIES)[1] > estimate).all()
    changed = paths.copy()
    changed[:, row] = 1 + 2 * paths[::-1, row]
    _, moved = prefix_coordinates(changed, basis, variance, SHRUNK_POLICIES)
    np.testing.assert_array_equal(moved, estimate)
    before = centering_scores(paths, basis, variance, SHRUNK_POLICIES)
    after = centering_scores(changed, basis, variance, SHRUNK_POLICIES)
    assert set(before) == set(after) == SHRUNK_ARMS
    for arm, values in before.items():
        assert np.isneginf(values[:, :BURN]).all() and np.isfinite(values[:, BURN:]).all()
        np.testing.assert_array_equal(after[arm][:, :row], values[:, :row])
    shrunk = [arm for arm in SHRUNK_ARMS if arm.endswith("_SHRUNK")]
    assert any(not np.array_equal(after[arm][:, row], before[arm][:, row]) for arm in shrunk)


def test_each_policy_keeps_its_declared_share_of_a_constant_last_axis_offset():
    rng, basis, variance = _geometry(31)
    paths = rng.standard_t(5, size=(2, LENGTH, 4))
    offset = OFFSET_SIZE * np.sqrt(variance[-1]) * basis[:, -1]
    base, _ = prefix_coordinates(paths, basis, variance, SHRUNK_POLICIES)
    moved, _ = prefix_coordinates(paths + offset, basis, variance, SHRUNK_POLICIES)
    for policy, weight in WEIGHTS.items():
        delta = moved[policy] - base[policy]
        np.testing.assert_allclose(delta[..., -1], (1 - weight) * OFFSET_SIZE, rtol=0, atol=1e-12)
        np.testing.assert_allclose(delta[..., :-1], 0, rtol=0, atol=1e-12)


def test_f8_mode_leaves_the_historical_f7_fixed_and_prefix_arms_unchanged():
    rng, basis, variance = _geometry(37)
    paths = rng.standard_t(5, size=(2, LENGTH, 4)) - OFFSET_SIZE * np.sqrt(variance[-1]) * basis[:, -1]
    fixed = (paths @ basis) / np.sqrt(variance)
    centred = fixed.copy()
    centred[..., -1] -= fixed[:, :PREFIX, -1].mean(axis=1)[:, None]
    for policies in (POLICIES, SHRUNK_POLICIES):
        coordinates, _ = prefix_coordinates(paths, basis, variance, policies)
        np.testing.assert_array_equal(coordinates["FIXED"], fixed)
        np.testing.assert_array_equal(coordinates["PREFIX"], centred)
    old = centering_scores(paths, basis, variance)
    new = centering_scores(paths, basis, variance, SHRUNK_POLICIES)
    assert set(old) == ARMS and list(new)[:len(old)] == list(old)
    for arm, values in old.items():
        np.testing.assert_array_equal(new[arm], values)
    fit = np.random.default_rng(np.random.SeedSequence(41)).normal(size=(80, 4))
    rows, cuts = pilot(SOURCES[1], fit, (32, 6, 3))
    shrunk_rows, shrunk_cuts = pilot(SOURCES[1], fit, (32, 6, 3), "F8", namespace=NAMESPACE)

    def historical(frame):
        return frame[frame.centering.ne("SHRUNK")].reset_index(drop=True)

    pd.testing.assert_frame_equal(historical(shrunk_rows), rows, check_exact=True)
    pd.testing.assert_frame_equal(historical(shrunk_cuts), cuts, check_exact=True)


def test_f8_pilot_reads_three_policies_on_shared_denominators():
    fit = np.random.default_rng(np.random.SeedSequence(23)).normal(size=(80, 4))
    rows, cuts = pilot(SOURCES[1], fit, (32, 6, 3), "F8")
    assert set(cuts.arm) == SHRUNK_ARMS and len(cuts) == len(SHRUNK_ARMS) and np.isfinite(cuts.threshold).all()
    assert cuts.n_cal.eq(32).all() and cuts.rank_k.nunique() == 1
    assert cuts.threshold.eq(cuts[[f"cutoff_{name.lower()}" for name in STRATA]].max(axis=1)).all()
    for _, group in rows.groupby(["role", "nuisance"]):
        assert set(group.arm) == SHRUNK_ARMS and len(group) == len(SHRUNK_ARMS)
        assert group.n_paths.nunique() == 1 and group.n_base.nunique() == 1
    for role, wanted, n_paths in (("CAL", STRATA, 32), ("HOLD", STRATA, 6), ("ALT", BACKGROUNDS, 6)):
        block = rows[rows.role.eq(role)]
        assert set(block.nuisance) == set(wanted) and block.n_paths.eq(n_paths).all()
    alt = rows[rows.role.eq("ALT")]
    assert alt.n_paths.eq(alt.n_base * alt.n_signs).all() and alt.n_signs.eq(2).all()
    assert alt.recall.between(0, 1).all() and rows.prealarm_rate.between(0, 1).all()
    for _, group in alt.groupby(["nuisance", "score"]):
        loss = group.set_index("centering")
        assert list(loss.index) == list(SHRUNK_POLICIES)
        np.testing.assert_allclose(loss.loss_diff_vs_fixed, loss.capped_loss_days - loss.capped_loss_days["FIXED"],
                                   rtol=0, atol=1e-9)


def test_cli_keeps_historical_f7_outputs_and_writes_f8_as_a_separate_mode(tmp_path, monkeypatch):
    calls = []

    def fake(source, fit, counts=None, mode="F7", **_):
        calls.append((source, mode))
        frame = pd.DataFrame([dict(source=source, mode=mode)])
        return frame, frame

    monkeypatch.setattr(producer, "pilot", fake)
    monkeypatch.setattr(producer, "_public_d1_inputs", lambda _: (None, None, np.zeros((5, 4))))
    producer.main([str(tmp_path / "f7")])
    producer.main([str(tmp_path / "f8"), "--shrunk"])
    assert calls == [(source, "F7") for source in SOURCES] + [(source, "F8") for source in SOURCES]
    for tag, stem in (("f7", "prefix"), ("f8", "shrunk")):
        wanted = {f"{tag}_{kind}_{source.lower()}.csv" for source in SOURCES for kind in (stem, "thresholds")}
        assert {path.name for path in (tmp_path / tag).iterdir()} == wanted | {f"{tag}_contract.csv"}
    f7 = pd.read_csv(tmp_path / "f7" / "f7_contract.csv", float_precision="round_trip").iloc[0]
    f8 = pd.read_csv(tmp_path / "f8" / "f8_contract.csv", float_precision="round_trip").iloc[0]
    assert list(f7.index) == F7_CONTRACT and list(f8.index) == F7_CONTRACT + SHRINK_CONTRACT
    assert (f7.namespace, f7.centering) == (NAMESPACE, "FIXED+PREFIX")
    assert (f8.namespace, f8.centering, f8.shrink_policy) == (SHRUNK_NAMESPACE, "FIXED+PREFIX+SHRUNK", "SHRUNK")
    assert (f8.shrink_weight, f8.shrink_bound, f8.shrink_n, f8.shrink_frozen_day) == (SHRINK_WEIGHT, .12, 32, 33)
    shared = [key for key in F7_CONTRACT if key not in ("namespace", "centering")]
    pd.testing.assert_series_equal(f8[shared], f7[shared])

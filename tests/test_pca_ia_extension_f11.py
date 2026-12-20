import numpy as np
import pandas as pd

import experiments.pca_ia_extension_f11 as f11
from experiments.pca_ia_extension_f11 import (
    ARMS, CONTRASTS, FIRST_SCORED, INIT_DAYS, SPLIT_HEAD, SPLIT_TAIL, STRATA, TARGETS, admissible_splits,
    contrast_scores, f11_scores, split_statistic, whitened, whitened_scores,
)
from experiments.pca_ia_financial_risk import SOURCES
from experiments.pca_ia_matched_transfer import LENGTH, ONSET

COUNTS = (32, 6, 3)
BREAK = 40.


def _geometry(seed):
    rng = np.random.default_rng(np.random.SeedSequence(seed))
    basis, _ = np.linalg.qr(rng.normal(size=(4, 4)))
    return rng, basis, np.array([4., 2., 1., .5])


def _fake_portable(calls):
    def portable(source, centered, basis, variance, *, namespace):
        def draw(role, n):
            calls.append((role, n))
            rng = np.random.default_rng(np.random.SeedSequence(53, spawn_key=(("CAL", "HOLD", "ALT").index(role),)))
            return rng.standard_t(5, size=(n, LENGTH, 4)) @ (np.sqrt(variance)[:, None] * basis.T)
        return draw
    return portable


def test_mosum_32_and_cusum_split_cancel_a_constant_offset_on_every_axis():
    rng, basis, variance = _geometry(43)
    paths = rng.standard_t(5, size=(3, LENGTH, 4))
    offset = .5 * (np.sqrt(variance) * basis).sum(axis=1)
    np.testing.assert_allclose(whitened(paths + offset, basis, variance) - whitened(paths, basis, variance), .5,
                               rtol=0, atol=1e-12)
    base, moved = contrast_scores(paths, basis, variance), contrast_scores(paths + offset, basis, variance)
    for arm in ("MOSUM_32", "CUSUM_SPLIT"):
        assert np.isfinite(base[arm][:, INIT_DAYS:]).all()
        np.testing.assert_allclose(moved[arm], base[arm], rtol=0, atol=1e-10)


def test_every_arm_is_causal_and_minus_inf_before_day_65():
    rng, basis, variance = _geometry(47)
    paths = rng.standard_t(5, size=(3, LENGTH, 4))
    before = f11_scores(paths, basis, variance)
    assert list(before) == list(ARMS) and FIRST_SCORED == INIT_DAYS + 1 == 65
    for values in before.values():
        assert values.shape == paths.shape[:2]
        assert np.isneginf(values[:, :INIT_DAYS]).all() and np.isfinite(values[:, INIT_DAYS:]).all()
    for day in (10, INIT_DAYS, FIRST_SCORED, ONSET, ONSET + 16):
        changed = paths.copy()
        changed[:, day:] = 1 + 2 * paths[::-1, day:]
        after = f11_scores(changed, basis, variance)
        for arm in ARMS:
            np.testing.assert_array_equal(after[arm][:, :day], before[arm][:, :day])
        assert any(not np.array_equal(after[arm], before[arm]) for arm in ARMS)


def test_a_declared_step_at_the_onset_lifts_every_contrast_tenfold_above_its_pre_onset_maximum():
    rng, basis, variance = _geometry(59)
    white = rng.normal(size=(2, LENGTH, 4))
    white[:, ONSET - 1:, -1] += BREAK
    scores = contrast_scores(white @ (np.sqrt(variance)[:, None] * basis.T), basis, variance)
    assert list(scores) == list(CONTRASTS)
    for arm in CONTRASTS:
        pre, post = scores[arm][:, ONSET - 2], scores[arm][:, -1]
        assert (pre > 0).all() and np.isfinite(pre).all()
        assert (post > 10 * pre).all()


def test_new_arms_share_base_count_axis_aggregation_and_the_declared_splits(monkeypatch):
    rng, _, _ = _geometry(61)
    z = rng.standard_t(5, size=(3, LENGTH, 4))
    joint, flipped = whitened_scores(z), whitened_scores(z[..., ::-1])
    single = [whitened_scores(z[..., [axis]]) for axis in range(z.shape[-1])]
    assert list(joint) == list(CONTRASTS)
    for arm in CONTRASTS:
        assert joint[arm].shape == z.shape[:2]
        np.testing.assert_allclose(joint[arm], np.max([s[arm] for s in single], axis=0), rtol=0, atol=1e-12)
        np.testing.assert_allclose(flipped[arm], joint[arm], rtol=0, atol=1e-12)
    mask = admissible_splits(LENGTH)
    assert (SPLIT_HEAD, SPLIT_TAIL) == (32, 16) and mask.shape == (LENGTH, LENGTH + 1)
    for day in range(1, LENGTH + 1):
        np.testing.assert_array_equal(np.flatnonzero(mask[day - 1]), np.arange(SPLIT_HEAD, day - SPLIT_TAIL + 1))
    stat = split_statistic(z, batch=2)
    assert np.isneginf(stat[:, :INIT_DAYS]).all()
    for day in (FIRST_SCORED, ONSET, LENGTH):
        brute = np.max([np.sqrt(k * (day - k) / day) * np.abs(z[:, :k].mean(axis=1) - z[:, k:day].mean(axis=1))
                        for k in range(SPLIT_HEAD, day - SPLIT_TAIL + 1)], axis=(0, 2))
        np.testing.assert_allclose(stat[:, day - 1], brute, rtol=1e-10)
    calls = []
    monkeypatch.setattr(f11, "portable_draw", _fake_portable(calls))
    fit = np.random.default_rng(np.random.SeedSequence(61)).normal(size=(80, 4))
    rows, cuts = f11.pilot(SOURCES[0], fit, COUNTS)
    assert calls == [("CAL", 32), ("HOLD", 6), ("ALT", 3)]
    assert list(cuts.arm) == list(ARMS) and cuts.binding_stratum.isin(STRATA).all()
    for role, wanted, n_paths in (("CAL", STRATA, 32), ("HOLD", STRATA, 6), ("ALT", TARGETS, 6)):
        block = rows[rows.role.eq(role)]
        assert set(block.reading) == set(wanted) and set(block.arm) == set(ARMS) and block.n_paths.eq(n_paths).all()
    alt = rows[rows.role.eq("ALT") & rows.arm.isin(CONTRASTS)]
    assert alt.groupby("reading").n_base.nunique().eq(1).all() and alt.n_base.eq(COUNTS[2]).all()
    contract = pd.Series(f11.contract())
    assert (contract.namespace, contract.initialization_days, contract.first_scored_day) == (2026122015, "1..64", 65)
    assert (contract.onset, contract.loss_cap_days, contract.length) == (126, 125, LENGTH)
    assert (contract.split_rule, contract.split_first_day, contract.contrast_clip) == ("32<=k<=t-16", 48, "NONE")
    assert contract.aggregation == f11.AGGREGATION and contract.arms == "+".join(ARMS)
    assert (contract.arm_selection, contract.independence) == ("NONE", "PER_SOURCE")

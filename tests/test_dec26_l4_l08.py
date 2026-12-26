"""Focused L08 checks; run `python -m pytest` from the repository root."""
import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l08 as l08
from experiments import masked_night_data as d0
from experiments import masked_night_jepa as j0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_missing_stress as s1
from experiments import masked_night_monitor as m0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import MEAN_8, PROTOCOL, READOUTS
from experiments.jepa_cond.audit_metrics import paired_contrast

CELL, PROFILE, ALPHA = d0.LINEAR_SHARED, r0.SMOKE.profile, 0.05
KEY = ["pattern", "readout", "reference_arm", "alpha"]
HITS = {
    "arm_masked": [150, 130, -1, 100], "arm_full": [135, 130, 260, 126],
    "reference_masked": [145, -1, 250, 126], "reference_full": [140, 135, -1, 126]}
HELD = {
    "arm_masked": [-1, -1, -1, 70], "arm_full": [-1, -1, -1, -1],
    "reference_masked": [70, 80, -1, -1], "reference_full": [70, 70, 70, -1]}


def _spy(patch, name, calls):
    """Record the name, arguments, options and result of every call of one L08 function."""
    real = getattr(l08, name)

    def logged(*args, **options):
        calls.append((name, args, options, real(*args, **options)))
        return calls[-1][3]

    patch.setattr(l08, name, logged)


def _monitors(**changed):
    """Four built monitors of the hand example, with some ALT hits or monitors replaced."""
    monitors = {}
    for side, hits in {**HITS, **changed}.items():
        monitors[side] = hits
        if isinstance(hits, list):
            cohorts = {d0.ALT: np.array(hits), d0.HOLD: np.array(HELD[side])}
            monitors[side] = r0.Monitor(r0.COMPLETE, None, cohorts)
    return monitors


def _poison(rows, absent):
    """Copy of the rows or paths with NaN in every absent column."""
    rows = rows.copy()
    rows[..., list(absent)] = np.nan
    return rows


def _levels(values):
    """(n, 375) scores constant per path from the first scored tick, -inf before it."""
    scores = np.repeat(np.array(values, dtype=float)[:, None], d0.TICKS, axis=1)
    scores[:, :m0.FIRST_TICK - 1] = -np.inf
    return scores


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """Smoke table of the linear cell and the logged calls behind it."""
    calls, path = [], tmp_path_factory.mktemp("l08") / "l08.csv"
    with pytest.MonkeyPatch.context() as patch:
        for name in ("mask_patterns", "fit_arm", "draw_paths", "measure"):
            _spy(patch, name, calls)
        assert l08.main(["--smoke", "--cell", CELL, "--device", "cpu", "--output", str(path)]) == 0
    return pd.read_csv(path, float_precision="round_trip"), calls


def test_patterns_and_role_keys_are_fixed(monkeypatch):
    world_id, calls = PROTOCOL.pilot.world_id, []
    rng = d0._rng(e0.SEED, s1._PATTERN_KEY, world_id, 1)
    second = tuple(sorted(rng.choice(d0.OBS_DIM, 16, replace=False).tolist()))
    expected = {l08.PATTERN_0: s1.absent_columns(world_id), l08.PATTERN_1: second}
    assert l08.mask_patterns(world_id) == l08.mask_patterns(world_id) == expected
    for name in ("sample_rows", "sample_pair"):
        _spy(monkeypatch, name, calls)
    norm, paths = l08.draw_paths(CELL, r0.SMOKE)
    bases = {d0.CAL: 19, d0.HOLD: 4, d0.ALT: 2}
    found = [(d0.ALT if name == "sample_pair" else args[1], options["replicate"])
             for name, args, options, _ in calls]
    assert found == [(d0.NORM, 4), *((role, 30000 + base) for role, n in bases.items()
                                     for base in range(n))]
    target = calls[-1][1][1]
    assert (target.kind, target.kl_alt_null) == (d0.MEAN, d0.KL_LEVELS[1])
    other_norm, other = l08.draw_paths(d0.NONLINEAR_SHARED, r0.SMOKE)
    np.testing.assert_array_equal(norm[:, ::2], other_norm[:, ::2])
    for role in bases:
        np.testing.assert_array_equal(paths[role][..., ::2], other[role][..., ::2])
    monkeypatch.setattr(s1, "absent_columns", lambda world_id: second)
    with pytest.raises(ValueError, match="duplicates"):
        l08.mask_patterns(world_id)


def test_absent_values_reach_no_learned_score(monkeypatch, tmp_path):
    calls, seen, forward = [], set(), j0.FeatureEncoder.forward
    _spy(monkeypatch, "fit_arm", calls)
    rows, (norm, paths) = a1._fit_rows(CELL, PROFILE), l08.draw_paths(CELL, r0.SMOKE)
    fitted = {arm: l08.fit_encoder(arm, rows, PROFILE, 0, "cpu") for arm in l08.ARMS}
    e0._save_checkpoints(tmp_path / "fits", {args[0]: fit for _, args, _, fit in calls}, {})

    def logged(self, values, missing, columns):
        """Record the columns of one encoder call."""
        seen.add(tuple(np.asarray(columns).tolist()))
        return forward(self, values, missing, columns)

    monkeypatch.setattr(j0.FeatureEncoder, "forward", logged)
    pretrain, alphas = rows[d0.PRETRAIN], r0.SMOKE.alphas
    for absent in l08.mask_patterns(PROFILE.world_id).values():
        seen.clear()
        poisoned = {role: _poison(x, absent) for role, x in paths.items()}
        for readout in READOUTS:
            for arm, (fields, model, normalizer) in fitted.items():
                (found, encode), (other_found, other) = (
                    l08.absent_readout(readout, fields, model, normalizer, x, absent, "cpu")
                    for x in (pretrain, _poison(pretrain, absent)))
                state, original = s1.absent_arm(
                    (("fits", readout.name), arm), tmp_path, pretrain, absent, "cpu")
                assert found == other_found and found["state_sha256"] == state
                np.testing.assert_array_equal(encode(norm), original(norm))
                np.testing.assert_array_equal(encode(norm), other(_poison(norm, absent)))
                assert not np.allclose(encode(norm), encode(norm + 1.0))
            clean, changed = (
                l08.measure(*owner, False, alphas).monitor(m0.MEAN_BANK, ALPHA)
                for owner in ((encode, {}, norm, paths),
                              (other, {}, _poison(norm, absent), poisoned)))
            assert clean.threshold.boundary == changed.threshold.boundary
            for role in (d0.HOLD, d0.ALT):
                np.testing.assert_array_equal(clean.hits[role], changed.hits[role])
        assert seen == {tuple(np.setdiff1d(np.arange(d0.OBS_DIM), absent).tolist())}


def test_threshold_is_the_clean_cal_of_its_own_condition(monkeypatch):
    norm = np.random.default_rng(0).normal(size=(8, 3))
    paths = {d0.CAL: _levels(range(1, 20)), d0.HOLD: _levels([1000] * 4),
             d0.ALT: _levels([0, 0])}
    paths[d0.ALT][:, 99], paths[d0.ALT][:, 129] = 15.0, 20.0

    def scored(encode, reference, cohort, stratum, nonlinear):
        """Take the encoded cohort itself as its mean-bank scores."""
        assert stratum == d0.CLEAN
        np.testing.assert_allclose(reference.center, encode(norm).mean(axis=0))
        return {m0.MEAN_BANK: encode(cohort)}, np.full(len(cohort), m0.OK)

    monkeypatch.setattr(r0, "_score", scored)
    for gain in (1.0, 2.0):
        screened = l08.measure(lambda rows: gain * rows, {}, norm, paths, False, (ALPHA,))
        monitor = screened.monitor(m0.MEAN_BANK, ALPHA)
        assert monitor.threshold.boundary == 19.0 * gain
        assert monitor.hits[d0.ALT].tolist() == [130, 130]
        assert monitor.hits[d0.HOLD].tolist() == [65] * 4


def test_hand_computed_interaction_on_shared_bases():
    fields, bases = l08.compare(_monitors(), 4)
    deltas = [10.0, -115.0, 0.0, 124.0]
    assert [row["interaction_loss"] for row in bases] == deltas
    assert [row["arm_masked_outcome"] for row in bases] == [
        "USEFUL", "USEFUL", "NO_ALARM", "PREALARM"]
    assert [row["arm_full_outcome"] for row in bases] == ["USEFUL", "USEFUL", "LATE", "USEFUL"]
    assert [row["reference_masked_loss"] for row in bases] == [20.0, 125.0, 125.0, 1.0]
    assert (fields["status"], fields["n_pairs"], fields["deff"]) == (r0.COMPLETE, 4, r0.DEFF)
    expected = paired_contrast(np.array(deltas), np.zeros(4))
    assert fields["delta"] == pytest.approx(4.75)
    assert fields["se"] == pytest.approx(expected["se"])
    assert [fields[f"{side}_hold_risk"] for side in l08.SIDES] == [0.25, 0.0, 0.5, 0.75]
    assert [fields[f"{side}_n_cap"] for side in l08.SIDES] == [2, 1, 2, 1]
    assert [fields[f"arm_masked_{name}"] for name in (
        "n_useful", "n_prealarm", "n_late", "n_no_alarm")] == [2, 1, 0, 1]
    caps = "arm_n_both_cap", "reference_n_both_cap", "n_all_cap", "n_headroom"
    assert [fields[name] for name in caps] == [1, 1, 1, 3]
    assert fields["headroom"] == l08.HEADROOM


def test_unresolved_side_withholds_the_interaction():
    fields, bases = l08.compare(_monitors(reference_full=[140, 0, -1, 126]), 4)
    assert (fields["status"], fields["n_pairs"]) == (r0.PAIR_INVALID, 3)
    assert "delta" not in fields and "headroom" not in fields
    assert fields["reference_full_n_invalid"] == 1
    assert [row["status"] for row in bases] == [
        r0.COMPLETE, r0.PAIR_INVALID, r0.COMPLETE, r0.COMPLETE]
    assert bases[1]["reference_full_outcome"] == "INVALID"
    assert np.isnan(bases[1]["interaction_loss"])
    unusable = r0.Monitor(r0.CAL_DEGENERATE)
    fields, bases = l08.compare(_monitors(reference_masked=unusable), 4)
    assert (fields["status"], fields["n_pairs"]) == (r0.PAIR_UNUSABLE, 0)
    assert fields["reference_masked_status"] == r0.CAL_DEGENERATE and "delta" not in fields
    assert fields["arm_n_both_cap"] == 1 and "reference_n_both_cap" not in fields
    assert [row["arm_full_loss"] for row in bases] == [10.0, 5.0, 125.0, 1.0]


def test_zero_interaction_without_headroom_is_labeled():
    capped = {side: [-1, 100, 260, 250] for side in l08.SIDES}
    fields, _ = l08.compare(_monitors(**capped), 4)
    assert (fields["status"], fields["delta"], fields["se"]) == (r0.COMPLETE, 0.0, None)
    assert (fields["n_all_cap"], fields["n_headroom"]) == (4, 0)
    assert fields["headroom"] == l08.NO_HEADROOM


def test_smoke_shares_fits_and_paths_across_conditions(smoke):
    table, calls = smoke
    assert [name for name, *_ in calls] == [
        "mask_patterns", *["fit_arm"] * 4, "draw_paths", *["measure"] * 24]
    assert [args[0] for name, args, *_ in calls if name == "fit_arm"] == list(l08.ARMS)
    measured = [args for name, args, *_ in calls if name == "measure"]
    assert all(args[2] is measured[0][2] and args[3] is measured[0][3] for args in measured)
    assert list(table) == list(l08.COLUMNS) and set(table["status"]) == {r0.COMPLETE}
    assert table["record"].value_counts().to_dict() == {
        l03.FIT: 24, r0.ARM: 24, l08.BASE: 24, l08.INTERACTION: 12}
    bases = table[table["record"] == l08.BASE]
    sides = [bases[f"{side}_loss"] for side in l08.SIDES]
    np.testing.assert_allclose(
        bases["interaction_loss"], (sides[0] - sides[1]) - (sides[2] - sides[3]))
    rows = table[table["record"] == l08.INTERACTION].set_index(KEY)
    means = bases.groupby(KEY)["interaction_loss"].mean()
    np.testing.assert_allclose(rows["delta"], means.loc[rows.index])
    arms = table[table["record"] == r0.ARM].set_index(["pattern", "readout", "arm"])
    for (pattern, readout, reference, _), row in rows.iterrows():
        owners = ((pattern, l08.JEPA), (l08.NO_ABSENCE, l08.JEPA), (pattern, reference),
                  (l08.NO_ABSENCE, reference))
        for side, (condition, arm) in zip(l08.SIDES, owners):
            for name in ("mean_loss", "hold_risk"):
                assert row[f"{side}_{name}"] == arms.loc[(condition, readout, arm), name]


def test_complete_fit_rows_repeat_l04(smoke):
    fits = smoke[0][smoke[0]["record"] == l03.FIT]
    _, records = l03.freeze_arms(CELL, PROFILE, 0, device="cpu", factorial=True)
    expected = {(row["readout"], row["arm"]): row for row in records}
    shared = ["state_sha256", "normalizer_sha256", "fitted_pretrain_sha256",
              "initial_encoder_sha256", "pretrain_sha256", "pre_dev_sha256",
              "checkpoint_epoch", "updates", "budget_updates", "epochs_scored"]
    for row in fits[fits["pattern"] == l08.NO_ABSENCE].to_dict("records"):
        other = expected[row["readout"], row["arm"]]
        assert [row[name] for name in shared] == [other[name] for name in shared]
        if row["readout"] != MEAN_8.name:
            assert row["readout_sha256"] == other["readout_sha256"]
    assert set(fits.groupby("arm")["state_sha256"].nunique()) == {1}
    pooled = fits["readout"] == MEAN_8.name
    assert fits.loc[pooled, "readout_sha256"].isna().all()
    assert set(fits[~pooled].groupby("arm")["readout_sha256"].nunique()) == {3}

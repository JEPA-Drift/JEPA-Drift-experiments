"""Focused L03 runner checks; run `python -m pytest` from the repository root."""
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l03 as l03
from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL, Unit
from experiments.masked_night_train import INCOMPLETE_NONFINITE, Checkpoint, FitResult

KEY = ["bank", "alpha", "target_kind", "kl_alt_null", "stratum"]


def test_smoke_table_is_labeled_paired_and_consistent(tmp_path):
    output = tmp_path / "l03.csv"
    command = ["--smoke", "--cell", d0.NONLINEAR_SHARED, "--device", "cpu", "--output"]
    assert l03.main([*command, str(output)]) == 0
    table = pd.read_csv(output, float_precision="round_trip")
    assert list(table) == list(l03.COLUMNS) and set(table["status"]) == {r0.COMPLETE}
    for name, value in (("source", "SYNTHETIC_MTAB"), ("scope", l03.SMOKE_ONLY),
                        ("world_id", PROTOCOL.smoke_world_id), ("init_id", 0)):
        assert set(table[name]) == {value}
    fits, arms, contrasts = (
        table[table["record"] == name] for name in (l03.FIT, r0.ARM, r0.CONTRAST))
    assert (len(fits), len(arms), len(contrasts)) == (7, 168, 104)
    assert dict(zip(fits["arm"], fits["dim"])) == {arm.name: arm.dim for arm in PROTOCOL.arms}
    assert set(table.loc[~table["dim_matched"], "arm"]) == {"RAW"}
    assert set(contrasts["readout"]) == set(contrasts["reference_readout"]) == {"TOKEN_PCA"}
    assert set(zip(contrasts["arm"], contrasts["reference_arm"])) == {
        (a0.JEPA, a0.SHUFFLED_JEPA), (a0.JEPA, a0.RECONSTRUCTION)}
    alt = arms[arms["role"] == d0.ALT]
    parts = alt[["n_prealarm", "n_useful", "n_late", "n_no_alarm", "n_invalid"]].sum(axis=1)
    assert (parts == r0.SMOKE.n_alt).all()
    assert len(alt[["target_kind", "kl_alt_null"]].drop_duplicates()) == len(PROTOCOL.targets)
    measured = alt.set_index(["arm", *KEY])
    for metric, column in ((r0.LOSS, "mean_loss"), (r0.USEFUL, "useful_recall"),
                           (r0.PREALARM, "prealarm_rate")):
        for row in contrasts[contrasts["metric"] == metric].itertuples():
            key = tuple(getattr(row, name) for name in KEY)
            left, right = (measured.loc[(arm, *key), column]
                           for arm in (row.arm, row.reference_arm))
            assert row.delta == pytest.approx(left - right)
    with pytest.raises(FileExistsError):
        l03.main([*command, str(output)])


def test_arms_are_matched_and_frozen_before_heldout_roles(monkeypatch):
    roles, draw = [], a1.sample_rows

    def record(world, role, n, **options):
        roles.append(role)
        return draw(world, role, n, **options)

    monkeypatch.setattr(a1, "sample_rows", record)
    monkeypatch.setattr(r0, "_draw", lambda *args: pytest.fail("opened a held-out role"))
    profile = r0.SMOKE.profile
    encoders, records = l03.freeze_arms(d0.LINEAR_SHARED, profile, 1, device="cpu")
    assert roles == [d0.PRETRAIN, d0.PRE_DEV]
    rows, fits = a1._fit_rows(d0.LINEAR_SHARED, profile), {row["arm"]: row for row in records}
    pretrain = rows[d0.PRETRAIN]
    shuffled = a0.shuffle_columns(pretrain, d0.PRETRAIN, e0.SEED, profile.world_id)
    generator = a0.initial_generator(e0.SEED, profile.world_id, 1)
    initial = a0._random_encoder(generator, e0.ARCHITECTURE).state_dict()
    for arm in a0.ARMS:
        fit, trained = fits[arm], arm != a0.FROZEN_RANDOM
        fitted = shuffled if arm == a0.SHUFFLED_JEPA else pretrain
        assert fit["fitted_pretrain_sha256"] == a0.array_sha256(fitted)
        assert fit["initial_encoder_sha256"] == a0.state_sha256(initial)
        assert fit["checkpoint_epoch"] == fit["epochs_scored"] == 2 * trained
        assert fit["updates"] == fit["budget_updates"] == 8 * trained
        embedding = encoders["TOKEN_PCA", arm][2](pretrain)
        assert embedding.shape == (64, 8)
        np.testing.assert_allclose(embedding.mean(axis=0), 0.0, atol=1e-9)


def test_failed_arm_has_no_measurements_or_contrasts(monkeypatch):
    real = l03.fit_arm

    def fail_jepa(arm, *args, **options):
        result = real(arm, *args, **options)
        if arm != a0.JEPA:
            return result
        fit = replace(result.fit, status=INCOMPLETE_NONFINITE, checkpoint=None)
        return replace(result, fit=fit, digests={**result.digests, "checkpoint": None})

    monkeypatch.setattr(l03, "fit_arm", fail_jepa)
    table, _ = l03.run_cell(d0.LINEAR_SHARED, None, device="cpu")
    jepa = table[table["arm"] == a0.JEPA]
    assert set(jepa.loc[jepa["record"] != r0.CONTRAST, "status"]) == {INCOMPLETE_NONFINITE}
    assert set(jepa.loc[jepa["record"] == r0.CONTRAST, "status"]) == {r0.PAIR_UNUSABLE}
    empty = ["boundary", "hold_risk", "mean_loss", "useful_recall", "n_alarm", "delta"]
    assert jepa[empty].isna().all().all()
    assert set(table.loc[table["arm"] != a0.JEPA, "status"]) == {r0.COMPLETE}


def test_early_alarm_is_the_first_hit_and_costs_the_full_cap():
    scores = np.zeros((1, d0.TICKS))
    scores[0, [9, 19, 130]] = 1.0, 2.0, 3.0
    threshold = r0.Threshold(1.0, 0.05, 0.05, (), {}, 19, d0.TICKS)
    assert r0.first_alarms(scores, threshold).tolist() == [20]
    hits = np.array([20, PROTOCOL.onset_tick, 250, 251, r0.NO_ALARM])
    fields = r0._outcome_fields(d0.ALT, hits)
    assert [fields[f"n_{name}"] for name in ("prealarm", "useful", "late", "no_alarm")] == [
        1, 2, 1, 1]
    assert fields["mean_loss"] == pytest.approx((4 * PROTOCOL.loss_cap + 1) / 5)
    assert (fields["useful_recall"], fields["mean_delay"]) == (0.4, 63.0)


def test_production_is_the_l01_recipe_and_refuses_other_runs(tmp_path):
    screen = l03.screen_for(PROTOCOL.pilot)
    recipe = screen.profile.recipe
    assert (recipe.n_pretrain, recipe.n_pre_dev, recipe.epochs, recipe.updates) == (
        8192, 2048, 40, 1280)
    assert (screen.n_norm, screen.n_cal, screen.n_hold, screen.n_alt) == (4096, 128, 256, 64)
    assert screen.profile.world_id == 101 and screen.alphas == (0.01, 0.025, 0.05)
    assert e0.SEED == PROTOCOL.seed and r0.SMOKE.profile.world_id == PROTOCOL.smoke_world_id
    for foreign in ((101, 0), e0.PRIMARY):
        with pytest.raises(ValueError, match="L01 Unit"):
            l03.screen_for(foreign)
    with pytest.raises(ValueError, match="unknown cell"):
        l03.run_cell("OTHER", Unit(101, 0), device="cpu")
    options = ["--cell", d0.LINEAR_SHARED, "--device", "cpu", "--output", str(tmp_path / "x")]
    for extra in ([], ["--world-id", "101"], ["--world-id", "0", "--init-id", "0"],
                  ["--smoke", "--world-id", "101", "--init-id", "0"]):
        with pytest.raises(SystemExit):
            l03.main([*options, *extra])
    early = Checkpoint(39, 1248, {}, None, {})
    fit = FitResult(r0.COMPLETE, early, (None,) * 40, 1280, 1280, 0.0)
    with pytest.raises(ValueError, match="last-epoch"):
        l03.check_final(a0.ArmResult(a0.JEPA, fit, recipe, 0, 101, {}, final=True), recipe)

"""Focused L04 factorial checks; run `python -m pytest` from the repository root."""
import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l03 as l03
from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as a0
from experiments.dec26_l4_l01 import Unit
from experiments.masked_night_train import extract

TOKEN_PCA, MEAN = "TOKEN_PCA", "MEAN"
KEY = ["bank", "alpha", "target_kind", "kl_alt_null", "stratum"]
SIDES = ["readout", "arm", "reference_readout", "reference_arm"]
PAIRS = {
    *((TOKEN_PCA, arm, MEAN, arm) for arm in a0.ARMS),
    *((readout, a0.JEPA, readout, reference) for readout in (TOKEN_PCA, MEAN)
      for reference in (a0.SHUFFLED_JEPA, a0.RECONSTRUCTION))}


def _spy(patch, name, calls):
    """Record the arguments and result of every call of one runner function."""
    real = getattr(l03, name)

    def logged(*args, **options):
        calls.append((args, real(*args, **options)))
        return calls[-1][1]

    patch.setattr(l03, name, logged)


def _smoke(path, *options):
    """Path of one published smoke table of the linear cell."""
    command = ["--smoke", "--cell", d0.LINEAR_SHARED, "--device", "cpu", "--output", str(path)]
    assert l03.main([*command, *options]) == 0
    return path


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """Factorial smoke CSV and the arm of every fit_arm call behind it."""
    fits = []
    with pytest.MonkeyPatch.context() as patch:
        _spy(patch, "fit_arm", fits)
        path = _smoke(tmp_path_factory.mktemp("l04") / "l04.csv", "--factorial")
    return path, [args[0] for args, _ in fits]


def test_one_fit_serves_both_readouts_and_the_contrast_keys(smoke):
    path, fitted = smoke
    assert fitted == list(a0.ARMS)
    table = pd.read_csv(path, float_precision="round_trip")
    assert list(table) == list(l03.L04_COLUMNS) and set(table["status"]) == {r0.COMPLETE}
    assert set(table["design"]) == {l03.FACTORIAL} and set(table["scope"]) == {l03.SMOKE_ONLY}
    fits, arms, contrasts = (
        table[table["record"] == name] for name in (l03.FIT, r0.ARM, r0.CONTRAST))
    assert (len(fits), len(arms), len(contrasts)) == (11, 264, 416)
    assert set(table.loc[~table["dim_matched"], "arm"]) == {"RAW"}
    assert dict(zip(fits["readout"], fits["readout_fit_role"])) == {
        TOKEN_PCA: d0.PRETRAIN, MEAN: l03.NOT_FITTED, l03.DIRECT: l03.NOT_FITTED}
    neural = fits[fits["readout"] != l03.DIRECT]
    for name in ("state_sha256", "normalizer_sha256", "fitted_pretrain_sha256"):
        assert neural[name].notna().all() and set(neural.groupby("arm")[name].nunique()) == {1}
    assert set(contrasts[SIDES].itertuples(index=False, name=None)) == PAIRS
    within = contrasts[contrasts["arm"] == contrasts["reference_arm"]]
    assert (within["state_sha256"] == within["reference_state_sha256"]).all()
    measured = arms[arms["role"] == d0.ALT].set_index(["readout", "arm", *KEY])
    losses = contrasts[(contrasts["role"] == d0.ALT) & (contrasts["metric"] == r0.LOSS)]
    assert len(losses) == 16 * len(PAIRS)
    for row in losses.itertuples():
        key = tuple(getattr(row, name) for name in KEY)
        left, right = (measured.loc[(*side, *key)] for side in (
            (row.readout, row.arm), (row.reference_readout, row.reference_arm)))
        assert row.delta == pytest.approx(left["mean_loss"] - right["mean_loss"])
        assert (row.hold_risk, row.reference_hold_risk) == (left["hold_risk"], right["hold_risk"])


def test_default_l03_table_is_the_same_part_of_the_factorial(smoke, tmp_path):
    factorial = pd.read_csv(smoke[0], dtype=str)
    default = pd.read_csv(_smoke(tmp_path / "l03.csv"), dtype=str)
    assert list(default) == list(l03.COLUMNS)
    kept = (factorial["readout"] != MEAN) & (factorial["reference_readout"] != MEAN)
    filled = ["setup_sha256", "state_sha256", "fitted_pretrain_sha256", "readout_sha256"]
    found = factorial.loc[kept, list(default)].reset_index(drop=True)
    pd.testing.assert_frame_equal(found.drop(columns=filled), default.drop(columns=filled))


def test_projection_is_pretrain_only_and_mean_is_the_pooled_encode(monkeypatch):
    latents, projections, models, fits = [], [], [], []
    for name, calls in (("column_latents", latents), ("fit_token_pca", projections),
                        ("restore_arm", models), ("fit_arm", fits)):
        _spy(monkeypatch, name, calls)
    monkeypatch.setattr(r0, "_draw", lambda *args: pytest.fail("opened a held-out role"))
    profile = r0.SMOKE.profile
    encoders, _ = l03.freeze_arms(d0.LINEAR_SHARED, profile, 0, device="cpu", factorial=True)
    assert {len(calls) for calls in (latents, projections, models, fits)} == {len(a0.ARMS)}
    pretrain = a1._fit_rows(d0.LINEAR_SHARED, profile)[d0.PRETRAIN]
    for i, arm in enumerate(a0.ARMS):
        (model, normalizer, rows, _), columns = latents[i]
        assert model is models[i][1] and normalizer is fits[i][1].fit.checkpoint.normalizer
        np.testing.assert_array_equal(rows, pretrain)
        assert projections[i][0][0] is columns
        pooled = encoders[MEAN, arm][2](pretrain)
        np.testing.assert_array_equal(pooled, extract(model, normalizer, pretrain))
        by_column = columns.reshape(len(pretrain), d0.OBS_DIM, -1)
        np.testing.assert_allclose(by_column.mean(axis=1), pooled, rtol=0, atol=1e-5)


def test_invalid_readout_fails_only_its_own_rows_and_contrasts(monkeypatch):
    models, real = [], l03.column_latents
    _spy(monkeypatch, "restore_arm", models)

    def broken(model, *args):
        latents = real(model, *args)
        return latents * np.nan if model is models[0][1] else latents

    monkeypatch.setattr(l03, "column_latents", broken)
    table, _ = l03.run_cell(d0.NONLINEAR_SHARED, None, device="cpu", factorial=True)
    assert models[0][0][0] == a0.JEPA
    failed = (table["readout"] == TOKEN_PCA) & (table["arm"] == a0.JEPA)
    pairs = failed & (table["record"] == r0.CONTRAST)
    assert set(table.loc[failed & ~pairs, "status"]) == {l03.READOUT_NONFINITE}
    assert set(table.loc[pairs, "status"]) == {r0.PAIR_UNUSABLE}
    assert set(table.loc[pairs, "reference_readout"]) == {TOKEN_PCA, MEAN}
    assert table.loc[failed, ["boundary", "mean_loss", "hold_risk", "delta"]].isna().all().all()
    assert table.loc[pairs, "reference_hold_risk"].notna().all()
    assert set(table.loc[~failed, "status"]) == {r0.COMPLETE}


def test_factorial_is_limited_to_the_pilot_unit(tmp_path):
    with pytest.raises(ValueError, match="factorial"):
        l03.run_cell(d0.LINEAR_SHARED, Unit(102, 0), device="cpu", factorial=True)
    command = ["--factorial", "--cell", d0.LINEAR_SHARED, "--device", "cpu", "--output",
               str(tmp_path / "x.csv")]
    for world_id, init_id in (("102", "0"), ("101", "1")):
        with pytest.raises(SystemExit):
            l03.main([*command, "--world-id", world_id, "--init-id", init_id])

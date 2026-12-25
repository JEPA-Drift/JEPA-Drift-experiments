"""Focused R0 runner checks; run `python -m pytest` from the repository root."""
import numpy as np
import pandas as pd
import pytest
import torch

from experiments import masked_night_data as d0
from experiments import masked_night_linear as c0
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0

CELL, KEY = d0.NONLINEAR_SHARED, ["bank", "target_kind", "kl_alt_null", "stratum"]


def _main(root, output, device="cpu"):
    return r0.main(["--cell", CELL, "--device", device, "--smoke", "--output", str(output),
                    "--e0-csv", str(root / "e0.csv"),
                    "--e0-checkpoint-dir", str(root / "private")])


def _world(nonlinear=True):
    return d0.make_world(e0.SEED, e0.SMOKE.world_id, nonlinear)


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    root = tmp_path_factory.mktemp("r0")
    assert e0.main(["--cell", CELL, "--device", "cpu", "--smoke", "--output",
                    str(root / "e0.csv"), "--checkpoint-dir", str(root / "private")]) == 0
    assert _main(root, root / "r0.csv") == 0
    return root


def test_smoke_table_is_complete_and_consistent(smoke):
    table = pd.read_csv(smoke / "r0.csv", float_precision="round_trip")
    assert list(table) == list(r0.COLUMNS) and set(table["status"]) == {r0.COMPLETE}
    arms, contrasts = (table[table["record"] == record] for record in (r0.ARM, r0.CONTRAST))
    assert (len(arms), len(contrasts)) == (168, 312)
    assert set(arms["arm"]) == set(e0.ARMS) and set(table["rank_level"]) == {0.05}
    assert (arms["boundary"] >= arms["stratum_boundary"]).all()
    cal, hold, alt = (arms[arms["role"] == role] for role in (d0.CAL, d0.HOLD, d0.ALT))
    assert cal[["n_alarm", "hold_risk"]].isna().all().all()
    assert (hold["hold_risk"] == hold["n_alarm"] / r0.SMOKE.n_hold).all()
    parts = alt[["n_prealarm", "n_useful", "n_late", "n_no_alarm", "n_invalid"]].sum(axis=1)
    assert (parts == r0.SMOKE.n_alt).all() and alt["mean_loss"].between(1, 125).all()
    assert (contrasts["n_pairs"] == contrasts["n_base"]).all()
    assert contrasts[["hold_risk", "reference_hold_risk"]].notna().all().all()
    assert (contrasts["deff"] == 1.0).all() and arms["deff"].isna().all()
    assert r0.setup_payload(r0.SMOKE)["deff"] == 1.0
    recall = alt.set_index(["arm", *KEY])["useful_recall"]
    for row in contrasts[contrasts["metric"] == r0.USEFUL].itertuples():
        key = tuple(getattr(row, name) for name in KEY)
        expected = recall[(a0.JEPA, *key)] - recall[(row.reference_arm, *key)]
        assert row.delta == pytest.approx(expected)


def test_private_scale_acts_on_the_source_after_onset():
    linear, nonlinear = (d0.sample_rows(_world(flag), d0.CAL, d0.TICKS)[None]
                         for flag in (False, True))
    assert r0.apply_stratum(linear, d0.CLEAN, False) is linear
    source = r0.apply_stratum(linear, d0.PRIVATE_SCALE_X2, False)
    observed = r0.apply_stratum(nonlinear, d0.PRIVATE_SCALE_X2, True)
    np.testing.assert_array_equal(source[:, 125:, 48:], 2.0 * linear[:, 125:, 48:])
    for before, after in ((linear, source), (nonlinear, observed)):
        np.testing.assert_array_equal(after[:, :125], before[:, :125])
        np.testing.assert_array_equal(after[:, :, :48], before[:, :, :48])
    observed[:, :, 1::2] = np.sinh(observed[:, :, 1::2])
    np.testing.assert_allclose(observed, source, rtol=1e-9)
    with pytest.raises(ValueError, match="unknown stratum"):
        r0.apply_stratum(linear, "OTHER", False)


def test_cohorts_use_their_declared_roles():
    world, key = _world(), (d0.ALT, d0.COVARIANCE, d0.KL_LEVELS[1])
    norm, cohorts = r0._draw(world, r0.SMOKE)
    np.testing.assert_array_equal(norm, d0.sample_rows(world, d0.NORM, 64, replicate=1))
    hold = d0.sample_rows(world, d0.HOLD, d0.TICKS, replicate=3)
    np.testing.assert_array_equal(cohorts[r0.HOLD_COHORT][3], hold)
    null, alt = d0.sample_pair(world, d0.make_target(world, *key[1:]), replicate=1)
    np.testing.assert_array_equal(cohorts[key][1], alt)
    assert len(cohorts) == 6 and (null != alt).any()


def test_foreign_e0_evidence_is_refused(smoke, tmp_path):
    csv, private, profile = smoke / "e0.csv", smoke / "private", r0.SMOKE.profile
    changed = tmp_path / "e0.csv"
    changed.write_bytes(csv.read_bytes() + b"\n")
    for path, cell, expected, match in (
            (csv, d0.LINEAR_SHARED, profile, "manifest cell"),
            (csv, CELL, r0.PRIMARY.profile, "manifest profile"),
            (changed, CELL, profile, "manifest csv_sha256")):
        with pytest.raises(ValueError, match=match):
            r0.load_e0(path, private, cell, expected)
    table, _ = r0.load_e0(csv, private, CELL, profile)
    states = table.drop_duplicates("arm").set_index("arm")["state_sha256"]
    pretrain = d0.sample_rows(_world(), d0.PRETRAIN, profile.recipe.n_pretrain)
    for arm in (a0.JEPA, c0.PCA):
        r0._restore(arm, private, pretrain, states[arm], torch.device("cpu"))
        for rows, state in ((pretrain + 1.0, states[arm]), (pretrain, states[a0.FROZEN_RANDOM])):
            with pytest.raises(ValueError, match="does not match"):
                r0._restore(arm, private, rows, state, torch.device("cpu"))


def test_unusable_arms_carry_a_status_and_no_values():
    paths = np.random.default_rng(0).standard_normal((2, d0.TICKS, d0.OBS_DIM))
    cohorts = {r0.CAL_COHORT: paths, r0.HOLD_COHORT: paths}
    sets, nan = {cohort: {"n_base": 2} for cohort in cohorts}, np.nan
    for status, encode in (
            (r0.NORM_NONFINITE, lambda rows: np.full((len(rows), 2), nan)),
            (r0.NORM_CONSTANT, lambda rows: np.ones((len(rows), 2))),
            (r0.CAL_INVALID, lambda rows: np.where(len(rows) > d0.TICKS, nan, rows[:, :2]))):
        screened = r0._measure(encode, {}, paths[0], cohorts, False, (0.05,))
        rows = list(r0._arm_rows(a0.JEPA, screened, sets, (0.05,)))
        assert len(rows) == 8 and {row["status"] for row in rows} == {status}
        assert not {"boundary", "n_alarm", "hold_risk"} & set().union(*rows)
        contrasts = list(r0._contrast_rows(dict.fromkeys(e0.ARMS, screened), sets, (0.05,)))
        assert {row["status"] for row in contrasts} == {r0.PAIR_UNUSABLE}
        assert not {"delta", "hold_risk"} & set().union(*contrasts)
    values = np.array([1.0, nan])
    pair = [{r0.LOSS: values}, {r0.LOSS: np.ones(2)}]
    assert r0._contrast(r0.LOSS, pair) == {"status": r0.PAIR_INVALID, "n_pairs": 1}


def test_design_effect_scales_the_interval_only(monkeypatch):
    left, right = np.array([1.0, 4.0, 2.0]), np.full(3, 3.0)
    pair, raw = [{r0.LOSS: left}, {r0.LOSS: right}], r0.paired_contrast(left, right)
    assert r0._contrast(r0.LOSS, pair) == {"status": r0.COMPLETE, "deff": 1.0, **raw}
    monkeypatch.setattr(r0, "DEFF", 4.0)
    wide = r0._contrast(r0.LOSS, pair)
    assert wide["deff"] == 4.0 and wide["se"] == pytest.approx(2.0 * raw["se"])
    assert (wide["n_pairs"], wide["delta"]) == (3, raw["delta"])
    for name in ("lo95", "hi95"):
        half = raw[name] - raw["delta"]
        assert wide[name] - wide["delta"] == pytest.approx(2.0 * half)
    flat = r0._contrast(r0.LOSS, [{r0.LOSS: right}, {r0.LOSS: right - 1.0}])
    assert [flat[name] for name in ("deff", "se", "lo95", "hi95")] == [4.0, None, None, None]
    assert flat["interval"] == "DEGENERATE_NO_INTERVAL"


def test_invalid_path_withholds_the_mean_delay():
    hits = np.array([d0.ONSET + 5, d0.ONSET + 15, 10, r0.NO_ALARM])
    assert r0._outcome_fields(d0.ALT, hits)["mean_delay"] == 10.0
    hits[3] = r0.INVALID
    fields = r0._outcome_fields(d0.ALT, hits)
    assert fields["mean_delay"] is None and np.isnan(fields["mean_loss"])
    counts = [fields[f"n_{name}"] for name in ("useful", "prealarm", "no_alarm", "invalid")]
    assert counts == [2, 1, 0, 1]


def test_existing_output_and_missing_device_are_refused(smoke, tmp_path, monkeypatch):
    before = (smoke / "r0.csv").read_bytes()
    monkeypatch.setattr(r0, "load_e0", lambda *args: pytest.fail("loaded"))
    with pytest.raises(FileExistsError):
        _main(smoke, smoke / "r0.csv")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(RuntimeError, match="CUDA"):
        _main(smoke, tmp_path / "r0.csv", device="cuda")
    assert (smoke / "r0.csv").read_bytes() == before and not list(tmp_path.iterdir())

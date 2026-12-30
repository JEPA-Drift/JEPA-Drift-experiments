"""Tests of the single-cell target readout on toy fits; no registered namespace is drawn."""
import hashlib
import json
import time
from typing import NamedTuple

import numpy as np
import pytest
import torch

from experiments import masked_night_target_readout as r1
from experiments.masked_night_data import (
    HEAD_DEV, HEAD_TRAIN, PRE_DEV, PRETRAIN, PRIVATE_COLUMNS, make_world, sample_rows)
from experiments.masked_night_jepa import MaskedJEPA
from experiments.masked_night_target_control import ARMS, FULL_ROW, TARGET_ONLY
from experiments.masked_night_tokens import Normalizer, fit_normalizer
from experiments.masked_night_train import COMPLETE, INCOMPLETE_NONFINITE, Recipe

CPU, PRIVATE = torch.device("cpu"), list(PRIVATE_COLUMNS)
TOY_RECIPE = Recipe(n_pretrain=64, n_pre_dev=32, batch_size=16, epochs=2, n_dev_masks=2)
TOY_ARCHITECTURE = {"width": 16, "latent": 8, "depth": 1, "heads": 2, "predictor_width": 8,
                    "use_reg": True}
SEED, START = 7, 500


class Cell(NamedTuple):
    """An untrained model with its normalizer, masks and head rows."""
    model: MaskedJEPA
    normalizer: Normalizer
    masks: tuple
    rows: dict


@pytest.fixture(scope="module")
def cell():
    """Toy world in which private columns are pure noise, so only a leak can predict them."""
    world = make_world(SEED, 3)
    model = MaskedJEPA(torch.Generator().manual_seed(0), **TOY_ARCHITECTURE)
    rows = {role: sample_rows(world, role, 1024) for role in (HEAD_TRAIN, HEAD_DEV)}
    return Cell(model.requires_grad_(False).eval(),
                fit_normalizer(sample_rows(world, PRETRAIN, 1024), PRETRAIN),
                r1.readout_masks(TOY_RECIPE.mask), rows)


def _read(cell, found, **rows):
    """Fill found from the same model in both arms, on the given or the toy head rows."""
    r1.read_cell({arm: cell.model for arm in ARMS}, cell.normalizer, cell.masks,
                 {**cell.rows, **rows}.__getitem__, CPU, found, {})
    return found


def _private_ratio(found):
    """Private-column MSE of FULL_ROW over that of the HEAD_TRAIN mean."""
    mse = found["columns"]["mse"]
    return np.take(mse[FULL_ROW], PRIVATE).mean() / np.take(mse[r1.CONSTANT], PRIVATE).mean()


def test_toy_oracle_recovers_the_known_difference_and_its_sign():
    rng = np.random.default_rng(0)
    weights = rng.standard_normal((64, 8))
    weights /= np.linalg.norm(weights, axis=1, keepdims=True)
    exact, noise = rng.standard_normal((2, 3000, 64, 8))
    values, observed = 2.0 + np.einsum("ncd,cd->nc", exact, weights), np.ones((3000, 64), bool)
    view = r1.View(values[2000:], observed[2000:], {})
    errors = []
    for outputs in (exact, noise):
        head = r1.fit_head(outputs[:2000], values[:2000], observed[:2000])
        errors.append(r1.squared_errors(head, outputs[2000:], view))
    contrast, columns = r1.compare({FULL_ROW: errors[0], TARGET_ONLY: errors[1]}, view.observed)
    swapped, _ = r1.compare({FULL_ROW: errors[1], TARGET_ONLY: errors[0]}, view.observed)
    assert contrast["mse"][FULL_ROW] < 1e-6
    assert contrast["difference"] == pytest.approx(1.0, abs=0.05)
    assert contrast["interval"][0] > 0.9 and swapped["difference"] == -contrast["difference"]
    assert contrast["rows_by_sign"] == {"negative": 0, "zero": 0, "positive": 1000}
    assert min(columns["mse"][TARGET_ONLY]) > 0.5


def test_interval_is_the_row_level_normal_interval():
    squared = {FULL_ROW: np.zeros((3, 64)), TARGET_ONLY: np.outer([1.0, 2.0, 3.0], np.ones(64))}
    contrast, _ = r1.compare(squared, np.ones((3, 64), bool))
    margin = 1.959963984540054 / np.sqrt(3.0)
    assert contrast["interval"] == pytest.approx([2.0 - margin, 2.0 + margin])
    assert (contrast["n_rows"], contrast["deff"]) == (3, 1.0)


def test_head_ignores_the_latent_scale_and_a_collapsed_arm_is_the_mean():
    rng = np.random.default_rng(1)
    outputs, values = rng.standard_normal((200, 64, 8)), rng.standard_normal((200, 64))
    view = r1.View(values, np.ones((200, 64), bool), {})
    found = [r1.squared_errors(r1.fit_head(part, *view[:2]), part, view)
             for part in (outputs, 100.0 * outputs, np.full_like(outputs, 0.1))]
    np.testing.assert_allclose(found[0], found[1], rtol=1e-6, atol=1e-9)
    np.testing.assert_allclose(found[2], np.square(values - values.mean(axis=0)), atol=1e-12)


@pytest.mark.parametrize("column", (0, 47, 63))
@pytest.mark.parametrize("value", (50.0, np.nan))
def test_no_column_reaches_its_own_outputs(cell, column, value):
    rows = cell.rows[HEAD_DEV][:32]
    changed = rows.copy()
    changed[:, column] = value
    base, found = (r1.predictor_outputs(cell.model, cell.normalizer, part, cell.masks, CPU)
                   for part in (rows, changed))
    np.testing.assert_array_equal(found[:, column], base[:, column])
    assert (found != base).any()


def test_private_noise_is_predicted_only_by_a_leak(cell, monkeypatch):
    found = _read(cell, {})
    assert _private_ratio(found) > 0.95
    assert found["contrast"]["interval"] == [0.0, 0.0]
    honest = r1.predictor_outputs

    def leak(model, normalizer, rows, masks, device):
        outputs = honest(model, normalizer, rows, masks, device)
        outputs[..., 0] = r1.standardize(normalizer, rows)[0]
        return outputs

    monkeypatch.setattr(r1, "predictor_outputs", leak)
    assert _private_ratio(_read(cell, {})) < 0.01


def test_missing_targets_are_counted_and_leave_both_arms(cell):
    dev = cell.rows[HEAD_DEV].copy()
    dev[0], dev[1, :10] = np.nan, np.nan
    found = _read(cell, {}, HEAD_DEV=dev)
    counts, contrast = found["counts"][HEAD_DEV], found["contrast"]
    assert (counts["missing_targets"], counts["rows_without_observed_target"]) == (74, 1)
    assert (contrast["n_rows"], contrast["excluded_rows"]) == (1023, 1)
    assert found["columns"]["observed"][:11] == [1022] * 10 + [1023]


@pytest.mark.parametrize("role, fill", ((HEAD_TRAIN, np.nan), (HEAD_DEV, np.inf)))
def test_invalid_rows_end_without_a_contrast(cell, role, fill):
    rows, found = cell.rows[role].copy(), {}
    rows[10:, 5] = fill
    with pytest.raises(r1.InvalidReadout):
        _read(cell, found, **{role: rows})
    assert HEAD_TRAIN in found["counts"] and "contrast" not in found


def test_nonfinite_outputs_are_counted_and_refused():
    outputs = np.zeros((4, 64, 8))
    outputs[1, 2, 3] = np.nan
    view = r1.View(np.zeros((4, 64)), np.ones((4, 64), bool), {TARGET_ONLY: outputs})
    assert r1.count_view(view)["nonfinite_outputs"] == {TARGET_ONLY: 1}
    with pytest.raises(r1.InvalidReadout, match="not finite"):
        r1.check_view(view, 0)


def _argv(path, *, seed=SEED, start=START, cell=None, digest=None, train=60.0, **changes):
    """Command line of a sealed toy registry in path, whose entries the changes replace."""
    spans = {role: [start + k, start + k + 1] for k, role in enumerate(r1.NAMESPACES)}
    body = {
        "schema": r1.REGISTRY_SCHEMA, "status": r1.APPROVED, "design": r1.design(),
        "cell": {"seed": seed, "world_id": r1.WORLD_ID, "init_id": 0, "nonlinear": False,
                 "namespaces": spans, **(cell or {})},
        "reserved_replicates": [{"name": "OTHER", "replicates": [100, 200]}],
        "reserved_streams": [[1, 151]], **changes}
    data = json.dumps(body).encode()
    (path / "registry.json").write_bytes(data)
    options = {
        "seed": seed, "replicate-start": start, "replicate-stop": start + 4,
        "registry": path / "registry.json", "device": "cpu", "record": path / "receipt.json",
        "registry-sha256": digest or hashlib.sha256(data).hexdigest(),
        "train-limit-seconds": train, "total-limit-seconds": 300.0}
    return [text for name, value in options.items() for text in (f"--{name}", str(value))]


@pytest.fixture
def toy(monkeypatch):
    """Toy sizes behind the command line."""
    monkeypatch.setattr(r1, "RECIPE", TOY_RECIPE)
    monkeypatch.setattr(r1, "ARCHITECTURE", TOY_ARCHITECTURE)
    monkeypatch.setattr(r1, "HEAD_ROWS", {HEAD_TRAIN: 128, HEAD_DEV: 96})


@pytest.mark.parametrize("options, message", (
    ({"start": 19090001}, "excluded canary"),
    ({"seed": 19099151}, "excluded canary"),
    ({"start": 198}, "OTHER"),
    ({"start": 18739998}, "ML04"),
    ({"reserved_streams": [[SEED, 151]]}, "is reserved"),
    ({"reserved_replicates": []}, "nonempty"),
    ({"cell": {"world_id": 152}}, "world_id"),
    ({"cell": {"namespaces": dict.fromkeys(r1.NAMESPACES, [500, 501])}}, "namespaces"),
    ({"digest": "0" * 64}, "sha256"),
    ({"design": {}}, "design"),
    ({"train": 200.0}, "limits")))
def test_refusals_leave_no_receipt(tmp_path, options, message):
    with pytest.raises(ValueError, match=message):
        r1.main(_argv(tmp_path, **options))
    assert not (tmp_path / "receipt.json").exists()


def test_toy_run_writes_one_complete_receipt(tmp_path, toy):
    assert r1.main(_argv(tmp_path)) == 0
    body = json.loads((tmp_path / "receipt.json").read_text())
    arms, readout = body["arms"], body["readout"]
    assert (body["status"], body["pair_status"]) == (COMPLETE, COMPLETE)
    for name in ("initial_sha256", "schedule_sha256"):
        assert arms[FULL_ROW][name] == arms[TARGET_ONLY][name]
    assert [body["rows"][role]["interval"][0] for role in r1.NAMESPACES] == [500, 501, 502, 503]
    assert len({drawn["sha256"] for drawn in body["rows"].values()}) == 4
    assert body["rows"][PRE_DEV]["sha256"] == body["pre_dev_sha256"]
    assert readout["contrast"]["n_rows"] == 96 and set(readout["heads"]) == set(ARMS)
    assert set(body["seconds"]) == {
        "fit_rows", "matched_fits", "restore", "head_fit", "evaluation", "receipt_write"}
    assert "--total-limit-seconds 300.0" in body["command"]
    assert {path.name for path in tmp_path.iterdir()} == {"registry.json", "receipt.json"}


def test_incomplete_pair_never_draws_the_head_roles(tmp_path, toy, monkeypatch):
    arms = {arm: r1.c0.ArmFit(arm, r1.c0.NOT_STARTED, None, {}) for arm in ARMS}
    pair = r1.c0.PairedFit(INCOMPLETE_NONFINITE, arms, dict.fromkeys(r1.p0.PAIR_DIGESTS))
    monkeypatch.setattr(r1.c0, "fit_pair", lambda *rows, **options: pair)
    assert r1.main(_argv(tmp_path)) == 1
    body = json.loads((tmp_path / "receipt.json").read_text())
    assert body["status"] == INCOMPLETE_NONFINITE and "contrast" not in body["readout"]
    assert not any("sha256" in body["rows"][role] for role in (HEAD_TRAIN, HEAD_DEV))


def test_training_bound_stops_the_fits_and_keeps_a_receipt(tmp_path, toy, monkeypatch):
    monkeypatch.setattr(r1.c0, "fit_pair", lambda *rows, **options: time.sleep(30.0))
    assert r1.main(_argv(tmp_path, train=0.2)) == 1
    body = json.loads((tmp_path / "receipt.json").read_text())
    assert (body["status"], body["stop_signal"]) == (r1.STOPPED, "SIGALRM")
    assert body["seconds"]["matched_fits"] < 10.0 and "counts" not in body["readout"]

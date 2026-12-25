"""Focused E0 checks; run `python -m pytest` from the repository root."""
import dataclasses
import hashlib
import itertools
import json
import shutil

import numpy as np
import pandas as pd
import pytest
import torch

from experiments import masked_night_data as d0
from experiments import masked_night_linear as c0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as run
from experiments import masked_night_train as j1

CELL = d0.NONLINEAR_SHARED
TRAINED = (a0.JEPA, a0.RECONSTRUCTION, a0.SHUFFLED_JEPA)


def _main(root):
    return run.main(["--cell", CELL, "--device", "cpu", "--smoke", "--output",
                     str(root / "e0.csv"), "--checkpoint-dir", str(root / "private")])


def _read(root):
    return pd.read_csv(root / "e0.csv", float_precision="round_trip")


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    root = tmp_path_factory.mktemp("e0")
    assert _main(root) == 0
    return root


def test_smoke_table_has_every_arm_and_role(smoke):
    table = _read(smoke)
    arm, pre_dev = table["arm"], table["role"] == d0.PRE_DEV
    trained = arm.isin(TRAINED)
    expected = list(itertools.product(run.ARMS, (d0.PRE_DEV, d0.NORM)))
    assert list(zip(arm, table["role"])) == expected and len(expected) == 14
    assert list(table) == list(run.COLUMNS) and table.notna().any().all()
    assert set(table["status"]) == set(table["fit_status"]) == {j1.COMPLETE}
    assert set(table["world_id"]) == {run.SMOKE.world_id} and set(table["cell"]) == {CELL}
    assert (table["dim"] == np.where(arm == c0.RAW, 64, 8)).all()
    assert (table["updates"] == np.where(trained, run.SMOKE.recipe.updates, 0)).all()
    assert (table["updates"] == table["budget_updates"]).all()
    assert (table["selected_mse"].notna() == (trained & pre_dev)).all()
    assert table["embedding_rank"].between(1, table["dim"]).all()
    assert (table["variance_min"] <= table["variance_max"]).all()
    assert (table.loc[arm == c0.MASKED_RIDGE, "ridge"] == 0.1).all()
    shuffled = table["fitted_pretrain_sha256"] != table["pretrain_sha256"]
    assert (shuffled == (arm == a0.SHUFFLED_JEPA)).all()
    assert sorted(path.name for path in smoke.iterdir()) == ["e0.csv", "private"]


def test_private_arms_restore_the_tabled_embeddings(smoke, tmp_path):
    table = _read(smoke).query("role == 'NORM'").set_index("arm")
    world = d0.make_world(run.SEED, run.SMOKE.world_id, nonlinear=True)
    rows = d0.sample_rows(world, d0.NORM, run.SMOKE.n_norm)
    for arm in a0.ARMS:
        identity, checkpoint, model = run.load_private_arm(smoke / "private", arm)
        embedding = j1.extract(model, checkpoint.normalizer, rows)
        assert a0.array_sha256(embedding) == table.loc[arm, "embedding_sha256"]
        assert a0.state_sha256(checkpoint.state) == table.loc[arm, "state_sha256"]
        assert (identity["arm"], identity["cell"]) == (arm, CELL)
        assert identity["recipe_sha256"] == table.loc[arm, "recipe_sha256"]
        assert identity["sets"][d0.NORM]["sha256"] == a0.array_sha256(rows)
    csv_sha256 = hashlib.sha256((smoke / "e0.csv").read_bytes()).hexdigest()
    assert identity["csv_sha256"] == csv_sha256
    assert (smoke / "private").stat().st_mode & 0o777 == 0o700
    private = shutil.copytree(smoke / "private", tmp_path / "private")
    with open(private / f"{a0.JEPA}.pt", "ab") as file:
        file.write(b"0")
    with pytest.raises(ValueError, match="digest"):
        run.load_private_arm(private, a0.JEPA)


def test_existing_outputs_are_refused(smoke, tmp_path, monkeypatch):
    before = (smoke / "e0.csv").read_bytes()
    with pytest.raises(FileExistsError):
        run.publish(_read(smoke), smoke / "e0.csv")
    monkeypatch.setattr(run, "run_cell", lambda *args, **options: pytest.fail("refit"))
    with pytest.raises(FileExistsError):
        _main(smoke)
    (tmp_path / "private").mkdir()
    with pytest.raises(FileExistsError):
        _main(tmp_path)
    assert (smoke / "e0.csv").read_bytes() == before
    assert not (tmp_path / "e0.csv").exists()


def test_failed_fits_keep_explicit_rows(tmp_path, monkeypatch):
    roles, sample_rows = [], run.sample_rows

    def logged(world, role, n):
        roles.append(role)
        return sample_rows(world, role, n)

    recipe = dataclasses.replace(run.SMOKE.recipe, learning_rate=1e30)
    monkeypatch.setattr(run, "SMOKE", dataclasses.replace(run.SMOKE, recipe=recipe))
    monkeypatch.setattr(run, "sample_rows", logged)
    assert _main(tmp_path) == 0 and roles == [d0.PRETRAIN, d0.PRE_DEV, d0.NORM]
    table = _read(tmp_path)
    trained = table["arm"].isin(TRAINED)
    failed = table[trained]
    assert len(table) == 14 and set(failed["status"]) == {j1.INCOMPLETE_NONFINITE}
    assert set(table.loc[~trained, "status"]) == {j1.COMPLETE}
    assert (failed["updates"] < failed["budget_updates"]).all()
    absent = ["selected_epoch", "selected_mse", "embedding_rank", "variance_mean",
              "state_sha256", "embedding_sha256"]
    assert failed[absent].isna().all().all()
    assert [path.name for path in (tmp_path / "private").glob("*.pt")] == ["FROZEN_RANDOM.pt"]
    with pytest.raises(ValueError, match=j1.INCOMPLETE_NONFINITE):
        run.load_private_arm(tmp_path / "private", a0.JEPA)


def test_interrupt_leaves_later_arms_unrun(tmp_path, monkeypatch):
    def stop(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(j1, "training_batches", stop)
    assert _main(tmp_path) == 130
    table = _read(tmp_path)
    assert list(table["status"]) == [j1.INCOMPLETE_INTERRUPTED] * 2 + [run.NOT_RUN] * 12
    assert table[["embedding_rank", "variance_mean"]].isna().all().all()
    manifest = json.loads((tmp_path / "private" / run.MANIFEST).read_text())
    assert list(manifest["learned"]) == [a0.JEPA]


def test_collapse_identity_and_device_are_explicit(tmp_path, monkeypatch):
    fields = run._embedding_fields(np.zeros((5, 8), dtype=np.float32))
    assert fields["status"] == run.COLLAPSED_EMBEDDING and fields["effective_rank"] is None
    assert run.PRIMARY.recipe == j1.Recipe() and run.PRIMARY.world_id == 0
    assert run.SMOKE.world_id != run.PRIMARY.world_id and run.LATENT_DIM == 8
    worlds = (d0.make_world(run.SEED, run.SMOKE.world_id, flag) for flag in (False, True))
    linear, nonlinear = (d0.sample_rows(world, d0.NORM, 4) for world in worlds)
    np.testing.assert_allclose(np.sinh(nonlinear[:, 1::2]), linear[:, 1::2])
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    options = ["--cell", CELL, "--device", "cuda", "--output", str(tmp_path / "e0.csv")]
    with pytest.raises(RuntimeError, match="CUDA"):
        run.main(options)
    with pytest.raises(SystemExit):
        run.main([*options, "--smoke"])
    assert not list(tmp_path.iterdir())

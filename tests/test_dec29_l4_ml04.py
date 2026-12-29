"""Focused ML04 checks on toy fits and planted arrays; run `python -m pytest`."""
import json
import re
from pathlib import Path

import numpy as np
import pytest
import torch

from experiments import dec28_l4_tangent_power as tp
from experiments import dec29_l4_ml02 as ml02
from experiments import dec29_l4_ml04 as ml04
from experiments import masked_night_predictor_view as a3b
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_train as j1
from experiments.masked_night_data import PRE_DEV, PRETRAIN
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION

CPU, MASKS = torch.device("cpu"), a3b.covering_masks(ml04.TOY_RECIPE.mask)


@pytest.fixture(scope="module")
def source():
    """One toy JEPA fit shared by the checks."""
    return ml04.toy_source()


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """Record of one smoke run from the command line."""
    path = tmp_path_factory.mktemp("ml04") / "smoke.json"
    assert ml04.main(["smoke", "--output", str(path), "--limit-seconds", "120"]) == 0
    with pytest.raises(FileExistsError):
        ml04.main(["smoke", "--output", str(path)])
    return json.loads(path.read_text())


def test_streams_are_declared_once_and_apart_from_other_sources():
    """The band meets no declared band, and no other source names a replicate inside it."""
    ml04.check_streams()
    used = list(ml04.STREAMS.values())
    assert len(set(used)) == len(used) and set(used) <= set(ml04.BAND)
    own = {Path(ml04.__file__).name, Path(__file__).name}
    literal = re.compile(r"(?<![\w.])18_?74\d_?\d{3}(?!\w|\.\d)")
    assert [path.name for folder in ("experiments", "tests")
            for path in (tp.ROOT / folder).rglob("*.py") if path.name not in own
            and literal.search(path.read_text(encoding="utf-8"))] == []


def test_affine_probe_recovers_a_planted_map_on_unseen_rows():
    """An affine target is predicted on new rows far below its variance."""
    draws = torch.Generator().manual_seed(0)
    inputs = torch.randn(400, 6, generator=draws)
    weights = torch.randn(6, 10, generator=draws)
    targets = (inputs @ weights + 2.0).unflatten(1, (5, 2))
    predict = ml04.fit_affine(inputs[:200], targets[:200])
    error = (predict(inputs[200:]) - targets[200:]).square().mean()
    assert float(error) < 1e-6 * ml04._variance(targets[200:])


def test_head_schedule_gives_every_mask_the_same_rows():
    """One multiple spends the original updates, and longer schedules only append to it."""
    recipe = ml04.TOY_RECIPE
    single, triple = (list(ml04.head_batches(recipe, 4, 7, n)) for n in (1, 3))
    assert (len(single), len(triple)) == (recipe.updates, 3 * recipe.updates)
    for first, second in zip(single, triple):
        np.testing.assert_array_equal(first[0], second[0])
    for start in range(0, len(triple), 4):
        group = triple[start:start + 4]
        assert [place for _, place in group] == [0, 1, 2, 3]
        assert all(np.array_equal(rows, group[0][0]) for rows, _ in group)
    with pytest.raises(ValueError, match="must divide"):
        next(ml04.head_batches(recipe, 3, 7, 1))


def test_an_unvisited_mask_head_keeps_its_weights(source, monkeypatch):
    """The common optimizer neither moves nor decays the head of a mask without a gradient."""
    model = j1.restore(source.checkpoint)
    view = ml04.make_views(
        model.online, lambda inputs: ml04.latents_of(model.teacher, inputs),
        source.checkpoint.normalizer, {"train": source.rows[PRETRAIN]}, MASKS, CPU)["train"]
    heads = ml04.MaskMLPs(view, torch.Generator().manual_seed(0))
    before = a0._cpu_state(heads)
    batches = [(np.arange(16), 0)] * ml04.TOY_RECIPE.updates
    monkeypatch.setattr(ml04, "head_batches", lambda *args: iter(batches))
    assert [multiple for multiple, _ in ml04.train_heads(
        heads, view, ml04.TOY_RECIPE, 7, 1)] == [1]
    for name, tensor in heads.state_dict().items():
        assert torch.equal(tensor, before[name]) == (".0." not in name)


def test_original_arm_is_the_model_and_heads_never_read_dev(source):
    """ORIGINAL agrees with the A3 residual, and other DEV rows leave every TRAIN error alone."""
    dev = ml04.dev_rows(source, "TOY_DEV_PROBE", 40)
    first, second = (ml04.probe_teacher(
        source, source.checkpoint, rows, device=CPU, multiples=1) for rows in (dev, 2.0 * dev))
    model, place = j1.restore(source.checkpoint), MASKS[0].target
    residual = a3b.column_views(model, source.checkpoint.normalizer, dev, "cpu", MASKS)[1]
    expected = np.square(residual.reshape(40, 64, -1)[:, place].astype(float)).mean()
    assert first["arms"][0]["arm"] == ml04.ORIGINAL
    assert first["arms"][0]["dev_mse"] == pytest.approx(expected, rel=1e-4)
    for left, right in zip(first["arms"], second["arms"]):
        assert left["train_mse"] == right["train_mse"]
        assert left["dev_mse"] != right["dev_mse"]


def test_smoke_counts_work_and_pairs_dev_rows(smoke):
    """Trained heads spend equal budgets, and each delta follows from the per-mask errors."""
    probe, recipe = smoke["probe"], ml04.TOY_RECIPE
    work = {row["arm"]: row for row in probe["work"]}
    assert len(work) == 10 and len(probe["arms"]) == 10 * len(MASKS)
    for multiple in (1, 2, 3):
        for name in (ml04.MLP, ml04.SHARED):
            row = work[f"{name}_X{multiple}"]
            assert row["optimizer_updates"] == multiple * recipe.updates
            assert row["row_mask_presentations"] == multiple * recipe.updates * recipe.batch_size
    sizes = {arm: row["fitted_parameters"] for arm, row in work.items()}
    assert sizes["SHARED_PREDICTOR_X1"] == sizes["ORIGINAL"]
    assert sizes["AFFINE_LATENT"] == 4 * (44 * 8 + 1) * 20 * 8
    assert sizes["AFFINE_RAW"] == 4 * (44 + 1) * 20 * 8
    budget = smoke["budget"]
    for part, contrasts in ((probe, ml04.PROBE_CONTRASTS),
                            *((found, ml04.BUDGET_CONTRASTS)
                              for found in budget["references"].values())):
        assert [row["contrast"] for row in part["contrasts"]] == list(contrasts)
        for row in part["contrasts"]:
            means = {arm: np.mean([cell["dev_mse"] for cell in part["arms"] if cell["arm"] == arm])
                     for arm in row["terms"]}
            delta = sum(sign * means[arm] for arm, sign in row["terms"].items())
            assert row["delta"] == pytest.approx(delta, abs=1e-9) and row["n_base"] == 48
    assert [len(part["contrasts"]) for part in budget["own_teacher"].values()] == [2, 2]
    assert smoke["scope"] == "TOY_NOT_EVIDENCE" and smoke["status"] == ml04.COMPLETE


def test_long_fit_contains_the_short_fit(source):
    """The historical bound stays, and epoch 4 of the longer JEPA fit is the short state."""
    with pytest.raises(ValueError):
        j1.Recipe(epochs=41)
    assert ml04.LongRecipe(epochs=120).updates == 3 * j1.Recipe().updates
    for changes in ({"epochs": 121}, {"batch_size": 7}):
        with pytest.raises(ValueError):
            ml04.LongRecipe(**changes)
    found, states = ml04.fit_long(JEPA, source, device=CPU)
    assert found["short_state_equals_source"] is True and found["updates"] == 48
    assert [row["epoch"] for row in found["trajectory"]] == list(range(1, 13))
    assert [state.update for state in states.values()] == [16, 48]
    last = found["trajectory"][-1]["teacher"]
    assert last["change_from_last_epoch"] > 0.0 and last["change_from_short_fit"] > 0.0
    other, _ = ml04.fit_long(RECONSTRUCTION, source, device=CPU)
    assert "teacher" not in other["trajectory"][0]
    assert other["digests"]["initial_encoder"] == found["digests"]["initial_encoder"]
    assert other["operations"]["teacher_forwards"] == 0


def test_source_needs_the_recorded_state(tmp_path, monkeypatch):
    """The first cell loads after its digests agree, and a changed lock or file raises."""
    spec, lock = ml02.SMOKE, "0" * 64
    cell = spec.cells[0]
    rows, folder = ml02.train_rows(spec, cell), tmp_path / cell.name
    result = a0.fit_arm(
        JEPA, rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV,
        seed=ml02.TRAIN_SEED, world_id=cell.world, recipe=spec.recipe,
        architecture=spec.architecture, init_id=cell.init, final=True)
    folder.mkdir()
    path = folder / f"{JEPA}.pt"
    j1.save_checkpoint(result.fit.checkpoint, path)
    fit = {"status": result.fit.status, "digests": result.digests, "operations": {},
           "file_sha256": ml02.e0._sha256(path.read_bytes())}
    ml02.write_json(tmp_path / f"{cell.name}.json", {
        "schema": ml02.SCHEMA, "lock_sha256": lock, "cell": cell._asdict(),
        "fits": {JEPA: fit, RECONSTRUCTION: {"digests": {"checkpoint": "1"}}}})
    monkeypatch.setattr(ml02, "read_lock", lambda *args: (spec, {}))
    with pytest.raises(ValueError, match="first design cell"):
        ml04.load_source(tmp_path, tmp_path, lock)
    monkeypatch.setattr(ml04, "CELL", cell)
    found = ml04.load_source(tmp_path, tmp_path, lock)
    assert found.states == {JEPA: result.digests["checkpoint"], RECONSTRUCTION: "1"}
    with pytest.raises(ValueError, match="source lock"):
        ml04.load_source(tmp_path, tmp_path, "1" * 64)
    with open(path, "ab") as file:
        file.write(b"0")
    with pytest.raises(ValueError, match="JEPA file sha256"):
        ml04.load_source(tmp_path, tmp_path, lock)

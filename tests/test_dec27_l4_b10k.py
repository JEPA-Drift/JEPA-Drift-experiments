"""Focused B10-K checks on the reduced smoke world; run `python -m pytest` from the root."""
import json
import shutil
import stat
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import torch

from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l13 as l13
from experiments import dec26_l4_l24 as l24
from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_b10k as b10k
from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import primary_recipe
from experiments.masked_night_linear import PCA, fit_pca
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA, array_sha256, shuffle_columns)
from experiments.masked_night_train import INCOMPLETE_NONFINITE

ARMS, SMOKE = (JEPA, RECONSTRUCTION, SHUFFLED_JEPA, PCA), ("--smoke", "--device", "cpu")
WORLD, COMMIT = b10k.SMOKE_PROFILE.world_id, "0" * 40


def argv(root, *unit):
    """Command line of one run below root."""
    return [*unit, "--code-commit", COMMIT, "--output-dir", str(root / "published"),
            "--checkpoint-dir", str(root / "private")]


def digest(path):
    """SHA-256 of one file as it is now."""
    return e0._sha256(path.read_bytes())


def stage_of(root):
    """Published stage record of one run."""
    return json.loads((root / "published" / b10k.STAGE_JSON).read_text())


def load(root, stage_sha256=None):
    """Public reload of one smoke run, by default with its current stage digest."""
    stage_sha256 = stage_sha256 or digest(root / "published" / b10k.STAGE_JSON)
    return b10k.load_frozen(None, root / "published", root / "private",
                            stage_sha256=stage_sha256, device="cpu")


def load_resealed(root):
    """Inner reload that trusts the digests of changed files, so only their content can fail."""
    fit, manifest = root / "published" / b10k.FIT_CSV, root / "private" / e0.MANIFEST
    return b10k.load_views(b10k.unit_for(None, "cpu"), fit, root / "private",
                           fit_sha256=digest(fit), manifest_sha256=digest(manifest))


def edit_manifest(root, keys, value):
    """Set one nested manifest entry."""
    path = root / "private" / e0.MANIFEST
    manifest = json.loads(path.read_text())
    owner = manifest
    for key in keys[:-1]:
        owner = owner[key]
    owner[keys[-1]] = value
    path.write_text(json.dumps(manifest))


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """One published smoke run, the generator keys it drew and its fit_unit result."""
    root, drawn, fitted = tmp_path_factory.mktemp("b10k"), set(), []
    draw, fit = d0._draw_source, b10k.fit_unit

    def logged(world, role, n, replicate):
        """Record and forward one draw."""
        drawn.add((world.world_id, role, replicate))
        return draw(world, role, n, replicate)

    def kept(unit):
        """Record and return one fit."""
        fitted.append(fit(unit))
        return fitted[0]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(d0, "_draw_source", logged)
        patch.setattr(b10k, "fit_unit", kept)
        assert b10k.main(argv(root, *SMOKE)) == 0
    return SimpleNamespace(root=root, drawn=drawn, fitted=fitted[0], n_fits=len(fitted))


@pytest.fixture
def copied(smoke, tmp_path):
    """Editable copy of the smoke run."""
    shutil.copytree(smoke.root, tmp_path / "run")
    return tmp_path / "run"


def test_production_is_the_locked_design(monkeypatch):
    """Two worlds, one init, the W101 recipe at epoch 40, its device and the locked keys."""
    monkeypatch.setattr(b10k, "resolve_device", torch.device)
    original = l12.PRIMARY.screen.profile
    for world_id in (111, 112):
        unit = b10k.unit_for(world_id, "cuda:0")
        recipe = unit.profile.recipe
        assert (unit.profile.world_id, recipe.epochs, recipe.updates) == (world_id, 40, 1280)
        assert recipe == primary_recipe() == original.recipe
        assert e0.recipe_payload(unit.profile) == e0.recipe_payload(original)
        with pytest.raises(ValueError, match="device"):
            b10k.unit_for(world_id, "cpu")
    for foreign in (0, 101, 102, WORLD):
        with pytest.raises(ValueError, match="world_id"):
            b10k.unit_for(foreign, "cuda:0")
    assert (b10k.WORLD_IDS, b10k.INIT_ID) == ((111, 112), 0)
    assert {role: tuple(key) for role, key in b10k.LOCKED_KEYS.items()} == {
        d0.NORM: (d0.NORM, 3900000, 32), d0.CAL: (d0.CAL, 3910000, 512),
        d0.HOLD: (d0.HOLD, 3920000, 1024), d0.ALT: (d0.ALT, 3930000, 128)}
    last = max(key.first + key.n_base for key in b10k.LOCKED_KEYS.values())
    assert last <= b10k.DEV_FIRST < b10k.DEV_FIRST + 4 <= b10k.SMOKE_FIRST


def test_smoke_is_published_without_rows_states_or_paths(smoke):
    """Three reviewed files and a private 0700 directory; only fit and DEV keys were drawn."""
    published, private = smoke.root / "published", smoke.root / "private"
    stage, first = stage_of(smoke.root), b10k.SMOKE_FIRST
    assert {path.name for path in published.iterdir()} == {"fit.csv", "dev.csv", "stage.json"}
    assert {path.name for path in private.iterdir()} == {
        e0.MANIFEST, *(f"{arm}.pt" for arm in ARMS[:3])}
    assert stat.S_IMODE(private.stat().st_mode) == 0o700
    text = "".join(path.read_text() for path in published.iterdir())
    for name in (str(smoke.root), ".pt", e0.MANIFEST):
        assert name not in text
    assert (stage["status"], stage["stage"], stage["error"]) == (b10k.QUALIFIED, b10k.DEV, None)
    assert stage["fit_status"] == dict.fromkeys(ARMS, e0.COMPLETE)
    assert stage["probe_status"] == dict.fromkeys(ARMS, l24.PASS)
    assert stage["files"] == {name: digest(published / name) for name in ("fit.csv", "dev.csv")}
    assert stage["manifest_sha256"] == digest(private / e0.MANIFEST)
    assert set(stage["profile"]["seconds"]) == {b10k.FIT, b10k.RELOAD, b10k.DEV}
    assert set(stage["profile"]["encode_seconds"]) == set(ARMS) and smoke.n_fits == 1
    assert smoke.drawn == {(WORLD, d0.PRETRAIN, 0), (WORLD, d0.PRE_DEV, 0),
                           *((WORLD, d0.DIAG, first + offset) for offset in range(4))}
    with pytest.raises(FileExistsError):
        b10k.main(argv(smoke.root, *SMOKE))


def test_fits_repeat_the_historical_recipe(smoke):
    """Each state and readout equals the L13 fit, the shuffled control and the raw PCA fit."""
    table = pd.read_csv(smoke.root / "published" / b10k.FIT_CSV).set_index("arm")
    profile = b10k.SMOKE_PROFILE
    rows = a1._fit_rows(d0.LINEAR_SHARED, profile)
    _, encoders = l13.freeze_encoders(rows, profile, b10k.INIT_ID, "cpu")
    pretrain = rows[d0.PRETRAIN]
    shuffled = shuffle_columns(pretrain, d0.PRETRAIN, e0.SEED, WORLD)
    for arm in ARMS[:3]:
        for name in ("state_sha256", "readout_sha256", "normalizer_sha256",
                     "initial_encoder_sha256", "fitted_pretrain_sha256", "checkpoint_epoch"):
            assert table.loc[arm, name] == encoders[arm][0][name]
    fitted = {arm: array_sha256(pretrain) for arm in ARMS}
    fitted[SHUFFLED_JEPA] = array_sha256(shuffled)
    assert table["fitted_pretrain_sha256"].to_dict() == fitted
    assert table["updates"].tolist() == [8, 8, 8, 0] and set(table["dim"]) == {8}
    assert table.loc[PCA, "state_sha256"] == e0._linear(PCA, pretrain)[0]["state_sha256"]


def test_reload_gives_the_fitted_codes_and_a_cache_lineage(smoke):
    """Codes equal the stored fits, bad rows are refused and B01 accepts the lineage."""
    views, world = load(smoke.root), d0.make_world(e0.SEED, WORLD)
    pretrain = a1._fit_rows(d0.LINEAR_SHARED, b10k.SMOKE_PROFILE)[d0.PRETRAIN]
    expected = {arm: a3._token_pca(arm, smoke.root / "private", pretrain, "cpu")
                for arm in ARMS[:3]}
    expected[PCA] = fit_pca(pretrain, d0.PRETRAIN, 8).transform
    rows = d0.sample_rows(world, d0.DIAG, 5, replicate=1)
    assert tuple(views) == ARMS
    for arm, view in views.items():
        codes = view(rows)
        assert codes.shape == (5, 8) and codes.dtype == np.float64
        np.testing.assert_allclose(codes, expected[arm](rows), rtol=0.0, atol=1e-9)
        assert (view.fields["width"], view.fields["rank"]) == (8, 8)
        for bad in (rows * np.nan, rows[:, :63], rows.astype(np.float32)):
            with pytest.raises(ValueError, match="rows must"):
                view(bad)
    source, identities = b01._lineage(views, world)
    assert (source["world_id"], source["init_id"]) == (WORLD, 0) and tuple(identities) == ARMS


def test_dev_table_is_complete_and_causal(smoke):
    """Every view passes with each row as the current row, on the DEV keys of the smoke unit."""
    table = pd.read_csv(smoke.root / "published" / b10k.DEV_CSV, float_precision="round_trip")
    assert list(table) == list(b10k.DEV_COLUMNS) and tuple(table["arm"]) == ARMS
    for name, value in (("scope", "SMOKE_ONLY"), ("design", b10k.DESIGN), ("world_id", WORLD),
                        ("width", 8), ("rank", 8), ("encoder_fit_role", d0.PRETRAIN),
                        ("probe_first_replicate", b10k.SMOKE_FIRST), ("probed_rows", 16),
                        ("future_change", 0.0), ("other_rows_change", 0.0),
                        ("probe_status", l24.PASS)):
        assert set(table[name]) == {value}
    assert (table["row_alone_change"] <= l24.CROSS_SHAPE_RTOL).all()
    assert (table["current_response"] > l24.CROSS_SHAPE_RTOL).all()


def test_probe_covers_every_row():
    """A leak of one row after the cut passes a single L24 probe and fails the full one."""
    batches = b10k.draw_dev(b10k.unit_for(None, "cpu"))
    marker = batches[0, l24.PROBE_CUT + 4, 0]

    def leaky(rows):
        """Add the whole batch to the marked row only."""
        return rows + np.where(rows[:, :1] == marker, rows.sum(axis=0), 0.0)

    clean, leaking = (l24.FrozenView({}, encode, lambda z: z[:, :8])
                      for encode in (np.copy, leaky))
    assert b10k.qualify(clean, batches)["probe_status"] == l24.PASS
    assert l24.probe(leaking, batches)["probe_status"] == l24.PASS
    assert "future_change" in b10k.qualify(leaking, batches)["probe_status"]


def test_split_check_refuses_shared_and_nonfinite_rows():
    """A PRETRAIN row repeated in PRE_DEV or a missing value stops the run."""
    rows = b10k.fit_rows(b10k.unit_for(None, "cpu"))
    pretrain, pre_dev = rows[d0.PRETRAIN], rows[d0.PRE_DEV]
    shared, missing = pre_dev.copy(), pre_dev.copy()
    shared[3], missing[0, 0] = pretrain[5], np.nan
    for changed, message in ((shared, "distinct rows"), (missing, "must be finite")):
        with pytest.raises(ValueError, match=message):
            b10k.check_split({d0.PRETRAIN: pretrain, d0.PRE_DEV: changed})


@pytest.mark.parametrize("name, message", (
    ("published/stage.json", "stage sha256"), ("published/fit.csv", "fit.csv sha256"),
    ("published/dev.csv", "dev.csv sha256"), ("private/manifest.json", "manifest sha256"),
    ("private/JEPA.pt", "manifest digest")))
def test_changed_bytes_fail_against_the_reviewed_digest(smoke, copied, name, message):
    """One reviewed digest covers the stage, both tables, the manifest and every state."""
    reviewed = digest(smoke.root / "published" / b10k.STAGE_JSON)
    with open(copied / name, "ab") as file:
        file.write(b"\n")
    with pytest.raises(ValueError, match=message):
        load(copied, reviewed)


@pytest.mark.parametrize("keys, value, message", (
    (("world_id",), 101, "manifest world_id"),
    (("csv_sha256",), "x", "manifest csv_sha256"),
    (("recipe", "epochs"), 40, "manifest recipe"),
    (("learned", FROZEN_RANDOM), {}, "manifest arms"),
    (("learned", JEPA, "selected_epoch"), 1, "JEPA manifest budget"),
    (("learned", JEPA, "digests", "checkpoint"), "x", "JEPA manifest digests"),
    (("token_pca_sha256", RECONSTRUCTION), "x", "RECONSTRUCTION TOKEN_PCA digests")))
def test_resealed_manifest_still_fails_its_gates(copied, keys, value, message):
    """Identity, budget, state and readout are checked even if the file digests agree."""
    edit_manifest(copied, keys, value)
    with pytest.raises(ValueError, match=message):
        load_resealed(copied)


def test_resealed_foreign_state_fails(copied):
    """The shuffled state under the JEPA name is refused by its state digest."""
    private = copied / "private"
    shutil.copyfile(private / f"{SHUFFLED_JEPA}.pt", private / f"{JEPA}.pt")
    edit_manifest(copied, ("learned", JEPA, "file_sha256"), digest(private / f"{JEPA}.pt"))
    with pytest.raises(ValueError, match="JEPA manifest digests"):
        load_resealed(copied)


def test_failed_arm_is_published_and_never_reloaded(tmp_path, monkeypatch):
    """A nonfinite arm keeps its row and status, the others finish, and the world is refused."""
    real = l13.fit_arm

    def broken(arm, *args, **options):
        """Fit the arm, then drop the RECONSTRUCTION state as a nonfinite fit would."""
        result = real(arm, *args, **options)
        if arm != RECONSTRUCTION:
            return result
        fit = replace(result.fit, status=INCOMPLETE_NONFINITE, checkpoint=None)
        return replace(result, fit=fit, digests={**result.digests, "checkpoint": None})

    monkeypatch.setattr(l13, "fit_arm", broken)
    monkeypatch.setattr(b10k, "load_views", lambda *args, **options: pytest.fail("reloaded"))
    assert b10k.main(argv(tmp_path, *SMOKE)) == 1
    stage, published = stage_of(tmp_path), tmp_path / "published"
    table = pd.read_csv(published / b10k.FIT_CSV).set_index("arm")
    assert table.loc[RECONSTRUCTION, "status"] == INCOMPLETE_NONFINITE
    assert table["status"].to_dict() == stage["fit_status"] and len(table) == 4
    assert (stage["status"], stage["stage"]) == (b10k.FAILED, b10k.FIT)
    assert not (published / b10k.DEV_CSV).exists()
    with pytest.raises(ValueError, match="stage outcome"):
        load(tmp_path)


def test_failed_probe_is_published_and_unqualified(smoke, tmp_path, monkeypatch):
    """A probe failure keeps dev.csv with its status and exits nonzero."""
    real, status = l24.probe, "FAILED:future_change"
    monkeypatch.setattr(b10k, "fit_unit", lambda unit: smoke.fitted)
    monkeypatch.setattr(l24, "probe", lambda *args: {**real(*args), "probe_status": status})
    assert b10k.main(argv(tmp_path, *SMOKE)) == 1
    stage = stage_of(tmp_path)
    table = pd.read_csv(tmp_path / "published" / b10k.DEV_CSV)
    assert set(table["probe_status"]) == set(stage["probe_status"].values()) == {status}
    assert (stage["status"], stage["stage"]) == (b10k.FAILED, b10k.DEV)
    with pytest.raises(ValueError, match="stage outcome"):
        load(tmp_path)


def test_error_names_its_stage_without_its_message(smoke, tmp_path, monkeypatch):
    """An error propagates, and stage.json keeps the stage and type but no private text."""
    def fail(*args, **options):
        """Raise with a private path."""
        raise ValueError("/private/location")

    monkeypatch.setattr(b10k, "fit_unit", lambda unit: smoke.fitted)
    monkeypatch.setattr(b10k, "load_views", fail)
    with pytest.raises(ValueError, match="location"):
        b10k.main(argv(tmp_path, *SMOKE))
    stage = stage_of(tmp_path)
    assert (stage["status"], stage["stage"], stage["error"]) == (
        b10k.FAILED, b10k.RELOAD, "ValueError")
    assert "location" not in json.dumps(stage)


def test_cli_refuses_other_runs(tmp_path, monkeypatch):
    """Foreign worlds, mixed modes, another device and used paths stop before any fit."""
    monkeypatch.setattr(b10k, "fit_unit", lambda unit: pytest.fail("fitted"))
    device = "--device", "cpu"
    same = ["--output-dir", str(tmp_path / "private")]
    for command in (argv(tmp_path, *device), argv(tmp_path, "--world-id", "101", *device),
                    argv(tmp_path, "--world-id", "111", *SMOKE),
                    [*argv(tmp_path, *SMOKE), "--code-commit", "HEAD"],
                    [*argv(tmp_path, *SMOKE), *same]):
        with pytest.raises(SystemExit):
            b10k.main(command)
    with pytest.raises(ValueError, match="device"):
        b10k.main(argv(tmp_path, "--world-id", "112", *device))
    assert not list(tmp_path.iterdir())
    (tmp_path / "private").mkdir()
    with pytest.raises(FileExistsError):
        b10k.main(argv(tmp_path, *SMOKE))

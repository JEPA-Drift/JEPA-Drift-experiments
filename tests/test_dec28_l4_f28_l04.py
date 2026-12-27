"""Focused F28-L04-K checks on the reduced smoke world; run `python -m pytest` from the root."""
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
from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b10k as b10k
from experiments import dec27_l4_b15 as b15
from experiments import dec27_l4_input_center as ic
from experiments import dec28_l4_f28_l04 as l04
from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_linear import PCA
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA)
from experiments.masked_night_train import INCOMPLETE_NONFINITE, load_checkpoint, save_checkpoint

ARMS = (JEPA, RECONSTRUCTION, SHUFFLED_JEPA, FROZEN_RANDOM, PCA)
SMOKE, WORLD, COMMIT = ("--smoke", "--device", "cpu"), l04.SMOKE_WORLD, "0" * 40


def digest(path):
    """SHA-256 of one file as it is now."""
    return e0._sha256(path.read_bytes())


def argv(root, design, *unit):
    """Command line of one fit below root under a written design."""
    sha256 = json.loads(design.read_text())["design_sha256"]
    return ["fit", *unit, "--design", str(design), "--design-sha256", sha256,
            "--code-commit", COMMIT, "--output-dir", str(root / "published"),
            "--checkpoint-dir", str(root / "private")]


def stage_of(root):
    """Published stage record of one run."""
    return json.loads((root / "published" / b10k.STAGE_JSON).read_text())


def load(root, world_id=None, device="cpu", **changed):
    """Public reload of one run, by default with its current digests."""
    published = root / "published"
    digests = {"stage_sha256": digest(published / b10k.STAGE_JSON),
               "design_sha256": stage_of(root)["design_sha256"], **changed}
    return l04.load_frozen(world_id, published, root / "private", device=device, **digests)


def load_resealed(root, device="cpu"):
    """Inner reload that trusts the digests of changed files, so only their content can fail."""
    fit, manifest = root / "published" / b10k.FIT_CSV, root / "private" / e0.MANIFEST
    return l04.load_views(
        l04.unit_for(None, device), fit, root / "private", fit_sha256=digest(fit),
        design_sha256=stage_of(root)["design_sha256"], manifest_sha256=digest(manifest))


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
    """One design and one smoke run, with the generator keys each drew and the fit result."""
    root, fitted = tmp_path_factory.mktemp("f28_l04"), []
    drawn, draw, fit = [], d0._draw_source, l04.fit_unit

    def logged(world, role, n, replicate):
        """Record and forward one draw."""
        drawn.append((world.world_id, role, replicate))
        return draw(world, role, n, replicate)

    def kept(*args):
        """Record and return one fit."""
        fitted.append(fit(*args))
        return fitted[0]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(d0, "_draw_source", logged)
        patch.setattr(l04, "fit_unit", kept)
        assert l04.main(["design", "--output", str(root / "DESIGN.json")]) == 0
        by_design = len(drawn)
        assert l04.main(argv(root, root / "DESIGN.json", *SMOKE)) == 0
    return SimpleNamespace(root=root, design=root / "DESIGN.json", by_design=by_design,
                           drawn=set(drawn), fitted=fitted[0])


@pytest.fixture
def copied(smoke, tmp_path):
    """Editable copy of the smoke run."""
    shutil.copytree(smoke.root, tmp_path / "run")
    return tmp_path / "run"


def test_design_is_the_locked_protocol(smoke, monkeypatch):
    """Two worlds, the W101 recipe and device, epoch 40 for trained arms, locked readings."""
    design, original = json.loads(smoke.design.read_text()), l12.PRIMARY.screen.profile
    assert smoke.by_design == 0 and (design["world_ids"], design["init_id"]) == ([121, 122], 0)
    assert design["recipe"] == json.loads(json.dumps(e0.recipe_payload(original)))
    assert design["selected_epoch"] == {
        JEPA: 40, RECONSTRUCTION: 40, SHUFFLED_JEPA: 40, FROZEN_RANDOM: 0}
    assert [view["arm"] for view in design["views"]] == list(ARMS)
    assert len(set(design["initial_encoder_sha256"].values())) == 3
    comparison = design["comparison"]
    assert comparison["detector"] == "DIAGONAL_LR_JS" and comparison["operational_finalist"] is None
    assert (comparison["primary_endpoint"], comparison["separate_reading"]) == (
        "ORIENTATION_PLUS", "BASE_ANY")
    assert {name: (arm["center"], arm["latent"]) for name, arm in comparison["arms"].items()} == {
        "RAW": (None, ic.NORM_MEAN), "ODD_KNOWN": (ic.TRUE, ic.ZERO),
        "ODD_FIT1024": ("FIT1024", ic.ZERO)}
    assert l04.EPISODE in b15.CASES and l04.EPISODE.last == 189
    assert [name for name, part in comparison["inputs"].items() if not part["dim_matched"]] == [
        "PCA4"]
    monkeypatch.setattr(l04, "resolve_device", torch.device)
    for world_id in l04.WORLD_IDS:
        profile = l04.unit_for(world_id, "cuda:0").profile
        assert (profile.world_id, profile.recipe) == (world_id, original.recipe)
        assert (profile.recipe.epochs, profile.recipe.updates) == (40, 1280)
        with pytest.raises(ValueError, match="device"):
            l04.unit_for(world_id, "cpu")
    for foreign in (0, 101, 111, 113, WORLD):
        with pytest.raises(ValueError, match="world_id"):
            l04.unit_for(foreign, "cuda:0")


def test_roles_are_disjoint_closed_and_inside_the_band(smoke, monkeypatch):
    """No two roles share a replicate, and the run drew its fit and DIAG keys only."""
    l04.check_keys()
    first = l04.DEV_KEYS[WORLD][l04.PROBE].first
    offsets = (*range(4), 100, 200, 201, 300)
    assert smoke.drawn == {(WORLD, d0.PRETRAIN, 0), (WORLD, d0.PRE_DEV, 0),
                           *((WORLD, d0.DIAG, first + offset) for offset in offsets)}
    sizes = {name: key.n_base for name, key in l04.CLOSED_KEYS[121].items()}
    assert sizes == {"CENTER_FIT": 1, "NORM": 32, "CAL": 512, "HOLD": 1024, "HOLD_X1_5": 1024,
                     "HOLD_X3": 1024, "ALT": 128, "ALT_X1_5": 128, "ALT_X3": 128}
    plan = ic.Plan(l04.DESIGN, WORLD, l04.DEV_KEYS[WORLD])
    for role in (d0.CAL, d0.HOLD, d0.ALT):
        with pytest.raises(ValueError, match="closed"):
            ic.draw(plan, role, "SOURCE")
    for first, message in ((l04.CLOSED_KEYS[121][d0.CAL].first + 5, "distinct replicates"),
                           (3900000, "outside the band")):
        with monkeypatch.context() as patch:
            patch.setitem(l04.CLOSED_KEYS[121], d0.NORM, b01.Key(d0.NORM, first, 32))
            with pytest.raises(ValueError, match=message):
                l04.check_keys()


def test_smoke_is_published_without_rows_states_or_paths(smoke):
    """Four reviewed files and a private 0700 directory with four states."""
    published, private = smoke.root / "published", smoke.root / "private"
    stage, tables = stage_of(smoke.root), ("fit.csv", "dev.csv", "comparison.csv")
    assert {path.name for path in published.iterdir()} == {*tables, "stage.json"}
    assert {path.name for path in private.iterdir()} == {
        e0.MANIFEST, *(f"{arm}.pt" for arm in ARMS[:4])}
    assert stat.S_IMODE(private.stat().st_mode) == 0o700
    text = "".join(path.read_text() for path in published.iterdir())
    for name in (str(smoke.root), ".pt", e0.MANIFEST):
        assert name not in text
    assert (stage["status"], stage["stage"], stage["error"]) == (
        b10k.QUALIFIED, l04.COMPARISON, None)
    assert stage["fit_status"] == dict.fromkeys(ARMS, e0.COMPLETE)
    assert stage["probe_status"] == dict.fromkeys(ARMS, l24.PASS)
    assert stage["selected_epoch"] == {**dict.fromkeys(ARMS[:3], 2), FROZEN_RANDOM: 0}
    assert stage["files"] == {name: digest(published / name) for name in tables}
    with pytest.raises(FileExistsError):
        l04.main(argv(smoke.root, smoke.design, *SMOKE))


def test_five_views_repeat_the_l13_fits(smoke):
    """Every state and readout equals the L13 fit, and the reload gives width-8 codes."""
    table = pd.read_csv(smoke.root / "published" / b10k.FIT_CSV).set_index("arm")
    profile = l04.unit_for(None, "cpu").profile
    rows = a1._fit_rows(d0.LINEAR_SHARED, profile)
    _, encoders = l13.freeze_encoders(rows, profile, l04.INIT_ID, "cpu")
    for arm in ARMS[:4]:
        for name in ("state_sha256", "readout_sha256", "normalizer_sha256"):
            assert table.loc[arm, name] == encoders[arm][0][name]
    assert table.loc[PCA, "state_sha256"] == e0._linear(PCA, rows[d0.PRETRAIN])[0]["state_sha256"]
    assert table["updates"].tolist() == [8, 8, 8, 0, 0] and set(table["dim"]) == {8}
    views = load(smoke.root)
    assert tuple(views) == ARMS
    for view in views.values():
        assert view(rows[d0.PRE_DEV]).shape == (len(rows[d0.PRE_DEV]), 8)


def test_frozen_random_is_the_untrained_initial_encoder(smoke):
    """Zero updates, epoch 0, the replayed weights and a readout fitted on PRETRAIN rows."""
    fields = load(smoke.root)[FROZEN_RANDOM].fields
    initial = l04.initial_encoder_sha256(WORLD)
    assert (fields["checkpoint_epoch"], fields["updates"], fields["budget_updates"]) == (0, 0, 0)
    assert fields["state_sha256"] == fields["initial_encoder_sha256"] == initial
    assert fields["fitted_pretrain_sha256"] == fields["pretrain_sha256"]
    assert (fields["readout"], fields["readout_fit_role"], fields["checkpoint_rule"]) == (
        l12.TOKEN, d0.PRETRAIN, l24.NOT_APPLICABLE)


def test_changed_frozen_random_state_fails(copied):
    """Moved weights under a resealed file digest are refused by the state digest."""
    path = copied / "private" / f"{FROZEN_RANDOM}.pt"
    checkpoint = load_checkpoint(path)
    name = next(name for name, part in checkpoint.state.items() if part.is_floating_point())
    state = {**checkpoint.state, name: checkpoint.state[name] + 1.0}
    path.unlink()
    save_checkpoint(replace(checkpoint, state=state), path)
    edit_manifest(copied, ("learned", FROZEN_RANDOM, "file_sha256"), digest(path))
    with pytest.raises(ValueError, match="FROZEN_RANDOM manifest digests"):
        load_resealed(copied)


def test_jointly_edited_initial_digest_fails_against_the_replay(copied):
    """A table and manifest that agree on another initial encoder are refused."""
    fit, manifest = copied / "published" / b10k.FIT_CSV, copied / "private" / e0.MANIFEST
    for path in (fit, manifest):
        text = path.read_text()
        path.write_text(text.replace(l04.initial_encoder_sha256(WORLD), "f" * 64))
    edit_manifest(copied, ("csv_sha256",), digest(fit))
    with pytest.raises(ValueError, match="fit JEPA initial encoder"):
        load_resealed(copied)


@pytest.mark.parametrize("name, message", (
    ("published/stage.json", "stage sha256"), ("published/fit.csv", "fit.csv sha256"),
    ("published/comparison.csv", "comparison.csv sha256"),
    ("private/manifest.json", "manifest sha256"), ("private/FROZEN_RANDOM.pt", "manifest digest")))
def test_changed_bytes_fail_against_the_reviewed_digest(smoke, copied, name, message):
    """One reviewed digest covers the stage, the tables, the manifest and every state."""
    reviewed = digest(smoke.root / "published" / b10k.STAGE_JSON)
    with open(copied / name, "ab") as file:
        file.write(b"\n")
    with pytest.raises(ValueError, match=message):
        load(copied, stage_sha256=reviewed)


@pytest.mark.parametrize("keys, value, message", (
    (("world_id",), 121, "manifest world_id"), (("init_id",), 1, "manifest init_id"),
    (("design_sha256",), "x", "manifest design_sha256"),
    (("recipe", "epochs"), 40, "manifest recipe"),
    (("learned", FROZEN_RANDOM, "status"), "NOT_RUN", "FROZEN_RANDOM status and file"),
    (("learned", FROZEN_RANDOM, "updates"), 8, "FROZEN_RANDOM manifest budget"),
    (("learned", JEPA, "selected_epoch"), 1, "JEPA manifest budget"),
    (("token_pca_sha256", FROZEN_RANDOM), "x", "FROZEN_RANDOM TOKEN_PCA digests")))
def test_resealed_manifest_still_fails_its_gates(copied, keys, value, message):
    """World, design, budget and readout are checked even if the file digests agree."""
    edit_manifest(copied, keys, value)
    with pytest.raises(ValueError, match=message):
        load_resealed(copied)


def test_another_world_device_or_design_is_refused(smoke, monkeypatch):
    """A smoke publication is no production world, no GPU fit and no fit of another design."""
    with pytest.raises(ValueError, match="design sha256"):
        load(smoke.root, design_sha256="0" * 64)
    monkeypatch.setattr(l04, "resolve_device", torch.device)
    for world_id in l04.WORLD_IDS:
        with pytest.raises(ValueError, match="stage outcome"):
            load(smoke.root, world_id, "cuda:0")
    with pytest.raises(ValueError, match="fit JEPA device"):
        load_resealed(smoke.root, "cuda:0")


def test_changed_design_stops_before_any_draw(smoke, tmp_path, monkeypatch):
    """An edited choice, also under its own new digest, is refused before the fit."""
    monkeypatch.setattr(l04, "fit_unit", lambda *args: pytest.fail("fitted"))
    body = json.loads(smoke.design.read_text())
    body["comparison"]["alpha"] = 0.1
    edited = tmp_path / "DESIGN.json"
    edited.write_text(json.dumps(body))
    with pytest.raises(ValueError, match="design content sha256"):
        l04.main(argv(tmp_path, edited, *SMOKE))
    del body["design_sha256"]
    edited.write_text(json.dumps({**body, "design_sha256": l04.risk._json_sha256(body)}))
    with pytest.raises(ValueError, match="design comparison"):
        l04.main(argv(tmp_path, edited, *SMOKE))
    assert list(tmp_path.iterdir()) == [edited]


def test_comparison_covers_the_locked_grid_with_declared_access(smoke):
    """Only ODD_KNOWN follows the true center, at every scale and for PCA4 as well."""
    path = smoke.root / "published" / l04.COMPARISON_CSV
    table = pd.read_csv(path, float_precision="round_trip")
    assert list(table) == list(l04.COMPARISON_COLUMNS)
    grid = {(condition, label, arm) for condition in l04.SCALES for label in l04.INPUTS
            for arm in l04.ARMS}
    assert len(table) == len(grid) == 72
    assert set(zip(table["condition"], table["input"], table["arm"])) == grid
    assert (table["depends_on_truth"] == (table["arm"] == "ODD_KNOWN")).all()
    assert set(table.loc[~table["dim_matched"], "input"]) == {"PCA4"}
    assert set(table["status"]) == {l24.PASS}
    for word in ("alarm", "risk", "hit", "cutoff", "boundary", "delay", "loss"):
        assert not any(word in name for name in table)


def test_stress_arm_that_reads_the_true_center_is_refused(monkeypatch):
    """The locked access is fixed here and does not follow a changed arm definition."""
    toy = ic.toy_views()["CURVED"]
    views = {arm: l24.FrozenView({"state_sha256": arm}, toy, np.copy) for arm in ARMS}
    unit = l04.unit_for(None, "cpu")
    assert len(l04.comparison_table(unit, views, "0" * 64)) == 72
    monkeypatch.setitem(ic.ARMS, "ODD_FIT1024", ic.Arm(ic.TRUE, ic.ZERO))
    with pytest.raises(ValueError, match="ODD_FIT1024 access"):
        l04.comparison_table(unit, views, "0" * 64)


def test_scales_and_pca4_follow_the_accepted_kernels():
    """Scale 2 is the accepted stratum, and PCA4 is the fit of the first four columns."""
    rng = np.random.default_rng(0)
    paths = rng.standard_normal((2, d0.TICKS, d0.OBS_DIM))
    assert np.array_equal(l04.scale_private(paths, 2.0),
                          r0.apply_stratum(paths, d0.PRIVATE_SCALE_X2, False))
    for scale in (1.5, 3.0):
        ratio = l04.scale_private(paths, scale) / paths
        assert (ratio[:, :d0.ONSET] == 1.0).all() and (ratio[..., :d0.SHARED_DIM] == 1.0).all()
        np.testing.assert_allclose(ratio[:, d0.ONSET:, d0.SHARED_DIM:], scale, rtol=1e-12)
    codes = rng.standard_normal((2, 4, d0.TICKS, 8))
    part = l04.leading(ic.fit_arm("RAW", codes, role=d0.NORM), 4).reference
    direct = b02.fit_geometry(codes[:, 0, :, :4].reshape(-1, 4), role=d0.NORM).reference
    np.testing.assert_allclose(part.center, direct.center, rtol=0.0, atol=1e-12)
    np.testing.assert_allclose(part.scale, direct.scale, rtol=1e-12)
    assert part.active.tolist() == [True] * 4


def test_failed_arm_is_published_and_never_reloaded(smoke, tmp_path, monkeypatch):
    """A nonfinite arm keeps its row and status, and the world is not qualified."""
    real = l13.fit_arm

    def broken(arm, *args, **options):
        """Fit the arm, then drop the RECONSTRUCTION state as a nonfinite fit would."""
        result = real(arm, *args, **options)
        if arm != RECONSTRUCTION:
            return result
        fit = replace(result.fit, status=INCOMPLETE_NONFINITE, checkpoint=None)
        return replace(result, fit=fit, digests={**result.digests, "checkpoint": None})

    monkeypatch.setattr(l13, "fit_arm", broken)
    monkeypatch.setattr(l04, "load_views", lambda *args, **options: pytest.fail("reloaded"))
    assert l04.main(argv(tmp_path, smoke.design, *SMOKE)) == 1
    stage = stage_of(tmp_path)
    assert stage["fit_status"][RECONSTRUCTION] == INCOMPLETE_NONFINITE
    assert (stage["status"], stage["stage"]) == (b10k.FAILED, b10k.FIT)
    with pytest.raises(ValueError, match="stage outcome"):
        load(tmp_path)


def test_error_names_its_stage_without_its_message(smoke, tmp_path, monkeypatch):
    """A failed comparison check propagates, and stage.json keeps no private text."""
    def fail(*args):
        """Raise with a private path."""
        raise ValueError("/private/location")

    monkeypatch.setattr(l04, "fit_unit", lambda *args: smoke.fitted)
    monkeypatch.setattr(l04, "comparison_table", fail)
    with pytest.raises(ValueError, match="location"):
        l04.main(argv(tmp_path, smoke.design, *SMOKE))
    stage = stage_of(tmp_path)
    assert (stage["status"], stage["stage"], stage["error"]) == (
        b10k.FAILED, l04.COMPARISON, "ValueError")
    assert "location" not in json.dumps(stage)


def test_cli_refuses_other_runs(smoke, tmp_path, monkeypatch):
    """Foreign worlds, mixed modes, another device and used paths stop before any fit."""
    monkeypatch.setattr(l04, "fit_unit", lambda *args: pytest.fail("fitted"))
    device, good = ("--device", "cpu"), argv(tmp_path, smoke.design, *SMOKE)
    for command in (argv(tmp_path, smoke.design, *device),
                    argv(tmp_path, smoke.design, "--world-id", "111", *device),
                    argv(tmp_path, smoke.design, "--world-id", "121", *SMOKE),
                    [*good, "--code-commit", "HEAD"], [*good, "--design-sha256", "x"],
                    [*good, "--output-dir", str(tmp_path / "private")]):
        with pytest.raises(SystemExit):
            l04.main(command)
    for world_id in ("121", "122"):
        with pytest.raises(ValueError, match="device"):
            l04.main(argv(tmp_path, smoke.design, "--world-id", world_id, *device))
    assert not list(tmp_path.iterdir())
    (tmp_path / "private").mkdir()
    with pytest.raises(FileExistsError):
        l04.main(good)

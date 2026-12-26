"""Focused L12 checks on untrained synthetic states; run `python -m pytest` from the root."""
import contextlib
import io
import json
import shutil
from dataclasses import replace
from functools import reduce
from operator import getitem
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_l03 as l03
from experiments import dec26_l4_l12 as l12
from experiments import dec26_l4_l13 as l13
from experiments import masked_night_data as d0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments.dec26_l4_l01 import PROTOCOL
from experiments.masked_night_jepa import MaskedJEPA
from experiments.masked_night_linear import PCA, RAW, _principal, fit_pca
from experiments.masked_night_monitor import MEAN_BANK
from experiments.masked_night_tokens import fit_normalizer
from experiments.masked_night_train import (
    Checkpoint, FitResult, load_checkpoint, save_checkpoint)

SCREEN, PROFILE = r0.SMOKE, r0.SMOKE.profile
N_VIEWS, N_PAIRS, N_METRICS = 17, 12, 4


def synthetic_state(arm, init_id):
    """Untrained weights of the module that one arm restores."""
    generator = a0.initial_generator(e0.SEED, PROFILE.world_id, init_id)
    if arm == a0.FROZEN_RANDOM:
        return a0._cpu_state(a0._random_encoder(generator, e0.ARCHITECTURE))
    module = a0.MaskedReconstruction if arm == a0.RECONSTRUCTION else MaskedJEPA
    return a0._cpu_state(module(generator, **e0.ARCHITECTURE))


def write_source(table, path):
    """Write a source table and return its SHA-256."""
    data = table.to_csv(index=False).encode()
    path.write_bytes(data)
    return e0._sha256(data)


@pytest.fixture(scope="module")
def case(tmp_path_factory):
    """Four synthetic states with their manifest and L05 FIT rows, made without training."""
    root, recipe = tmp_path_factory.mktemp("l12"), PROFILE.recipe
    rows, payload = a1._fit_rows(l12.CELL, PROFILE), e0.recipe_payload(PROFILE)
    pretrain = rows[d0.PRETRAIN]
    sets = {role: {"n": len(x), "sha256": a0.array_sha256(x)} for role, x in rows.items()}
    identity = {"profile": PROFILE.name, "cell": l12.CELL, "seed": e0.SEED,
                "world_id": PROFILE.world_id, "init_id": 0, "device": "cpu",
                "recipe_sha256": e0._sha256(json.dumps(payload, sort_keys=True).encode())}
    initial = a0.state_sha256(synthetic_state(a0.FROZEN_RANDOM, 0))
    results, fits, readouts = {}, {}, {}
    for position, arm in enumerate(l12.ENCODERS, start=1):
        frozen, fitted = arm == a0.FROZEN_RANDOM, pretrain
        if arm == a0.SHUFFLED_JEPA:
            fitted = a0.shuffle_columns(pretrain, d0.PRETRAIN, e0.SEED, PROFILE.world_id)
        epochs, updates = (0, 0) if frozen else (recipe.epochs, recipe.updates)
        normalizer = fit_normalizer(fitted, d0.PRETRAIN)
        state = synthetic_state(arm, 0 if frozen else position)
        checkpoint = Checkpoint(epochs, updates, e0.ARCHITECTURE, normalizer, state)
        digests = {"pretrain": sets[d0.PRETRAIN]["sha256"], "pre_dev": sets[d0.PRE_DEV]["sha256"],
                   "fitted_pretrain": a0.array_sha256(fitted), "initial_encoder": initial,
                   "checkpoint": a0.state_sha256(state)}
        fit = FitResult(e0.COMPLETE, checkpoint, (), updates, updates, 0.0)
        results[arm] = a0.ArmResult(
            arm, fit, recipe, e0.SEED, PROFILE.world_id, digests, final=True)
        model = a0.restore_arm(arm, checkpoint)
        tokens = a3.column_latents(model, normalizer, pretrain, "cpu")
        readouts[arm] = l13.pair_sha256(*a3.fit_token_pca(tokens))
        fits[arm] = {"readout": l12.TOKEN, "checkpoint_epoch": epochs, "updates": updates,
                     "budget_updates": updates, "state_sha256": digests["checkpoint"],
                     "fitted_pretrain_sha256": digests["fitted_pretrain"],
                     "initial_encoder_sha256": initial, "readout_sha256": readouts[arm]}
    for arm in PROTOCOL.arms:
        if not arm.readouts:
            fits[arm.name] = {"readout": l12.DIRECT, **e0._linear(arm.name, pretrain)[0]}
    shared = {**identity, "source": l03.SOURCE, "protocol": l03.PROTOCOL_NAME,
              "record": l03.FIT, "role": d0.PRETRAIN, "status": e0.COMPLETE,
              "pretrain_sha256": sets[d0.PRETRAIN]["sha256"],
              "pre_dev_sha256": sets[d0.PRE_DEV]["sha256"]}
    table = pd.DataFrame([{**shared, "arm": arm.name, **fits[arm.name]} for arm in PROTOCOL.arms],
                         columns=list(l03.COLUMNS))
    e0._save_checkpoints(root / "states", results, {
        **identity, **payload, "checkpoint_rule": PROTOCOL.checkpoint_rule, "sets": sets,
        "token_pca_sha256": readouts})
    digest = write_source(table, root / "l05.csv")
    study = l12.Study(SCREEN, 0, "cpu", len(table), digest)
    return SimpleNamespace(
        study=study, csv=root / "l05.csv", directory=root / "states", table=table)


@pytest.fixture(scope="module")
def smoke(case, tmp_path_factory):
    """Output path, printed text and table of one CLI run on the synthetic states."""
    output, printed = tmp_path_factory.mktemp("published") / "l12.csv", io.StringIO()
    argv = ["--checkpoint-dir", str(case.directory), "--source-csv", str(case.csv),
            "--device", "cpu", "--output", str(output)]
    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        patch.setattr(l12, "PRIMARY", case.study)
        assert l12.main(argv) == 0
        with pytest.raises(FileExistsError):
            l12.main(argv)
    return output, printed.getvalue(), pd.read_csv(output, float_precision="round_trip")


@pytest.fixture
def states(case, tmp_path):
    """Private copy of the synthetic checkpoint directory."""
    return shutil.copytree(case.directory, tmp_path / "states")


@pytest.fixture
def sealed(monkeypatch):
    """Fail the test if any NORM, CAL, HOLD or ALT row is drawn."""
    def refuse(*args, **options):
        """Stand-in for both samplers."""
        pytest.fail("opened a held-out role")

    for name in ("sample_rows", "sample_pair"):
        monkeypatch.setattr(l12, name, refuse)


def edit_manifest(directory, keys, value):
    """Replace one nested manifest entry."""
    path = directory / e0.MANIFEST
    manifest = json.loads(path.read_text())
    reduce(getitem, keys[:-1], manifest)[keys[-1]] = value
    path.write_text(json.dumps(manifest))


def stub_families(encode=None):
    """Random linear tokens of the four encoders; encode replaces the centered JEPA tokens."""
    rng, families = np.random.default_rng(7), []
    pretrain = a1._fit_rows(l12.CELL, PROFILE)[d0.PRETRAIN]
    for arm in l12.ENCODERS:
        weights = rng.standard_normal((d0.OBS_DIM, l12.TOKEN_DIM))
        family = l12.token_family(
            arm, lambda rows, weights=weights: rows @ weights, pretrain, {})
        if encode is not None and arm == a0.JEPA:
            family = family._replace(encode=encode)
        families.append(family)
    return [*families, l12.linear_family(pretrain)]


def run_stub(monkeypatch, encode=None):
    """Table of the synthetic screen on stub families, without any file."""
    families = stub_families(encode)
    monkeypatch.setattr(l12, "freeze_families", lambda *args: (families, {}))
    return l12.run(l12.Study(SCREEN, 0, "cpu", 0, ""), None, None, device="cpu")[0]


def of(table, record):
    """Rows of one record type."""
    return table[table["record"] == record]


def test_production_study_and_contrasts_are_fixed():
    """One unit, cell, bank and target, with matched pairs only."""
    study, screen = l12.PRIMARY, l12.PRIMARY.screen
    assert (screen.n_norm, screen.n_cal, screen.n_hold, screen.n_alt) == (4096, 128, 256, 64)
    assert screen.alphas == (0.01, 0.025, 0.05) and screen.profile.world_id == 101
    assert (study.init_id, study.device, study.source_rows) == (0, "cuda:0", 823)
    assert len(study.source_sha256) == 64 and l12.DIMS == (8, 16, 32)
    assert (l12.NORM_REPLICATE, l12.FIRST_REPLICATE) == (6, 70000)
    assert (l12.CELL, l12.TARGET_KIND, l12.KL) == (
        d0.LINEAR_SHARED, d0.MEAN, d0.KL_LEVELS[1])
    assert len(l12.PAIRS) == N_PAIRS
    for left, right in l12.PAIRS:
        assert left[:2] == (l12.TOKEN, a0.JEPA) and left[2] == right[2] in l12.DIMS
        assert right[0] != l12.FULL and right[1] not in (a0.JEPA, RAW)


def test_prefixes_equal_separate_fits_and_the_original_readouts():
    """Every width is a prefix of one basis, and width 8 is the existing fit bit for bit."""
    scales = np.linspace(3.0, 0.1, l12.TOKEN_DIM)
    tokens = (np.random.default_rng(5).standard_normal((80, 512)) * scales).astype(np.float32)
    center, basis, rank = l12.nested_basis(tokens)
    assert rank == 79
    assert l13.pair_sha256(center, basis[:, :8]) == l13.pair_sha256(*a3.fit_token_pca(tokens))
    for width in l12.DIMS:
        separate = _principal(tokens.astype(np.float64) - center, width, 0.0)[0]
        np.testing.assert_array_equal(basis[:, :width], separate)
    family = l12.token_family(a0.JEPA, lambda rows: rows, tokens, {})
    features = family.encode(tokens)
    np.testing.assert_array_equal(
        family.views[l12.FULL, a0.JEPA, 512].project(features), tokens - center)
    pretrain = a1._fit_rows(l12.CELL, PROFILE)[d0.PRETRAIN]
    linear, original = l12.linear_family(pretrain), fit_pca(pretrain, d0.PRETRAIN, 8)
    np.testing.assert_array_equal(
        linear.views[l12.DIRECT, PCA, 8].project(pretrain), original.transform(pretrain))
    for views, owner, x in ((family.views, (l12.TOKEN, a0.JEPA), features),
                            (linear.views, (l12.DIRECT, PCA), pretrain)):
        widest = views[(*owner, 32)].project(x)
        for width in l12.DIMS:
            np.testing.assert_allclose(
                views[(*owner, width)].project(x), widest[:, :width], atol=1e-9)


def test_basis_rejects_bad_shapes_and_nonfinite_tokens():
    """Tokens need two axes, 512 columns and finite values."""
    tokens = np.random.default_rng(6).standard_normal((40, l12.TOKEN_DIM))
    missing = tokens.copy()
    missing[3, 4] = np.nan
    for bad in (tokens[:, :511], tokens[0], missing):
        with pytest.raises(ValueError, match="tokens must be finite"):
            l12.nested_basis(bad)


def test_published_table_is_complete_and_paired(case, smoke):
    """The CLI table keeps provenance, partitions, both risks and exact paired differences."""
    output, printed, table = smoke
    assert list(table) == list(l12.COLUMNS) and set(table["status"]) == {e0.COMPLETE}
    assert e0._sha256(output.read_bytes()) in printed
    assert str(case.directory) not in printed + output.read_text()
    fits, arms, contrasts = (of(table, name) for name in (l03.FIT, r0.ARM, r0.CONTRAST))
    assert (len(fits), len(arms), len(contrasts)) == (
        N_VIEWS, 3 * N_VIEWS, N_PAIRS * N_METRICS)
    for name, value in (("ticks", 375), ("generator_onset", 125), ("onset_tick", 126),
                        ("source_csv_sha256", case.study.source_sha256), ("norm_replicate", 6)):
        assert set(table[name]) == {value}
    source = case.table.set_index("arm")
    leading = fits[fits["width"] == 8].set_index("arm")
    for arm in l12.ENCODERS:
        assert leading.loc[arm, "readout_sha256"] == source.loc[arm, "readout_sha256"]
    assert leading.loc[PCA, "state_sha256"] == source.loc[PCA, "state_sha256"]
    matched = fits["dim_matched"].astype(bool)
    assert (fits.loc[matched, "rank"] == fits.loc[matched, "width"]).all()
    assert set(zip(fits.loc[~matched, "arm"], fits.loc[~matched, "width"])) == {
        (a0.JEPA, 512), (RAW, 64)}
    assert (arms.groupby("role")["rows_sha256"].nunique() == 1).all()
    assert arms["rows_sha256"].nunique() == 3 and arms["boundary"].notna().all()
    alt, hold = arms[arms["role"] == d0.ALT], arms[arms["role"] == d0.HOLD]
    parts = alt[["n_prealarm", "n_useful", "n_late", "n_no_alarm", "n_invalid"]].sum(axis=1)
    assert (parts == SCREEN.n_alt).all()
    assert (hold["hold_risk"] == hold["n_alarm"] / SCREEN.n_hold).all()
    columns = {r0.ALARM: "hold_risk", r0.LOSS: "mean_loss", r0.USEFUL: "useful_recall",
               r0.PREALARM: "prealarm_rate"}
    measured = {(row["role"], row["readout"], row["arm"], row["width"]): row
                for row in arms.to_dict("records")}
    for row in contrasts.to_dict("records"):
        sides = ((row["readout"], row["arm"], row["width"]),
                 (row["reference_readout"], row["reference_arm"], row["width"]))
        left, right = (measured[(row["role"], *side)] for side in sides)
        name = columns[row["metric"]]
        assert row["delta"] == pytest.approx(left[name] - right[name])
        assert (row["hold_risk"], row["reference_hold_risk"]) == (
            left["hold_risk"], right["hold_risk"])
        assert row["deff"] == 1.0 and row["n_pairs"] == row["n_base"]


def test_diagnostics_have_no_contrast(smoke):
    """RAW and the full tokens are reported but never compared."""
    table = smoke[2]
    contrasts = of(table, r0.CONTRAST)
    assert {l12.FULL, l12.DIRECT, l12.TOKEN} == set(of(table, r0.ARM)["readout"])
    assert set(contrasts["readout"]) == {l12.TOKEN} and set(contrasts["arm"]) == {a0.JEPA}
    assert set(contrasts["reference_arm"]) == {
        a0.SHUFFLED_JEPA, a0.RECONSTRUCTION, a0.FROZEN_RANDOM, PCA}
    assert l12.FULL not in set(contrasts["reference_readout"])
    assert set(contrasts["width"]) == set(l12.DIMS)


@pytest.mark.parametrize("arm, column, value, message", (
    (a0.JEPA, "state_sha256", "x", "source JEPA state_sha256"),
    (a0.JEPA, "readout_sha256", "x", "JEPA TOKEN_PCA digests"),
    (a0.JEPA, "checkpoint_epoch", 1, "source JEPA checkpoint_epoch"),
    (a0.JEPA, "updates", 7, "source JEPA updates"),
    (a0.SHUFFLED_JEPA, "fitted_pretrain_sha256", "x", "fitted_pretrain_sha256"),
    (a0.RECONSTRUCTION, "initial_encoder_sha256", "x", "initial encoders"),
    (a0.FROZEN_RANDOM, "pre_dev_sha256", "x", "FROZEN_RANDOM pre_dev_sha256"),
    (PCA, "state_sha256", "x", "source PCA state_sha256"),
    (PCA, "world_id", 0, "source PCA world_id"),
    (RAW, "status", "INCOMPLETE", "source RAW status")))
def test_source_row_mismatch_is_rejected(case, tmp_path, sealed, arm, column, value, message):
    """A changed FIT row fails even when the table digest is the declared one."""
    table = case.table.copy()
    table.loc[table["arm"] == arm, column] = value
    digest = write_source(table, tmp_path / "l05.csv")
    study = replace(case.study, source_sha256=digest)
    with pytest.raises(ValueError, match=message):
        l12.run(study, tmp_path / "l05.csv", case.directory, device="cpu")


@pytest.mark.parametrize("change, message", (
    ({"source_sha256": "x"}, "source CSV sha256"), ({"source_rows": 8}, "source row count"),
    ({"init_id": 1}, "init_id"), ({"device": "cuda:0"}, "device")))
def test_study_mismatch_is_rejected(case, sealed, change, message):
    """The table digest, row count, initialization and device are fixed by the study."""
    with pytest.raises(ValueError, match=message):
        l12.run(replace(case.study, **change), case.csv, case.directory, device="cpu")


@pytest.mark.parametrize("keys, value, message", (
    (("world_id",), 0, "manifest world_id"), (("init_id",), 1, "manifest init_id"),
    (("cell",), d0.NONLINEAR_SHARED, "manifest cell"), (("seed",), 1, "manifest seed"),
    (("recipe", "epochs"), 3, "manifest recipe"),
    (("sets", d0.PRETRAIN, "n"), 63, "manifest sets"),
    (("sets", d0.PRE_DEV, "sha256"), "x", "manifest sets"),
    (("token_pca_sha256", a0.JEPA), "x", "JEPA TOKEN_PCA digests"),
    (("learned", "OTHER"), {}, "manifest arms"),
    (("learned", a0.JEPA, "status"), "INCOMPLETE", "status and file"),
    (("learned", a0.JEPA, "file"), "./JEPA.pt", "status and file"),
    (("learned", a0.JEPA, "file_sha256"), "x", "manifest digest"),
    (("learned", a0.JEPA, "selected_epoch"), 1, "JEPA manifest budget"),
    (("learned", a0.JEPA, "digests", "fitted_pretrain"), "x", "JEPA manifest digests")))
def test_manifest_mismatch_is_rejected(case, states, sealed, keys, value, message):
    """Every checked manifest entry fails before a held-out role is drawn."""
    edit_manifest(states, keys, value)
    with pytest.raises(ValueError, match=message):
        l12.run(case.study, case.csv, states, device="cpu")


@pytest.mark.parametrize("name", ("epoch", "state", "normalizer"))
def test_changed_checkpoint_is_rejected_despite_its_file_digest(case, states, sealed, name):
    """The loaded content is checked, not only the bytes that the manifest declares."""
    pretrain = a1._fit_rows(l12.CELL, PROFILE)[d0.PRETRAIN]
    changes, message = {
        "epoch": ({"epoch": 1}, "JEPA checkpoint"),
        "state": ({"state": synthetic_state(a0.JEPA, 9)}, "JEPA manifest digests"),
        "normalizer": ({"normalizer": fit_normalizer(2.0 * pretrain, d0.PRETRAIN)},
                       "JEPA normalizer")}[name]
    path = states / "JEPA.pt"
    checkpoint = replace(load_checkpoint(path), **changes)
    path.unlink()
    save_checkpoint(checkpoint, path)
    edit_manifest(states, ("learned", a0.JEPA, "file_sha256"), e0._sha256(path.read_bytes()))
    with pytest.raises(ValueError, match=message):
        l12.run(case.study, case.csv, states, device="cpu")


@pytest.mark.parametrize("name", ("JEPA.pt", e0.MANIFEST))
def test_symlinked_files_are_rejected(case, states, sealed, name):
    """A link to identical bytes is not a canonical retained file."""
    (states / name).unlink()
    (states / name).symlink_to(case.directory / name)
    with pytest.raises(ValueError, match="not a regular file"):
        l12.run(case.study, case.csv, states, device="cpu")


def test_roles_use_fresh_replicates_in_order(monkeypatch):
    """NORM and CAL set every threshold before HOLD and ALT are drawn."""
    events = []
    draw, pair, calibrate = l12.sample_rows, l12.sample_pair, l12.calibrate_scores

    def log_rows(world, role, n, *, replicate):
        """Log one null draw."""
        events.append((role, replicate, n))
        return draw(world, role, n, replicate=replicate)

    def log_pair(world, target, *, replicate):
        """Log one ALT draw."""
        events.append((d0.ALT, replicate, target.kind, target.kl_alt_null))
        return pair(world, target, replicate=replicate)

    def log_threshold(*args, **options):
        """Log one CAL threshold."""
        events.append(options["role"])
        return calibrate(*args, **options)

    monkeypatch.setattr(l12, "sample_rows", log_rows)
    monkeypatch.setattr(l12, "sample_pair", log_pair)
    monkeypatch.setattr(l12, "calibrate_scores", log_threshold)
    run_stub(monkeypatch)
    assert events == [
        (d0.NORM, 6, SCREEN.n_norm),
        *((d0.CAL, 70000 + base, 375) for base in range(SCREEN.n_cal)), *[d0.CAL] * N_VIEWS,
        *((d0.HOLD, 70000 + base, 375) for base in range(SCREEN.n_hold)),
        *((d0.ALT, 70000 + base, d0.MEAN, d0.KL_LEVELS[1]) for base in range(SCREEN.n_alt))]


def test_shared_encoding_scores_like_the_existing_scorer(monkeypatch):
    """Projecting one encoding per batch gives the R0 mean-bank scores of each view."""
    monkeypatch.setattr(r0, "PATH_BATCH", 2)
    world, family = d0.make_world(e0.SEED, PROFILE.world_id), stub_families()[0]
    norm = d0.sample_rows(world, d0.NORM, 64)
    cal = np.stack([d0.sample_rows(world, d0.CAL, 375, replicate=b) for b in range(19)])
    detectors = l12.fit_detectors(family, norm, cal, SCREEN.alphas)
    found = l12.score_views(family, detectors, cal[:3])
    assert set(found) == set(family.views) and len(found) == 4
    for key, (scores, status) in found.items():
        view, reference = family.views[key], detectors[key].reference
        expected, labels = r0._score(
            lambda x, view=view: view.project(family.encode(x)), reference, cal[:3],
            d0.CLEAN, False)
        np.testing.assert_array_equal(scores, expected[MEAN_BANK])
        assert scores.shape == (3, 375) and status.tolist() == labels.tolist()


def test_quiet_null_and_strong_shift_have_known_outcomes(monkeypatch):
    """Shrunken CAL paths never alarm, and a huge shift alarms at the first changed tick."""
    def rows(world, role, n, *, replicate):
        """HOLD repeats the CAL path of its base at half scale."""
        if role != d0.HOLD:
            return d0.sample_rows(world, role, n, replicate=replicate)
        return 0.5 * d0.sample_rows(world, d0.CAL, n, replicate=replicate)

    def pair(world, target, *, replicate):
        """The same quiet path without and with a shift from ONSET."""
        null = rows(world, d0.HOLD, d0.TICKS, replicate=replicate)
        alt = null.copy()
        alt[d0.ONSET:] += 1000.0
        return null, alt

    monkeypatch.setattr(l12, "sample_rows", rows)
    monkeypatch.setattr(l12, "sample_pair", pair)
    table = run_stub(monkeypatch)
    arms, contrasts = of(table, r0.ARM), of(table, r0.CONTRAST)
    hold, alt = arms[arms["role"] == d0.HOLD], arms[arms["role"] == d0.ALT]
    assert len(hold) == len(alt) == N_VIEWS and set(arms["status"]) == {e0.COMPLETE}
    assert (hold["hold_risk"] == 0.0).all() and (hold["n_no_alarm"] == SCREEN.n_hold).all()
    assert (alt["n_useful"] == SCREEN.n_alt).all() and (alt["n_prealarm"] == 0).all()
    assert (alt[["useful_recall", "mean_loss", "mean_delay"]] == 1.0).all().all()
    assert (contrasts["delta"] == 0.0).all() and contrasts["se"].isna().all()
    assert set(contrasts["interval"]) == {"DEGENERATE_NO_INTERVAL"}


def missing(rows):
    """Nonfinite tokens on every role."""
    return np.full((len(rows), l12.TOKEN_DIM), np.nan)


def constant(rows):
    """Tokens without any variance."""
    return np.zeros((len(rows), l12.TOKEN_DIM))


def missing_paths(rows):
    """Finite NORM tokens and nonfinite path tokens."""
    if len(rows) != SCREEN.n_norm:
        return missing(rows)
    return np.random.default_rng(8).standard_normal((len(rows), l12.TOKEN_DIM))


@pytest.mark.parametrize("encode, status", (
    (missing, r0.NORM_NONFINITE), (constant, r0.NORM_CONSTANT),
    (missing_paths, r0.CAL_INVALID)))
def test_failed_views_keep_rows_without_measurements(monkeypatch, encode, status):
    """A failed encoder keeps its rows and status, and withholds every contrast."""
    table = run_stub(monkeypatch, encode)
    arms, contrasts = of(table, r0.ARM), of(table, r0.CONTRAST)
    failed = arms["arm"] == a0.JEPA
    assert set(arms.loc[failed, "status"]) == {status}
    assert set(arms.loc[~failed, "status"]) == {e0.COMPLETE}
    empty = ["boundary", "hold_risk", "useful_recall", "mean_loss"]
    assert arms.loc[failed, empty].isna().all().all()
    assert len(contrasts) == N_PAIRS * N_METRICS
    assert set(contrasts["status"]) == {r0.PAIR_UNUSABLE} and contrasts["delta"].isna().all()

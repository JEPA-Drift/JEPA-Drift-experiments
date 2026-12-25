"""Focused CK1 checks; run `python -m pytest` from the repository root."""
import contextlib
import hashlib
import io
import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
import torch

from experiments import masked_night_checkpoint_ablation as ck
from experiments import masked_night_data as d0
from experiments import masked_night_jepa as j0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_reconstruction as a0
from experiments import masked_night_run as e0
from experiments import masked_night_tokens as m0
from experiments import masked_night_train as j1

CELL, PROFILE, CPU = d0.LINEAR_SHARED, e0.SMOKE, torch.device("cpu")
RECIPE, WORLD, OTHER_WORLD = PROFILE.recipe, PROFILE.world_id, PROFILE.world_id + 1
ROWS = a1._fit_rows(CELL, PROFILE)


def _fit(**options):
    return j1.fit_jepa(
        ROWS[d0.PRETRAIN], ROWS[d0.PRE_DEV], pretrain_role=d0.PRETRAIN, pre_dev_role=d0.PRE_DEV,
        seed=e0.SEED, world_id=WORLD, recipe=RECIPE, architecture=e0.ARCHITECTURE, **options)


def _replay():
    """State digest after every update of an independent copy of the J1 training loop."""
    normalizer = m0.fit_normalizer(ROWS[d0.PRETRAIN], d0.PRETRAIN)
    values, missing = map(torch.from_numpy, normalizer.normalize(ROWS[d0.PRETRAIN]))
    model = j0.MaskedJEPA(a0.initial_generator(e0.SEED, WORLD), **e0.ARCHITECTURE)
    trainable, states = [p for p in model.parameters() if p.requires_grad], []
    optimizer = torch.optim.AdamW(
        trainable, lr=RECIPE.learning_rate, weight_decay=RECIPE.weight_decay)
    for rows, mask in j1.training_batches(RECIPE, e0.SEED, WORLD):
        rows = torch.from_numpy(rows)
        prediction, target = model(values[rows], missing[rows], mask)
        optimizer.zero_grad()
        (prediction - target).square().mean().backward()
        optimizer.step()
        model.ema_step(RECIPE.momentum)
        states.append(a0.state_sha256(model.state_dict()))
    return states


def test_default_fit_is_unchanged_and_the_hook_sees_the_last_update():
    states, finals = _replay(), []
    plain = _fit()
    hooked = _fit(on_final=lambda model: finals.append(a0.state_sha256(model.state_dict())))
    best = min((s for s in plain.scores if s.viable), key=lambda score: score.mse)
    assert len(states) == plain.updates == plain.budget and plain.status == j1.COMPLETE
    assert plain.checkpoint.epoch == best.epoch and plain.scores == hooked.scores
    for fit in (plain, hooked):
        assert a0.state_sha256(fit.checkpoint.state) == states[fit.checkpoint.update - 1]
    assert finals == states[-1:]


@pytest.mark.parametrize("variance, status", [
    (1.0, j1.COMPLETE), (0.0, j1.NO_VIABLE_CHECKPOINT)])
def test_both_variants_come_from_one_fit(variance, status, monkeypatch):
    score_checkpoint, fit_jepa, states, fits = j1.score_checkpoint, a0.fit_jepa, _replay(), []

    def scripted(*inputs, epoch, **options):
        score = score_checkpoint(*inputs, epoch=epoch, **options)
        return replace(score, mse=float(epoch), target_variance=1.0,
                       prediction_variance=1.0 if epoch == 1 else variance)

    def logged(*args, **options):
        fits.append(options["on_final"])
        return fit_jepa(*args, **options)

    monkeypatch.setattr(j1, "score_checkpoint", scripted)
    monkeypatch.setattr(a0, "fit_jepa", logged)
    (_, selected, _), (_, final, last) = ck._variants(a0.JEPA, ROWS, PROFILE, CPU)
    assert len(fits) == 1 and (last.epoch, final.fit.status) == (RECIPE.epochs, status)
    assert selected.selected_epoch == 1 and selected.fit.status == j1.COMPLETE
    assert final.digests["checkpoint"] == (states[-1] if variance else None)
    unhooked = e0._learned(a0.JEPA, ROWS, PROFILE, CPU)[1]
    assert fits[1] is None and unhooked["state_sha256"] == selected.digests["checkpoint"]
    assert selected.digests["checkpoint"] == states[RECIPE.updates // RECIPE.epochs - 1]


def test_hook_is_refused_for_other_arms():
    with pytest.raises(ValueError, match="on_final"):
        a0.fit_arm(a0.RECONSTRUCTION, ROWS[d0.PRETRAIN], ROWS[d0.PRE_DEV],
                   pretrain_role=d0.PRETRAIN, pre_dev_role=d0.PRE_DEV, seed=e0.SEED,
                   world_id=WORLD, recipe=RECIPE, on_final=print)


def _main(root, *extra, device="cpu"):
    return ck.main(["--cell", CELL, "--device", device, "--smoke", *extra,
                    "--output", str(root / "ck1.csv"), "--heldout", str(root / "heldout.csv"),
                    "--checkpoint-dir", str(root / "private")])


def _tables(root):
    return [pd.read_csv(root / name, float_precision="round_trip")
            for name in ("ck1.csv", "heldout.csv")]


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    root, events, printed = tmp_path_factory.mktemp("ck1"), [], io.StringIO()

    def logged(function, label=None):
        def call(*args, **options):
            events.append(label or args[1])
            return function(*args, **options)
        return call

    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        # ponytail: eight updates may leave a score under the floor; lift it here only.
        patch.setattr(j1, "VARIANCE_FLOOR", 0.0)
        patch.setattr(d0, "_draw_source", logged(d0._draw_source))
        patch.setattr(a0, "fit_jepa", logged(a0.fit_jepa, "FIT"))
        assert _main(root) == 0
    return root, events, printed.getvalue(), *_tables(root)


def test_smoke_publishes_restorable_variants(smoke):
    root, _, printed, table, _ = smoke
    private, labels = root / "private", list(zip(table["checkpoint"], table["arm"]))
    assert labels == [
        (ck.SELECTED, a0.JEPA), (ck.FINAL_EPOCH, a0.JEPA), (ck.SELECTED, a0.RECONSTRUCTION),
        (ck.SELECTED, a0.SHUFFLED_JEPA), (ck.FINAL_EPOCH, a0.SHUFFLED_JEPA),
        *((ck.NO_SELECTION, arm) for arm in e0.ARMS[3:])]
    assert set(table["status"]) == {j1.COMPLETE}
    assert set(table.loc[table["checkpoint"] == ck.FINAL_EPOCH, "epoch"]) == {RECIPE.epochs}
    scored = table.dropna(subset=["epoch"])
    np.testing.assert_allclose(scored["skill"], 1.0 - scored["mse"] / scored["target_variance"])
    for row in table[table["arm"].isin(e0.LEARNED_ARMS)].itertuples():
        identity = e0.load_private_arm(private / row.checkpoint, row.arm)[0]
        assert identity["checkpoint"] == row.checkpoint
        assert identity["digests"]["checkpoint"] == row.state_sha256
    manifest = json.loads((private / e0.MANIFEST).read_text())
    for name, key in (("ck1.csv", "output_sha256"), ("heldout.csv", "heldout_sha256")):
        digest = hashlib.sha256((root / name).read_bytes()).hexdigest()
        assert manifest[key] == digest and f"csv_sha256={digest}" in printed
    assert private.stat().st_mode & 0o777 == 0o700 and len(list(private.rglob("*.pt"))) == 6


def test_smoke_variants_share_the_r0_cohorts(smoke):
    heldout = smoke[-1]
    arms, contrasts = (heldout[heldout["record"] == name] for name in (r0.ARM, r0.CONTRAST))
    _, cohorts = r0._draw(d0.make_world(e0.SEED, WORLD), r0.SMOKE)
    expected = [a0.array_sha256(paths) for paths in cohorts.values()]
    groups = arms.groupby(["checkpoint", "arm"])["rows_sha256"]
    assert len(groups) == 9
    assert all(digests.drop_duplicates().tolist() == expected for _, digests in groups)
    names = ["checkpoint", "arm", "reference_checkpoint", "reference_arm"]
    pairs = contrasts[names].drop_duplicates().itertuples(index=False, name=None)
    assert list(pairs) == [(*left, *right) for left, right in ck.PAIRS]
    assert (contrasts["deff"] == 1.0).all() and r0.PRIMARY.alphas == (0.01, 0.025, 0.05)
    assert set(arms["stratum"]) == set(r0.STRATA) and set(arms["bank"]) == set(r0.BANKS)


def test_fits_end_before_any_heldout_draw(smoke):
    events = smoke[1]
    start = events.index(d0.NORM)
    assert set(events[:start]) == {"FIT", d0.PRETRAIN, d0.PRE_DEV}
    assert events[:start].count("FIT") == len(ck.LATENT_ARMS)
    assert set(events[start:]) == {d0.NORM, d0.CAL, d0.HOLD, d0.ALT}


def test_another_world_changes_the_cohorts(smoke, tmp_path):
    assert _main(tmp_path, "--world-id", str(OTHER_WORLD)) == 0
    (table, heldout), (base, base_heldout) = _tables(tmp_path), smoke[-2:]
    assert set(table["world_id"]) == set(heldout["world_id"]) == {OTHER_WORLD}
    assert set(table["scope"]) == {a1.FRESH_WORLD}
    assert set(table["recipe_sha256"]) == set(base["recipe_sha256"])
    assert not set(table["pretrain_sha256"]) & set(base["pretrain_sha256"])
    for name in ("norm_sha256", "rows_sha256"):
        assert not set(heldout[name]) & set(base_heldout[name])


@pytest.mark.parametrize("name", ["ck1.csv", "heldout.csv", "private"])
def test_existing_outputs_are_refused(name, tmp_path, monkeypatch):
    (tmp_path / name).write_bytes(b"kept")
    monkeypatch.setattr(ck, "run_ablation", lambda *args, **options: pytest.fail("fitted"))
    with pytest.raises(FileExistsError):
        _main(tmp_path)
    assert [path.name for path in tmp_path.iterdir()] == [name]
    assert (tmp_path / name).read_bytes() == b"kept"


def test_missing_cuda_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(RuntimeError, match="CUDA"):
        _main(tmp_path, device="cuda")
    assert not list(tmp_path.iterdir())

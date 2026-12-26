"""Focused A3 predictor-view checks; run `python -m pytest` from the repository root."""
import contextlib
import hashlib
import io

import numpy as np
import pandas as pd
import pytest

from experiments import masked_night_checkpoint_ablation as ck
from experiments import masked_night_data as d0
from experiments import masked_night_information as i0
from experiments import masked_night_mask_ablation as a1
from experiments import masked_night_predictor_view as a3b
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1
from experiments.masked_night_linear import MASKED_RIDGE
from experiments.masked_night_reconstruction import JEPA, RECONSTRUCTION

CELL = d0.LINEAR_SHARED
SCREENED = ((ck.SELECTED, JEPA), (ck.NO_SELECTION, MASKED_RIDGE))


def _main(root, output="view.csv", heldout="view_heldout.csv"):
    """Exit status of one predictor-view smoke run."""
    return a3b.main([
        "--cell", CELL, "--device", "cpu", "--smoke", "--ck1-csv", str(root / "ck1.csv"),
        "--ck1-checkpoint-dir", str(root / "ck1"), "--output", str(root / output),
        "--heldout", str(root / heldout)])


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """CK1 and predictor-view smoke runs of one cell with the printed view output."""
    root, printed = tmp_path_factory.mktemp("a3b"), io.StringIO()
    run_heldout = a1.run_heldout

    def few(cell, screen, encoders, *, device, pairs):
        """A1 held-out screen of the SCREENED arms only."""
        kept = {key: found for key, found in encoders.items() if (key[0][0], key[1]) in SCREENED}
        pairs = tuple(pair for pair in pairs if set(pair) <= set(kept))
        return run_heldout(cell, screen, kept, device=device, pairs=pairs)

    with pytest.MonkeyPatch.context() as patch:
        # ponytail: eight updates may leave a score under the floor; lift it here only.
        patch.setattr(j1, "VARIANCE_FLOOR", 0.0)
        assert ck.main(["--cell", CELL, "--device", "cpu", "--smoke",
                        "--output", str(root / "ck1.csv"),
                        "--heldout", str(root / "ck1_heldout.csv"),
                        "--checkpoint-dir", str(root / "ck1")]) == 0
    with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(printed):
        patch.setattr(a1, "run_heldout", few)
        assert _main(root) == 0
    return root, printed.getvalue()


def test_smoke_publishes_both_tables_once(smoke):
    """Every arm, view and pair is published, and nothing is overwritten."""
    root, printed = smoke
    names, owner = ["view.csv", "view_heldout.csv"], ["checkpoint", "readout", "arm"]
    data = [(root / name).read_bytes() for name in names]
    arms = [*((label, readout, arm) for label, arm in a3.ENCODERS
              for readout in (a3.MEAN, a3.TOKEN_PCA)),
            *((label, view, arm) for label, arm in a3b.ARMS for view in a3b.VIEWS)]
    pairs = [(*left[0], left[1], *right[0], right[1]) for left, right in a3b.PAIRS]
    few = [key for key in arms if key[::2] in SCREENED]
    few_pairs = [pair for pair in pairs if pair[:3] in few and pair[3:] in few]
    assert (len(arms), len(set(pairs)), len(few), len(few_pairs)) == (26, 35, 6, 6)
    for name, content, owners, expected in zip(names, data, (arms, few), (pairs, few_pairs)):
        table = pd.read_csv(root / name, float_precision="round_trip")
        assert f"csv_sha256={hashlib.sha256(content).hexdigest()}" in printed
        found = table.loc[table["record"] == i0.ARM, owner].drop_duplicates()
        assert list(found.itertuples(index=False, name=None)) == owners
        found = table.loc[table["record"] == i0.CONTRAST,
                          [*owner, *(f"reference_{part}" for part in owner)]].drop_duplicates()
        assert list(found.itertuples(index=False, name=None)) == expected
    table = pd.read_csv(root / names[0], float_precision="round_trip")
    assert set(table["status"]) == {e0.COMPLETE} and len(table) == 2 + len(arms) + len(pairs)
    score = table[table["record"] == i0.ARM].set_index(owner)["explained_score"]
    deltas = table.loc[table["record"] == i0.CONTRAST, "delta"]
    for pair, delta in zip(pairs, deltas):
        assert delta == pytest.approx(score[pair[:3]] - score[pair[3:]], abs=1e-12)
    for output in ("view.csv", "new.csv"):
        with pytest.raises(FileExistsError):
            _main(root, output)
    assert [(root / name).read_bytes() for name in names] == data
    assert not (root / "new.csv").exists()


def test_masks_cover_every_column_with_the_training_geometry():
    """Masks keep the recipe counts and whole groups, and their targets cover every column."""
    config = e0.PRIMARY.recipe.mask
    masks = a3b.covering_masks(config)
    assert config == e0.SMOKE.recipe.mask and len(masks) == 4
    for mask in masks:
        target = set(mask.target.tolist())
        assert (len(target), len(mask.context)) == (config.n_target, config.n_context)
        assert target.isdisjoint(mask.context.tolist())
        assert len(target & set(config.private_columns)) == config.n_private_target
        assert {len(target & set(group)) for group in config.groups} == {0, d0.VIEW_DIM}
    covered = np.concatenate([mask.target for mask in masks])
    np.testing.assert_array_equal(np.unique(covered), np.arange(d0.OBS_DIM))


def test_predictor_never_reads_its_own_column(smoke):
    """Moving one column leaves its own output alone, and residuals match the model forward."""
    masks = a3b.covering_masks(e0.SMOKE.recipe.mask)
    row = d0.sample_rows(d0.make_world(e0.SEED, e0.SMOKE.world_id), d0.PRE_DEV, 1)
    rows, n = np.repeat(row, d0.OBS_DIM, axis=0), d0.OBS_DIM
    for arm in (JEPA, RECONSTRUCTION):
        _, checkpoint, model = e0.load_private_arm(smoke[0] / "ck1" / ck.SELECTED, arm)
        before, after = (
            [found.reshape(n, n, -1) for found in a3b.column_views(
                model, checkpoint.normalizer, x, "cpu", masks)]
            for x in (rows, rows + 3.0 * np.eye(n)))
        output, residual = (np.abs(x - y).max(axis=2) for x, y in zip(before, after))
        assert output.diagonal().max() <= 1e-6 and output.max(axis=1).min() > 1e-5
        assert residual.diagonal().min() > 1e-5
        target = masks[0].target
        prediction, truth = model(
            *j1._inputs(checkpoint.normalizer, rows, "cpu"), masks[0])[:2]
        expected = (prediction - truth).reshape(n, len(target), -1).numpy()
        np.testing.assert_allclose(before[1][:, target], expected, rtol=0, atol=1e-5)


def test_projection_shares_one_pass():
    """Each batch is read once for both views, each under its own PRETRAIN projection."""
    rows, calls = np.random.default_rng(0).normal(size=(40, 16)), []

    def views(x):
        """Two distinct views of the rows, logging each pass."""
        calls.append(len(x))
        return x, x ** 2

    encode = a3b._project(views, rows)
    for view, power in zip(a3b.VIEWS, (1, 2)):
        center, basis = a3.fit_token_pca(rows ** power)
        for batch in (rows[:8], rows[8:20]):
            expected = (batch ** power - center) @ basis
            np.testing.assert_allclose(encode[view](batch), expected, rtol=0, atol=1e-12)
    assert calls == [len(rows), 8, 12]


def test_reference_encoders_equal_a3(smoke):
    """MEAN and TOKEN_PCA representations and information rows equal those of A3."""
    inputs = CELL, i0.SMOKE, smoke[0] / "ck1.csv", smoke[0] / "ck1"
    expected, _, references = a3.run_information(*inputs, device="cpu")
    found, _, encoders = a3b.run_information(*inputs, device="cpu")
    rows = d0.sample_rows(d0.make_world(e0.SEED, e0.SMOKE.world_id), d0.PRE_DEV, 40)
    for key, (_, _, encode) in references.items():
        np.testing.assert_array_equal(encoders[key][2](rows), encode(rows))
    columns = ["checkpoint", "readout", "arm", "state_sha256", "diag_x_sha256", "folds_sha256",
               "status", "selected_ridges", "explained_score"]
    expected, found = (table.loc[table["record"] == i0.ARM, columns].reset_index(drop=True)
                       for table in (expected, found))
    pd.testing.assert_frame_equal(found[:len(expected)], expected)

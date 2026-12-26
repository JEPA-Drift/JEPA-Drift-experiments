"""Focused A3 checks; run `python -m pytest` from the repository root."""
import contextlib
import hashlib
import io
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from experiments import masked_night_checkpoint_ablation as ck
from experiments import masked_night_checkpoint_information as ck2
from experiments import masked_night_data as d0
from experiments import masked_night_information as i0
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_run as e0
from experiments import masked_night_train as j1

CELL = d0.LINEAR_SHARED


def _options(root):
    """CK1 inputs shared by the CK2 and A3 command lines."""
    return ["--cell", CELL, "--device", "cpu", "--smoke", "--ck1-csv", str(root / "ck1.csv"),
            "--ck1-checkpoint-dir", str(root / "ck1")]


def _main(root, output="a3.csv", heldout="a3_heldout.csv"):
    """Exit status of one A3 smoke run."""
    return a3.main([*_options(root), "--output", str(root / output),
                    "--heldout", str(root / heldout)])


def _mean_arms(path):
    """Published text of the neural ARM rows read out by the mean, without the setup digest."""
    table = pd.read_csv(path, dtype=str)
    keep = (table["record"] == i0.ARM) & table["arm"].isin(e0.LEARNED_ARMS)
    if "readout" in table:
        keep &= table["readout"] == a3.MEAN
    extra = ["setup_sha256", "readout", "reference_readout"]
    return table[keep].drop(columns=extra, errors="ignore").reset_index(drop=True)


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """CK1, CK2 and A3 smoke runs of one cell with the printed A3 output."""
    root, printed = tmp_path_factory.mktemp("a3"), io.StringIO()
    with pytest.MonkeyPatch.context() as patch:
        # ponytail: eight updates may leave a score under the floor; lift it here only.
        patch.setattr(j1, "VARIANCE_FLOOR", 0.0)
        assert ck.main(["--cell", CELL, "--device", "cpu", "--smoke",
                        "--output", str(root / "ck1.csv"),
                        "--heldout", str(root / "ck1_heldout.csv"),
                        "--checkpoint-dir", str(root / "ck1")]) == 0
    assert ck2.main([*_options(root), "--output", str(root / "ck2.csv")]) == 0
    with contextlib.redirect_stdout(printed):
        assert _main(root) == 0
    return root, printed.getvalue()


def test_smoke_publishes_both_tables_once(smoke):
    """Every encoder, readout and pair is published, and nothing is overwritten."""
    root, printed = smoke
    names = ["a3.csv", "a3_heldout.csv"]
    data = [(root / name).read_bytes() for name in names]
    owner = ["checkpoint", "readout", "arm"]
    pairs = [(*left[0], left[1], *right[0], right[1]) for left, right in a3.PAIRS]
    for name, content in zip(names, data):
        table = pd.read_csv(root / name, float_precision="round_trip")
        assert f"csv_sha256={hashlib.sha256(content).hexdigest()}" in printed
        arms = table[table["record"] == i0.ARM]
        assert list(arms[owner].drop_duplicates().itertuples(index=False, name=None)) == [
            (label, readout, arm) for label, arm in a3.ENCODERS
            for readout in (a3.MEAN, a3.TOKEN_PCA)]
        found = table.loc[table["record"] == i0.CONTRAST,
                          [*owner, *(f"reference_{part}" for part in owner)]]
        assert list(found.drop_duplicates().itertuples(index=False, name=None)) == pairs
    table = pd.read_csv(root / "a3.csv", float_precision="round_trip")
    assert set(table["status"]) == {e0.COMPLETE} and len(table) == 2 + 12 + len(pairs)
    score = table[table["record"] == i0.ARM].set_index(owner)["explained_score"]
    deltas = table.loc[table["record"] == i0.CONTRAST, "delta"]
    for pair, delta in zip(pairs, deltas):
        assert delta == pytest.approx(score[pair[:3]] - score[pair[3:]], abs=1e-12)
    for output in ("a3.csv", "new.csv"):
        with pytest.raises(FileExistsError):
            _main(root, output)
    assert [(root / name).read_bytes() for name in names] == data
    assert not (root / "new.csv").exists()


def test_mean_rows_repeat_ck2_and_ck1(smoke):
    """MEAN rows equal the CK2 information and CK1 held-out rows as published text."""
    root = smoke[0]
    for name, source in (("a3.csv", "ck2.csv"), ("a3_heldout.csv", "ck1_heldout.csv")):
        found, expected = _mean_arms(root / name), _mean_arms(root / source)
        labels = found[["checkpoint", "arm"]].drop_duplicates()
        assert list(labels.itertuples(index=False, name=None)) == list(a3.ENCODERS)
        pd.testing.assert_frame_equal(found, expected)


def test_token_pca_is_fitted_on_pretrain_only(smoke, monkeypatch):
    """Other DIAG rows change the scores and leave every projection unchanged."""
    fit, draw, runs = a3.fit_token_pca, i0.draw_diag, []

    def logged(latents):
        """Record and return one fitted projection."""
        runs[-1].append(fit(latents))
        return runs[-1][-1]

    def changed(*args):
        """DIAG draw with other rows."""
        diag = draw(*args)
        return replace(diag, x=1.0 - 3.0 * diag.x)

    monkeypatch.setattr(a3, "fit_token_pca", logged)
    scores = []
    for diag_draw in (draw, changed):
        monkeypatch.setattr(i0, "draw_diag", diag_draw)
        runs.append([])
        table = a3.run_information(
            CELL, i0.SMOKE, smoke[0] / "ck1.csv", smoke[0] / "ck1", device="cpu")[0]
        scores.append(table.loc[table["readout"] == a3.TOKEN_PCA, "explained_score"].dropna())
    assert len(runs[0]) == len(runs[1]) == len(a3.ENCODERS)
    for before, after in zip(*runs):
        for left, right in zip(before, after):
            np.testing.assert_array_equal(left, right)
    assert (scores[0] != scores[1]).all()


def test_token_pca_reads_the_pooled_column_latents(smoke):
    """The column latents average to the CK1 encode, and their projection is a signed PCA."""
    rows = d0.sample_rows(d0.make_world(e0.SEED, e0.SMOKE.world_id), d0.PRE_DEV, 40)
    for label, arm in a3.ENCODERS:
        _, checkpoint, model = e0.load_private_arm(smoke[0] / "ck1" / label, arm)
        latents = a3.column_latents(model, checkpoint.normalizer, rows, "cpu")
        pooled = latents.reshape(len(rows), d0.OBS_DIM, e0.LATENT_DIM).mean(axis=1)
        expected = j1.extract(model, checkpoint.normalizer, rows)
        np.testing.assert_allclose(pooled, expected, rtol=0, atol=1e-5)
        center, basis = a3.fit_token_pca(latents)
        np.testing.assert_allclose(basis.T @ basis, np.eye(e0.LATENT_DIM), atol=1e-10)
        assert (basis.max(axis=0) == np.abs(basis).max(axis=0)).all()
        centered = latents.astype(np.float64) - center
        top = np.linalg.svd(centered, compute_uv=False)[:e0.LATENT_DIM]
        np.testing.assert_allclose(np.linalg.norm(centered @ basis, axis=0), top, rtol=1e-8)

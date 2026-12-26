"""Focused T0 checks; run `python -m pytest` from the repository root."""
import contextlib
import hashlib
import io

import numpy as np
import pandas as pd
import pytest

from experiments import masked_night_checkpoint_ablation as ck
from experiments import masked_night_data as d0
from experiments import masked_night_information as i0
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_run as e0
from experiments import masked_night_task_transfer as t0
from experiments import masked_night_train as j1
from experiments.masked_night_linear import PCA
from experiments.masked_night_reconstruction import JEPA, array_sha256

CELL = d0.LINEAR_SHARED
OWNER, SETTING = ["checkpoint", "readout", "arm"], ["head", "budget"]


def _main(root):
    """Exit status of one T0 smoke run."""
    return t0.main(["--cell", CELL, "--device", "cpu", "--smoke",
                    "--ck1-csv", str(root / "ck1.csv"),
                    "--ck1-checkpoint-dir", str(root / "ck1"),
                    "--output", str(root / "t0.csv")])


def _run(root):
    """Unpublished table of one T0 smoke run."""
    return t0.run_cell(CELL, t0.SMOKE, root / "ck1.csv", root / "ck1", device="cpu")


def _read(root):
    """Published T0 table with exact floats."""
    return pd.read_csv(root / "t0.csv", float_precision="round_trip")


def _task_rows(table):
    """ARM rows of single tasks, indexed by arm, head setting and task name."""
    rows = table[(table["record"] == i0.ARM) & (table["task"].astype(str) != t0.AVERAGE)]
    return rows.assign(task=rows["task"].astype(str)).set_index([*OWNER, *SETTING, "task"])


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """CK1 and T0 smoke runs of one cell with the printed T0 output."""
    root, printed = tmp_path_factory.mktemp("t0"), io.StringIO()
    with pytest.MonkeyPatch.context() as patch:
        # ponytail: eight updates may leave a score under the floor; lift it here only.
        patch.setattr(j1, "VARIANCE_FLOOR", 0.0)
        assert ck.main(["--cell", CELL, "--device", "cpu", "--smoke",
                        "--output", str(root / "ck1.csv"),
                        "--heldout", str(root / "ck1_heldout.csv"),
                        "--checkpoint-dir", str(root / "ck1")]) == 0
    with contextlib.redirect_stdout(printed):
        assert _main(root) == 0
    return root, printed.getvalue()


def test_smoke_publishes_every_row_once(smoke):
    """Arms, averages and contrasts are present and consistent, and nothing is overwritten."""
    root, printed = smoke
    data, table = (root / "t0.csv").read_bytes(), _read(root)
    assert f"csv_sha256={hashlib.sha256(data).hexdigest()}" in printed
    arms, contrasts = (table[table["record"] == name] for name in (i0.ARM, i0.CONTRAST))
    n_settings = len(t0.HEADS) * len(t0.SMOKE.budgets)
    assert len(arms) == 15 * n_settings * (t0.SMOKE.n_tasks + 1)
    assert len(contrasts) == 22 * n_settings
    assert (arms["log_loss"].notna() == (arms["status"] == e0.COMPLETE)).all()
    assert set(arms.loc[arms["arm"] == PCA, "status"]) == {e0.COMPLETE}
    np.testing.assert_allclose(
        arms["excess_log_loss"], arms["log_loss"] - arms["bayes_log_loss"], atol=1e-12)
    tasks = _task_rows(table)
    assert (tasks.groupby(["task", "budget"])["labels_sha256"].nunique() == 1).all()
    expected = tasks.groupby(level=[*OWNER, *SETTING])["log_loss"].agg(
        lambda values: values.mean(skipna=False))
    averages = arms[arms["task"] == t0.AVERAGE].set_index([*OWNER, *SETTING])["log_loss"]
    np.testing.assert_allclose(averages, expected.loc[averages.index], atol=1e-12)
    loss, reference = averages.to_dict(), [f"reference_{name}" for name in OWNER]
    for row in contrasts.to_dict("records"):
        pair = [loss[tuple(row[name] for name in (*owner, *SETTING))]
                for owner in (OWNER, reference)]
        assert row["delta"] == pytest.approx(pair[0] - pair[1], abs=1e-12, nan_ok=True)
        assert (row["delta_se"] > 0.0) == (row["status"] == e0.COMPLETE)
    with pytest.raises(FileExistsError):
        _main(root)
    assert (root / "t0.csv").read_bytes() == data


def test_tasks_and_labels_precede_every_encoder(smoke, monkeypatch):
    """Tasks and labels exist before encoders load, and they equal the published ones."""
    drawn, draw = {}, t0.draw

    def logged(tasks, world, role, n):
        """Record and return one labelled draw."""
        drawn[role] = world, tasks, draw(tasks, world, role, n)
        return drawn[role][-1]

    def refuse(*args):
        """Stop the run where the encoders would load."""
        raise LookupError("encoders")

    monkeypatch.setattr(t0, "draw", logged)
    monkeypatch.setattr(a3, "load_encoders", refuse)
    with pytest.raises(LookupError, match="encoders"):
        _run(smoke[0])
    assert set(drawn) == {d0.HEAD_TRAIN, d0.HEAD_DEV, d0.DIAG}
    (world, tasks, held), table = drawn[d0.DIAG], _read(smoke[0])
    assert set(table["eval_y_sha256"]) == {array_sha256(held.y)}
    assert list(table["task_columns"].dropna().unique()) == [
        "/".join(map(str, task.columns)) for task in tasks]
    earlier = d0.sample_rows(world, d0.DIAG, len(held.x), replicate=i0.DIAG_REPLICATE)
    assert not np.isin(held.x, earlier).any()


def test_primary_tasks_are_bounded_and_shared_by_both_cells():
    """Six tasks use distinct columns, bounded logits and the same columns in both cells."""
    columns = []
    for nonlinear in (False, True):
        world = d0.make_world(e0.SEED, e0.PRIMARY.world_id, nonlinear=nonlinear)
        tasks = t0.make_tasks(world, t0.PRIMARY.n_tasks)
        p = t0.draw(tasks, world, d0.DIAG, 1024).p
        assert p.shape == (6, 1024) and np.abs(np.log(p / (1.0 - p))).max() <= 3.2 + 1e-9
        columns.append([task.columns for task in tasks])
    assert columns[0] == columns[1]
    assert all(len(set(found)) == 4 and set(found) < set(range(64)) for found in columns[0])


def test_evaluation_rows_enter_no_fit(smoke, monkeypatch):
    """Other evaluation rows and labels change the scores and leave every head unchanged."""
    draw = t0.draw

    def changed(tasks, world, role, n):
        """Draw with other evaluation rows and labels."""
        found = draw(tasks, world, role, n)
        if role != d0.DIAG:
            return found
        return found._replace(x=1.0 - 3.0 * found.x, y=1 - found.y)

    monkeypatch.setattr(t0, "draw", changed)
    monkeypatch.setattr(a3, "ENCODERS", ((ck.SELECTED, JEPA),))
    after = _task_rows(_run(smoke[0]))
    before = _task_rows(_read(smoke[0])).loc[after.index]
    assert len(after) == 5 * len(t0.HEADS) * t0.SMOKE.n_tasks
    assert list(before["labels_sha256"]) == list(after["labels_sha256"])
    for name in ("selected_l2", "dev_log_loss"):
        np.testing.assert_allclose(before[name], after[name], rtol=0, atol=1e-8)
    assert (before["log_loss"].to_numpy() != after["log_loss"].to_numpy()).all()

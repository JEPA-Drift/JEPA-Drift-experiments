"""Focused S1 checks; run `python -m pytest` from the repository root."""
import contextlib
import hashlib
import io

import numpy as np
import pandas as pd
import pytest

from experiments import masked_night_checkpoint_ablation as ck
from experiments import masked_night_checkpoint_information as ck2
from experiments import masked_night_data as d0
from experiments import masked_night_jepa as j0
from experiments import masked_night_missing_stress as s1
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_readout_ablation as a3
from experiments import masked_night_run as e0
from experiments import masked_night_task_transfer as t0
from experiments import masked_night_train as j1
from experiments.masked_night_linear import PCA, RAW
from experiments.masked_night_reconstruction import (
    FROZEN_RANDOM, JEPA, RECONSTRUCTION, SHUFFLED_JEPA)

CELL, READOUTS = d0.LINEAR_SHARED, (a3.MEAN, a3.TOKEN_PCA)
ABSENT = s1.absent_columns(e0.SMOKE.world_id)
LABEL = "/".join(map(str, ABSENT))
OWNERS = [
    *(((label, readout), arm) for label, arm in a3.ENCODERS for readout in READOUTS),
    *(((ck.NO_SELECTION, t0.NO_READOUT), arm) for arm in t0.LINEAR_ARMS)]
OWNER = [*s1.PARTS, "arm"]


def _rows(role, n):
    """Rows of one role in the smoke world."""
    return d0.sample_rows(d0.make_world(e0.SEED, e0.SMOKE.world_id), role, n)


def _main(root):
    """Exit status of one S1 smoke run."""
    return s1.main(["--cell", CELL, "--device", "cpu", "--smoke",
                    "--ck1-csv", str(root / "ck1.csv"),
                    "--ck1-checkpoint-dir", str(root / "ck1"),
                    "--output", str(root / "s1.csv")])


def _expected_pairs():
    """Every declared contrast as (checkpoint, readout, absent_columns, arm) twice."""
    pairs = [(*mode, LABEL, arm, *mode, s1.NO_ABSENCE, arm) for mode, arm in OWNERS]
    for readout in READOUTS:
        for label in (ck.SELECTED, ck.FINAL_EPOCH):
            for *mode, arm in (
                    (ck.NO_SELECTION, readout, FROZEN_RANDOM), (label, readout, SHUFFLED_JEPA),
                    (ck.SELECTED, readout, RECONSTRUCTION),
                    (ck.NO_SELECTION, t0.NO_READOUT, PCA)):
                pairs.append((label, readout, LABEL, JEPA, *mode, LABEL, arm))
    return pairs


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    """CK1 and S1 smoke runs of one cell with the printed S1 output."""
    root, printed = tmp_path_factory.mktemp("s1"), io.StringIO()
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


def test_smoke_publishes_every_arm_and_pair_once(smoke):
    """Both versions of every arm share their paths, and nothing is overwritten."""
    root, printed = smoke
    data = (root / "s1.csv").read_bytes()
    table = pd.read_csv(root / "s1.csv", float_precision="round_trip")
    assert f"csv_sha256={hashlib.sha256(data).hexdigest()}" in printed and "setup={" in printed
    assert len(set(ABSENT)) == 16 and set(ABSENT) < set(range(d0.OBS_DIM))
    arms, contrasts = (table[table["record"] == name] for name in (r0.ARM, r0.CONTRAST))
    assert list(arms[OWNER].drop_duplicates().itertuples(index=False, name=None)) == [
        (*mode, label, arm) for label in (s1.NO_ABSENCE, LABEL) for mode, arm in OWNERS]
    pairs = contrasts[[*OWNER, *(f"reference_{name}" for name in OWNER)]].drop_duplicates()
    assert list(pairs.itertuples(index=False, name=None)) == _expected_pairs()
    assert set(arms["status"]) == {e0.COMPLETE}
    cohorts = arms.groupby(["role", "target_kind", "kl_alt_null"], dropna=False)
    assert (cohorts["rows_sha256"].nunique() == 1).all()
    raw = arms[arms["arm"] == RAW].groupby("absent_columns")["n_active"].unique()
    assert raw[s1.NO_ABSENCE].tolist() == [64] and raw[LABEL].tolist() == [48]
    with pytest.raises(FileExistsError):
        _main(root)
    assert (root / "s1.csv").read_bytes() == data


def test_complete_mean_rows_repeat_ck1(smoke):
    """Complete MEAN rows equal the CK1 held-out rows, as A3 requires, as published text."""
    found, expected = (pd.read_csv(smoke[0] / name, dtype=str)
                       for name in ("s1.csv", "ck1_heldout.csv"))
    found = found[(found["readout"] == a3.MEAN) & (found["absent_columns"] == s1.NO_ABSENCE)]
    extra = ["setup_sha256", *(prefix + name for prefix in ("", "reference_")
                               for name in ("readout", "absent_columns"))]
    tables = []
    for table in (found, expected):
        keep = (table["record"] == r0.ARM) & table["arm"].isin(e0.LEARNED_ARMS)
        tables.append(table[keep].drop(columns=extra, errors="ignore").reset_index(drop=True))
    assert len(tables[0])
    pd.testing.assert_frame_equal(*tables)


def test_absent_values_reach_no_representation(smoke, monkeypatch):
    """Other absent values in PRETRAIN and in the rows change nothing; observed ones do."""
    forward, seen, absent = j0.FeatureEncoder.forward, set(), list(ABSENT)
    observed = np.setdiff1d(np.arange(d0.OBS_DIM), absent)

    def logged(self, values, missing, columns):
        """Record the columns of one encoder call."""
        seen.add(tuple(np.asarray(columns).tolist()))
        return forward(self, values, missing, columns)

    monkeypatch.setattr(j0.FeatureEncoder, "forward", logged)
    clean = _rows(d0.PRETRAIN, e0.SMOKE.recipe.n_pretrain), _rows(d0.PRE_DEV, 32)
    changed = [rows.copy() for rows in clean]
    for rows in changed:
        rows[:, absent] = 7.0 - 3.0 * rows[:, absent] ** 2
    moved = clean[1].copy()
    moved[:, observed] += 1.0
    for owner in OWNERS:
        (state, encode), (other_state, other) = (
            s1.absent_arm(owner, smoke[0] / "ck1", rows[0], ABSENT, "cpu")
            for rows in (clean, changed))
        assert state == other_state
        np.testing.assert_array_equal(encode(clean[1]), other(changed[1]))
        assert not np.allclose(encode(clean[1]), encode(moved))
    assert seen == {tuple(observed.tolist())}


def test_complete_encoders_equal_a3(smoke):
    """Complete neural arms have the A3 status, fields and representations."""
    root, pretrain = smoke[0], _rows(d0.PRETRAIN, e0.SMOKE.recipe.n_pretrain)
    table, _ = ck2.load_ck1(root / "ck1.csv", root / "ck1", CELL, e0.SMOKE, pretrain)
    arms, rows = s1.load_arms(table, root / "ck1", pretrain, ABSENT, "cpu"), _rows(d0.PRE_DEV, 32)
    for (mode, arm), (*described, encode) in a3.load_encoders(
            table, root / "ck1", pretrain, "cpu").items():
        *found, complete = arms[(*mode, s1.NO_ABSENCE), arm]
        assert found == described
        np.testing.assert_array_equal(complete(rows), encode(rows))

"""Focused contracts of the F28-L09 kernel reference: pins, roles, fits, scores and the smoke."""
import json

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_l4_b01 as b01
from experiments import dec28_l4_f28_l09 as l09
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, COVARIANCE, HOLD, MEAN, ONSET, PRIVATE_SCALE_X2, SHARED_DIM, TICKS)
from jepadrift.monitors.online_kernel_cusum import score_kernel_cusum

START = l09.START


@pytest.fixture(scope="module")
def toy():
    """Toy study with its frozen arms and sealed fields."""
    study = l09.toy_study()
    frozen, sealed, _, _ = l09.fit_arms(study, l09.TOY)
    return study, frozen, sealed


def _batch(toy, cell, frozen=None):
    key = l09.PLANS[l09.TOY][cell.role]
    bases = range(key.first, key.first + 2)
    return l09.run_batch(toy[0], frozen or toy[1], key, cell, bases, {})


def test_design_pins_the_port_and_keeps_final_roles_closed():
    fixed = l09.design()
    assert fixed["closed"] == [CAL, HOLD, ALT]
    assert fixed["useful_window"] == [126, 189]
    assert len(fixed["arms"]) == 6
    for role in (CAL, HOLD, ALT):
        for stage in (l09.FIT, l09.DEV):
            with pytest.raises(ValueError, match="closed"):
                l09.open_key(l09.PRODUCTION, role, stage)


def test_changed_port_is_refused(monkeypatch):
    files = {**l09.C08["files"], "online_kernel_cusum.LICENSE": "0" * 64}
    monkeypatch.setitem(l09.C08, "files", files)
    with pytest.raises(ValueError, match="sha256"):
        l09.check_c08()


def test_overlapping_roles_are_refused(monkeypatch):
    plan = {**l09.PLANS[l09.TOY], l09.DEV_NULL: b01.Key("DIAG", 7910000, 4)}
    monkeypatch.setitem(l09.PLANS, l09.TOY, plan)
    with pytest.raises(ValueError, match="distinct"):
        l09.check_plans()


def test_variance_fallback_and_refusal():
    """The two IA witnesses: three blocks refused and one accepted, then both refused."""
    axis = np.eye(1, 8)
    runs = np.repeat([0, 1] * 4, (10, 10, 21, 44, 21, 9, 12, 1))
    state, attempts = l09.fit_kernel(runs[:, None] * axis)
    assert [part["status"] for part in attempts] == [l09.REFUSED, l09.ACCEPTED]
    assert attempts[0]["reason"] == l09.REFUSAL and state.blocks.shape == (1, 16, 8)
    state, attempts = l09.fit_kernel((np.arange(128) % 2)[:, None] * axis)
    assert state is None
    assert [part["reason"] for part in attempts] == [l09.REFUSAL] * 2


@pytest.mark.parametrize("target", (MEAN, COVARIANCE))
def test_episode_changes_only_the_useful_window(toy, target):
    key = l09.PLANS[l09.TOY][l09.DEV_EPISODE]
    clean, scaled = (l09.draw_batch(
        toy[0], key, l09.Cell(l09.DEV_EPISODE, target, stratum), [key.first])
        for stratum in (CLEAN, PRIVATE_SCALE_X2))
    null, rows = clean
    moved = (rows[0, 0] != null[0]).any(axis=1)
    np.testing.assert_array_equal(np.flatnonzero(moved) + 1, np.arange(126, 190))
    np.testing.assert_array_equal(rows[:, 1], -rows[:, 0])
    np.testing.assert_array_equal(scaled[1][..., :SHARED_DIM], rows[..., :SHARED_DIM])
    np.testing.assert_array_equal(
        scaled[1][:, :, ONSET:, SHARED_DIM:], 2.0 * rows[:, :, ONSET:, SHARED_DIM:])


def test_both_detectors_read_the_same_codes_on_the_accepted_clock(toy):
    found = _batch(toy, l09.Cell(l09.DEV_NULL, l09.NONE, CLEAN))
    for name, (_, state) in toy[1].items():
        paths, kernel = found.paths[name], found.scores[name, l09.KERNEL]
        assert not paths.flags.writeable and paths.shape == (4, TICKS, 8)
        assert np.isneginf(kernel[:, :START]).all()
        np.testing.assert_array_equal(
            kernel[0, START:], score_kernel_cusum(state, paths[0, START:])[0])
        altered = paths.copy()
        altered[:, ONSET:] = 1.0 - 2.0 * altered[:, ONSET:]
        again = l09.kernel_scores(state, altered)
        np.testing.assert_array_equal(again[:, :ONSET], kernel[:, :ONSET])


def test_only_page_ties_the_reflected_odd_paths(toy):
    found = _batch(toy, l09.Cell(l09.DEV_NULL, l09.NONE, CLEAN))
    for name in ("ODD_JEPA8", "ODD_RECONSTRUCTION8", "ODD_PCA8"):
        page, kernel = (found.scores[name, one] for one in (l09.PAGE, l09.KERNEL))
        np.testing.assert_allclose(page[1::2], page[::2], rtol=1e-9, atol=1e-12)
        assert l09.largest_gap(kernel[1::2], kernel[::2]) > 1e-3


def test_kernel_state_ignores_monitored_rows(toy):
    _, frozen, sealed = toy
    _batch(toy, l09.Cell(l09.DEV_EPISODE, COVARIANCE, PRIVATE_SCALE_X2))
    for name, (_, state) in frozen.items():
        assert state.bandwidth_source == l09.c08.FIT_MEDIAN
        assert l09.kernel_fields(state)["kernel_sha256"] == sealed[name]["kernel_sha256"]


def test_refused_kernel_keeps_page_and_the_other_arms(toy):
    name = l09.ARMS[0]
    frozen = {**toy[1], name: toy[1][name]._replace(kernel=None)}
    found = _batch(toy, l09.Cell(l09.DEV_NULL, l09.NONE, CLEAN), frozen)
    assert (name, l09.PAGE) in found.scores and (name, l09.KERNEL) not in found.scores
    assert len(found.scores) == 2 * len(l09.ARMS) - 1


def test_smoke_publishes_costs_without_outcomes(tmp_path):
    assert l09.main(["smoke", "--output-dir", str(tmp_path)]) == 0
    fit, dev = (json.loads((tmp_path / f"{stage}.json").read_text()) for stage in ("FIT", "DEV"))
    assert fit["scope"] == dev["scope"] == l09.TOY and list(fit["arms"]) == list(l09.ARMS)
    assert {name.split()[0] for name in dev["cohorts"]} == {l09.DEV_NULL, l09.DEV_EPISODE}
    table = pd.read_csv(tmp_path / "DEV.csv")
    assert set(table["record"]) == {l09.CELL, l09.TIMING, l09.PROJECTION}
    words = "cutoff", "boundary", "hit", "alarm", "recall", "delay"
    assert not [name for name in table if any(word in name for word in words)]
    cells = table[table["record"] == l09.CELL]
    groups = cells.groupby(["role", "target", "stratum", "arm"])["mapped_sha256"]
    assert (groups.nunique() == 1).all()
    projected = table[table["record"] == l09.PROJECTION]
    assert list(projected["role"]) == [CAL, HOLD, ALT]
    assert list(projected["base_cells"]) == [1024, 2048, 512]
    with pytest.raises(FileExistsError):
        l09.main(["smoke", "--output-dir", str(tmp_path)])


def test_dev_refuses_another_fit(tmp_path):
    (tmp_path / "FIT.json").write_text("{}")
    args = l09.argparse.Namespace(output_dir=tmp_path, fit_sha256="0" * 64, code_commit=None)
    with pytest.raises(ValueError, match="sha256"):
        l09.run_dev(args, None, l09.TOY, 0.0)

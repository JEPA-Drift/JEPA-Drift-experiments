"""Focused tests of experiments.dec28_l4_f28_l13 on the CPU, without any checkpoint."""
import argparse
import ast
import json
import shutil
from itertools import product
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_l4_b15 as b15
from experiments import dec28_l4_center_risk as cr
from experiments import dec28_l4_f28_l13 as l13
from experiments import masked_night_monitor as monitor
from experiments import masked_night_monitor_run as r0
from experiments import masked_night_run as e0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, PRIVATE_SCALE_X2
from experiments.masked_night_train import COMPLETE

COMMIT = "0" * 40
PEER_FILE = Path(l13.__file__).resolve().parents[1] / "peer" / "f28-i03" / l13.PEER["path"]


@pytest.fixture(scope="module")
def toy(tmp_path_factory):
    """Options of one complete toy run."""
    return l13.run_toy(tmp_path_factory.mktemp("l13"), COMMIT)


def rows_and_fit(seed=0):
    """(3, 80, 64) random rows with unequal column scales, and their mean squares."""
    rng, scale = np.random.default_rng(seed), np.geomspace(0.5, 4.0, 64)
    return rng.standard_normal((3, 80, 64)) * scale, scale ** 2


def table(args, name):
    """One published CSV of a run."""
    return pd.read_csv(args.results / f"{name}.csv", float_precision="round_trip")


def test_divisor_is_the_rms_of_the_32_earlier_rows():
    rows, fit = rows_and_fit()
    found = l13.relative_rms(rows, fit)
    for tick in (0, 1, 31, 32, 33, 79):
        past = rows[:, max(0, tick - 32):tick] ** 2 / fit
        energy = (past.sum(axis=1) + max(0, 32 - tick)) / 32.0
        np.testing.assert_allclose(found[:, tick], np.sqrt(energy), rtol=1e-12)
    moved = rows.copy()
    moved[:, 40] += 5.0
    changed = (l13.relative_rms(moved, fit) != found).any(axis=(0, 2))
    assert np.flatnonzero(changed).tolist() == list(range(41, 73))


def test_floor_units_and_center():
    rows, fit = rows_and_fit()
    center = np.linspace(-1.0, 1.0, 64)
    still = np.broadcast_to(center, rows.shape)
    inputs, divisor = l13.transform(l13.ON, still, fit, center)
    np.testing.assert_array_equal(inputs, still)
    np.testing.assert_array_equal(divisor[:, 0], 1.0)
    np.testing.assert_array_equal(divisor[:, 32:], np.sqrt(l13.RMS_FLOOR))
    at_scale = center + np.sqrt(fit) * np.where(rows > 0.0, 1.0, -1.0)
    found = l13.transform(l13.ON, at_scale, fit, center)[0]
    np.testing.assert_allclose(found, at_scale, rtol=1e-9, atol=1e-12)
    same, ones = l13.transform(l13.OFF, rows, fit)
    assert same is rows and (ones == 1.0).all()


def test_rms_commutes_with_the_reflection():
    rows, fit = rows_and_fit(1)
    plain, divisor = l13.transform(l13.ON, rows, fit)
    mirror, other = l13.transform(l13.ON, -rows, fit)
    np.testing.assert_array_equal(mirror, -plain)
    np.testing.assert_array_equal(other, divisor)


@pytest.mark.skipif(not PEER_FILE.exists(), reason="the optional F28-I03 peer file is absent")
def test_divisor_agrees_with_the_peer_reference_per_column():
    data = PEER_FILE.read_bytes()
    assert e0._sha256(data) == l13.PEER["sha256"]
    nodes = [node for node in ast.parse(data).body
             if isinstance(node, ast.FunctionDef) and node.name == l13.PEER["function"]]
    names = {"np": np, "RMS_WINDOW": l13.RMS_WINDOW, "_position": lambda value, name: value,
             "_finite": lambda value, name, ndim: np.asarray(value, dtype=np.float64)}
    exec(compile(ast.Module(nodes, []), str(PEER_FILE), "exec"), names)
    rows, fit = rows_and_fit(2)
    own = l13.relative_rms(rows, fit)
    for column in (0, 63):
        unit = rows[:, :, [column]] / np.sqrt(fit[column])
        peer = names[l13.PEER["function"]](unit, 1.0, floor=l13.RMS_FLOOR)[1]
        np.testing.assert_allclose(own[:, :, column], peer, rtol=1e-12)


def test_keys_are_disjoint_and_unclaimed():
    l13.check_keys()
    production = l13.KEYS[l13.PRODUCTION]
    assert [production[role].n_base for role in (CAL, HOLD, ALT)] == [512, 1024, 128]


def test_cohorts_are_the_b15_rows_of_one_shared_base():
    source, key = l13.make_source(l13.TOY), l13.KEYS[l13.TOY][ALT]
    null = next(l13.draw(source, key))
    for condition, rows in l13.cohorts(ALT, source, null).items():
        for place in range(key.n_base):
            twin, observed = b15.draw_base(source, (l13.CASE, condition), key.first + place)
            np.testing.assert_array_equal(null[place], twin)
            np.testing.assert_array_equal(rows[place], observed[0])
    assert l13.CASE.last == 189 and l13.cohorts(HOLD, source, null)[CLEAN] is null


def test_interaction_is_the_paired_difference_of_differences():
    first = {
        (l13.OFF, l13.RAW): [-1, -1, -1, -1], (l13.OFF, l13.ODD): [130, -1, 150, -1],
        (l13.ON, l13.RAW): [140, 140, -1, -1], (l13.ON, l13.ODD): [126, 150, 189, 190]}
    view = l13.VIEWS[0]
    hits = {(l13.Arm(view, *cell), CLEAN): np.array(part) for cell, part in first.items()}

    def measured():
        """{(contrast, metric): row} of the one view and condition that has hits."""
        rows = l13.contrast_rows(ALT, hits)
        other = [row for row in rows if (row["view"], row["condition"]) != (view, CLEAN)]
        assert {row["status"] for row in other} == {r0.PAIR_UNUSABLE}
        return {(row["contrast"], row["metric"]): row for row in rows if row not in other}

    found = measured()
    assert found[l13.INTERACTION, "USEFUL_LOSS"]["delta"] == 38.75
    assert found[l13.INTERACTION, "BEFORE_OFFSET"]["delta"] == -0.25
    hits[l13.Arm(view, l13.ON, l13.ODD), CLEAN][0] = monitor.INVALID
    found = measured()
    assert found[l13.INTERACTION, "USEFUL_LOSS"]["status"] == r0.PAIR_INVALID
    assert found["ODD_MINUS_RAW_AT_RMS_OFF", "USEFUL_LOSS"]["status"] == COMPLETE


def test_unusable_calibration_keeps_its_status_alone():
    values, (first, flat, *_, broken) = np.arange(40.0), l13.ARMS
    maxima = {(arm, name): values for arm in l13.ARMS for name in (CLEAN, PRIVATE_SCALE_X2)}
    maxima[first, PRIVATE_SCALE_X2] = values + 10.0
    maxima[flat, PRIVATE_SCALE_X2] = np.zeros(40)
    maxima[broken, CLEAN] = np.where(values == 3.0, np.nan, values)
    args = argparse.Namespace(scope=l13.TOY)
    cuts, states = l13.read_cuts(args, {"cuts": l13.calibrate(maxima, 40)})
    assert (states[flat], states[broken]) == (r0.CAL_DEGENERATE, r0.CAL_INVALID)
    assert set(cuts) == set(l13.ARMS) - {flat, broken}
    assert (cuts[first].boundary, cuts[first].binding) == (48.0, (PRIVATE_SCALE_X2,))


def test_toy_run_publishes_every_row_with_all_four_risks(toy):
    hold, alt, signal = (table(toy, name) for name in (HOLD, ALT, l13.SIGNAL))
    assert [len(part) for part in (hold, alt, signal)] == [54, 114, 16]
    assert list(hold) == list(l13.COLUMNS[HOLD]) and list(alt) == list(l13.COLUMNS[ALT])
    arms = hold[hold["record"] == r0.ARM]
    risks = {tuple(row[:4]): row[4] for row in arms[
        ["view", "rms", "oddness", "condition", "attained_risk"]].itertuples(index=False)}
    rows = alt[alt["contrast"] == l13.INTERACTION].to_dict("records")
    assert len(rows) == 18
    for row, (rms, oddness, label) in product(rows, l13.CORNERS):
        expected = risks[row["view"], rms, oddness, row["condition"]]
        np.testing.assert_equal(row[f"{label}_attained_risk"], expected)
    assert set(zip(arms["oddness"], arms["encoder_passes"])) == {("RAW", 1), ("ODD", 2)}
    assert {path.name for path in toy.results.iterdir()} == {
        "DESIGN.json", "FIT.json", "CAL.json", "HOLD.csv", "HOLD.json", "ALT.csv",
        "ALT_SIGNAL.csv", "ALT.json"}
    assert {path.name for path in toy.private_root.iterdir()} == {
        ".gitignore", "cal_maxima.npz", "hold_first_hits.npz", "alt_first_hits.npz"}


def test_signal_rows_compare_alt_with_its_null_twin(toy):
    signal = table(toy, l13.SIGNAL).set_index(["rms", "phase"]).sort_index()
    exact = signal.loc[(l13.OFF, "EPISODE")]
    np.testing.assert_allclose(exact["delivered_over_applied"], 1.0, rtol=1e-9)
    np.testing.assert_allclose(exact["aligned_fraction"], 1.0, rtol=1e-9)
    assert (signal.loc[(l13.OFF, "AFTER_OFFSET_32"), "delivered_norm"] == 0.0).all()
    assert (signal.loc[(l13.ON, "AFTER_OFFSET_32"), "delivered_norm"] > 0.0).all()


def test_gates_refuse_repeated_changed_or_missing_records(toy, tmp_path):
    with pytest.raises(ValueError, match="must still be closed"):
        l13.run_stage(toy, HOLD)
    args = argparse.Namespace(**vars(toy))
    args.results, args.private_root = tmp_path / "results", tmp_path / "private"
    shutil.copytree(toy.results, args.results)
    for name in ("ALT.json", "ALT.csv", "ALT_SIGNAL.csv"):
        (args.results / name).unlink()
    with open(args.results / "HOLD.csv", "a") as file:
        file.write("\n")
    with pytest.raises(ValueError, match="HOLD.csv file sha256"):
        l13.run_stage(args, ALT)
    args.cal_sha256 = "0" * 64
    with pytest.raises(ValueError, match="CAL.json file sha256"):
        l13.run_stage(args, ALT)
    (args.results / "FIT.json").unlink()
    with pytest.raises(FileNotFoundError):
        l13.run_stage(args, ALT)
    assert not args.private_root.exists()


def test_constant_odd_code_withholds_only_its_contrasts(tmp_path, monkeypatch):
    views = {**cr.toy_views(), l13.VIEWS[0]: lambda rows: rows[:, :8] ** 2}
    monkeypatch.setattr(cr, "toy_views", lambda: views)
    args = l13.run_toy(tmp_path, COMMIT)
    alt = table(args, ALT)
    own, arms = alt["view"] == l13.VIEWS[0], alt["record"] == r0.ARM
    odd = alt[own & arms & (alt["oddness"] == l13.ODD)]
    assert set(odd["status"]) == {r0.NORM_CONSTANT} and odd["useful_loss"].isna().all()
    raw = alt[own & arms & (alt["oddness"] == l13.RAW)]
    assert set(raw["status"]) == {COMPLETE} and raw["useful_loss"].notna().all()
    pairs = alt[own & ~arms]
    usable = pairs["contrast"] == "RMS_ON_MINUS_OFF_AT_RAW"
    assert set(pairs["status"][usable]) == {COMPLETE}
    assert set(pairs["status"][~usable]) == {r0.PAIR_UNUSABLE}
    assert set(alt["status"][~own]) == {COMPLETE}
    cost = json.loads((args.results / "ALT.json").read_text())["cost"]["views"][l13.VIEWS[0]]
    assert (cost["paths_reflection"], cost["two_pass_over_one_pass"]) == (0, None)


def test_smoke_record_has_no_outcome(toy, tmp_path, monkeypatch):
    monkeypatch.setattr(l13, "run_toy", lambda root, code_commit: toy)
    output = tmp_path / "SMOKE.json"
    command = ["smoke", "--output", str(output), "--code-commit", COMMIT]
    assert l13.main(command) == 0
    record = json.loads(output.read_text())
    assert record["outcomes"] == "DROPPED_NOT_EVIDENCE" and len(record["cal_status"]) == 12
    with pytest.raises(FileExistsError):
        l13.main(command)

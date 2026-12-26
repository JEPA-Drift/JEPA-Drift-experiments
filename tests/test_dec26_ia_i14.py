"""I14: the gate reads 64 observed days, every role is frozen in turn and the gated procedure is calibrated whole."""
import inspect
import json
from itertools import groupby

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i14 as run
from experiments.ia_day_tail_transport import make_worlds
from experiments.pca_info_direction_run import LENGTH, ONSET, USEFUL_LAST
from experiments.pca_info_direction_transfer import first_hits

SEED, BASES = 7, range(2)
TINY = dict(n_dev=20, n_cal=20, n_hold=4, n_alt=4)
GATE = run.Gate(medians=(3.0, 6.0), offsets=(8.0, 12.0))


@pytest.fixture(scope="module")
def inputs():
    """Worlds with the common reference FIT, its operators and the strata of the test seed."""
    return run.make_inputs(SEED)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """(output directory, ordered draw and save events, {table: frame}) of one tiny command-line run."""
    output, events = tmp_path_factory.mktemp("i14") / "study", []
    deliver, write = run.deliver_law, run.save_fair_csv

    def draw(world, cell, role, bases):
        events.append(role)
        return deliver(world, cell, role, bases)

    def save(frame, path):
        events.append(path.name)
        write(frame, path)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "deliver_law", draw)
        patch.setattr(run, "save_fair_csv", save)
        sizes = [text for name, n in TINY.items() for text in (f"--{name.replace('_', '-')}", str(n))]
        assert run.main(["--output", str(output), "--seed", str(SEED), *sizes]) == 0
    return output, events, {path.stem: pd.read_csv(path) for path in output.glob("*.csv")}


def delivered(inputs, family, stratum, role):
    """Raw rows of one cell and role on the test bases."""
    worlds, _, cells = inputs
    return run.deliver_law(worlds[family], cells[stratum], role, BASES)[0]


def test_both_families_use_the_gaussian_reference_fit(inputs):
    """One frozen operator serves both worlds, and replacing the FIT leaves the raw GARCH rows unchanged."""
    worlds, operators, cells = inputs
    original = make_worlds(SEED, run.K20)
    assert all(world.fit is operators.fit for world in worlds.values())
    np.testing.assert_array_equal(operators.fit.center, original["GAUSSIAN"].fit.center)
    own = run.deliver_law(original["GARCH_T7"], cells["QUARTER_X2"], "CAL", BASES)[0]
    np.testing.assert_allclose(delivered(inputs, "GARCH_T7", "QUARTER_X2", "CAL"), own, rtol=1e-9, atol=1e-9)


def test_the_feature_is_the_mean_moment_ratio_of_the_prefix(inputs):
    """The feature equals its definition, ignores every row from day 65 on and stays finite at a zero moment."""
    operators = inputs[1]
    raw = delivered(inputs, "GARCH_T7", "CLEAN", "DEV_NULL")
    rows = operators.fit.canonical(raw)[:, :64]
    feature = run.prefix_feature(operators, raw)
    expected = (np.mean(rows ** 4, axis=1) / np.mean(rows ** 2, axis=1) ** 2).mean(axis=1)
    np.testing.assert_allclose(feature, expected, rtol=1e-12)
    changed = raw.copy()
    changed[:, 64:] = np.nan
    np.testing.assert_array_equal(run.prefix_feature(operators, changed), feature)
    np.testing.assert_array_equal(run.prefix_feature(operators, np.tile(operators.fit.center, (2, 64, 1))), 1.0)


def test_invalid_prefixes_are_refused(inputs):
    """Non-finite days, a short history, another width and a single path without a batch axis raise."""
    operators, raw = inputs[1], delivered(inputs, "GAUSSIAN", "CLEAN", "DEV_NULL")
    broken = raw.copy()
    broken[0, 3, 0] = np.inf
    for rows in (broken, raw[:, :63], raw[:, :, :-1], raw[0], raw[:0]):
        with pytest.raises(ValueError):
            run.prefix_feature(operators, rows)


def test_paths_are_past_only_and_need_no_family(inputs):
    """Rows from day 200 on move no earlier score or gate decision; inference takes rows and frozen objects only."""
    assert list(inspect.signature(run.gated_score).parameters) == ["operators", "gate", "raw"]
    assert list(inspect.signature(run.prefix_feature).parameters) == ["operators", "raw"]
    assert list(inspect.signature(run.Gate.predict).parameters) == ["self", "feature"]
    operators = inputs[1]
    for family in run.FAMILIES:
        raw = delivered(inputs, family, "QUARTER_X2", "HOLD")
        changed = raw.copy()
        changed[:, 199:] += 4.0 * operators.fit.scale
        (*own, predicted), (*moved, again) = (run.gated_score(operators, GATE, rows) for rows in (raw, changed))
        np.testing.assert_array_equal(predicted, again)
        for path, other in zip(own, moved):
            np.testing.assert_allclose(other[:, :199], path[:, :199], rtol=0.0, atol=1e-12)
            assert np.abs(other[:, 199:] - path[:, 199:]).max() > 0.0
        np.testing.assert_array_equal(own[1], own[0] - np.array(GATE.offsets)[predicted][:, None])


def test_alt_signs_share_one_gate_decision(inputs):
    """Plus and minus paths of a base have the same feature, and disagreeing signs are refused."""
    feature = run.prefix_feature(inputs[1], delivered(inputs, "GARCH_T7", "QUARTER_X2", "ALT")).reshape(2, -1)
    np.testing.assert_array_equal(feature[0], feature[1])
    with pytest.raises(RuntimeError):
        run.gate_rows(GATE, "ALT", {("GAUSSIAN", "CLEAN"): np.array([[0, 1], [0, 0]])})


def test_the_gate_is_deterministic_and_ties_go_to_gaussian():
    """The median order sets the side; a feature at the cutoff and equal medians both give the Gaussian family."""
    feature = np.array([2.0, 4.5, 7.0])
    assert GATE.cutoff == 4.5 and GATE.predict(feature).tolist() == [0, 0, 1]
    assert run.Gate((6.0, 3.0), (8.0, 12.0)).predict(feature).tolist() == [1, 0, 0]
    assert run.Gate((4.0, 4.0), (8.0, 12.0)).predict(feature).tolist() == [0, 0, 0]


def test_the_gate_and_offsets_come_from_dev_cells():
    """Medians read CLEAN features; each offset is the larger stratum cutoff of its family and must be finite."""
    rng = np.random.default_rng(3)
    dev = {cell: {"R1": rng.random(40), "feature": rng.random(40)} for cell in run.CELLS}
    gate = run.freeze_gate(dev)
    assert gate == run.freeze_gate({cell: dev[cell] for cell in reversed(run.CELLS)})
    for i, family in enumerate(run.FAMILIES):
        assert gate.medians[i] == np.median(dev[family, "CLEAN"]["feature"])
        assert gate.offsets[i] == max(np.sort(dev[family, stratum]["R1"])[38] for stratum in run.STRATA)
    with pytest.raises(ValueError):
        run.freeze_gate({cell: {name: values[:18] for name, values in group.items()} for cell, group in dev.items()})


def test_the_gated_cutoff_is_fitted_on_transformed_maxima():
    """Gated cutoffs follow the gated maxima of all four cells; raw maxima only set the other two policies."""
    rng = np.random.default_rng(5)
    cal = {cell: {"R1": 10.0 + i + rng.random(120), run.GATED: rng.random(120) - i}
           for i, cell in enumerate(run.CELLS)}
    raised = {cell: dict(group, R1=group["R1"] + 100.0) for cell, group in cal.items()}
    cuts, other = run.freeze_cutoffs(cal), run.freeze_cutoffs(raised)
    for m, alpha in enumerate(run.ALPHAS):
        gated, broad = cuts[run.GATED, run.ANY][m], cuts[run.BROAD, run.ANY][m]
        known = [cuts[run.KNOWN, family][m]["cutoff"] for family in run.FAMILIES]
        assert gated["cutoff"] == max(run.strict_cutoff(group[run.GATED], alpha)[0] for group in cal.values())
        assert gated["binding_cell"] == "GAUSSIAN_CLEAN" and broad["binding_cell"] == "GARCH_T7_QUARTER_X2"
        assert dict(gated) == dict(other[run.GATED, run.ANY][m]) and broad["cutoff"] == max(known) == known[1]
        assert other[run.BROAD, run.ANY][m]["cutoff"] == pytest.approx(broad["cutoff"] + 100.0)


def test_hits_are_strict_and_start_on_day_65(inputs):
    """A score at the cutoff is no hit, an infinite cutoff never hits and negative cutoffs skip the unscored days."""
    path = np.full((2, LENGTH), -8.0)
    path[0, 99:] = 1.0
    days = run.first_days(path, [dict(cutoff=value) for value in (1.0, 0.0, -9.0, np.inf)])
    assert days.tolist() == [[-1, -1], [100, -1], [65, 65], [-1, -1]]
    score = run.r1_path(inputs[1], delivered(inputs, "GARCH_T7", "QUARTER_X2", "ALT"))
    records = [dict(cutoff=share * score.max()) for share in (0.25, 0.5, 1.0)]
    np.testing.assert_array_equal(run.first_days(score, records), first_hits(score, records))


def test_a_strong_shift_alarms_in_the_useful_window(inputs):
    """Positive control: four FIT SD on every coordinate from day 126 alarm by day 250; the same null rows do not."""
    operators, raw = inputs[1], delivered(inputs, "GAUSSIAN", "CLEAN", "HOLD")
    shifted = raw.copy()
    shifted[:, ONSET - 1:] += 4.0 * operators.fit.scale
    for rows, alarmed in ((raw, False), (shifted, True)):
        path, gated, _ = run.gated_score(operators, GATE, rows)
        for score, cutoff in ((path, 12.0), (gated, 4.0)):
            days = run.first_days(score, [dict(cutoff=cutoff)])
            assert ((days >= ONSET) & (days <= USEFUL_LAST)).all() if alarmed else (days == -1).all()


def test_every_role_is_drawn_after_the_previous_objects_are_saved(study):
    """The gate is saved before CAL, the cutoffs before HOLD and the HOLD risk before ALT."""
    assert [name for name, _ in groupby(study[1])] == [
        "DEV_NULL", "GATE.csv", "CAL", "CALIBRATION.csv", "GATE.csv", "HOLD", "HOLD.csv", "GATE.csv", "ALT",
        "OUTCOMES.csv", "PAIRED.csv", "GATE.csv"]


def test_the_study_tables_are_complete(study):
    """Every cell, policy and alpha is kept, gate counts are per base and strata repeat one set of decisions."""
    output, _, tables = study
    assert {path.name for path in output.iterdir()} == {"DESIGN.json", *(f"{name}.csv" for name in tables)}
    assert {name: len(table) for name, table in tables.items()} == dict(
        GATE=16, CALIBRATION=12, HOLD=36, OUTCOMES=36, PAIRED=168)
    gate = tables["GATE"]
    counts = gate["predicted_gaussian"] + gate["predicted_garch_t7"]
    assert (counts == gate["role"].map(dict(DEV_NULL=20, CAL=20, HOLD=4, ALT=4))).all()
    clean, scaled = (gate.loc[gate["stratum"] == name, "predicted_garch_t7"].tolist() for name in run.STRATA)
    assert clean == scaled
    classes = tables["OUTCOMES"][["count_early", "count_useful", "count_late", "count_absent"]]
    assert (classes.sum(axis=1) == 2 * TINY["n_alt"]).all()
    assert set(tables["PAIRED"]["edge"]) == set(run.EDGES)
    assert (tables["HOLD"]["privileged"] == (tables["HOLD"]["policy"] == run.KNOWN)).all()
    record = json.loads((output / "DESIGN.json").read_text(encoding="utf-8"))
    assert record["seed"] == SEED and len(set(record["role_roots"].values())) == 5


def test_the_study_cutoff_is_that_of_the_whole_gated_procedure(study, inputs):
    """Rebuilding the frozen gate from its table and the CAL maxima of its path gives the saved cutoffs back."""
    first, cal = study[2]["GATE"].iloc[0], study[2]["CALIBRATION"]
    names = [family.lower() for family in run.FAMILIES]
    gate = run.Gate(*(tuple(first[f"{stem}_{name}"] for name in names)
                      for stem in ("dev_clean_feature_median", "dev_offset")))

    def maxima(_, raw):
        return dict(gated=run.path_maxima(run.gated_score(inputs[1], gate, raw)[1]))

    groups = run.cohort(inputs, "CAL", TINY["n_cal"], maxima)
    expected = [max(run.strict_cutoff(group["gated"], alpha)[0] for group in groups.values()) for alpha in run.ALPHAS]
    np.testing.assert_allclose(cal.loc[cal["policy"] == run.GATED, "cutoff"], expected, rtol=1e-9, atol=1e-9)
    assert np.isfinite(expected[-1])


@pytest.mark.parametrize("roles", [("CAL", "HOLD", "ALT"), ("HOLD", "ALT")])
def test_later_roles_never_move_frozen_objects(study, monkeypatch, roles):
    """Spoiled later rows move decisions, never the DEV gate, nor any cutoff while CAL is intact."""
    deliver, tables = run.deliver_law, {}

    def spoiled(world, cell, role, bases):
        raw, law = deliver(world, cell, role, bases)
        if role in roles:
            raw[:, 9] = 50.0 * world.fit.scale
        return raw, law

    monkeypatch.setattr(run, "deliver_law", spoiled)
    run.run_study(SEED, lambda name, rows: tables.update({name: pd.DataFrame(rows)}), TINY)
    own, other = study[2]["GATE"], tables["GATE"]
    frozen = list(run.Gate((0.0, 0.0), (0.0, 0.0)).columns())
    pd.testing.assert_frame_equal(own[frozen], other[frozen])
    moved = other[other["role"].isin(roles)]
    assert (moved["predicted_garch_t7"] == moved["n_base"]).all()
    if "CAL" not in roles:
        pd.testing.assert_frame_equal(study[2]["CALIBRATION"], tables["CALIBRATION"])


@pytest.mark.parametrize("extra", [["--n-dev", "18"], ["--n-cal", "1"], ["--seed", "-1"]])
def test_invalid_arguments_are_refused(tmp_path, extra):
    """Too few bases or a negative seed end before any directory is made."""
    output = tmp_path / "refused"
    with pytest.raises(SystemExit):
        run.main(["--output", str(output), *extra])
    assert not output.exists()

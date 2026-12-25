"""Equivariance stress: noncommuting maps, transported centers, exact identities, measured gaps and paired frames."""
import json
from dataclasses import replace
from types import MappingProxyType

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_design as design
from experiments import ia_day_equivariance as run
from experiments.pca_info_direction_transfer import retained_kl

SEED, SIZES = 7, dict(n_cal=20, n_hold=4, n_alt=3)
CELLS, LOST = run.declared_strata(), (run.PIPELINE, "ROTATION_FROZEN_UNIT", run.DYNAMIC_ARM)
TABLES = ["FRAMES", "EXACT_IDENTITIES", "EMPIRICAL_GAPS", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED", "COST"]


@pytest.fixture(scope="module")
def source():
    """Source of the declared width."""
    return design.make_source(SEED, design.K20)


@pytest.fixture(scope="module")
def frames(source):
    """Every declared frame on the common FIT."""
    return run.make_frames(source.fit)


@pytest.fixture(scope="module")
def gaps(source, frames):
    """[exact rows, empirical rows], each keyed by check, change and arm."""
    return [{(row["check"], row["change"], row["arm"]): row for row in rows}
            for rows in run.gap_rows(source, frames, CELLS["NUISANCE"], 4)]


def recorded_run(source, patch):
    """(ordered draw and save events, {table: frame}, call that executes the run)."""
    events, tables = [], {}

    def realize(source, cell, role, bases):
        events.append(("DRAW", role))
        return design.realize(source, cell, role, bases)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    patch.setattr(run, "realize", realize)
    return events, tables, lambda: run.run_stress(source, CELLS, save, **SIZES)


@pytest.fixture(scope="module")
def stress(source):
    """(events, tables) of one small complete run."""
    with pytest.MonkeyPatch.context() as patch:
        events, tables, execute = recorded_run(source, patch)
        execute()
    return events, tables


def test_maps_are_fixed_and_do_not_commute_with_scales(frames):
    """The rotation is reproducible and proper, and A D differs from D A unless D is a common scale."""
    (_, S, Q), again = run.transforms(design.K20).values(), run.transforms(design.K20)
    np.testing.assert_array_equal(Q, again[run.ROTATION])
    np.testing.assert_allclose(Q @ Q.T, np.eye(len(Q)), atol=1e-12)
    assert np.linalg.det(Q) == pytest.approx(1.0) and np.diag(S).min() > 0.0 and np.ptp(np.diag(S)) > 1.0
    common = 2.0 * np.eye(len(Q))
    for A in (Q, frames[run.ORIGINAL].operators.fitted["G0"].whitener):
        assert np.abs(A @ S - S @ A).max() > 1e-2
        np.testing.assert_allclose(A @ common, common @ A, rtol=1e-12)


def test_reference_mean_moves_with_the_rows(source, frames):
    """Each frame is T v in its unit about the transported mean, and a mean left behind shifts the rows."""
    observed, _ = design.realize(source, CELLS["NUISANCE"], "ALT", range(2))
    returns, panel = (run.scaled_returns(source.fit, rows) for rows in (observed.rows, source.fit.rows))
    np.testing.assert_allclose(frames[run.ORIGINAL].fit.rows, source.fit.rows, atol=1e-12)
    for name, frame in frames.items():
        np.testing.assert_allclose(frame.fit.center, (panel @ frame.matrix.T).mean(axis=0), atol=1e-12)
        expected = observed.rows @ frame.matrix.T / frame.fit.scale
        np.testing.assert_allclose(frame.observe(observed).rows, expected, atol=1e-10)
        if name != run.ORIGINAL:
            stale = replace(frame.fit, center=frames[run.ORIGINAL].fit.center)
            assert np.abs(stale.canonical(returns @ frame.matrix.T) - expected).max() > 1e-3


def test_exact_identities_hold(gaps):
    """Every declared identity is checked, and its whole path agrees with the original to rounding."""
    exact, _ = gaps
    assert exact.keys() == run.EXACT.keys()
    for key, row in exact.items():
        assert row["holds"] and row["max_abs_gap"] <= run.IDENTITY_TOLERANCE, key


def test_empirical_gaps_are_measured_apart(gaps):
    """Comparisons without an identity are listed apart, carry no verdict and exceed rounding by far."""
    exact, empirical = gaps
    assert not exact.keys() & empirical.keys()
    pipelines = {key[1:] for key in empirical if key[0] == run.PIPELINE}
    assert pipelines == set(run.CHANGED)
    assert {key for key in empirical if key[0] != run.PIPELINE} == {
        (run.ORDER, "NONE", run.DYNAMIC_ARM), (run.HELD_MAP, run.ROTATION, run.DYNAMIC_ARM),
        *((run.MOVED_RMS, change, run.DYNAMIC_ARM) for change in (run.DIAGONAL, run.ROTATION))}
    for key, row in empirical.items():
        assert row["max_abs_gap"] > 1e3 * run.IDENTITY_TOLERANCE and "holds" not in row, key


def test_coordinate_rms_follows_scales_but_not_rotations(source, frames):
    """Divisors scale with positive coordinate units, while normalizing and rotating do not commute."""
    rows = design.realize(source, CELLS["NUISANCE"], "ALT", range(2))[0].rows
    start = frames[run.ORIGINAL].operators.initial[run.DYNAMIC]
    _, S, Q = run.transforms(design.K20).values()
    divisors, unit = run.rms_divisors(rows, start), np.diag(S)
    np.testing.assert_allclose(run.rms_divisors(rows * unit, start * unit ** 2), divisors * unit, rtol=1e-10)
    rotated = run.rms_divisors(rows @ Q.T, np.mean((source.fit.rows @ Q.T) ** 2, axis=0))
    assert np.abs((rows @ Q.T) / rotated - (rows / divisors) @ Q.T).max() > 1e-2


def test_every_frame_keeps_the_exact_j(source, frames):
    """The Gaussian KL under the true D Sigma D is the generator J in every frame and in both strata."""
    for cell in CELLS.values():
        _, truth = design.realize(source, cell, "ALT", range(3))
        for frame in frames.values():
            A = frame.matrix / source.fit.scale / frame.fit.scale[:, None]
            for delta, scale, daily in zip(truth.delta, truth.scale[:, design.ONSET - 1], truth.daily_j):
                covariance = scale[:, None] * source.population.sigma * scale
                kept = retained_kl(A, covariance, delta[:, None])[0]
                assert kept == pytest.approx(daily[design.ONSET - 1], rel=1e-8)


def test_frames_stay_causal(source, frames):
    """Changing rows from one day on leaves every earlier score of every complete pipeline unchanged."""
    observed, _ = design.realize(source, CELLS["NUISANCE"], "ALT", range(2))
    rows, cut = observed.rows.copy(), 150
    rows[:, cut:] = 3.0 - 2.0 * rows[:, cut:]
    before, after = (run.score(frames, item, "ALT", []) for item in (observed, design.Observed(rows, source.fit)))
    assert len(before) == len(run.FRAMES) * len(run.RETAINED)
    for key, path in before.items():
        np.testing.assert_allclose(after[key][:, :cut], path[:, :cut], atol=1e-9)
        assert np.abs(after[key][:, cut:] - path[:, cut:]).max() > 0.0


def test_identities_then_cutoffs_precede_evaluation(stress):
    """DEV_ALT checks come first, CAL alone sets the composite cutoffs, and HOLD and ALT reuse them unchanged."""
    events, tables = stress
    assert [name for kind, name in events if kind == "SAVE"] == TABLES
    checked, frozen = (events.index(("SAVE", name)) for name in ("EXACT_IDENTITIES", "CALIBRATION"))
    for part, roles in ((events[:checked], {"DEV_ALT"}), (events[checked:frozen], {"CAL"}),
                        (events[frozen:], {"HOLD", "ALT"})):
        assert {role for kind, role in part if kind == "DRAW"} == roles
    cal = tables["CALIBRATION"]
    assert (cal["cutoff"] == cal[["cutoff_clean", "cutoff_nuisance"]].max(axis=1)).all()
    expected = cal.set_index(["frame", "arm", "nominal_alpha"])["cutoff"]
    for name in ("HOLD", "OUTCOMES"):
        for key, used in tables[name].groupby(["frame", "arm", "nominal_alpha"])["cutoff"]:
            assert (used == expected[key]).all()


def test_a_broken_identity_stops_the_run_before_cal(source, monkeypatch):
    """A false exact claim is saved as failed and raises before any calibration path is drawn."""
    monkeypatch.setattr(run, "EXACT", MappingProxyType({**run.EXACT, LOST: "FALSE CLAIM"}))
    events, tables, execute = recorded_run(source, monkeypatch)
    with pytest.raises(RuntimeError):
        execute()
    assert {role for kind, role in events if kind == "DRAW"} == {"DEV_ALT"}
    assert tables["EXACT_IDENTITIES"]["holds"].tolist().count(False) == 1


def test_paired_frames_share_bases_and_exact_pairs_agree(stress):
    """Hit classes partition the paths, exact frames change no outcome and pairs are differences of outcomes."""
    tables = stress[1]
    for name, paths in (("HOLD", 4), ("OUTCOMES", 6)):
        counts = tables[name][["count_early", "count_useful", "count_late", "count_absent"]]
        assert len(counts) == 60 and (counts.sum(axis=1) == paths).all()
    paired, key = tables["PAIRED"], ["frame", "arm", "stratum", "nominal_alpha"]
    exact = paired[paired["claim"] == "EXACT"]
    assert len(paired) == 96 and len(exact) == 36 and set(exact["changed"]) == {"NOTHING"}
    assert (exact["estimate"] == 0.0).all()
    assert (exact["frame_hold_risk"] == exact["reference_hold_risk"]).all()
    for outcome, column in (("CAPPED_LOSS", "capped_loss_estimate"), ("USEFUL_RECALL", "useful_recall_estimate")):
        value = tables["OUTCOMES"].set_index(key)[column]
        for row in paired[paired["outcome"] == outcome].to_dict("records"):
            rest = tuple(row[name] for name in key[1:])
            own, original = (value[(frame, *rest)] for frame in (row["frame"], run.ORIGINAL))
            assert row["estimate"] == pytest.approx(own - original, abs=1e-9)


def test_main_writes_the_plan_and_tables_once(tmp_path):
    """A tiny run writes the plan and every table, and refuses to reuse its directory."""
    output = tmp_path / "stress"
    argv = ["--output", str(output), "--n-cal", "2", "--n-hold", "2", "--n-alt", "2"]
    assert run.main(argv) == 0
    assert {path.stem for path in output.glob("*.csv")} == set(TABLES)
    meta = json.loads((output / "DESIGN.json").read_text())
    assert meta["seed"] == run.SEED and len(meta["exact"]) == len(run.EXACT) and len(meta["cells"]) == 2
    with pytest.raises(SystemExit):
        run.main(argv)

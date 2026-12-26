"""I18: pulse and ramp days, shared keyed draws, raw-fixed shifts, R1 parity, reference cutoffs and a smoke run."""
import json
import math
from itertools import combinations, groupby, product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i18 as run
from experiments.dec26_ia_i01 import diagonal_covariance
from experiments.ia_day_design import RAW_FIXED, STREAMS, Cell, realize
from experiments.ia_day_variance_score import ANCHOR, OPERATOR, covariance_path, variance_path
from experiments.pca_scale_invariant_run import KERNELS

SEED, BASES, K, RAMP = 7, range(3), run.K20, "QUARTER_X2_RAMP"
COUNTS = ["count_early", "count_useful", "count_late", "count_absent"]


@pytest.fixture(scope="module")
def source():
    """Population and clean FIT of the test seed."""
    return run.make_source(SEED, K)


@pytest.fixture(scope="module")
def operators(source):
    """Frozen R1 operators of that FIT."""
    return run.fit_operators(source.fit)


def reference_cuts():
    """Frozen cutoffs of artificial CAL maxima in which every off-design stratum is far larger."""
    return run.frozen_cuts({(stratum, arm): np.arange(1.0, 41.0) + shift for arm in run.ARMS for stratum, shift in zip(
        run.STRATA, (0.0, 0.5, 100.0, 100.0, 100.0, 100.0))})


def test_pulses_and_the_ramp_keep_their_declared_days():
    """Pulses last exactly 40 days, the ramp is full on day 189, and off-support coordinates stay at 1."""
    order, early, days = np.tile(np.arange(K), (2, 1)), np.array([70, 85]), np.arange(1, run.LENGTH + 1)
    profiles = {}
    for stratum, size in zip(run.STRATA, (0, 5, 1, 5, 5, 5)):
        scale, support = run.scale_path(stratum, order, early)
        assert (support.sum(axis=1) == size).all() and (scale[:, :, size:] == 1.0).all()
        assert (scale[:, :, :size] == scale[:, :, :1]).all()
        profiles[stratum] = scale[:, :, 0]
    for stratum, starts in ((run.BEFORE, early[:, None]), (run.AFTER, early[:, None] + 40)):
        np.testing.assert_array_equal(profiles[stratum], np.where((days >= starts) & (days < starts + 40), 2.0, 1.0))
    for stratum in (run.STEP, "ONE_X2"):
        np.testing.assert_array_equal(profiles[stratum], np.tile(np.where(days >= 126, 2.0, 1.0), (2, 1)))
    ramp = profiles[RAMP][0]
    assert ramp[[124, 156, 188, 374]].tolist() == [1.0, 1.5, 2.0, 2.0]
    assert (np.diff(ramp[124:189]) > 0.0).all()
    names = [f"{name}_{stat}" for name in ("first_scaled_day", "first_full_scale_day", "first_unscaled_day")
             for stat in ("min", "max")]
    bounds = {row["scenario"]: [row[name] for name in names] for row in run.schedule_rows()}
    step = [126, 126, 126, 126, None, None]
    assert bounds == {
        run.CONTROL: [None] * 6, run.STEP: step, "ONE_X2": step, RAMP: [126, 126, 189, 189, None, None],
        run.BEFORE: [70, 85, 70, 85, 110, 125], run.AFTER: [110, 125, 110, 125, 150, 165]}


def test_strata_share_a_draw_and_roles_and_streams_do_not(source):
    """Every stratum is one noise array times its scale on nested supports; roles and streams have their own roots."""
    draws = {role: run.draw_bases(source, role, BASES) for role in ("CAL", "HOLD", "ALT")}
    assert len({run.root_seed(SEED, K, role, stream) for role, stream in product(draws, STREAMS)}) == 12
    for one, two in combinations(draws.values(), 2):
        assert not np.isclose(one.noise, two.noise).all(axis=-1).any()
    for role, draw in draws.items():
        starts = [run.generator(SEED, K, role, "NUISANCE_DAY", base).integers(70, 86) for base in BASES]
        assert draw.early.tolist() == starts
        supports = {}
        for stratum in run.STRATA:
            scale, supports[stratum] = run.scale_path(stratum, draw.order, draw.early)
            rows = run.raw_rows(draw, stratum)
            null = rows if draw.delta is None else sum(np.split(rows, 2)) / 2.0
            np.testing.assert_allclose(null / scale, draw.noise, atol=1e-12)
        assert (supports["ONE_X2"] <= supports[run.STEP]).all()
        for stratum in (RAMP, run.BEFORE, run.AFTER):
            np.testing.assert_array_equal(supports[stratum], supports[run.STEP])


def test_the_raw_shift_is_fixed_and_information_follows_the_scale(source):
    """Signed paths differ by one unscaled shift from day 126; J is the KL under D Sigma D and need not be equal."""
    draw, sigma = run.draw_bases(source, "ALT", BASES), source.population.sigma
    root, attained = run.root_seed(SEED, K, "ALT", "TARGET"), {}
    shift = math.sqrt(run.STRONG_J) * run.unit_targets(root, source.population, "RESIDUAL", BASES)
    for stratum in run.STRATA:
        plus, minus = np.split(run.raw_rows(draw, stratum), 2)
        mean = (plus - minus) / 2.0
        assert not mean[:, :125].any()
        np.testing.assert_allclose(mean[:, 125:], np.tile(shift[:, None], (1, 250, 1)), atol=1e-12)
        scale = run.scale_path(stratum, draw.order, draw.early)[0][:, 125]
        solved = np.linalg.solve(scale[:, :, None] * sigma * scale[:, None], shift[:, :, None])[:, :, 0]
        attained[stratum] = run.attained_j(source.population, draw, stratum)
        np.testing.assert_allclose(attained[stratum]["onset_day_j"], 0.5 * np.sum(shift * solved, axis=1), rtol=1e-9)
    for stratum in (run.CONTROL, run.BEFORE):
        np.testing.assert_allclose(attained[stratum]["share_of_unscaled"], 1.0, rtol=1e-9)
    last = {stratum: values["last_useful_day_j"] for stratum, values in attained.items()}
    np.testing.assert_allclose(last[RAMP], last[run.STEP], rtol=1e-12)
    np.testing.assert_allclose(last[run.AFTER], run.STRONG_J, rtol=1e-9)
    assert np.abs(attained[run.AFTER]["share_of_unscaled"] - 1.0).max() > 1e-3


def test_rows_and_scores_repeat_the_published_cells(source, operators):
    """Rows equal the P0 design cells and every path the R1 kernel, bit for bit, for every schedule P0 already has."""
    for role, stratum in product(("CAL", "ALT"), (run.CONTROL, run.STEP, "ONE_X2", RAMP)):
        cell = Cell(stratum, K, run.STRONG_J, RAW_FIXED, run.STRATA[stratum])
        rows = realize(source, cell, role, BASES)[0].rows
        raw = run.raw_rows(run.draw_bases(source, role, BASES), stratum)
        np.testing.assert_array_equal(source.fit.canonical(raw), rows)
        Y, _ = operators.transform(OPERATOR, rows)
        expected = {
            ANCHOR: KERNELS["RAW_LR_JS"](Y), run.VARIANCE: variance_path(Y)[0],
            run.DIAGONAL: covariance_path(Y, (diagonal_covariance(item)[0] for item in Y))}
        paths = run.score(operators, raw, role)
        assert tuple(paths) == run.ARMS
        for arm, path in paths.items():
            np.testing.assert_array_equal(path, expected[arm])


def test_a_pulse_path_reads_no_later_row(source, operators):
    """Shifting every raw row after day 200 moves no earlier score in any arm."""
    raw = run.raw_rows(run.draw_bases(source, "HOLD", BASES), run.AFTER)
    changed = raw.copy()
    changed[:, 200:] += 4.0 * source.fit.scale
    moved = run.score(operators, changed, "HOLD")
    for arm, path in run.score(operators, raw, "HOLD").items():
        gap = np.abs(moved[arm] - path)
        assert gap[:, :200].max() <= 1e-10 < gap[:, 200:].max()


def test_cutoffs_are_strict_and_read_only_the_reference_strata():
    """The larger reference cutoff binds, far larger off-design maxima are ignored, and a tie never alarms."""
    path = np.zeros((2, run.LENGTH))
    path[0, 99], path[1, 129] = 39.5, 40.0
    for records in reference_cuts().values():
        assert [(row["cutoff"], row["binding_stratum"], row["attainable"]) for row in records] == [
            (math.inf, run.CONTROL, False), (40.5, run.STEP, True), (39.5, run.STEP, True)]
        np.testing.assert_array_equal(run.first_hits(path, records), [[-1, -1], [-1, -1], [-1, 130]])


def test_prealarms_stay_in_the_counts_and_the_contrasts():
    """An early hit costs the full loss; arm, stratum and pulse differences match a hand count at shared cutoffs."""
    cuts, cells = reference_cuts(), list(product(run.STRATA, run.ARMS))
    hold = {cell: np.tile([-1] * 4 if cell[0] == run.BEFORE else [-1, 100, 130, -1], (3, 1)) for cell in cells}
    days = {(run.AFTER, arm): [[130, 130], [130, 130]] for arm in run.ARMS}
    days[run.STEP, run.VARIANCE] = [[100, 126], [300, -1]]
    hits = {cell: np.tile(days.get(cell, [[-1, -1]] * 2), (3, 1, 1)) for cell in cells}
    risk = run.hold_rows(cuts, hold)
    assert {row["risk"] for row in risk if row["scenario"] == run.BEFORE} == {0.0}
    assert all([row[name] for name in COUNTS] == [1, 1, 0, 2] for row in risk if row["scenario"] != run.BEFORE)
    table = pd.DataFrame(run.outcome_rows(cuts, hits, risk)).set_index(["scenario", "arm"]).sort_index()
    own = table.loc[(run.STEP, run.VARIANCE)]
    assert (own[COUNTS] == 1).to_numpy().all() and (own["capped_loss_estimate"] == 94.0).all()
    paired = pd.DataFrame(run.paired_rows(cuts, hold, hits, risk))
    groups = paired.groupby(["contrast", "scenario", "arm", "outcome"])["estimate"].unique()
    assert len(paired) == 198 and set(paired["comparison"]) == {run.SAME_CUTOFF, run.UNMATCHED}
    for key, value in {
        ("FULL_MINUS_DIAGONAL", run.STEP, run.VARIANCE, "CAPPED_LOSS"): -31.0,
        ("FULL_MINUS_DIAGONAL", run.STEP, run.VARIANCE, "USEFUL_RECALL"): 0.25,
        ("STRATUM_MINUS_QUARTER_X2", run.CONTROL, run.VARIANCE, "CAPPED_LOSS"): 31.0,
        ("STRATUM_MINUS_QUARTER_X2", run.BEFORE, run.VARIANCE, run.CROSSING): -0.5,
        ("END_AFTER_MINUS_END_BEFORE", run.AFTER, run.VARIANCE, run.CROSSING): 0.5,
        ("END_AFTER_MINUS_END_BEFORE", run.AFTER, run.VARIANCE, "CAPPED_LOSS"): -120.0}.items():
        assert groups[key].tolist() == [value]


def test_a_tiny_run_writes_every_table_in_order(tmp_path, monkeypatch):
    """CAL scores only the references, both null tables precede any ALT draw, and a filled directory is refused."""
    events, scored, draw, pool, write = [], [], run.draw_bases, run.cohort, run.save_fair_csv

    def draw_bases(source, role, bases):
        events.append(("DRAW", role))
        return draw(source, role, bases)

    def cohort(source, operators, role, n, strata, reduce):
        scored.append((role, tuple(strata)))
        return pool(source, operators, role, n, strata, reduce)

    def saved(table, path):
        events.append(("SAVE", path.stem))
        write(table, path)

    for name, spy in dict(draw_bases=draw_bases, cohort=cohort, save_fair_csv=saved).items():
        monkeypatch.setattr(run, name, spy)
    output = tmp_path / "run"
    argv = ["--out-root", str(output), "--seed", str(SEED), "--n-cal", "19", "--n-hold", "3", "--n-alt", "2"]
    assert run.main(argv) == 0
    every = tuple(run.STRATA)
    assert scored == [("CAL", run.REFERENCES), ("HOLD", every), ("ALT", every)]
    assert [event for event, _ in groupby(events)] == [
        ("SAVE", "SCHEDULE"), ("DRAW", "CAL"), ("SAVE", "CALIBRATION"), ("DRAW", "HOLD"), ("SAVE", "HOLD"),
        ("DRAW", "ALT"), ("SAVE", "INFORMATION"), ("SAVE", "OUTCOMES"), ("SAVE", "PAIRED")]
    expected = dict(SCHEDULE=6, CALIBRATION=9, HOLD=54, INFORMATION=6, OUTCOMES=54, PAIRED=198)
    assert {path.name for path in output.iterdir()} == {"DESIGN.json", *(f"{name}.csv" for name in expected)}
    tables = {name: pd.read_csv(output / f"{name}.csv", float_precision="round_trip") for name in expected}
    assert {name: len(table) for name, table in tables.items()} == expected
    shared = {"scenario", "background", "scale_units", "source", "calibration_scope", "calibration_reference"}
    assert all(shared <= set(table) for table in tables.values())
    assert (tables["HOLD"][COUNTS].sum(axis=1) == 3).all() and (tables["OUTCOMES"][COUNTS].sum(axis=1) == 4).all()
    paired = tables["PAIRED"]
    changes = paired[paired["arm"] == paired["reference_arm"]]
    assert (changes["cutoff"] == changes["reference_cutoff"]).all()
    crossing = changes[changes["outcome"] == run.CROSSING]
    difference = crossing["arm_hold_risk"] - crossing["reference_hold_risk"]
    np.testing.assert_allclose(crossing["estimate"], difference, atol=1e-12)
    plan = json.loads((output / "DESIGN.json").read_text(encoding="utf-8"))
    assert plan["seed"] == SEED != run.SEED == 2026122618
    assert plan["calibration"]["references"] == list(run.REFERENCES) == ["CLEAN", "QUARTER_X2"]
    with pytest.raises(SystemExit):
        run.main(argv)

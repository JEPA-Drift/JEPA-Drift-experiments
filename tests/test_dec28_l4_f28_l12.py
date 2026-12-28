"""Focused tests of F28-L12-K on toy views; no production role is drawn."""
import argparse
import json
from collections import Counter
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_l4_innov as innov
from experiments import dec26_l4_l12 as l12
from experiments import dec28_l4_f28_l12 as study
from experiments import masked_night_monitor as monitor
from experiments.masked_night_data import ALT, CAL, HOLD, ONSET, TICKS

COMMIT = "0" * 40
CELL = ("regime", "shift", "view", "filter")
ARMS = list(product(study.REGIMES, study.VIEWS, study.FILTERS))
FILES = ("DESIGN.json", "FIT.json", "FIT.csv", "CAL.json", "HOLD.json", "HOLD.csv")
# The arm whose first path of every batch gets a NaN score, by stage of the partial run.
BROKEN = {CAL: (study.AR, "PCA", study.UNFILTERED), HOLD: (study.AR, "JEPA", study.UNFILTERED),
          ALT: (study.AR, "RECONSTRUCTION", study.FILTERED)}


@pytest.fixture(scope="module")
def toy(tmp_path_factory):
    """Options of one complete toy run."""
    return study.run_toy(tmp_path_factory.mktemp("f28-l12"), COMMIT)


def read(args, stage):
    """Published table of one toy stage."""
    return pd.read_csv(args.results / f"{stage}.csv", float_precision="round_trip")


def copy_run(args, root, *names):
    """Options of a new directory with these files of a finished toy run."""
    fresh = argparse.Namespace(**{
        **vars(args), "results": root / "results", "private_root": root / "private"})
    fresh.results.mkdir()
    for name in names:
        (fresh.results / name).write_bytes((args.results / name).read_bytes())
    return fresh


@pytest.fixture(scope="module")
def partial_run(toy, tmp_path_factory):
    """(options, {stage: arms scored}) of CAL, HOLD and ALT run again with the BROKEN paths."""
    args = copy_run(toy, tmp_path_factory.mktemp("f28-l12-partial"), *FILES[:3])
    identity = json.loads((args.results / "FIT.json").read_text())["study"]
    names = {digest: tuple(arm) for *arm, digest in identity["transforms"]}
    score, scored = study.b12.score_codes, {name: set() for name in BROKEN}

    def fail(fit, codes):
        """Scores of the fixed kernel, with the declared failure of the current stage."""
        arm = names[study.b02.transform_sha256(fit, study.b02.DIAGONAL)]
        scored[stage].add(arm)
        scores = score(fit, codes)
        if arm == BROKEN[stage]:
            scores[0, study.kernels.BURN:] = np.nan
        return scores

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(study.b12, "score_codes", fail)
        for stage in BROKEN:
            setattr(args, f"{stage.lower()}_sha256", study.run_stage(args, stage))
    return args, scored


def sealed(args):
    """{(regime, view, filter): CAL row} of one run."""
    rows = json.loads((args.results / "CAL.json").read_text())["cuts"]
    return dict(zip([(row["regime"], row["view"], row["filter"]) for row in rows], rows))


def private(args, name):
    """{(regime, shift, view, filter): one value per base} of one private file."""
    with np.load(args.private_root / f"{name}.npz") as found:
        return {tuple(cell.split("/")): found[cell] for cell in found.files}


def reading(metric, hit):
    """Value of one first hit, None for a path that failed before an alarm."""
    if hit == monitor.INVALID:
        return None
    if metric == "LOSS":
        return hit - ONSET if ONSET < hit <= 250 else monitor.LOSS_CAP
    low, high = {"ALARM": (1, TICKS), "USEFUL": (126, 250), "PREALARM": (1, 125)}[metric]
    return int(low <= hit <= high)


def mean(values):
    """Mean of one value per base, None if one is withheld."""
    return None if None in values else sum(values) / len(values)


def attained(cuts, holds, arm):
    """Calibration and HOLD fields of one arm, counted from its HOLD first hits."""
    status, (regime, view, name) = cuts[arm]["status"], arm
    found = {**dict.fromkeys(study.RISK), "cal_status": status, "hold_status": status,
             "n_cal": 40, "boundary": cuts[arm]["boundary"]}
    if (regime, "NONE", view, name) in holds:
        values = [reading("ALARM", hit) for hit in holds[regime, "NONE", view, name].tolist()]
        lost, size = values.count(None), len(values)
        found.update(hold_status="WITHHELD" if lost else study.COMPLETE, hold_n_base=size,
                     hold_n_alarm=values.count(1), hold_n_invalid=lost, hold_risk=mean(values))
        if not lost:
            found.update(zip(study.RISK[-2:], study.wilson(values.count(1), size)))
    return found


def outcomes(hits):
    """Counts, rates, capped loss and delay of one ALT arm from its first hits."""
    delays, lost = [hit - ONSET for hit in hits if ONSET < hit <= 250], hits.count(0)
    return {
        "n_invalid": lost, "n_alarm": sum(hit > 0 for hit in hits), "n_useful": len(delays),
        "n_prealarm": sum(0 < hit <= ONSET for hit in hits),
        "n_late": sum(hit > 250 for hit in hits), "n_no_alarm": hits.count(-1),
        "mean_delay": mean(delays) if delays and not lost else None,
        "mean_loss": mean([reading("LOSS", hit) for hit in hits]),
        "useful_recall": mean([reading("USEFUL", hit) for hit in hits]),
        "prealarm_rate": mean([reading("PREALARM", hit) for hit in hits])}


def agrees(found, expected):
    """Whether a table value is the expected one, with an empty cell for None."""
    if expected is None or isinstance(expected, str):
        return pd.isna(found) if expected is None else found == expected
    return found == pytest.approx(expected, rel=1e-12, abs=1e-12)


def check_table(args, role):
    """Count the rows by record and status, after every row is derived from the first hits."""
    cuts, table = sealed(args), read(args, role)
    holds, hits = (private(args, f"{name.lower()}_hits") for name in (HOLD, role))
    usable = [arm for arm in ARMS if cuts[arm]["status"] == study.COMPLETE]
    assert set(hits) == {(arm[0], shift, *arm[1:]) for arm in usable
                         for shift in study.SHIFTED[role]}
    assert list(table) == list(study.COLUMNS[role])
    for row in table.to_dict("records"):
        cell = tuple(row[name] for name in CELL)
        expected = attained(cuts, holds, (cell[0], *cell[2:]))
        if row["record"] == "ARM":
            status, measured = expected["cal_status"], dict.fromkeys(study.OUTCOME)
            if cell in hits:
                own = hits[cell].tolist()
                status = "WITHHELD" if 0 in own else study.COMPLETE
                measured = outcomes(own) if role == ALT else {}
        else:
            other = cell[0], row["reference_shift"], cell[2], row["reference_filter"]
            expected.update({f"reference_{name}": value for name, value in attained(
                cuts, holds, (other[0], *other[2:])).items()})
            pair = [[reading(row["metric"], hit) for hit in hits[side].tolist()]
                    for side in (cell, other) if side in hits]
            status, measured = "PAIR_UNUSABLE", dict.fromkeys(("n_pairs", "delta"))
            if len(pair) == 2:
                gaps = [None if None in both else both[0] - both[1] for both in zip(*pair)]
                status = "PAIR_INVALID" if None in gaps else study.COMPLETE
                measured = {"n_pairs": len(gaps) - gaps.count(None), "delta": mean(gaps)}
            if status != study.COMPLETE:
                measured.update(dict.fromkeys(("se", "lo95", "hi95")))
        expected.update(measured, status=status)
        wrong = [name for name, value in expected.items() if not agrees(row.get(name), value)]
        assert not wrong, (cell, wrong)
    return dict(Counter(zip(table["record"], table["status"])))


def test_keys_stay_in_the_band_and_within_the_caps(monkeypatch):
    study.check_keys()
    keys = study.KEYS[study.PRODUCTION]
    assert [keys[role].n_base for role in (CAL, HOLD, ALT)] == [512, 1024, 128]
    clash = {**keys, HOLD: keys[CAL]}
    monkeypatch.setitem(study.KEYS, study.PRODUCTION, clash)
    with pytest.raises(ValueError, match="distinct replicates"):
        study.check_keys()


def test_raw_budget_is_the_path_kl_of_the_generated_shift():
    study.read_b12()
    source, budget = study.make_source(study.TOY), study.accounting()
    moved = study.cohorts(ALT, source, np.zeros((1, TICKS, len(source.shift))))
    column = np.abs(source.shift).argmax()
    for (regime, shift), fields in budget.items():
        gain = moved[regime, shift][0, :, column] / source.shift[column]
        assert not gain[:ONSET].any()
        unit = study.levels(regime, np.eye(TICKS)[None])[0]
        covariance = unit @ unit.T
        for stop, names in ((study.EPISODE.stop, 1), (TICKS, 2)):
            part = gain[:stop]
            found = l12.KL * part @ np.linalg.solve(covariance[:stop, :stop], part)
            expected = [fields["window_raw_kl"], fields["outside_window_raw_kl"]][:names]
            assert found == pytest.approx(sum(expected), rel=1e-9)
    windows = [fields["window_raw_kl"] for fields in budget.values()]
    assert windows == pytest.approx([7.266111889668639] * 4, rel=1e-12)
    residual = {cell for cell, fields in budget.items() if fields["outside_window_raw_kl"] > 1e-9}
    assert residual == {(study.AR, study.OBSERVED)}


@pytest.mark.parametrize("regime", study.REGIMES)
def test_levels_are_causal_sign_symmetric_and_invertible(regime):
    innovations = np.random.default_rng(0).standard_normal((2, TICKS, 3))
    rows, later = study.levels(regime, innovations), innovations.copy()
    later[:, ONSET:] += 1.0
    np.testing.assert_array_equal(study.levels(regime, later)[:, :ONSET], rows[:, :ONSET])
    np.testing.assert_array_equal(study.levels(regime, -innovations), -rows)
    np.testing.assert_allclose(study.whiten(regime, rows), innovations, atol=1e-12)
    assert set(study.variance()) == {0.5, 1.5}


def test_filter_keeps_the_origin_is_causal_and_odd_and_has_a_zero_identity():
    codes = np.random.default_rng(1).standard_normal((2, TICKS, 8))
    operator, zero = (innov.LagFilter(np.zeros(8), *part) for part in ((0.6, 1.25), (0.0, 1.0)))
    found = study.apply(study.FILTERED, operator, codes)
    np.testing.assert_array_equal(found[:, 0], codes[:, 0])
    np.testing.assert_allclose(found[:, 1:], 1.25 * (codes[:, 1:] - 0.6 * codes[:, :-1]))
    np.testing.assert_array_equal(
        study.apply(study.FILTERED, operator, codes[:, :ONSET]), found[:, :ONSET])
    np.testing.assert_array_equal(study.apply(study.FILTERED, operator, -codes), -found)
    np.testing.assert_array_equal(study.apply(study.FILTERED, zero, codes), codes)
    assert study.apply(study.UNFILTERED, operator, codes) is codes


def test_fit_separates_marginal_symmetry_from_the_conditional_law(toy):
    table = read(toy, study.FIT)
    assert list(table) == list(study.COLUMNS[study.FIT]) and len(table) == 12
    assert table[list(study.CHECKS)].all(axis=None)
    assert table["marginal_law"].nunique() == 1 and table["conditional_law"].nunique() == 4
    affine = table[table["view"] == "PCA"].set_index(["regime", "filter"])
    gap = affine["lag_one_slope"] - affine["affine_reference_slope"]
    assert gap.abs().max() < 0.1
    slope = affine["affine_reference_slope"]
    assert slope[study.AR, study.UNFILTERED] == pytest.approx(0.6, abs=0.01)
    assert slope[study.MDS, study.UNFILTERED] == 0.0
    assert slope[study.MDS, study.FILTERED] < -0.4


def test_every_cal_entry_keeps_its_status_counts_and_denominator():
    maxima = {(regime, "NONE", view, name): np.arange(40.0) for regime, view, name in ARMS}
    cells, order = list(maxima), np.arange(40)
    maxima.update({
        cells[1]: np.zeros(40), cells[2]: np.full(40, 2.0),
        cells[3]: np.where(order < 2, np.nan, 0.0), cells[4]: np.full(40, np.nan),
        cells[5]: np.where(order < 1, 3.0, 0.0)})
    rows, scope = study.calibrate(maxima, 40), argparse.Namespace(scope=study.TOY)
    names = "status", "n_nonfinite", "n_zero", "n_positive", "min_finite", "max_finite", "boundary"
    assert [tuple(row[name] for name in names) for row in rows[:6]] == [
        ("COMPLETE", 0, 1, 39, 0.0, 39.0, 38.0),
        ("CAL_DEGENERATE", 0, 40, 0, 0.0, 0.0, None),
        ("CAL_DEGENERATE", 0, 0, 40, 2.0, 2.0, None),
        ("CAL_INVALID", 2, 38, 0, 0.0, 0.0, None),
        ("CAL_INVALID", 40, 0, 0, None, None, None),
        ("COMPLETE", 0, 39, 1, 0.0, 3.0, 0.0)]
    assert len(rows) == 12 and {row["n_cal"] for row in rows} == {40}
    cuts, states = study.read_cuts(scope, {"cuts": rows})
    assert list(states) == ARMS and set(ARMS) - set(cuts) == set(ARMS[1:5])
    for place, field, value in ((1, "status", "COMPLETE"), (1, "boundary", 0.0), (0, "n_cal", 39),
                                (0, "n_zero", 2), (0, "boundary", 40.0)):
        edited = [dict(row) for row in rows]
        edited[place][field] = value
        with pytest.raises(ValueError, match="sealed"):
            study.read_cuts(scope, {"cuts": edited})
    with pytest.raises(ValueError, match="CAL denominator"):
        study.calibrate({**maxima, cells[0]: np.arange(39.0)}, 40)


def test_the_all_zero_toy_arms_stay_degenerate(toy):
    maxima, rows = private(toy, "cal_maxima"), sealed(toy)
    assert list(rows) == ARMS and len(maxima) == 12
    for (regime, view, name), row in rows.items():
        values = maxima[regime, "NONE", view, name]
        silent = (regime, name) == (study.MDS, study.FILTERED)
        counts = [len(values), 0, int((values == 0.0).sum()), int((values > 0.0).sum())]
        assert [row[field] for field in ("n_cal", "n_nonfinite", "n_zero", "n_positive")] == counts
        assert len(values) == 40 and row["null_law"] == study.DATA_LAW[regime]
        assert row["status"] == ("CAL_DEGENERATE" if silent else "COMPLETE")
        assert row["boundary"] == (None if silent else np.sort(values)[-2])
        assert (row["max_finite"] == 0.0) == silent


def test_tables_follow_from_the_private_first_hits(toy):
    assert check_table(toy, HOLD) == {
        ("ARM", "COMPLETE"): 9, ("ARM", "CAL_DEGENERATE"): 3,
        ("CONTRAST", "COMPLETE"): 3, ("CONTRAST", "PAIR_UNUSABLE"): 3}
    assert check_table(toy, ALT) == {
        ("ARM", "COMPLETE"): 18, ("ARM", "CAL_DEGENERATE"): 6,
        ("CONTRAST", "COMPLETE"): 45, ("CONTRAST", "PAIR_UNUSABLE"): 27}


def test_a_failed_arm_leaves_the_unaffected_readings_alone(toy, partial_run):
    args, scored = partial_run
    rows, before = sealed(args), sealed(toy)
    row = rows[BROKEN[CAL]]
    assert (row["status"], row["n_nonfinite"], row["boundary"]) == ("CAL_INVALID", 2, None)
    assert all(rows[arm] == before[arm] for arm in ARMS if arm != BROKEN[CAL])
    usable = {arm for arm in ARMS if rows[arm]["status"] == study.COMPLETE}
    assert len(usable) == 8 and scored == {CAL: set(ARMS), HOLD: usable, ALT: usable}
    for role in (HOLD, ALT):
        found, whole = (private(run, f"{role.lower()}_hits") for run in (args, toy))
        for (regime, shift, view, name), hits in found.items():
            lost = (regime, view, name) == BROKEN[role]
            assert (hits[0] == monitor.INVALID) == lost
            expected = whole[regime, shift, view, name]
            np.testing.assert_array_equal(hits[int(lost):], expected[int(lost):])
    assert check_table(args, HOLD) == {
        ("ARM", "COMPLETE"): 7, ("ARM", "WITHHELD"): 1, ("ARM", "CAL_INVALID"): 1,
        ("ARM", "CAL_DEGENERATE"): 3, ("CONTRAST", "COMPLETE"): 1,
        ("CONTRAST", "PAIR_INVALID"): 1, ("CONTRAST", "PAIR_UNUSABLE"): 4}
    assert check_table(args, ALT) == {
        ("ARM", "COMPLETE"): 14, ("ARM", "WITHHELD"): 2, ("ARM", "CAL_INVALID"): 2,
        ("ARM", "CAL_DEGENERATE"): 6, ("CONTRAST", "COMPLETE"): 27,
        ("CONTRAST", "PAIR_INVALID"): 9, ("CONTRAST", "PAIR_UNUSABLE"): 36}


def test_every_gate_is_closed_without_its_approved_predecessors(toy, tmp_path):
    with pytest.raises(ValueError, match="must still be closed"):
        study.run_stage(toy, HOLD)
    fresh = argparse.Namespace(**{
        **vars(toy), "results": tmp_path / "results", "private_root": tmp_path / "private"})
    fresh.results.mkdir()
    for name in ("DESIGN.json", "FIT.json", "FIT.csv"):
        (fresh.results / name).write_bytes((toy.results / name).read_bytes())
    with pytest.raises(FileNotFoundError):
        study.run_stage(fresh, HOLD)
    (fresh.results / "CAL.json").write_bytes((toy.results / "CAL.json").read_bytes())
    fresh.cal_sha256 = "0" * 64
    with pytest.raises(ValueError, match="CAL.json"):
        study.run_stage(fresh, HOLD)
    assert not (fresh.results / "HOLD.csv").exists()
    assert not fresh.private_root.exists()


@pytest.fixture
def no_draw(monkeypatch):
    """Make any draw of any role raise."""
    def refuse(*_, **__):
        raise AssertionError("a role was drawn")

    for name in ("sample_rows", "sample_pair"):
        monkeypatch.setattr(study.d0, name, refuse)


@pytest.mark.parametrize("stage, name", [
    (HOLD, "CAL.json"), (ALT, "CAL.json"), (ALT, "HOLD.json"), (ALT, "HOLD.csv")])
def test_a_missing_or_edited_seal_stops_a_role_before_any_draw(
        toy, tmp_path, no_draw, stage, name):
    fresh = copy_run(toy, tmp_path, *FILES[:4 if stage == HOLD else 6])
    with pytest.raises(AssertionError, match="was drawn"):
        study.run_stage(fresh, stage)
    path = fresh.results / name
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match=f"{name} file sha256"):
        study.run_stage(fresh, stage)
    path.unlink()
    with pytest.raises(FileNotFoundError):
        study.run_stage(fresh, stage)
    assert not fresh.private_root.exists() and not list(fresh.results.glob(f"{stage}.*"))


def test_a_resealed_row_cannot_open_an_unusable_arm(toy, tmp_path, no_draw):
    fresh = copy_run(toy, tmp_path, *FILES[:4])
    path = fresh.results / "CAL.json"
    record = json.loads(path.read_text())
    good, bad = (next(row for row in record["cuts"] if row["status"] == status)
                 for status in (study.COMPLETE, study.r0.CAL_DEGENERATE))
    bad.update({name: good[name] for name in (
        "status", "boundary", "rank_level", "n_above", "n_at")})
    path.write_text(json.dumps(record))
    fresh.cal_sha256 = study.e0._sha256(path.read_bytes())
    with pytest.raises(ValueError, match="sealed"):
        study.run_stage(fresh, HOLD)


def test_alt_needs_every_digest(tmp_path):
    with pytest.raises(SystemExit):
        study.main(["alt", "--results", str(tmp_path)])

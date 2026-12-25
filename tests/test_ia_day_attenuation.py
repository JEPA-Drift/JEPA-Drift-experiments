"""P6 attenuation: kept means, a privileged oracle, causal states, carried transients and ordered cohorts."""
import json

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_attenuation as run
from experiments.ia_day_design import K20, make_source, realize
from experiments.ia_day_precondition import fit_operators

SEED, BASES, SIZES = 7, 2, dict(n_cal=39, n_hold=4, n_alt=3)
RMS_ARMS = (run.OBSERVED_ARM, run.ORACLE_ARM)


@pytest.fixture(scope="module")
def source():
    """K20 source with one clean FIT."""
    return make_source(SEED, K20)


@pytest.fixture(scope="module")
def operators(source):
    """Frozen operators of that FIT."""
    return fit_operators(source.fit)


@pytest.fixture(scope="module", params=tuple(run.NULL_CELLS))
def items(request, source):
    """{episode: Injected} on the same ALT bases of one stratum, with a NONE episode of zero duration."""
    observed, truth = realize(source, run.declared_strata()[request.param], "ALT", range(BASES))
    return {name: run.inject(observed, truth.delta, days) for name, days in {"NONE": 0, **run.EPISODES}.items()}


def transform(operators, arm, item):
    """(transformed rows, divisors) of one RMS arm."""
    return (run.oracle_transform(operators, item) if arm == run.ORACLE_ARM
            else operators.transform(arm, item.observed.rows))


@pytest.fixture(scope="module")
def study(source):
    """(ordered draw and save events, {table: frame}) of one small complete run."""
    events, tables = [], {}

    def draw(owner, cell, role, bases):
        events.append(("DRAW", role))
        return realize(owner, cell, role, bases)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "realize", draw)
        run.run_study(source, run.declared_strata(), save, **SIZES)
    return events, tables


def test_the_mean_is_never_removed_from_the_rows(operators, items):
    """Both RMS arms divide the same observed rows, so undoing map and divisors returns them with the shift."""
    whitener = operators.fitted["G0"].whitener
    for item, arm in ((item, arm) for item in items.values() for arm in RMS_ARMS):
        values, divisors = transform(operators, arm, item)
        restored = np.linalg.solve(whitener, values.reshape(-1, K20).T).T.reshape(values.shape) * divisors
        np.testing.assert_allclose(restored, item.observed.rows, atol=1e-9)
    persistent, none = items[run.PERSISTENT], items["NONE"]
    np.testing.assert_allclose(persistent.observed.rows - none.observed.rows, persistent.shift, atol=1e-10)
    assert (np.abs(persistent.shift[:, run.ONSET - 1:]).max(axis=2) > 1e-3).all()


def test_the_oracle_alone_reads_the_shift(operators, items):
    """A corrupted shift moves only the oracle, and a zero shift makes both RMS arms coincide."""
    item = items[run.PERSISTENT]
    before = run.score(operators, item, "ALT", [])
    after = run.score(operators, run.Injected(item.observed, 3.0 * item.shift), "ALT", [])
    assert [arm for arm in run.ARMS if np.abs(after[arm] - before[arm]).max() > 1e-6] == [run.ORACLE_ARM]
    assert [arm for arm in run.ARMS if not run.labels(arm)["deployable"]] == [run.ORACLE_ARM]
    (_, observed), (_, oracle) = (transform(operators, arm, items["NONE"]) for arm in RMS_ARMS)
    np.testing.assert_array_equal(observed, oracle)
    paths = run.score(operators, items["NONE"], "ALT", [])
    np.testing.assert_allclose(paths[run.OBSERVED_ARM], paths[run.ORACLE_ARM], atol=1e-10)


def test_both_states_are_strictly_causal(operators, items):
    """Changing rows and shift from one day on keeps every divisor through that day and moves the next one."""
    item, cut = items[run.PERSISTENT], 150
    rows, shift = item.observed.rows.copy(), item.shift.copy()
    rows[:, cut:], shift[:, cut:] = 3.0 - 2.0 * rows[:, cut:], 0.5 * shift[:, cut:]
    changed = run.Injected(run.Observed(rows, item.observed.fit), shift)
    for arm in RMS_ARMS:
        own, moved = (transform(operators, arm, values)[1] for values in (item, changed))
        np.testing.assert_allclose(moved[:, :cut + 1], own[:, :cut + 1], rtol=1e-12)
        assert (moved[:, cut + 1] != own[:, cut + 1]).any()
    (_, observed), (_, oracle) = (transform(operators, arm, item) for arm in RMS_ARMS)
    np.testing.assert_allclose(observed[:, :run.ONSET], oracle[:, :run.ONSET], rtol=1e-12)
    assert (observed[:, run.ONSET] != oracle[:, run.ONSET]).any()


def test_excess_splits_into_shift_squared_and_an_odd_cross_term(operators, items):
    """The even part of the excess over both signs is the past mean of shift^2 and the odd part is the cross term."""
    for item in items.values():
        terms = run.state_terms(operators, item)
        plus, minus = terms["excess"].reshape(2, BASES, run.LENGTH, K20)
        even, odd = (terms[name][:BASES] for name in ("shift_squared", "noise_shift_cross"))
        np.testing.assert_allclose((plus + minus) / 2.0, even, atol=1e-9)
        np.testing.assert_allclose((plus - minus) / 2.0, odd, atol=1e-9)
        assert np.abs(terms["floor_gap"]).max() < 1e-9
    assert np.abs(odd).max() > 1e-3


def test_the_transient_end_is_not_a_reset(operators, items):
    """States keep the ended shift until it leaves the window, and every score still depends on it at the offset."""
    item, end = items["EPISODE_32"], run.ONSET - 1 + 32
    squared, energy = run.state_terms(operators, item)["shift_squared"], item.shift[:, run.ONSET - 1] ** 2
    for index, share in ((end, 1.0), (end + 16, 0.5), (end + 32, 0.0)):
        np.testing.assert_allclose(squared[:, index], share * energy, atol=1e-12)
    assert not item.shift[:, end:].any()
    np.testing.assert_array_equal(item.observed.rows[:, end:], items["NONE"].observed.rows[:, end:])
    none, short, full = (run.score(operators, items[name], "ALT", [])
                         for name in ("NONE", "EPISODE_32", run.PERSISTENT))
    for arm in run.ARMS:
        np.testing.assert_allclose(short[arm][:, :end], full[arm][:, :end], atol=1e-10)
        assert np.abs(short[arm][:, end] - none[arm][:, end]).max() > 1e-6


def test_detection_by_offset_excludes_early_and_later_hits():
    """Only first hits on days 126..125 + duration count, and a persistent shift has no such outcome."""
    days = np.array([[70, 126, 157, 158, -1]] * 2)
    np.testing.assert_array_equal(run.outcomes(days, 32)[run.BY_OFFSET], [0.0, 1.0, 1.0, 0.0, 0.0])
    assert run.outcomes(days, 32)["CAPPED_LOSS"].tolist() == [125.0, 1.0, 32.0, 33.0, 125.0]
    assert run.BY_OFFSET not in run.outcomes(days, run.EPISODES[run.PERSISTENT])


def test_cutoffs_and_risk_are_frozen_before_alt_and_shared_by_every_episode(study):
    """Cohorts follow the tables they must not change, and both RMS arms keep one null calibration and risk."""
    events, tables = study
    for table, role in (("CALIBRATION", "HOLD"), ("HOLD", "ALT")):
        assert events.index(("SAVE", table)) < events.index(("DRAW", role))
    expected = dict(CALIBRATION=9, HOLD=18, OUTCOMES=54, PAIRED=144, EPISODE_CONTRASTS=144, NORMALIZER=336,
                    ATTENUATION=26)
    assert {name: len(tables[name]) for name in expected} == expected
    cal, hold = (tables[name].set_index("arm") for name in ("CALIBRATION", "HOLD"))
    own, oracle = (cal.loc[arm, "cutoff"].to_numpy() for arm in RMS_ARMS)
    np.testing.assert_allclose(own, oracle, rtol=1e-9)
    assert hold.loc[run.OBSERVED_ARM, "risk"].tolist() == hold.loc[run.ORACLE_ARM, "risk"].tolist()
    assert (tables["OUTCOMES"].groupby(["arm", "nominal_alpha"])["cutoff"].nunique() == 1).all()
    assert tables["PAIRED"].loc[tables["PAIRED"]["edge"] == "SELF_ATTENUATION", "privileged"].all()


def test_main_writes_the_plan_and_refuses_an_old_output(tmp_path):
    """One small run writes every aggregate table beside its design record, and never reuses a directory."""
    argv = ["--output", str(tmp_path / "run"), "--seed", str(SEED), "--n-cal", "3", "--n-hold", "2", "--n-alt", "2"]
    assert run.main(argv) == 0
    names = {path.stem for path in (tmp_path / "run").glob("*.csv")}
    assert names == {"CALIBRATION", "HOLD", "OUTCOMES", "PAIRED", "EPISODE_CONTRASTS", "NORMALIZER", "ATTENUATION",
                     "COST"}
    record = json.loads((tmp_path / "run" / "DESIGN.json").read_text())
    assert record["clock"]["offset_reset"] is False and record["data"]["source"] == "SYNTHETIC_ONLY"
    with pytest.raises(SystemExit):
        run.main(argv)

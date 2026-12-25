"""P7 centring: FIT-only references, separate raw and normalized centres, a privileged mean and ordered cohorts."""
import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_center_effect as run
from experiments.ia_day_design import K20, make_source, realize
from experiments.ia_day_precondition import rms_divisors
from experiments.pca_info_direction_transfer import fit_map

SEED, BASES, SIZES = 7, 2, dict(n_cal=39, n_hold=4, n_alt=3)
SHORT, LONG = run.FIT_LENGTHS


@pytest.fixture(scope="module")
def sources():
    """Both nested FIT sources of one population."""
    return run.make_sources(SEED)


@pytest.fixture(scope="module")
def pipelines(sources):
    """Frozen pipeline of each FIT length."""
    return {days: run.make_pipeline(source) for days, source in sources.items()}


@pytest.fixture(scope="module", params=tuple(run.NULL_CELLS))
def paths(request, sources):
    """{FIT days: (Observed, Truth)} of the same ALT bases in one stratum."""
    cell = run.declared_strata()[request.param]
    return {days: realize(source, cell, "ALT", range(BASES)) for days, source in sources.items()}


def raw(fit, rows):
    """Raw rows of canonical ones."""
    return rows * fit.scale + fit.center


@pytest.fixture(scope="module")
def study(sources):
    """(ordered draw and save events, {table: frame}) of one small complete run."""
    events, tables, batches = [], {}, run.batches

    def draw(source, cells, role, n):
        events.append(("DRAW", role))
        return batches(source, cells, role, n)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "batches", draw)
        run.run_study(sources, run.declared_strata(), save, **SIZES)
    return events, tables


def test_fit_lengths_are_nested_and_share_every_monitored_path(sources, paths):
    """The short FIT is the raw prefix of the standard long one, and both lengths see the same raw ALT paths."""
    short, long, standard = sources[SHORT].fit, sources[LONG].fit, make_source(SEED, K20).fit
    assert (len(short.rows), len(long.rows)) == (SHORT, LONG) == (512, 4096)
    np.testing.assert_allclose(raw(short, short.rows), raw(long, long.rows)[:SHORT], atol=1e-10)
    for name in ("rows", "center", "scale"):
        np.testing.assert_allclose(getattr(long, name), getattr(standard, name), atol=1e-12)
    (own, truth), (other, reference) = paths[SHORT], paths[LONG]
    np.testing.assert_allclose(raw(short, own.rows), raw(long, other.rows), atol=1e-10)
    np.testing.assert_array_equal(truth.delta, reference.delta)
    np.testing.assert_array_equal(truth.nuisance_support, reference.nuisance_support)


def test_each_reference_is_fitted_on_its_own_fit_only(sources, pipelines):
    """M0 is the mean of raw FIT rows and c1 that of the rows after their causal RMS; only c1 clears the replay."""
    panel = raw(sources[LONG].fit, sources[LONG].fit.rows)
    for days, pipeline in pipelines.items():
        fit = pipeline.operators.fit
        np.testing.assert_allclose(fit.center, panel[:days].mean(axis=0), atol=1e-10)
        replay = fit.rows / rms_divisors(fit.rows[None], np.mean(fit.rows ** 2, axis=0))[0]
        np.testing.assert_allclose(pipeline.post_center, replay.mean(axis=0), atol=1e-12)
        left = {arm: np.abs(pipeline.transform(arm, fit.rows[None])[0][0].mean(axis=0)).max() for arm in run.ARMS}
        assert left[run.POST_ARM] < 1e-9 < 1e-6 < left[run.RAW_ARM]
        frozen = (fit.center, fit.scale, pipeline.post_center, pipeline.population_center)
        assert not any(array.flags.writeable for array in frozen)


def test_the_shared_operator_is_dynamic_g0(pipelines, paths):
    """The map whitens the static FIT rows, not their replay, and its own fitted mean is zero, so it is not c1."""
    assert (run.OPERATOR, run.GEOMETRY) == ("DYNAMIC_G0", "G0")
    for days, pipeline in pipelines.items():
        operators, rows = pipeline.operators, paths[days][0].rows
        static, replayed = fit_map(operators.fit.rows), operators.fitted["G1"].whitener
        assert np.abs(static.center).max() < 1e-9 < 1e-6 < np.abs(pipeline.post_center).max()
        values, divisors = pipeline.transform(run.RAW_ARM, rows)
        np.testing.assert_allclose(values, (rows / divisors) @ static.whitener.T, atol=1e-10)
        assert np.abs(values - (rows / divisors) @ replayed.T).max() > 1e-3


def test_the_normalized_reference_is_not_the_raw_centre(pipelines, paths):
    """On ALT rows the arms differ by a constant G0 c1, and from the true mean by m0 over the day's divisors."""
    for days, pipeline in pipelines.items():
        observed, fit = paths[days][0], pipeline.operators.fit
        whitener = pipeline.operators.fitted["G0"].whitener
        (pre, state), (post, same), (oracle, shared) = (pipeline.transform(arm, observed.rows) for arm in run.ARMS)
        np.testing.assert_array_equal(state, same)
        np.testing.assert_array_equal(state, shared)
        np.testing.assert_allclose(pre, (observed.rows / state) @ whitener.T, atol=1e-10)
        constant = np.broadcast_to(whitener @ pipeline.post_center, pre.shape)
        np.testing.assert_allclose(pre - post, constant, atol=1e-10)
        np.testing.assert_allclose(oracle, (raw(fit, observed.rows) / fit.scale / state) @ whitener.T, atol=1e-9)
        for other in (fit.center, fit.center / fit.scale):
            assert np.abs(pipeline.post_center - other).max() > 1e-3


def test_no_reference_is_adjusted_on_monitored_rows(pipelines, paths):
    """Later rows move no earlier output, a constant offset is not learned away and only the oracle reads the mean."""
    for days, pipeline in pipelines.items():
        (observed, _), cut = paths[days], run.ONSET - 1
        moved = observed.rows.copy()
        moved[:, cut:] += 2.0
        other = replace(pipeline, population_center=pipeline.population_center + 1.0)
        for arm in run.ARMS:
            (own, _), (after, _) = (pipeline.transform(arm, rows) for rows in (observed.rows, moved))
            np.testing.assert_allclose(after[:, :cut], own[:, :cut], atol=1e-10)
            constant = pipeline.transform(arm, np.ones_like(observed.rows))[0]
            assert (np.linalg.norm(constant[:, -1], axis=1) > 0.5).all()
            same = np.allclose(other.transform(arm, observed.rows)[0], own, rtol=0.0, atol=1e-10)
            assert same == (arm != run.ORACLE_ARM) == run.labels(days, arm)["deployable"]
    with pytest.raises(ValueError):
        pipelines[SHORT].path(run.RAW_ARM, paths[LONG][0].rows, paths[LONG][0].fit)


def test_cutoffs_and_risk_are_frozen_in_order_and_per_pipeline(study):
    """Each table precedes the role it must not see, and HOLD and ALT read the CAL cutoff of their own pipeline."""
    events, tables = study
    for table, role in (("CENTERS", "CAL"), ("FIT", "CAL"), ("CALIBRATION", "HOLD"), ("HOLD", "ALT")):
        assert events.index(("SAVE", table)) < events.index(("DRAW", role))
    expected = dict(CENTERS=120, FIT=6, CALIBRATION=18, HOLD=36, OUTCOMES=36, PAIRED=72, LENGTH_CONTRASTS=72)
    assert {name: len(tables[name]) for name in expected} == expected
    key = ["fit_days", "arm", "nominal_alpha"]
    frozen = tables["CALIBRATION"].set_index(key)["cutoff"].to_dict()
    for name in ("HOLD", "OUTCOMES"):
        used = tables[name].set_index(key)["cutoff"]
        assert all(frozen[index] == cutoff for index, cutoff in used.items())
    energy = tables["OUTCOMES"].groupby("stratum")["generator_j_mean"]
    assert (energy.max() - energy.min() < 1e-12).all()
    error = tables["FIT"].set_index("arm")["unit_rms_center_error_j"]
    assert (error.loc[run.ORACLE_ARM] == 0.0).all() and (error.loc[run.RAW_ARM] > 0.0).all()
    assert set(tables["FIT"]["operator"]) == set(tables["CENTERS"]["operator"]) == {"DYNAMIC_G0"}
    assert set(tables["FIT"]["geometry"]) == {"G0"}
    assert "G0_WHITENED" in set(tables["CENTERS"]["unit"])
    paired = tables["PAIRED"]
    assert set(paired.loc[~paired["privileged"], "edge"]) == {"POST_MINUS_PRE"}


def test_main_writes_the_plan_and_refuses_an_old_output(tmp_path):
    """One small run writes every aggregate table beside its design record, and never reuses a directory."""
    argv = ["--output", str(tmp_path / "run"), "--seed", str(SEED), "--n-cal", "3", "--n-hold", "2", "--n-alt", "2"]
    assert run.main(argv) == 0
    names = {path.stem for path in (tmp_path / "run").glob("*.csv")}
    assert names == {"CENTERS", "FIT", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED", "LENGTH_CONTRASTS",
                     "COST"}
    record = json.loads((tmp_path / "run" / "DESIGN.json").read_text())
    assert record["fit"]["days"] == [512, 4096] and record["clock"]["onset_reset"] is False
    assert record["operator"]["arm"] == "DYNAMIC_G0" and "G1_MAP" in record["not_run"]
    with pytest.raises(SystemExit):
        run.main(argv)

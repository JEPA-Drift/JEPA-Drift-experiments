"""C2 factor rank: SPD designs on one frame, equal J, FIT-only rank, marginal shares, isolated roles, own cutoffs."""
import json
from dataclasses import replace
from functools import partial
from itertools import groupby

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_factor_rank as run
from experiments import ia_day_joint as joint
from experiments.ia_day_design import STREAMS

SEED, SIZES, ROLES = 7, dict(n_norm=19, n_cal=39, n_hold=3, n_alt=2), ("NORM", "CAL", "HOLD", "ALT")


@pytest.fixture(scope="module")
def sources():
    """Sources of the four designs."""
    return run.make_sources(SEED)


@pytest.fixture(scope="module")
def methods(sources):
    """Frozen FIT methods of the four designs with unit scales."""
    return {name: run.make_method(source.fit) for name, source in sources.items()}


@pytest.fixture(scope="module")
def pilot(sources):
    """(ordered draw and save events, {table: frame}) of one complete small run."""
    events, tables, realize, alternative = [], {}, joint.realize, run.alternative

    def null(source, cell, role, bases):
        events.append(("DRAW", role))
        return realize(source, cell, role, bases)

    def shifted(*args):
        events.append(("DRAW", "ALT"))
        return alternative(*args)

    def save(name, rows):
        events.append(("SAVE", name))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(joint, "realize", null)
        patch.setattr(run, "alternative", shifted)
        run.run(sources, save, **SIZES)
    return events, tables


def test_designs_are_orthogonal_and_positive_definite(sources):
    """Every covariance is SPD on the same orthonormal frame, and only WEAK designs have a 5% factor gap."""
    V = sources["RANK1_SEPARATED"].population.vectors
    np.testing.assert_allclose(V.T @ V, np.eye(run.K20), atol=1e-12)
    for name, (rank, gap) in run.DESIGNS.items():
        population = sources[name].population
        np.testing.assert_array_equal(population.vectors, V)
        np.testing.assert_allclose(population.sigma, population.sigma.T, atol=1e-12)
        np.testing.assert_allclose(np.linalg.eigvalsh(population.sigma)[::-1], population.values, rtol=1e-9)
        assert population.values.min() > 0.0 and (np.diff(population.values) < 0.0).all()
        ratio = population.values[rank - 1] / population.values[rank]
        assert ratio > 5.0 if gap == "SEPARATED" else ratio == pytest.approx(run.WEAK_RATIO)


def test_targets_share_full_j_and_noise(sources):
    """Every target has the same full J and noise, and splits its energy over the generated axes as declared."""
    bases, onset = range(3), run.ONSET - 1
    for name, (rank, _) in run.DESIGNS.items():
        source, population = sources[name], sources[name].population
        shifts, noise = run.shifts(source, rank, bases), []
        for target, shift in shifts.items():
            np.testing.assert_allclose(run.retained_kl(np.eye(run.K20), population.sigma, shift.T), run.J, rtol=1e-9)
            raw = run.alternative(source, shift, bases).rows * source.fit.scale + source.fit.center
            raw[:, onset:] -= np.concatenate([shift, -shift])[:, None]
            noise.append(raw)
            energy = (shift @ population.vectors) ** 2 / population.values / (2.0 * run.J)
            share = dict(MARKET=1.0, RESIDUAL=0.0, MIXED=0.5)[target]
            np.testing.assert_allclose(energy[:, :rank].sum(axis=1), share, atol=1e-9)
        for other in noise[1:]:
            np.testing.assert_allclose(other, noise[0], atol=1e-9)
        np.testing.assert_allclose(noise[0][:3], noise[0][3:], atol=1e-9)


def test_rank_rule_reads_the_fit_spectrum(methods):
    """The larger eigenvalue ratio wins, and separated designs recover their generated rank."""
    for rank, values in ((1, [9.0, 3.0, 2.5, 2.0]), (3, [9.0, 8.0, 7.0, 2.0])):
        assert run.select_rank(np.array(values))[0] == rank
    assert [methods[f"RANK{rank}_SEPARATED"].rank for rank in run.RANKS] == list(run.RANKS)
    assert {method.rank for method in methods.values()} <= set(run.RANKS)
    spectrum = run.fitted_spectrum(methods["RANK1_WEAK"].operators)
    assert (np.diff(spectrum) <= 0.0).all() and spectrum.sum() == pytest.approx(run.K20, rel=1e-2)


def test_fitted_axes_are_not_population_axes(sources, methods):
    """The first fitted axis misses part of the population factor, and misses more of it under a weak eigengap."""
    capture, names = {}, ("RANK1_SEPARATED", "RANK1_WEAK")
    for name in names:
        population = sources[name].population
        axis = population.returns(np.eye(run.K20)[:1])
        for frame, A in run.frames(sources[name], methods[name].operators).items():
            capture[name, frame] = run.block_shares(A, 1, population.sigma, axis)["LEADING_RAW"][0]
    assert all(capture[name, "POPULATION_SIGMA"] == pytest.approx(1.0) for name in names)
    assert capture["RANK1_WEAK", "FITTED"] < capture["RANK1_SEPARATED", "FITTED"] < 1.0 - 1e-6


def test_marginal_shares_may_overlap(pilot):
    """Shares of correlated raw blocks sum above or below one; they add up only under exact whitening."""
    sigma, delta = np.array([[1.0, 0.5], [0.5, 1.0]]), np.array([[1.0, 1.0], [1.0, -1.0]])
    shares = run.block_shares(np.eye(2), 1, sigma, delta)
    np.testing.assert_allclose(shares["LEADING_RAW"] + shares["TRAILING_RAW"], [1.5, 0.5])
    np.testing.assert_allclose(shares["FULL_RAW"], 1.0)
    table = pilot[1]["GEOMETRY"]
    excess = table[["split_share_excess_min", "split_share_excess_max"]].abs().max(axis=1)
    fitted = table["frame"] == "FITTED"
    assert (excess[~fitted] < 1e-9).all() and (excess[fitted] > 1e-9).all()
    assert set(table["reading"]) == {"MARGINAL_SHARES_NOT_ADDITIVE"}


def test_rank_one_split_is_the_c1_split(sources, methods):
    """At rank 1 the three members are exactly the C1 raw members."""
    source, method = sources["RANK1_SEPARATED"], replace(methods["RANK1_SEPARATED"], rank=1)
    observed, _ = joint.realize(source, run.NULLS[run.STRATUM], "HOLD", range(2))
    own = run.member_paths(method, observed, "HOLD", [])
    names = dict(zip(run.MEMBERS, ("FULL_RAW", "MARKET_RAW", "RESIDUAL_RAW")))
    reference = joint.member_paths(method.operators, observed, "HOLD", [], tuple(names.values()))
    for member, name in names.items():
        np.testing.assert_array_equal(own[member], reference[name])


def test_every_arm_is_causal(sources, methods):
    """Later rows never change earlier scores, and no arm scores before day 65."""
    source, method, cut = sources["RANK3_SEPARATED"], replace(methods["RANK3_SEPARATED"], rank=3), 200
    observed, _ = joint.realize(source, run.NULLS[run.STRATUM], "HOLD", range(2))
    rows = observed.rows.copy()
    rows[:, cut:] = 3.0 - 2.0 * rows[:, cut:]
    before, after = (run.score(method, "HOLD", [], item)[0] for item in (observed, run.Observed(rows, source.fit)))
    assert tuple(before) == tuple(run.ARMS)
    for arm, path in before.items():
        assert not path[:, :run.SCORE_START - 1].any()
        np.testing.assert_allclose(after[arm][:, :cut], path[:, :cut], atol=1e-10)


def test_rank_and_cutoffs_precede_alt(pilot):
    """The rank is saved before any draw, ALT is drawn last, and no later table changes the selected rank."""
    events, tables = pilot
    assert [event for event, _ in groupby(events)] == [
        ("SAVE", "SELECTION"), ("DRAW", "NORM"), ("SAVE", "NORM"), ("DRAW", "CAL"), ("SAVE", "CALIBRATION"),
        ("DRAW", "HOLD"), ("SAVE", "HOLD"), ("DRAW", "ALT"), ("SAVE", "OUTCOMES"), ("SAVE", "PAIRED"),
        ("SAVE", "INTERACTION"), ("SAVE", "CROSSINGS"), ("SAVE", "GEOMETRY"), ("SAVE", "COST")]
    selected = tables["SELECTION"].set_index("design")["selected_rank"]
    for name in ("NORM", "CALIBRATION", "HOLD", "OUTCOMES", "PAIRED", "CROSSINGS", "GEOMETRY"):
        assert (tables[name]["selected_rank"] == tables[name]["design"].map(selected)).all()


def test_roles_and_bases_are_isolated(sources):
    """Every role and stream has its own root, and no two roles or bases share a realized value."""
    source = sources["RANK3_WEAK"]
    roots = [run.root_seed(source.seed, source.width, role, stream) for role in ROLES for stream in STREAMS]
    assert len(set(roots)) == len(roots) == 16
    cell, shift = run.NULLS[run.STRATUM], run.shifts(source, 3, range(2))["MARKET"]
    rows = [joint.realize(source, cell, role, range(2))[0].rows for role in ROLES[:3]]
    rows.append(run.alternative(source, shift, range(2)).rows[:2])
    values = np.concatenate([item.ravel() for item in rows])
    assert len(np.unique(values)) == len(values)


def test_each_design_has_its_own_joint_cutoff(sources, methods, pilot):
    """Every arm has one strict cutoff from the CAL maxima of its own design at the frozen NORM scales."""
    tables = pilot[1]
    expected = dict(SELECTION=4, NORM=8, CALIBRATION=60, HOLD=60, OUTCOMES=180, PAIRED=360, INTERACTION=72,
                    CROSSINGS=96, GEOMETRY=144)
    assert {name: len(tables[name]) for name in expected} == expected
    cutoffs = tables["CALIBRATION"].pivot(index=["design", "nominal_alpha"], columns="arm", values="cutoff")
    assert (cutoffs[run.JOINT_RAW] >= cutoffs[list(run.SPLIT)].max(axis=1)).all()
    for name, group in tables["NORM"].groupby("design"):
        method = replace(methods[name], scales=dict(zip(group["member"], group["scale"])))
        cal = joint.null_cohort(sources[name], run.NULLS, "CAL", SIZES["n_cal"], partial(run.maxima, method, "CAL", []))
        for arm in run.ARMS:
            ranked = np.sort(cal[run.STRATUM, arm])
            np.testing.assert_allclose(cutoffs[arm].loc[name], [np.inf, ranked[38], ranked[37]], rtol=1e-12)


def test_crossings_match_first_alarms(pilot):
    """Crossing codes partition the paths, and a path without a joint alarm has no crossing."""
    crossings, outcomes = pilot[1]["CROSSINGS"], pilot[1]["OUTCOMES"]
    codes = [f"crossing_{name.lower()}" for name in run.CROSSINGS]
    assert (crossings[codes].sum(axis=1) == crossings["n_paths"]).all()
    alt = crossings.merge(outcomes, on=["design", "target", "arm", "nominal_alpha"], suffixes=("", "_out"))
    assert len(alt) == 72 and (alt["crossing_no_alarm"] == alt["count_absent"]).all()
    assert set(crossings.loc[crossings["cohort"] == "HOLD", "target"]) == {"NO_DRIFT"}


def test_main_writes_the_plan_and_refuses_an_existing_output(tmp_path):
    """A tiny run writes the plan and its tables, and an existing directory is refused."""
    output = tmp_path / "run"
    argv = ["--output", str(output), "--n-norm", "19", "--n-cal", "20", "--n-hold", "2", "--n-alt", "2"]
    assert run.main(argv) == 0
    meta = json.loads((output / "DESIGN.json").read_text())
    assert meta["stage"] == "IA_DAY_C2_FACTOR_RANK" and set(meta["designs"]) == set(run.DESIGNS)
    assert len(set(meta["role_roots"].values())) == 5
    assert len(pd.read_csv(output / "GEOMETRY.csv")) == 144
    with pytest.raises(SystemExit):
        run.main(argv)

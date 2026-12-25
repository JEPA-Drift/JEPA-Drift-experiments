"""F1 information geometry: conserved and contracted KL, dependent blocks, variance denominator, proxy and F0 join."""
import json
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_information_geometry as run
from experiments import ia_day_joint as joint
from experiments import ia_day_large_dimension as large
from jepadrift.floors import mixture_multiplier
from jepadrift.pipelines import save_fair_csv

SEED, SMALL, N = 7, (20, 28), 2
CELL = ["K", "target", "stratum", "map"]


@pytest.fixture(scope="module")
def cases():
    """{width: Case} of F0 at reduced widths."""
    return {width: run.make_case(SEED, width) for width in SMALL}


@pytest.fixture(scope="module")
def geometry(cases):
    """GEOMETRY table of both widths."""
    return pd.DataFrame([row for case in cases.values() for row in run.geometry_rows(case, N)])


@pytest.fixture(scope="module")
def information(cases):
    """{width: {(target, stratum): (N,) J}} from the ALT paths that F0 draws."""
    return {width: joint.alt_cohort(case.source, case.cells, N, lambda observed: {})[1]
            for width, case in cases.items()}


@pytest.fixture(scope="module")
def outcomes(information):
    """OUTCOMES table built by the F0 code from its own J and placeholder alarms on day 130."""
    rows = []
    for width, cells in information.items():
        records = large.calibrate({stratum: np.arange(39.0) for stratum in large.NULL_CELLS})
        cuts = dict.fromkeys(large.ARMS, records)
        hits = {(*cell, arm, "DAY"): np.full((len(records), 2, N), 130) for cell, arm in product(cells, large.ARMS)}
        risk = [dict(arm=arm, nominal_alpha=record["nominal_alpha"], stratum=stratum, risk=0.0, wilson_lower=0.0,
                     wilson_upper=0.1, max_stratum_risk=0.0)
                for arm, record, stratum in product(large.ARMS, records, large.NULL_CELLS)]
        rows += large.outcome_rows(width, cuts, hits, cells, risk)
    return pd.DataFrame(rows)


def test_invertible_maps_conserve_the_full_kl(cases, geometry, information):
    """Full maps keep the J of the drawn F0 paths in every cell, and so does any other invertible map."""
    full = geometry[geometry["block"] == "FULL"]
    assert len(full) == 16
    for name in ("retention_min", "retention_max", "conditional_share_mean"):
        np.testing.assert_allclose(full[name], 1.0, rtol=1e-9)
    expected = [information[row.K][row.target, row.stratum].mean() for row in full.itertuples()]
    np.testing.assert_allclose(full["retained_j_mean"], expected, rtol=1e-9)
    clean = full[full["stratum"] == "CLEAN"]
    np.testing.assert_allclose(clean["full_j_mean"], run.STRONG_J, rtol=1e-9)
    sigma, delta = cases[20].source.population.sigma, run.alt_shifts(cases[20], N)[1].T
    mixed = np.random.default_rng(0).standard_normal((20, 20))
    np.testing.assert_allclose(run.retained_kl(mixed, sigma, delta), run.STRONG_J, rtol=1e-7)


def test_projection_never_increases_kl(cases, geometry):
    """No block keeps more than the full KL, and adding rows to any map never lowers the kept KL."""
    assert (geometry["retention_max"] <= 1.0 + 1e-9).all() and (geometry["retention_min"] >= 0.0).all()
    kept = geometry.pivot(index=CELL, columns="block", values="retained_j_mean")
    for smaller, larger in (("LEADING_1", "LEADING_8"), ("LEADING_8", "FULL"),
                            ("TRAILING_AFTER_8", "TRAILING_AFTER_1"), ("TRAILING_AFTER_1", "FULL")):
        assert (kept[smaller] <= kept[larger] + 1e-10).all()
    sigma, delta = cases[20].source.population.sigma, run.alt_shifts(cases[20], N)[1].T
    rows = np.random.default_rng(1).standard_normal((20, 20))
    path = np.stack([run.retained_kl(rows[:d], sigma, delta) for d in range(1, 21)])
    assert (np.diff(path, axis=0) >= -1e-10).all() and (path[0] < path[-1]).all()


def test_dependent_block_shares_are_not_added(geometry):
    """Marginal shares of correlated blocks miss one on either side; a share and its conditional complement never do."""
    sigma, shifts = np.array([[1.0, 0.5], [0.5, 1.0]]), np.array([[[1.0, 1.0]], [[1.0, -1.0]]])
    full, kept = run.stratum_kl({"RAW": np.eye(2)}, sigma, np.ones((1, 2)), shifts)
    total = (kept["RAW", "LEADING_1"] + kept["RAW", "TRAILING_AFTER_1"]) / full
    np.testing.assert_allclose(total, [[1.5], [0.5]])
    split = geometry[geometry["block"] != "FULL"]
    key = pd.MultiIndex.from_frame(split[[*CELL, "complement"]])
    other = geometry.set_index([*CELL, "block"])["retention_mean"].reindex(key).to_numpy()
    np.testing.assert_allclose(split["conditional_share_mean"] + other, 1.0, rtol=1e-12)
    excess = np.abs(split["retention_mean"] + other - 1.0)
    whitened = (split["map"] == "POPULATION_CANONICAL") & (split["stratum"] == "CLEAN")
    assert (excess[whitened] < 1e-9).all() and (excess[~whitened] > 1e-9).all()


def test_explained_variance_has_one_denominator(geometry):
    """Both sides of a split add up to the clean canonical variance, which is common to both strata and is not J."""
    share = geometry.pivot(index=CELL, columns="block", values="explained_variance")
    np.testing.assert_allclose(share["FULL"], 1.0, rtol=1e-9)
    for d in (1, 8):
        np.testing.assert_allclose(share[f"LEADING_{d}"] + share[f"TRAILING_AFTER_{d}"], 1.0, rtol=1e-9)
    assert (geometry.groupby(["K", "map", "block"])["explained_variance"].nunique() == 1).all()
    first = geometry[(geometry["block"] == "LEADING_1") & (geometry["target"] == "SPARSE_RESIDUAL")]
    assert (first["explained_variance"] > first["retention_max"]).all()


def test_covariance_table_is_target_free(cases):
    """The population map whitens the clean stratum only; every other map and stratum keeps dependent axes."""
    rows = {(row["map"], row["stratum"]): row for row in run.covariance_rows(cases[20], N)}
    exact = rows.pop(("POPULATION_CANONICAL", "CLEAN"))
    for name in ("eigenvalue_min_min", "eigenvalue_max_max"):
        assert exact[name] == pytest.approx(1.0)
    assert exact["max_abs_offdiagonal_max"] < 1e-9 and "target" not in exact
    assert len(rows) == 3 and all(row["max_abs_offdiagonal_min"] > 1e-4 for row in rows.values())


def test_dimension_proxy_is_the_historical_multiplier(geometry):
    """M reads the block dimension and the declared evidence threshold only, and grows with the dimension."""
    expected = [mixture_multiplier(d, run.GAMMA) for d in geometry["d"]]
    np.testing.assert_array_equal(geometry["dimension_multiplier"], expected)
    np.testing.assert_allclose(geometry["retained_j_over_multiplier"] * expected, geometry["retained_j_mean"])
    ordered = geometry.groupby("d")["dimension_multiplier"].first()
    assert (np.diff(ordered) > 0.0).all() and run.GAMMA == pytest.approx(7500.0)


def test_join_is_complete_and_names_each_statistic(geometry, outcomes):
    """Every F0 row finds one geometry cell, a run without its anchor still joins, and no arm is read as a delay law."""
    joined = run.joined_rows(run.check_outcomes(outcomes, SMALL, N), geometry)
    assert len(joined) == len(outcomes) == 72
    assert joined.notna().all().all()
    relation = dict(zip(joined["arm"], joined["map_relation"]))
    assert relation[large.RMS_ARM] == "CAUSAL_DIVISORS_NOT_A_FIXED_MAP" and len(set(relation.values())) == 3
    assert set(joined["reading"]) == {run.READING}
    wide = outcomes[outcomes["K"] == SMALL[1]]
    assert len(run.joined_rows(run.check_outcomes(wide, SMALL, N), geometry)) == 36


@pytest.mark.parametrize("change", [
    lambda table: table.drop(columns="hold_risk"),
    lambda table: pd.concat([table, table.head(1)]),
    lambda table: table.iloc[1:],
    lambda table: table.assign(n_base=N + 1),
    lambda table: table.assign(K=table["K"] + 1),
    lambda table: table.assign(j_under_d_sigma_d_mean=1.01 * table["j_under_d_sigma_d_mean"])])
def test_join_refuses_another_schema_or_run(change, geometry, outcomes):
    """A missing column, repeated or absent row, other base count, other width or other J stops the join."""
    with pytest.raises(ValueError):
        run.joined_rows(run.check_outcomes(change(outcomes), SMALL, N), geometry)


def test_main_writes_the_plan_and_tables_once(tmp_path, monkeypatch, outcomes):
    """A reduced run joins an F0 table read back from CSV, and an existing output is refused."""
    monkeypatch.setattr(run, "DIMENSIONS", SMALL)
    source, output = tmp_path / "OUTCOMES.csv", tmp_path / "run"
    save_fair_csv(outcomes, source)
    argv = ["--output", str(output), "--outcomes", str(source), "--seed", str(SEED), "--n-alt", str(N)]
    assert run.main(argv) == 0
    plan = json.loads((output / "DESIGN.json").read_text())
    assert plan["stage"] == "IA_DAY_F1_INFORMATION_GEOMETRY" and len(plan["join"]["sha256"]) == 64
    counts = {name: len(pd.read_csv(output / f"{name}.csv")) for name in ("GEOMETRY", "COVARIANCE", "JOINED")}
    assert counts == dict(GEOMETRY=80, COVARIANCE=8, JOINED=72)
    with pytest.raises(SystemExit):
        run.main(argv)

"""CAL and FIT variability: crossed keyed draws, strict ranks, pointwise intervals and the scope of the Beta law."""
import json

import numpy as np
import pandas as pd
import pytest

from experiments import ia_day_calibration_variation as run
from experiments import ia_day_design as design
from jepadrift.stats.intervals import wilson

SEED, SIZES = 7, dict(n_fit=2, n_panel=3, n_cal=20, n_hold=6, n_control=4)


@pytest.fixture(scope="module")
def sources():
    """Two FIT draws on one population."""
    return run.fit_sources(SEED, 2)


@pytest.fixture(scope="module")
def study():
    """(ordered draw and save events, {table: frame}) of one small run."""
    events, tables = [], {}

    def realize(source, cell, role, bases):
        events.append(("DRAW", role, tuple(bases)))
        return design.realize(source, cell, role, bases)

    def save(name, rows):
        events.append(("SAVE", name, ()))
        tables[name] = pd.DataFrame(rows)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(run, "realize", realize)
        assert run.run_study(SEED, save, SIZES, limit=np.inf) == "COMPLETE"
    return events, tables


def test_fit_draws_change_the_fit_and_nothing_else(sources):
    """Draw 0 is the P0 panel, draws differ, and the raw monitored rows of a base are the same under every FIT."""
    reference = design.make_source(SEED, design.K20)
    for name in ("rows", "center", "scale"):
        np.testing.assert_array_equal(getattr(sources[0].fit, name), getattr(reference.fit, name))
    assert np.abs(sources[0].fit.rows - sources[1].fit.rows).max() > 0.1
    assert sources[0].population is sources[1].population
    for cell in run.declared_strata().values():
        first, second = (design.realize(source, cell, "HOLD", range(2))[0] for source in sources)
        raw = [seen.rows * seen.fit.scale + seen.fit.center for seen in (first, second)]
        np.testing.assert_allclose(*raw, atol=1e-9)


def test_ranks_are_the_strict_order_statistics(study):
    """k = ceil((n + 1)(1 - alpha)), and a rank above n gives an infinite cutoff that is flagged unattainable."""
    for n, ranks in {20: [21, 21, 20], 512: [508, 501, 488]}.items():
        fitted = [run.strict_cutoff(np.arange(1.0, n + 1.0), alpha) for alpha in design.ALPHAS]
        assert [rank for _, rank in fitted] == ranks
        assert [cutoff for cutoff, _ in fitted] == [rank if rank <= n else np.inf for rank in ranks]
    cal = study[1]["CALIBRATION"]
    assert len(cal) == 2 * 3 * 2 * 3 and (cal["n_cal"] == SIZES["n_cal"]).all()
    assert cal["rank_k"].tolist() == [21, 21, 20] * 12 and cal["attainable"].tolist() == [False, False, True] * 12
    assert np.isfinite(cal["cutoff"]).tolist() == cal["attainable"].tolist()
    assert (cal["cutoff"] == cal[["cutoff_clean", "cutoff_quarter_x2"]].max(axis=1)).all()


def test_a_panel_is_its_own_block_of_bases(study, sources):
    """The cutoffs of FIT 1 and panel 2 come from CAL bases 40..59 seen through FIT 1."""
    cal = study[1]["CALIBRATION"].set_index(["fit_draw", "cal_panel", "arm", "nominal_alpha"])
    operators = run.fit_operators(sources[1].fit)
    for stratum, cell in run.declared_strata().items():
        observed, _ = design.realize(sources[1], cell, "CAL", range(40, 60))
        for arm in run.RETAINED:
            maxima = operators.path(arm, observed.rows, observed.fit)[:, design.SCORE_START - 1:].max(axis=1)
            expected = run.strict_cutoff(maxima, 0.05)[0]
            assert cal.loc[(1, 2, arm, 0.05), f"cutoff_{stratum.lower()}"] == pytest.approx(expected, rel=1e-8)


def test_cutoffs_are_frozen_before_hold_and_no_signed_path_is_drawn(study):
    """HOLD is drawn after CALIBRATION only, no ALT role is drawn, and a signed role is refused."""
    events, _ = study
    frozen = events.index(("SAVE", "CALIBRATION", ()))
    assert {role for kind, role, _ in events[:frozen] if kind == "DRAW"} == {"DEV_NULL", "CAL"}
    assert {role for kind, role, _ in events[frozen:] if kind == "DRAW"} == {"HOLD"}
    for role, n in (("CAL", 60), ("HOLD", 6)):
        drawn = [base for kind, name, bases in events if (kind, name) == ("DRAW", role) for base in bases]
        assert set(drawn) == set(range(n)) and len(drawn) == 4 * n
    with pytest.raises(ValueError, match="share a base"):
        run.null_maxima([], [], {}, "ALT", 1, [])


def test_hold_counts_bases_once_and_intervals_stay_pointwise(study):
    """n is the number of bases in every row, Wilson bounds belong to one stratum and the maximum has none."""
    hold = study[1]["HOLD"]
    assert len(hold) == 72 and (hold["n_hold"] == SIZES["n_hold"]).all()
    for row in hold.to_dict("records"):
        assert (row["wilson_lower"], row["wilson_upper"]) == wilson(row["events"], row["n_hold"])
    assert set(hold["interval_scope"]) == {run.POINTWISE} and "NOT_SIMULTANEOUS" in run.POINTWISE
    assert [name for name in hold if name.startswith("max_stratum")] == ["max_stratum_risk"]
    cells = hold.groupby([*run.KEYS, "nominal_alpha"])
    assert (cells["risk"].transform("max") == hold["max_stratum_risk"]).all()
    assert (hold["own_cutoff_risk"] >= hold["risk"]).all()


def test_variance_components_separate_fit_from_cal():
    """Additive effects are recovered exactly, and both mean variances split into a main part and the interaction."""
    fit, cal = np.array([0.0, 1.0, 5.0]), np.array([0.0, 2.0, 3.0, 9.0])
    parts = run.variance_components(fit[:, None] + cal)
    assert parts["variance_fit"] == pytest.approx(fit.var(ddof=1))
    assert parts["variance_cal"] == pytest.approx(cal.var(ddof=1))
    assert parts["variance_interaction"] == pytest.approx(0.0, abs=1e-12)
    parts = run.variance_components(np.random.default_rng(SEED).standard_normal((3, 4)))
    for sd, main in (("within_fit_sd", "variance_cal"), ("across_fit_sd", "variance_fit")):
        assert parts[sd] ** 2 == pytest.approx(parts[main] + parts["variance_interaction"])


def test_dispersion_varies_one_draw_at_a_time(study):
    """Each line fixes a FIT or a CAL panel, and an unattainable rank has no dispersion instead of a zero one."""
    _, tables = study
    dispersion, components = tables["DISPERSION"], tables["COMPONENTS"]
    assert len(components) == 48 and len(dispersion) == 48 * 5
    assert components["within_fit_sd"].notna().tolist() == components["attainable"].tolist()
    assert dispersion["sd"].notna().tolist() == dispersion["attainable"].tolist()
    cal = tables["CALIBRATION"]
    cal = cal[cal["attainable"]]
    lines = dispersion[dispersion["attainable"] & (dispersion["quantity"] == "cutoff")]
    for contrast, fixed, n_draws in ((run.CAL_AXIS, "fit_draw", 3), (run.FIT_AXIS, "cal_panel", 2)):
        chosen = lines[lines["contrast"] == contrast]
        assert (chosen["n_draws"] == n_draws).all()
        for row in chosen.to_dict("records"):
            values = cal.loc[(cal["arm"] == row["arm"]) & (cal[fixed] == row["fixed_level"]), "cutoff"]
            assert len(values) == n_draws and row["sd"] == pytest.approx(values.std())


def test_beta_law_holds_for_one_iid_continuous_stratum_only():
    """Single-stratum tails follow Beta(n + 1 - k, k); the composite tails are smaller and get no Beta column."""
    table = pd.DataFrame(run.control_rows(SEED, 2000, 39)).set_index(["rule", "nominal_alpha"])
    beta = [name for name in table if name.startswith("beta_")]
    single, composite = table.loc[run.SINGLE], table.loc[run.COMPOSITE]
    assert single["rank_k"].tolist() == [40, 39, 38] and single["attainable"].tolist() == [False, True, True]
    assert single.loc[0.01, [*beta, "tail_mean", "ks_distance"]].isna().all()
    for alpha, a in ((0.025, 1), (0.05, 2)):
        row = single.loc[alpha]
        assert row["beta_mean"] == pytest.approx(a / 40) and row["ks_distance"] < 0.05
        assert row["tail_mean"] == pytest.approx(row["beta_mean"], abs=0.003)
        assert composite.loc[alpha, "tail_mean"] < 0.8 * row["beta_mean"]
    assert composite[[*beta, "ks_distance"]].isna().all(axis=None) and set(composite["law"]) == {run.NO_LAW}


def test_detector_tables_claim_no_beta_law(study):
    """No detector table has a Beta column, and its cutoffs are labelled as an empirical composite maximum."""
    _, tables = study
    assert set(tables["CALIBRATION"]["calibration"]) == {"EMPIRICAL_COMPOSITE_MAXIMUM"}
    for name, table in tables.items():
        assert any("beta" in column for column in table) is (name == "BETA_CONTROL")


def test_a_projection_over_the_limit_stops_before_cal():
    """An unaffordable plan saves its profile and draws no CAL or HOLD base."""
    saved = []
    status = run.run_study(SEED, lambda name, rows: saved.append(name), SIZES, limit=1e-9)
    assert status == "OVER_TIME_LIMIT" and saved == ["PROFILE"]


def test_main_writes_the_plan_and_every_table(tmp_path):
    """A tiny run writes aggregates to a new directory only, and one draw per axis is refused."""
    output = tmp_path / "variation"
    small = dict(n_fit=2, n_panel=2, n_cal=20, n_hold=2, n_control=2)
    argv = ["--output", str(output)]
    for name, value in small.items():
        argv += [f"--{name.replace('_', '-')}", str(value)]
    assert run.main(argv) == 0
    tables = {"PROFILE", "BETA_CONTROL", "CALIBRATION", "HOLD", "DISPERSION", "COMPONENTS", "COST"}
    assert {path.stem for path in output.glob("*.csv")} == tables
    meta = json.loads((output / "DESIGN.json").read_text())
    assert meta["seed"] == run.SEED and meta["sizes"] == small and meta["fit"]["draws"] == 2
    assert meta["arms"] == list(run.RETAINED) and "ALT" in meta["not_run"]
    with pytest.raises(SystemExit):
        run.main(argv)
    with pytest.raises(SystemExit):
        run.main(["--output", str(tmp_path / "other"), "--n-fit", "1"])

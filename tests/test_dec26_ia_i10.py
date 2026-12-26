"""I10: conditional symmetry gives E[F | past] = 1; a zero mean or a symmetric marginal alone does not."""
import json
import math
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i10 as run

SEED, N, DAYS = 7, 24, 311
ANALYTIC = ["FAIR_FIXED", "FAIR_LAGGED"]


def law_table():
    """{(reading, previous value or None): exact row}."""
    return {(row["reading"], row["previous_value"]): row for row in run.law_rows()}


def test_exact_laws_match_the_closed_forms_in_both_previous_strata():
    """Only the fair signs keep a unit mean; the Markov marginal is symmetric while its two branches are not."""
    law = law_table()
    skew, markov = 1.0 + 0.8 * math.tanh(0.5) - 0.2 * math.tanh(2.0), 1.0 + 0.8 * math.tanh(1.0)
    assert len(law) == 12 and skew > 1.0
    for name, low, high, mean in (("FAIR_FIXED", -1.0, 1.0, 1.0), ("SKEWED_FIXED", -2.0, 0.5, skew),
                                  ("FAIR_LAGGED", -1.0, 1.0, 1.0), ("MARKOV_LAGGED", -1.0, 1.0, markov)):
        for previous in (None, low, high):
            row = law[name, previous]
            assert row["factor_mean"] == pytest.approx(mean, abs=1e-12)
            assert row["analytic"] == (name in ANALYTIC)
            assert row["null_bound"] == (0.05 if name in ANALYTIC else None)
    skewed = law["SKEWED_FIXED", None]
    log_mean = 0.8 * math.log1p(math.tanh(0.5)) + 0.2 * math.log1p(-math.tanh(2.0))
    assert (skewed["x_mean"], skewed["x_variance"]) == pytest.approx((0.0, 1.0))
    assert not skewed["symmetric_about_zero"]
    assert skewed["log_factor_mean"] == pytest.approx(log_mean) and log_mean < 0.0
    assert law["MARKOV_LAGGED", None]["symmetric_about_zero"]
    for sign in (-1.0, 1.0):
        branch = law["MARKOV_LAGGED", sign]
        assert not branch["symmetric_about_zero"] and branch["x_mean"] == pytest.approx(0.8 * sign)
        assert branch["same_sign_probability"] == pytest.approx(0.9)


def test_enumerated_evidence_has_the_exact_product_mean():
    """All 16 paths of days 64..67 through the I09 factor and E0 product give the one-day mean to the third power."""
    for name, (family, policy) in run.READINGS.items():
        law, states = run.LAWS[family], np.array(list(product((0, 1), repeat=4)))
        weight = np.array(law.marginal)[states[:, 0]]
        for step in range(3):
            weight = weight * np.array(law.transition)[states[:, step], states[:, step + 1]]
        rows = np.ones((16, run.LENGTH))
        rows[:, 63:67] = np.array(law.values)[states]
        path = run.e0.start_products(run.log_increments(rows, policy), (run.SCORE_START,))[0]
        assert weight.sum() == pytest.approx(1.0) and not path[:, :64].any()
        assert weight @ np.exp(path[:, 66]) == pytest.approx(law_table()[name, None]["factor_mean"] ** 3)


def test_lagged_predictor_never_reads_current_or_later_rows():
    """Changing every row from one day on leaves that day's coefficient and all earlier factors untouched."""
    rows = run.draw_rows(SEED, run.MARKOV, range(3))
    a, log_f = run.coefficients(rows, run.LAGGED), run.log_increments(rows, run.LAGGED)
    np.testing.assert_array_equal(a[:, 1:], rows[:, :-1])
    assert not a[:, 0].any()
    for day in (65, 126, 375):
        changed = rows.copy()
        changed[:, day - 1:] = 3.0
        new = run.log_increments(changed, run.LAGGED)
        np.testing.assert_array_equal(run.coefficients(changed, run.LAGGED)[:, :day], a[:, :day])
        np.testing.assert_array_equal(new[:, :day - 1], log_f[:, :day - 1])
        assert (new[:, day - 1] != log_f[:, day - 1]).all()


def test_first_days_follow_the_product_from_day_65():
    """Six aligned signs reach 20 on day 70; a flipped day 64 delays the lagged reading only."""
    signs = np.array([[1.0], [-1.0]]) * np.ones(run.LENGTH)
    assert run.first_days(run.log_increments(signs, run.FIXED)).tolist() == [70, -1]
    assert run.first_days(run.log_increments(signs, run.LAGGED)).tolist() == [70, 70]
    signs[:, 63] *= -1.0
    assert run.first_days(run.log_increments(signs, run.FIXED)).tolist() == [70, -1]
    assert run.first_days(run.log_increments(signs, run.LAGGED)).tolist() == [73, 73]


def test_every_law_is_stationary_and_drives_its_draws():
    """The marginal is invariant under the transition; drawn paths follow it and both conditional branches."""
    for family, law in run.LAWS.items():
        marginal, transition = np.array(law.marginal), np.array(law.transition)
        np.testing.assert_allclose(transition.sum(axis=1), 1.0, rtol=1e-14)
        np.testing.assert_allclose(marginal @ transition, marginal, rtol=1e-14)
        high = run.draw_rows(SEED, family, range(400)) == law.values[1]
        for day in (1, 64, 375):
            assert high[:, day - 1].mean() == pytest.approx(marginal[1], abs=0.12)
        for state in (0, 1):
            follows = high[:, 1:][high[:, :-1] == bool(state)]
            assert follows.mean() == pytest.approx(transition[state, 1], abs=0.015)


def test_streams_depend_on_seed_family_and_base_only():
    """A base keeps its path whatever the batch; another seed, family or base has another stream."""
    for family in run.FAMILIES:
        many = run.draw_rows(SEED, family, range(5))
        np.testing.assert_array_equal(many[4:], run.draw_rows(SEED, family, (4,)))
        assert (many != run.draw_rows(SEED + 1, family, range(5))).any()
    first = [run.generator(SEED, family, base).random() for family in run.FAMILIES for base in range(2)]
    assert len(set(first)) == 6


def test_cli_saves_the_law_before_any_draw_and_repeats_exactly(tmp_path, monkeypatch):
    """Two runs give the same bytes; HOLD matches a direct product and pooled pairs carry counts without intervals."""
    outs, events = [tmp_path / name for name in ("first", "second")], []
    draw, write = run.draw_rows, run.save_fair_csv

    def draw_rows(*args):
        events.append("DRAW")
        return draw(*args)

    def save(table, path):
        assert (path.parent / "DESIGN.json").is_file()
        events.append(path.stem)
        write(table, path)

    monkeypatch.setattr(run, "draw_rows", draw_rows)
    monkeypatch.setattr(run, "save_fair_csv", save)
    for out in outs:
        assert run.main(["--output", str(out), "--seed", str(SEED), "--n-hold", str(N)]) == 0
    assert events == ["LAW", "DRAW", "DRAW", "DRAW", "HOLD", "MOMENTS"] * 2
    files, again = ({path.name: path.read_bytes() for path in out.iterdir()} for out in outs)
    assert files == again and set(files) == {"DESIGN.json", "LAW.csv", "HOLD.csv", "MOMENTS.csv"}
    law, hold, moments = (pd.read_csv(outs[0] / f"{name}.csv") for name in ("LAW", "HOLD", "MOMENTS"))
    assert (len(law), len(hold), len(moments)) == (12, 4, 28)
    assert hold.loc[hold["analytic"], "reading"].tolist() == ANALYTIC
    assert (hold["null_bound"].notna() == hold["analytic"]).all() and (hold["threshold"] == 20.0).all()
    for row in hold.itertuples():
        x = draw(SEED, row.family, range(N))
        a = x[:, 63:-1] if row.coefficient == run.LAGGED else 1.0
        crossed = (np.cumprod(1.0 + np.tanh(a * x[:, 64:]), axis=1) >= 20.0).any(axis=1)
        assert (row.crossing_events, row.crossing_n) == (crossed.sum(), N)
    pooled = moments["unit"] == "POOLED_PAIRS_DESCRIPTIVE"
    assert moments.loc[pooled, ["lower", "upper"]].isna().all(axis=None)
    assert moments.loc[~pooled, ["lower", "upper"]].notna().all(axis=None)
    assert (moments[pooled].groupby("reading")["n_pairs"].sum() == N * DAYS).all()
    assert (moments.loc[~pooled, "n_base"] == N).all()
    design = json.loads(files["DESIGN.json"])
    assert (design["seed"], design["n_hold"]) == (SEED, N)
    with pytest.raises(SystemExit):
        run.main(["--output", str(outs[0])])

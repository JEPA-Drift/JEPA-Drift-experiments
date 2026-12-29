"""Synthetic ML03 checks on toy views and a deterministic linear witness, without any fit."""
import math

import numpy as np
import pytest

from experiments import dec28_l4_tangent as tg
from experiments import dec29_l4_ml03 as ml
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments.jepa_cond.audit_metrics import rank_boundary
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, PRIVATE_SCALE_X2
from experiments.masked_night_linear import PCA, LinearEncoder
from experiments.masked_night_monitor_run import apply_stratum
from experiments.masked_night_reconstruction import array_sha256

WORLD, KL = d0.make_world(29, 7), d0.KL_LEVELS[1]
SHIFTS, COVARIANCE = ml.matched_shifts(WORLD, KL), d0.source_covariance(WORLD)
AXES, OFFSET = np.eye(64)[:, :8], np.full(64, 0.3)


def curved(rows):
    """Odd and even parts about zero of eight shared columns."""
    return np.tanh(rows @ AXES) + 0.5 * (rows @ AXES) ** 2


def frozen_at(center):
    """Curved view with its analytic tangent at one center."""
    at = center @ AXES
    tangent = tg.make_tangent(center, AXES * (1.0 - np.tanh(at) ** 2 + at))
    return ml.freeze(curved, tangent, array_sha256(center))


def witness():
    """Fixed affine encoder of width 8 that reads shared and private columns."""
    weights = (np.eye(64)[:, :8] + np.eye(64)[:, -8:]) / math.sqrt(2.0)
    return LinearEncoder(PCA, 8, np.full(64, 0.1), np.full(64, 0.5), weights)


def make_cohort(first, n_base, places, drawn=None):
    """Paired synthetic paths of consecutive base ids, with every draw noted."""
    def draw(place, bases):
        """Null rows, then the nuisance, then the shift."""
        if drawn is not None:
            drawn.extend(bases.tolist())
        rows = np.stack([d0.sample_rows(WORLD, d0.DIAG, d0.TICKS, replicate=int(base))
                         for base in bases])
        rows = apply_stratum(rows, place[0], WORLD.nonlinear)
        return rows if place[1] == ml.TWIN else ml.shift_paths(
            rows, SHIFTS[place[1]], ml.Episode())

    return ml.Cohort(np.arange(first, first + n_base), places, draw)


def make_cohorts(drawn=None):
    """The four roles on disjoint bases, sized for identities and not for any rate."""
    episodes = tuple((condition, change) for condition in monitor.STRATA
                     for change in (ml.TWIN, ml.SHARED, ml.PRIVATE))
    sizes = {NORM: (0, 4, ml.NULLS[:1]), CAL: (100, 40, ml.NULLS), HOLD: (200, 8, ml.NULLS),
             ALT: (300, 6, episodes)}
    return {role: make_cohort(*size, drawn) for role, size in sizes.items()}


def select(rows, **fields):
    """Rows with the given field values."""
    return [row for row in rows if all(row.get(name) == value for name, value in fields.items())]


@pytest.fixture(scope="module")
def study():
    """One run of the curved view at an offset center and the order of its draws."""
    drawn = []
    return ml.run(frozen_at(OFFSET), make_cohorts(drawn)), drawn


def test_the_cut_is_the_stated_rank():
    """k = 102 of 2048 gives rank 1947, ties stay strict, and k = 0 has no finite cut."""
    ranks = np.random.default_rng(0).permutation(np.arange(1.0, 2049.0))
    assert ml.rank_cut(ranks, 0.05) == (1947.0, 102)
    assert ml.rank_cut(np.arange(18.0), 0.05) == (math.inf, 0)
    assert ml.rank_cut(np.arange(19.0), 0.05) == (18.0, 1)
    maxima = {CLEAN: np.arange(40.0), PRIVATE_SCALE_X2: np.arange(40.0) + 5.0}
    cut = ml.calibrate(maxima, 0.05, d0.TICKS)
    official = monitor.calibrate(maxima, np.arange(40), role=CAL, alpha=0.05)
    assert (cut.boundary, cut.binding) == (43.0, (PRIVATE_SCALE_X2,))
    assert (official.boundary, official.binding) == (cut.boundary, cut.binding)
    none = ml.calibrate(dict.fromkeys(maxima, np.arange(5.0)), 0.05, d0.TICKS)
    for found, level in ((cut, 43.0), (none, 1e9)):
        values = ml.summarize(np.full((2, d0.TICKS), level), found, ml.Episode())
        assert (values[:, 0] == monitor.NO_ALARM).all()


def test_the_rank_is_exact_beside_a_boundary():
    """A level just below 1 / 20 has rank zero on 19 maxima, and bad inputs are refused."""
    maxima, below = np.random.default_rng(1).permutation(np.arange(19.0)), 0.049999999999
    assert ml.rank_cut(maxima, below) == (math.inf, 0)
    assert ml.rank_cut(maxima, np.nextafter(0.05, 0.0)) == (math.inf, 0)
    assert ml.rank_cut(maxima, np.nextafter(0.05, 1.0)) == (18.0, 1)
    cut = ml.calibrate(dict.fromkeys(monitor.STRATA, maxima), below, d0.TICKS)
    assert (cut.boundary, cut.rank_level) == (math.inf, 0.0)
    assert ml.rank_cut(np.arange(99.0), 0.29) == (70.0, 29)
    for alpha in (0.05, 0.1, 0.29, 0.95):
        boundary, k = ml.rank_cut(maxima, alpha)
        assert (boundary, k / 20) == rank_boundary(maxima, alpha)
    for alpha in (0.0, 1.0, math.nan, True, "0.05", None, np.array(0.05), np.array([0.05])):
        with pytest.raises(ValueError, match="alpha must"):
            ml.rank_cut(maxima, alpha)
    for values in ([], [[1.0, 2.0]], [1.0, math.nan], [1.0, math.inf], 1.0, ["1"]):
        with pytest.raises(ValueError, match="CAL maxima must"):
            ml.rank_cut(values, 0.05)


def test_the_codes_separate_even_odd_and_linear_parts():
    """At zero RAW minus ODD is the quadratic part, and a wrong center or slope is refused."""
    rows = d0.sample_rows(WORLD, d0.DIAG, 500, replicate=400)
    codes, seen = ml.encode_codes(frozen_at(np.zeros(64)), rows[None]), rows @ AXES
    for found, expected in (
            (codes[ml.ODD], np.tanh(seen)), (codes[ml.TANGENT], seen),
            (codes[ml.RAW] - codes[ml.ODD], 0.5 * seen ** 2)):
        np.testing.assert_allclose(found[0], expected, rtol=0.0, atol=1e-12)
    with pytest.raises(ValueError, match="another center"):
        ml.freeze(curved, frozen_at(OFFSET).tangent, array_sha256(np.zeros(64)))
    with pytest.raises(ValueError, match="not the derivative"):
        ml.freeze(curved, tg.make_tangent(OFFSET, AXES), array_sha256(OFFSET))


def test_the_linear_witness_has_one_code_and_one_decision():
    """An affine view gives equal codes, margins and crossings under both common recipes."""
    frozen, cohorts = ml.affine_witness(witness(), OFFSET), make_cohorts()
    codes = ml.encode_codes(frozen, cohorts[HOLD].draw(ml.NULLS[1], cohorts[HOLD].bases))
    for kind in (ml.RAW, ml.ODD):
        np.testing.assert_allclose(codes[kind], codes[ml.TANGENT], rtol=0.0, atol=1e-12)
    rows = [row for row in select(ml.run(frozen, cohorts).rows, record="CONTRAST")
            if row["reading"] in ("PRIMARY_CODE_CHANGE", "SECONDARY_CODE_CHANGE")]
    assert len(rows) == 48
    for row in rows:
        assert row["left_only"] == row["right_only"] == 0
        assert abs(row["margin_change"]) < 1e-6


def test_each_strategy_has_its_transform_and_its_own_cut(study):
    """Common recipes use the ODD scale, cuts are CAL ranks, and HOLD and ALT come after CAL."""
    (result, drawn), frozen, cohorts = study, frozen_at(OFFSET), make_cohorts()
    norm = ml.encode_codes(frozen, cohorts[NORM].draw(ml.NULLS[0], cohorts[NORM].bases))
    norm = {kind: codes.reshape(-1, 8) for kind, codes in norm.items()}
    for kind in ml.KINDS:
        zero, mean, native = (result.transforms[recipe, kind] for recipe in ml.RECIPES)
        for transform, by in ((zero, ml.ODD), (mean, ml.ODD), (native, kind)):
            np.testing.assert_allclose(transform.scale, norm[by].std(axis=0), rtol=1e-12)
        np.testing.assert_allclose(mean.center, norm[kind].mean(axis=0), atol=1e-12)
        assert not zero.center.any() and native.center.any() == (kind == ml.RAW)
    strategy, cal = (ml.COMMON_ZERO, ml.RAW), cohorts[CAL]
    for place in ml.NULLS:
        codes = ml.encode_codes(frozen, cal.draw(place, cal.bases))[ml.RAW]
        maxima = ml.score_paths(
            result.transforms[strategy], codes, "DIAGONAL_LR_JS").max(axis=1)
        found = result.cuts[strategy].stratum_boundaries[place[0]]
        assert found == pytest.approx(np.sort(maxima)[-2])
    assert result.cuts[ml.NATIVE, ml.ODD] == result.cuts[ml.COMMON_ZERO, ml.ODD]
    assert len({cut.boundary for cut in result.cuts.values()}) == 8 and not result.withheld
    roles = [base // 100 for base in drawn]
    assert roles == sorted(roles) and set(roles) == {0, 1, 2, 3}
    counts = {"ARM": 72, "CONTRAST": 120, "SHIFT_MINUS_TWIN": 36, "X2_MINUS_CLEAN": 9}
    assert {name: len(select(result.rows, record=name)) for name in counts} == counts
    assert len(result.rows) == sum(counts.values())
    paired = select(result.rows, role=ALT, record="CONTRAST")
    assert paired and {(row["deff"], row["t_df"]) for row in paired} == {(1.0, 5)}


def test_paired_losses_follow_the_penalty_identity():
    """Gains, losses, timing and the sign-change penalty agree with a hand calculation."""
    left, right = (np.column_stack([hits, np.zeros((5, 2))]) for hits in (
        [126, 150, -1, 189, 100], [130, -1, 140, -1, 126]))
    equal = ml.loss_contrast(left, right, ml.Episode())
    assert equal["net"] == 0 and equal["sign_change_penalty"] is None
    assert equal["loss_h_delta"] == equal["loss_c_delta"] == pytest.approx(13.8)
    found = ml.loss_contrast(left[:4], right[:4], ml.Episode())
    assert [found[name] for name in ("both", "left_only", "right_only", "neither")] == [1, 2, 1, 0]
    assert (found["loss_h_delta"], found["loss_c_delta"]) == (1.5, -13.75)
    assert (found["timing_change"], found["sign_change_penalty"]) == (-4.0, 70.0)
    left[0, 0] = monitor.INVALID
    withheld = ml.loss_contrast(left, right, ml.Episode())
    assert withheld["status"] == ml.WITHHELD and "loss_h_delta" not in withheld


def test_independent_bases_and_rows_have_a_design_effect_of_one(monkeypatch):
    """Losses carry a paired t interval, and every reported SE scales with the root of deff."""
    for df, value in ((1, 12.70620474), (2, 4.30265273), (3, 3.18244631), (120, 1.97993041)):
        assert ml.t_quantile(df) == pytest.approx(value, abs=1e-6)
    left, right = (np.column_stack([hits, np.zeros((4, 2))]) for hits in (
        [126, 150, -1, 189], [130, -1, 140, -1]))
    found = ml.loss_contrast(left, right, ml.Episode())
    se, spread = math.sqrt(3929.0 / 12.0), ml._spread(np.arange(4.0))
    assert (found["deff"], found["t_df"], found["loss_h_interval"]) == (1.0, 3, ml.PAIRED_T)
    assert [found[f"loss_h_{name}"] for name in ("se", "lo95", "hi95")] == pytest.approx(
        [se, 1.5 - 3.18244631 * se, 1.5 + 3.18244631 * se])
    assert spread == {"explained": 1.5, "se": pytest.approx(math.sqrt(5.0 / 12.0)), "deff": 1.0}
    same = ml.loss_contrast(left, left, ml.Episode())
    assert same["deff"] == 1.0 and same["loss_h_interval"] == "DEGENERATE_NO_INTERVAL"
    assert same["loss_h_se"] is same["loss_h_lo95"] is same["loss_h_hi95"] is None
    monkeypatch.setattr(ml, "DEFF", 4.0)
    wide, wider = ml.loss_contrast(left, right, ml.Episode()), ml._spread(np.arange(4.0))
    assert (wide["deff"], wider["deff"]) == (4.0, 4.0)
    assert wider["se"] == pytest.approx(2.0 * spread["se"])
    for name in ("loss_h", "loss_c"):
        assert wide[f"{name}_delta"] == found[f"{name}_delta"]
        assert wide[f"{name}_se"] == pytest.approx(2.0 * found[f"{name}_se"])
        width, wide_width = (row[f"{name}_hi95"] - row[f"{name}_lo95"] for row in (found, wide))
        assert wide_width == pytest.approx(2.0 * width)


def test_access_is_held_out_and_a_private_shift_is_lost():
    """ODD beats RAW at the true center, and a code of shared columns has no private access."""
    zero = np.zeros(64)
    fit, check = (d0.sample_rows(WORLD, d0.DIAG, 20000, replicate=key) for key in (500, 501))
    scores = {change: ml.gaussian_score(zero, COVARIANCE, shift, "D0_LINEAR_SOURCE")
              for change, shift in SHIFTS.items()}
    assert [score.energy for score in scores.values()] == pytest.approx([2.0 * KL] * 2)
    frozens = {"TRUE": frozen_at(zero), "OFFSET": frozen_at(OFFSET)}
    table = ml.diagnose(frozens, np.ones(8), fit, check, SHIFTS, scores)
    own = {(row["center"], row["change"], row["kind"]): row
           for row in select(table, record="ACCESS", rank_rule="OWN_RANK")}
    accessed = [row for row in table if row["record"].startswith("ACCESS")]
    assert accessed and {row["deff"] for row in accessed} == {1.0}
    tangent, ceiling = own["TRUE", ml.SHARED, ml.TANGENT], ml.linear_access(
        AXES, COVARIANCE, SHIFTS[ml.SHARED])
    assert 0.0 < ceiling < 2.0 * KL
    assert abs(tangent["explained"] - ceiling) < 5.0 * tangent["se"]
    assert own["OFFSET", ml.SHARED, ml.TANGENT]["explained"] == pytest.approx(
        tangent["explained"], rel=1e-6)
    (change,) = select(table, record="ACCESS_CONTRAST", center="TRUE", change=ml.SHARED,
                       rank_rule="OWN_RANK", left=ml.RAW, right=ml.ODD)
    assert change["explained"] + 3.0 * change["se"] < 0.0
    assert ml.linear_access(AXES, COVARIANCE, SHIFTS[ml.PRIVATE]) == 0.0
    for row in select(table, change=ml.PRIVATE):
        if row["record"] == "RESPONSE":
            assert row["response_norm"] == 0.0
        if row["record"] == "ACCESS":
            assert row["explained"] < 5.0 * row["se"]
    codes = fit @ AXES
    codes[:, 7] = codes[:, 0]
    assert ml.fit_probe(codes, scores[ml.SHARED].call(fit))[1] == 7


def test_no_access_is_claimed_without_a_fitting_score():
    """A shift without a score has a finite response alone, and a wrong score raises."""
    fit, check = (d0.sample_rows(WORLD, d0.DIAG, 2000, replicate=key) for key in (502, 503))
    place = {"TRUE": frozen_at(np.zeros(64))}, np.ones(8), fit, check, SHIFTS
    table = ml.diagnose(*place)
    assert {row["record"] for row in table} == {"GEOMETRY", "GAP", "RESPONSE"}
    assert {row["reading"] for row in select(table, record="RESPONSE")} == {ml.FINITE}
    wrong = ml.gaussian_score(np.zeros(64), 4.0 * COVARIANCE, SHIFTS[ml.SHARED], "WRONG")
    with pytest.raises(ValueError, match="does not fit the null rows"):
        ml.diagnose(*place, {ml.SHARED: wrong})
    with pytest.raises(ValueError, match="distinct across"):
        ml.diagnose(*place[:3], fit, SHIFTS)


def test_unpaired_or_leaking_inputs_are_refused():
    """Shared bases, a change before the episode, a view of later rows and no odd part raise."""
    frozen, cohorts = frozen_at(OFFSET), make_cohorts()
    again = cohorts[HOLD]._replace(bases=cohorts[CAL].bases[:8])
    with pytest.raises(ValueError, match="base id occurs twice"):
        ml.run(frozen, {**cohorts, HOLD: again})
    alt = cohorts[ALT]
    moved = alt._replace(draw=lambda place, bases: (
        alt.draw(place, bases) + (place[1] == ml.SHARED)))
    with pytest.raises(ValueError, match="not paired with its twin"):
        ml.run(frozen, {**cohorts, ALT: moved})
    leaking = frozen._replace(view=lambda rows: curved(rows) + rows.mean())
    with pytest.raises(ValueError, match="scores read later rows"):
        ml.run(leaking, cohorts)
    codes = {kind: np.random.default_rng(1).normal(size=(2, 50, 8)) for kind in ml.KINDS}
    codes[ml.TANGENT] = np.zeros((2, 50, 8))
    assert ml.fit_transforms(codes, np.zeros(8))[1] == ((ml.NATIVE, ml.TANGENT),)
    codes[ml.ODD] = np.zeros((2, 50, 8))
    with pytest.raises(ValueError, match="no common unit"):
        ml.fit_transforms(codes, np.zeros(8))

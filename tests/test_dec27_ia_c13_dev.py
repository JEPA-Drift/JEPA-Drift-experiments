"""Tests of the C13 DEV ladder: exact LR algebra, start capital, shared paths, causality and role denial."""
import inspect
import json
import math

import numpy as np
import pandas as pd
import pytest
from scipy.special import logsumexp

from experiments import dec27_ia_c07 as kernel
from experiments import dec27_ia_c07_run as c07
from experiments import dec27_ia_c13_dev as ladder
from experiments.ia_day_prior_lr import FinitePrior, known_direction_log_lr, post_change_sums
from experiments.pca_info_direction import gaussian_increments, predictable_direction

TABLE_ROWS = dict(INPUTS=4, GEOMETRY=2, REFERENCE=1, ARMS=60, CONTRASTS=48, COST=7)


@pytest.fixture(scope="module")
def scorer():
    """C07 scorer with a fitted branch from a fixed test seed."""
    return c07.make_scorer(c07.fit_whitening(np.random.default_rng(5).standard_normal((c07.FIT_ROWS, c07.K20))))


@pytest.fixture(scope="module")
def world():
    """(signed raw paths, signed shifts) of two held-out targets on fixed test noise, outside every C07 key."""
    shifts = kernel.held_out_shifts(c07.K20, c07.J)[[3, 90]]
    noise = np.random.default_rng(6).standard_normal((2, c07.LENGTH, c07.K20))
    return c07.signed_paths(noise, shifts), np.concatenate([shifts, -shifts])


def test_known_shift_readings_are_the_exact_log_lr(scorer, world):
    """Both privileged arms match the closed form, and the two signs average to days times J on every base."""
    (raw, signed), starts = world, scorer.starts
    exact = ladder.known_shift_increments(raw, signed)
    onset, mixture = ladder.known_onset_capital(exact), ladder.start_capital(exact, starts, kernel.KNOWN_NULL)
    sums, days = post_change_sums(raw, ladder.DAYS)
    np.testing.assert_allclose(
        onset[:, 125:250], known_direction_log_lr(sums, days, signed[:, None]), rtol=0, atol=1e-10)
    np.testing.assert_array_equal(onset[:, :125], 0.0)
    for path, shift in enumerate(signed):
        direct = kernel.start_mixture_score(
            raw[[path]], FinitePrior(shift[None], [1.0]), starts, input_tag=kernel.KNOWN_NULL)
        np.testing.assert_allclose(mixture[[path]], direct.log_capital, rtol=0, atol=1e-10)
    np.testing.assert_allclose(onset[:, 249].reshape(2, -1).mean(axis=0), 125 * c07.J, rtol=0, atol=1e-10)


def test_start_capital_is_complete_and_never_renormalized(scorer):
    """Additive increments match the full sum over starts, and unopened starts keep their unit capital."""
    starts, days = scorer.starts, np.arange(1, c07.LENGTH + 1)
    increments = np.random.default_rng(7).normal(0.0, 0.3, (2, c07.LENGTH))
    total = np.cumsum(increments, axis=1)
    products = np.stack([np.where(days >= start, total - total[:, [start - 2]], 0.0) for start in starts.ticks])
    expected = logsumexp(products + np.log(starts.weights)[:, None, None], axis=0)
    score = ladder.start_capital(increments, starts, kernel.FIT_WHITENED)
    np.testing.assert_allclose(score, expected, rtol=0, atol=1e-10)
    ruin = ladder.start_capital(np.full((1, c07.LENGTH), -50.0), starts, kernel.FIT_WHITENED)
    np.testing.assert_allclose(ruin[0, :349], np.log(starts.unopened_weight(349)), rtol=0, atol=1e-12)
    assert ruin[0, 349] < -40.0


def test_every_prior_and_working_arm_reads_the_same_raw_paths(scorer, world):
    """D64 arms equal the C07 arms on the identical paths, and only the two known-shift arms react to the truth."""
    raw, signed = world
    capital, _ = ladder.score_ladder(raw, signed, scorer, [])
    reference = c07.arm_scores(raw, scorer)
    for arm, tag in ((ladder.D64_NULL, kernel.KNOWN_NULL), (ladder.D64_FIT, kernel.FIT_WHITENED)):
        direct = reference[c07.Arm(64, tag, kernel.START_MIXTURE)].log_capital
        np.testing.assert_allclose(capital[arm], direct, rtol=0, atol=1e-10)
    other, _ = ladder.score_ladder(raw, signed[::-1], scorer, [])
    moved = {arm for arm in ladder.ARMS if not np.allclose(capital[arm], other[arm])}
    assert tuple(capital) == tuple(ladder.ARMS) and moved == {ladder.KNOWN_ONSET, ladder.KNOWN_SHIFT}


def test_identity_increments_are_the_existing_64_row_member(scorer, world):
    """The identity arm equals the LR-JS increments of window 64 on FIT-whitened rows; rolling covariance differs."""
    whitening = scorer.whitenings[kernel.FIT_WHITENED]
    rows = whitening.apply(world[0])
    expected = gaussian_increments(rows, predictable_direction(rows, 64, "JS", cap=ladder.r1.CAP))
    expected[:, :64] = 0.0
    identity = ladder.working_increments(world[0], whitening, ladder.IDENTITY)
    rolling = ladder.working_increments(world[0], whitening, ladder.ROLLING)
    np.testing.assert_allclose(identity, expected, rtol=0, atol=1e-10)
    assert not rolling[:, :64].any() and np.abs(rolling - identity).max() > 1e-3


@pytest.mark.parametrize("ticks", [65, 130, 250])
def test_deployed_scores_are_prefix_causal_and_blind_to_truth(scorer, world, ticks):
    """Removing or changing later rows moves no earlier score, and no deployed signature names shift or onset."""
    raw, fitted, prior = world[0], scorer.whitenings[kernel.FIT_WHITENED], scorer.priors[64]
    changed = raw.copy()
    changed[:, ticks:] = 9.0

    def working(rows, covariance):
        return ladder.start_capital(
            ladder.working_increments(rows, fitted, covariance), scorer.starts, kernel.FIT_WHITENED)

    scores = [lambda rows: ladder.finite_prior_capital(rows, fitted, prior, scorer.starts, kernel.FIT_WHITENED),
              lambda rows: working(rows, ladder.IDENTITY), lambda rows: working(rows, ladder.ROLLING)]
    for score in scores:
        full = score(raw)
        for other in (score(raw[:, :ticks]), score(changed)):
            np.testing.assert_allclose(other[:, :ticks], full[:, :ticks], rtol=0, atol=1e-9)
    names = {name for function in (ladder.finite_prior_capital, ladder.working_increments, ladder.start_capital)
             for name in inspect.signature(function).parameters}
    assert names == {"raw", "whitening", "prior", "starts", "input_tag", "covariance", "increments"}


@pytest.mark.parametrize("role", ["CAL", "HOLD", "ALT", "FIT", "DEV_NULL"])
def test_final_roles_and_new_bases_are_refused_before_any_draw(monkeypatch, role):
    """Only the sixteen existing DEV_ALT bases can be drawn as signed paths."""
    def refuse(*key):
        raise AssertionError(key)

    monkeypatch.setattr(c07, "generator", refuse)
    with pytest.raises(ValueError, match="FRESH ROOT"):
        ladder.signed_world(role, range(2))
    with pytest.raises(ValueError, match="DEV keys"):
        ladder.signed_world("DEV_ALT", range(15, 17))


def test_dev_run_draws_dev_keys_only_and_saves_small_tables(tmp_path, monkeypatch):
    """A two-base run draws FIT and DEV_ALT alone, and its paired readings respect the exact start-weight bound."""
    roles, original, output = set(), c07.generator, tmp_path / "run"

    def traced(role, base, stream):
        roles.add(role)
        return original(role, base, stream)

    monkeypatch.setattr(c07, "generator", traced)
    assert ladder.main(["--output", str(output), "--bases", "2"]) == 0 and roles == {"FIT", "DEV_ALT"}
    tables = {name: pd.read_csv(output / f"{name}.csv", float_precision="round_trip") for name in TABLE_ROWS}
    assert {name: len(table) for name, table in tables.items()} == TABLE_ROWS
    assert {path.name for path in output.iterdir()} == {"DESIGN.json", *(f"{name}.csv" for name in TABLE_ROWS)}
    record = json.loads((output / "DESIGN.json").read_text())
    assert record["keys"]["root"] == 2026122707 and "FRESH ROOT" in record["keys"]["final_roles"]
    arms, contrasts = tables["ARMS"], tables["CONTRASTS"]
    known = arms[(arms["arm"] == ladder.KNOWN_ONSET) & (arms["outcome"] == ladder.CHANGE)].set_index("over")
    expected = tables["REFERENCE"]["expected_nats"].item()
    assert known.loc["BASE_SIGNS_AVERAGED", "estimate"] == pytest.approx(expected, abs=1e-9)
    assert known.loc[list(c07.SIGNS), "n"].tolist() == [2, 2]
    cost = contrasts[(contrasts["contrast"] == "ONSET_ACCESS_COST") & (contrasts["outcome"] == ladder.CLOSING)]
    assert (cost["estimate"] <= math.log(10.0) + 1e-9).all()
    counts = ["count_positive", "count_negative", "count_zero"]
    assert (contrasts[counts].sum(axis=1) == contrasts["n"]).all()

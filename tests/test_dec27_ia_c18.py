"""Deterministic checks of the C18 scores, crossings, censored accounting and DEV gate."""
import hashlib
import json
import math
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_ia_c18 as c18
from jepadrift.monitors.bernoulli_tilt import log_bernoulli_factors

STARTS = (1, 33, 65, 97, 129, 161, 193, 225, 257, 289, 321, 353)


def direct_log_factors(labels):
    """Textbook log likelihood ratios of both tilts under a clock written out independently of the module."""
    p0 = np.array([0.35 if day % 50 < 25 else 0.65 for day in range(labels.shape[1])])
    return np.stack([eta * labels - np.log(1.0 - p0 + p0 * math.exp(eta)) for eta in (-0.7, 0.7)], axis=-1)


def example_labels(paths, days):
    return np.random.default_rng(18).integers(0, 2, size=(paths, days))


def test_declared_clock_and_paired_alternatives():
    p0 = c18.declared_p0(1500)
    assert [p0[day - 1] for day in (1, 25, 26, 50, 51, 375, 376, 1500)] == [0.35, 0.35, 0.65, 0.65, 0.35, 0.35, 0.65, 0.65]
    noise = c18.uniforms("ALT", range(4), 375)
    null = noise < p0[:375]
    plus, minus = c18.signed_labels(noise).reshape(2, 4, 375)
    np.testing.assert_array_equal(plus[:, :125], null[:, :125])
    np.testing.assert_array_equal(minus[:, :125], null[:, :125])
    assert (plus >= null).all() and (null >= minus).all() and (plus[:, 125:] != minus[:, 125:]).any()
    for eta in (0.7, -0.7):
        p = c18.alternative_p(eta)
        shift = np.log(p / (1.0 - p)) - np.log(p0[:375] / (1.0 - p0[:375]))
        np.testing.assert_allclose(shift, np.where(np.arange(1, 376) < 126, 0.0, eta), atol=1e-12)


def test_streams_are_keyed_by_role_and_long_paths_extend_short_ones():
    long = c18.uniforms("LONG_HOLD", range(2), 1500)
    np.testing.assert_array_equal(long[:, :375], c18.uniforms("LONG_HOLD", range(2), 375))
    draws = [c18.uniforms(role, range(1), 5)[0, 0] for role in c18.ROLES]
    assert len(set(draws)) == len(c18.ROLES) == 5


@pytest.mark.parametrize("label", [0, 1])
def test_first_day_values_share_the_exact_factors(label):
    labels = np.full((1, 375), label)
    average = np.exp(direct_log_factors(labels)[0, 0]).mean()
    first = {score: math.exp(path[0, 0]) for score, path in c18.score_paths(labels).items()}
    assert first[c18.FIXED] == pytest.approx(average, rel=1e-12)
    assert first[c18.SR] == pytest.approx(average, rel=1e-12)
    assert first[c18.MIXTURE] == pytest.approx((average + 11.0) / 12.0, rel=1e-12)


def test_scores_match_direct_sums_and_continue_past_the_final_start():
    labels = example_labels(3, 420)
    total = np.pad(np.cumsum(direct_log_factors(labels), axis=1), ((0, 0), (1, 0), (0, 0)))
    paths = c18.score_paths(labels)

    def product_from(start, day):
        return np.exp(total[:, day] - total[:, start - 1]).mean(axis=1) if start <= day else np.ones(3)

    for day in (1, 32, 33, 200, 352, 353, 354, 375, 420):
        expected = {
            c18.FIXED: product_from(1, day),
            c18.MIXTURE: np.mean([product_from(start, day) for start in STARTS], axis=0),
            c18.SR: np.sum([product_from(start, day) for start in range(1, day + 1)], axis=0)}
        for score, values in expected.items():
            np.testing.assert_allclose(np.exp(paths[score][:, day - 1]), values, rtol=1e-9)


def test_sign_averaged_shiryaev_roberts_opens_one_unit_per_day():
    np.testing.assert_allclose(np.exp(c18.average_shiryaev_roberts(np.zeros((1, 5, 2)))), [[1, 2, 3, 4, 5]])
    hand = np.log([[[2.0, 0.5], [0.5, 4.0]]])
    np.testing.assert_allclose(np.exp(c18.average_shiryaev_roberts(hand)), [[1.25, 3.75]])
    labels = np.array(list(product((0, 1), repeat=6)))
    p0 = np.broadcast_to([0.35, 0.65, 0.35, 0.65, 0.35, 0.65], labels.shape)
    log_f = log_bernoulli_factors(labels, p0=p0, h=np.ones(labels.shape), eta=c18.ETAS)
    probability = np.where(labels == 1, p0, 1.0 - p0).prod(axis=1)
    mean = probability @ np.exp(c18.average_shiryaev_roberts(log_f))
    np.testing.assert_allclose(mean, np.arange(1, 7), rtol=1e-12)


def test_scores_are_causal_and_the_epoch_is_a_prefix_of_the_long_path():
    labels = example_labels(2, 420)
    changed = labels.copy()
    changed[:, 199] = 1 - changed[:, 199]
    whole, epoch, other = (c18.score_paths(values) for values in (labels, labels[:, :375], changed))
    for score in c18.SCORES:
        np.testing.assert_allclose(whole[score][:, :375], epoch[score], rtol=1e-12, atol=1e-12)
        np.testing.assert_array_equal(whole[score][:, :199], other[score][:, :199])
        assert (whole[score][:, 199] != other[score][:, 199]).all()


def test_analytic_thresholds_are_inclusive_and_calibrated_cutoffs_strict():
    level = math.log(20.0)
    paths = {score: np.array([[0.0, level, level + 1.0], [0.0, 0.0, 0.0]]) for score in c18.SCORES}
    hits = c18.hit_days(paths, {"MIXTURE_LIFETIME_20": level, "MIXTURE_CAL_5PCT": level, "SR_CAL_5PCT": math.inf})
    assert {name: days.tolist() for name, days in hits.items()} == {
        "MIXTURE_LIFETIME_20": [2, -1], "MIXTURE_CAL_5PCT": [3, -1], "SR_CAL_5PCT": [-1, -1]}
    peaks = dict.fromkeys(c18.SCORES, np.arange(512.0) / 100.0)
    fitted = {"SR_CAL_5PCT": c18.strict_cutoff(peaks[c18.SR], 0.05)}
    row = c18.cutoff_rows(fitted, peaks)[-1]
    assert (row["protocol"], row["rank_k"], row["cal_events"], row["cal_at_cutoff"]) == ("SR_CAL_5PCT", 488, 24, 1)


def test_bounds_are_tagged_by_horizon():
    bounds = {name: tuple(c18.claims(name)[bound] for bound in c18.BOUNDS) for name in c18.PROTOCOLS}
    expected = {
        "FIXED_LIFETIME_20": (0.05, 0.05, math.nan), "MIXTURE_LIFETIME_20": (0.05, 0.05, math.nan),
        "SR_EPOCH_7500": (math.nan, 0.05, 7500.0), "SR_RUN_LENGTH_252": (math.nan, math.nan, 252.0),
        **dict.fromkeys(("FIXED_CAL_5PCT", "MIXTURE_CAL_5PCT", "SR_CAL_5PCT"), (math.nan,) * 3)}
    assert bounds.keys() == expected.keys()
    for name, values in expected.items():
        np.testing.assert_allclose(bounds[name], values, rtol=1e-12)
    ledger = c18.capital_rows()
    assert all(row["mixture_initial_capital_opened"] + row["mixture_capital_unopened"] == pytest.approx(1.0) for row in ledger)
    assert [row["mixture_starts_opened"] for row in ledger] == [*range(1, 13), 12, 12]


def test_first_hits_cover_the_epoch_from_day_one():
    days = np.array([[-1, 3, 64, 125, 126, 250, 251, 375]])
    assert c18.hit_counts(days) == dict(prealarms=3, useful_hits=2, late_hits=2, no_hits=1)
    values = c18.outcomes(days)
    assert values["CAPPED_LOSS"].tolist() == [125, 125, 125, 125, 1, 125, 125, 125]
    assert values["PREALARM"].tolist() == [0, 1, 1, 1, 0, 0, 0, 0]


def test_long_hold_accounts_for_events_censoring_and_exposure():
    row = c18.run_length_rows({"SR_RUN_LENGTH_252": np.array([10, 400, 1500, -1])})[0]
    names = ("n_paths", "events", "events_through_day_375", "censored", "exposure_path_days", "restricted_mean_estimate")
    assert [row[name] for name in names] == [4, 3, 1, 1, 3410, 852.5]
    assert row["observation_limit_day"] == 1500 and math.isnan(row["epoch_risk_bound"])


def test_pooled_rows_keep_signed_denominators_and_protocol_risks():
    alt = {name: np.array([[130, 20, -1], [300, 20, 140]]) for name in c18.PROTOCOLS}
    hold = c18.hold_rows(dict.fromkeys(c18.PROTOCOLS, 0.0), dict.fromkeys(c18.PROTOCOLS, np.array([5, -1, -1, 200])))
    risk = c18.risk_columns(hold)
    plus, minus, both = c18.outcome_rows(alt, risk)[:3]
    assert [row["n_paths"] for row in (plus, minus, both)] == [3, 3, 6] and both["n_base"] == 3
    assert [row["prealarms"] for row in (plus, minus, both)] == [1, 1, 2] and both["hold_risk_estimate"] == 0.5
    assert both["capped_loss_estimate"] == pytest.approx((5 + 125 + 125 + 125 + 125 + 15) / 6)
    signs = [row for row in c18.paired_rows(alt, risk) if row["contrast"] == "SIGN" and row["outcome"] == "PREALARM"]
    assert len(signs) == len(c18.PROTOCOLS) and all(row["n_nonzero"] == 0 for row in signs)


def test_batches_do_not_change_a_cohort(monkeypatch):
    whole = c18.cohort("DEV", "ALT", 3, c18.maxima)
    monkeypatch.setattr(c18, "BATCH_PATHS", 2)
    for score, values in c18.cohort("DEV", "ALT", 3, c18.maxima).items():
        assert values.shape == (2, 3)
        np.testing.assert_allclose(values, whole[score], rtol=1e-12, atol=1e-12)


def test_dev_gate_then_hold_before_alt(monkeypatch, tmp_path):
    log, draw, write = [], c18.uniforms, c18.save_fair_csv
    monkeypatch.setattr(c18, "SIZES", dict(DEV=2, CAL=19, HOLD=4, LONG_HOLD=3, ALT=2))
    monkeypatch.setattr(c18, "REPEATS", 1)
    monkeypatch.setattr(c18, "uniforms", lambda role, *rest: log.append(role) or draw(role, *rest))
    monkeypatch.setattr(c18, "save_fair_csv", lambda rows, path: log.append(f"SAVE_{path.stem}") or write(rows, path))
    assert c18.main(["--stage", "profile", "--output", str(tmp_path / "dev")]) == 0
    assert log == ["DEV"] * 4 + ["SAVE_PROFILE", "SAVE_PROJECTION"]
    projected = pd.read_csv(tmp_path / "dev" / "PROJECTION.csv")
    assert projected["workload"].tolist() == ["CAL", "HOLD", "LONG_HOLD", "ALT"]
    assert projected["scored_path_days"].tolist() == [19 * 375, 4 * 375, 3 * 1500, 2 * 2 * 375]
    profile = tmp_path / "dev" / "RUN.json"
    sha = hashlib.sha256(profile.read_bytes()).hexdigest()

    def pilot(name, reviewed=sha, ceiling="1e6"):
        log.clear()
        code = c18.main(["--stage", "pilot", "--output", str(tmp_path / name), "--profile", str(profile),
                         "--profile-sha256", reviewed, "--ceiling-seconds", ceiling])
        return code, json.loads((tmp_path / name / "RUN.json").read_text())["refusal"]

    assert pilot("unreviewed", reviewed="0" * 64) == (3, "NOT_THE_REVIEWED_DEV_PROFILE") and not log
    assert pilot("ceiling", ceiling="1e-9") == (3, "PROJECTION_ABOVE_CEILING") and not log
    with monkeypatch.context() as patch:
        patch.setattr(c18, "ROOT", 1)
        assert pilot("stale") == (3, "DEV_PROFILE_OF_ANOTHER_DESIGN_OR_SOURCE") and not log
    assert pilot("run") == (0, None)
    assert log == ["SAVE_CAPITAL", "CAL", "SAVE_CUTOFFS", "HOLD", "SAVE_HOLD", "LONG_HOLD", "SAVE_LONG_HOLD", "ALT",
                   "SAVE_OUTCOMES", "SAVE_PAIRED"]
    with pytest.raises(SystemExit):
        c18.main(["--stage", "pilot", "--output", str(tmp_path / "ungated")])

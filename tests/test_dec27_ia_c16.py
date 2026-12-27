"""Tests of the C16 exact AR(1) likelihood, its two amplitude rules, the C04 window streams and the gated stages."""
import json
import math
from itertools import groupby

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_ia_c04 as c04
from experiments import dec27_ia_c16 as c16
from experiments import ia_day_dependence as dependence

COUNTS = ["count_early", "count_useful", "count_late", "count_absent"]
SMALL = {"DEV": 4, "CAL": 64, "HOLD": 32, "ALT": 4}
ANALYTIC = ["FIT", "INFORMATION", "WINDOW_RESPONSE", "WINDOW_PEAKS"]


def _toeplitz(days):
    """AR(1) correlation matrix of the generating law."""
    return c16.PHI ** np.abs(np.subtract.outer(np.arange(days), np.arange(days)))


def _dense(rows, mean):
    """(B,) dense multivariate Gaussian log density, summed over the independent axes."""
    days, axes = rows.shape[1:]
    centred, covariance = np.moveaxis(rows - mean, 1, 2), _toeplitz(days)
    energy = np.sum(centred * (centred @ np.linalg.inv(covariance)), axis=(1, 2))
    return -0.5 * (energy + axes * (np.linalg.slogdet(covariance)[1] + days * math.log(2.0 * math.pi)))


def _rows(bases=3, days=c16.LENGTH):
    """Clean AR(1) rows of a test-only seed, outside every C16 key."""
    return c16.stationary_rows(np.random.default_rng(5).standard_normal((bases, days, c16.K)))


@pytest.fixture
def events(monkeypatch):
    """Ordered DRAW and SAVE events of a miniature design on a test-only root."""
    seen, seed, write = [], c16.seed_sequence, c16.save_fair_csv

    def seed_sequence(role, base):
        seen.append(("DRAW", role))
        return seed(role, base)

    def save_fair_csv(table, path):
        seen.append(("SAVE", path.stem))
        write(table, path)

    for name, value in dict(ROOT=7, SIZES=SMALL, REPEATS=1, seed_sequence=seed_sequence,
                            save_fair_csv=save_fair_csv).items():
        monkeypatch.setattr(c16, name, value)
    return seen


def _pilot(output, profile, ceiling="600"):
    return c16.main(["--stage", "pilot", "--output", str(output), "--profile", str(profile),
                     "--ceiling-seconds", ceiling])


def test_declared_design():
    """The C04 clock, windows and amplitude, the pilot sizes and the unknown-onset starts are fixed constants."""
    clock = c16.design()["clock"]
    assert [clock[name] for name in ("length", "score_start", "onset", "useful_last", "loss_cap")] == [
        375, 65, 126, 250, 125]
    assert clock["first_valid_day"] == {"16": 65, "32": 65, "64": 128} and c16.WINDOWS == (16, 32, 64)
    assert [c16.SIZES[role] for role in ("CAL", "HOLD", "ALT")] == [512, 1024, 128] and c16.ALPHA == 0.05
    assert c16.STARTS == (94, 110, 126, 142, 158) and (c16.K, c16.PHI, c16.SHIFT) == (8, 0.5, 0.5)
    assert len({tuple(c16.seed_sequence(role, base).generate_state(4)) for role in c16.ROLES for base in (0, 1)}) == 10
    json.dumps(c16.design())


def test_source_is_stationary_from_day_one():
    """Summed impulse responses give the exact unit-marginal AR(1) covariance, day 1 included."""
    impulses = c16.impulse_rows(40)[:, :, c16.SHIFT_AXIS]
    np.testing.assert_allclose(impulses.T @ impulses, _toeplitz(40), rtol=0, atol=1e-12)


@pytest.mark.parametrize("space, amplitude, start", [
    (c16.OBSERVED_SPACE, 0.0, 1), (c16.OBSERVED_SPACE, 0.7, 1), (c16.OBSERVED_SPACE, 0.7, 2),
    (c16.INNOVATION_SPACE, 0.7, 1), (c16.INNOVATION_SPACE, 0.7, 3)])
def test_log_likelihood_matches_dense_gaussian(space, amplitude, start):
    """The conditional likelihood and its ratio equal the dense Gaussian on every prefix of a six-day path."""
    rows, mean = _rows(days=6), c16.shift_mean(space, amplitude, start, 6)
    path, ratio = np.cumsum(c16.log_likelihood_days(rows, mean), axis=1), c16.log_lr(rows, mean)
    for days in range(1, 7):
        part, shift = rows[:, :days], mean[:days]
        np.testing.assert_allclose(path[:, days - 1], _dense(part, shift), rtol=0, atol=1e-9)
        np.testing.assert_allclose(ratio[:, days - 1], _dense(part, shift) - _dense(part, 0.0), rtol=0, atol=1e-9)
        solved = np.linalg.solve(_toeplitz(days), shift)
        np.testing.assert_allclose(c16.information_days(mean)[:days].sum(), np.sum(shift * solved) / 2.0, atol=1e-12)


def test_initial_row_term_and_four_day_witness():
    """A day-1 step loses half a nat without its initial row; the day-2 contrasts match the intake fractions."""
    step = [c16.shift_mean(c16.OBSERVED_SPACE, 1.0, start, 4) for start in (1, 2)]
    np.testing.assert_allclose(c16.information_days(step[0]), [1 / 2, 1 / 6, 1 / 6, 1 / 6], rtol=1e-12)
    assert c16.log_lr(step[0][None], step[0])[0, -1] == pytest.approx(1.0)
    totals = [c16.information_days(mean).sum() for mean in (
        step[1], c16.shift_mean(c16.INNOVATION_SPACE, 1.0, 2, 4),
        c16.shift_mean(c16.INNOVATION_SPACE, math.sqrt(0.5), 2, 4))]
    assert totals == pytest.approx([1.0, 2.0, 1.0])
    weights, impulses = np.array([-0.5, -0.5, 0.5, 0.5]), c16.impulse_rows(4)
    for coefficient, shift, variance, nats in ((0.0, 1 / 2, 15 / 16, 2 / 15), (c16.PHI, 0.0, 13 / 16, 0.0)):
        mean = weights @ c16.innovation_filter(step[1][None], coefficient)[0, :, c16.SHIFT_AXIS]
        noise = c16.innovation_filter(impulses, coefficient)[:, :, c16.SHIFT_AXIS] @ weights
        assert [mean, noise @ noise, mean ** 2 / (2.0 * (noise @ noise))] == pytest.approx([shift, variance, nats])


def test_fixed_amplitude_and_equal_path_kl_readings():
    """One rule matches the raw onset jump, the other the full-path KL, and both match the daily IA reference."""
    means = {name: c16.shift_mean(*target) for name, target in c16.TARGETS.items()}
    jumps = {name: mean[c16.ONSET - 1, c16.SHIFT_AXIS] for name, mean in means.items()}
    nats = {name: c16.information_days(mean) for name, mean in means.items()}
    assert jumps[c16.OBSERVED] == jumps[c16.FIXED_JUMP] == c04.SHIFT > jumps[c16.EQUAL_KL]
    assert nats[c16.EQUAL_KL].sum() == pytest.approx(nats[c16.OBSERVED].sum(), rel=1e-12)
    assert nats[c16.FIXED_JUMP].sum() == pytest.approx(250 * 0.5 ** 2 / 1.5)
    for name, (space, amplitude) in c16.TARGETS.items():
        observed = space == c16.OBSERVED_SPACE
        j = amplitude ** 2 / 2.0 if observed else amplitude ** 2 / (2.0 * (1.0 - c16.PHI ** 2))
        kind = dependence.OBSERVED if observed else dependence.INNOVATION
        first, later = dependence.reference_information(c16.PHI, j)[kind]
        assert not means[name][:c16.ONSET - 1].any() and nats[name][c16.ONSET - 1] == pytest.approx(first)
        np.testing.assert_allclose(nats[name][c16.ONSET:], later, rtol=1e-9)
    source = np.zeros((1, c16.LENGTH, c16.K))
    source[:, c16.ONSET - 1:, c16.SHIFT_AXIS] = c16.SHIFT / math.sqrt(1.0 - c16.PHI ** 2)
    np.testing.assert_allclose(c16.stationary_rows(source)[0], means[c16.FIXED_JUMP], rtol=0, atol=1e-12)


def test_members_are_the_c04_adjacent_members_on_their_clock():
    """Both streams reproduce the C04 adjacent member scores and first score on days 65, 65 and 128."""
    rows, day = _rows(), np.arange(1, c16.LENGTH + 1)
    for stream in (rows, c16.innovation_filter(rows, 0.48)):
        reference = c04.member_scores(stream, np.zeros((len(stream), c04.RESERVOIR, c04.K)))
        members = c16.member_scores(stream)
        for w, first in zip(c16.WINDOWS, (65, 65, 128)):
            np.testing.assert_array_equal(members[w], reference[c04.ADJACENT, w])
            assert (np.isfinite(members[w]) == (day >= first)).all()


def test_window_response_is_analytic_and_below_the_path_kl():
    """Raw observed-step means equal C04, variances keep the initial row, and no contrast exceeds the path KL."""
    table = c16.response_table(0.48)
    assert (table["contrast_kl_nats"] <= table["path_kl_to_day_nats"] + 1e-12).all()
    for w in c16.WINDOWS:
        part = table[(table["window"] == w) & (table["target"] == c16.OBSERVED)]
        raw, true = (part[part["stream"] == name] for name in (c16.RAW, c16.TRUE_INNOVATION))
        weights = np.repeat([-1.0 / w, 1.0 / w], w)
        expected = c16.SHIFT * c04.mean_response(c04.ADJACENT, raw["day"].to_numpy(), w, None)
        np.testing.assert_allclose(raw["mean_contrast"], expected, rtol=0, atol=1e-12)
        np.testing.assert_allclose(raw["null_variance"], weights @ _toeplitz(2 * w) @ weights, rtol=1e-9)
        rows = np.full(len(true), 2 * w * 0.75)
        rows[0] += 0.25 * (w == 64)
        np.testing.assert_allclose(true["null_variance"], rows / w ** 2, rtol=1e-9)
    peaks = c16.peak_table(table)
    assert len(peaks) == 27 and peaks["day"].between(c16.ONSET, c16.USEFUL_LAST).all()


@pytest.mark.parametrize("day", (65, 128, 200))
def test_fitted_residuals_and_scores_read_the_past_only(day):
    """Residual t is row t minus the frozen coefficient times row t - 1, and later rows move no earlier score."""
    rows = _rows()
    changed, residual = rows.copy(), c16.innovation_filter(rows, 0.48)
    changed[:, day - 1:] += 3.0
    np.testing.assert_array_equal(residual[:, 0], rows[:, 0])
    np.testing.assert_array_equal(residual[:, day - 1], rows[:, day - 1] - 0.48 * rows[:, day - 2])
    np.testing.assert_array_equal(residual[:, :day - 1], c16.innovation_filter(changed, 0.48)[:, :day - 1])
    before, after = c16.arm_scores(rows, 0.48), c16.arm_scores(changed, 0.48)
    for arm in c16.ARMS:
        np.testing.assert_array_equal(before[arm][:, :day - 1], after[arm][:, :day - 1])
        assert not np.array_equal(before[arm][:, day - 1:], after[arm][:, day - 1:])


def test_coefficient_reads_clean_fit_only(events):
    """The working coefficient comes from one FIT draw and lies near the generating value."""
    estimate = c16.fit_coefficient()
    assert events == [("DRAW", "FIT")] and estimate != c16.PHI
    assert estimate == pytest.approx(c16.PHI, abs=0.04)


@pytest.mark.parametrize("target", c16.TARGETS)
def test_oracle_diagnostics_are_the_declared_likelihood_ratios(target):
    """Matched signs average the known-onset log LR to its KL; both mixtures keep fixed weights on every start."""
    rows = _rows()
    plus, minus = np.split(c16.signed_paths(rows, target), 2)
    np.testing.assert_allclose((plus + minus) / 2.0, rows, rtol=0, atol=1e-12)
    paths = c16.oracle_paths(np.concatenate([plus, -minus]), target)
    known = paths[c16.KNOWN_ONSET]
    assert not known[:, :c16.ONSET - 1].any()
    expected = np.cumsum(c16.information_days(c16.shift_mean(*c16.TARGETS[target])))
    average = known.reshape(2, len(rows), -1).mean(axis=0)
    np.testing.assert_allclose(average, np.tile(expected, (len(rows), 1)), rtol=0, atol=1e-9)
    means = [c16.shift_mean(*c16.TARGETS[target], start) for start in c16.STARTS]
    total = sum(np.exp(c16.log_lr(plus, mean)) for mean in means)
    flipped = sum(np.exp(c16.log_lr(plus, -mean)) for mean in means)
    for name, average in ((c16.START_MIXTURE, total / 5.0), (c16.SIGN_MIXTURE, (total + flipped) / 10.0)):
        np.testing.assert_allclose(paths[name][:len(rows)], np.log(average), rtol=0, atol=1e-9)
        np.testing.assert_allclose(paths[name][:, :c16.STARTS[0] - 1], 0.0, atol=1e-12)


def test_unattainable_rank_gives_an_infinite_cutoff_without_hits():
    """Ten CAL maxima cannot support the 5 percent rank, and strict cutoffs never alarm on a tie."""
    cal = {arm: np.arange(10.0) for arm in c16.ARMS}
    rows = c16.cutoff_rows({arm: c16.strict_cutoff(values, c16.ALPHA) for arm, values in cal.items()}, cal)
    assert all((row["attainable"], row["cutoff"], row["cal_events"]) == (False, math.inf, 0) for row in rows)
    scores = np.full((1, c16.LENGTH), 2.0)
    assert [c16.hits_at({c16.RAW: cutoff})(c16.RAW, scores)[0] for cutoff in (math.inf, 2.0, 1.0)] == [-1, -1, 65]


def test_profile_draws_fit_and_dev_only(tmp_path, events):
    """The first stage keeps timings and distinct CAL, HOLD and ALT projections, and never draws a final role."""
    output = tmp_path / "profile"
    assert c16.main(["--stage", "profile", "--output", str(output)]) == 0
    assert {role for event, role in events if event == "DRAW"} == {"FIT", "DEV"}
    assert {path.name for path in output.iterdir()} == {"DESIGN.json", "PROFILE.csv", "PROJECTION.csv", "RUN.json"}
    projected = pd.read_csv(output / "PROJECTION.csv").set_index("workload")
    assert projected["scored_paths"].to_dict() == {"FIXED": 0, "CAL": 64, "HOLD": 32, "ALT": 24}
    record = json.loads((output / "RUN.json").read_text())
    assert record["projected_seconds"] == pytest.approx(projected["projected_seconds"].sum())
    assert record["elapsed_seconds"] > 0 and "process_peak_rss_mib" in record
    for argv in (["--stage", "profile", "--output", str(output)],
                 ["--stage", "pilot", "--output", str(tmp_path / "pilot")]):
        with pytest.raises(SystemExit):
            c16.main(argv)


def test_pilot_needs_a_matching_profile_and_ceiling(tmp_path, events, monkeypatch):
    """A missing profile, a small ceiling or a changed design refuses the pilot before any draw."""
    profile = tmp_path / "profile"
    assert c16.main(["--stage", "profile", "--output", str(profile)]) == 0
    events.clear()
    assert _pilot(tmp_path / "missing", tmp_path / "none") == 3
    assert _pilot(tmp_path / "ceiling", profile, "1e-9") == 3
    monkeypatch.setattr(c16, "SIZES", dict(SMALL, HOLD=33))
    assert _pilot(tmp_path / "changed", profile) == 3
    reasons = [json.loads((tmp_path / name / "RUN.json").read_text())["refusal"]
               for name in ("missing", "ceiling", "changed")]
    assert reasons == [
        "NO_COMPLETE_DEV_PROFILE", "PROJECTION_ABOVE_CEILING", "DEV_PROFILE_OF_ANOTHER_DESIGN_OR_SOURCE"]
    assert not events


def test_pilot_order_and_denominators(tmp_path, events):
    """CAL cutoffs and HOLD risk precede ALT, and signed, base and category denominators are kept."""
    profile, output = tmp_path / "profile", tmp_path / "pilot"
    assert c16.main(["--stage", "profile", "--output", str(profile)]) == 0
    events.clear()
    assert _pilot(output, profile) == 0
    assert [event for event, _ in groupby(events)] == [
        ("DRAW", "FIT"), *(("SAVE", name) for name in ANALYTIC), ("DRAW", "CAL"), ("SAVE", "CUTOFFS"),
        ("DRAW", "HOLD"), ("SAVE", "HOLD"), ("DRAW", "ALT"),
        *(("SAVE", name) for name in ("OUTCOMES", "ESTIMATES", "PAIRED", "ORACLE"))]
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in output.glob("*.csv")}
    cutoffs, hold, outcomes = tables["CUTOFFS"], tables["HOLD"], tables["OUTCOMES"]
    assert set(cutoffs["rank_k"]) == {62} and cutoffs["attainable"].all()
    assert (hold[COUNTS].sum(axis=1) == 32).all() and (hold["events"] == 32 - hold["count_absent"]).all()
    assert len(outcomes) == 18 and set(outcomes["n_base"]) == {4} and set(outcomes["n_paths"]) == {4, 8}
    assert (outcomes[COUNTS].sum(axis=1) == outcomes["n_paths"]).all()
    signed = outcomes.pivot(index=["target", "arm"], columns="sign", values=COUNTS)
    for name in COUNTS:
        assert (signed[name, "PLUS"] + signed[name, "MINUS"] == signed[name, "BOTH"]).all()
    failed = outcomes["n_paths"] - outcomes["count_useful"]
    loss = 125 * failed + outcomes["mean_useful_delay"].fillna(0.0) * outcomes["count_useful"]
    np.testing.assert_allclose(outcomes["capped_days"] * outcomes["n_paths"], loss)
    risk = dict(zip(hold["arm"], hold["risk"]))
    assert (outcomes["hold_risk"] == outcomes["arm"].map(risk)).all()
    assert len(tables["PAIRED"]) == 2 * len(c16.CONTRASTS) == 18 and set(tables["PAIRED"]["n_base"]) == {4}
    oracle = tables["ORACLE"]
    known = oracle[(oracle["diagnostic"] == c16.KNOWN_ONSET) & (oracle["sign"] == "BASE_SIGNS_AVERAGED")]
    assert len(oracle) == 81 and len(known) == 9
    np.testing.assert_allclose(known["estimate"], known["expected_nats"], rtol=0, atol=1e-9)
    assert json.loads((output / "RUN.json").read_text())["status"] == "PILOT_COMPLETE"

"""I13 repeated alarms: refractory boundary, alarm-only resets, summable budget, episodic injection and burdens."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i13 as run
from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import mean_interval
from experiments.ia_day_design import STRONG_J
from jepadrift.monitors.eprocess import first_alarm

SEED, SIZES, BIG = 7, dict(n_hold=4, n_alt=3), 50.0


@pytest.fixture(scope="module")
def world():
    """(source, CLEAN cell, whitener, ALT raw noise, ALT raw shifts) of two bases."""
    source, cell = e0.known_center_source(SEED), run.strata_cells(run.K20)["CLEAN"]
    whitener = run.fit_map(source.fit.rows).whitener
    noise, delta = run.i12.raw_noise(source, "ALT", range(2)), run.i12.raw_shifts(source, cell, range(2))
    return source, cell, whitener, noise, delta


def stream(values):
    """(1, 375) log factors that are zero except on the given one-based days."""
    increments = np.zeros((1, 375))
    for day, value in values.items():
        increments[0, day - 1] = value
    return increments


def alarm_days(increments):
    """{policy: one-based alarm days} of a single path."""
    return {policy: (np.flatnonzero(path[0]) + 1).tolist() for policy, path in run.policy_alarms(increments).items()}


def flags(days):
    """(2, 2, 375) alarm flags with the given days on the plus path of base 0 and no other alarm."""
    out = np.zeros((2, 2, 375), dtype=bool)
    out[0, 0, np.subtract(days, 1)] = True
    return out


def test_refractory_days_add_nothing_and_day_17_is_the_first_able_to_trigger():
    """Factors on alarm days +1..+16 are skipped; the factor on day +17 alone can complete a weak crossing."""
    first, second = np.log(40.0), np.log(80.0)
    blocked = {day: BIG for day in range(66, 82)}
    assert alarm_days(stream({65: first, **blocked}))[run.REPEATED] == [65]
    assert alarm_days(stream({65: first, **blocked, 82: second}))[run.REPEATED] == [65, 82]
    assert alarm_days(stream({65: first, **blocked, 82: np.nextafter(second, 0.0)}))[run.REPEATED] == [65]
    assert alarm_days(stream({64: BIG, 65: np.nextafter(first, 0.0)}))[run.REPEATED] == []
    doubling = alarm_days(np.full((1, 375), math.log(2.0)))
    assert doubling[run.FIRST_ONLY] == [69] and doubling[run.REPEATED][:3] == [70, 93, 117]
    assert alarm_days(np.full((1, 375), BIG)) == {run.FIRST_ONLY: [65], run.REPEATED: list(range(65, 376, 17))}


def test_only_an_alarm_resets_the_capital():
    """A zero factor ruins the rest of its cycle, but has no effect on a refractory day."""
    later = {day: BIG for day in range(83, 376)}
    assert alarm_days(stream({65: -np.inf, **later})) == {run.FIRST_ONLY: [], run.REPEATED: []}
    assert alarm_days(stream({65: BIG, 82: -np.inf, **later}))[run.REPEATED] == [65]
    skipped = {day: -np.inf for day in range(66, 82)}
    assert alarm_days(stream({65: BIG, **skipped, 82: np.log(80.0)})) == {run.FIRST_ONLY: [65], run.REPEATED: [65, 82]}
    with pytest.raises(ValueError):
        run.policy_alarms(np.full((1, 375), np.nan))


def test_cycle_levels_are_halved_and_their_sum_stays_below_the_total_budget():
    """The first cycle has 0.025, not 0.05, and the levels of all reachable cycles sum to less than 0.05."""
    levels = run.cycle_alpha(np.arange(1, run.MAX_CYCLES + 1))
    assert run.MAX_CYCLES == 19 and levels[0] == 0.025 and (levels[1:] == 0.5 * levels[:-1]).all()
    assert math.fsum(levels) == pytest.approx(0.05 * (1.0 - 2.0 ** -19), rel=1e-12) and math.fsum(levels) < 0.05
    assert dict(run.FIRST_ALPHA) == {run.FIRST_ONLY: 0.05, run.REPEATED: 0.025}


def test_first_only_is_the_e0_fixed_product_and_each_cycle_is_an_e0_product_from_its_start():
    """Restarting the E0 product at alarm + 17 on the shared stream reproduces every repeated alarm."""
    u = np.random.default_rng(SEED).normal(0.3, 0.6, (32, 375))
    increments = math.log(2.0) - np.logaddexp(0.0, -2.0 * u)
    alarms, parent = run.policy_alarms(increments), e0.statistics(increments)[e0.FIXED]
    index = first_alarm(parent, 20.0)
    assert (index >= 0).any() and (alarms[run.FIRST_ONLY].sum(axis=1) == (index >= 0)).all()
    np.testing.assert_array_equal(run.first_days(alarms[run.FIRST_ONLY]), np.where(index < 0, -1, index + 1))
    assert (alarms[run.REPEATED].sum(axis=1) >= 2).any()
    for path, repeated in zip(increments[:, None], alarms[run.REPEATED]):
        start, found = 65, []
        while start <= 375:
            hit = int(first_alarm(e0.start_products(path, (start,))[0], 20.0 * 2.0 ** (len(found) + 1))[0])
            if hit < 0:
                break
            found.append(hit + 1)
            start = hit + 18
        assert found == (np.flatnonzero(repeated) + 1).tolist()


def test_alarms_use_a_strictly_causal_prefix(world):
    """Replacing every row after a day, refractory or not, changes no alarm up to that day."""
    source, _, whitener, noise, delta = world
    rows = run.episodic_rows(source, noise, 4.0 * delta)
    alarms = run.evidence(whitener, rows)
    assert alarms[run.REPEATED].any() and alarms[run.FIRST_ONLY].any()
    first = int(run.first_days(alarms[run.REPEATED]).max())
    for day in (99, first, first + 8, 244):
        future = rows.copy()
        future[:, day:] = 5.0 - 2.0 * future[:, day:]
        changed = run.evidence(whitener, future)
        for policy, path in alarms.items():
            np.testing.assert_array_equal(changed[policy][:, :day], path[:, :day])


def test_raw_shift_covers_both_inclusive_episodes_with_one_sign_per_path(world):
    """Plus paths precede minus paths; days 100..163 and 245..308 move by the strong E0 shift and no other day."""
    source, cell, _, noise, delta = world
    both, signed = np.concatenate([noise, noise]), np.concatenate([delta, -delta])
    rows, day = run.episodic_rows(source, noise, delta), np.arange(1, 376)
    inside = ((day >= 100) & (day <= 163)) | ((day >= 245) & (day <= 308))
    np.testing.assert_array_equal(rows[:, ~inside], source.fit.canonical(both)[:, ~inside])
    moved = (rows * source.fit.scale - both)[:, inside]
    np.testing.assert_allclose(moved, np.broadcast_to(signed[:, None], moved.shape), rtol=0.0, atol=1e-12)
    energy = 0.5 * np.sum(delta * np.linalg.solve(source.population.sigma, delta.T).T, axis=1)
    np.testing.assert_allclose(energy, STRONG_J, rtol=1e-9)
    assert cell.j == STRONG_J and inside.sum() == 2 * run.EPISODE_DAYS


def test_prealarms_are_retained_and_kept_apart_from_episode_hits():
    """A day-99 alarm stays EARLY and in the prelude, while a later cycle can still hit each episode."""
    alt = {run.FIRST_ONLY: flags([99]), run.REPEATED: flags([99, 120, 250, 310])}
    for row in run.first_hit_rows(alt):
        assert (row["count_early"], row["plus_early"], row["count_missed"], row["count_useful"]) == (1, 1, 3, 0)
        assert row["capped_loss_estimate"] == 125.0 and row["useful_last"] == 224
    burden = {(row["policy"], row["scope"]): row for row in run.burden_rows(alt)}
    assert [burden[run.REPEATED, scope]["alarms"] for scope in run.SCOPES] == [4, 2, 2, 1, 1, 0, 1, 1]
    assert [burden[run.FIRST_ONLY, scope]["alarms"] for scope in run.SCOPES] == [1, 1, 0, 1, 0, 0, 0, 0]
    total = burden[run.REPEATED, "TOTAL"]
    assert (total["first_alarms"], total["later_alarms"], total["alarms_minus"], total["days"]) == (1, 3, 0, 311)
    episodes = {(row["policy"], row["episode"]): row for row in run.episode_rows(alt)}
    assert [row["mean_delay_given_hit"] for key, row in episodes.items() if key[0] == run.REPEATED] == [21.0, 6.0]
    assert [row["hits"] for row in episodes.values()] == [0, 0, 1, 1]
    paired = {(row["scope"], row["outcome"]): row for row in run.paired_rows(alt)}
    expected = {("TOTAL", "ALARMS"): [1.5, 0.0], ("EPISODE_1", "RECALL"): [0.5, 0.0],
                ("EPISODE_1", "CAPPED_LOSS"): [-21.5, 0.0], ("EPISODE_2", "RECALL"): [0.5, 0.0],
                ("EPISODE_2", "CAPPED_LOSS"): [-29.0, 0.0]}
    assert paired.keys() == expected.keys()
    for key, values in expected.items():
        assert paired[key]["n_base"] == 2 and paired[key].items() >= mean_interval(values).items()


def test_episode_endpoint_is_inclusive_and_hold_rows_censor_the_first_length():
    """Episode delays run 1..64 inside the interval; HOLD truncates refractory days and run lengths at day 375."""
    edge = np.zeros((4, 375), dtype=bool)
    edge[np.arange(4), [98, 99, 162, 163]] = True
    hit, loss = run.episode_endpoint(edge, "EPISODE_1")
    assert hit.tolist() == [False, True, True, False] and loss.tolist() == [64, 1, 64, 64]
    null = np.zeros((3, 375), dtype=bool)
    null[0, [64, 81]] = null[1, 369] = True
    row = run.hold_rows({run.REPEATED: null})[0]
    assert (row["any_alarm_events"], row["two_or_more_events"], row["total_alarms"]) == (2, 1, 3)
    assert (row["refractory_days_withheld"], row["first_length_censored_paths"]) == (37, 1)
    assert row["censored_first_length_estimate"] == pytest.approx((1 + 306 + 311) / 3)
    assert (row["any_alarm_bound"], row["first_threshold"]) == (0.025, 40.0)


def test_main_saves_hold_before_alt_and_writes_compact_tables(tmp_path, monkeypatch):
    """A small study writes the six declared files whose burdens and first-hit classes are complete."""
    out, draw = tmp_path / "run", run.alt_alarms

    def alt(*args):
        assert (out / "HOLD.csv").is_file() and not (out / "FIRST_HIT.csv").exists()
        return draw(*args)

    monkeypatch.setattr(run, "alt_alarms", alt)
    argv = ["--output", str(out), "--seed", str(SEED)]
    argv += ["--n-hold", str(SIZES["n_hold"]), "--n-alt", str(SIZES["n_alt"])]
    assert run.main(argv) == 0
    names = dict(HOLD=2, FIRST_HIT=2, BURDEN=16, EPISODES=4, PAIRED=5)
    assert {path.name for path in out.iterdir()} == {"DESIGN.json", *(f"{name}.csv" for name in names)}
    tables = {name: pd.read_csv(out / f"{name}.csv") for name in names}
    assert {name: len(table) for name, table in tables.items()} == names
    classes = [f"count_{label.lower()}" for label in run.i12.CLASSES]
    assert (tables["FIRST_HIT"][classes].sum(axis=1) == 6).all()
    burden = tables["BURDEN"].pivot(index="policy", columns="scope", values="alarms")
    assert (burden["TOTAL"] == burden["OFF_EPISODE"] + burden["WITHIN_EPISODE"]).all()
    assert (burden["TOTAL"] == burden[list(run.PERIODS)].sum(axis=1)).all()
    design = json.loads((out / "DESIGN.json").read_text())
    assert design["alternative"]["episodes"] == {"EPISODE_1": [100, 163], "EPISODE_2": [245, 308]}
    assert design["budget"]["any_alarm_bound"] == 0.025 and design["repeated"]["max_spent_alpha"] < 0.05
    assert design["sizes"] == SIZES and design["clock"]["onset_reset"] is False
    with pytest.raises(SystemExit):
        run.main(argv)

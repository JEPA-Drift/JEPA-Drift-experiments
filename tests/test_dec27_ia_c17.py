"""Focused tests of IA-C17: PAIR and aggregate algebra, causality, null conditioning, episode accounting and gates."""
import json
import math

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_ia_c17 as c17

SEED = 7
SMALL = ["--n-dev", "1", "--n-cal", "19", "--n-hold", "3", "--n-alt", "2"]


def draws(role, n):
    """Rows and references of the first n bases of one role."""
    return c17.draw_rows(SEED, role, range(n)), c17.draw_references(SEED, role, range(n))


def scalar_capital(x, r):
    """(375,) PAIR capital of one projection, multiplied out one day, start and sign at a time."""
    products, path = {(65 + 16 * j, sign): 1.0 for j in range(16) for sign in (1.0, -1.0)}, []
    for day in range(1, 376):
        for start, sign in products:
            if day >= start:
                products[start, sign] *= 1.0 + sign * math.tanh(0.25 * (x[day - 1] - r[day - 65]))
        path.append(math.fsum(products.values()) / 32.0)
    return np.array(path)


def synthetic_cuts():
    """99 synthetic CAL peaks per statistic and their cut records."""
    shared, private = np.random.default_rng(3).normal(size=(2, 1, 99))
    peaks = c17.aggregate(shared, private)
    return peaks, c17.cut_records(peaks)


def no_risk():
    """Placeholder HOLD risk columns for table tests."""
    return {readout: dict.fromkeys(c17.center.RATE, 0.0) for readout in c17.READOUTS}


def test_statistics_match_scalar_pair_and_aggregate_algebra():
    (rows,), references = draws("HOLD", 2)
    paths = c17.statistic_paths(rows, references)
    for b in range(2):
        shared, private = (scalar_capital(rows[b, :, axis], references[b, :, axis]) for axis in (0, 1))
        expected = {c17.SHARED_ONLY: shared, c17.JOINT_MAX: np.maximum(shared, private),
                    c17.AVERAGE: 0.5 * shared + 0.5 * private}
        for statistic, capital in expected.items():
            np.testing.assert_allclose(np.exp(paths[statistic][b]), capital, rtol=1e-9)
    assert not np.allclose(paths[c17.JOINT_MAX], paths[c17.AVERAGE])
    assert (paths[c17.JOINT_MAX] >= paths[c17.AVERAGE] - 1e-12).all()
    assert (paths[c17.AVERAGE] >= paths[c17.JOINT_MAX] - math.log(2.0) - 1e-12).all()


def test_prefix_causality_and_unopened_capital():
    (rows,), references = draws("HOLD", 3)
    before, day = c17.statistic_paths(rows, references), 150
    later_rows, later_references = rows.copy(), references.copy()
    later_rows[:, day:] += 2.0
    later_references[:, day - 64:] -= 3.0
    after = c17.statistic_paths(later_rows, later_references)
    unscored = rows.copy()
    unscored[:, :64] += 5.0
    unscored[:, :, 2:] -= 5.0
    ignored = c17.statistic_paths(unscored, references)
    for statistic, path in before.items():
        np.testing.assert_array_equal(after[statistic][:, :day], path[:, :day])
        assert not np.allclose(after[statistic][:, day:], path[:, day:])
        np.testing.assert_allclose(path[:, :64], 0.0, atol=1e-12)
        np.testing.assert_array_equal(ignored[statistic], path)


@pytest.mark.parametrize("day", [66, 81, 140])
def test_same_day_swap_gives_conditional_mean_one_except_for_the_maximum(day):
    (rows,), references = draws("HOLD", 8)
    swapped_rows, swapped_references = rows.copy(), references.copy()
    swapped_rows[:, day - 1], swapped_references[:, day - 65] = references[:, day - 65], rows[:, day - 1]
    paths = [c17.statistic_paths(*pair) for pair in ((rows, references), (swapped_rows, swapped_references))]
    for statistic in c17.STATISTICS:
        mean = 0.5 * sum(np.exp(path[statistic][:, day - 1]) for path in paths)
        previous = np.exp(paths[0][statistic][:, day - 2])
        if statistic == c17.JOINT_MAX:
            assert (mean >= previous - 1e-10).all()
            assert day != 66 or (mean - previous).max() > 1e-4
        else:
            np.testing.assert_allclose(mean, previous, rtol=1e-10)


def test_cutoffs_are_nested_and_the_joint_maximum_has_one_cutoff():
    peaks, cuts = synthetic_cuts()
    shared, joint = cuts[c17.SHARED_ONLY], cuts[c17.JOINT_MAX]
    assert joint["cutoff"] == np.sort(peaks[c17.JOINT_MAX][0])[94]
    assert joint["cutoff"] >= shared["cutoff"] and joint["rank_k"] == shared["rank_k"] == 95
    assert joint["cal_events"] == shared["cal_events"] == 4
    (cost,) = c17.search_cost_rows(peaks, cuts)
    assert cost["log_cutoff_increase"] >= 0.0
    assert cost["cal_events_joint_max_at_shared_only_cutoff"] >= 4 >= cost["cal_events_shared_only_at_joint_max_cutoff"]


def test_empirical_hits_are_strict_and_the_analytic_hit_is_inclusive():
    level = float(np.log(20.0))
    path = np.zeros((1, 375))
    path[0, 69], path[0, 79] = level, 4.0
    cuts = {statistic: dict(cutoff=level) for statistic in c17.STATISTICS}
    days = c17.reader(cuts)(dict.fromkeys(c17.STATISTICS, path))
    assert days.pop(c17.AVERAGE_ANALYTIC).tolist() == [70]
    assert all(values.tolist() == [80] for values in days.values())


def test_step_is_paired_and_confined_to_its_axis_and_episode():
    rows, references = draws("ALT", 2)
    noise = c17.generator(SEED, "ALT", "OBSERVATION", 0).standard_normal((375, 20))
    for path, (target, sign) in zip(rows, c17.CELLS["ALT"]):
        step = np.zeros((375, 20))
        step[125:189, c17.AXES[target]] = 0.75 if sign == "PLUS" else -0.75
        np.testing.assert_array_equal(path[0], noise + step)
    shared = [c17.statistic_paths(path, references)[c17.SHARED_ONLY] for path in rows]
    np.testing.assert_array_equal(shared[2], shared[3])
    assert not np.allclose(shared[0], shared[1])
    assert not np.allclose(references[0], draws("HOLD", 1)[1][0])


def test_cohort_values_do_not_depend_on_batching():
    many, _ = c17.cohort(SEED, "HOLD", 18, c17.maxima)
    few, _ = c17.cohort(SEED, "HOLD", 3, c17.maxima)
    for statistic in c17.STATISTICS:
        np.testing.assert_allclose(many[statistic][:, :3], few[statistic], rtol=1e-12)


def test_first_hits_are_useful_only_before_the_offset():
    days = np.array([-1, 65, 125, 126, 189, 190, 250, 375])
    category, loss = c17.episode_endpoint(days)
    assert category.tolist() == [
        "NONE", "PRE_ONSET", "PRE_ONSET", "USEFUL", "USEFUL", "LATE", "LATE", "LATE"]
    assert loss.tolist() == [64, 64, 64, 1, 64, 64, 64, 64]


def test_signed_and_pooled_denominators():
    days = np.array([[130, 70, -1], [189, 70, 190], [-1, 70, 126], [200, 70, -1]])
    table = pd.DataFrame(c17.outcome_rows(synthetic_cuts()[1], dict.fromkeys(c17.READOUTS, days), no_risk()))
    table = table[table["readout"] == c17.JOINT_MAX].set_index(["target", "sign"])
    counts = table[["n_paths", "count_early", "count_useful", "count_late", "count_absent", "prealarm_bases"]]
    assert counts.loc[("SHARED", "PLUS")].tolist() == [3, 1, 1, 0, 1, 1]
    assert counts.loc[("SHARED", "MINUS")].tolist() == [3, 1, 1, 1, 0, 1]
    assert counts.loc[("SHARED", "BOTH")].tolist() == [6, 2, 2, 1, 1, 1]
    assert counts.loc[("PRIVATE", "BOTH")].tolist() == [6, 2, 1, 1, 2, 1]
    assert table.loc[("SHARED", "BOTH"), "capped_days_estimate"] == pytest.approx(325 / 6)


def test_nested_contrasts_decompose_the_joint_minus_shared_difference():
    rng = np.random.default_rng(5)
    hits = {readout: rng.choice([-1, 70, 126, 160, 189, 190, 300], size=(4, 12)) for readout in c17.READOUTS}
    table = pd.DataFrame(c17.paired_rows("ALT", hits, no_risk()))
    wide = table.pivot(index=["target", "sign", "outcome"], columns="contrast", values="estimate")
    raised, added = (wide[f"NESTED_{name}"] for name in (
        "CUTOFF_INCREASE_ON_SHARED_CHANNEL", "PRIVATE_SEARCH_AT_JOINT_CUTOFF"))
    assert len(wide) == 18
    np.testing.assert_allclose(raised + added, -wide["SHARED_ONLY_MINUS_JOINT_MAX"], atol=1e-12)


def test_pilot_needs_the_reviewed_dev_fingerprint_and_saves_hold_before_alt(tmp_path, monkeypatch):
    dev, output = tmp_path / "dev", tmp_path / "pilot"
    assert c17.main(["--output", str(dev), *SMALL]) == 0
    assert {path.name for path in dev.iterdir()} == {"DESIGN.json", "PROFILE.csv", "SEAL.json"}
    assert pd.read_csv(dev / "PROFILE.csv")["workload"].tolist() == ["CAL", "HOLD", "ALT"]
    budget = json.loads((dev / "DESIGN.json").read_text())["references"]
    assert budget["total_distinct_vectors"] == 26 * 311
    fingerprint = c17.c11.digest((dev / "SEAL.json").read_bytes())
    seen, draw = [], c17.draw_rows

    def guarded(seed, role, bases):
        seen.append((role, {path.stem for path in output.glob("*.csv")}))
        return draw(seed, role, bases)

    monkeypatch.setattr(c17, "draw_rows", guarded)

    def pilot(target, digest, ceiling):
        return c17.main(["--output", str(target), *SMALL, "--dev-profile", str(dev), "--dev-fingerprint", digest,
                         "--max-seconds", ceiling])

    with pytest.raises(SystemExit):
        pilot(output, "0" * 64, "1e6")
    with pytest.raises(SystemExit):
        c17.main(["--output", str(output), *SMALL, "--dev-profile", str(dev), "--max-seconds", "1e6"])
    assert pilot(tmp_path / "over", fingerprint, "1e-9") == 1
    assert not seen and not output.exists()
    assert pilot(output, fingerprint, "1e6") == 0
    assert [role for role, _ in seen] == ["CAL", "CAL", "HOLD", "ALT"]
    assert "CALIBRATION" in seen[2][1] and "HOLD" not in seen[2][1]
    assert {"HOLD", "HOLD_PAIRED", "HOLD_FIRST_HITS"} <= seen[3][1]
    outcomes = pd.read_csv(output / "OUTCOMES.csv")
    classes = ["count_early", "count_useful", "count_late", "count_absent"]
    assert len(outcomes) == 36 and (outcomes[classes].sum(axis=1) == outcomes["n_paths"]).all()

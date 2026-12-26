"""IA-SCHUR: causal rolling estimates, a frozen center, schedule starts, common targets, cutoffs and role order."""
import json
from itertools import combinations, product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i15 as i15
from experiments import dec26_ia_schur as run
from experiments import ia_day_joint as joint
from experiments.ia_day_design import K20, STREAMS, Observed, daily_j, realize, root_seed
from jepadrift.stats.covariance import ledoit_wolf

SEED, BASES, COUNTS = 7, range(2), dict(n_cal=40, n_hold=4, n_alt=4)
FLAGS = [text for name, n in COUNTS.items() for text in (f"--{name.replace('_', '-')}", str(n))]
CLASSES = ["count_early", "count_useful", "count_late", "count_absent"]


@pytest.fixture(scope="module")
def source():
    """Population and clean FIT of the test seed."""
    return run.make_source(SEED, K20)


@pytest.fixture(scope="module")
def operators(source):
    """Frozen maps of that FIT."""
    return run.fit_operators(source.fit)


def centered_rows(days):
    """Two random five-axis paths with a correlated market axis, about their own day-64 mean."""
    rows = np.random.default_rng(3).standard_normal((2, days, 5))
    rows[..., 0] += rows[..., 1:].sum(axis=-1)
    return rows - rows[:, :64].mean(axis=1, keepdims=True)


def recorded(arguments):
    """(exit status, distinct draws and saves in order) of one command-line run with a one-batch probe."""
    events, write = [], run.save_fair_csv

    def draw(source, cell, role, bases):
        events.append(role)
        return realize(source, cell, role, bases)

    def save(table, path):
        events.append(f"{path.stem} SAVED")
        write(table, path)

    with pytest.MonkeyPatch.context() as patch:
        for module in (run, joint):
            patch.setattr(module, "realize", draw)
        patch.setattr(run, "save_fair_csv", save)
        patch.setattr(run, "PROBE_BATCHES", 1)
        status = run.main(arguments)
    return status, list(dict.fromkeys(events))


def test_each_day_reads_exactly_its_64_earlier_rows():
    """Windows equal the shared estimator, day 65 equals the I15 prefix fit, and one row moves its next 64 days."""
    rows = centered_rows(150)
    rolling, prefix = run.fit_rolling(rows), i15.fit_prefix(rows)
    for day in (65, 100, 150):
        expected = np.stack([ledoit_wolf(path[day - 65:day - 1])[0] for path in rows])
        windows = np.stack([run.window_covariances(path)[day - 65] for path in rows])
        np.testing.assert_allclose(windows, expected, atol=1e-12)
        beta, _, conditional = i15.schur(expected)
        np.testing.assert_allclose(rolling.beta[:, day - 65], beta, atol=1e-10)
        np.testing.assert_allclose(rolling.conditional[:, day - 65], conditional, atol=1e-10)
    np.testing.assert_allclose(rolling.beta[:, 0], prefix.beta, atol=1e-10)
    np.testing.assert_allclose(rolling.conditional[:, 0], prefix.conditional, atol=1e-10)
    changed = rows.copy()
    changed[:, 79] += 5.0
    gap = np.abs(run.fit_rolling(changed).beta - rolling.beta).max(axis=(0, 2))
    np.testing.assert_array_equal(np.flatnonzero(gap > 1e-9) + 65, np.arange(81, 145))


def test_the_scoring_center_stays_at_day_64():
    """A market shift that fills the whole covariance window still reaches the score in full."""
    rows = centered_rows(200)
    shifted = rows.copy()
    shifted[:, 99:, 0] += 3.0
    before, after = (run.fit_rolling(item) for item in (rows, shifted))
    change = run.rolling_market(shifted, after) - run.rolling_market(rows, before)
    np.testing.assert_allclose(after.conditional[:, 99:], before.conditional[:, 99:])
    np.testing.assert_allclose(change[:, 163:, 0], 3.0 / np.sqrt(before.conditional[:, 99:]))
    assert not change[:, :99].any() and not run.rolling_market(rows, before)[:, :64].any()


def test_schedules_share_noise_and_support_and_differ_in_their_start(source):
    """Each step doubles one keyed quarter from its own day, and the rows before it equal the CLEAN rows."""
    drawn = {name: realize(source, cell, "HOLD", BASES) for name, cell in run.strata_cells().items()}
    clean, support = drawn[run.CLEAN][0].rows, drawn[run.START][1].nuisance_support
    assert (drawn[run.CLEAN][1].scale == 1.0).all() and (support.sum(axis=1) == K20 // 4).all()
    for name, start in ((run.START, 1), (run.BEFORE, 96), (run.AFTER, 158)):
        observed, truth = drawn[name]
        expected = np.ones_like(truth.scale)
        expected[:, start - 1:] += support[:, None]
        np.testing.assert_array_equal(truth.scale, expected)
        np.testing.assert_array_equal(observed.rows[:, :start - 1], clean[:, :start - 1])
        assert (observed.rows[:, start - 1:] != clean[:, start - 1:]).any(axis=(1, 2)).all()


def test_roles_and_seeds_have_separate_streams(source):
    """No two roles share a row before the shift, and no key root repeats across roles, streams or the I15 seed."""
    cell = run.strata_cells()[run.CLEAN]
    rows = [realize(source, cell, role, BASES)[0].rows[:2, :125] for role in (run.PROBE, *run.COHORTS)]
    for one, two in combinations(rows, 2):
        assert not np.isclose(one, two).all(axis=-1).any()
    keys = product((run.SEED, i15.SEED), run.KEY_ROLES, STREAMS)
    assert len({root_seed(seed, K20, role, stream) for seed, role, stream in keys}) == 48


def test_targets_are_common_raw_shifts_with_piecewise_information(source, operators):
    """The mixture keeps the clean J, schedules share every raw shift, and path sums follow the day-158 change."""
    cells, A = run.strata_cells(), operators.fitted["G0"].whitener / source.fit.scale
    shifts = run.target_shifts(source, cells[run.CLEAN], "ALT", BASES)
    market, residual, mixed = (shifts[target] for target in run.TARGETS)
    np.testing.assert_allclose(mixed, (market + residual) / np.sqrt(2.0))
    for name, cell in cells.items():
        observed, truth = realize(source, cell, "ALT", BASES)
        quiet, _ = run.unshifted_rows(source, cell, "ALT", BASES)
        np.testing.assert_array_equal(truth.delta, residual)
        expected = joint.market_paths(source, cell, observed, truth)[0].rows
        np.testing.assert_allclose(run.signed_paths(source, quiet, market).rows, expected, atol=1e-12)
        pieces = run.true_pieces(A, source.population.sigma, truth.scale)
        edges = [(0, 32), (32, 125)] if name == run.AFTER else [(0, 125)]
        assert [(days.start, days.stop) for days, _ in pieces] == edges
        for delta in shifts.values():
            terms = run.chain_rule(delta @ A.T, pieces)
            path_j = daily_j(source.population, delta, truth.scale)[:, 125:250].sum(axis=1)
            split = terms["path_j_residual"] + terms["path_j_market_given_residual"]
            np.testing.assert_allclose(terms["path_j_full"], path_j)
            np.testing.assert_allclose(split, path_j)
            if name == run.CLEAN:
                np.testing.assert_allclose(path_j, 125 * run.STRONG_J)
    with pytest.raises(ValueError, match="orthogonal"):
        run.check_pair(source.population.sigma, market, mixed, run.STRONG_J)


def test_a_projected_shift_can_cancel_against_its_residual_part():
    """M - R' beta of a (1, 1) shift is zero at beta 1 and two at beta -1, with J read under each true piece."""
    shift, conditional = np.array([[1.0, 1.0]]), np.full((1, 125), 4.0)
    beta = np.concatenate([np.ones((1, 50, 1)), -np.ones((1, 75, 1))], axis=1)
    pieces = [(slice(0, 50), np.eye(2)[None]), (slice(50, 125), 4.0 * np.eye(2)[None])]
    expected = dict(
        path_j=18.75, mean_abs_projected_shift=1.2, mean_abs_standardized_shift=0.6, uncancelled_share=0.6)
    terms = run.direction_terms(shift, beta, conditional, pieces)
    assert {name: values[0] for name, values in terms.items()} == pytest.approx(expected)


def test_rolling_diagnostics_compare_shifted_and_unshifted_histories(source, operators):
    """Deployed J stays below the full J, ALT shifts move the rolling direction, and null rows leave it unchanged."""
    (_, terms), (_, null) = (
        run.alt_cohort(source, operators, run.strata_cells(), role, 2, run.maxima, []) for role in ("ALT", run.PROBE))
    for target, stratum in product(run.TARGETS, run.STRATA):
        full = terms[target, stratum, run.TRUTH_VIEW]["path_j_full"]
        for view in (run.FIXED_VIEW, run.SHIFTED_VIEW, run.UNSHIFTED_VIEW):
            group = terms[target, stratum, view]
            assert (group["path_j"] <= full * (1.0 + 1e-9)).all()
            assert (np.abs(group["uncancelled_share"] - 0.5) <= 0.5 + 1e-12).all()
        assert np.abs(terms[target, stratum, run.CHANGE_VIEW]["path_j"]).max() > 1e-6
        for values in null[target, stratum, run.CHANGE_VIEW].values():
            np.testing.assert_allclose(values, 0.0, atol=1e-9)


def test_arms_keep_the_i15_paths_and_banks_share_one_residual(source, operators):
    """Shared arms equal I15, each joint bank adds one market path, and no arm reads a later row."""
    observed, _ = realize(source, run.strata_cells()[run.BEFORE], "HOLD", BASES)
    paths, fixed, rolling = run.arm_paths(operators, observed, "HOLD", [])
    frozen, _ = i15.arm_paths(operators, observed)
    assert tuple(paths) == tuple(run.ARMS)
    for arm, other in (("MARKET_MARGINAL", "MARKET_MARGINAL"), ("MARKET_CONDITIONAL_FIXED", "MARKET_CONDITIONAL"),
                       ("BANK_MARGINAL", "BANK_MARGINAL")):
        np.testing.assert_array_equal(paths[arm], frozen[other])
    for name in ("FIXED", "ROLLING"):
        joint_path = np.maximum(paths["BANK_MARGINAL"], paths[f"MARKET_CONDITIONAL_{name}"])
        np.testing.assert_array_equal(paths[f"BANK_JOINT_{name}"], joint_path)
    np.testing.assert_allclose(rolling.beta[:, 0], fixed.beta, atol=1e-10)
    rows = observed.rows.copy()
    rows[:, 200:] = 3.0 - 2.0 * rows[:, 200:]
    after, _, _ = run.arm_paths(operators, Observed(rows, observed.fit), "HOLD", [])
    for arm, path in paths.items():
        assert not path[:, :64].any()
        np.testing.assert_allclose(after[arm][:, :200], path[:, :200], atol=1e-10)
        assert np.abs(after[arm][:, 200:] - path[:, 200:]).max() > 1e-3


def test_each_arm_has_one_strict_cutoff_over_the_four_schedules():
    """The largest schedule order statistic binds at both levels, and a tie with it is not an alarm."""
    rng = np.random.default_rng(5)
    cal = {key: 1.0 + rng.random(40) for key in product(run.STRATA, run.ARMS)}
    cuts = run.study_cuts(cal)
    assert tuple(cuts) == tuple(run.ARMS)
    for arm, records in cuts.items():
        assert [record["nominal_alpha"] for record in records] == [0.025, 0.05]
        for record, rank in zip(records, (40, 39)):
            cutoff = max(np.sort(cal[stratum, arm])[rank - 1] for stratum in run.STRATA)
            assert (record["rank_k"], record["cutoff"]) == (rank, cutoff)
            path = np.zeros((2, run.LENGTH))
            path[:, 129] = cutoff, np.nextafter(cutoff, np.inf)
            assert run.first_hits(path, [record])[0].tolist() == [-1, 130]


@pytest.mark.parametrize("extra, status, gate", [
    (["--profile-only"], 0, run.NO_CEILING), (["--max-seconds", "1e-9"], 1, run.OVER)])
def test_the_gate_draws_and_writes_no_final_role(tmp_path, extra, status, gate):
    """A profile-only or over-ceiling run draws DEV_NULL alone and leaves only the plan and the profile."""
    root = tmp_path / "gate"
    assert recorded(["--out-root", str(root), *extra]) == (status, ["DEV_NULL", "PROFILE SAVED"])
    assert {path.name for path in root.iterdir()} == {"DESIGN.json", "PROFILE.csv"}
    profile = pd.read_csv(root / "PROFILE.csv", float_precision="round_trip").set_index("workload")
    assert profile["planned_batches"].to_dict() == dict(NULL_ROLE_BATCH=384, ALT_ROLE_BATCH=32)
    assert profile["planned_scored_paths"].to_dict() == dict(NULL_ROLE_BATCH=24576, ALT_ROLE_BATCH=6144)
    assert set(profile["gate"]) == {gate} and set(profile["probe_role"]) == {run.PROBE}
    assert (profile["conditional_rolling_seconds_per_batch"] > 0.0).all()
    assert (profile["alt_unshifted_rolling_seconds_per_batch"] > 0.0).tolist() == [False, True]


@pytest.mark.parametrize("extra", [[], ["--max-seconds", "0"], ["--profile-only", "--seed", str(i15.SEED)]])
def test_a_run_without_a_ceiling_or_a_fresh_seed_is_refused(tmp_path, extra):
    """A full run without a positive ceiling, or any run on the I15 seed, ends before a directory is made."""
    root = tmp_path / "refused"
    with pytest.raises(SystemExit):
        run.main(["--out-root", str(root), *extra])
    assert not root.exists()


def test_a_small_study_orders_its_roles_and_keeps_risk_beside_power(tmp_path):
    """Cutoffs precede HOLD and HOLD risk precedes ALT, with actual counts, one cutoff per arm and paired risks."""
    arguments = ["--out-root", str(tmp_path / "full"), *FLAGS, "--max-seconds", "1e6"]
    status, events = recorded(arguments)
    assert status == 0 and events == [
        "DEV_NULL", "PROFILE SAVED", "CAL", "CALIBRATION SAVED", "HOLD", "HOLD SAVED", "ALT", "INFORMATION SAVED",
        "OUTCOMES SAVED", "PAIRED SAVED"]
    paths = (tmp_path / "full").glob("*.csv")
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in paths}
    assert {name: len(table) for name, table in tables.items()} == dict(
        PROFILE=2, CALIBRATION=12, HOLD=48, INFORMATION=252, OUTCOMES=144, PAIRED=320)
    cal, hold, power, paired = (tables[name] for name in ("CALIBRATION", "HOLD", "OUTCOMES", "PAIRED"))
    assert (cal["cutoff"] == cal[[f"cutoff_{name.lower()}" for name in run.STRATA]].max(axis=1)).all()
    for table, count in zip((cal, hold, power), COUNTS.values()):
        shared = table.merge(cal, on=["arm", "nominal_alpha"], suffixes=("", "_cal"))
        assert len(shared) == len(table) and (shared["cutoff"] == shared["cutoff_cal"]).all()
        assert (table["planned_bases"] == count).all() and (table["actual_bases"] == count).all()
    assert (hold[CLASSES].sum(axis=1) == 4).all() and (power[CLASSES].sum(axis=1) == 8).all()
    matched = power.merge(hold, on=["arm", "nominal_alpha", "stratum"], suffixes=("", "_null"))
    assert len(matched) == 144 and (matched["hold_risk"] == matched["risk"]).all()
    null = paired[paired["cohort"] == "HOLD_FINAL"]
    np.testing.assert_allclose(null["estimate"], null["arm_hold_risk"] - null["reference_hold_risk"], atol=1e-12)
    assert dict(zip(paired["contrast"], zip(paired["arm"], paired["reference_arm"]))) == dict(run.CONTRASTS)
    record = json.loads((tmp_path / "full" / "DESIGN.json").read_text(encoding="utf-8"))
    assert record["seed"] == run.SEED == 2026122621 and record["keys"]["all_roots_distinct"]
    assert record["sizes"] == COUNTS and record["design_profile"] == "CUSTOM"
    with pytest.raises(SystemExit):
        run.main(arguments)

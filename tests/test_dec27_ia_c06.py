"""IA-C06: day-80/81 boundary, lagged causal windows, shared components, signed pairs and an isolated diagnostic."""
import json
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_schur as schur
from experiments import dec27_ia_c05 as c05
from experiments import dec27_ia_c06 as run
from experiments import ia_day_joint as joint
from experiments.ia_day_design import K20, Observed, realize
from jepadrift.stats.covariance import ledoit_wolf

SEED, BASES, COUNTS = 7, range(2), dict(n_cal=40, n_hold=4, n_alt=4)
FLAGS = [text for name, n in COUNTS.items() for text in (f"--{name.replace('_', '-')}", str(n))]


@pytest.fixture(scope="module")
def source():
    """Population and clean FIT of the test seed."""
    return run.make_source(SEED, K20)


@pytest.fixture(scope="module")
def operators(source):
    """Frozen maps of that FIT."""
    return run.fit_operators(source.fit)


@pytest.fixture(scope="module")
def planted(source, operators):
    """CLEAN null rows whose market coordinate also carries four times the first residual coordinate."""
    rows = realize(source, run.study_cells()["CLEAN"], run.PROBE_NULL, BASES)[0].rows
    market = np.linalg.solve(operators.fitted["G0"].whitener, np.eye(K20)[0])
    residual = run.INPUTS["RAW"](operators, rows)[..., 1:2]
    return Observed(rows + 4.0 * residual * market, source.fit)


def coefficient_rows():
    """(2, 160, 5) rows whose market coefficient on the first residual axis is 2 through day 100 and -2 later."""
    rows = np.random.default_rng(11).standard_normal((2, 160, 5))
    slope = np.where(np.arange(1, 161) <= 100, 2.0, -2.0)
    rows[..., 0] = 0.5 * rows[..., 0] + slope * rows[..., 1]
    return rows


def fits(rows):
    """(PrefixFit, RollingFit, lagged RollingFit) of plain rows."""
    fixed = schur.fit_prefix(rows)
    rolling = schur.fit_rolling(rows - fixed.mean[:, None])
    return fixed, rolling, run.lag_fit(fixed, rolling)


def direct(rows, first, last):
    """(beta, conditional) of ledoit_wolf on one-based days first..last of each path."""
    beta, _, conditional = schur.schur(np.stack([ledoit_wolf(path[first - 1:last])[0] for path in rows]))
    return beta, conditional


def moved(one, two):
    """Largest absolute difference of two arrays."""
    return np.abs(one - two).max()


def random_maxima():
    """{(schedule, bank): 40 distinct CAL maxima between one and two}."""
    rng = np.random.default_rng(5)
    return {key: 1.0 + rng.random(40) for key in product(run.STRATA, run.BANKS)}


def recorded(arguments):
    """(exit status, distinct role draws and saves in order) of one command-line run."""
    events, write = [], run.save_fair_csv

    def draw(source, cell, role, bases):
        events.append(role)
        return realize(source, cell, role, bases)

    def save(table, path):
        events.append(f"{path.stem} SAVED")
        write(table, path)

    with pytest.MonkeyPatch.context() as patch:
        for module in (schur, joint):
            patch.setattr(module, "realize", draw)
        patch.setattr(run, "save_fair_csv", save)
        status = run.main(arguments)
    return status, list(dict.fromkeys(events))


def test_days_65_to_80_hold_the_fixed_state_and_day_81_reads_rows_1_to_64():
    """The fallback is the fixed state bit for bit, day 81 refits the same rows and day 82 moves one row on."""
    rows = coefficient_rows()
    fixed, rolling, lagged = fits(rows)
    assert run.FIRST_OWN_DAY[run.LAGGED] == 81 and lagged.beta.shape == rolling.beta.shape == (2, 96, 4)
    for held, state in ((fixed.beta, lagged.beta), (fixed.conditional, lagged.conditional)):
        np.testing.assert_array_equal(state[:, :16], np.repeat(held[:, None], 16, axis=1))
        np.testing.assert_allclose(state[:, 16], held, atol=1e-10)
        assert moved(state[:, 17], held) > 1e-4
    for index, (first, last) in ((16, (1, 64)), (17, (2, 65))):
        for state, expected in zip((lagged.beta, lagged.conditional), direct(rows, first, last)):
            np.testing.assert_allclose(state[:, index], expected, atol=1e-10)


def test_each_lagged_state_reads_days_t_minus_80_to_t_minus_17():
    """A changing nonzero coefficient separates the declared window from its neighbours and from the rolling one."""
    rows = coefficient_rows()
    _, rolling, lagged = fits(rows)
    for day in (81, 82, 117, 118, 143, 160):
        beta, conditional = direct(rows, day - 80, day - 17)
        np.testing.assert_allclose(lagged.beta[:, day - 65], beta, atol=1e-10)
        np.testing.assert_allclose(lagged.conditional[:, day - 65], conditional, atol=1e-10)
        assert moved(direct(rows, day - 79, day - 16)[0], beta) > 1e-4
    assert (lagged.beta[:, 118 - 65, 0] > 1.0).all()
    assert (rolling.beta[:, 160 - 65, 0] < lagged.beta[:, 160 - 65, 0]).all()


def test_gap_prediction_and_future_rows_never_enter_the_lagged_state():
    """Replacing days 102..160 spares the day-118 state, while day 101 or the next day's state moves visibly."""
    rows = coefficient_rows()
    late, newest, current = rows.copy(), rows.copy(), rows.copy()
    late[:, 101:] = 3.0 - 2.0 * rows[:, 101:]
    newest[:, 100] = 3.0 - 2.0 * rows[:, 100]
    current[:, 117] = 3.0 - 2.0 * rows[:, 117]
    (_, rolling, base), (_, leaking, after), (_, _, entered) = map(fits, (rows, late, newest))
    for name in ("beta", "conditional"):
        before = getattr(base, name)
        np.testing.assert_allclose(getattr(after, name)[:, :54], before[:, :54], atol=1e-10)
        np.testing.assert_allclose(getattr(entered, name)[:, :53], before[:, :53], atol=1e-10)
        assert moved(getattr(after, name)[:, 54], before[:, 54]) > 1e-4
        assert moved(getattr(entered, name)[:, 53], before[:, 53]) > 1e-4
    assert moved(leaking.beta[:, 53], rolling.beta[:, 53]) > 1e-2
    scores = [schur.rolling_market(item - item[:, :64].mean(axis=1, keepdims=True), fits(item)[2])[:, 117, 0]
              for item in (rows, current)]
    assert moved(*scores) > 1e-3


def test_historical_banks_are_unchanged_and_the_lagged_bank_swaps_one_member(operators, planted):
    """On one cohort the old banks equal SCHUR, and the new one is its marginal, lagged and residual maximum."""
    paths, fixed, states = run.bank_paths(operators, planted, run.PROBE_NULL)
    old = schur.arm_paths(operators, planted, run.PROBE_NULL, [])[0]
    for bank in c05.BANKS:
        np.testing.assert_allclose(paths[bank], old[bank], atol=1e-10)
    rows = run.INPUTS["RAW"](operators, planted.rows)
    marginal = schur.pc1_pair(schur.market_coordinates(rows, fixed)["MARGINAL"])
    residual = schur.member_paths(operators, planted, run.PROBE_NULL, [], members=(schur.RESIDUAL,))[schur.RESIDUAL]
    centered, lagged = rows - rows[:, :64].mean(axis=1, keepdims=True), states[run.LAGGED]
    conditional = schur.pc1_pair(schur.rolling_market(centered, lagged))
    expected = np.maximum.reduce([marginal, conditional, residual])
    np.testing.assert_allclose(paths[run.BANK_LAGGED], expected, atol=1e-10)
    np.testing.assert_allclose(paths["BANK_MARGINAL"], np.maximum(marginal, residual), atol=1e-10)
    assert tuple(paths) == run.BANKS and np.abs(lagged.beta[..., 0]).mean() > 1.0
    assert moved(conditional, old["MARKET_CONDITIONAL_ROLLING"]) > 1e-3


def test_every_bank_prefix_is_causal_and_the_lag_delays_new_rows(operators, planted):
    """Rows replaced from day 127 spare all scores to day 126, rolling states to day 127 and lagged ones to day 143."""
    rows = planted.rows.copy()
    rows[:, 126:] = 3.0 - 2.0 * rows[:, 126:]
    (before, _, old), (after, _, new) = (
        run.bank_paths(operators, item, run.PROBE_NULL) for item in (planted, Observed(rows, planted.fit)))
    for bank in run.BANKS:
        np.testing.assert_allclose(after[bank][:, :126], before[bank][:, :126], atol=1e-10)
        assert moved(after[bank][:, 126:], before[bank][:, 126:]) > 1e-3
    for policy, kept in ((run.ROLLING, 63), (run.LAGGED, 79)):
        np.testing.assert_allclose(new[policy].beta[:, :kept], old[policy].beta[:, :kept], atol=1e-10)
        assert moved(new[policy].beta[:, kept], old[policy].beta[:, kept]) > 1e-4


def test_each_complete_bank_takes_its_largest_schedule_cutoff_and_equality_is_no_alarm():
    """Cutoffs are order statistics 40 and 39 of 40 maximised over three schedules, with every tie named."""
    cal = random_maxima()
    for bank in run.BANKS:
        cal["START", bank] = cal["START", bank] + 5.0
        cal[run.SYNCHRONOUS, bank] = cal["START", bank].copy()
    cuts = run.bank_cuts(cal)
    for bank, (m, rank) in product(run.BANKS, enumerate((40, 39))):
        expected = max(np.sort(cal[stratum, bank])[rank - 1] for stratum in run.STRATA)
        assert (cuts[bank][m]["nominal_alpha"], cuts[bank][m]["cutoff"]) == (run.LEVEL_ORDER[m], expected)
    table = pd.DataFrame(run.cal_rows(cuts, cal, COUNTS))
    assert len(table) == 8 and set(table["nominal_alpha"]) == {0.025, 0.05}
    assert set(table["binding_schedules"]) == {"START+SYNCHRONOUS126"} and table["binding_tie"].all()
    path, cutoff = np.zeros((2, schur.LENGTH)), cuts[run.BANK_LAGGED][0]["cutoff"]
    path[:, 129] = cutoff, np.nextafter(cutoff, np.inf)
    assert run.reader(cuts)(run.BANK_LAGGED, path)[0].tolist() == [-1, 130]


def test_signs_are_averaged_per_base_and_each_contrast_keeps_its_risk_difference():
    """Known signed days give exact classes, spreadless base contrasts and the observed HOLD difference beside them."""
    signs = dict(zip(run.BANKS, ((100, 130), (130, -1), (130, 140), (130, 100))))
    alarms = dict(zip(run.BANKS, ([-1, -1, -1, 100],) * 3 + ([100, -1, -1, 100],)))
    cuts = run.bank_cuts(random_maxima())
    hold = {(stratum, bank): np.tile(alarms[bank], (2, 1)) for stratum, bank in product(run.STRATA, run.BANKS)}
    hits = {key: np.tile(np.array(signs[key[2]])[None, :, None], (2, 1, 4))
            for key in product(run.TARGETS, run.STRATA, run.BANKS)}
    risk = run.hold_rows(cuts, hold, COUNTS)
    power = run.outcome_rows(cuts, hits, risk, COUNTS)
    paired = pd.DataFrame(run.paired_rows(hold, hits, risk, power, COUNTS))
    assert (len(risk), len(power), len(paired)) == (24, 48, 252)
    for row in (row for row in power if row["arm"] == run.BANK_LAGGED):
        assert (row["plus_count_useful"], row["minus_count_early"], row["count_early"]) == (4, 4, 4)
        assert (row["plus_mean_capped_loss"], row["minus_mean_capped_loss"]) == (5.0, schur.LOSS_CAP)
    change = paired[paired["contrast"] == "BANK_LAG16_MINUS_ROLLING"]
    early = change[change["outcome"] == schur.PREALARM]
    assert len(change) == 42 and len(early) == 12 and (early["n_nonzero"] == 4).all()
    np.testing.assert_allclose(early[["estimate", "lower", "upper"]], 0.5)
    np.testing.assert_allclose(change["hold_risk_difference"], 0.25)
    np.testing.assert_allclose(change["arm_hold_risk"] - change["reference_hold_risk"], 0.25)
    assert set(change["hold_alarms_arm_only"]) == {1} and set(change["hold_alarms_reference_only"]) == {0}


def test_coefficient_error_averages_daily_norms_against_the_current_regression():
    """Two true regressions over two and three days give the exact day mean of a constant fitted coefficient."""
    early = np.array([[4.0, 1.0, 0.0], [1.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    late = np.array([[9.0, 0.0, 2.0], [0.0, 1.0, 0.0], [2.0, 0.0, 1.0]])
    pieces = [(slice(0, 2), early[None]), (slice(2, 5), late[None])]
    error = run.coefficient_error(np.tile([1.0, 0.0], (1, 5, 1)), pieces)
    np.testing.assert_allclose(error, 3.0 * np.sqrt(5.0) / 5.0)


def test_the_truth_diagnostic_and_the_scores_never_touch(source, operators, monkeypatch):
    """Scores run without the truth functions, and the diagnostic runs without the scorers, readers or cutoffs."""
    study = source, operators, run.study_cells()
    hits = run.alt_hits(*study, run.PROBE_ALT, 2, run.maxima)

    def forbidden(*args, **kwargs):
        raise AssertionError("the diagnostic and the scores must stay apart")

    with monkeypatch.context() as patch:
        for name in ("alt_information", "information_terms", "true_pieces", "coefficient_error", "conditional_fits"):
            patch.setattr(run, name, forbidden)
        again = run.alt_hits(*study, run.PROBE_ALT, 2, run.maxima)
    assert set(hits) == set(product(run.TARGETS, run.STRATA, run.BANKS))
    for key, values in hits.items():
        np.testing.assert_allclose(again[key], values, atol=1e-10)
    with monkeypatch.context() as patch:
        for name in ("bank_paths", "schur_paths", "rolling_market", "pc1_pair", "first_hits", "reader"):
            patch.setattr(run, name, forbidden)
        terms = run.alt_information(*study, run.PROBE_ALT, 2)
    for target, stratum in product(run.TARGETS, run.STRATA):
        for shifted, unshifted, change in run.VIEWS.values():
            one, two, gap = (terms[target, stratum, view] for view in (shifted, unshifted, change))
            for name in ("path_j", run.BETA_ERROR):
                np.testing.assert_allclose(gap[name], one[name] - two[name], atol=1e-12)
                assert (one[name] > 0.0).all() and gap[name].shape == (2,)


def test_history_twins_share_noise_until_the_shift_enters_each_window(source, operators):
    """Scored and diagnostic states agree, and both signs leave the unshifted history on day 127 or day 143."""
    for _, rows, _, shifts in run.alt_batches(source, run.study_cells(), run.PROBE_ALT, 2):
        quiet = run.conditional_fits(operators, rows)
        for delta in shifts.values():
            observed = schur.signed_paths(source, rows, delta)
            states = run.bank_paths(operators, observed, run.PROBE_ALT)[2]
            diagnostic = run.conditional_fits(operators, observed.rows)
            for policy, kept in ((run.ROLLING, 62), (run.LAGGED, 78)):
                for name, copies in (("beta", (2, 1, 1)), ("conditional", (2, 1))):
                    state, twin = getattr(states[policy], name), np.tile(getattr(quiet[policy], name), copies)
                    np.testing.assert_allclose(getattr(diagnostic[policy], name), state, atol=1e-10)
                    np.testing.assert_allclose(state[:, :kept], twin[:, :kept], atol=1e-9)
                assert moved(state[:, kept], twin[:, kept]) > 1e-6


@pytest.mark.parametrize("extra, status, gate", [
    (["--profile-only"], 0, run.NO_CEILING), (["--max-seconds", "1e-9"], 1, run.OVER)])
def test_dev_profile_opens_no_final_role_and_gates_on_elapsed_plus_projected(tmp_path, extra, status, gate):
    """A profile-only or over-ceiling run draws the two DEV roles alone and leaves only the plan and the profile."""
    root = tmp_path / "gate"
    arguments = ["--output", str(root), "--seed", str(SEED), *extra]
    assert recorded(arguments) == (status, ["DEV_NULL", "DEV_ALT", "PROFILE SAVED"])
    assert {path.name for path in root.iterdir()} == {"DESIGN.json", "PROFILE.csv"}
    profile = pd.read_csv(root / "PROFILE.csv", float_precision="round_trip").set_index("workload")
    assert profile["planned_batches"].to_dict() == dict(CAL_BATCH=32, HOLD_BATCH=64, ALT_BATCH=16, INFORMATION_BATCH=16)
    assert set(profile["gate"]) == {gate} and (profile["probe_bases"] <= 32).all()
    projected = profile.groupby("group")["workload_projected_seconds"].sum()
    np.testing.assert_allclose(profile["null_projected_seconds"], projected["NULL_ROLE"])
    np.testing.assert_allclose(profile["alt_projected_seconds"], projected["ALT_ROLE"])
    total = profile[["elapsed_seconds", "null_projected_seconds", "alt_projected_seconds"]].sum(axis=1)
    np.testing.assert_allclose(profile["projected_seconds"], total)


@pytest.mark.parametrize("extra", [
    [], ["--max-seconds", "nan"], ["--profile-only", "--seed", str(c05.SEED)], ["--profile-only", "--n-alt", "1"]])
def test_a_run_without_a_finite_ceiling_or_a_fresh_seed_is_refused(tmp_path, extra):
    """A missing or undefined ceiling, the C05 seed or a single base ends before a directory is made."""
    root = tmp_path / "refused"
    with pytest.raises(SystemExit):
        run.main(["--output", str(root), *extra])
    assert not root.exists()


def test_the_default_plan_has_fresh_roots_and_one_predeclared_lag():
    """The declared seed shares no role root with SCHUR or C05 and fixes sizes, schedules, targets and clock."""
    record = json.loads(json.dumps(run.design_record(run.SEED, run.study_cells(), run.SIZES, None, True)))
    old = (schur.design_record(schur.SEED, schur.strata_cells(), schur.SIZES, None, True),
           c05.design_record(c05.SEED, c05.study_cells(), c05.SIZES, None, True))
    roots, *used = ({text for group in item["keys"]["roots"].values() for text in group.values()}
                    for item in (record, *old))
    assert record["seed"] == 2026122706 and record["design_profile"] == "PRESPECIFIED"
    assert record["sizes"] == dict(n_cal=512, n_hold=1024, n_alt=128)
    assert len(roots) == 28 and not roots & set.union(*used)
    assert tuple(record["arms"]) == run.BANKS and set(record["targets"]["definitions"]) == set(run.TARGETS)
    assert list(record["schedules"]["cells"]) == ["CLEAN", "START", "SYNCHRONOUS126"]
    assert record["lag"]["first_own_window_day"] == {"CONDITIONAL_ROLLING": 65, "CONDITIONAL_LAG16": 81}
    assert record["lag"]["first_fit_with_a_shifted_row"] == {"CONDITIONAL_ROLLING": 127, "CONDITIONAL_LAG16": 143}


def test_a_small_pilot_writes_every_table_in_order(tmp_path):
    """Roles open in order, the diagnostic comes last, and HOLD contrasts equal the observed risk differences."""
    root = tmp_path / "full"
    status, events = recorded(["--output", str(root), "--seed", str(SEED), *FLAGS, "--max-seconds", "1e6"])
    assert status == 0 and events == [
        "DEV_NULL", "DEV_ALT", "PROFILE SAVED", "CAL", "CAL SAVED", "HOLD", "HOLD SAVED", "ALT", "OUTCOMES SAVED",
        "PAIRED SAVED", "INFORMATION SAVED"]
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in root.glob("*.csv")}
    assert {name: len(table) for name, table in tables.items()} == dict(
        PROFILE=4, CAL=8, HOLD=24, OUTCOMES=48, PAIRED=252, INFORMATION=216)
    paired, information = tables["PAIRED"], tables["INFORMATION"]
    difference = paired["arm_hold_risk"] - paired["reference_hold_risk"]
    np.testing.assert_allclose(paired["hold_risk_difference"], difference, atol=1e-12)
    null = paired[paired["cohort"] == "HOLD_FINAL"]
    np.testing.assert_allclose(null["estimate"], null["hold_risk_difference"], atol=1e-12)
    fitted = information[information["conditional_policy"] != run.TRUE_POLICY]
    assert set(fitted["conditional_policy"]) == {run.ROLLING, run.LAGGED}
    assert (fitted["fallback_days_in_window"] == 0).all()
    assert set(fitted.loc[fitted["quantity"] == run.BETA_ERROR, "time_rule"]) == {"MEAN_OVER_DAYS"}
    assert set(information["target"]) == set(run.TARGETS)

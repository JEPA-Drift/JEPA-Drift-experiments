"""IA-C05: schedule days, scale-then-shift order, causal rolling fits, two calibration scopes and role order."""
import json
from itertools import product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_schur as schur
from experiments import dec27_ia_c05 as run
from experiments import ia_day_joint as joint
from experiments.ia_day_design import K20, Observed, realize
from jepadrift.stats.covariance import ledoit_wolf

SEED, BASES, COUNTS = 7, range(2), dict(n_cal=40, n_hold=4, n_alt=4)
FLAGS = [text for name, n in COUNTS.items() for text in (f"--{name.replace('_', '-')}", str(n))]
CLASSES = ("count_early", "count_useful", "count_late", "count_absent")


@pytest.fixture(scope="module")
def source():
    """Population and clean FIT of the test seed."""
    return run.make_source(SEED, K20)


@pytest.fixture(scope="module")
def operators(source):
    """Frozen maps of that FIT."""
    return run.fit_operators(source.fit)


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


def test_schedule_days_are_exact_and_legacy_cells_are_unchanged(source):
    """Each step doubles the same keyed quarter from its own day, and every earlier row equals the CLEAN row."""
    cells, legacy = run.study_cells(), schur.strata_cells()
    assert tuple(cells) == run.STRATA == ("CLEAN", "START", "BEFORE", "AFTER", "SYNCHRONOUS126")
    assert {name: cells[name] for name in legacy} == dict(legacy)
    drawn = {name: realize(source, cell, run.PROBE_NULL, BASES) for name, cell in cells.items()}
    clean, support = drawn["CLEAN"][0].rows, drawn["START"][1].nuisance_support
    assert (drawn["CLEAN"][1].scale == 1.0).all() and (support.sum(axis=1) == K20 // 4).all()
    for name, first in dict(START=1, BEFORE=96, AFTER=158, SYNCHRONOUS126=126).items():
        observed, truth = drawn[name]
        expected = np.ones_like(truth.scale)
        expected[:, first - 1:] += support[:, None]
        np.testing.assert_array_equal(truth.scale, expected)
        np.testing.assert_array_equal(observed.rows[:, :first - 1], clean[:, :first - 1])
        assert (observed.rows[:, first - 1] != clean[:, first - 1]).any(axis=1).all()


def test_row_126_is_scaled_before_the_raw_shift_is_added(source):
    """Both signs of every target equal the scaled CLEAN background plus one unscaled shift from row 126."""
    cells, fit, names = run.study_cells(), source.fit, ("CLEAN", run.SYNCHRONOUS)
    quiet = {name: schur.unshifted_rows(source, cells[name], run.PROBE_ALT, BASES) for name in names}
    background = quiet["CLEAN"][0] * fit.scale + fit.center
    rows, truth = quiet[run.SYNCHRONOUS]
    shifts = [schur.target_shifts(source, cells[name], run.PROBE_ALT, BASES) for name in names]
    assert tuple(shifts[0]) == run.TARGETS and (truth.scale[:, 125] != truth.scale[:, 124]).any(axis=1).all()
    for target, delta in shifts[1].items():
        np.testing.assert_array_equal(delta, shifts[0][target])
        raw = schur.signed_paths(source, rows, delta).rows * fit.scale + fit.center
        for signed, paths in ((delta, raw[:2]), (-delta, raw[2:])):
            expected = truth.scale * background
            expected[:, 125:] += signed[:, None]
            np.testing.assert_allclose(paths, expected, atol=1e-9)
            reversed_order = truth.scale[:, 125] * (background[:, 125] + signed)
            assert (np.abs(reversed_order - paths[:, 125]).max(axis=1) > 1e-6).all()


def test_day_126_is_fitted_on_days_62_to_125_and_scored_on_its_own_row(source, operators):
    """The synchronous step leaves the day-126 fit clean, enters the day-127 covariance and moves the day-126 score."""
    cells, seen = run.study_cells(), []
    for name in ("CLEAN", run.SYNCHRONOUS):
        rows = schur.INPUTS["RAW"](operators, realize(source, cells[name], run.PROBE_NULL, BASES)[0].rows)
        centered = rows - rows[:, :64].mean(axis=1, keepdims=True)
        seen.append((centered, schur.fit_rolling(centered)))
    (clean, before), (stepped, after) = seen
    for one, two in ((before.beta, after.beta), (before.conditional, after.conditional)):
        np.testing.assert_allclose(two[:, :62], one[:, :62], atol=1e-10)
    for base, (quiet, path) in enumerate(zip(clean, stepped)):
        old, new = map(schur.window_covariances, (quiet, path))
        np.testing.assert_allclose(new[:62], old[:62], atol=1e-10)
        assert np.abs(path[125] - quiet[125]).max() > 1e-6 and np.abs(new[62] - old[62]).max() > 1e-6
        direct = np.stack([ledoit_wolf(path[first:first + 64])[0] for first in (61, 62)])
        np.testing.assert_allclose(new[61:63], direct, atol=1e-10)
        beta, _, conditional = schur.schur(direct)
        np.testing.assert_allclose(after.beta[base, 61:63], beta, atol=1e-10)
        np.testing.assert_allclose(after.conditional[base, 61:63], conditional, atol=1e-10)
    change = np.abs(schur.rolling_market(stepped, after) - schur.rolling_market(clean, before))[..., 0]
    assert change[:, :125].max() < 1e-9 and (change[:, 125] > 1e-6).all()


def test_no_bank_reads_a_row_after_the_scored_day(source, operators):
    """Replacing rows from day 127 leaves every bank path through day 126 unchanged and moves the later scores."""
    observed, _ = realize(source, run.study_cells()[run.SYNCHRONOUS], run.PROBE_NULL, BASES)
    rows = observed.rows.copy()
    rows[:, 126:] = 3.0 - 2.0 * rows[:, 126:]
    before, after = (schur.arm_paths(operators, item, run.PROBE_NULL, [])[0]
                     for item in (observed, Observed(rows, observed.fit)))
    for bank in run.BANKS:
        np.testing.assert_allclose(after[bank][:, :126], before[bank][:, :126], atol=1e-10)
        assert np.abs(after[bank][:, 126:] - before[bank][:, 126:]).max() > 1e-3


def test_the_wider_scope_changes_only_its_own_policy_and_never_lowers_a_cutoff():
    """Each cutoff is the largest order statistic in its scope, and synchronous maxima never reach the legacy one."""
    cal = random_maxima()
    raised = {key: values + 5.0 * (key[0] == run.SYNCHRONOUS) for key, values in cal.items()}
    first, second = run.policy_cuts(cal), run.policy_cuts(raised)
    for bank, (m, rank) in product(run.BANKS, enumerate((40, 39))):
        for cuts, maxima in ((first, cal), (second, raised)):
            for policy, scope in run.POLICIES.items():
                record = cuts[policy][bank][m]
                expected = max(np.sort(maxima[stratum, bank])[rank - 1] for stratum in scope)
                assert (record["nominal_alpha"], record["cutoff"]) == (run.LEVEL_ORDER[m], expected)
            assert cuts[run.EXTENDED][bank][m]["cutoff"] >= cuts[run.LEGACY][bank][m]["cutoff"]
        assert dict(second[run.LEGACY][bank][m]) == dict(first[run.LEGACY][bank][m])
        columns = run.policy_columns(run.EXTENDED, second[run.EXTENDED][bank][m])
        assert (columns["binding_schedules"], columns["binding_tie"]) == (run.SYNCHRONOUS, False)
    assert set(run.POLICIES[run.EXTENDED]) - set(run.POLICIES[run.LEGACY]) == {run.SYNCHRONOUS}


def test_ties_name_every_binding_schedule_and_equality_is_no_alarm():
    """Two equal schedule cutoffs are both reported, and only a score above the cutoff is a hit."""
    cal = random_maxima()
    for bank in run.BANKS:
        cal["START", bank] = cal["START", bank] + 5.0
        cal["BEFORE", bank] = cal["START", bank].copy()
    cuts = run.policy_cuts(cal)
    for policy, bank in product(run.POLICIES, run.BANKS):
        for record in cuts[policy][bank]:
            columns = run.policy_columns(policy, record)
            assert (columns["binding_schedules"], columns["binding_tie"]) == ("START+BEFORE", True)
    cutoff, path = cuts[run.LEGACY]["BANK_MARGINAL"][0]["cutoff"], np.zeros((2, schur.LENGTH))
    path[:, 129] = cutoff, np.nextafter(cutoff, np.inf)
    days = run.reader(cuts)("BANK_MARGINAL", path)
    assert days[[0, 2]].tolist() == [[-1, 130], [-1, 130]] and days.shape == (4, 2)
    assert run.reader(cuts)("MARKET_MARGINAL", path).shape == (0, 2)


def test_signed_endpoints_are_kept_by_bank_and_averaged_before_contrasts():
    """Known plus and minus days give their own classes, and opposite signs leave no spread between bases."""
    signs = dict(zip(run.BANKS, ((100, 130), (130, -1), (130, 140))))
    classes = dict(zip(run.BANKS, (("early", "useful"), ("useful", "absent"), ("useful", "useful"))))
    cuts = run.policy_cuts(random_maxima())
    hold = {policy: {key: np.tile([-1, -1, -1, 100], (2, 1)) for key in product(run.STRATA, run.BANKS)}
            for policy in run.POLICIES}
    hits = {policy: {key: np.tile(np.array(signs[key[2]])[None, :, None], (2, 1, 4))
                     for key in product(run.TARGETS, run.STRATA, run.BANKS)} for policy in run.POLICIES}
    risk = run.hold_rows(cuts, hold, COUNTS)
    power = run.outcome_rows(cuts, hits, risk, COUNTS)
    assert len(risk) == 60 and len(power) == 180
    for bank, stratum in product(run.BANKS, run.STRATA):
        group = [row for row in power if (row["arm"], row["stratum"]) == (bank, stratum)]
        assert len(group) == 12
        for row, (sign, kind) in product(group, zip(("plus", "minus"), classes[bank])):
            assert row[f"{sign}_count_{kind}"] == 4 == sum(row[f"{sign}_{name}"] for name in CLASSES)
    fixed = next(row for row in power if row["arm"] == "BANK_JOINT_FIXED")
    assert (fixed["plus_mean_delay_given_useful"], fixed["minus_mean_capped_loss"]) == (5.0, schur.LOSS_CAP)
    assert np.isnan(fixed["minus_mean_delay_given_useful"])
    paired = pd.DataFrame(run.paired_rows(hold, hits, risk, power, COUNTS))
    rows = paired[(paired["contrast"] == "PRICE_OF_ROLLING_CONDITIONAL") & (paired["outcome"] == schur.PREALARM)]
    assert len(rows) == 60 and set(rows["stratum"]) == set(run.STRATA)
    np.testing.assert_allclose(rows[["estimate", "lower", "upper"]], -0.5)
    np.testing.assert_allclose(rows[["arm_hold_risk", "reference_hold_risk"]], 0.25)
    np.testing.assert_allclose(rows["reference_prealarm_share"], 0.5)


@pytest.mark.parametrize("extra, status, gate", [
    (["--profile-only"], 0, run.NO_CEILING), (["--max-seconds", "1e-9"], 1, run.OVER)])
def test_dev_draws_no_final_role_and_projects_null_and_alt_apart(tmp_path, extra, status, gate):
    """A profile-only or over-ceiling run draws the two DEV roles alone and leaves only the plan and the profile."""
    root = tmp_path / "gate"
    arguments = ["--output", str(root), "--seed", str(SEED), *extra]
    assert recorded(arguments) == (status, ["DEV_NULL", "DEV_ALT", "PROFILE SAVED"])
    assert {path.name for path in root.iterdir()} == {"DESIGN.json", "PROFILE.csv"}
    profile = pd.read_csv(root / "PROFILE.csv", float_precision="round_trip").set_index("workload")
    assert profile["planned_batches"].to_dict() == dict(CAL_BATCH=32, HOLD_BATCH=64, ALT_BATCH=16)
    assert profile["planned_scored_paths"].to_dict() == dict(CAL_BATCH=2560, HOLD_BATCH=5120, ALT_BATCH=3840)
    assert set(profile["gate"]) == {gate} and (profile["probe_bases"] <= 32).all()
    projected = profile.groupby("group")["workload_projected_seconds"].sum()
    np.testing.assert_allclose(profile["null_projected_seconds"], projected["NULL_ROLE"])
    np.testing.assert_allclose(profile["alt_projected_seconds"], projected["ALT_ROLE"])
    total = profile[["elapsed_seconds", "null_projected_seconds", "alt_projected_seconds"]].sum(axis=1)
    np.testing.assert_allclose(profile["projected_seconds"], total)


@pytest.mark.parametrize("extra", [
    [], ["--max-seconds", "0"], ["--profile-only", "--seed", str(schur.SEED)], ["--profile-only", "--n-alt", "1"]])
def test_a_run_without_a_ceiling_or_a_fresh_seed_is_refused(tmp_path, extra):
    """A missing or zero ceiling, a historical seed or a single base ends before a directory is made."""
    root = tmp_path / "refused"
    with pytest.raises(SystemExit):
        run.main(["--output", str(root), *extra])
    assert not root.exists()


def test_the_default_plan_is_fresh_and_keeps_its_roles_apart():
    """The declared seed gives distinct role roots, none shared with SCHUR, for three banks and five schedules."""
    record = run.design_record(run.SEED, run.study_cells(), run.SIZES, None, True)
    old = schur.design_record(schur.SEED, schur.strata_cells(), schur.SIZES, None, True)
    roots, used = ({text for group in item["keys"]["roots"].values() for text in group.values()}
                   for item in (record, old))
    assert record["seed"] == 2026122705 and record["design_profile"] == "PRESPECIFIED"
    assert record["sizes"] == dict(n_cal=512, n_hold=1024, n_alt=128) and len(roots) == 28 and not roots & used
    assert tuple(record["arms"]) == run.BANKS and tuple(record["schedules"]["cells"]) == run.STRATA
    assert json.loads(json.dumps(record))["calibration"]["policies"] == {
        policy: list(scope) for policy, scope in run.POLICIES.items()}


def test_a_small_pilot_applies_both_policies_to_all_five_schedules(tmp_path):
    """Roles open in order, both policies cover every schedule, and paired HOLD rows equal the risk differences."""
    arguments = ["--output", str(tmp_path / "full"), "--seed", str(SEED), *FLAGS, "--max-seconds", "1e6"]
    status, events = recorded(arguments)
    assert status == 0 and events == [
        "DEV_NULL", "DEV_ALT", "PROFILE SAVED", "CAL", "CALIBRATION SAVED", "HOLD", "HOLD SAVED", "ALT",
        "INFORMATION SAVED", "OUTCOMES SAVED", "PAIRED SAVED"]
    paths = (tmp_path / "full").glob("*.csv")
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in paths}
    assert {name: len(table) for name, table in tables.items()} == dict(
        PROFILE=3, CALIBRATION=12, HOLD=60, INFORMATION=315, OUTCOMES=180, PAIRED=900)
    hold, power, paired = (tables[name] for name in ("HOLD", "OUTCOMES", "PAIRED"))
    cutoffs = tables["CALIBRATION"].pivot(index=["arm", "nominal_alpha"], columns="policy", values="cutoff")
    assert (cutoffs[run.EXTENDED] >= cutoffs[run.LEGACY]).all()
    for table in (hold, power):
        assert set(table["stratum"]) == set(run.STRATA) and set(table["arm"]) == set(run.BANKS)
        assert (table["actual_bases"] == 4).all()
    assert (hold[list(CLASSES)].sum(axis=1) == 4).all()
    outside = hold[~hold["in_calibration_scope"]]
    assert set(zip(outside["policy"], outside["stratum"])) == {(run.LEGACY, run.SYNCHRONOUS)}
    null = paired[paired["cohort"] == "HOLD_FINAL"]
    np.testing.assert_allclose(null["estimate"], null["arm_hold_risk"] - null["reference_hold_risk"], atol=1e-12)
    assert (null.loc[null["contrast_group"] == run.POLICY_GROUP, "estimate"] <= 0.0).all()
    with pytest.raises(SystemExit):
        run.main(arguments)

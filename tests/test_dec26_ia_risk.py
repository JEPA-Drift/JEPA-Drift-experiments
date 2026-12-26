"""IA-RISK: frozen arms keep the R1 score, the gate draws DEV_NULL alone, and cutoffs and cohorts stay separate."""
import json
from itertools import combinations, product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_i01 as i01
from experiments import dec26_ia_risk as run
from experiments.ia_day_design import STREAMS, root_seed
from experiments.ia_day_variance_score import score as original_score

SEED, BASES, PREFIX = 7, range(2), 150
COUNTS = dict(n_cal=40, n_hold=4, n_alt=4)
FLAGS = [text for name, n in COUNTS.items() for text in (f"--{name.replace('_', '-')}", str(n))]
CLASSES = ["count_early", "count_useful", "count_late", "count_absent"]


@pytest.fixture(scope="module")
def inputs():
    """Worlds, operators and strata of both sources at the test seed."""
    return i01.make_inputs(SEED, run.K20, run.SOURCES)


def delivered(inputs, source, stratum, role):
    """(operators, raw rows, law) of one source and stratum on the test bases."""
    worlds, operators, cells = inputs
    return operators[source], *i01.deliver_law(worlds[source], cells[stratum], role, BASES)


def recorded(arguments):
    """(exit status, ordered draws and saves) of one command-line run."""
    events, deliver, write = [], i01.deliver_law, run.save_fair_csv

    def draw(world, cell, role, bases):
        events.append(role)
        return deliver(world, cell, role, bases)

    def save(table, path):
        events.append(f"{path.stem} SAVED")
        write(table, path)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(i01, "deliver_law", draw)
        patch.setattr(run, "save_fair_csv", save)
        status = run.main(arguments)
    return status, list(dict.fromkeys(events))


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """(exit status, events, {table: frame}, design record) of one tiny complete run."""
    root = tmp_path_factory.mktemp("risk") / "full"
    status, events = recorded(["--out-root", str(root), *FLAGS, "--max-seconds", "1e6"])
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in root.glob("*.csv")}
    return status, events, tables, json.loads((root / "DESIGN.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("source", run.SOURCES)
def test_the_frozen_arms_keep_the_original_score_and_are_causal(inputs, source):
    """Without a law the paths equal the I01 and R1 paths, and later rows never move earlier scores."""
    operators, raw, law = delivered(inputs, source, "QUARTER_X2", "DEV_NULL")
    paths = run.arm_paths(operators, raw, "DEV_NULL")
    frozen, _ = original_score(operators, raw, law, "DEV_NULL", [])
    assert tuple(paths) == run.ARMS == (i01.ANCHOR, i01.VARIANCE, i01.DIAGONAL)
    for arm in (i01.ANCHOR, i01.VARIANCE):
        np.testing.assert_array_equal(paths[arm], frozen[arm])
    Y, _ = operators.transform(i01.OPERATOR, operators.fit.canonical(raw))
    diagonal = i01.covariance_path(Y, (i01.diagonal_covariance(rows)[0] for rows in Y))
    np.testing.assert_array_equal(paths[i01.DIAGONAL], diagonal)
    changed = raw.copy()
    changed[:, PREFIX:] += 4.0 * operators.fit.scale
    for arm, path in run.arm_paths(operators, changed, "DEV_NULL").items():
        gap = np.abs(path - paths[arm])
        assert gap[:, :PREFIX].max() <= i01.TOLERANCE < gap[:, PREFIX:].max()


def test_a_large_shift_raises_every_arm_in_the_useful_window(inputs):
    """Positive control: four FIT SD from day 126 exceed the whole unshifted path of the same base by day 250."""
    operators, raw, _ = delivered(inputs, run.GAUSSIAN, "CLEAN", "HOLD")
    shifted = raw.copy()
    shifted[:, run.ONSET - 1:] += 4.0 * operators.fit.scale
    own, moved = (run.arm_paths(operators, rows, "HOLD") for rows in (raw, shifted))
    for arm in run.ARMS:
        assert (moved[arm][:, run.ONSET - 1:run.USEFUL_LAST].max(axis=1) > own[arm].max(axis=1)).all()


def test_cutoffs_are_strict_per_source_and_omit_the_one_percent_level():
    """Each cutoff is the larger stratum order statistic of its own source, and a tie is not an alarm."""
    rng = np.random.default_rng(3)
    cal = {key: 1.0 + rng.random(40) for key in product(run.SOURCES, run.STRATA, run.ARMS)}
    cuts = run.study_cuts(cal)
    assert set(cuts) == set(product(run.SOURCES, run.ARMS))
    for (source, arm), records in cuts.items():
        assert [record["nominal_alpha"] for record in records] == [0.025, 0.05]
        for record, rank in zip(records, (40, 39)):
            expected = max(np.sort(cal[source, stratum, arm])[rank - 1] for stratum in run.STRATA)
            assert (record["rank_k"], record["cutoff"]) == (rank, expected)
            path = np.zeros((2, run.LENGTH))
            path[:, 129] = expected, np.nextafter(expected, np.inf)
            assert run.first_hits(path, [record])[0].tolist() == [-1, 130]


def test_cohorts_are_disjoint_and_strata_and_signs_share_bases(inputs):
    """No two roles share a row; strata agree before day 126 and both ALT signs carry the same base noise."""
    quiet = run.ONSET - 1
    for source in run.SOURCES:
        rows = {role: delivered(inputs, source, "CLEAN", role)[1] for role in ("DEV_NULL", *run.COHORTS)}
        for one, two in combinations(rows.values(), 2):
            assert not np.isclose(one[:2, :quiet], two[:2, :quiet]).all(axis=-1).any()
        scaled = delivered(inputs, source, "QUARTER_X2", "CAL")[1]
        np.testing.assert_array_equal(rows["CAL"][:, :quiet], scaled[:, :quiet])
        assert np.abs(rows["CAL"][:, quiet:] - scaled[:, quiet:]).max() > 0.0
        plus, minus = rows["ALT"][:2], rows["ALT"][2:]
        np.testing.assert_array_equal(plus[:, :quiet], minus[:, :quiet])
        shift = plus[:, quiet:] - minus[:, quiet:]
        np.testing.assert_allclose(shift, np.broadcast_to(shift[:, :1], shift.shape), atol=1e-9)


@pytest.mark.parametrize("extra, status", [(["--profile-only"], 0), (["--max-seconds", "1e-9"], 1)])
def test_the_profile_gate_draws_no_final_role(tmp_path, extra, status):
    """A profile-only or over-budget run draws DEV_NULL alone and leaves the plan and the profile."""
    root = tmp_path / "gate"
    assert recorded(["--out-root", str(root), *extra]) == (status, ["DEV_NULL", "PROFILE SAVED"])
    assert {path.name for path in root.iterdir()} == {"DESIGN.json", "PROFILE.csv"}
    profile = pd.read_csv(root / "PROFILE.csv", float_precision="round_trip")
    batches = profile[[f"planned_batches_{name}" for name in ("cal_null", "hold_final", "alt_final")]]
    assert profile["background"].tolist() == list(run.SOURCES)
    assert (batches.to_numpy() == [128, 256, 32]).all() and (profile["planned_batches"] == 416).all()
    assert (profile["planned_paths"] == 2 * (2048 + 4096 + 2 * 256)).all()
    assert set(profile["gate"]) == {run.OVER if status else run.NO_CEILING}


@pytest.mark.parametrize("extra", [[], ["--max-seconds", "0"], ["--profile-only", "--n-cal", "1"]])
def test_a_run_without_a_valid_budget_or_count_is_refused(tmp_path, extra):
    """A full run without a positive ceiling, or any run with one base, ends before a directory is made."""
    root = tmp_path / "refused"
    with pytest.raises(SystemExit):
        run.main(["--out-root", str(root), *extra])
    assert not root.exists()


def test_tables_are_saved_in_order_with_declared_arms_counts_and_labels(study):
    """Cutoffs precede HOLD, HOLD risk precedes ALT, and each table names its cohort, levels, arms and counts."""
    status, events, tables, _ = study
    assert status == 0
    assert events == [
        "DEV_NULL", "PROFILE SAVED", "CAL", "CALIBRATION SAVED", "HOLD", "HOLD SAVED", "ALT", "OUTCOMES SAVED",
        "PAIRED SAVED"]
    assert {name: len(table) for name, table in tables.items()} == dict(
        PROFILE=2, CALIBRATION=12, HOLD=24, OUTCOMES=24, PAIRED=144)
    counts = dict(
        CALIBRATION=dict(CAL_NULL=40), HOLD=dict(HOLD_FINAL=4), OUTCOMES=dict(ALT_FINAL=4),
        PAIRED=dict(HOLD_FINAL=4, ALT_FINAL=4))
    for name, cohorts in counts.items():
        table = tables[name]
        assert dict(zip(table["cohort"], table["actual_bases"])) == cohorts
        assert (table["planned_bases"] == table["actual_bases"]).all()
        assert set(zip(table["nominal_alpha"], table["alpha_role"])) == {(0.05, "PRIMARY"), (0.025, "SECONDARY")}
        assert set(table["arm"]) | set(table.get("reference_arm", [])) == set(run.ARMS)
        assert set(table["background"]) == set(run.SOURCES) and not table["privileged"].any()


def test_risk_and_power_reports_agree_and_name_the_target(study):
    """First-hit classes are complete, paired HOLD estimates are risk differences and J keeps its t7 caveat."""
    hold, alt, paired = (study[2][name] for name in ("HOLD", "OUTCOMES", "PAIRED"))
    assert (hold[CLASSES].sum(axis=1) == 4).all() and (alt[CLASSES].sum(axis=1) == 8).all()
    assert hold["risk"].between(hold["wilson_lower"], hold["wilson_upper"]).all()
    assert dict(zip(alt["background"], alt["j_meaning"])) == {
        "GAUSSIAN": "EXACT_GAUSSIAN_KL", "GARCH_T7": "GAUSSIAN_REFERENCE_ONLY"}
    assert set(paired["edge"]) == {"VARIANCE_MINUS_DIAGONAL", "DIAGONAL_MINUS_ANCHOR", "VARIANCE_MINUS_ANCHOR"}
    assert dict(zip(paired["cohort"], paired["target"])) == {"HOLD_FINAL": "NO_SHIFT", "ALT_FINAL": run.TARGET}
    null = paired[paired["cohort"] == "HOLD_FINAL"]
    np.testing.assert_allclose(null["estimate"], null["arm_hold_risk"] - null["reference_hold_risk"], atol=1e-12)


def test_the_plan_proves_fresh_and_separate_keys(study):
    """Every used role and stream has its own root, none of which occurs under the I01, I02 or I04 seeds."""
    record, seeds = study[3], (i01.SEED, i01.DIAGONAL_SEED, i01.SELECTED_SEED)
    roots = {text for group in record["keys"]["roots"].values() for text in group.values()}
    others = {
        str(root_seed(seed, run.K20, role, stream)) for seed, role, stream in product(seeds, run.KEY_ROLES, STREAMS)}
    assert record["seed"] == 2026122620 and record["keys"]["all_roots_distinct"]
    assert len(roots) == len(run.KEY_ROLES) * len(STREAMS) and not roots & others
    assert set(record["arms"]) == set(run.ARMS) and set(record["sources"]["families"]) == set(run.SOURCES)
    assert record["design_profile"] == "CUSTOM" and record["sizes"] == COUNTS
    assert run.design_record(run.SEED, run.SIZES, None, True)["design_profile"] == "PRESPECIFIED"

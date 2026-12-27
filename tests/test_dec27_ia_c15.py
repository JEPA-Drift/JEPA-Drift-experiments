"""IA-C15: past-only RMS, shared branches, C05 control, strict cutoffs, schedule days, interaction and role gate."""
from itertools import groupby, product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_schur as schur
from experiments import dec27_ia_c05 as c05
from experiments import dec27_ia_c06 as c06
from experiments import dec27_ia_c15 as run
from experiments import ia_day_joint as joint
from experiments.ia_day_design import K20, STREAMS, Observed, realize, root_seed

SEED, BASES, COUNTS = 7, range(2), dict(n_cal=20, n_hold=4, n_alt=4)
CLASSES = ["count_early", "count_useful", "count_late", "count_absent"]


@pytest.fixture(scope="module")
def study():
    """Source, frozen operators and the three schedules of the test seed."""
    return run.make_study(SEED)


def size_flags(counts):
    """Command-line size arguments."""
    return [text for name, n in counts.items() for text in (f"--{name.replace('_', '-')}", str(n))]


def pilot_arguments(profile, output, digest=None, counts=COUNTS, seconds="1e6"):
    """Pilot arguments that the gate accepts unless one of them is overridden."""
    return ["pilot", "--output", str(output), *size_flags(counts), "--reviewed-profile", str(profile),
            "--profile-sha256", digest or run.file_digest(profile), "--max-seconds", seconds]


def recorded(arguments):
    """Draws and saves in order of one command-line run at the test seed, so the frozen seed stays unopened."""
    events, write = [], run.save_fair_csv

    def draw(source, cell, role, bases):
        events.append(role)
        return realize(source, cell, role, bases)

    def save(table, path):
        events.append(f"{path.stem} SAVED")
        write(table, path)

    with pytest.MonkeyPatch.context() as patch:
        for module in (run, schur, joint):
            patch.setattr(module, "realize", draw)
        for name, value in dict(SEED=SEED, PROBE_BATCHES=1, save_fair_csv=save).items():
            patch.setattr(run, name, value)
        assert run.main(arguments) == 0
    return [event for event, _ in groupby(events)]


@pytest.fixture(scope="module")
def gated(tmp_path_factory):
    """(profile events, pilot events, PROFILE path, {table: frame}) of one tiny gated study."""
    root = tmp_path_factory.mktemp("c15")
    profile = root / "profile" / "PROFILE.csv"
    probed = recorded(["profile", "--output", str(profile.parent), *size_flags(COUNTS)])
    drawn = recorded(pilot_arguments(profile, root / "pilot"))
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in root.glob("*/*.csv")}
    return probed, drawn, profile, tables


def test_rms_is_strictly_past_and_shares_the_static_map(study):
    """Rows from day 151 on move no divisor through day 151 and no score through day 150; both settings use G0."""
    source, operators, cells = study
    observed, _ = realize(source, cells[c05.SYNCHRONOUS], run.PROBE_NULL, BASES)
    rows, whitener = observed.rows.copy(), operators.fitted["G0"].whitener
    rows[:, 150:] = 3.0 - 2.0 * rows[:, 150:]
    before, after = (operators.transform("DYNAMIC_G0", values)[1] for values in (observed.rows, rows))
    np.testing.assert_allclose(after[:, :151], before[:, :151], rtol=1e-12)
    assert (after[:, 151] != before[:, 151]).any()
    np.testing.assert_allclose(before[:, 0], np.tile(np.sqrt(operators.initial["DYNAMIC"]), (2, 1)), rtol=1e-12)
    for name, divisors in dict(RAW=1.0, RMS=before).items():
        expected = (observed.rows / divisors) @ whitener.T
        np.testing.assert_allclose(joint.INPUTS[name](operators, observed.rows), expected, atol=1e-12)
    old, new = (run.arm_paths(operators, item, run.PROBE_NULL) for item in (observed, Observed(rows, observed.fit)))
    for arm in run.ARMS:
        np.testing.assert_allclose(new[arm][:, :150], old[arm][:, :150], atol=1e-10)
        assert np.abs(new[arm][:, 150:] - old[arm][:, 150:]).max() > 1e-3


def test_schur_settings_share_branches_and_a_state_frozen_before_day_65(study):
    """Within an RMS setting only the conditional path is added, from a clean days 1..64 state common to schedules."""
    source, operators, cells = study
    drawn = [realize(source, cell, run.PROBE_NULL, BASES)[0] for cell in cells.values()]
    states = {}
    for observed, (rms, kind) in product(drawn, run.INPUT.items()):
        rows = joint.INPUTS[kind](operators, observed.rows)
        states.setdefault(rms, []).append(run.frozen_state(rows))
        changed = rows.copy()
        changed[:, 64:] += 5.0
        np.testing.assert_array_equal(run.frozen_state(changed).beta, states[rms][-1].beta)
        parts = run.components(operators, observed, run.PROBE_NULL)[rms]
        paths = run.arm_paths(operators, observed, run.PROBE_NULL)
        shared = np.maximum(parts[run.MARGINAL], parts[run.RESIDUAL])
        np.testing.assert_array_equal(paths[f"RMS_{rms}_SCHUR_OFF"], shared)
        np.testing.assert_array_equal(paths[f"RMS_{rms}_SCHUR_ON"], np.maximum(shared, parts[run.CONDITIONAL]))
        tied = ~states[rms][-1].beta.any(axis=1)
        np.testing.assert_array_equal(parts[run.CONDITIONAL][tied], parts[run.MARGINAL][tied])
    for group in states.values():
        assert not any(state.mean.any() for state in group)
        for state in group[1:]:
            np.testing.assert_allclose(state.beta, group[0].beta, rtol=1e-9)
            np.testing.assert_allclose(state.conditional, group[0].conditional, rtol=1e-9)
    assert np.abs(states["ON"][0].beta - states["OFF"][0].beta).max() > 1e-6


def test_the_schur_bank_includes_its_optional_score_where_it_dominates(monkeypatch):
    """Fixed components: the conditional path raises only the Schur-on banks, on the one day where it dominates."""
    fixed = {
        run.MARGINAL: [3.0, 1.0, 1.0, 2.0], run.RESIDUAL: [1.0, 3.0, 1.0, 2.0],
        run.CONDITIONAL: [2.0, 2.0, 4.0, 2.0]}
    parts = {rms: {name: shift + np.array([path]) for name, path in fixed.items()}
             for rms, shift in dict(OFF=0.0, ON=10.0).items()}
    monkeypatch.setattr(run, "components", lambda *_: parts)
    paths = run.arm_paths(None, None, run.PROBE_NULL)
    assert {arm: path.tolist() for arm, path in paths.items()} == dict(
        RMS_OFF_SCHUR_OFF=[[3.0, 3.0, 1.0, 2.0]], RMS_OFF_SCHUR_ON=[[3.0, 3.0, 4.0, 2.0]],
        RMS_ON_SCHUR_OFF=[[13.0, 13.0, 11.0, 12.0]], RMS_ON_SCHUR_ON=[[13.0, 13.0, 14.0, 12.0]])


def test_the_rms_off_arms_reproduce_c05_at_its_own_centre(study):
    """At the prefix mean the RMS-off banks equal C05; the FIT centre moves scored rows by one constant per path."""
    source, operators, cells = study
    for cell in cells.values():
        observed, _ = realize(source, cell, run.PROBE_NULL, BASES)
        history = schur.arm_paths(operators, observed, run.PROBE_NULL, [])[0]
        paths = run.arm_paths(operators, observed, run.PROBE_NULL, run.PREFIX_CENTRE)
        for arm, reference in run.C05_ARMS.items():
            np.testing.assert_array_equal(paths[arm], history[reference])
        rows = joint.INPUTS["RAW"](operators, observed.rows)
        old, new = (run.frozen_state(rows, centre) for centre in (run.PREFIX_CENTRE, run.FIT_CENTRE))
        np.testing.assert_array_equal(new.beta, old.beta)
        before, after = (run.market_coordinates(rows, state) for state in (old, new))
        for name in run.COORDINATES:
            offset = (after[name] - before[name])[:, 64:, 0]
            np.testing.assert_allclose(offset, offset[:, :1] * np.ones_like(offset), atol=1e-10)
            assert (np.abs(offset[:, 0]) > 0.0).all()


def test_one_strict_cutoff_per_arm_covers_the_three_schedules():
    """The composite is the largest schedule order statistic at 5%, and equality with it is no alarm."""
    rng = np.random.default_rng(5)
    cal = {key: 1.0 + rng.random(40) for key in product(run.SCHEDULES, run.ARMS)}
    cuts = run.freeze_cuts(cal)
    for arm, record in cuts.items():
        cutoff = max(np.sort(cal[name, arm])[38] for name in run.SCHEDULES)
        assert (record["nominal_alpha"], record["rank_k"], record["cutoff"]) == (0.05, 39, cutoff)
        path = np.zeros((2, schur.LENGTH))
        path[:, 129] = cutoff, np.nextafter(cutoff, np.inf)
        assert run.reader(cuts)(arm, path).tolist() == [-1, 130]
    assert tuple(cuts) == tuple(run.ARMS) and len(run.calibration_rows(cuts, cal, COUNTS)) == 4


def test_schedules_and_shift_start_on_their_declared_days(study):
    """The same keyed quarter doubles from days 96, 126 and 158, and every mean shift enters on row 126."""
    source, _, cells = study
    assert tuple(cells) == run.SCHEDULES and run.TARGETS == ("MARKET", "MIXED")
    for cell, first in zip(cells.values(), (96, 126, 158)):
        _, truth = realize(source, cell, run.PROBE_NULL, BASES)
        scaled = np.arange(1, schur.LENGTH + 1) >= first
        np.testing.assert_array_equal(truth.scale, 1.0 + truth.nuisance_support[:, None] * scaled[None, :, None])
    for _, rows, _, shifts in run.alt_batches(source, cells, run.PROBE_ALT, len(BASES)):
        for delta in shifts.values():
            moved = (run.signed_paths(source, rows, delta).rows != np.concatenate([rows, rows])).any(axis=2)
            assert not moved[:, :125].any() and moved[:, 125:].all()
    clock = run.design(SEED, COUNTS)["clock"]
    names = ("score_start", "onset", "useful_last", "loss_cap")
    assert tuple(clock[name] for name in names) == (65, 126, 250, 125)


def test_the_interaction_is_a_paired_difference_of_differences():
    """Known days give exact signed counts, ALT interactions and a separate HOLD interaction with four totals."""
    signs = dict(zip(run.ARMS, ((130, 100), (130, 130), (-1, -1), (135, 135))))
    alarms = dict(zip(run.ARMS, ([70, -1, -1, -1], [70, 80, -1, -1], [-1] * 4, [-1] * 4)))
    cuts = run.freeze_cuts({key: np.arange(40.0) for key in product(run.SCHEDULES, run.ARMS)})
    hold = {(name, arm): np.array(alarms[arm]) for name, arm in product(run.SCHEDULES, run.ARMS)}
    hits = {key: np.tile(np.array(signs[key[2]])[:, None], (1, 4))
            for key in product(run.TARGETS, run.SCHEDULES, run.ARMS)}
    risk = run.hold_rows(cuts, hold, COUNTS)
    assert [row["events"] for row in risk] == [1] * 3 + [2] * 3 + [0] * 6
    first = run.outcome_rows(cuts, hits, risk, COUNTS)[0]
    expected = dict(
        n_paths=8, count_early=4, count_useful=4, plus_count_useful=4, minus_count_early=4, hold_events=1,
        hold_bases=4, useful_recall_estimate=0.5, capped_loss_estimate=65.0, prealarm_estimate=0.5)
    assert {name: first[name] for name in expected} == expected
    alt = pd.DataFrame(run.alt_contrasts(hits, risk, COUNTS))
    null = pd.DataFrame(run.hold_contrasts(hold, risk, COUNTS))
    totals = [f"total_{arm.lower()}" for arm in run.ARMS]
    assert len(alt) == 60 and len(null) == 15 and set(alt["outcome"]) == {"USEFUL_RECALL", "CAPPED_LOSS"}
    for table, outcome, estimate, counts in (
            (alt, "USEFUL_RECALL", 0.5, [4, 8, 0, 8]), (alt, "CAPPED_LOSS", -55.0, [520, 40, 1000, 80]),
            (null, "EPOCH_ALARM", -0.25, [1, 2, 0, 0])):
        rows = table[(table["contrast"] == run.INTERACTION) & (table["outcome"] == outcome)]
        assert set(rows["schedule"]) == set(run.SCHEDULES) and (rows["estimate"] == estimate).all()
        assert (rows[totals].to_numpy() == np.array(counts)).all()
    names = list(alt.columns)
    assert names[0] == "notice" and max(map(names.index, totals)) < names.index("estimate")
    assert set(null["n_nonzero"][null["contrast"] == run.INTERACTION]) == {1}


def test_the_profile_is_dev_only_and_final_roles_open_in_order(gated):
    """The profile draws DEV alone; CALIBRATION precedes HOLD, and both HOLD tables precede ALT."""
    probed, drawn, _, tables = gated
    assert probed == ["DEV_NULL", "CENTRE SAVED", "DEV_NULL", "DEV_ALT", "PROFILE SAVED"]
    assert drawn == [
        "CAL", "CALIBRATION SAVED", "HOLD", "HOLD SAVED", "HOLD_CONTRASTS SAVED", "ALT", "OUTCOMES SAVED",
        "ALT_CONTRASTS SAVED"]
    assert {name: len(table) for name, table in tables.items()} == dict(
        CENTRE=12, PROFILE=3, CALIBRATION=4, HOLD=12, HOLD_CONTRASTS=15, OUTCOMES=24, ALT_CONTRASTS=60)
    profile, hold, power = (tables[name] for name in ("PROFILE", "HOLD", "OUTCOMES"))
    assert profile["planned_batches"].tolist() == [2, 1, 1] and (profile["peak_rss_mb"] > 0.0).all()
    assert profile["planned_scored_paths"].tolist() == [60, 12, 48]
    assert (tables["CENTRE"]["c05_path_gap_at_prefix_centre"].dropna() == 0.0).all()
    assert (hold[CLASSES].sum(axis=1) == 4).all() and (power[CLASSES].sum(axis=1) == 8).all()
    cells = power.pivot(index=["target", "schedule"], columns="arm", values="useful_recall_estimate")[list(run.ARMS)]
    rows = tables["ALT_CONTRASTS"]
    rows = rows[(rows["contrast"] == run.INTERACTION) & (rows["outcome"] == "USEFUL_RECALL")]
    found = rows.set_index(["target", "schedule"])["estimate"].loc[cells.index]
    np.testing.assert_allclose(found, cells.to_numpy() @ np.array([1, -1, -1, 1]), atol=1e-12)


@pytest.mark.parametrize("change", [
    dict(digest="0" * 64), dict(counts=dict(COUNTS, n_hold=5)), dict(seconds="1e-9"), dict(seconds="nan"),
    dict(seed=SEED + 1)])
def test_the_gate_refuses_an_unmatched_pilot(gated, tmp_path, monkeypatch, change):
    """Another digest, size, seed or ceiling ends before any draw or directory."""
    def forbidden(*_):
        raise AssertionError("a role was drawn")

    change = dict(change)
    for name, value in dict(SEED=change.pop("seed", SEED), PROBE_BATCHES=1, make_study=forbidden).items():
        monkeypatch.setattr(run, name, value)
    with pytest.raises(SystemExit):
        run.main(pilot_arguments(gated[2], tmp_path / "refused", **change))
    assert not (tmp_path / "refused").exists()


def test_the_frozen_plan_has_fresh_separate_keys():
    """The default plan keeps the declared sizes, and no role root repeats or occurs in C05, C06 or SCHUR."""
    record = run.design(run.SEED, run.SIZES)
    roots = {root for group in record["keys"]["roots"].values() for root in group.values()}
    others = {str(root_seed(seed, K20, role, stream)) for seed, role, stream in product(
        (c05.SEED, c06.SEED, schur.SEED), run.KEY_ROLES, STREAMS)}
    assert run.SEED == 2026122715 and record["sizes"] == dict(n_cal=512, n_hold=1024, n_alt=128)
    assert record["design_profile"] == "PRESPECIFIED" and record["keys"]["all_roots_distinct"]
    assert len(roots) == 28 and not roots & others and len(run.design_hash(run.SEED, run.SIZES)) == 64

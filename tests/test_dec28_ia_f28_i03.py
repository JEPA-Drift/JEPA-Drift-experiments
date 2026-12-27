"""F28-I03: exact C15 scores, causal RMS, isolated frames and roles, bounded shifts, START prefix, scopes and gate."""
import json
import shutil
from itertools import groupby, product

import numpy as np
import pandas as pd
import pytest

from experiments import dec26_ia_schur as schur
from experiments import dec27_ia_c15 as c15
from experiments import dec27_ia_c17 as c17
from experiments import dec28_ia_f28_i03 as run
from experiments import ia_day_joint as joint
from experiments.dec27_ia_c05 import SEED as C05_SEED
from experiments.dec27_ia_c06 import SEED as C06_SEED
from experiments.ia_day_design import K20, STREAMS, STRONG_J, Observed, realize, root_seed
from jepadrift.stats.covariance import ledoit_wolf

BASES, COUNTS = range(2), dict(n_cal=20, n_hold=4, n_alt=4)
SETTINGS = dict(FRAMES=dict(FRAME_1=11, FRAME_2=12), SIZES=COUNTS, PROBE_BATCHES=1)
ARMS = tuple(c15.ARMS)
CLASSES = ["count_early", "count_useful", "count_late", "count_absent"]


@pytest.fixture(scope="module")
def frames():
    """Both frames at test seeds, so the declared seeds stay unopened."""
    return [run.make_frame(name, seed) for name, seed in SETTINGS["FRAMES"].items()]


def recorded(arguments, code=0):
    """Keyed draws and saves in order of one command-line run at the test settings."""
    events, write = [], run.save_fair_csv

    def draw(source, cell, role, bases):
        events.append(f"{role} {source.seed}")
        return realize(source, cell, role, bases)

    def save(table, path):
        events.append(path.stem)
        write(table, path)

    with pytest.MonkeyPatch.context() as patch:
        for module in (schur, joint):
            patch.setattr(module, "realize", draw)
        for name, value in dict(SETTINGS, save_fair_csv=save).items():
            patch.setattr(run, name, value)
        assert run.main(arguments) == code
    return [event for event, _ in groupby(events)]


def pilot_arguments(binding, output, digest=None, seconds="1e6"):
    """Pilot arguments that the gate accepts unless one of them is overridden."""
    return ["pilot", "--output", str(output), "--binding", str(binding), "--binding-sha256",
            digest or run.file_digest(binding), "--max-seconds", seconds]


@pytest.fixture(scope="module")
def gated(tmp_path_factory):
    """(profile events, pilot events, BINDING path, {table: frame}) of one tiny gated study."""
    root = tmp_path_factory.mktemp("f28_i03")
    binding = root / "profile" / "BINDING.json"
    probed = recorded(["profile", "--output", str(binding.parent)])
    drawn = recorded(pilot_arguments(binding, root / "pilot"))
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in root.glob("*/*.csv")}
    return probed, drawn, binding, tables


def test_the_four_arms_are_the_c15_scores(frames, monkeypatch):
    """Null and ALT banks equal C15 on the same rows; each score call holds operators, observed rows and a role only."""
    calls, score = [], c15.arm_paths

    def spy(*arguments):
        calls.append(arguments)
        return score(*arguments)

    monkeypatch.setattr(c15, "arm_paths", spy)
    frame = frames[0]
    found = run.null_readings(frame, run.PROBE_NULL, len(BASES), lambda arm, path: path.T)
    for name, cell in frame.cells.items():
        observed, _ = realize(frame.source, cell, run.PROBE_NULL, BASES)
        parts = c15.components(frame.operators, observed, run.PROBE_NULL)
        for arm, (rms, kind) in c15.ARMS.items():
            bank = np.maximum.reduce([parts[rms][channel] for channel in c15.CHANNELS[kind]])
            np.testing.assert_array_equal(found[name, arm].T, bank)
    hits, _ = run.alt_readings(frame, run.PROBE_ALT, len(BASES), run.maxima)
    assert set(hits) == set(product(run.ALT_SCHEDULES, run.DURATIONS, ARMS))
    assert len(calls) == len(run.SCHEDULES) + len(run.ALT_SCHEDULES) * len(run.DURATIONS)
    for operators, observed, role in calls:
        assert operators is frame.operators and type(observed) is Observed and isinstance(role, str)
        assert observed.fit is frame.source.fit


def test_rms_reads_strictly_earlier_rows(frames):
    """Rows from day 141 on move no divisor through day 141 and no score through day 140, in every arm."""
    frame = frames[0]
    observed, _ = realize(frame.source, frame.cells[run.START], run.PROBE_NULL, BASES)
    rows = observed.rows.copy()
    rows[:, 140:] = 3.0 - 2.0 * rows[:, 140:]
    before, after = (frame.operators.transform("DYNAMIC_G0", values)[1] for values in (observed.rows, rows))
    np.testing.assert_allclose(after[:, :141], before[:, :141], rtol=1e-12)
    assert (after[:, 141] != before[:, 141]).any()
    energy = np.mean(observed.rows[:, 107:139] ** 2, axis=1)
    np.testing.assert_allclose(before[:, 139], np.sqrt(energy), rtol=1e-9)
    old, new = (c15.arm_paths(frame.operators, item, run.PROBE_NULL)
                for item in (observed, Observed(rows, observed.fit)))
    for arm in ARMS:
        np.testing.assert_allclose(new[arm][:, :140], old[arm][:, :140], atol=1e-10)
        assert np.abs(new[arm][:, 140:] - old[arm][:, 140:]).max() > 1e-3


def test_frames_and_roles_are_isolated(frames):
    """Frames differ in population, FIT, map and shift; every role root is unique and absent from older studies."""
    first, second = frames
    digests = run.frame_digests(run.frame_rows({frame.name: frame for frame in frames}))
    assert all(digests["FRAME_1"][name] != digests["FRAME_2"][name] for name in run.HASHES)
    again = run.make_frame("FRAME_2", 12)
    assert run.frame_digests(run.frame_rows({"FRAME_2": again}))["FRAME_2"] == digests["FRAME_2"]
    draws = [realize(frame.source, frame.cells[run.CLEAN], role, BASES)[0]
             for frame in frames for role in ("CAL", "HOLD", "ALT", run.PROBE_NULL, run.PROBE_ALT)]
    assert len({item.rows[0, :64].tobytes() for item in draws}) == len(draws)
    with pytest.raises(ValueError, match="another FIT"):
        c15.arm_paths(first.operators, realize(second.source, second.cells[run.CLEAN], "CAL", BASES)[0], "CAL")
    record = run.design()
    roots = [root for frame in record["keys"]["roots"].values() for group in frame.values() for root in group.values()]
    older = {str(root_seed(seed, K20, role, stream)) for seed, role, stream in product(
        (c15.SEED, C05_SEED, C06_SEED, schur.SEED), run.KEY_ROLES, STREAMS)}
    assert record["keys"]["all_roots_distinct"] and len(set(roots)) == 56 and not set(roots) & older


def test_one_centre_and_one_map_serve_every_arm(frames):
    """The canonical FIT mean is zero, no path mean enters a score, and RMS only divides rows before the same G0."""
    for frame in frames:
        assert np.abs(frame.operators.fit.rows.mean(axis=0)).max() < 1e-12
        observed, _ = realize(frame.source, frame.cells[run.CLEAN], run.PROBE_NULL, BASES)
        divisors = frame.operators.transform("DYNAMIC_G0", observed.rows)[1]
        for kind, divisor in dict(RAW=1.0, RMS=divisors).items():
            rows = joint.INPUTS[kind](frame.operators, observed.rows)
            expected = (observed.rows / divisor) @ frame.operators.fitted["G0"].whitener.T
            np.testing.assert_allclose(rows, expected, atol=1e-12)
            assert not c15.frozen_state(rows).mean.any()


def test_episodes_are_bounded_and_exactly_sign_paired(frames):
    """The half C15 vector moves days 126..157 or 126..189 only, with opposite signs and a common start."""
    frame = frames[0]
    source, days = frame.source, np.arange(1, schur.LENGTH + 1)
    strong = schur.target_shifts(source, frame.cells[run.CLEAN], "FRAME", (0,))["MIXED"][0]
    np.testing.assert_array_equal(frame.shift, 0.5 * strong)
    rows, _ = schur.unshifted_rows(source, frame.cells[run.SYNCHRONOUS], run.PROBE_ALT, BASES)
    drawn = {}
    for duration, last in zip(run.DURATIONS, (157, 189)):
        drawn[duration] = run.episode_paths(source, rows, frame.shift, duration)
        moved = (drawn[duration].rows != np.concatenate([rows, rows])).any(axis=2)
        np.testing.assert_array_equal(moved, np.tile((days >= 126) & (days <= last), (4, 1)))
        plus, minus = np.split(run.episode_paths(source, np.zeros_like(rows), frame.shift, duration).rows, 2)
        np.testing.assert_array_equal(plus, -minus)
    np.testing.assert_array_equal(drawn[32].rows[:, :157], drawn[64].rows[:, :157])
    whole = c15.signed_paths(source, rows, np.tile(frame.shift, (len(BASES), 1))).rows
    np.testing.assert_array_equal(run.episode_paths(source, rows, frame.shift, 250).rows, whole)
    short, long = (c15.arm_paths(frame.operators, item, run.PROBE_ALT) for item in drawn.values())
    for arm in ARMS:
        np.testing.assert_allclose(short[arm][:, :157], long[arm][:, :157], atol=1e-10)
        assert (short[arm][:, 157:] != long[arm][:, 157:]).any()


def test_the_start_prefix_carries_its_nuisance_and_is_frozen(frames):
    """Every arm estimates days 1..64 of its own rows; only START differs from CLEAN, and later rows change nothing."""
    frame = frames[0]
    for kind in c15.INPUT.values():
        states = {}
        for name, cell in frame.cells.items():
            observed, truth = realize(frame.source, cell, run.PROBE_NULL, BASES)
            assert (truth.scale[:, :64] != 1.0).any() == (name == run.START)
            rows = joint.INPUTS[kind](frame.operators, observed.rows)
            states[name], changed = c15.frozen_state(rows), rows.copy()
            changed[:, 64:] = 9.0 - 2.0 * changed[:, 64:]
            covariance = np.stack([ledoit_wolf(panel)[0] for panel in rows[:, :64]])
            for expected in (c15.frozen_state(changed).beta, schur.schur(covariance)[0]):
                np.testing.assert_allclose(states[name].beta, expected, atol=1e-9)
        clean = states[run.CLEAN]
        for name in c15.SCHEDULES:
            np.testing.assert_allclose(states[name].marginal, clean.marginal, rtol=1e-12)
        assert np.abs(states[run.START].marginal - clean.marginal).min() > 1e-6


def test_scopes_share_cal_maxima_and_take_strict_maxima():
    """The subset cutoff is the C15 one, START can raise the broad cutoff only, and equality is no alarm."""
    rng, raised = np.random.default_rng(5), "RMS_ON_SCHUR_ON"
    cal = {key: 1.0 + rng.random(40) for key in product(run.SCHEDULES, ARMS)}
    cal[run.START, raised] += 1.0
    cuts, historical = run.freeze_cuts(cal), c15.freeze_cuts(cal)
    for arm, records in cuts.items():
        assert records[run.SUBSET]["cutoff"] == historical[arm]["cutoff"]
        for scope, names in run.SCOPES.items():
            assert records[scope]["cutoff"] == max(np.sort(cal[name, arm])[38] for name in names)
    cutoff, path = cuts[raised][run.BROAD]["cutoff"], np.zeros((2, schur.LENGTH))
    path[:, 129] = cutoff, np.nextafter(cutoff, np.inf)
    assert run.reader(cuts)(raised, path).tolist() == [[-1, 130], [130, 130]]
    table = pd.DataFrame(run.calibration_rows("FRAME_1", cuts, cal)).set_index(["arm", "scope"])
    row = table.loc[(raised, run.BROAD)]
    assert row["binding_schedules"] == run.START and row["broad_minus_subset_cutoff"] > 0.0
    assert row["cal_events_start"] == 1 and table.loc[(raised, run.SUBSET), "cal_events_start"] == 40
    assert run.START not in table.loc[(raised, run.SUBSET), "binding_schedules"]
    assert "NOT COVERED" in table.loc[(raised, run.SUBSET), "null_scope"] and len(table) == 8


def test_paired_partitions_match_known_first_hits():
    """Known days give exact signed counts, caps, delays, interactions, Schur gains and duration differences."""
    signs = dict(zip(ARMS, ((130, 100), (130, 170), (-1, 160), (135, 135))))
    cuts = run.freeze_cuts({key: np.arange(40.0) for key in product(run.SCHEDULES, ARMS)})
    hold = {key: np.tile([70, -1, 130, 180], (2, 1)) for key in product(run.SCHEDULES, ARMS)}
    hits = {key: np.tile(np.array(signs[key[2]])[:, None], (2, 1, 4))
            for key in product(run.ALT_SCHEDULES, run.DURATIONS, ARMS)}
    risk = run.hold_rows("FRAME_1", cuts, hold)
    counts = ("events", "prealarms", "null_first_hits_in_32_day_window", "null_first_hits_in_64_day_window")
    assert len(risk) == 40 and {tuple(row[name] for name in counts) for row in risk} == {(3, 1, 1, 2)}
    power = pd.DataFrame(run.outcome_rows("FRAME_1", cuts, hits, risk)).set_index(["arm", "episode_days"]).sort_index()
    for (arm, duration), expected in {
            (ARMS[0], 32): (4, 4, 0, 4, 0, 148, 5.0), (ARMS[1], 32): (0, 4, 4, 4, 0, 148, 5.0),
            (ARMS[1], 64): (0, 8, 0, 4, 4, 200, 25.0), (ARMS[3], 64): (0, 8, 0, 4, 4, 80, 10.0)}.items():
        names = ["count_early", "count_useful", "count_late", "plus_count_useful", "minus_count_useful",
                 "total_capped_loss", "mean_delay_given_useful"]
        assert (power.loc[(arm, duration), names].to_numpy(dtype=float) == np.array(expected)).all()
    cells = run.alt_cells(hits)
    table = pd.DataFrame(run.arm_contrasts("FRAME_1", "ALT", cells, risk))
    for contrast, duration, outcome, estimate, totals in (
            (c15.INTERACTION, 32, run.RECALL, 1.0, [4, 4, 0, 8]), (c15.INTERACTION, 32, run.LOSS, -22.0, None),
            (c15.INTERACTION, 64, run.RECALL, 0.0, [4, 8, 4, 8]), (c15.INTERACTION, 64, run.LOSS, -30.0, None),
            ("SCHUR_AT_RMS_ON", 32, run.RECALL, 1.0, [4, 4, 0, 8]), ("SCHUR_AT_RMS_ON", 64, run.LOSS, -39.5, None)):
        chosen = (table["contrast"] == contrast) & (table["episode_days"] == duration) & (table["outcome"] == outcome)
        assert chosen.sum() == 6 and (table.loc[chosen, "estimate"] == estimate).all()
        if totals:
            assert (table.loc[chosen, [f"total_{arm.lower()}" for arm in ARMS]].to_numpy() == totals).all()
    longer = pd.DataFrame(run.duration_rows("FRAME_1", cells, hits)).groupby("arm")["estimate"].unique()
    assert {arm: longer[arm].tolist() for arm in ARMS} == dict(zip(ARMS, ([0.0], [0.5], [0.5], [0.0])))
    assert {row["estimate"] for row in run.scope_contrasts("FRAME_1", "ALT", cells, cuts)} == {0.0}
    days = np.array([-1, 65, 125, 126, 189, 190, 375])
    for found, expected in zip(run.episode_endpoint(days, 64), c17.episode_endpoint(days)):
        np.testing.assert_array_equal(found, expected)


def test_retained_signal_is_a_shift_size_and_not_a_kl(frames):
    """RAW keeps the whitened shift, RMS divides it by past-only divisors, and the KL is a separate common reading."""
    frame = frames[0]
    change, whitener = frame.shift / frame.source.fit.scale, frame.operators.fitted["G0"].whitener
    size = np.linalg.norm(whitener @ change)
    rows, _ = schur.unshifted_rows(frame.source, frame.cells[run.START], run.PROBE_ALT, BASES)
    for duration in run.DURATIONS:
        observed, last = run.episode_paths(frame.source, rows, frame.shift, duration), 125 + duration
        terms = run.signal_terms(frame, observed, duration)
        for name in run.SIGNAL:
            np.testing.assert_allclose(terms["OFF"][name], size, rtol=1e-9)
        divisors = np.sqrt(np.mean(observed.rows[:, last - 33:last - 1] ** 2, axis=1))
        expected = np.linalg.norm((change / divisors) @ whitener.T, axis=1).reshape(2, -1)
        np.testing.assert_allclose(terms["ON"]["LAST_DAY_SHIFT_NORM"], expected, rtol=1e-9)
    _, signal = run.alt_readings(frame, run.PROBE_ALT, len(BASES), run.maxima)
    table = pd.DataFrame(run.signal_rows("FRAME_1", signal)).set_index(["schedule", "episode_days", "stream"])
    np.testing.assert_allclose(table.loc[run.CLEAN]["kl_per_day"], STRONG_J / 4.0, rtol=1e-9)
    for schedule, duration in product(run.ALT_SCHEDULES, run.DURATIONS):
        raw, rms = (table.loc[(schedule, duration, stream)] for stream in ("RAW", "RMS"))
        assert raw["kl_per_day"] == rms["kl_per_day"] and raw["share_of_raw_shift_norm"] == 1.0
        assert raw["delivered_shift_norm_estimate"] != rms["delivered_shift_norm_estimate"]
    assert table["signal_meaning"].str.contains("NOT A KL").all() and len(table) == 12


def test_the_profile_is_dev_only_and_final_roles_open_in_order(gated):
    """DEV alone is profiled per frame; both CAL tables precede HOLD and every HOLD table precedes ALT."""
    probed, drawn, _, tables = gated
    assert probed == ["FRAMES", "DEV_NULL 11", "DEV_ALT 11", "DEV_NULL 12", "DEV_ALT 12", "PROFILE"]
    assert drawn == [
        "FRAMES", "CAL 11", "CAL 12", "CALIBRATION", "HOLD 11", "HOLD 12", "HOLD", "HOLD_CONTRASTS", "HOLD_SCOPE",
        "ALT 11", "ALT 12", "OUTCOMES", "ALT_CONTRASTS", "ALT_SCOPE", "DURATION", "SIGNAL"]
    assert {name: len(table) for name, table in tables.items()} == dict(
        FRAMES=2, PROFILE=6, CALIBRATION=16, HOLD=80, HOLD_CONTRASTS=100, HOLD_SCOPE=40, OUTCOMES=96,
        ALT_CONTRASTS=360, ALT_SCOPE=144, DURATION=48, SIGNAL=24)
    assert tables["PROFILE"][["frame", "workload"]].to_numpy().tolist() == [
        [frame, role] for frame, role in product(("FRAME_1", "FRAME_2"), ("CAL", "HOLD", "ALT"))]
    assert tables["PROFILE"]["planned_scored_paths"].tolist() == [100, 20, 48] * 2
    power, contrasts = tables["OUTCOMES"], tables["ALT_CONTRASTS"]
    assert (power[CLASSES].sum(axis=1) == 8).all()
    for name in CLASSES:
        assert (power[f"plus_{name}"] + power[f"minus_{name}"] == power[name]).all()
    assert (tables["DURATION"]["n_paths_differing_before_first_offset"] == 0).all()
    assert (tables["CALIBRATION"]["broad_minus_subset_cutoff"] >= 0.0).all()
    keys = ["frame", "scope", "schedule", "episode_days"]
    recall = power.pivot(index=keys, columns="arm", values="useful_recall_estimate")[list(ARMS)]
    for contrast in (c15.INTERACTION, "SCHUR_AT_RMS_ON"):
        rows = contrasts[(contrasts["contrast"] == contrast) & (contrasts["outcome"] == run.RECALL)]
        found = rows.set_index(keys)["estimate"].loc[recall.index]
        np.testing.assert_allclose(found, recall.to_numpy() @ np.array(c15.CONTRASTS[contrast]), atol=1e-12)


@pytest.mark.parametrize("change", [
    dict(digest="0" * 64), dict(seconds="nan"), dict(SIZES=dict(COUNTS, n_hold=5)),
    dict(FRAMES=dict(FRAME_1=11, FRAME_2=13)), dict(tampered=True)])
def test_the_gate_refuses_an_unmatched_pilot(gated, tmp_path, monkeypatch, change):
    """Another digest, size, frame seed or DEV table ends before any frame is built or directory created."""
    binding, change = tmp_path / "profile" / "BINDING.json", dict(change)
    shutil.copytree(gated[2].parent, binding.parent)
    if change.pop("tampered", False):
        (binding.parent / "PROFILE.csv").write_text("altered\n")
    arguments = {name: change.pop(name) for name in ("digest", "seconds") if name in change}
    for name, value in dict(SETTINGS, **change).items():
        monkeypatch.setattr(run, name, value)
    monkeypatch.setattr(run, "make_frames", lambda: pytest.fail("a frame was built"))
    with pytest.raises(SystemExit):
        run.main(pilot_arguments(binding, tmp_path / "refused", **arguments))
    assert not (tmp_path / "refused").exists()


def test_a_short_ceiling_reports_a_blocked_gate_without_draws(gated, tmp_path):
    """A projection above the ceiling leaves a BLOCKED status and no table."""
    output = tmp_path / "blocked"
    assert recorded(pilot_arguments(gated[2], output, seconds="1e-9"), code=3) == []
    status = json.loads((output / "STATUS.json").read_text())
    assert status["status"] == run.BLOCKED and not status["gate"]["passed"]
    assert sorted(path.name for path in output.iterdir()) == ["DESIGN.json", "STATUS.json"]


def test_a_changed_frame_stops_before_cal(gated, monkeypatch):
    """A FIT digest other than the reviewed one raises before any table or role."""
    binding = json.loads(gated[2].read_text())
    binding["frames"]["FRAME_2"]["fit_sha256"] = "0" * 64
    for name, value in SETTINGS.items():
        monkeypatch.setattr(run, name, value)
    with pytest.raises(run.GateError):
        run.run_pilot(binding, lambda *_: pytest.fail("saved"), lambda *_: pytest.fail("drawn"))


def test_the_declared_plan_is_frozen():
    """The plan holds the pilot sizes, two frames, the half shift and both scopes, and digests C15 as a source."""
    record = run.design()
    assert record["frames"] == dict(FRAME_1=202612280301, FRAME_2=202612280302)
    assert record["sizes"] == dict(n_cal=512, n_hold=1024, n_alt=128)
    assert record["calibration"]["scopes"][run.SUBSET] == list(c15.SCHEDULES)
    assert record["calibration"]["scopes"][run.BROAD] == ["CLEAN", "START", "BEFORE", "SYNCHRONOUS126", "AFTER"]
    assert (record["alternative"]["amplitude"], record["alternative"]["episode_days"]) == (0.5, (32, 64))
    assert record["code"]["experiments/dec27_ia_c15.py"] == run.file_digest(c15.__file__)
    assert len(run.design_hash()) == 64

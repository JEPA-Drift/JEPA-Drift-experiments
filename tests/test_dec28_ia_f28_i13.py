"""F28-I13: pinned scores on accepted RMS rows, preserved variances, timing, roles, signed endpoints and the gate."""
import inspect
import json
import math
import runpy
import shutil
from itertools import groupby, product
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_ia_c09 as c09
from experiments import dec28_ia_f28_i03 as i03
from experiments import dec28_ia_f28_i13 as run
from experiments.ia_day_design import Observed
from jepadrift.monitors import bridge_scores

DIRECT_SCORES = runpy.run_path(str(Path(__file__).with_name("test_bridge_scores.py")))["direct_scores"]
BASES, SECOND, OPEN = range(2), [1, 3, 5, 7], "1e6"
SMALL = dict(ROOT=11, SIZES=dict(n_cal=20, n_hold=4, n_alt=3), PROBE_BATCHES=1, REPEATS=1, GEOMETRY_BASES=2)
CLASSES = ["count_early", "count_useful", "count_late", "count_absent"]


@pytest.fixture(scope="module")
def world():
    """World of the DEV FIT; no test opens a final role at the declared root."""
    return run.make_world("DEV_FIT")


def recorded(arguments, code=0):
    """Draws and saved files in order of one command-line run at the test root and sizes."""
    events, draw, export, write = [], run.reference_rows, run.save_fair_csv, run.write_json
    with pytest.MonkeyPatch.context() as patch:
        for name, value in SMALL.items():
            patch.setattr(run, name, value)
        patch.setattr(run, "reference_rows", lambda role, *rest: events.append(f"draw {role}") or draw(role, *rest))
        patch.setattr(run, "save_fair_csv", lambda table, path: events.append(path.stem) or export(table, path))
        patch.setattr(run, "write_json", lambda path, record: events.append(path.stem) or write(path, record))
        assert run.main(arguments) == code
    return [event for event, _ in groupby(events)]


def pilot_arguments(binding, output, digest=None, design=None, seconds=OPEN, memory=OPEN):
    """Pilot arguments that the gate accepts unless one of them is overridden."""
    return ["pilot", "--output", str(output), "--binding", str(binding),
            "--binding-sha256", digest or run.file_digest(binding),
            "--design-sha256", design or run.file_digest(binding.with_name("DESIGN.json")),
            "--max-seconds", seconds, "--max-rss-mb", memory]


@pytest.fixture(scope="module")
def gated(tmp_path_factory):
    """(DEV events, pilot events, BINDING path, {table: frame}) of one tiny gated study."""
    root = tmp_path_factory.mktemp("f28_i13")
    binding = root / "dev" / "BINDING.json"
    probed = recorded(["dev", "--output", str(binding.parent)])
    piloted = recorded(pilot_arguments(binding, root / "pilot"))
    tables = {path.stem: pd.read_csv(path, float_precision="round_trip") for path in root.glob("*/*.csv")}
    return probed, piloted, binding, tables


def test_scores_are_the_pinned_c02_scores_of_the_accepted_rms_rows(world, monkeypatch):
    """Each metric scores one shared row array about zero with unit scale, and an explicit RMS gives the same paths."""
    assert run.file_digest(bridge_scores.__file__) == c09.SCORER_SHA256
    calls, score = [], bridge_scores.lr_js_scores

    def spy(codes, **rest):
        calls.append((codes, rest))
        return score(codes, **rest)

    monkeypatch.setattr(bridge_scores, "lr_js_scores", spy)
    rows, operators = run.background(world, run.ROTATION, "DEV_NULL", BASES), world.operators
    paths = run.arm_scores(operators, Observed(rows, world.source.fit))
    assert [rest["metric"] for _, rest in calls] == list(bridge_scores.METRICS) == list(run.ARMS.values())
    for codes, rest in calls:
        assert codes is calls[0][0] and not rest["centre"].any() and (rest["scale"] == 1.0).all()
    padded = np.concatenate([np.tile(operators.initial["DYNAMIC"], (len(rows), 32, 1)), rows ** 2], axis=1)
    divisors = np.stack([np.sqrt(padded[:, day:day + 32].mean(axis=1)) for day in range(rows.shape[1])], axis=1)
    expected = (rows / divisors) @ operators.fitted["G0"].whitener.T
    np.testing.assert_allclose(calls[0][0], expected, rtol=0.0, atol=1e-10)
    for path, metric in zip(paths.values(), bridge_scores.METRICS):
        np.testing.assert_allclose(path[0, :90], DIRECT_SCORES(expected[0, :90], metric), rtol=0.0, atol=1e-8)
    with pytest.raises(ValueError, match="another FIT"):
        run.arm_scores(operators, Observed(rows, run.make_world("DEV_FIT").source.fit))


def test_the_rotation_preserves_variances_trace_and_spectrum(world):
    """Only the four pair correlations change sign; raw squares never move and days 1..125 are identical."""
    reference, rotated = (world.laws[frame].sigma for frame in run.FRAMES)
    signs = np.ones(run.K20)
    signs[SECOND] = -1.0
    np.testing.assert_array_equal(rotated, signs[:, None] * reference * signs)
    for frame, rho in ((run.REFERENCE, 0.65), (run.ROTATION, -0.65)):
        law = world.laws[frame]
        assert (np.diag(law.sigma) == 1.0).all() and {law.sigma[pair] for pair in run.PAIRS} == {rho}
        assert np.count_nonzero(law.sigma - np.eye(run.K20)) == 8
        np.testing.assert_allclose(law.values, [1.65] * 4 + [1.0] * 12 + [0.35] * 4, rtol=1e-12)
    raw = run.reference_rows("DEV_NULL", BASES)
    turned = run.rotate(raw)
    np.testing.assert_array_equal(turned[:, :125], raw[:, :125])
    np.testing.assert_array_equal(turned[:, 125:], raw[:, 125:] * signs)
    np.testing.assert_array_equal(turned ** 2, raw ** 2)
    panel = run.reference_rows("DEV_FIT", (0,), run.FIT_DAYS)[0]
    np.testing.assert_allclose(np.cov(panel, rowvar=False), reference, rtol=0.0, atol=0.12)


def test_geometry_separates_the_raw_flip_from_what_the_map_and_rms_deliver(world):
    """An exact PCA map leaves variance changes only; raw, mapped and scored rows have three distinct readings."""
    law = world.laws[run.REFERENCE]
    exact = (law.vectors / np.sqrt(law.values)).T
    image = exact @ world.laws[run.ROTATION].sigma @ exact.T
    np.testing.assert_allclose(image, np.diag([0.35 / 1.65] * 4 + [1.0] * 12 + [1.65 / 0.35] * 4), atol=1e-12)
    table = pd.DataFrame(run.geometry_rows(world, "DEV_NULL", len(BASES))).set_index(["stage", "frame"])
    raw, static, scored = (table.loc[(stage, run.ROTATION)] for stage in run.STAGES)
    assert raw["mean_diagonal_change_norm"] == 0.0 and raw["mean_trace"] == 20.0
    assert raw["mean_offdiagonal_change_norm"] == pytest.approx(1.3 * math.sqrt(8.0), rel=1e-12)
    assert raw["largest_spectrum_change"] < 1e-12
    assert static["mean_offdiagonal_change_norm"] < 0.25 * static["mean_diagonal_change_norm"]
    assert (static["n_matrices"], scored["n_matrices"]) == (1, len(BASES) * run.EPISODE)
    assert len({row["mean_offdiagonal_change_norm"] for row in (raw, static, scored)}) == 3
    assert scored["offdiagonal_change_norm_of_the_mean"] <= scored["mean_offdiagonal_change_norm"] + 1e-12
    for stage in (run.RAW, run.STATIC):
        assert table.loc[(stage, run.REFERENCE), "mean_offdiagonal_change_norm"] == 0.0


def test_frames_share_their_past_and_no_score_reads_a_later_row(world):
    """Frames agree through day 125, changed rows from day 201 keep every earlier score, and no label can be passed."""
    reference, rotation = (run.background(world, frame, "DEV_NULL", BASES) for frame in run.FRAMES)
    changed = rotation.copy()
    changed[:, 200:] = 3.0 - 2.0 * changed[:, 200:]
    own, turned, later = (
        run.arm_scores(world.operators, Observed(rows, world.source.fit)) for rows in (reference, rotation, changed))
    for arm in run.ARMS:
        for left, right, last in ((own, turned, 125), (turned, later, 200)):
            np.testing.assert_allclose(left[arm][:, :last], right[arm][:, :last], rtol=0.0, atol=1e-10)
            assert (left[arm][:, last:] != right[arm][:, last:]).any()
        assert not own[arm][:, :64].any() and own[arm][:, 64:].any()
    assert list(inspect.signature(run.arm_scores).parameters) == ["operators", "observed"]
    assert list(Observed.__dataclass_fields__) == ["rows", "fit"]


def test_one_dense_signed_raw_shift_moves_days_126_to_189_only(world, monkeypatch):
    """Both frames get the same vector after the rotation, from a seed that the role root does not touch."""
    shift, days = world.shift, np.arange(1, run.LENGTH + 1)
    assert np.linalg.norm(shift) == pytest.approx(math.sqrt(2.0 * math.log(1.25)), rel=1e-12) and shift.all()
    raw = run.reference_rows("DEV_ALT", BASES)
    for frame, rows in ((run.REFERENCE, raw), (run.ROTATION, run.rotate(raw))):
        null = run.background(world, frame, "DEV_ALT", BASES)
        found = i03.episode_paths(world.source, null, shift, run.EPISODE).rows
        moved = (found != np.concatenate([null, null])).any(axis=2)
        np.testing.assert_array_equal(moved, np.tile((days >= 126) & (days <= 189), (4, 1)))
        for sign, block in zip((1.0, -1.0), np.split(found, 2)):
            expected = rows.copy()
            expected[:, 125:189] += sign * shift
            np.testing.assert_allclose(block, world.source.fit.canonical(expected), rtol=0.0, atol=1e-12)
    monkeypatch.setattr(run, "ROOT", 11)
    np.testing.assert_array_equal(run.raw_shift(), shift)
    assert not np.array_equal(run.reference_rows("DEV_ALT", BASES), raw)


def test_the_raw_kl_is_exact_per_generator_and_apart_from_the_delivered_shift(world):
    """The pair formula gives each KL; the delivered norm uses past-only divisors of each path and is not a KL."""
    information = pd.DataFrame(run.information_rows(world)).set_index("frame")
    first, second = world.shift[[0, 2, 4, 6]], world.shift[SECOND]
    for frame, rho in run.FRAMES.items():
        pairs = np.sum(first ** 2 + second ** 2 - 2.0 * rho * first * second) / (1.0 - rho ** 2)
        daily = 0.5 * (pairs + np.sum(world.shift[8:] ** 2))
        assert information.loc[frame, "daily_gaussian_kl"] == pytest.approx(daily, rel=1e-12)
        assert information.loc[frame, "episode_gaussian_kl"] == pytest.approx(64 * daily, rel=1e-12)
    assert information["daily_gaussian_kl"].nunique() == 2
    np.testing.assert_allclose(information["half_squared_raw_norm"], math.log(1.25), rtol=1e-12)
    _, signal = run.alt_cohort(world, run.ROTATION, "DEV_ALT", len(BASES), run.maxima)
    null = run.background(world, run.ROTATION, "DEV_ALT", BASES)
    rows = i03.episode_paths(world.source, null, world.shift, run.EPISODE).rows
    divisors = np.sqrt(np.mean(rows[:, 156:188] ** 2, axis=1))
    whitener = world.operators.fitted["G0"].whitener
    expected = np.linalg.norm((world.shift / world.source.fit.scale / divisors) @ whitener.T, axis=1).reshape(2, -1)
    np.testing.assert_allclose(signal[run.ROTATION, "ON"]["LAST_DAY_SHIFT_NORM"], expected, rtol=1e-9)
    table = pd.DataFrame(run.delivered_rows(signal))
    assert table["scored"].tolist() == [False, True] and table["signal_meaning"].str.contains("NOT A KL").all()


def test_roles_have_separate_draws_that_do_not_depend_on_the_batch(monkeypatch):
    """Seven roles give disjoint draws, a base keeps its rows in any batch, and no frame or sign enters a key."""
    monkeypatch.setattr(run, "ROOT", 11)
    draws = {role: run.reference_rows(role, range(3)) for role in run.ROLES}
    assert len({rows[base].tobytes() for rows, base in product(draws.values(), range(3))}) == 21
    np.testing.assert_array_equal(run.reference_rows("CAL", (2,)), draws["CAL"][2:])
    assert list(inspect.signature(run.seed_sequence).parameters) == ["role", "base"]
    keys = run.design()["keys"]["first_base"]
    assert set(keys) == set(run.ROLES) and len({tuple(words) for words in keys.values()}) == 7


def test_each_frame_and_score_has_its_own_strict_cutoff():
    """The cutoff is the 39th of 40 CAL maxima of the same cell, and equality with it is no alarm."""
    cal = {cell: np.arange(40.0) + 100.0 * i for i, cell in enumerate(run.CELLS)}
    cuts = run.freeze_cuts(cal)
    for i, cell in enumerate(run.CELLS):
        assert cuts[cell] == (38.0 + 100.0 * i, 39)
        path = np.zeros((2, run.LENGTH))
        path[:, 129] = cuts[cell][0], np.nextafter(cuts[cell][0], np.inf)
        assert run.reader(cuts)(cell, path).tolist() == [-1, 130]
    assert [row["cal_events"] for row in run.calibration_rows(cuts, cal)] == [1] * 6


def test_signed_endpoints_and_the_interaction_match_known_first_hits():
    """Known days give exact denominators, losses, delays, within-frame contrasts and rotation interactions."""
    signed = dict(zip(run.CELLS, ((-1, 200), (130, 100), (130, 189), (-1, -1), (135, 135), (126, 190))))
    hits = {cell: np.tile(np.array(days)[:, None], (1, 4)) for cell, days in signed.items()}
    hold, cuts = {cell: np.array([70, -1, 130, 200]) for cell in run.CELLS}, dict.fromkeys(run.CELLS, (1.0, 20))
    risk = run.attained_risk(run.hold_rows(cuts, hold))
    for row in risk.values():
        assert (row["hold_events"], row["hold_bases"], row["hold_risk"], row["hold_prealarms"]) == (3, 4, 0.75, 1)
        assert row["hold_first_hits_in_episode_window"] == row["hold_first_hits_after_episode_window"] == 1
    power = pd.DataFrame(run.outcome_rows(cuts, hits, risk)).set_index(["frame", "metric", "sign"]).sort_index()
    names = ["n_paths", *CLASSES, "total_capped_loss"]
    for key, expected in {
            (run.REFERENCE, "full", "BOTH"): [8, 0, 8, 0, 0, 276],
            (run.REFERENCE, "diagonal", "MINUS"): [4, 4, 0, 0, 0, 256],
            (run.REFERENCE, "identity", "BOTH"): [8, 0, 0, 4, 4, 512],
            (run.ROTATION, "full", "BOTH"): [8, 0, 4, 4, 0, 260]}.items():
        assert power.loc[key, names].tolist() == expected
    assert power.loc[(run.REFERENCE, "full", "BOTH"), "mean_delay_given_useful"] == 34.5
    assert math.isnan(power.loc[(run.REFERENCE, "diagonal", "MINUS"), "mean_delay_given_useful"])
    table = pd.DataFrame(run.paired_rows("ALT", run.alt_groups(hits), risk))
    assert len(table) == 81 and (table["reading"] == run.PRINCIPAL).sum() == 3
    chosen = table[table["contrast"] == "FULL_MINUS_DIAGONAL"].set_index(["outcome", "sign", "scope"])["estimate"]
    for (outcome, sign), expected in {
            (i03.LOSS, "BOTH"): [0.0, 22.5, 22.5], (i03.LOSS, "PLUS"): [0.0, -9.0, -9.0],
            (i03.LOSS, "MINUS"): [0.0, 54.0, 54.0], (i03.RECALL, "BOTH"): [0.5, -0.5, -1.0],
            (run.PREALARM, "BOTH"): [-0.5, 0.0, 0.5]}.items():
        assert [chosen[outcome, sign, scope] for scope in run.SCOPES] == expected
    first = table[table["reading"] == run.PRINCIPAL].iloc[0]
    assert (first["total_rotation_full"], first["total_rotation_diagonal"], first["n_paths"]) == (260, 80, 8)
    assert all(first[f"hold_events_{run.cell_name(cell)}"] == 3 for cell in run.CELLS)
    null = pd.DataFrame(run.paired_rows("HOLD", run.null_groups(hold), risk))
    assert len(null) == 18 and not null["estimate"].any() and set(null["n_paths"]) == {4}


def test_dev_opens_dev_roles_only_and_alt_follows_both_saved_null_panels(gated):
    """The pilot saves CALIBRATION, HOLD and their seal before ALT is drawn, behind one unchanged DESIGN."""
    probed, piloted, binding, tables = gated
    assert probed == [
        "DESIGN", "draw DEV_FIT", "draw DEV_NULL", "GEOMETRY", "draw DEV_NULL", "draw DEV_ALT", "draw DEV_NULL",
        "draw DEV_ALT", "PROFILE", "BINDING", "STATUS"]
    assert piloted == [
        "DESIGN", "draw FIT", "INFORMATION", "draw CAL", "GEOMETRY", "draw CAL", "CALIBRATION", "draw HOLD", "HOLD",
        "HOLD_PAIRED", "SEAL", "draw ALT", "OUTCOMES", "PAIRED", "DELIVERED", "COST", "STATUS"]
    assert {name: len(table) for name, table in tables.items()} == dict(
        GEOMETRY=6, PROFILE=6, INFORMATION=2, CALIBRATION=6, HOLD=6, HOLD_PAIRED=18, OUTCOMES=18, PAIRED=81,
        DELIVERED=4, COST=6)
    pilot, record = binding.parents[1] / "pilot", json.loads(binding.read_text())
    assert (pilot / "DESIGN.json").read_bytes() == binding.with_name("DESIGN.json").read_bytes()
    assert set(record["workloads"]) == set(run.WORKLOAD_KEYS) and len(run.WORKLOAD_KEYS) == 6
    assert tables["PROFILE"]["planned_batches"].tolist() == [2, 1, 1] * 2
    seal, power = json.loads((pilot / "SEAL.json").read_text()), tables["OUTCOMES"]
    assert {"CALIBRATION.csv", "HOLD.csv", "HOLD_PAIRED.csv"} < set(seal["files"])
    assert not {"OUTCOMES.csv", "PAIRED.csv", "DELIVERED.csv"} & set(seal["files"])
    cutoffs = tables["CALIBRATION"].set_index(["frame", "metric"])["cutoff"]
    assert seal["cutoffs"] == {f"{frame}_{metric}".lower(): value for (frame, metric), value in cutoffs.items()}
    assert (power[CLASSES].sum(axis=1) == power["n_paths"]).all() and set(power["n_paths"]) == {3, 6}
    assert set(tables["HOLD"]["hold_bases"]) == {4} and set(tables["PAIRED"]["actual_bases"]) == {3}


@pytest.mark.parametrize("change", [
    dict(digest="0" * 64), dict(design="0" * 64), dict(seconds="nan"), dict(memory="0"), dict(ROOT=12), dict(RHO=0.5),
    dict(SIZES=dict(n_cal=20, n_hold=5, n_alt=3)), dict(altered="PROFILE.csv"), dict(altered="GEOMETRY.csv"),
    dict(record=dict(status="INCOMPLETE")), dict(record=dict(workloads={})), dict(record=dict(files={})),
    dict(record=dict(projected_seconds=math.nan)), dict(record=dict(peak_rss_mb=None))])
def test_the_gate_refuses_anything_but_the_reviewed_profile(gated, tmp_path, monkeypatch, change):
    """A changed digest, limit, plan, DEV file or binding field ends before any draw or output directory."""
    binding, change = tmp_path / "dev" / "BINDING.json", dict(change)
    shutil.copytree(gated[2].parent, binding.parent)
    if "altered" in change:
        (binding.parent / change.pop("altered")).write_text("altered\n")
    if "record" in change:
        binding.write_text(json.dumps(dict(json.loads(binding.read_text()), **change.pop("record"))))
    arguments = {name: change.pop(name) for name in ("digest", "design", "seconds", "memory") if name in change}
    for name, value in dict(SMALL, **change).items():
        monkeypatch.setattr(run, name, value)
    monkeypatch.setattr(run, "reference_rows", lambda *_: pytest.fail("a role was drawn"))
    with pytest.raises(SystemExit):
        run.main(pilot_arguments(binding, tmp_path / "refused", **arguments))
    assert not (tmp_path / "refused").exists()


@pytest.mark.parametrize("limit", [dict(seconds="1e-9"), dict(memory="1")])
def test_a_low_time_or_memory_ceiling_blocks_every_final_draw(gated, tmp_path, limit):
    """A projection above either ceiling writes the design and a BLOCKED status only."""
    output = tmp_path / "blocked"
    assert recorded(pilot_arguments(gated[2], output, **limit), code=3) == ["DESIGN", "STATUS"]
    status = json.loads((output / "STATUS.json").read_text())
    assert status["status"] == run.BLOCKED and not status["gate"]["passed"]


def test_a_limit_reached_during_the_pilot_stops_before_the_next_role(tmp_path, monkeypatch):
    """A resource stop before the first HOLD batch leaves the calibration tables and nothing later."""
    saved = []
    for name, value in SMALL.items():
        monkeypatch.setattr(run, name, value)

    def check(role):
        if role == "HOLD":
            raise run.ResourceLimit(role)

    with pytest.raises(run.ResourceLimit):
        run.run_pilot(tmp_path, lambda name, rows: saved.append(name), check)
    assert saved == ["INFORMATION", "GEOMETRY", "CALIBRATION"]


def test_the_declared_plan_is_frozen():
    """The plan holds the declared sizes, flip, shift, clock, principal contrast and map limit, and pins sources."""
    record = json.loads(json.dumps(run.design(), allow_nan=False))
    assert record["sizes"] == dict(n_cal=512, n_hold=1024, n_alt=128) and record["width"] == 20
    assert record["generator"]["correlation"] == 0.65 and len(set(sum(record["generator"]["pairs"], []))) == 8
    assert record["alternative"]["days"] == [126, 189] and record["alternative"]["signs"] == ["PLUS", "MINUS"]
    clock = record["clock"]
    assert (clock["length"], clock["score_start"], clock["loss_cap"], clock["onset_reset"]) == (375, 65, 64, False)
    assert record["contrasts"]["principal"] == ["FULL_MINUS_DIAGONAL", "CAPPED_LOSS", "BOTH"]
    assert record["geometry"]["limit"] == run.MAP_LIMIT and "K239" in record["not_run"]
    for path in (bridge_scores.__file__, i03.__file__):
        name = str(Path(path).resolve().relative_to(i03.REPO))
        assert record["code"][name] == run.file_digest(path)

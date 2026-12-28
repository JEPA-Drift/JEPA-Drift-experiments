"""Focused R29-L10 checks on toy views at toy keys; run `python -m pytest` from the root."""
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from experiments import dec27_l4_b01 as b01
from experiments import dec27_l4_f28_l03 as f28
from experiments import dec27_l4_input_center as ic
from experiments import dec28_l4_mechanism as me
from experiments import dec28_l4_r29_l04 as comp
from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0
from experiments.masked_night_data import CLEAN, DIAG, NORM, PRIVATE_SCALE_X2

PLAN, NORM_PLAN, COMMIT = me.PLANS[me.SYNTHETIC], tp.PLANS[tp.SYNTHETIC], "0123456789" * 4
IDENTITY = {"lock_sha256": "a" * 64, "code_commit": COMMIT, "device": "cpu"}
X2, TANGENT_STEP = PRIVATE_SCALE_X2, "ODD_TO_TANGENT"


def rows_of(table, **where):
    """Rows of one table with the given cells."""
    return table[np.logical_and.reduce([table[name] == value for name, value in where.items()])]


def only(table, **where):
    """The single row with the given cells."""
    found = rows_of(table, **where)
    assert len(found) == 1
    return found.iloc[0]


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """The complete toy run: its tables as published, its record and its private arrays."""
    path, inputs = tmp_path_factory.mktemp("r29l10"), me.toy_inputs()
    results, private = path / "results", path / "private"
    me.run_job(PLAN, NORM_PLAN, inputs, results=results, private=private, **IDENTITY)
    with np.load(private / me.ARRAYS_FILE) as stored:
        arrays = dict(stored)
    return SimpleNamespace(
        inputs=inputs, results=results, arrays=arrays, codes=pd.read_csv(results / "CODES.csv"),
        scores=pd.read_csv(results / "SCORES.csv"),
        run=json.loads((results / "RUN.json").read_text()))


def test_the_band_is_fresh_and_touches_no_accepted_role(monkeypatch):
    """The locked bases are the 32 requested ones, and a replicate of another role is refused."""
    plan = me.PLANS[me.FINAL]
    key = plan.keys[DIAG]
    assert (plan.world_id, key, me.bases(key)[-1]) == (101, (DIAG, 5051000, 32), 5051031)
    others = [b01.KEYS, f28.KEYS, ic.RESERVED, *comp.PLANS.values()]
    others += [other.keys for module in (ic, tg, tp) for other in module.PLANS.values()]
    used = {base for keys in others for found in keys.values() for base in me.bases(found)}
    assert not used & set(me.bases(key))
    me.check_band()
    monkeypatch.setitem(plan.keys, DIAG, tp.PLANS[tp.FINAL].keys[NORM])
    with pytest.raises(ValueError, match="^replicates of an accepted role is"):
        me.check_band()


def test_the_lock_binds_the_accepted_lineage(tmp_path):
    """The real tangents, encoders and NORM transforms are locked, and an edit is refused."""
    ready, path = tp.read_ready(), tmp_path / "LOCK.json"
    lock = me.make_lock(ready)
    rows = {row["view"]: row for row in ready["controls"] if row["center"] == "FIT1024"}
    assert lock["lineage"]["tangents"] == {
        view: rows[view]["tangent_sha256"] for view in ("JEPA", "RECONSTRUCTION", "PCA")}
    assert list(lock["norm"]["transforms"]) == list(tp.ARMS) and lock["norm"]["first"] == 4910000
    assert lock["final_roles_read"] == [] and lock["score"]["cuts"] == "NONE"
    path.write_text(json.dumps(lock))
    assert me.read_lock(path, lock["lock_sha256"], ready) == lock
    path.write_text(json.dumps({**lock, "limitations": []}))
    with pytest.raises(ValueError, match="^lock limitations is"):
        me.read_lock(path, lock["lock_sha256"], ready)
    changed = json.loads((me.POWER / "CAL.json").read_text())
    path.write_text(json.dumps({**changed, "lock_sha256": "f" * 64}))
    with pytest.raises(ValueError, match="^R29-L02 CAL identity is"):
        me.read_norm(path)


def test_published_results_are_quoted_with_their_own_setting(tmp_path):
    """Both tables come from the reports as printed, and a report without one is refused."""
    found = me.read_published()
    page, joint = found["F28-L09"], found["R29-L04"]
    assert (len(page["rows"]), len(joint["rows"])) == (6, 12)
    assert list(page["rows"][1].values()) == ["Odd JEPA8 Page", "178", "6", "49", "65.36"]
    assert list(joint["rows"][2].values()) == [
        "JEPA8", "Joint tail maximum", "97 / 3", "40", "104 / 7", "54", "119.68"]
    assert page["endpoint"] != joint["endpoint"] and page["odd_center"] != joint["odd_center"]
    for folder in ("dec28_l4_f28_l09", "dec28_l4_r29_l04"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "REPORT.md").write_text("# Another report\n")
    with pytest.raises(ValueError, match="no longer has the quoted table"):
        me.read_published(tmp_path)


def test_the_cells_are_paired_and_change_where_declared():
    """The shift is the generator one at ticks 126 to 189, and X2 doubles later private rows."""
    cells, shift = me.draw(PLAN)
    clean, scaled = cells[CLEAN, me.NULL], cells[X2, me.NULL]
    world = d0.make_world(e0.SEED, PLAN.world_id)
    target = d0.make_target(world, d0.MEAN, b01.KL)
    np.testing.assert_array_equal(shift, d0.target_moments(world, target)[0])
    base = d0.sample_rows(world, DIAG, 375, replicate=PLAN.keys[DIAG].first + 1)
    np.testing.assert_array_equal(clean[1], base)
    np.testing.assert_array_equal(scaled[:, 125:, 48:], 2.0 * clean[:, 125:, 48:])
    np.testing.assert_array_equal(scaled[..., :48], clean[..., :48])
    np.testing.assert_array_equal(scaled[:, :125], clean[:, :125])
    for condition in (CLEAN, X2):
        gap = cells[condition, me.SHIFT] - cells[condition, me.NULL]
        assert (np.flatnonzero(gap.any(axis=(0, 2))) + 1).tolist() == list(range(126, 190))
        np.testing.assert_allclose(gap[:, 125:189] - shift, 0.0, rtol=0.0, atol=1e-12)


def test_changes_follow_their_definitions(study):
    """One neural step, its response and its projection agree with a direct calculation."""
    inputs, cells = study.inputs, me.draw(PLAN)[0]
    view, center = inputs.views["JEPA"], inputs.center
    norm = tp.draw(NORM_PLAN, NORM, CLEAN, me.bases(NORM_PLAN.keys[NORM]))

    def codes(rows):
        """Odd and tangent codes (base, tick, 8) straight from their formulas."""
        flat = rows.reshape(-1, 64)
        odd = (view(flat) - view(2.0 * center - flat)) / 2.0
        tangent = (flat - center) @ inputs.tangents["JEPA"].jacobian
        return [part.reshape(*rows.shape[:2], 8) for part in (odd, tangent)]

    scale = codes(norm)[0].reshape(-1, 8).std(axis=0)
    null, moved = ([part[:, 125:189] / scale for part in codes(cells[X2, path])]
                   for path in (me.NULL, me.SHIFT))
    gap, length = null[1] - null[0], np.linalg.norm
    where = {"condition": X2, "view": "JEPA", "phase": me.EPISODE}
    row = only(study.codes, contrast=TANGENT_STEP, path=me.NULL, **where)
    size = np.sqrt(np.mean(gap ** 2))
    assert row["gap_rms"] == pytest.approx(size)
    assert row["gap_mean_square"] == pytest.approx(size ** 2)
    assert row["gap_relative"] == pytest.approx(size / np.sqrt(np.mean(null[0] ** 2)))
    assert row["gap_mean_norm"] == pytest.approx(length(gap.mean(axis=(0, 1))))
    spread = [np.cov(part.reshape(-1, 8).T, bias=True) for part in null]
    assert row["cov_change_norm"] == pytest.approx(length(spread[1] - spread[0]))
    odd, tangent = ((after - before).mean(axis=(0, 1)) for after, before in zip(moved, null))
    row = only(study.codes, contrast=TANGENT_STEP, path=me.RESPONSE, **where)
    assert row["gap_mean_norm"] == pytest.approx(length(tangent - odd))
    assert row["mean_cosine"] == pytest.approx(odd @ tangent / length(odd) / length(tangent))
    row = only(study.codes, contrast=me.TO_SHIFT, kind="ODD", **where)
    assert row["gap_mean_norm"] == pytest.approx(length(odd))
    assert row["generator_projection"] == pytest.approx(odd @ tangent / length(tangent))


def test_the_affine_control_changes_by_one_constant(study):
    """PCA steps leave moments and responses alone, and a curved PCA view is refused."""
    steps = study.codes[study.codes["contrast"].isin(list(me.STEPS))]
    control = rows_of(steps, view="PCA")
    assert len(control) == 18 and (control["gap_centered_rms"] < 1e-9).all()
    assert (control["cov_change_norm"] < 1e-9).all()
    assert (rows_of(control, contrast=TANGENT_STEP)["gap_rms"] < 1e-9).all()
    assert (rows_of(steps, view="JEPA", contrast=TANGENT_STEP)["gap_centered_rms"] > 1e-3).all()
    shifted = rows_of(study.codes, contrast=me.TO_SHIFT)
    linear = shifted[(shifted["view"] == "PCA") | (shifted["kind"] == "TANGENT")]
    np.testing.assert_allclose(linear["generator_projection_ratio"], 1.0, rtol=1e-9)
    inputs = study.inputs
    curved = inputs._replace(views={**inputs.views, "PCA": inputs.views["JEPA"]})
    with pytest.raises(ValueError, match="^PCA8 is not affine"):
        me.measure(PLAN, curved, me.fit_norm(NORM_PLAN, inputs)[0])


def test_a_zero_generator_direction_has_no_projection():
    """A zero direction keeps its label and norm, and its projection is missing, not zero."""
    found = me.along_generator(np.ones((2, 3, 8)), np.zeros(8))
    assert found == {
        "generator_access": "PRIVILEGED_GENERATOR_TARGET", "generator_tangent_norm": 0.0,
        "generator_projection": None, "generator_projection_ratio": None}


def test_score_drifts_are_paired_and_start_at_tick_65(study):
    """Stored codes give the stored scores, and each drift is a score gain per tick and base."""
    name, paths = "ODD_JEPA8", {}
    fit = me.fit_norm(NORM_PLAN, study.inputs)[0][name]
    for path in (me.NULL, me.SHIFT):
        codes, paths[path] = (study.arrays[f"{name}-{X2}-{path}-{part}"]
                              for part in ("codes", "scores"))
        np.testing.assert_array_equal(tp.score(name, fit, codes), paths[path])
    where = {"condition": X2, "view": "JEPA", "kind": "ODD"}
    row = only(study.scores, record="BLOCK", path=me.NULL, phase=me.POST, **where)
    null, moved = paths[me.NULL], paths[me.SHIFT]
    assert row["drift"] == pytest.approx(((null[:, 374] - null[:, 188]) / 186).mean())
    row = only(study.scores, contrast=me.TO_SHIFT, phase=me.EPISODE, **where)
    assert row["drift"] == pytest.approx(((moved[:, 188] - null[:, 188]) / 64).mean())
    early = rows_of(study.scores, phase=me.PRE)
    assert set(early["first_tick"]) == {65} and set(early["equal_in"]) == {"ALL_CELLS"}


def test_every_block_is_tabled_without_a_detection_outcome(study):
    """Row counts are complete, no outcome column exists and the record keeps the limits."""
    for table, expected in ((study.codes, (63, 90)), (study.scores, (81, 132))):
        assert tuple((table["record"] == kind).sum() for kind in ("BLOCK", "CHANGE")) == expected
        assert not [name for name in table for word in ("recall", "risk", "boundary", "alarm")
                    if word in name]
        assert set(table["n_base"]) == {4}
    run = study.run
    assert {path.name for path in study.results.iterdir()} == {
        "CODES.csv", "SCORES.csv", "RUN.json"}
    assert run["claims"] == me.CLAIMS and run["limitations"] == list(me.LIMITATIONS)
    assert run["arms"]["ODD_PCA8"]["origin"] == me.ADDED_ARM
    assert run["arms"]["RAW_PCA8"]["origin"] == me.OWN_ARM
    for table in run["tables"].values():
        data = (study.results / table["file"]).read_bytes()
        assert e0._sha256(data) == table["sha256"]


def test_a_leak_or_another_norm_stops_the_run(study, tmp_path, monkeypatch):
    """Codes that read other rows fail, and a changed NORM stops before a DIAG row is drawn."""
    inputs, curved = study.inputs, study.inputs.views["JEPA"]
    fits, norm = me.fit_norm(NORM_PLAN, inputs)
    leaking = inputs._replace(views={
        **inputs.views, "JEPA": lambda rows: curved(rows) + rows.mean()})
    with pytest.raises(ValueError, match="^RAW_JEPA8 codes differ before"):
        me.measure(PLAN, leaking, fits)
    monkeypatch.setattr(me, "draw", None)
    with pytest.raises(ValueError, match="^R29-L02 NORM input_sha256 is"):
        me.run_job(PLAN, NORM_PLAN, inputs, results=tmp_path / "results",
                   private=tmp_path / "private", norm={**norm, "input_sha256": "other"},
                   **IDENTITY)


def test_the_run_command_uses_the_locked_plan_and_norm(tmp_path, monkeypatch):
    """lock draws no NORM or DIAG row, and run refuses a wrong digest or a repository place."""
    lock, calls = tmp_path / "LOCK.json", []
    monkeypatch.setattr(tp, "draw", None)
    assert me.main(["lock", "--output", str(lock)]) == 0
    body = json.loads(lock.read_text())
    monkeypatch.setattr(me, "load_inputs", lambda *args, **options: "INPUTS")
    monkeypatch.setattr(me, "run_job", lambda *args, **options: calls.append((args, options)))
    monkeypatch.setattr(me, "report", lambda tables: None)
    options = {
        "lock": lock, "lock-sha256": body["lock_sha256"], "source-csv": "l05.csv",
        "checkpoint-dir": "l13", "tangents": "tangents.npz", "device": "cuda:0",
        "code-commit": COMMIT, "results-dir": tmp_path / "results",
        "private-dir": tmp_path / "private"}

    def command(**changed):
        """Command line of stage run with some options replaced."""
        found = {**options, **{name.replace("_", "-"): value for name, value in changed.items()}}
        return ["run", *(text for name, value in found.items()
                         for text in (f"--{name}", str(value)))]

    with pytest.raises(SystemExit):
        me.main(command(private_dir=tp.ROOT / "r29-l10-private"))
    with pytest.raises(ValueError, match="^published lock sha256 is"):
        me.main(command(lock_sha256="f" * 64))
    assert calls == [] and me.main(command()) == 0
    (args, found), = calls
    assert args == (me.PLANS[me.FINAL], tp.PLANS[tp.FINAL], "INPUTS")
    assert found["norm"] == body["norm"] and found["lock_sha256"] == body["lock_sha256"]


def test_the_synthetic_stage_draws_no_final_role(monkeypatch, capsys):
    """The toy command reads NORM and DIAG rows of the toy world and prints both steps."""
    drawn, sample = set(), d0.sample_rows

    def record(world, role, n, *, replicate=0):
        """Note the generator coordinates and draw."""
        drawn.add((world.world_id, role))
        return sample(world, role, n, replicate=replicate)

    monkeypatch.setattr(d0, "sample_rows", record)
    monkeypatch.setattr(d0, "sample_pair", None)
    assert me.main(["synthetic"]) == 0
    assert drawn == {(e0.SMOKE.world_id, role) for role in (DIAG, NORM)}
    assert capsys.readouterr().out.count(" RAW_TO_ODD ") == 24

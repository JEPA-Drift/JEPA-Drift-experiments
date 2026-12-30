"""Focused ML05 runner checks in the toy world; run `python -m pytest`. Nothing is evidence."""
import json
import shutil
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import dec27_l4_b02 as b02
from experiments import dec27_l4_b03_scores as kernels
from experiments import dec28_l4_tangent_power as tp
from experiments import dec29_l4_ml02 as ml02
from experiments import dec29_l4_ml05 as ml05
from experiments import dec29_l4_ml05_run as run
from experiments import masked_night_monitor as monitor
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, NORM, PRE_DEV, PRETRAIN, PRIVATE_SCALE_X2)

OLD_CLOCK = (
    (tp, "draw"), (tp, "score"), (ml02, "partition"), (ml02, "losses"), (ml02, "outcome"),
    (ml02, "alt_contrast"), (ml02, "rank_cut"), (monitor, "alarm_outcomes"))


def preflight(**changes):
    """Bytes of a toy preflight record; it clears nothing outside these tests."""
    return json.dumps({
        "schema": run.PREFLIGHT_SCHEMA, "status": run.CLEAR, "world_id": ml05.WORLD_ID,
        "band": [ml05.BAND.start, ml05.BAND.stop], "searched": ["TEST_FIXTURE"], "world_uses": [],
        "band_uses": [], "checked_by": "TEST_FIXTURE",
        "checked_at": "2026-01-01T00:00:00+00:00", **changes}).encode()


def load(path):
    """Content of one JSON record."""
    return json.loads(path.read_text())


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """One toy run through every stage, with every function of the 375-tick clock forbidden."""
    root = tmp_path_factory.mktemp("ml05")
    places = {"run_dir": root / "run", "private_dir": root / "private"}
    with pytest.MonkeyPatch.context() as patch:
        for owner, name in OLD_CLOCK:
            patch.setattr(owner, name, lambda *args, _name=name, **kw: pytest.fail(_name))
        lock = run.open_run(run.SMOKE, preflight(), **places)
        record = run.fit_run(run.SMOKE, lock, device="cpu", **places)
        rows = run.run_final(run.SMOKE, lock, device="cpu", **places)
    return SimpleNamespace(lock=lock, record=record, rows=rows, places=places, **places)


def clone(study, root):
    """Copy of the fits and the lock of the toy run, without any later stage."""
    places = {"run_dir": root / "run", "private_dir": root / "private"}
    places["run_dir"].mkdir()
    places["private_dir"].mkdir()
    for name in (ml02.LOCK, run.FIT_FILE, run.PREFLIGHT_FILE):
        shutil.copy(study.run_dir / name, places["run_dir"])
    shutil.copytree(study.private_dir / run.STATES, places["private_dir"] / run.STATES)
    return places


def prepare(study):
    """(job, NORM rows, code record) of the toy run."""
    return run.prepare(run.SMOKE, study.lock, device="cpu", **study.places)


def test_no_stage_runs_without_a_clear_recorded_preflight(tmp_path):
    """A wrong digest, another band, a found use or a later check is refused before any file."""
    now = 1.8e9
    data = preflight()
    run.check_preflight(data, ml02.e0._sha256(data), now)
    with pytest.raises(ValueError, match="preflight sha256"):
        run.check_preflight(data, "0" * 64, now)
    for changes in ({"world_id": 152}, {"band": [0, 1]}, {"band_uses": ["a.py"]}, {"searched": []},
                    {"status": "OPEN"}, {"checked_by": ""}, {"extra": 1},
                    {"checked_at": "2099-01-01T00:00:00+00:00"},
                    {"checked_at": "2026-01-01T00:00:00"}):
        data = preflight(**changes)
        with pytest.raises(ValueError, match="preflight"):
            run.check_preflight(data, ml02.e0._sha256(data), now)
    places = ["--run-dir", str(tmp_path / "run"), "--private-dir", str(tmp_path / "private")]
    with pytest.raises(SystemExit):
        run.main(["smoke", *places])
    (tmp_path / "bad.json").write_bytes(preflight(status="OPEN"))
    with pytest.raises(ValueError, match="preflight sha256"):
        run.main(["smoke", *places, "--preflight", str(tmp_path / "bad.json"),
                  "--preflight-sha256", "0" * 64])
    assert not (tmp_path / "run").exists()


def test_roles_are_disjoint_and_an_overlap_is_refused(monkeypatch):
    """Main, smoke and canary share no replicate, and the rows are those of ml05."""
    specs = run.spec_for("AIM"), run.SMOKE, run.CANARY
    used = [base for spec in specs for role in ml05.OFFSETS for base in run.bases_of(spec, role)]
    assert len(set(used)) == len(used) and set(used) <= set(ml05.BAND)
    for spec in (*specs, run.spec_for("PILOT")):
        run.check_streams(spec)
    with monkeypatch.context() as patch:
        patch.setattr(ml05, "WORLD_ID", run.SMOKE.world)
        toy = run.SMOKE._replace(first=ml05.BAND.start)
        for role in (PRETRAIN, PRE_DEV, ml05.CENTER_FIT):
            np.testing.assert_array_equal(run.null_rows(toy, role, 5), ml05.null_rows(role, 5))
    with pytest.raises(ValueError, match="n_base"):
        run.check_streams(run.SMOKE._replace(counts=run._counts(4, 9001, 4, 4)))
    monkeypatch.setitem(ml05.OFFSETS, HOLD, ml05.OFFSETS[CAL])
    with pytest.raises(ValueError, match="distinct replicates"):
        run.check_streams(run.SMOKE)


def test_ticks_ties_and_the_partition_follow_the_custom_clock():
    """A tie is no alarm, ticks 81 to 144 are useful, and tick 180 is the last one."""
    cut = monitor.Threshold(1.0, 0.05, 0.05, (CLEAN,), {CLEAN: 1.0}, 20, run.TICKS)
    scores = np.zeros((9, run.TICKS))
    scores[0] = 1.0
    for row, tick in enumerate((65, 80, 81, 144, 145, 180), start=1):
        scores[row, tick - 1] = 1.5
    scores[7, 69:] = np.nan
    hits = monitor.first_alarms(scores, cut)
    assert hits.tolist() == [-1, 65, 80, 81, 144, 145, 180, 0, -1]
    quiet = np.full(9, -1)
    found = run.outcome(hits, quiet)
    assert [found[f"n_{part}"] for part in ("prealarm", "useful", "late", "miss", "invalid")] == [
        2, 2, 2, 2, 1]
    assert found["status"] == ml02.WITHHELD == run.alt_contrast(hits, quiet)["status"]
    valid = np.delete(hits, 7)
    found = run.alt_contrast(valid, quiet[:8])
    assert found["net_useful"] == 2 and found["L64"]["delta"] == -63.0 / 8
    assert found["L64"]["n_base"] == 8 and found["both_useful_timing"] is None
    with pytest.raises(ValueError, match="horizon"):
        monitor.first_alarms(np.zeros((1, 181)), cut)


def test_the_cut_is_the_larger_strict_rank_of_both_conditions():
    """Twenty bases give k = 1, so the cut is the larger maximum, and a zero cut is refused."""
    maxima = {CLEAN: np.arange(1.0, 21.0), PRIVATE_SCALE_X2: np.arange(2.0, 22.0)}
    cut = run.rank_cut("ARM", maxima, range(20))
    fields = run.cut_fields("ARM", cut)
    assert (fields["boundary"], fields["k"], fields["ascending_rank"]) == (21.0, 1, 20)
    assert fields["binding"] == [PRIVATE_SCALE_X2] and fields["ticks"] == 180
    with pytest.raises(ValueError, match="positive cut"):
        run.rank_cut("ARM", {**maxima, CLEAN: np.append(np.zeros(19), -1.0)}, range(20))


def test_page_scores_are_the_locked_kernel_and_causal(study, monkeypatch):
    """Scores equal the B03 kernel, start at tick 65, and a look ahead stops the run."""
    job = prepare(study)[0]
    paths = ml05.draw_paths(job.world, NORM, CLEAN, run.bases_of(run.SMOKE, NORM))
    codes = run.encode(job.views, job.center, paths, job.fits)[0]
    for arm, fit in job.fits.items():
        scores = run.page_scores(arm, fit, codes[arm])
        np.testing.assert_array_equal(
            scores, kernels.score_arm(kernels.DIAGONAL, b02.diagonal(fit, codes[arm])).path)
        assert scores.shape == (4, 180) and not scores[:, :64].any()
        with pytest.raises(ValueError, match="to 180 only"):
            run.page_scores(arm, fit, codes[arm][:, :179])
    run.check_causal(job)
    original = run.page_scores
    monkeypatch.setattr(run, "page_scores", lambda *args: original(*args)[:, ::-1])
    with pytest.raises(ValueError, match="reads rows after tick 65"):
        run.check_causal(job)


def test_every_stage_is_chained_paired_and_complete(study):
    """HOLD names CAL, ALT names both, twins agree before the change and risks stand beside."""
    records = {stage: load(study.run_dir / f"{stage}.json") for stage in (NORM, CAL, HOLD, ALT)}
    digest = {stage: ml02.e0._sha256((study.run_dir / f"{stage}.json").read_bytes())
              for stage in records}
    assert records[CAL]["norm_sha256"] == digest[NORM]
    assert records[ALT]["cal_sha256"] == records[HOLD]["cal_sha256"] == digest[CAL]
    assert records[ALT]["hold_sha256"] == digest[HOLD]
    assert {record["scope"] for record in records.values()} == {run.EXCLUDED}
    rows = records[ALT]["contrasts"]
    roles = {(row["reading_role"], row["condition"]): (row["left"], row["right"]) for row in rows
             if row["reading_role"] in ("PRIMARY", "COMPANION")}
    assert roles == {("PRIMARY", PRIVATE_SCALE_X2): ml05.PRIMARY_PAIR,
                     ("COMPANION", CLEAN): ml05.PRIMARY_PAIR}
    for row in rows:
        assert set(row["hold_risk"]) == {CLEAN, PRIVATE_SCALE_X2}
        assert "tango95" in row["hold_risk"][CLEAN] and row["L64"]["n_base"] == 4
        assert (row["caveat"] is None) == row["risk_criterion_met"]
    with np.load(study.private_dir / f"{ALT}.npz") as stored:
        for arm in records[CAL]["cuts"]:
            for condition in (CLEAN, PRIVATE_SCALE_X2):
                changed, twin = (stored[f"{arm['arm']}-{condition}-{change}"]
                                 for change in (run.CHANGED, run.TWIN))
                early = [np.where((hits > 0) & (hits < 81), hits, -1) for hits in (changed, twin)]
                np.testing.assert_array_equal(*early)


def test_the_fit_record_has_the_matched_work_and_the_code_diagnostics(study):
    """Updates and shared digests are equal, and KL, rank and active units are logged."""
    fits, codes = study.record["fits"], load(study.run_dir / f"{NORM}.json")["codes"]
    assert {fit["updates"] for fit in fits.values()} == {run.SMOKE.recipe.updates}
    for name in run.SHARED:
        assert len({fit["digests"][name] for fit in fits.values()}) == 1
    last = fits[ml05.VAE]["log"][-1]
    assert len(last["kl"]) == 8 and {"rank", "active_units", "noise_fraction"} <= set(last)
    assert fits[ml05.AE]["log"][-1]["kl"] is None
    assert set(codes) >= {"AE8", "VAE8", "JEPA_POOLED8", "PCA8"}
    usable = study.record["control"] == ml05.USABLE
    assert ("STOCHASTIC_AE8" in codes) == usable
    assert any(row["reading_role"] == "CONTROL" for row in study.rows) == usable


@pytest.mark.parametrize("damage, message", (
    ("absent", "missing arms: VAE"), ("incomplete", "missing arms: AE"),
    ("mixed", "VAE shared inputs"), ("state", "AE file"), ("lock", "fit record identity")))
def test_the_gate_refuses_a_missing_arm_or_a_mixed_source(
        damage, message, study, tmp_path, monkeypatch):
    """Every refusal comes before a NORM, CAL, HOLD or ALT row is drawn."""
    places, lock = clone(study, tmp_path), study.lock
    path = places["run_dir"] / run.FIT_FILE
    body = load(path)
    if damage == "absent":
        del body["fits"][ml05.VAE]
    elif damage == "incomplete":
        body["fits"][ml05.AE]["status"] = "INCOMPLETE_NONFINITE"
    elif damage == "mixed":
        body["fits"][ml05.VAE]["digests"]["pretrain"] = "0" * 64
    elif damage == "state":
        with open(places["private_dir"] / run.STATES / f"{ml05.AE}.pt", "ab") as file:
            file.write(b"0")
    else:
        lock = "0" * 64
    path.write_text(json.dumps(body))
    monkeypatch.setattr(ml05, "draw_paths", lambda *args, **kw: pytest.fail("drew a path"))
    with pytest.raises(ValueError, match=message):
        run.run_final(run.SMOKE, lock, device="cpu", **places)


def test_a_collapsed_coordinate_is_kept_or_stops_the_primary_arm(study, tmp_path, monkeypatch):
    """A small coordinate keeps its place, and a constant one withholds the whole arm."""
    job, frozen_views = prepare(study)[0], ml05.frozen_views

    def changed(scale, views):
        """The views with the last VAE coordinate scaled about one."""
        def codes(rows, view=views["VAE8"]):
            found = view(rows)
            found[:, -1] = 1.0 + scale * found[:, -1]
            return found
        return {**views, "VAE8": ml05.View("VAE8", "", codes)}

    fits, rows = run.fit_norm(run.SMOKE, changed(1e-2, job.views), job.center)
    assert "ODD_VAE8" in fits and {row["n_active"] for row in rows} == {8}
    places = clone(study, tmp_path)
    monkeypatch.setattr(ml05, "frozen_views", lambda *args, **kw: changed(
        0.0, frozen_views(*args, **kw)))
    with pytest.raises(ValueError, match="constant NORM column: ODD_VAE8"):
        run.run_final(run.SMOKE, study.lock, device="cpu", **places)
    norm = load(places["run_dir"] / f"{NORM}.json")
    assert {row["arm"] for row in norm["arms"] if row["status"] == run.COLLAPSED} == {
        "ODD_VAE8", "RAW_VAE8"}
    assert list(ml05.PRIMARY_PAIR) in norm["withheld_pairs"]
    assert not (places["run_dir"] / f"{CAL}.json").exists()


def test_a_failed_risk_criterion_has_an_explicit_caveat():
    """Both conditions must pass before a row loses the caveat, and nothing is dropped."""
    place = {"left": "A", "right": "B"}
    row = {**place, "condition": CLEAN, "status": "COMPLETE"}
    good = {"status": "COMPLETE", "reading": "EQUIVALENT_WITHIN_ONE_POINT"}
    bad, invalid = {**good, "reading": "RISK_MISMATCH"}, {"status": ml02.WITHHELD}
    for second, statement, caveat in ((good, run.DESCRIPTIVE, None),
                                      (bad, run.NO_ORDERING, run.CAVEAT),
                                      (invalid, ml02.WITHHELD, run.INVALID_CAVEAT)):
        hold = [{**place, "condition": CLEAN, **good},
                {**place, "condition": PRIVATE_SCALE_X2, **second}]
        found, = run.beside_risk([row], hold)
        assert (found["statement"], found["caveat"]) == (statement, caveat)
        assert found["risk_criterion_met"] == (second is good)


def test_costs_alone_choose_the_tier_and_the_lock_binds_it(tmp_path):
    """The ladder reads seconds only, and the lock refuses another canary, tier or file."""
    data = preflight()
    canary = {
        "schema": run.SCHEMA, "status": run.COSTS_ONLY, "device": "cpu",
        "preflight_sha256": ml02.e0._sha256(data), "versions": ml02.l07.versions(),
        "sources": run.sources(), "chunk_bases": 32, "chunk_seconds": {CAL: 1.0, ALT: 2.0},
        "setup_seconds": 5.0, "fit_seconds": 100.0}
    assert run.choose_tier(canary, 392.0)[0].tier == "AIM"
    assert run.choose_tier(canary, 391.0)[0].tier == "PILOT"
    with pytest.raises(ValueError, match="no tier fits"):
        run.choose_tier(canary, 201.0)
    args = SimpleNamespace(canary=tmp_path / "canary.json", budget_seconds=300.0,
                           run_dir=tmp_path / "run", private_dir=tmp_path / "private")
    freeze = ml02.datetime.fromisoformat(ml02.EVIDENCE_FREEZE).timestamp()
    args.canary.write_text(json.dumps({**canary, "sources": {}}))
    with pytest.raises(ValueError, match="canary sources"):
        run.lock_run(args, data, freeze - 3600.0)
    args.canary.write_text(json.dumps(canary))
    with pytest.raises(ValueError, match="freeze has passed"):
        run.lock_run(args, data, freeze)
    digest = run.lock_run(args, data, freeze - 3600.0)
    spec, lock = run.read_lock(args.run_dir, digest, freeze)
    assert spec == run.spec_for("PILOT") and lock["available_seconds"] == 300.0
    assert lock["clock"] == {"ticks": 180, "first_score_tick": 65, "first_changed_tick": 81,
                             "last_changed_tick": 144, "cap": 64}
    with pytest.raises(ValueError, match="lock sha256"):
        run.read_lock(args.run_dir, "0" * 64, freeze)
    (args.run_dir / run.PREFLIGHT_FILE).write_bytes(data + b" ")
    with pytest.raises(ValueError, match="preflight sha256"):
        run.read_lock(args.run_dir, digest, freeze)


def test_the_excluded_canary_keeps_costs_and_no_outcome(tmp_path):
    """A toy recipe is fitted and timed, the control is always priced, and no score is kept."""
    spec = run.CANARY._replace(recipe=run.SMOKE.recipe, architecture=run.SMOKE.architecture,
                               chunk=2, counts=run._counts(4, 4, 1, 4))
    places = {"run_dir": tmp_path / "run", "private_dir": tmp_path / "private"}
    found = run.run_canary(spec, preflight(), device="cpu", **places)
    assert found["status"] == run.COSTS_ONLY and set(found["chunk_seconds"]) == {CAL, ALT}
    assert found["n_scored_arms"] == 7 and run.CANARY.world != ml05.WORLD_ID
    assert sorted(path.name for path in places["run_dir"].iterdir()) == sorted(
        (ml02.LOCK, run.PREFLIGHT_FILE, run.FIT_FILE, ml02.CANARY_FILE))

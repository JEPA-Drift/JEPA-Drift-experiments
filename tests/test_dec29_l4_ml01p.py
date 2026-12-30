"""Focused ML01-P checks on toy ML02 parents; run `python -m pytest`. Nothing here is evidence."""
import json
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import dec29_l4_ml01 as ml01
from experiments import dec29_l4_ml01p as ml01p
from experiments import dec29_l4_ml02 as ml02
from experiments import masked_night_monitor as monitor
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, PRIVATE_SCALE_X2
from experiments.masked_night_reconstruction import RECONSTRUCTION

WORLD, (FIRST, SECOND) = ml02.l07.SMOKE_WORLD, ml01p.SMOKE.cells
ARCHIVED, OTHER = ml02.Cell(WORLD, 0, 0), WORLD + 1
PLANNED = ml02.SMOKE._replace(n_draws=2, firsts={
    WORLD: ml02.SMOKE.firsts[WORLD], OTHER: ml02.CANARY.firsts[WORLD]})
SPARSE = ml01p.SMOKE._replace(firsts={
    WORLD: ml01p.SMOKE.firsts[WORLD], OTHER: ml01p.CANARY.firsts[WORLD]})
DERIVATIVE = (
    (ml02, "_qualify"), (ml02, "qualify_tangent"), (ml02, "check_fits"), (ml02, "load_job"),
    (ml02, "encode"), (ml02, "run_world"), (tg, "neural_control"), (tg, "differentiate"),
    (tg, "jacobian"), (tg, "central_difference"), (tg, "make_tangent"), (tg, "tangent_codes"))


def load(path):
    """Content of one JSON record."""
    return json.loads(path.read_text())


def digests(*folders):
    """SHA-256 of every file below some directories."""
    return {str(path): ml02.e0._sha256(path.read_bytes())
            for folder in folders for path in sorted(folder.rglob("*")) if path.is_file()}


def forbid(patch, places):
    """Make every named function fail the test when it is called."""
    for owner, name in places:
        patch.setattr(owner, name, lambda *args, _name=name, **kw: pytest.fail(f"called {_name}"))


def seal(spec, lock, rows):
    """ml01p.Parent from a receipt file with these rows, as it is sealed outside the run."""
    data = json.dumps({
        "schema": ml01p.RECEIPT_SCHEMA, "status": ml01p.SEALED, "parent_schema": ml02.SCHEMA,
        "parent_lock_sha256": lock, "cells": rows}).encode()
    return ml01p.make_parent(spec, lock, data, ml02.e0._sha256(data))


def receipts(run, cells):
    """Receipt rows of some archived cells of an ML02 run."""
    return [ml01p.receipt_of((run / f"{cell.name}.json").read_bytes()) for cell in cells]


@pytest.fixture(scope="module")
def original(tmp_path_factory):
    """Passing ML02 smoke run, the reference of every shared output."""
    root = tmp_path_factory.mktemp("ml02")
    run, private = root / "run", root / "private"
    assert ml02.main(["smoke", "--run-dir", str(run), "--private-dir", str(private)]) == 0
    return SimpleNamespace(run=run, private=private)


@pytest.fixture(scope="module")
def blocked(tmp_path_factory):
    """The same ML02 fits with a derivative failure injected, so that ML02 itself is blocked."""
    root = tmp_path_factory.mktemp("blocked")
    run, private = root / "run", root / "private"
    withheld = tg.Derivative(None, {"status": tg.UNSTABLE, "limitation": "INJECTED_BY_FIXTURE"})
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ml02, "qualify_tangent", lambda *args: withheld)
        lock = ml02.open_run(ml02.SMOKE, run, private)
        for cell in ml02.SMOKE.cells:
            found = ml02.fit_cell(
                ml02.SMOKE, cell, lock, device="cpu", run_dir=run, private_dir=private)
            assert found["status"] == tg.UNSTABLE
    return SimpleNamespace(run=run, private=private, lock=lock)


@pytest.fixture(scope="module")
def study(blocked, tmp_path_factory):
    """ML01-P smoke run on the blocked parent, with every derivative function forbidden."""
    root, draws, draw = tmp_path_factory.mktemp("ml01p"), [], tp.draw
    places = {"run_dir": root / "run", "private_dir": root / "private"}
    parent = seal(ml02.SMOKE, blocked.lock, receipts(blocked.run, ml02.SMOKE.cells))
    design = ml01p.Study(ml01p.SMOKE, parent)
    before = digests(blocked.run, blocked.private)

    def logged(plan, role, *args):
        """Note the role and the stage records that exist, then draw."""
        stages = {path.stem.split("-")[1] for path in places["run_dir"].glob(f"W{WORLD}-[NCHA]*")}
        draws.append((role, stages))
        return draw(plan, role, *args)

    with pytest.MonkeyPatch.context() as patch:
        forbid(patch, DERIVATIVE)
        patch.setattr(tp, "draw", logged)
        lock = ml01p.open_run(design, **places)
        records = {cell: ml01p.adopt_cell(
            design, cell, lock, device="cpu", parent_run=blocked.run,
            parent_private=blocked.private, **places) for cell in ml01p.SMOKE.cells}
        ml01p.run_world(design, WORLD, lock, device="cpu", **places)
    assert digests(blocked.run, blocked.private) == before
    return SimpleNamespace(design=design, places=places, lock=lock, records=records, draws=draws,
                           **places)


@pytest.fixture(scope="module")
def sparse(tmp_path_factory):
    """A parent that planned eight cells and archived one, then both worlds scored here."""
    root = tmp_path_factory.mktemp("sparse")
    run, states = root / "parent", root / "states"
    places = {"run_dir": root / "run", "private_dir": root / "private"}
    withheld = tg.Derivative(None, {"status": tg.UNSTABLE, "limitation": "INJECTED_BY_FIXTURE"})
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ml02, "SMOKE", PLANNED)
        patch.setattr(ml02, "qualify_tangent", lambda *args: withheld)
        planned = ml02.open_run(PLANNED, run, states)
        ml02.fit_cell(PLANNED, ARCHIVED, planned, device="cpu", run_dir=run, private_dir=states)
        forbid(patch, DERIVATIVE)
        parent, before = seal(PLANNED, planned, receipts(run, [ARCHIVED])), digests(run, states)
        checks = ml01p.check_archive(parent, run, states, "cpu")
        design = ml01p.Study(SPARSE, parent)
        lock, records = ml01p.open_run(design, **places), {}
        for cell in SPARSE.cells:
            if cell == ARCHIVED:
                records[cell] = ml01p.adopt_cell(
                    design, cell, lock, device="cpu", parent_run=run, parent_private=states,
                    **places)
            else:
                records[cell] = ml01p.fit_cell(design, cell, lock, device="cpu", **places)
        for world in SPARSE.firsts:
            ml01p.run_world(design, world, lock, device="cpu", **places)
    assert digests(run, states) == before
    return SimpleNamespace(design=design, parent=parent, checks=checks, lock=lock, records=records,
                           run=run, states=states, places=places)


def load_job(study):
    """A fresh (job, NORM rows, attempts) of the smoke run."""
    return ml01p.prepare(study.design, WORLD, study.records, device="cpu",
                         private_dir=study.private_dir)


def test_the_design_asks_nothing_of_a_derivative_or_of_the_other_world(tmp_path):
    """No arm is a tangent, the roles are fixed, and a gate names the cells of its world only."""
    assert {arm.kind for arm in ml01p.ARMS.values()} == {tp.ODD, tp.RAW}
    assert ml01p.PRIMARY_PAIR == ("ODD_JEPA8", "ODD_ROW_DERANGED_JEPA8")
    assert ml02.PRIMARY_PAIR == ("TANGENT_JEPA8", "ODD_JEPA8")
    roles = [ml01p.reading_role(pair, condition, cal) for pair, condition, cal in (
        (ml01p.PRIMARY_PAIR, PRIVATE_SCALE_X2, CAL), (ml01p.PRIMARY_PAIR, CLEAN, CAL),
        (ml01p.KEY_SECONDARY_PAIR, PRIVATE_SCALE_X2, CAL),
        (ml01p.PRIMARY_PAIR, PRIVATE_SCALE_X2, ml02.CAL_B))]
    assert roles == ["PRIMARY", "COMPANION", "KEY_SECONDARY", "CAL_SENSITIVITY"]
    main = ml01p.Study(ml01p.spec_for("ONE_DRAW_TWO_SEEDS", "AIM"))
    with pytest.raises(ValueError, match="W151-D0-I0 absent, W151-D0-I1 absent$"):
        ml01p.check_fits(main, 151, "0" * 64, tmp_path, tmp_path)
    found = ml01p.design(main)
    assert found["teacher_columns"]["visible"] == 44 and found["teacher_columns"]["teacher"] == 64
    assert found["original_primary"]["pair"] == list(ml02.PRIMARY_PAIR)


def test_streams_are_fresh_in_every_run_type():
    """All roles are disjoint, stay in the new band and are named by no other source."""
    largest = ml01p.spec_for("TWO_DRAWS_TWO_SEEDS", "AIM")
    used = [base for spec in (largest, ml01p.SMOKE, ml01p.CANARY) for base in ml02.replicates(spec)]
    assert len(set(used)) == len(used) and set(used) <= set(ml01p.BAND)
    for tier, counts in ml01p.LADDER:
        ml01p.check_streams(ml01p.spec_for(tier, counts))
    assert largest.counts[CAL] == largest.counts[ml02.CAL_B] == 2048
    with pytest.raises(ValueError, match="historical band"):
        ml01p.check_streams(ml01p.SMOKE._replace(firsts={WORLD: ml02.BAND.start}))
    literal = re.compile(r"(?<![\w.])18_?6\d{2}_?\d{3}(?!\w|\.\d)")
    own = {Path(ml01p.__file__).name, Path(__file__).name}
    assert [path.name for folder in ("experiments", "tests")
            for path in (tp.ROOT / folder).rglob("*.py")
            if path.name not in own and literal.search(path.read_text(encoding="utf-8"))] == []


def test_a_blocked_parent_is_scored_here_and_stays_blocked_there(study, blocked):
    """Both cells verify without a derivative, and ML02 still refuses its own run."""
    with pytest.raises(ValueError, match=f"gated.*{tg.UNSTABLE}"):
        ml02.check_fits(ml02.SMOKE, blocked.lock, blocked.run, blocked.private)
    for cell, record in study.records.items():
        assert record["status"] == ml01p.VERIFIED and record["origin"] == ml01p.ADOPTED
        assert record["parent"]["tangent_status"] == tg.UNSTABLE
        assert record["training"]["fixed_points"] == 0
        assert sorted(path.name for path in (study.private_dir / cell.name).iterdir()) == sorted(
            f"{arm}.pt" for arm in ml01.ARMS)
    alt = load(study.run_dir / f"W{WORLD}-ALT.json")
    assert [(row["draw"], row["init_id"]) for row in alt["contrasts"]
            if row["reading_role"] == "PRIMARY"] == [(0, 0), (0, 1)]
    assert alt["scope"] == "EXCLUDED_NOT_EVIDENCE" and all(
        set(row["hold_risk"]) == {CLEAN, PRIVATE_SCALE_X2} for row in alt["contrasts"])
    needed = {CAL: {NORM}, ml02.CAL_B: {NORM}, ml02.PROBE: {NORM}, HOLD: {NORM, CAL},
              ALT: {NORM, CAL, HOLD}}
    assert all(stages == needed.get(role, set()) for role, stages in study.draws)


def test_shared_outputs_equal_the_original_on_its_own_paths(study, original):
    """On the ML02 paths every non-tangent maximum, alarm and contrast is that of ML02."""
    job = load_job(study)[0]._replace(plan=ml02.plan_for(ml02.SMOKE, WORLD), fits={})
    places = ml02.places_of(ml02.SMOKE)
    job.fits.update(ml01p.fit_norm(job, ml01p.owners_of(places))[0])
    maxima, cuts = ml01p.calibrate(job)
    found = {CAL: maxima, **{role: ml01p.scan(job, role, cuts) for role in (HOLD, ALT)}}
    for stage, arrays in found.items():
        with np.load(original.private / f"W{WORLD}-{stage}.npz") as stored:
            for (owner, cal, condition), values in arrays.items():
                np.testing.assert_array_equal(values, stored[f"{owner.name}-{cal}-{condition}"])
    for stage, read in ((HOLD, ml02.hold_contrast), (ALT, ml01p.alt_contrast)):
        mine = iter(json.loads(json.dumps(ml01p.contrast_rows(places, read, found[stage]))))
        for row in load(original.run / f"W{WORLD}-{stage}.json")["contrasts"]:
            if (row["left"], row["right"]) in ml01p.PAIRS:
                own = next(mine)
                for name in set(row) - {"question", "reading_role"}:
                    assert own[name] == row[name]
        assert next(mine, None) is None


def test_owners_prefixes_chunks_and_repeats(study):
    """PCA is scored once per draw, prefixes agree, and a repeat is bit for bit the same."""
    job = load_job(study)[0]
    owners = tuple(job.fits)
    names = [owner.name for owner in owners]
    assert len(set(names)) == len(names) == 4 * 2 + 2
    bases = ml02.bases_of(job.plan, HOLD)
    whole, again = (ml01p.score_chunk(job, HOLD, bases, owners) for _ in range(2))
    halves = [ml01p.score_chunk(job, HOLD, part, owners) for part in (bases[:2], bases[2:])]
    for place, scores in whole.items():
        np.testing.assert_array_equal(scores, again[place])
        np.testing.assert_allclose(
            np.concatenate([part[place] for part in halves]), scores, rtol=1e-3, atol=1e-2)
    for owner in owners:
        np.testing.assert_array_equal(
            whole[owner, CLEAN][:, :125], whole[owner, PRIVATE_SCALE_X2][:, :125])
        assert not (whole[owner, CLEAN][:, :64] > 0.0).any()
    assert any(not np.array_equal(whole[owner, CLEAN], whole[owner, PRIVATE_SCALE_X2])
               for owner in owners)


def test_a_changed_prefix_is_refused(study, monkeypatch):
    """A condition that moves a row before the change stops the scoring."""
    job, draw = load_job(study)[0], tp.draw

    def shifted(plan, role, condition, *args):
        """Rows whose stronger nuisance starts too early."""
        rows = draw(plan, role, condition, *args).copy()
        if condition == PRIVATE_SCALE_X2:
            rows[:, 70:100] += 3.0
        return rows

    monkeypatch.setattr(tp, "draw", shifted)
    with pytest.raises(ValueError, match="scores differ before the first change"):
        ml01p.score_chunk(job, HOLD, ml02.bases_of(job.plan, HOLD), tuple(job.fits))


def test_ties_ticks_invalid_paths_and_the_partition():
    """A tie is no alarm, the useful ticks are 126 to 189, and a failed path withholds the arm."""
    owner = ml01p.owner_of(0, 0, "ODD_JEPA8")
    cut = monitor.Threshold(1.0, 0.05, 0.05, (CLEAN,), {CLEAN: 1.0}, 20, 375)
    scores = np.zeros((8, 375))
    scores[0] = 1.0
    for row, tick in enumerate((65, 126, 189, 190, 375), start=1):
        scores[row, tick - 1] = 1.5
    scores[6, 69:] = np.nan
    hits = ml02.path_hits({(owner, CAL): cut}, owner, scores)[:, 0]
    assert hits.tolist() == [-1, 65, 126, 189, 190, 375, 0, -1]
    quiet = np.full(8, -1)
    found = ml01p.arm_outcome(hits, quiet)
    assert [found[f"n_{part}"] for part in ml01p.PARTS] == [1, 2, 2, 2, 1]
    assert found["status"] == ml02.WITHHELD
    valid = np.delete(hits, 6)
    found = ml01p.alt_contrast(valid, quiet[:7])
    assert found["net_useful"] == 2 and found["both_useful_timing"] is None
    assert ml01p.alt_contrast(valid, valid)["both_useful_timing"] == 0.0
    with pytest.raises(ValueError, match="before onset"):
        ml01p.check_twin({(owner, CAL, CLEAN): hits}, {(owner, CAL, CLEAN): quiet})


def test_no_ordering_is_stated_without_risk_equivalence():
    """Both conditions must be equivalent before an L125 difference gets a direction."""
    row = {"status": "COMPLETE", "L125": {"lo95": -9.0, "hi95": -1.0}}
    good = {"status": "COMPLETE", "reading": ml01p.EQUIVALENT}
    bad = {"status": "COMPLETE", "reading": "EQUIVALENCE_UNESTABLISHED"}
    risks = {CLEAN: good, PRIVATE_SCALE_X2: good}
    assert ml01p.statement("AIM", risks, row) == "LEFT_LOWER_L125"
    assert ml01p.statement("AIM", {**risks, CLEAN: bad}, row).endswith("NO_ORDERING")
    assert ml01p.statement("PILOT", risks, row) == "DESCRIPTIVE_COUNTS_NO_ORDERING"
    assert ml01p.statement("AIM", risks, {**row, "status": ml02.WITHHELD}) == ml02.WITHHELD


def test_only_the_archived_cell_is_adopted_and_both_worlds_are_scored(sparse):
    """One cell keeps the parent rows and center, and the other three are new matched fits."""
    archived = load(sparse.run / f"{ARCHIVED.name}.json")
    assert len(PLANNED.cells) == 8 and sorted(path.name for path in sparse.run.iterdir()) == [
        ml02.LOCK, f"{ARCHIVED.name}.json"]
    assert sparse.design.adopted == (ARCHIVED,) and list(sparse.checks) == [ARCHIVED.name]
    records = [sparse.records[cell] for cell in SPARSE.cells]
    assert [record["origin"] for record in records] == [ml01p.ADOPTED] + 3 * [ml01p.REFITTED]
    assert {record["status"] for record in records} == {ml01p.VERIFIED}
    assert records[0]["parent"]["tangent_status"] == tg.UNSTABLE
    assert [record["parent"] for record in records[1:]] == 3 * [None]
    fresh = ml02.array_sha256(ml02.center_of(SPARSE, OTHER))
    assert [record["center_sha256"] for record in records] == (
        2 * [archived["center_sha256"]] + 2 * [fresh])
    rows = [record["fits"]["JEPA"]["digests"]["pretrain"] for record in records]
    assert rows[0] == archived["fits"]["JEPA"]["digests"]["pretrain"] != rows[1]
    assert rows[1:] == [ml02.array_sha256(ml02.train_rows(SPARSE, cell)[ml02.PRETRAIN])
                        for cell in SPARSE.cells[1:]]
    for world, split, names in ((WORLD, [0], {"D0-I0", "D0-I1"}), (OTHER, [], {"D0-SHARED"})):
        norm, alt = (load(sparse.places["run_dir"] / f"W{world}-{stage}.json")
                     for stage in (NORM, ALT))
        assert norm["split_draws"] == split
        assert {row["owner"] for row in norm["arms"] if row["owner"].endswith("RAW_PCA8")} == {
            f"{name}-RAW_PCA8" for name in names}
        assert [(row["draw"], row["init_id"]) for row in alt["contrasts"]
                if row["reading_role"] == "PRIMARY"] == [(0, 0), (0, 1)]


def test_a_planned_cell_without_an_archive_is_never_adopted(sparse):
    """The plan gives no adoption, and a receipt without its archive or out of form is refused."""
    options = {"device": "cpu", **sparse.places}
    with pytest.raises(ValueError, match="origin"):
        ml01p.adopt_cell(sparse.design, SPARSE.cells[2], sparse.lock, parent_run=sparse.run,
                         parent_private=sparse.states, **options)
    with pytest.raises(ValueError, match="origin"):
        ml01p.fit_cell(sparse.design, ARCHIVED, sparse.lock, **options)
    lock, row = sparse.parent.lock_sha256, {**sparse.parent.receipts[ARCHIVED], "init": 1}
    with pytest.raises(ValueError, match="D0-I1.json is not a regular file"):
        ml01p.check_archive(seal(PLANNED, lock, [row]), sparse.run, sparse.states, "cpu")
    for rows, message in (
            ([], "without a cell"), ([row, row], r"\(True, True\)"),
            ([{**row, "draw": 2}], r"\(False, False\)"),
            ([{**row, "states": {}}], "states fields"),
            ([{**row, "status": "QUALIFIED"}], "receipt fields")):
        with pytest.raises(ValueError, match=message):
            seal(PLANNED, lock, rows)
    with pytest.raises(ValueError, match="parent receipts sha256"):
        ml01p.make_parent(PLANNED, lock, sparse.parent.data + b" ", sparse.parent.receipts_sha256)


def test_the_gate_binds_an_adopted_record_to_its_sealed_receipt(sparse, tmp_path):
    """A changed receipt file and a record of another parent both stop the world."""
    places = {"run_dir": tmp_path / "run", "private_dir": tmp_path / "private"}
    shutil.copytree(sparse.places["run_dir"], places["run_dir"])
    shutil.copytree(sparse.places["private_dir"], places["private_dir"])
    assert set(ml01p.check_fits(sparse.design, WORLD, sparse.lock, **places)) == {
        cell for cell in SPARSE.cells if cell.world == WORLD}
    path = places["run_dir"] / f"{ARCHIVED.name}.json"
    body = load(path)
    body["parent"]["record_sha256"] = "0" * 64
    path.write_text(json.dumps(body))
    (places["run_dir"] / ml01p.RECEIPTS).write_bytes(sparse.parent.data + b" ")
    with pytest.raises(ValueError, match=f"{ml01p.RECEIPTS}, {ARCHIVED.name} receipt"):
        ml01p.check_fits(sparse.design, WORLD, sparse.lock, **places)


@pytest.mark.parametrize("damage, message", (
    ("missing", "ROW_DERANGED_JEPA.pt is not"), ("symlink", "ROW_DERANGED_JEPA.pt is not"),
    ("corrupt", "ROW_DERANGED_JEPA file"), ("arm", "fitted arms"), ("record", "D0-I0 receipt"),
    ("pairing", "ROW_DERANGED_JEPA digests")))
def test_a_damaged_parent_is_refused_by_the_lock_and_by_adoption(
        damage, message, blocked, tmp_path):
    """A missing, changed, linked or wrongly paired state is refused, also under a new receipt."""
    parent, states = tmp_path / "parent", tmp_path / "states"
    shutil.copytree(blocked.run, parent)
    shutil.copytree(blocked.private, states)
    path = states / FIRST.name / f"{ml01.ROW_DERANGED_JEPA}.pt"
    record, rows = parent / f"{FIRST.name}.json", receipts(parent, [FIRST])
    body = load(record)
    if damage in ("missing", "symlink"):
        path.unlink()
        if damage == "symlink":
            path.symlink_to(blocked.private / FIRST.name / path.name)
    elif damage == "corrupt":
        path.write_bytes(path.read_bytes() + b"0")
    elif damage == "arm":
        del body["fits"][ml01.ROW_DERANGED_JEPA]
    elif damage == "record":
        body["usage"]["seconds"] = 0.0
    else:
        body["fits"][ml01.ROW_DERANGED_JEPA]["digests"]["pairing"] = "0" * 64
    if damage in ("arm", "record", "pairing"):
        record.write_text(json.dumps(body))
    if damage == "pairing":
        rows = receipts(parent, [FIRST])
    design = ml01p.Study(ml01p.SMOKE, seal(ml02.SMOKE, blocked.lock, rows))
    with pytest.raises(ValueError, match=message):
        ml01p.check_archive(design.parent, parent, states, "cpu")
    places = {"run_dir": tmp_path / "run", "private_dir": tmp_path / "private"}
    lock = ml01p.open_run(design, **places)
    with pytest.raises(ValueError, match=message):
        ml01p.adopt_cell(design, FIRST, lock, device="cpu", parent_run=parent,
                         parent_private=states, **places)
    found = load(places["run_dir"] / f"{FIRST.name}.json")
    assert found["status"] == ml01p.REFUSED and found["reason"]
    with pytest.raises(ValueError, match="gated.*D0-I0 status=REFUSED"):
        ml01p.check_fits(design, WORLD, lock, **places)


def test_the_final_gate_refuses_a_changed_or_absent_state(study, tmp_path, monkeypatch):
    """A changed state of any verified cell stops the world before a row is drawn."""
    places = {"run_dir": tmp_path / "run", "private_dir": tmp_path / "private"}
    shutil.copytree(study.run_dir, places["run_dir"])
    shutil.copytree(study.private_dir, places["private_dir"])
    monkeypatch.setattr(tp, "draw", lambda *args: pytest.fail("drew a row"))
    with open(places["private_dir"] / SECOND.name / f"{RECONSTRUCTION}.pt", "ab") as file:
        file.write(b"0")
    (places["private_dir"] / FIRST.name / f"{ml01.ROW_DERANGED_JEPA}.pt").unlink()
    with pytest.raises(ValueError, match="D0-I0 ROW_DERANGED_JEPA.pt.*D0-I1 RECONSTRUCTION.pt"):
        ml01p.run_world(study.design, WORLD, study.lock, device="cpu", **places)


@pytest.mark.parametrize("cell", (FIRST, SECOND))
def test_a_collapsed_arm_is_reported_and_its_cell_is_not_admitted(
        cell, study, tmp_path, monkeypatch):
    """A later cell becomes a reported attempt, and a collapsed first cell blocks the world."""
    center, views = ml01p.load_views(study.design, WORLD, study.records, device="cpu",
                                     private_dir=study.private_dir)
    views[0, cell.init, RECONSTRUCTION] = lambda rows: np.ones((len(rows), 8))
    monkeypatch.setattr(ml01p, "load_views", lambda *args, **options: (center, views))
    job, norm, attempts = load_job(study)
    assert {row["owner"] for row in norm if row["status"] == ml01p.COLLAPSED} == {
        f"D0-I{cell.init}-ODD_RECONSTRUCTION8"}
    assert [row["admitted"] for row in attempts] == [cell != FIRST, cell != SECOND]
    assert len(job.fits) == len(ml01p.ARMS)
    if cell == FIRST:
        places = {"run_dir": tmp_path / "run", "private_dir": tmp_path / "private"}
        places["run_dir"].mkdir()
        for part in ml01p.SMOKE.cells:
            shutil.copy(study.run_dir / f"{part.name}.json", places["run_dir"])
        shutil.copy(study.run_dir / ml01p.RECEIPTS, places["run_dir"])
        shutil.copytree(study.private_dir, places["private_dir"])
        with pytest.raises(ValueError, match="first cell has a collapsed arm"):
            ml01p.run_world(study.design, WORLD, study.lock, device="cpu", **places)
        assert load(places["run_dir"] / f"W{WORLD}-NORM.json")["attempts"][0]["collapsed"]
        assert not (places["run_dir"] / f"W{WORLD}-CAL.json").exists()


def test_the_ladder_and_the_lock_price_and_bind_every_cell(tmp_path, monkeypatch):
    """Excluded timings choose the tier, and only the receipted cell is cheap or adopted."""
    canary = {
        "schema": ml01p.SCHEMA, "status": "EXCLUDED_COSTS_ONLY", "device": "cpu",
        "versions": ml02.l07.versions(), "sources": ml01p.sources(), "chunk_bases": 32,
        "chunk_seconds": {"all": 2.0}, "setup_seconds": 5.0, "fit_seconds": 100.0}
    for available, step in zip((6000.0, 3000.0, 2000.0, 700.0), ml01p.LADDER):
        spec = ml01p.choose_study(canary, available)[0].spec
        assert (spec.tier, spec.counts_name) == step
    with pytest.raises(ValueError, match="no step of the ladder"):
        ml01p.choose_study(canary, 600.0)
    (tmp_path / "canary.json").write_text(json.dumps(canary))
    planned = ml02.spec_for("TWO_DRAWS_TWO_SEEDS", "AIM")
    lock = ml02.open_run(planned, tmp_path / "parent", tmp_path / "states", device="cpu")
    only = ml02.Cell(151, 0, 0)
    parent = seal(planned, lock, [{
        **only._asdict(), "record_sha256": "1" * 64, "center_sha256": "2" * 64,
        "states": {arm: "3" * 64 for arm in ml01.ARMS}}])
    (tmp_path / "receipts.json").write_bytes(parent.data)
    args = SimpleNamespace(
        canary=tmp_path / "canary.json", budget_seconds=5412.0, parent_run_dir=tmp_path / "parent",
        parent_private_dir=tmp_path / "states", parent_lock_sha256=lock,
        parent_receipts=tmp_path / "receipts.json",
        parent_receipts_sha256=parent.receipts_sha256, run_dir=tmp_path / "run",
        private_dir=tmp_path / "private")
    freeze = ml02.datetime.fromisoformat(ml02.EVIDENCE_FREEZE).timestamp()
    with pytest.raises(ValueError, match="W151-D0-I0.json is not a regular file"):
        ml01p.lock_run(args, freeze - 86400.0)
    assert not args.run_dir.exists()
    monkeypatch.setattr(
        ml01p, "check_archive", lambda *places: {only.name: {"status": ml01p.VERIFIED}})
    with pytest.raises(ValueError, match="no step of the ladder"):
        ml01p.lock_run(args, freeze - 60.0)
    study, body = ml01p.read_lock(args.run_dir, ml01p.lock_run(args, freeze - 86400.0))
    assert study.adopted == (only,) and study.spec.tier == "TWO_DRAWS_TWO_SEEDS"
    assert body["available_seconds"] == 5412.0 and list(body["parent_checks"]) == [only.name]
    projection = body["steps"][0]["projection"]
    assert projection["cell_seconds"] == {
        cell.name: 5.0 if cell == only else 100.0 for cell in study.spec.cells}
    assert projection["total_seconds"] == 705.0 + 2 * 1812.0
    assert ml01p.choose_study(canary, 5000.0, parent)[0].spec.tier == "ONE_DRAW_TWO_SEEDS"
    for row in body["cell_sources"]:
        adopted = row["cell"] == only.name
        assert row["origin"] == (ml01p.ADOPTED if adopted else ml01p.REFITTED)
        assert row["receipt"] == (parent.receipts[only] if adopted else None)
        assert row["cost_basis"] == ("setup_seconds" if adopted else "fit_seconds")
        assert row["pretrain_replicate"] in (ml02.BAND if adopted else ml01p.BAND)
    centers = {world: found["design"] for world, found in body["world_centers"].items()}
    assert centers == {"151": ml02.WORK, "152": ml01p.WORK}
    assert body["split_draws"] == {"151": [0], "152": []}
    assert [(row["world_id"], row["role"]) for row in body["adopted_training_streams"]] == [
        (151, "PRETRAIN-D0"), (151, "PRE_DEV-D0"), (151, "CENTER_FIT")]
    assert len(body["parent"]["planned"]) == 8 and body["parent"]["receipted"] == [only.name]
    (args.run_dir / ml01p.RECEIPTS).write_bytes(parent.data + b" ")
    with pytest.raises(ValueError, match="parent receipts sha256"):
        ml01p.read_lock(args.run_dir, ml02.e0._sha256((args.run_dir / ml02.LOCK).read_bytes()))
    with pytest.raises(SystemExit):
        ml01p.main(["lock", "--run-dir", str(tmp_path / "new"), "--private-dir",
                    str(tmp_path / "hidden"), "--canary", str(args.canary), "--budget-seconds",
                    "1", "--parent-run-dir", str(args.parent_run_dir)])


def test_the_excluded_canary_runs_every_stage(tmp_path):
    """A toy recipe goes from the fits to ALT, and the cost record has no outcome."""
    spec = ml01p.CANARY._replace(
        recipe=ml01p.SMOKE.recipe, architecture=ml01p.SMOKE.architecture, chunk=2,
        counts=ml01p._counts(4, 20, 4, 4))
    places = {"run_dir": tmp_path / "run", "private_dir": tmp_path / "private"}
    found = ml01p.run_canary(spec, device="cpu", **places)
    assert found["status"] == "EXCLUDED_COSTS_ONLY"
    assert set(found["chunk_seconds"]) == {"draw", "encode", "score"}
    assert not {"cuts", "contrasts", "arms", "risk"} & set(found)
    for stage in (NORM, CAL, HOLD, ALT):
        record = load(places["run_dir"] / f"W{WORLD}-{stage}.json")
        assert record["scope"] == "EXCLUDED_NOT_EVIDENCE"


def test_the_smoke_stage_refits_without_a_parent(tmp_path, monkeypatch):
    """The command line fits both toy cells and scores them with no derivative call."""
    forbid(monkeypatch, DERIVATIVE)
    run = tmp_path / "run"
    assert ml01p.main(["smoke", "--run-dir", str(run), "--private-dir", str(tmp_path / "private"),
                       "--limit-seconds", "300"]) == 0
    records = [load(run / f"{cell.name}.json") for cell in ml01p.SMOKE.cells]
    assert {(row["status"], row["origin"]) for row in records} == {
        (ml01p.VERIFIED, ml01p.REFITTED)}
    assert len({row["fits"]["JEPA"]["digests"]["pretrain"] for row in records}) == 1

"""Focused fixture of the teacher-target detector control; toy fits, nothing here is evidence."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import dec28_l4_tangent as tg
from experiments import dec28_l4_tangent_power as tp
from experiments import dec29_l4_ml01p as ml01p
from experiments import dec29_l4_ml02 as ml02
from experiments import masked_night_data as d0
from experiments import masked_night_monitor as monitor
from experiments import masked_night_run as e0
from experiments import masked_night_target_canary as p0
from experiments import masked_night_target_control as c0
from experiments import masked_night_target_detector as td
from experiments import masked_night_target_readout as r1
from experiments.masked_night_data import (
    ALT, CAL, CLEAN, HOLD, NORM, PRE_DEV, PRETRAIN, PRIVATE_SCALE_X2)

WORLD, SEED, TOY = ml02.l07.SMOKE_WORLD, e0.SEED + 1, ml01p.CANARY.firsts[ml02.l07.SMOKE_WORLD]
RECIPE, ARCHITECTURE = ml01p.SMOKE.recipe, ml01p.SMOKE.architecture


@pytest.fixture(scope="module")
def fitted():
    """One toy nonlinear pair and the receipt fields that the readout records for it."""
    world, rows = d0.make_world(SEED, WORLD, True), {}
    sizes = {PRETRAIN: RECIPE.n_pretrain, PRE_DEV: RECIPE.n_pre_dev}
    for place, (role, n) in enumerate(sizes.items()):
        rows[role] = d0.sample_rows(world, role, n, replicate=TOY + place)
    pair = c0.fit_pair(
        rows[PRETRAIN], rows[PRE_DEV], pretrain_role=PRETRAIN, pre_dev_role=PRE_DEV, seed=SEED,
        world_id=WORLD, init_id=0, recipe=RECIPE, architecture=ARCHITECTURE)
    receipt = json.loads(json.dumps({
        "nonlinear": True, "seeds": {"base_seed": SEED, "world_id": WORLD, "init_id": 0},
        "rows": {role: {"interval": [TOY + place, TOY + place + 1], "n": sizes[role],
                        "sha256": c0._sha256({"x": rows[role]})}
                 for place, role in enumerate(sizes)},
        "arms": {arm: p0._arm_fields(found) for arm, found in pair.arms.items()},
        **{name: pair.provenance[name] for name in p0.PAIR_DIGESTS}}))
    return SimpleNamespace(pair=pair, receipt=receipt)


@pytest.fixture(scope="module")
def run(fitted, tmp_path_factory):
    """Both arms from the reproduced fit to ALT, with every derivative function forbidden."""
    root, draws, draw = tmp_path_factory.mktemp("detector"), [], td.draw
    places = {"run_dir": root / "run", "private_dir": root / "private"}
    for folder in places.values():
        folder.mkdir()
    plan = td.plan_of("TOY", TOY + 100, WORLD, (20, 4, 4), False)

    def logged(source, plan, role, *args):
        """Note the role and the stage records that exist, then draw."""
        draws.append((role, {path.stem for path in places["run_dir"].glob("*.json")}))
        return draw(source, plan, role, *args)

    with pytest.MonkeyPatch.context() as patch:
        for name in ("tangent_codes", "make_tangent", "differentiate", "jacobian"):
            patch.setattr(tg, name, lambda *args, _name=name: pytest.fail(f"called {_name}"))
        source, job = td.prepare(fitted.receipt, plan, recipe=RECIPE, architecture=ARCHITECTURE,
                                 device="cpu", chunk=2)
        patch.setattr(td, "draw", logged)
        contrasts = td.run_final(source, job, tier="PILOT", lock_sha256="0" * 64, **places)
    records = {stage: json.loads((places["run_dir"] / f"{stage}.json").read_text())
               for stage in (NORM, CAL, HOLD, ALT)}
    return SimpleNamespace(source=source, job=job, draws=draws, contrasts=contrasts,
                           records=records, **places)


def test_the_row_source_restates_the_released_one_and_reads_another_world(run):
    """The generators agree on the released linear world, while tp.draw misses the chosen cell."""
    td.check_generator()
    plan, bases = run.job.plan, ml02.bases_of(run.job.plan, HOLD)
    own = td.draw(run.source, plan, HOLD, CLEAN, bases)
    assert own.shape == (4, 375, 64)
    assert not np.allclose(own, tp.draw(plan, HOLD, CLEAN, bases))
    for condition in (CLEAN, PRIVATE_SCALE_X2):
        rows, twin = (td.draw(run.source, plan, ALT, condition, ml02.bases_of(plan, ALT), changed)
                      for changed in (True, False))
        same = (rows == twin).all(axis=(0, 2))
        assert same[:125].all() and same[189:].all() and not same[125:189].any()


def test_a_changed_generator_stops_the_cell(monkeypatch):
    """A center that is not the released one is refused."""
    monkeypatch.setattr(td, "CENTER_ROWS", 512)
    with pytest.raises(ValueError, match="center differs"):
        td.check_generator()


@pytest.mark.parametrize("name", td.DIGESTS)
def test_a_refit_must_reproduce_every_audited_digest(name, fitted):
    """The toy refit passes, and one changed digest of either arm stops it."""
    td.check_reproduction(fitted.pair, fitted.receipt)
    for found in fitted.pair.arms.values():
        text = json.dumps(fitted.receipt).replace(found.provenance[name], "0" * 64)
        with pytest.raises(ValueError, match=name):
            td.check_reproduction(fitted.pair, json.loads(text))


def test_the_receipt_must_describe_the_released_cell(tmp_path):
    """The released readings bind the seed, world, design, intervals and row digests."""
    released, path = json.loads(td.READINGS.read_text()), tmp_path / "receipt.json"
    seeds = {"base_seed": released["synthetic_seed"], "world_id": released["world_id"]}
    body = {
        "schema": r1.SCHEMA, "status": td.COMPLETE, "design": released["design"],
        "nonlinear": True, "seeds": seeds,
        "rows": {role: {"interval": span, "sha256": released["row_role_sha256"][role]}
                 for role, span in released["fixed_role_intervals"].items()}}

    def read(**changes):
        """Seal one receipt with some changed fields and read it."""
        data = json.dumps({**body, **changes}).encode()
        path.write_bytes(data)
        return td.read_receipt(path, e0._sha256(data))

    assert read() == body
    for changes, message in (
            ({"seeds": {**seeds, "base_seed": e0.SEED}}, "receipt seed"),
            ({"nonlinear": False}, "receipt nonlinear"), ({"status": "FAILED"}, "receipt status")):
        with pytest.raises(ValueError, match=message):
            read(**changes)


def test_streams_are_disjoint_and_miss_every_known_span(fitted):
    """All roles of a tier and of the probe differ, and a span in use is refused."""
    registry = {"first": 10 ** 9, "reserved_replicates": []}
    td.check_streams(registry, fitted.receipt)
    for tier in td.TIERS:
        plans = td.final_plan(registry, fitted.receipt, tier), td.probe_plan(
            registry, fitted.receipt)
        used = [base for plan in plans for role in plan.keys for base in ml02.bases_of(plan, role)]
        assert len(set(used)) == len(used)
        assert set(used) <= set(range(10 ** 9, 10 ** 9 + td.SPAN))
    for change in ({"first": TOY - 5}, {"reserved_replicates": [[10 ** 9 + 19999, 10 ** 9 + 20001]]}):
        with pytest.raises(ValueError, match="reserved spans"):
            td.check_streams({**registry, **change}, fitted.receipt)


def test_the_cuts_are_frozen_before_hold_and_every_path_is_counted(run):
    """Roles are read in order, each cut is the composite one, and both partitions are complete."""
    needed = {NORM: set(), ml02.PROBE: {NORM}, CAL: {NORM}, HOLD: {NORM, CAL},
              ALT: {NORM, CAL, HOLD}}
    assert {role for role, _ in run.draws} == set(needed)
    assert all(stages == needed[role] for role, stages in run.draws)
    names = [owner.name for owner in td.OWNERS]
    assert names == ["TARGET_ONLY-ODD_JEPA8", "FULL_ROW-ODD_JEPA8"]
    cuts = run.records[CAL]["cuts"]
    assert [row["owner"] for row in cuts] == names
    assert all(row["boundary"] == max(row["stratum_boundaries"].values()) for row in cuts)
    risks = run.records[HOLD]["contrasts"]
    assert set(risks) == {CLEAN, PRIVATE_SCALE_X2}
    assert all({"p_left", "p_right", "tango90", "reading"} <= set(row) for row in risks.values())
    arms = run.records[ALT]["arms"]
    assert len(arms) == 4
    for row in arms:
        assert sum(row[f"n_{part}"] for part in ml01p.PARTS) == 4
        assert sum(row["twin_partition"].values()) == 4
    assert {row["condition"]: row["reading_role"] for row in run.contrasts} == {
        CLEAN: "COMPANION", PRIVATE_SCALE_X2: "PRIMARY"}
    for row in run.contrasts:
        assert {"L125", "L64", "useful_difference"} <= set(row)
        assert row["statement"] == "DESCRIPTIVE_COUNTS_NO_ORDERING"


def test_ties_clock_partition_and_both_caps():
    """A tie is no alarm, ticks 126 to 189 are useful, and L64 ties tick 189 with a miss."""
    assert (td.TICKS, monitor.FIRST_TICK, tp.CASE.first, tp.CASE.last) == (375, 65, 126, 189)
    assert (ml02.ALPHA, ml02.MARGIN, ml02.CAPS) == (0.05, 0.01, (125, 64))
    owner = td.OWNERS[0]
    cut = monitor.Threshold(1.0, 0.05, 0.05, (CLEAN,), {CLEAN: 1.0}, 20, 375)
    scores = np.zeros((8, 375))
    scores[0] = 1.0
    for row, tick in enumerate((65, 126, 189, 190, 375), start=1):
        scores[row, tick - 1] = 1.5
    scores[6, 69:] = np.nan
    hits = td.first_hits({(owner, CAL): cut}, owner, scores)
    assert hits.tolist() == [-1, 65, 126, 189, 190, 375, 0, -1]
    found = ml01p.arm_outcome(hits, np.full(8, -1))
    assert [found[f"n_{part}"] for part in ml01p.PARTS] == [1, 2, 2, 2, 1]
    assert found["status"] == ml02.WITHHELD
    valid = np.delete(hits, 6)
    assert ml02.losses(valid, 125).tolist() == [125, 125, 1, 64, 125, 125, 125]
    assert ml02.losses(valid, 64).tolist() == [64, 64, 1, 64, 64, 64, 64]


def test_the_tier_depends_on_measured_time_and_disk_alone(run, tmp_path):
    """The probe keeps timings only, and a budget selects a complete tier or none."""
    measured = td.measure_cost(run.source, run.job)
    assert set(measured) == {"chunk_bases", "chunk_seconds"}
    assert set(measured["chunk_seconds"]) == {CAL, ALT}
    size = td.measure_disk("PILOT", tmp_path)
    assert size >= 8 * (4 * (512 + 1024) + 8 * 128) and not list(tmp_path.iterdir())
    cost = {"setup_seconds": 100.0, "chunk_bases": 32, "chunk_seconds": {CAL: 1.0, ALT: 2.0}}
    disk = {"AIM": 2 ** 20, "PILOT": 2 ** 19}
    for seconds, size, tier in (
            (405.0, 2 ** 30, "AIM"), (404.0, 2 ** 30, "PILOT"), (1000.0, 2000000, "PILOT")):
        assert td.choose_tier(cost, disk, seconds, size)[0] == tier
    with pytest.raises(ValueError, match="no complete tier"):
        td.choose_tier(cost, disk, 204.0, 2 ** 30)


def test_no_stage_starts_without_an_approved_registry(tmp_path):
    """A sealed registry with any other status is refused before a receipt is read."""
    path = tmp_path / "registry.json"
    data = json.dumps({
        "schema": td.REGISTRY_SCHEMA, "status": "PROPOSED", "receipt_sha256": "0" * 64,
        "first": 10 ** 9, "reserved_replicates": []}).encode()
    path.write_bytes(data)
    with pytest.raises(ValueError, match="registry identity"):
        td.read_registry(path, e0._sha256(data))

"""Focused fixture of the teacher-target detector replication; toy fits, nothing is evidence."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import dec29_l4_ml01p as ml01p
from experiments import dec29_l4_ml02 as ml02
from experiments import masked_night_data as d0
from experiments import masked_night_run as e0
from experiments import masked_night_target_control as c0
from experiments import masked_night_target_detector as td
from experiments import masked_night_target_detector_replication as rep
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, NORM, PRE_DEV, PRETRAIN

FIRST, HALF, RECIPE = 10 ** 9, 10 ** 9 + td.SPAN // 2, ml01p.SMOKE.recipe
PRODUCTION = {"seed": 7001, "world_id": 1, "init_id": 0, "nonlinear": True}
EXCLUDED = {"seed": 7002, "world_id": 2, "init_id": 0, "nonlinear": True}


def seal(path, **changes):
    """Write one toy registry with some changed fields; returns its SHA-256."""
    data = json.dumps({
        "schema": rep.REGISTRY_SCHEMA, "status": rep.APPROVED, "first": FIRST,
        "production": PRODUCTION, "excluded": EXCLUDED,
        "reserved_replicates": [{"name": "OTHER", "replicates": [5, 6]}],
        "reserved_streams": [[5, 5]], **changes}).encode()
    path.write_bytes(data)
    return e0._sha256(data)


def shrink(patch):
    """Toy recipe, chunk and tiers, and a clock that is still open."""
    for name, value in (("RECIPE", RECIPE), ("ARCHITECTURE", ml01p.SMOKE.architecture),
                        ("FREEZE", "2999-01-01T00:00:00+00:00"),
                        ("STOP", "2999-01-01T01:00:00+00:00")):
        patch.setattr(rep, name, value)
    patch.setattr(td, "CHUNK", 2)
    patch.setattr(ml02, "COUNTS", {"AIM": (24, 4, 4), "PILOT": (20, 2, 2)})


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    """Both stages on toy fits, with every raw draw logged beside the records that exist."""
    root, draws = tmp_path_factory.mktemp("replication"), []
    args = SimpleNamespace(
        registry=root / "registry.json", registry_sha256=seal(root / "registry.json"),
        run_dir=root / "run", private_dir=root / "private", budget_seconds=1e9,
        budget_bytes=2 ** 40)

    def logged(name):
        """One raw sampler of the generator that notes its world, role and replicate."""
        released = getattr(d0, name)

        def sample(world, *rest, replicate=0):
            """Note one draw, then make it."""
            role = ALT if name == "sample_pair" else rest[0]
            stages = {path.stem for path in args.run_dir.glob("*.json")}
            draws.append((world, role, replicate, stages))
            return released(world, *rest, replicate=replicate)
        return sample

    with pytest.MonkeyPatch.context() as patch:
        shrink(patch)
        patch.setattr(td, "check_generator", lambda: None)
        for name in ("sample_rows", "sample_pair"):
            patch.setattr(d0, name, logged(name))
        registry = rep.read_registry(args.registry, args.registry_sha256)
        args.lock_sha256 = rep.plan_run(registry, args, "cpu")
        n_probe, lock = len(draws), rep.read_lock(registry, args, "cpu")
        fixed = rep.design(registry, args.registry_sha256, lock["tier"])
        contrasts = rep.final_run(registry, lock, args, "cpu")
    return SimpleNamespace(
        args=args, registry=registry, lock=lock, fixed=fixed, contrasts=contrasts,
        probe=draws[:n_probe], final=draws[n_probe:])


def test_every_role_of_both_worlds_has_its_own_namespace():
    """No replicate serves two roles, worlds or stages at the real counts of either tier."""
    registry = {"first": FIRST, "production": PRODUCTION, "excluded": EXCLUDED}
    roles = {PRETRAIN, PRE_DEV, td.ic.CENTER_FIT, ml02.PROBE, NORM, CAL, HOLD, ALT}
    for tier in td.TIERS:
        streams = rep.design(registry, "0" * 64, tier)["streams"]
        assert set(streams) == {"final", "probe"}
        assert all(set(part) == roles for part in streams.values())
        assert [streams["final"][role][2] for role in (CAL, HOLD, ALT)] == list(ml02.COUNTS[tier])
        spans = sorted((first, first + n) for part in streams.values()
                       for _, first, n in part.values())
        assert all(left[1] <= right[0] for left, right in zip(spans, spans[1:]))
        assert max(first + n for _, first, n in streams["final"].values()) <= HALF
        assert min(first for _, first, _ in streams["probe"].values()) >= HALF


@pytest.mark.parametrize("changes, message", [
    ({"status": "PROPOSED"}, "registry identity"),
    ({"first": rep.PARENT_SPAN[1] - 1}, "reserved spans"),
    ({"first": ml01p.BAND.start}, "reserved spans"),
    ({"reserved_replicates": [{"name": "OTHER", "replicates": [HALF, HALF + 1]}]},
     "reserved spans"),
    ({"reserved_streams": [[7001, 1]]}, "is reserved"),
    ({"reserved_streams": [[7002, 2]]}, "is reserved"),
    ({"excluded": PRODUCTION}, "worlds differ"),
    ({"production": {**PRODUCTION, "nonlinear": False}}, "production nonlinear"),
    ({"excluded": {**EXCLUDED, "seed": rep.PARENT_SEED}}, "excluded seed used")])
def test_a_registry_that_reuses_a_stream_is_refused(changes, message, tmp_path):
    """Spans and seed-world pairs of earlier work stop both stages before a draw."""
    path = tmp_path / "registry.json"
    assert rep.read_registry(path, seal(path))["first"] == FIRST
    with pytest.raises(ValueError, match=message):
        rep.read_registry(path, seal(path, **changes))


def test_the_first_cell_is_excluded_by_its_published_streams():
    """The constants of the first cell are those of its released readings."""
    path = td.READINGS.parents[1] / "target_detector" / "READINGS.json"
    released, (start, stop) = json.loads(path.read_text()), rep.PARENT_SPAN
    assert released["seed"] == rep.PARENT_SEED and stop - start == td.SPAN
    assert min(first for _, first, _ in released["role_streams"].values()) == start


def test_the_cost_phase_draws_only_the_excluded_world(run):
    """The probe never reads a production stream, and its lock holds seconds and bytes alone."""
    assert {(world.seed, world.world_id, world.nonlinear) for world, *_ in run.probe} == {
        (7002, 2, True)}
    assert all(HALF <= replicate < FIRST + td.SPAN for _, _, replicate, _ in run.probe)
    assert not {CAL, HOLD} & {role for _, role, _, _ in run.probe}
    assert set(run.lock) - set(run.fixed) == {
        "device", "cost", "array_bytes", "steps", "available_seconds", "available_bytes"}
    assert set(run.lock["cost"]) == {
        "status", "setup_seconds", "chunk_bases", "chunk_seconds"}


def test_the_final_draws_only_the_production_world_after_each_seal(run):
    """The nonlinear rows are sealed before NORM, and every later role waits for its record."""
    assert {(world.seed, world.world_id, world.nonlinear) for world, *_ in run.final} == {
        (7001, 1, True)}
    assert all(FIRST <= replicate < HALF for _, _, replicate, _ in run.final)
    order = (rep.FIT, NORM, CAL, HOLD, ALT)
    needed = {PRETRAIN: 0, PRE_DEV: 0, NORM: 1, CAL: 2, HOLD: 3, ALT: 4}
    assert set(needed) <= {role for _, role, _, _ in run.final}
    for _, role, _, stages in run.final:
        if role in needed:
            assert stages == {"LOCK", *order[:needed[role]]}
    fit, alt = (json.loads((run.args.run_dir / f"{stage}.json").read_text())
                for stage in (rep.FIT, ALT))
    linear = d0.make_world(7001, 1)
    rows = d0.sample_rows(linear, PRETRAIN, RECIPE.n_pretrain, replicate=FIRST + 20)
    rows[:, 1::2] = np.arcsinh(rows[:, 1::2])
    assert fit["rows"][PRETRAIN]["sha256"] == c0._sha256({"x": rows})
    assert fit["seeds"] == PRODUCTION and fit["lock_sha256"] == run.args.lock_sha256
    for name in ("initial_sha256", "schedule_sha256"):
        assert len({arm[name] for arm in fit["arms"].values()}) == 1
    assert alt["tier"] == run.lock["tier"] == "AIM"
    assert all(sum(row[f"n_{part}"] for part in ml01p.PARTS) == 4 for row in alt["arms"])
    assert {row["condition"]: row["reading_role"] for row in run.contrasts} == {
        CLEAN: "COMPANION", d0.PRIVATE_SCALE_X2: "PRIMARY"}


@pytest.mark.parametrize("changes, message", [
    ({"device": "cuda:0"}, "lock device"), ({"tier": "PILOT"}, "lock streams"),
    ({"registry_sha256": "0" * 64}, "lock registry_sha256"), ({"steps": []}, "tier chosen"),
    ({"available_seconds": 1e-9}, "no complete tier"), ({}, "lock sha256")])
def test_a_changed_lock_stops_the_final(changes, message, run, tmp_path, monkeypatch):
    """The command line refuses a resealed or mislabeled lock before a production draw."""
    shrink(monkeypatch)
    monkeypatch.setattr(rep, "fit_cell", lambda *_: pytest.fail("a row was drawn"))
    data, args = json.dumps({**run.lock, **changes}).encode(), run.args
    (tmp_path / ml02.LOCK).write_bytes(data)
    with pytest.raises(ValueError, match=message):
        rep.main([
            "final", "--registry", str(args.registry), "--registry-sha256", args.registry_sha256,
            "--device", "cpu", "--run-dir", str(tmp_path), "--private-dir", str(args.private_dir),
            "--lock-sha256", e0._sha256(data) if changes else "0" * 64])


def test_an_unmatched_pair_or_a_closed_clock_is_refused(monkeypatch):
    """Digests, updates, remaining time and the two fixed moments are checked on their own."""
    monkeypatch.setattr(rep, "RECIPE", RECIPE)

    def pair(**changes):
        """One matched toy pair whose second arm has some changed fields."""
        same = {"initial_sha256": "a", "schedule_sha256": "b", "updates": RECIPE.updates}
        return SimpleNamespace(status=rep.COMPLETE, arms={
            arm: SimpleNamespace(provenance=fields, fit=SimpleNamespace(updates=fields["updates"]))
            for arm, fields in ((c0.FULL_ROW, same), (c0.TARGET_ONLY, {**same, **changes}))})

    rep.check_pair(pair())
    for changes in ({"initial_sha256": "c"}, {"schedule_sha256": "c"}, {"updates": 0}):
        with pytest.raises(ValueError, match=next(iter(changes))):
            rep.check_pair(pair(**changes))
    lock = {"tier": "AIM", "steps": [
        {"tier": "AIM", "projected_seconds": 100.0, "projected_bytes": 100}]}
    rep.check_room(lock, 125.0, 125)
    for room in ((124.0, 125), (125.0, 124)):
        with pytest.raises(ValueError, match="tier AIM needs"):
            rep.check_room(lock, *room)
    freeze, stop = (rep.datetime.fromisoformat(at).timestamp() for at in (rep.FREEZE, rep.STOP))
    assert stop - freeze == 3600.0 and rep.seconds_to(rep.STOP, freeze) == 3600.0
    with pytest.raises(ValueError, match="has passed"):
        rep.seconds_to(rep.FREEZE, freeze)

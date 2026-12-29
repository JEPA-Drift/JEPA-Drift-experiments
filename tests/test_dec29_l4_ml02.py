"""Focused ML02 checks on one smoke run and small synthetic arrays; run `python -m pytest`."""
import json
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from experiments import dec28_l4_tangent_power as tp
from experiments import dec29_l4_ml01 as ml01
from experiments import dec29_l4_ml02 as ml02
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, PRIVATE_SCALE_X2
from experiments.masked_night_reconstruction import FROZEN_RANDOM, JEPA

WORLD, (FIRST, SECOND) = ml02.l07.SMOKE_WORLD, ml02.SMOKE.cells


def load(path):
    """Content of one JSON record."""
    return json.loads(path.read_text())


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """One smoke run from the command line, with every draw beside the records of that moment."""
    root, draws, draw = tmp_path_factory.mktemp("ml02"), [], tp.draw
    run, private = root / "run", root / "private"

    def logged(plan, role, *args):
        """Note the role and the stage records that exist, then draw."""
        stages = run.glob(f"W{WORLD}-[CHA]*.json")
        draws.append((role, {path.stem.split("-")[1] for path in stages}))
        return draw(plan, role, *args)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(tp, "draw", logged)
        assert ml02.main(["smoke", "--run-dir", str(run), "--private-dir", str(private),
                          "--limit-seconds", "120"]) == 0
    arrays = {}
    for stage in (CAL, HOLD, ALT):
        with np.load(private / f"W{WORLD}-{stage}.npz") as stored:
            arrays[stage] = dict(stored)
    return SimpleNamespace(run=run, private=private, draws=draws, arrays=arrays,
                           lock=ml02.e0._sha256((run / ml02.LOCK).read_bytes()))


def sources_with(pattern):
    """Names of the other sources that have a whole integer literal of this pattern."""
    own = {Path(ml02.__file__).name, Path(__file__).name}
    literal = re.compile(rf"(?<![\w.]){pattern}(?!\w|\.\d)")
    return [path.name for folder in ("experiments", "tests")
            for path in (tp.ROOT / folder).rglob("*.py")
            if path.name not in own and literal.search(path.read_text(encoding="utf-8"))]


def test_streams_are_fresh_disjoint_and_equal_in_both_worlds():
    """Every tier keeps both worlds, and no other source names a replicate of its bands."""
    for tier, counts in ml02.product(ml02.TIERS, ml02.COUNTS):
        spec = ml02.spec_for(tier, counts)
        ml02.check_streams(spec)
        offsets = [[(row["role"], row["first_replicate"] - first, row["n_base"])
                    for row in ml02.streams(spec) if row["world_id"] == world]
                   for world, first in spec.firsts.items()]
        assert list(spec.firsts) == [151, 152] and offsets[0] == offsets[1]
    largest = ml02.spec_for("TWO_DRAWS_TWO_SEEDS", "AIM")
    used = [base for spec in (largest, ml02.SMOKE, ml02.CANARY) for base in ml02.replicates(spec)]
    assert len(set(used)) == len(used) and set(used) <= set(ml02.BAND)
    assert sources_with(r"18_?4\d{2}_?\d{3}") == []


def test_the_f28_l14_region_is_refused_and_visible_to_the_scan():
    """The rejected starts of every run type raise, and the scan finds the owner of the region."""
    region, main = ml02.F28_L14_REGION, ml02.spec_for("ONE_DRAW_ONE_SEED", "PILOT")
    assert (region.start, len(region)) == (84 * 10 ** 5, 10 ** 5)
    for spec, offsets in ((main, (0, 30000)), (ml02.SMOKE, (60000,)), (ml02.CANARY, (90000,))):
        firsts = {world: region.start + offset for world, offset in zip(spec.firsts, offsets)}
        with pytest.raises(ValueError, match="^replicates in a historical band is"):
            ml02.check_streams(spec._replace(firsts=firsts))
    late = ml02.CANARY._replace(firsts={WORLD: ml02.BAND.stop - 10000})
    with pytest.raises(ValueError, match="^replicates outside the ML02 band is"):
        ml02.check_streams(late)
    assert "dec28_l4_f28_l14.py" in sources_with(r"8_?4\d{2}_?\d{3}")


def test_paired_mean_counts_each_base_once():
    """The design effect is 1, the standard error is the plain one, and a second axis raises."""
    found = ml02.paired_mean(np.array([1.0, 2.0, 3.0, 4.0]))
    assert (found["n_base"], found["deff"], found["delta"]) == (4, 1.0, 2.5)
    assert found["se"] == pytest.approx(np.sqrt(5.0 / 12.0))
    assert found["hi95"] - found["delta"] == pytest.approx(3.182446305 * found["se"])
    assert ml02.paired_mean(np.ones(3)) == {
        "delta": 1.0, "n_base": 3, "deff": 1.0, "se": None, "lo95": None, "hi95": None}
    with pytest.raises(ValueError, match="one value per independent base"):
        ml02.paired_mean(np.ones((4, 2)))


def test_losses_partition_and_crossing_cap():
    """Only ticks 126 to 189 are useful, L64 ties a last useful alarm with a miss, c* is exact."""
    hits = np.array([125, 126, 189, 190, -1, 0])
    assert [part.tolist().index(True) for part in ml02.partition(hits).values()] == [0, 1, 3, 4, 5]
    np.testing.assert_array_equal(ml02.losses(hits, 125), [125, 1, 64, 125, 125, np.nan])
    np.testing.assert_array_equal(ml02.losses(hits, 64), [64, 1, 64, 64, 64, np.nan])
    left, right = np.array([130, 140, -1, 180, 90]), np.array([126, 127, -1, -1, 200])
    found = ml02.alt_contrast(left, right)
    assert found["useful"] == {"both": 2, "left_only": 1, "right_only": 0, "neither": 2}
    assert found["L64"]["delta"] == pytest.approx(1.6)
    assert found["L125"]["delta"] == pytest.approx(-10.6)
    assert found["crossover"]["c_star"] == pytest.approx(72.0)
    assert ml02.crossover(2.0, 0.0)["status"] == "CONSTANT_DIFFERENCE"
    assert ml02.alt_contrast(hits, hits)["status"] == ml02.WITHHELD
    twin = ml02.outcome(left, right)
    assert (twin["twin_net_useful"], twin["twin_timing_change"]) == (1, 8.5)


def test_paired_risk_keeps_inconclusive_apart_from_mismatch():
    """Equivalence needs the whole 90% interval inside one point; an invalid path withholds it."""
    names = [ml02.risk_reading(interval) for interval in (
        [-0.004, 0.006], [-0.01, 0.002], [-0.002, 0.03], [0.011, 0.03], None)]
    assert names == ["EQUIVALENT_WITHIN_ONE_POINT", "EQUIVALENCE_UNESTABLISHED",
                     "EQUIVALENCE_UNESTABLISHED", "RISK_MISMATCH", "EQUIVALENCE_UNESTABLISHED"]
    left, right = np.full((2, 1000), -1)
    left[:30], right[18:45] = 200, 100
    found = ml02.hold_contrast(left, right)
    assert found["alarms"] == {"both": 12, "left_only": 18, "right_only": 15, "neither": 955}
    (low, high), (wide_low, wide_high) = found["tango90"], found["tango95"]
    assert wide_low < low < found["risk_difference"] == 0.003 < high < wide_high
    assert not found["sparse_discordance"]
    left[0] = 0
    assert ml02.hold_contrast(left, right)["status"] == ml02.WITHHELD


def test_smoke_matches_arms_and_shares_the_bases_of_a_world(study):
    """Arms share rows and initial weights, and both initializations share rows and the PCA."""
    records = [load(study.run / f"{cell.name}.json") for cell in (FIRST, SECOND)]
    for record in records:
        assert record["status"] == ml02.QUALIFIED and set(record["fits"]) == set(ml01.ARMS)
        digests = [fit["digests"] for fit in record["fits"].values()]
        assert len({(part["pretrain"], part["initial_encoder"]) for part in digests}) == 1
    first, second = (record["fits"] for record in records)
    assert first[JEPA]["digests"]["pretrain"] == second[JEPA]["digests"]["pretrain"]
    for name in ("pairing", "pre_dev"):
        part = [fits[ml01.ROW_DERANGED_JEPA]["digests"][name] for fits in (first, second)]
        assert part[0] == part[1]
    assert first[FROZEN_RANDOM]["file_sha256"] != second[FROZEN_RANDOM]["file_sha256"]
    names = {name.rsplit("-", 2)[0] for name in study.arrays[CAL]}
    assert len(names) == 12 and {"D0-SHARED-RAW_PCA8", "D0-SHARED-RAW_PCA4"} <= names


def test_cuts_precede_hold_and_hold_precedes_alt(study):
    """Every cut is the larger strict rank of its own CAL draw, frozen before HOLD and ALT."""
    needed = {HOLD: {CAL}, ALT: {CAL, HOLD}}
    assert {role for role, _ in study.draws} == {
        ml02.PROBE, ml02.NORM, CAL, ml02.CAL_B, HOLD, ALT}
    assert all(stages == needed.get(role, set()) for role, stages in study.draws)
    cuts = load(study.run / f"W{WORLD}-CAL.json")["cuts"]
    assert len(cuts) == 12 + 7 and {cut["rank"] for cut in cuts} == {1}
    for cut in cuts:
        own = [study.arrays[CAL][f"{cut['owner']}-{cut['cal']}-{condition}"]
               for condition in (CLEAN, PRIVATE_SCALE_X2)]
        assert cut["boundary"] == max(values.max() for values in own)


def test_outcomes_follow_from_the_stored_first_alarms(study):
    """Rows are complete for both CAL draws of the first cell, and one primary row per cell."""
    hold, alt = (load(study.run / f"W{WORLD}-{stage}.json") for stage in (HOLD, ALT))
    assert len(hold["contrasts"]) == len(alt["contrasts"]) == 3 * 2 * len(ml02.PAIRS)
    assert [(row["draw"], row["init_id"], row["cal"]) for row in alt["contrasts"]
            if row["reading_role"] == "PRIMARY"] == [(0, 0, CAL), (0, 1, CAL)]
    for row in alt["contrasts"]:
        hits = [study.arrays[ALT]["-".join((
            ml02.owner_of(row["draw"], row["init_id"], row[side]).name, row["cal"],
            row["condition"]))] for side in ("left", "right")]
        for cap in ml02.CAPS:
            delta = np.mean(ml02.losses(hits[0], cap) - ml02.losses(hits[1], cap))
            assert row[f"L{cap}"]["delta"] == pytest.approx(delta)
            assert (row[f"L{cap}"]["n_base"], row[f"L{cap}"]["deff"]) == (row["n_pairs"], 1.0)
    for arm in alt["arms"]:
        assert sum(arm[f"n_{name}"] for name in (
            "prealarm", "useful", "late", "miss", "invalid")) == arm["n_base"] == 4


def test_main_inference_is_gated_on_every_control_of_both_worlds(study, tmp_path, monkeypatch):
    """Absent cells of either world or one changed state stop before a row is drawn."""
    monkeypatch.setattr(tp, "draw", lambda *args: pytest.fail("drew a row"))
    spec = ml02.spec_for("ONE_DRAW_TWO_SEEDS", "PILOT")
    with pytest.raises(ValueError, match="gated.*W151-D0-I0.*W151-D0-I1.*W152-D0-I0.*W152-D0-I1"):
        ml02.run_world(spec, 151, study.lock, device="cpu", run_dir=tmp_path, private_dir=tmp_path)
    shutil.copytree(study.run, tmp_path / "run")
    shutil.copytree(study.private, tmp_path / "private")
    places = {"run_dir": tmp_path / "run", "private_dir": tmp_path / "private"}
    assert set(ml02.check_fits(ml02.SMOKE, study.lock, **places)) == {FIRST, SECOND}
    with pytest.raises(ValueError, match="identity"):
        ml02.check_fits(ml02.SMOKE, "0" * 64, **places)
    with open(tmp_path / "private" / SECOND.name / f"{ml01.ROW_DERANGED_JEPA}.pt", "ab") as file:
        file.write(b"0")
    with pytest.raises(ValueError, match="gated.*-D0-I1 ROW_DERANGED_JEPA.pt"):
        ml02.run_world(ml02.SMOKE, WORLD, study.lock, device="cpu", **places)


def test_canary_reports_costs_and_the_lock_enforces_the_budget(tmp_path):
    """One small cell gives component times without an outcome, and a tier over budget stops."""
    spec = ml02.CANARY._replace(
        recipe=ml02.SMOKE.recipe, architecture=ml02.SMOKE.architecture, chunk=2,
        counts=ml02._counts(4, 4, 1, 1))
    found = ml02.run_canary(
        spec, device="cpu", run_dir=tmp_path / "canary", private_dir=tmp_path / "states")
    assert set(found["chunk_seconds"]) == {"draw", "encode", "score"}
    assert not {"cuts", "risk", "contrasts", "arms"} & set(found)
    fixed = {"chunk_bases": 32, "chunk_seconds": {"all": 2.0}, "setup_seconds": 5.0,
             "fit_seconds": 100.0}
    assert ml02.project(fixed, ml02.spec_for("ONE_DRAW_TWO_SEEDS", "AIM")) == {
        "fit_seconds_per_world": 200.0, "final_seconds_per_world": 970.0, "total_seconds": 2340.0}
    options = ["--tier", "ONE_DRAW_ONE_SEED", "--counts", "PILOT", "--canary",
               str(tmp_path / "canary" / ml02.CANARY_FILE), "--run-dir", str(tmp_path / "run"),
               "--private-dir", str(tmp_path / "private")]
    with pytest.raises(ValueError, match="exceeds the budget"):
        ml02.main(["lock", *options, "--budget-seconds", "0.001"])
    assert not (tmp_path / "run").exists()
    assert ml02.main(["lock", *options, "--budget-seconds", "1e9"]) == 0
    digest = ml02.e0._sha256((tmp_path / "run" / ml02.LOCK).read_bytes())
    spec, lock = ml02.read_lock(tmp_path / "run", digest)
    assert lock["confounding"] == "TRAINING_DRAW_AND_INITIALIZATION_CONFOUNDED_WITH_WORLD"
    assert [cell.world for cell in spec.cells] == [151, 152] and lock["primary"]["loss"] == "L125"
    assert lock["mean_interval"]["deff"] == 1.0 and lock["band"] == [18400000, 18500000]
    assert lock["architecture"] == ml02.CANARY.architecture == ml02.e0.ARCHITECTURE
    with pytest.raises(ValueError, match="^lock sha256"):
        ml02.read_lock(tmp_path / "run", "0" * 64)


def test_the_science_stop_is_a_hard_limit():
    """The remaining time is positive before the stop and refused after it."""
    stop = ml02.datetime.fromisoformat(ml02.SCIENCE_STOP).timestamp()
    assert ml02.seconds_left(stop - 60.0) == pytest.approx(60.0)
    with pytest.raises(ValueError, match="stop has passed"):
        ml02.seconds_left(stop)

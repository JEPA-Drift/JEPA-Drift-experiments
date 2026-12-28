"""Focused CPU tests of the F28-L11 dose map: toy views, toy keys and published aggregates."""
import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from experiments import dec27_l4_parity_asymmetric as pa
from experiments import dec28_l4_center_outcomes as co
from experiments import dec28_l4_f28_l04 as l04
from experiments import dec28_l4_f28_l04_outcomes as out
from experiments import dec28_l4_f28_l11 as l11
from experiments import dec28_l4_f28_l14 as l14
from experiments import masked_night_data as d0
from experiments.masked_night_data import ALT, CAL, CLEAN, HOLD, ONSET, SHARED_DIM

PUBLISHED = Path(__file__).resolve().parents[1] / "results" / "dec28_l4_f28_l04"
COMMIT = "0" * 40


@pytest.fixture(scope="module")
def toy(tmp_path_factory):
    """Options of one complete toy run, which already includes its replay."""
    return l11.run_toy(tmp_path_factory.mktemp("f28-l11"), COMMIT)[0]


def parent_args(published):
    """Options that the predecessor gate reads."""
    return argparse.Namespace(l04_published=published, l04_private_root=None,
                              checkpoint_dir=None, device="cpu")


def arms(args, role):
    """ARM rows of one toy table."""
    table = co.read_table((args.results / f"{role}.csv").read_bytes())
    return table[table["record"] == "ARM"]


def test_keys_stay_in_the_reserved_band_and_within_the_caps():
    l11.check_choices()
    caps = {name: key.n_base for name, key in l11.KEYS[l11.PRODUCTION].items()}
    assert caps == {CAL: 512, HOLD: 1024, ALT: 128}
    for other in (l04.BAND, l14.REGION):
        assert other.stop <= l11.BAND.start or other.start >= l11.BAND.stop


def test_overlapping_roles_are_refused(monkeypatch):
    keys = {**l11.KEYS[l11.PRODUCTION], HOLD: l11.KEYS[l11.PRODUCTION][CAL]}
    monkeypatch.setitem(l11.KEYS, l11.PRODUCTION, keys)
    with pytest.raises(ValueError, match="distinct replicates"):
        l11.check_choices()


def test_quadratic_is_the_accepted_transform_at_its_coefficient():
    rows = np.random.default_rng(0).standard_normal((50, 64))
    scales = np.array([0.5, 1.0, 1.5, 2.0])
    found = l11.quadratic(rows, scales, pa.COEFFICIENT)
    assert np.array_equal(found, pa.transform(rows, scales))


@pytest.mark.parametrize("name, skewness, kurtosis", [
    ("PRIVATE_SKEW_C0_10", 0.5902056, 0.4659746), ("PRIVATE_SKEW_C0_20", 1.1261894, 1.7119342)])
def test_skew_moments(name, skewness, kurtosis):
    found = l11.moments(l11.DOSES[name])
    assert (found["mean"], found["variance"]) == (0.0, 1.0)
    assert found["skewness"] == pytest.approx(skewness, abs=1e-5)
    assert found["excess_kurtosis"] == pytest.approx(kurtosis, abs=1e-5)


def test_a_map_without_its_normalization_fails_the_identities(monkeypatch):
    def biased(rows, scales, coefficient):
        changed = rows.copy()
        changed[..., pa.STRESSED] += coefficient * rows[..., pa.STRESSED] ** 2
        return changed

    monkeypatch.setattr(l11, "quadratic", biased)
    with pytest.raises(ValueError, match="mean identity"):
        l11.check_law("PRIVATE_SKEW_C0_10")


def test_every_dose_keeps_the_target_the_shared_columns_and_the_prefix():
    source, key = out.make_source(l11.WORLDS[l11.TOY]), l11.KEYS[l11.TOY][ALT]
    drawn = {name: np.concatenate(list(l11.draw(source, key, dose)))[:, 0]
             for name, dose in l11.DOSES.items()}
    null = np.stack([d0.sample_pair(source.world, source.target, replicate=base)[0]
                     for base in range(key.first, key.first + key.n_base)])
    shifted = null.copy()
    shifted[:, l04.EPISODE.changed] += source.shift
    assert np.array_equal(drawn[CLEAN], shifted)
    for rows in drawn.values():
        assert np.array_equal(rows[..., :SHARED_DIM], drawn[CLEAN][..., :SHARED_DIM])
        assert np.array_equal(rows[:, :ONSET], drawn[CLEAN][:, :ONSET])


def test_predecessor_gate_takes_only_the_exact_published_records(tmp_path):
    args = parent_args(PUBLISHED)
    l11.check_parent(args)
    record = out.read_record(l11.l04_args(args), CAL, l11.PINNED[CAL])
    cuts = out.read_cuts(record["cuts"], 512)
    found = [cuts[(*track, "ORIENTATION_PLUS")].boundary for track in l11.TRACKS]
    assert found == [48.2735495833327, 8.608284718689601, 7.471733936526904, 7.878895806230424]
    copied = tmp_path / "published"
    shutil.copytree(PUBLISHED, copied, copy_function=shutil.copyfile)
    with open(copied / "w121" / "CAL.json", "a") as file:
        file.write("\n")
    with pytest.raises(ValueError, match="approved CAL.json"):
        l11.check_parent(parent_args(copied))


def test_only_the_matched_policy_reads_the_condition(toy):
    rows = arms(toy, HOLD)
    levels = rows.groupby(["policy", "input", "arm"])["boundary"].nunique()
    assert (levels[l11.TRANSPORTED] == 1).all()
    assert (levels[l11.MATCHED] > 1).all()
    assert len(rows) == len(l11.CELLS) == 40
    assert set(rows.loc[rows["arm"] == l04.KNOWN, "access"]) == {"PRIVILEGED_TRUE_CENTER"}


def test_tables_are_complete_and_symmetry_is_only_a_witness(toy):
    for role, n_metrics in ((HOLD, 1), (ALT, 4)):
        table = co.read_table((toy.results / f"{role}.csv").read_bytes())
        assert len(table) == len(l11.CELLS) + n_metrics * len(l11.CONTRASTS)
        rows = arms(toy, role)
        assert (rows.loc[rows["arm"] == l04.KNOWN, l11.WITNESS] == 0).all()
        assert set(rows["condition"]) == set(l11.CONDITIONS)
    assert len(l11.CONTRASTS) == 62


def test_gates_refuse_a_second_run_and_an_edited_seal(toy, tmp_path):
    with pytest.raises(ValueError, match="must still be closed"):
        l11.run_stage(toy, HOLD)
    copied = argparse.Namespace(**{**vars(toy), "results": tmp_path / "results"})
    shutil.copytree(toy.results, copied.results)
    seal = copied.results / "CAL.json"
    record = json.loads(seal.read_text())
    record["cuts"][0]["cut"]["boundary"] += 1.0
    seal.write_text(json.dumps(record))
    with pytest.raises(ValueError, match="approved CAL.json"):
        l11.run_replay(copied)


def test_first_hit_checks_reject_early_or_dose_dependent_alarms():
    shape = 3, 2, len(l11.POLICIES)
    quiet = {(condition, *track): np.full(shape, -1)
             for condition in l11.CONDITIONS for track in l11.TRACKS}
    l11.check_first_hits(HOLD, quiet)
    place = ("PRIVATE_SCALE_X2_5", *l11.RAW_JEPA)
    for tick in (64, 100):
        changed = np.full(shape, -1)
        changed[0] = tick
        with pytest.raises(ValueError, match="first hits"):
            l11.check_first_hits(HOLD, {**quiet, place: changed})
    late = np.full(shape, -1)
    late[0, 0] = 130
    l11.check_first_hits(HOLD, {**quiet, place: late})
    with pytest.raises(ValueError, match="'odd': False"):
        l11.check_first_hits(HOLD, {**quiet, ("PRIVATE_SCALE_X2_5", *l11.ODD_JEPA): late})


def test_invalid_paths_are_counted_and_withheld():
    found = l11.risk_fields(np.array([[0, 0], [130, 130], [-1, -1], [70, 70]]))
    assert (found["risk_n_alarm_base"], found["risk_n_invalid_base"]) == (2, 1)
    assert (found["attained_risk"], found["risk_state"]) == (None, l11.risk.WITHHELD)


@pytest.mark.parametrize("n_alarm, state", [
    (0, "BELOW_ALPHA"), (51, "NOT_RESOLVED"), (1024, "ABOVE_ALPHA")])
def test_risk_state_follows_the_interval(n_alarm, state):
    hits = np.full((1024, 2), -1)
    hits[:n_alarm] = 200
    assert l11.risk_fields(hits)["risk_state"] == state


def test_smoke_publishes_no_outcome(tmp_path):
    output = tmp_path / "SMOKE.json"
    assert l11.main(["smoke", "--output", str(output), "--code-commit", COMMIT]) == 0
    record = json.loads(output.read_text())
    assert record["outcomes"] == "DROPPED_NOT_EVIDENCE"
    assert not {"cuts", "rows", "csv_sha256"} & set(record)

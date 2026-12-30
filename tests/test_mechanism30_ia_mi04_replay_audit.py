"""MI04 replay audit: rotated against shared noise, base pairing and protected published cuts."""
import json
import math
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi04 as mi04
from experiments import mechanism30_ia_mi04_replay_audit as audit
from experiments import mechanism30_ia_mi04_replication as replication

SMALL = tuple(study._replace(counts=dict(study.counts, ALT=4)) for study in audit.STUDIES)
# Hand-set fixture values, not the published cuts.
CUTS = dict(
    RADIAL8=25.0, RADIAL26=52.0, COORDMAX26=14.0, GMIX26_ISO=3.0, GMIX26_WEIGHTED=3.5, JS8=6.0, JS26=7.0)
RANKS = {2048: 102, 16384: 819}
FIELDS = ["mean_difference", "standard_error", "low95", "high95"]
WEIGHTED, ISO = (audit.MIXTURES.index(name) for name in ("GMIX26_WEIGHTED", "GMIX26_ISO"))


def read(path):
    """Round-trip CSV reader."""
    return pd.read_csv(path, float_precision="round_trip")


def sign(folder):
    """Rewrite the digest listing of a fixture directory in the format of its study."""
    for name in ("SHA256SUMS", "MANIFEST.json"):
        (folder / name).unlink(missing_ok=True)
    if folder.name == "mi04":
        files = [path for path in sorted(folder.iterdir()) if path.is_file()]
        lines = [f"{replication.digest(path)}  {path.name}\n" for path in files]
        (folder / "SHA256SUMS").write_text("".join(lines))
    else:
        replication.write_manifest(folder, "MANIFEST")


def edit(folder, name, values, resign=True):
    """Overwrite whole columns of one fixture table, optionally with a matching new digest listing."""
    path = folder / f"{name}.csv"
    read(path).assign(**values).to_csv(path, index=False)
    if resign:
        sign(folder)


def publish(root, study):
    """Write a miniature published directory with hand-set cuts and HOLD rows."""
    folder = root / study.name
    folder.mkdir()
    study.freeze(folder, study.counts, dict(primary_only=True))
    n, draws = study.counts["CAL"], len(study.calibrations)
    k = RANKS[n]
    cutoffs = np.array([[CUTS[arm] + 0.5 * index for arm in study.arms] for index in range(draws)])
    labels = [dict(calibration=name) if draws > 1 else {} for name in study.calibrations]
    mi02.save(folder, study.tables["calibration"], [
        dict(label, arm=arm, alpha=0.05, n_cal=n, k=k, rank=n + 1 - k, cutoff=cutoff, status="ATTAINABLE")
        for label, row in zip(labels, cutoffs) for arm, cutoff in zip(study.arms, row)])
    mi02.save(folder, study.tables["hold"], [
        dict(
            label, comparison="PRIOR_ALLOCATION", arm_a=audit.MIXTURES[0], arm_b=audit.MIXTURES[1], low90=-0.004,
            high90=0.012, reading="EQUIVALENCE_UNESTABLISHED")
        for label in labels])
    replayed = study.replay(cutoffs, study.counts["ALT"])
    for role in study.keys:
        mi02.save(folder, study.tables[role], getattr(replayed, role))
    sign(folder)


@pytest.fixture(scope="module")
def published(tmp_path_factory):
    """Miniature results root shared by the module and never edited."""
    root = tmp_path_factory.mktemp("published")
    for study in SMALL:
        publish(root, study)
    return root


@pytest.fixture
def results(published, tmp_path, monkeypatch):
    """Editable copy of the results root with every route to a CAL or HOLD draw or a new cut disabled."""
    def forbidden(*_):
        raise AssertionError("CAL, HOLD or a cut was recomputed")

    for module in (mi04, replication):
        for name in ("null_maxima", "calibrate"):
            monkeypatch.setattr(module, name, forbidden)
    monkeypatch.setattr(mi02, "strict_cutoff", forbidden)
    monkeypatch.setattr(audit, "STUDIES", SMALL)
    return Path(shutil.copytree(published, tmp_path / "results"))


def run(results, output, *extra):
    """Run the command line."""
    audit.main(["--results", str(results), "--output", str(output), *extra])


def test_frozen_counts():
    assert [study.counts["ALT"] for study in audit.STUDIES] == [256, 1024]
    assert [study.calibrations for study in audit.STUDIES] == [("CAL",), ("CAL_A", "CAL_B")]


def test_rotation_is_proper_and_maps_the_direction():
    one, two = np.random.default_rng(3).standard_normal((2, mi04.DIMENSION))
    turn = audit.rotation(one, two)
    np.testing.assert_allclose(turn @ turn.T, np.eye(mi04.DIMENSION), atol=1e-12)
    np.testing.assert_allclose(turn @ replication.unit(one), replication.unit(two), atol=1e-12)
    assert np.linalg.det(turn) == pytest.approx(1.0)


def test_rotated_noise_differs_from_same_unrotated_noise():
    rows = np.random.default_rng(7).standard_normal((3, mi04.HORIZON, mi04.DIMENSION))
    first8, sphere = np.zeros((2, 3, mi04.DIMENSION))
    first8[:, 0] = 0.5
    sphere[:, 20] = 0.5
    scores, defects = audit.rotation_scores(rows, first8, sphere)
    assert max(defects.values()) < 1e-12
    assert audit.score_gap(scores, "rotated", ISO) < 1e-9
    assert audit.score_gap(scores, "same_noise", ISO) > 1e-2
    assert audit.score_gap(scores, "rotated", WEIGHTED) > 1e-2


def test_law_cost_averages_signs_within_base():
    study = audit.STUDIES[1]._replace(calibrations=("CAL_A",))
    alarms = np.full((1, 2, 2, 2, 3), np.inf)
    alarms[0, audit.SPHERE, WEIGHTED, 0, 0] = 81.0
    alarms[0, audit.FIRST8, WEIGHTED, 0, 2] = 84.0
    weighted, isotropic, difference = audit.law_costs(study, alarms)
    assert (weighted["bases"], weighted["sum"], weighted["sum_squares"]) == (3, -1.5, 1892.25)
    assert weighted["mean_difference"] == pytest.approx(-0.5)
    assert weighted["standard_error"] == pytest.approx(math.sqrt(315.25))
    assert (isotropic["mean_difference"], isotropic["status"]) == (0.0, "ZERO_VARIANCE")
    assert [difference[name] for name in FIELDS] == [weighted[name] for name in FIELDS]


@pytest.mark.parametrize("module, replay, shape, prefix", [
    (mi04, audit.replay_mi04, (1, 7), ()), (replication, audit.replay_replication, (2, 2), ("FINAL",))])
def test_laws_share_innovations_and_keep_direction_keys(monkeypatch, module, replay, shape, prefix):
    calls, original = [], module.generator

    def record(*key):
        calls.append(key)
        return original(*key)

    monkeypatch.setattr(module, "generator", record)
    replay(np.full(shape, 5.0), 2)
    innovations = [(*prefix, "ALT", base) for base in range(2)]
    directions = [(*prefix, "GEOMETRY", width, base) for width in (8, 26) for base in range(2)]
    assert sorted(calls) == sorted(innovations + directions)


def test_replay_reconciles_and_preserves_published_readings(results, tmp_path):
    output = tmp_path / "audit"
    run(results, output)
    costs = read(output / "LAW_COST.csv").set_index(["study", "calibration", "arm"])
    assert len(costs) == 9
    assert (costs["bases"] == 4).all() and (costs["standing"] == "POST_HOC_REPLAY").all()
    old = read(results / "mi04" / "ALT_LAW_COST.csv")
    old = old[old["endpoint"] == "L64"].set_index("arm")
    for arm in audit.MIXTURES:
        assert list(costs.loc[("mi04", "CAL", arm), FIELDS]) == pytest.approx(list(old.loc[arm, FIELDS]))
    new = read(results / "mi04_replication" / "PRIMARY_ALT_INTERACTION.csv")
    new = new[new["endpoint"] == "L64"].set_index("calibration")
    fields = [*FIELDS, "sum", "sum_squares"]
    for name in ("CAL_A", "CAL_B"):
        row = costs.loc[("mi04_replication", name, "WEIGHTED_MINUS_ISO"), fields]
        assert list(row) == pytest.approx(list(new.loc[name, fields]))
    turns = read(output / "ROTATION.csv")
    turns = turns[turns["arm"] == "GMIX26_ISO"]
    assert (turns["rotated_score_gap"] <= 1e-9).all() and (turns["rotated_alarm_changes"] == 0).all()
    assert (turns["same_noise_score_gap"] > 1e-3).all()
    holds = read(output / "PUBLISHED_HOLD_CONTRASTS.csv").set_index(["study", "calibration"])
    assert holds.loc[("mi04_replication", "CAL_A"), "reading"] == "EQUIVALENCE_UNESTABLISHED"
    assert "not matched risk" in json.loads((output / "AUDIT.json").read_text())["notes"]["standing"]


@pytest.mark.parametrize("folder, table", [("mi04", "CALIBRATION"), ("mi04_replication", "PRIMARY_CALIBRATION")])
@pytest.mark.parametrize("values, resign, message", [
    (dict(cutoff=-1000.0), False, "DIGEST_MISMATCH"), (dict(cutoff=-1000.0), True, "TABLE_MISMATCH"),
    (dict(alpha=0.1), True, "CALIBRATION_MISMATCH"), (dict(arm="GMIX26_ISO"), True, "CALIBRATION_MISMATCH")])
def test_altered_cut_inputs_are_refused(results, tmp_path, folder, table, values, resign, message):
    edit(results / folder, table, values, resign)
    with pytest.raises(RuntimeError, match=message):
        run(results, tmp_path / "audit")
    assert not (tmp_path / "audit").exists()


def test_missing_listing_is_refused(results, tmp_path):
    (results / "mi04" / "SHA256SUMS").unlink()
    with pytest.raises(RuntimeError, match="DIGEST_LISTING_MISSING"):
        run(results, tmp_path / "audit")


@pytest.mark.parametrize("folder", ["mi04", "mi04_replication"])
def test_altered_seed_is_refused(results, tmp_path, folder):
    path = results / folder / "DESIGN.json"
    design = json.loads(path.read_text())
    design["seeds"]["root"] += 1
    path.write_text(json.dumps(design))
    sign(results / folder)
    with pytest.raises(RuntimeError, match="DESIGN_MISMATCH.*seeds"):
        run(results, tmp_path / "audit")


@pytest.mark.parametrize("values, message", [
    (dict(reading=audit.EQUIVALENT), "HOLD_READING_MISMATCH"),
    (dict(reading=audit.EQUIVALENT, high90=0.004), "FAILED_EQUIVALENCE_NOT_PRESERVED")])
def test_failed_equivalence_cannot_be_rewritten(results, tmp_path, values, message):
    edit(results / "mi04_replication", "PRIMARY_HOLD_CONTRASTS", values)
    with pytest.raises(RuntimeError, match=message):
        run(results, tmp_path / "audit")


def test_command_line_has_no_cut_option(results, tmp_path):
    with pytest.raises(SystemExit):
        run(results, tmp_path / "audit", "--cutoff", "3.0")


def test_output_must_be_new_and_outside_the_inputs(results, tmp_path):
    occupied = tmp_path / "occupied"
    occupied.mkdir()
    (occupied / "keep.txt").write_text("keep")
    for output in (occupied, results / "mi04" / "audit"):
        with pytest.raises(SystemExit):
            run(results, output)
    assert (occupied / "keep.txt").read_text() == "keep"
    assert not (results / "mi04" / "audit").exists()

"""Focused tests of the MI02 sequential 64-row radial control."""
import json

import numpy as np
import pytest

from experiments import mechanism30_ia_mi02 as reference
from experiments import mechanism30_ia_mi02_radial64 as radial
from jepadrift.monitors import bridge_scores as kernel


@pytest.fixture
def rows():
    return np.random.default_rng(7).standard_normal((2, reference.HORIZON, reference.DIMENSION))


def arm(name):
    return radial.NAMES.index(name)


def test_radial_matches_direct_inclusive_windows(rows):
    scores = radial.radial_scores(rows[..., :8])
    assert np.isneginf(scores[:, :64]).all()
    for tick in range(65, 181):
        total = rows[:, tick - 64:tick, :8].sum(axis=1)
        np.testing.assert_allclose(scores[:, tick - 1], (total ** 2).sum(axis=1) / 64, rtol=1e-10)


def test_radial_includes_current_row_and_js_estimator_is_strictly_past(rows, monkeypatch):
    original, means = kernel._tilt, []

    def spy(mean, past, metric):
        means.append(mean.copy())
        return original(mean, past, metric)

    monkeypatch.setattr(kernel, "_tilt", spy)
    moved = rows.copy()
    moved[:, 100, 0] += 3.0
    for paths in (rows, moved):
        reference.score_paths(paths[..., :8])
    before, after = np.split(np.stack(means), 2)
    changed = (radial.radial_scores(rows[..., :8]) != radial.radial_scores(moved[..., :8])).any(axis=0)
    np.testing.assert_array_equal(np.flatnonzero(changed), np.arange(100, 164))
    for column, window in enumerate(kernel.WINDOWS):
        ticks = np.flatnonzero((before != after)[:, :, column].any(axis=(1, 2))) + 64
        np.testing.assert_array_equal(ticks, np.arange(101, min(101 + window, 180)))
    np.testing.assert_allclose(before[0, :, 3], rows[:, :64, :8].mean(axis=1), rtol=1e-12)


def test_row_one_has_expired_at_the_first_score(rows):
    moved = rows.copy()
    moved[:, 0] += 5.0
    np.testing.assert_array_equal(radial.radial_scores(rows), radial.radial_scores(moved))


def test_arms_are_nested_and_js_is_unchanged(rows):
    scores = radial.score_arms(rows)
    for name in ("JS8", "JS20"):
        expected = reference.score_paths(rows[..., :radial.ARMS[name][1]])
        np.testing.assert_array_equal(scores[arm(name)], expected)
    moved = rows.copy()
    moved[..., 8:] += 1.0
    same = [np.array_equal(one, two) for one, two in zip(scores, radial.score_arms(moved))]
    assert same == [True, False, True, False]


@pytest.mark.parametrize("value", (np.nan, 1e200))
def test_invalid_path_is_flagged_in_every_arm(rows, value):
    rows[1, 3, 0] = value
    invalid = np.isnan(radial.score_arms(rows))
    assert invalid[:, 1].all() and not invalid[:, 0].any()


def test_signed_shift_changes_nothing_before_onset(rows):
    null = radial.score_arms(rows)
    for copy, sign in zip(reference.signed_copies(rows), (1.0, -1.0)):
        expected = np.zeros_like(rows)
        expected[:, 80:144, 0] = 0.5 * sign
        np.testing.assert_allclose(copy - rows, expected, atol=1e-12)
        scores = radial.score_arms(copy)
        np.testing.assert_array_equal(scores[..., :80], null[..., :80])
        assert (scores[arm("RADIAL8"):, :, 80] != null[arm("RADIAL8"):, :, 80]).all()


def test_streams_are_fresh_role_separated_and_chunk_invariant():
    np.testing.assert_array_equal(radial.draw("CAL", 0, 3)[1:2], radial.draw("CAL", 1, 2))
    draws = [radial.draw(role, 0, 1) for role in radial.ROLE_CODES]
    draws += [reference.draw(role, 0, 1) for role in reference.ROLE_CODES]
    assert len({block.tobytes() for block in draws}) == 8


def test_cutoff_rank_ties_and_unattainable_level():
    maxima = np.tile(np.arange(1.0, 2049.0)[:, None], (1, 4))
    cutoffs, table = radial.calibrate(maxima)
    assert (cutoffs[reference.ALPHAS.index(0.05)] == 1947.0).all()
    assert {entry["k"] for entry in table if entry["alpha"] == 0.05} == {102}
    risks = radial.hold_tables(maxima, cutoffs)[0]
    assert {entry["alarmed"] for entry in risks if entry["alpha"] == 0.05} == {101}
    assert np.isposinf(radial.calibrate(maxima[:2])[0]).all()


def test_endpoint_partition_and_losses():
    alarms = np.array([80.0, 81.0, 144.0, 145.0, 180.0, np.inf, np.nan])
    values = radial.endpoints(alarms)
    np.testing.assert_array_equal(values["L64"], [64, 1, 64, 64, 64, 64, np.nan])
    np.testing.assert_array_equal(values["L125"], [125, 1, 64, 125, 125, 125, np.nan])
    np.testing.assert_array_equal(values["USEFUL"], [0, 1, 1, 0, 0, 0, np.nan])
    counts = {key: int(mask.sum()) for key, mask in reference.partition(alarms).items()}
    assert counts == dict(prealarm=1, useful=2, late=2, miss=1, invalid=1)


def test_alternative_averages_signs_within_base_and_forms_the_interaction():
    block = np.full((4, 2, 3), np.inf)
    block[arm("RADIAL20")] = [[81, 82, 83], [83, 82, np.inf]]
    outcomes, contrasts = radial.alternative_tables(np.stack([block] * 3))
    found = {(row["contrast"], row["endpoint"]): row for row in contrasts if row["alpha"] == 0.05}
    for name in ("RADIAL20_MINUS_RADIAL8", "INTERACTION"):
        assert found[name, "L64"]["bases"] == 3
        assert found[name, "L64"]["mean_difference"] == pytest.approx(-51.5)
        assert found[name, "L125"]["mean_difference"] == pytest.approx(-307 / 3)
        assert found[name, "USEFUL"]["mean_difference"] == pytest.approx(2.5 / 3)
    assert found["JS20_MINUS_JS8", "L64"]["status"] == "ZERO_VARIANCE"
    assert len(outcomes) == 24


def test_hold_counts_pairs_and_interaction_with_strict_ties():
    maxima = np.zeros((40, 4))
    for name, alarmed in dict(JS20=[0], RADIAL8=[2, 3, 4], RADIAL20=[0, 1, 2, 3]).items():
        maxima[alarmed, arm(name)] = 1.0
    _, contrasts, interactions = radial.hold_tables(maxima, np.zeros((3, 4)))
    first = contrasts[0]
    assert [first[key] for key in ("both", "a_only", "b_only", "neither")] == [2, 2, 1, 35]
    counts = [interactions[0][f"count_{label}"] for label in radial.LEVELS]
    assert counts == [0, 1, 38, 1, 0]
    assert interactions[0]["mean_difference"] == pytest.approx(0.0)


@pytest.fixture
def record(monkeypatch):
    tables, events = {}, []
    save, draw, design = reference.save, radial.draw, radial.write_design

    def spy_save(output, name, table):
        tables[name] = table
        save(output, name, table)

    def spy_draw(role, first, stop):
        events.append(role)
        return draw(role, first, stop)

    def spy_design(*arguments):
        events.append("DESIGN")
        design(*arguments)

    monkeypatch.setattr(reference, "save", spy_save)
    monkeypatch.setattr(radial, "draw", spy_draw)
    monkeypatch.setattr(radial, "write_design", spy_design)
    return tables, events


def check_manifest(output, tables):
    manifest = json.loads((output / "MANIFEST.json").read_text())
    assert {"DESIGN.json", *(f"{name}.csv" for name in tables)} <= set(manifest)
    assert all(radial.digest(output / name) == value for name, value in manifest.items())


def test_pilot_uses_only_the_excluded_role(tmp_path, record):
    tables, events = record
    radial.main(["pilot", "--bases", "2", "--output", str(tmp_path / "run")])
    assert events == ["DESIGN", "PILOT", "PILOT"]
    tiers = tables["PILOT_TIERS"]
    assert list(tiers[0]) == ["tier", "cal", "hold", "alt", "projected_seconds"]
    assert [tuple(row.values())[:4] for row in tiers] == [
        ("PREFERRED", 16384, 16384, 1024), ("INTERMEDIATE", 8192, 8192, 512), ("REDUCED", 2048, 4096, 256)]
    check_manifest(tmp_path / "run", tables)


def test_final_freezes_design_then_scores_one_tier(tmp_path, monkeypatch, record):
    tables, events = record
    monkeypatch.setitem(radial.TIERS, "REDUCED", (40, 30, 4))
    command = ["final", "--tier", "REDUCED", "--output", str(tmp_path / "run")]
    radial.main(command)
    assert events == ["DESIGN", "CAL", "HOLD", "ALT"]
    keys = "prealarm", "useful", "late", "miss", "invalid"
    assert all(sum(row[key] for key in keys) == 4 for row in tables["ALT_PARTITION"])
    check_manifest(tmp_path / "run", tables)
    with pytest.raises(SystemExit):
        radial.main(command)

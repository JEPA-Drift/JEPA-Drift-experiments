"""MI03 checks: map conventions, equivariance, named departures, cutoff scenarios and treatment of ties."""
import math

import numpy as np
import pytest

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi03 as mi03
from jepadrift.monitors import bridge_scores as kernel

COVARIANT = ("FULL_ISOTROPIC", "FULL_ADAPTIVE", "PCA8_TRANSPORTED")


@pytest.fixture(scope="module")
def frames():
    return mi03.build_frames(*mi03.population())


@pytest.fixture(scope="module")
def small(tmp_path_factory):
    output = tmp_path_factory.mktemp("mi03")
    return output, mi03.run(output, cal=40, hold=24, alt=16)


def test_row_operator_and_its_transpose_describe_the_same_map():
    row = np.arange(1.0, 27.0) ** 2
    linear = mi03.row_operator(26, 7)
    expected = row - row[7]
    expected[7] = -row[7]
    np.testing.assert_array_equal(row @ linear, expected)
    np.testing.assert_array_equal(linear.T @ row, expected)
    np.testing.assert_array_equal(linear @ linear, np.eye(26))


def test_geometry_is_transported_while_the_refitted_plane_differs(frames):
    assert [row["check"] for row in mi03.geometry_checks(*frames) if not row["passed"]] == []
    values = {row["quantity"]: row["value"] for row in mi03.geometry_quantities(*frames)}
    conditions = [value for name, value in values.items() if name.endswith("_condition")]
    assert len(conditions) == 5 and max(conditions) <= mi03.CONDITION_LIMIT
    assert values["plane_smallest_cosine"] < 1.0 - 1e-6
    assert values["rotation_largest_departure_from_identity"] > 1e-3


def test_declared_shift_has_its_information_and_a_known_top_eight_share():
    root, shift = mi03.population()
    covariance = root @ root.T
    assert mi03.information(shift, covariance) == pytest.approx(0.125)
    assert mi03.information(shift, covariance, mi03.top_encoder(covariance)) == pytest.approx(0.125 * 8 / 26)


def test_condition_limit_is_refused():
    with pytest.raises(RuntimeError, match="SYNTHETIC_CONDITION_ABOVE_LIMIT"):
        mi03.symmetric_power(np.diag([1.0, 1e5]), -0.5)


def test_full_shrinker_is_orthogonally_equivariant_and_its_diagonal_is_not():
    rng = np.random.default_rng(3)
    past = rng.standard_normal((5, kernel.MEMORY, 26)) * np.linspace(0.5, 1.5, 26)
    means = rng.standard_normal((5, 4, 26))
    turn = np.linalg.qr(rng.standard_normal((26, 26)))[0]
    shrunk = kernel._shrunk_covariance(past)
    np.testing.assert_allclose(kernel._shrunk_covariance(past @ turn.T), turn @ shrunk @ turn.T, atol=1e-12)
    full, diagonal = (kernel._tilt(means, past, metric) for metric in ("full", "diagonal"))
    turned = means @ turn.T, past @ turn.T
    np.testing.assert_allclose(kernel._tilt(*turned, "full"), full @ turn.T, atol=1e-10)
    assert np.abs(kernel._tilt(*turned, "diagonal") - diagonal @ turn.T).max() > 1e-3
    order, signs = rng.permutation(26), rng.choice([-1.0, 1.0], 26)
    relabelled = kernel._tilt((means * signs)[..., order], (past * signs)[..., order], "diagonal")
    np.testing.assert_allclose(relabelled, (diagonal * signs)[..., order], atol=1e-12)


def test_shrinking_before_whitening_does_not_commute_with_the_map():
    past = np.random.default_rng(5).standard_normal((3, kernel.MEMORY, 26))
    linear = mi03.row_operator(26, 7)
    carried = linear.T @ kernel._shrunk_covariance(past) @ linear
    assert np.abs(kernel._shrunk_covariance(past @ linear) - carried).max() > 1e-3


def test_radial_energy_and_an_active_isotropic_cap_coincide(frames):
    root, shift = mi03.population()
    checks = mi03.radial_checks(*frames, mi03.draw_rows(root, 6.0 * shift, "ALT", 4))
    assert all(row["passed"] and row["cap_active_share"] > 0.0 for row in checks)


def constant_scores(paths):
    return {frame: {name: np.ones((paths, 3)) for name in mi03.ARMS} for frame in (mi03.SOURCE, mi03.TRANSFORMED)}


def test_cutoff_rank_and_tied_maxima_are_conservative():
    assert mi02.strict_cutoff(np.arange(1.0, 2049.0), 0.05) == (1947.0, 102)
    cutoffs, table = mi03.calibrate("CAL_SHARED", constant_scores(40))
    assert set(cutoffs.values()) == {1.0}
    assert {row["source_paths_at_cutoff"] for row in table} == {40}
    scores = np.ones((40, 3))
    counts = mi03.disagreements(scores, scores, (1.0, 1.0), 1e-8)
    assert (counts["source_alarms"], counts["transformed_alarms"], counts["near_tie_paths"]) == (0, 0, 40)


def test_unattainable_control_gives_an_infinite_cutoff_without_alarms():
    cutoffs, table = mi03.calibrate("CAL_SHARED", constant_scores(8))
    assert set(cutoffs.values()) == {math.inf}
    assert {(row["status"], row["cutoff_gap"]) for row in table} == {("UNATTAINABLE_NONTRIVIAL_CONTROL", 0.0)}
    counts = mi03.disagreements(np.ones((8, 3)), np.ones((8, 3)), (math.inf, math.inf), 1e-8)
    assert counts["source_alarms"] == counts["near_tie_paths"] == 0


def test_disagreements_are_counted_before_and_after_tolerance():
    source = np.array([[1.0, 0.0], [3.0, 0.0], [0.0, 3.0]])
    transformed = np.array([[1.0 + 1e-12, 0.0], [0.0, 3.0], [0.0, 3.0]])
    counts = mi03.disagreements(source, transformed, (1.0, 1.0), 1e-8)
    assert counts["near_tie_paths"] == 1
    assert counts["alarm_disagreements_before_tolerance"] == 1
    assert counts["alarm_disagreements_after_tolerance"] == 0
    assert counts["tick_disagreements_before_tolerance"] == 2
    assert counts["tick_disagreements_after_tolerance"] == 1


def test_only_the_covariant_arms_keep_their_scores_and_order_statistics(small):
    tables = small[1]
    assert mi03.failures(tables) == []
    assert all(row["within_tolerance"] == (row["arm"] in COVARIANT) for row in tables["SCORE_GAPS"])
    assert all(row["same_order_path"] for row in tables["CUTOFFS"] if row["arm"] in COVARIANT)


def test_cutoff_scenarios_stay_distinct(small):
    tables = small[1]
    cutoffs = {(row["cal_stream"], row["arm"], row["alpha"]): row for row in tables["CUTOFFS"]}
    for row in tables["ALARM_CONTRASTS"]:
        key, independent = (row["arm"], row["alpha"]), row["scenario"] == "INDEPENDENT_CAL"
        shared, other = cutoffs[("CAL_SHARED", *key)], cutoffs[(mi03.SCENARIOS[row["scenario"]], *key)]
        assert row["source_cutoff"] == shared["source_cutoff"]
        assert row["transformed_cutoff"] == other["transformed_cutoff"]
        if row["arm"] in COVARIANT:
            assert row["difference_from"] == ("CAL_REDRAW" if independent else "ROUNDING_ONLY")
            assert (row["cutoff_gap"] > shared["tolerance"]) == independent


def test_a_failed_covariant_check_is_reported_and_sets_the_exit_code(small, tmp_path, monkeypatch):
    tables = dict(small[1])
    tables["SCORE_GAPS"] = [dict(row, within_tolerance=False) for row in tables["SCORE_GAPS"]]
    assert mi03.failures(tables) == [f"{name}_SCORES" for name in COVARIANT]
    monkeypatch.setattr(mi03, "run", lambda *sizes: tables)
    assert mi03.main(["--output", str(tmp_path / "new")]) == 1


def test_streams_are_isolated_and_bases_do_not_depend_on_the_count():
    keys = [(role, base, draw) for role, draw in mi03.STREAMS.values() for base in range(2)]
    keys += [("GEOMETRY", 0, 0), ("FIT", 0, 0)]
    assert len({tuple(mi03.generator(*key).standard_normal(4)) for key in keys}) == len(keys)
    root, shift = mi03.population()
    longer = mi03.draw_rows(root, shift, "HOLD", 3)
    np.testing.assert_array_equal(longer[:2], mi03.draw_rows(root, shift, "HOLD", 2))


def test_aggregate_files_are_written_and_a_used_directory_is_refused(small):
    output, tables = small
    assert all((output / f"{name}.csv").is_file() for name in ("DESIGN", *tables))
    with pytest.raises(SystemExit):
        mi03.main(["--output", str(output)])

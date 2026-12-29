"""MI04 checks: clocks, window sums, prior law, shift geometry, strict calibration and pairing."""
import json

import numpy as np
import pytest

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi04 as mi04


def drifting_rows(paths=3):
    """Normal paths with a sustained mean so that every arm, including LR-JS, is active."""
    return np.random.default_rng(4).standard_normal((paths, mi04.HORIZON, mi04.DIMENSION)) + 0.5


def test_scores_use_the_current_tick_and_never_the_future():
    rows, cut = drifting_rows(), 100
    altered = rows.copy()
    altered[:, cut:] += 1.0
    before, after = mi04.score_arms(rows), mi04.score_arms(altered)
    assert before.shape == (len(mi04.NAMES), 3, mi04.HORIZON)
    np.testing.assert_allclose(after[..., :cut], before[..., :cut], rtol=1e-12)
    assert (after[..., cut] != before[..., cut]).all()
    assert np.isneginf(before[..., :64]).all() and np.isfinite(before[..., 64:]).all()


@pytest.mark.parametrize("tick", (65, 100, 180))
def test_scans_match_direct_window_sums(tick):
    rows = drifting_rows()
    expected = []
    for window in (16, 32, 64, 128):
        count = min(window, tick)
        total = rows[:, tick - count:tick].sum(axis=1)
        radial = total ** 2 / count
        mixtures = []
        for prior in (np.full(26, 0.25 / 26), np.array([0.025] * 8 + [0.05 / 18] * 18)):
            posterior = np.linalg.inv(np.diag(1.0 / prior) + count * np.eye(26))
            penalty = np.linalg.slogdet(np.eye(26) + count * np.diag(prior))[1]
            mixtures.append(0.5 * (np.einsum("pi,ij,pj->p", total, posterior, total) - penalty))
        expected.append([radial[:, :8].sum(axis=1), radial.sum(axis=1), radial.max(axis=1), *mixtures])
    np.testing.assert_allclose(mi04.scan_scores(rows)[..., tick - 1], np.max(expected, axis=0), rtol=1e-9)


def test_gaussian_priors_share_the_budget_and_give_unit_mean_ratios():
    for prior, leading in zip(mi04.PRIORS.values(), (0.25 * 8 / 26, 0.2)):
        assert prior.shape == (26,) and prior.sum() == pytest.approx(0.25)
        assert prior[:8].sum() == pytest.approx(leading)
        nodes, weights = np.polynomial.hermite_e.hermegauss(80)
        for count in (16, 128):
            for variance in np.unique(prior):
                square = count * nodes[:, None] ** 2
                ratio = np.exp(mi04.gaussian_log_lr(square, np.full(len(nodes), count), np.array([variance])))
                assert weights @ ratio / weights.sum() == pytest.approx(1.0, abs=1e-8)


def test_shift_geometry_clock_and_sign_pairing():
    innovations = mi04.draw("ALT", 0, 5)
    for width in mi04.LAWS.values():
        shifts = mi04.draw_shifts("GEOMETRY", width, 0, 5)
        np.testing.assert_allclose(np.linalg.norm(shifts, axis=1), 0.5)
        assert np.count_nonzero(shifts) == 5 * width and not shifts[:, width:].any()
        np.testing.assert_array_equal(shifts[3:], mi04.draw_shifts("GEOMETRY", width, 3, 5))
        plus, minus = mi04.changed_paths(innovations, shifts)
        np.testing.assert_allclose((plus + minus) / 2.0, innovations, atol=1e-12)
        expected = np.zeros_like(innovations)
        expected[:, 80:144] = shifts[:, None]
        np.testing.assert_allclose(plus - innovations, expected, atol=1e-12)
    first, sphere = mi04.retention_table([mi04.draw_shifts("GEOMETRY", w, 0, 400) for w in mi04.LAWS.values()])
    assert first["mean_retention"] == pytest.approx(1.0) and first["mean_full_information"] == pytest.approx(0.125)
    assert sphere["mean_full_information"] == pytest.approx(0.125)
    assert sphere["mean_retention"] == pytest.approx(8 / 26, abs=0.04)


def test_role_streams_are_disjoint():
    starts = [mi04.generator(role, 0).standard_normal() for role in ("PILOT", "CAL", "HOLD", "ALT")]
    starts += [
        mi04.generator(role, width, 0).standard_normal()
        for role in ("PILOT_GEOMETRY", "GEOMETRY") for width in mi04.LAWS.values()]
    assert len(set(starts)) == 8
    assert len(set(mi04.ROLE_CODES.values())) == len(mi04.ROLE_CODES)


def test_no_reset_at_onset():
    rows = drifting_rows()
    altered = rows.copy()
    altered[:, 79] += 1.0
    onset = mi02.ONSET - 1
    assert (mi04.score_arms(altered)[..., onset] != mi04.score_arms(rows)[..., onset]).all()
    spike = np.zeros((1, mi04.HORIZON, mi04.DIMENSION))
    spike[:, 69] = 10.0
    alarms = mi02.first_alarms(mi04.scan_scores(spike)[1], 50.0)
    assert alarms.tolist() == [70.0]
    assert mi02.partition(alarms)["prealarm"].all() and mi02.endpoints(alarms)["L64"].tolist() == [64.0]


def test_calibration_rank_and_strict_ties():
    maxima = np.repeat(np.arange(2048.0)[:, None], len(mi04.NAMES), axis=1)
    cutoffs, table = mi04.calibrate(maxima)
    assert (cutoffs == 1946.0).all() and {(row["k"], row["rank"]) for row in table} == {(102, 1947)}
    risks, _ = mi04.hold_tables(maxima, cutoffs)
    assert {row["alarmed"] for row in risks} == {101}
    tied = np.full((1, mi04.HORIZON), 1946.0)
    assert np.isposinf(mi02.first_alarms(tied, cutoffs[0])).all()
    assert np.isposinf(mi04.calibrate(maxima[:10])[0]).all()


def test_contrasts_average_signs_within_base():
    alarms = np.full((2, len(mi04.NAMES), 2, 3), np.inf)
    alarms[0, mi04.NAMES.index("RADIAL8"), 0] = (81.0, 90.0, 144.0)
    _, contrasts, costs = mi04.alternative_tables(alarms)
    row = next(r for r in contrasts if r["comparison"] == "TRUNCATION_RADIAL" and r["endpoint"] == "L64")
    assert row["law"] == "UNIFORM_FIRST8" and row["bases"] == 3
    assert row["mean_difference"] == pytest.approx(19.5)
    cost = next(r for r in costs if r["arm"] == "RADIAL8" and r["endpoint"] == "USEFUL")
    assert cost["mean_difference"] == pytest.approx(-0.5)


def test_small_run_reuses_one_cutoff_and_reports_complete_partitions(tmp_path, monkeypatch):
    tables = {}
    monkeypatch.setattr(mi02, "save", lambda output, name, table: tables.update({name: table}))
    mi04.final(tmp_path, dict(CAL=40, HOLD=20, ALT=3))
    design = json.loads((tmp_path / "DESIGN.json").read_text())
    assert design["tier"] == "UNLISTED" and design["alpha"] == 0.05
    assert [row["arm"] for row in tables["CALIBRATION"]] == list(mi04.NAMES)
    assert len(tables["ALT_PARTITION"]) == 2 * len(mi04.NAMES) * 2
    for row in tables["ALT_PARTITION"]:
        assert sum(row[key] for key in ("prealarm", "useful", "late", "miss", "invalid")) == row["bases"] == 3
    assert len(tables["ALT_CONTRASTS"]) == 2 * 2 * len(mi04.CONTRASTS)
    assert len(tables["ALT_LAW_COST"]) == 2 * len(mi04.NAMES)
    assert len(tables["HOLD_CONTRASTS"]) == len(mi04.CONTRASTS)


def test_invalid_paths_stay_separate():
    rows = drifting_rows(2)
    rows[0, 170, 3] = np.inf
    scores = mi04.score_arms(rows)
    assert np.isnan(scores[:, 0]).all() and np.isfinite(scores[:, 1, 64:]).all()

"""Focused checks of the MI05 nuisance order, calibration laws and first-alarm partition."""
import math

import numpy as np
import pandas as pd
import pytest

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi05 as mi05

WINDOW = slice(80, 144)


def test_nuisance_scales_before_the_shift():
    base = mi05.draw("PILOT", 0, 2)
    cells = mi05.changed_paths(base)[mi05.LAYOUT]
    amounts = np.array([[0.5, -0.5, 0.5, -0.5, 0.0], [0.5, -0.5, 0.75, -0.75, 0.0]])
    for stratum, scale in enumerate((1.0, 1.5)):
        for variant, amount in enumerate(amounts[stratum]):
            expected = base.copy()
            expected[:, WINDOW] *= scale
            expected[:, WINDOW, 0] += amount
            np.testing.assert_array_equal(cells[stratum, variant], expected)
    np.testing.assert_array_equal(cells[:, 4], mi05.null_paths(base))


def test_nominal_information():
    values = {(row["stratum"], row["family"]): row["nominal_information"] for row in mi05.information_table()}
    assert values["CLEAN", "RAW_SHIFT"] == values["CLEAN", "SCALE_ADJUSTED_SHIFT"] == 0.125
    assert values["NUISANCE", "RAW_SHIFT"] == pytest.approx(0.125 / 2.25)
    assert values["NUISANCE", "SCALE_ADJUSTED_SHIFT"] == pytest.approx(0.125)


def test_scores_before_the_nuisance_are_identical():
    clean, noisy = mi05.score_cells(mi05.null_paths(mi05.draw("PILOT", 0, 2)))
    np.testing.assert_allclose(clean[:, :80], noisy[:, :80], rtol=1e-10, atol=1e-12)
    assert np.isneginf(clean[:, :64]).all() and np.isfinite(clean[:, 64:]).all()
    assert not np.allclose(clean[:, 80:], noisy[:, 80:])


def test_mixture_uses_one_separate_fair_label_per_base():
    labels = mi05.mixture_labels(1000)
    assert set(labels.tolist()) == {0, 1} and 400 < labels.sum() < 600
    np.testing.assert_array_equal(mi05.mixture_labels(50), labels[:50])
    assert len(set(mi05.ROLE_CODES.values())) == len(mi05.ROLE_CODES)
    maxima = np.stack([np.arange(39.0), 100.0 + np.arange(39.0)], axis=1)
    chosen = np.arange(39) % 2
    cutoffs, components, _ = mi05.fit(maxima, chosen)
    assert cutoffs[1] == np.sort(maxima[np.arange(39), chosen])[37]
    assert components[2]["nuisance_paths"] == 19 and components[2]["n_cal"] == 39


def test_ties_are_strict():
    maxima = np.ones((39, 2))
    maxima[0] = 2.0
    cutoffs, _, _ = mi05.fit(maxima, np.zeros(39, dtype=int))
    np.testing.assert_array_equal(cutoffs, 1.0)
    scores = np.full((2, 180), 1.0)
    scores[1, 99] = np.nextafter(1.0, 2.0)
    np.testing.assert_array_equal(mi02.first_alarms(scores, cutoffs[0]), [np.inf, 100.0])


@pytest.mark.parametrize("offset, binding", [(5.0, "NUISANCE"), (-5.0, "CLEAN"), (0.0, "TIE")])
def test_composite_takes_the_binding_stratum(offset, binding):
    clean = np.arange(39.0)
    cutoffs, _, bounds = mi05.fit(np.stack([clean, clean + offset], axis=1), np.arange(39) % 2)
    assert cutoffs[0] == 37.0 and cutoffs[2] == max(37.0, 37.0 + offset)
    rows = {(row["policy"], row["law"]): row for row in bounds}
    for law in mi05.SCOPES:
        row = rows["MAX_OF_STRATA", law]
        assert row["binding_stratum"] == binding and row["marginal_bound"] == 2 / 40
        assert math.isnan(row["recalibration_beta_low"])
    assert math.isnan(rows["CLEAN_ONLY", "NUISANCE"]["marginal_bound"])
    assert rows["MIXTURE", "MARGINAL"]["marginal_bound"] == 2 / 40
    assert rows["MIXTURE", "CLEAN"]["marginal_bound"] == 4 / 40


def test_too_few_paths_give_infinite_cutoffs():
    cutoffs, components, _ = mi05.fit(np.ones((10, 2)), np.zeros(10, dtype=int))
    assert np.isposinf(cutoffs).all()
    assert {row["status"] for row in components} == {"UNATTAINABLE_NONTRIVIAL_CONTROL"}


def test_first_alarm_partition_is_complete():
    ticks = np.array([80.0, 81.0, 144.0, 145.0, 180.0, np.inf, np.nan])
    alarms = np.broadcast_to(ticks, (3, 2, 1, 7))
    table = mi05.partition_table(alarms, ("UNCHANGED",))
    expected = dict(prealarm=1, useful=2, late=2, miss=1, invalid=1)
    for row in table:
        factor = 2 if row["stratum"] == "MARGINAL" else 1
        assert row["bases"] == 7 and row["paths"] == 7 * factor
        assert {key: row[key] for key in expected} == {key: factor * count for key, count in expected.items()}
    loss = mi02.endpoints(ticks)["L64"]
    np.testing.assert_array_equal(loss, [64.0, 1.0, 64.0, 64.0, 64.0, 64.0, np.nan])


def test_marginal_uses_bases_as_units():
    alarms = np.full((3, 2, 4), np.inf)
    alarms[:, 1, :2] = 100.0
    risks, _, _ = mi05.hold_tables(alarms)
    row = next(row for row in risks if row["stratum"] == "MARGINAL")
    assert row["bases"] == 4 and row["attained_risk"] == 0.25


def test_final_saves_cutoffs_before_hold(tmp_path, monkeypatch):
    monkeypatch.setitem(mi02.TIERS, "TEST", (19, 4, 3))
    original, roles = mi05.cell_alarms, []

    def guarded(role, *arguments):
        assert (tmp_path / "CALIBRATION.csv").exists() and (tmp_path / "POLICY_BOUNDS.csv").exists()
        roles.append(role)
        return original(role, *arguments)

    monkeypatch.setattr(mi05, "cell_alarms", guarded)
    mi05.final(tmp_path, "TEST")
    assert roles == ["HOLD", "ALT"]
    table = pd.read_csv(tmp_path / "ALT_PARTITION.csv")
    assert len(table) == 3 * 3 * 5
    parts = table[["prealarm", "useful", "late", "miss", "invalid"]].sum(axis=1)
    assert (parts == table["paths"]).all()

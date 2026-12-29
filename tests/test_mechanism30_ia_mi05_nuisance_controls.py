"""Focused checks of the MI05 past-only RMS and stratum-oracle controls."""
import hashlib
import json
import math

import numpy as np
import pytest

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi05 as mi05
from experiments import mechanism30_ia_mi05_nuisance_controls as controls


def test_divisors_use_only_the_preceding_raw_rows():
    paths = controls.draw("PILOT", 0, 2)
    divisors, floored = controls.past_divisors(paths)
    assert (divisors[:, 0] == 1.0).all() and not floored.any()
    for tick in (1, 40, 64, 65, 179):
        past = paths[:, max(0, tick - 64):tick]
        np.testing.assert_allclose(divisors[:, tick], np.sqrt((past ** 2).mean(axis=(1, 2))), rtol=1e-13)
    shocked = paths.copy()
    shocked[:, 90] += 50.0
    moved = controls.past_divisors(shocked)[0]
    np.testing.assert_array_equal(moved[:, :91], divisors[:, :91])
    assert (moved[:, 91:155] > divisors[:, 91:155]).all()
    np.testing.assert_array_equal(moved[:, 155:], divisors[:, 155:])


def test_normalized_scores_are_frozen_on_arrival():
    paths = controls.draw("PILOT", 0, 2)[None]
    shocked = paths.copy()
    shocked[:, :, 120:] *= 7.0
    before, after = controls.score_both(paths)[0], controls.score_both(shocked)[0]
    assert before.shape == (2, 1, 2, 180)
    np.testing.assert_allclose(before[..., :120], after[..., :120], rtol=1e-12, atol=1e-10)
    assert np.isneginf(before[..., :64]).all() and np.isfinite(before[..., 64:]).all()


def test_floor_is_applied_and_counted():
    divisors, floored = controls.past_divisors(np.zeros((1, 180, 8)))
    assert divisors[0, 0] == 1.0 and (divisors[0, 1:] == controls.RMS_FLOOR).all()
    assert floored.sum() == 179


def test_cells_reproduce_the_parent_and_move_only_the_stress_span():
    base = controls.draw("PILOT", 0, 3)
    paths = controls.build(base, controls.ALT_CELLS)
    np.testing.assert_array_equal(paths[:8], mi05.changed_paths(base))
    np.testing.assert_array_equal(controls.build(base, controls.CAL_CELLS), mi05.null_paths(base))
    expected = base.copy()
    expected[:, 64:128] *= 1.5
    np.testing.assert_array_equal(paths[10], expected)
    expected[:, 80:144, 0] += 0.5
    np.testing.assert_array_equal(paths[8], expected)


def test_role_streams_are_deterministic_and_separate():
    assert controls.SEED_ROOT not in (mi02.SEED_ROOT, mi05.SEED_ROOT)
    blocks = [controls.draw(role, 0, 1) for role in controls.ROLE_CODES]
    np.testing.assert_array_equal(blocks[0], controls.draw("PILOT", 0, 1))
    assert len({block.tobytes() for block in blocks}) == len(controls.ROLE_CODES)
    assert not np.array_equal(blocks[1], mi05.draw("CAL", 0, 1))


def test_cutoffs_take_the_maximum_and_only_the_oracle_reads_the_stratum():
    ranks = np.arange(1.0, 2049.0)
    maxima = np.array([[ranks, ranks + 100.0], [ranks + 7.0, ranks]])
    cutoffs, components, bounds = controls.fit(maxima)
    np.testing.assert_array_equal(cutoffs, [[2047.0] * 3, [1954.0] * 3, [1947.0, 2047.0, 2047.0]])
    assert {(row["k"], row["rank"]) for row in components} == {(102, 1947)}
    table = {(row["arm"], row["scope"]): row for row in bounds}
    assert table["NO_NORMALIZATION", "CLEAN"]["binding_stratum"] == "NUISANCE"
    assert table["PAST_RMS", "CLEAN"]["binding_stratum"] == "CLEAN"
    assert math.isnan(table["PAST_RMS", "CLEAN"]["recalibration_beta_low"])
    assert table["STRATUM_ORACLE", "CLEAN"]["recalibration_beta_low"] == pytest.approx(0.0408, abs=2e-4)
    assert {row["basis"] for row in bounds if row["scope"] == controls.STRESS} == {"NO_BOUND"}


def test_alarms_are_strict_and_invalid_paths_stay_separate():
    scores = np.full((2, 3, 2, 180), -np.inf)
    scores[..., 64:] = 0.0
    scores[..., 99] = 5.0
    scores[..., 109] = 6.0
    scores[:, 2, 1] = np.nan
    cutoffs = np.array([[5.0] * 3, [6.0] * 3, [4.0, 5.0, 5.0]])
    alarms = controls.arm_alarms(scores, cutoffs, controls.HOLD_CELLS)
    np.testing.assert_array_equal(alarms[:, 0, 0], [110.0, np.inf, 100.0])
    np.testing.assert_array_equal(alarms[:, 1, 0], [110.0, np.inf, 110.0])
    assert np.isnan(alarms[:, 2, 1]).all()
    table = controls.partition_table(alarms, controls.HOLD_PICKS)
    for row in table:
        assert row["paths"] == sum(row[key] for key in ("prealarm", "useful", "late", "miss", "invalid"))
    assert sum(row["invalid"] for row in table) == 3


def test_endpoints_keep_the_delay_and_change_only_the_penalty():
    values = controls.endpoints(np.array([80.0, 81.0, 144.0, 145.0, np.inf, np.nan]))
    np.testing.assert_array_equal(values["L64"], [64.0, 1.0, 64.0, 64.0, 64.0, np.nan])
    np.testing.assert_array_equal(values["L125"], [125.0, 1.0, 64.0, 125.0, 125.0, np.nan])
    np.testing.assert_array_equal(values["USEFUL"], [0.0, 1.0, 1.0, 0.0, 0.0, np.nan])


def test_signs_are_averaged_within_each_base():
    raw = np.arange(3 * 11 * 5, dtype=float).reshape(3, 11, 5) ** 2
    values = controls.family_values(raw)
    oracle = values["NUISANCE", "RAW_SHIFT"]["STRATUM_ORACLE"]
    np.testing.assert_array_equal(oracle, raw[2, 3:5].mean(axis=0))
    np.testing.assert_array_equal(values["MARGINAL", "TWIN"]["PAST_RMS"], (raw[1, 2] + raw[1, 7]) / 2.0)
    np.testing.assert_array_equal(values[controls.STRESS, "RAW_SHIFT"]["PAST_RMS"], raw[1, 8:10].mean(axis=0))


def test_derived_adaptation_lags():
    clean, nuisance, stress = (controls.reference_curve(stratum, 0.0) for stratum in range(3))
    np.testing.assert_allclose(clean, 1.0)
    assert nuisance[80] == 1.0 and nuisance[143] == pytest.approx(math.sqrt(1.0 + 1.25 * 63 / 64))
    delayed = controls.lags(nuisance, controls.SPANS["NUISANCE"])
    assert delayed["rise_lag"] == 29 and math.isnan(delayed["fall_lag"])
    assert controls.lags(stress, controls.SPANS[controls.STRESS])["fall_lag"] == 36


def test_information_is_matched_only_by_the_adjusted_shift():
    table = controls.information_table()
    rows = {(row["stratum"], row["family"], row["ticks"]): row["nominal_information"] for row in table}
    assert rows["CLEAN", "RAW_SHIFT", "81-144"] == 0.125
    assert rows["NUISANCE", "RAW_SHIFT", "81-144"] == pytest.approx(0.125 / 2.25)
    assert rows["NUISANCE", "SCALE_ADJUSTED_SHIFT", "81-144"] == pytest.approx(0.125)
    assert rows[controls.STRESS, "RAW_SHIFT", "129-144"] == 0.125


@pytest.fixture
def saved(monkeypatch):
    """Tables by name, still written by the real FAIR writer."""
    tables, write = {}, mi02.save

    def record(output, name, table):
        tables[name] = table
        write(output, name, table)

    monkeypatch.setattr(mi02, "save", record)
    return tables


def test_final_run_is_complete_and_frozen(tmp_path, monkeypatch, saved):
    monkeypatch.setitem(controls.TIERS, "REDUCED", (40, 16, 4))
    controls.main(["final", "--tier", "REDUCED", "--output", str(tmp_path)])
    design = json.loads((tmp_path / "DESIGN.json").read_text())
    assert design["counts"] == dict(CAL=40, HOLD=16, ALT=4) and design["parent"] == controls.PARENT
    manifest = json.loads((tmp_path / "MANIFEST.json").read_text())["files"]
    assert {"DESIGN.json", *(f"{name}.csv" for name in saved)} <= set(manifest)
    for name, digest in manifest.items():
        assert hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() == digest
    risk = {(row["arm"], row["stratum"]): row["attained_risk"] for row in saved["HOLD_RISK"]}
    for stratum in controls.STRATA:
        assert risk["STRATUM_ORACLE", stratum] >= risk["NO_NORMALIZATION", stratum]
    assert {row["n"] for row in saved["HOLD_CONTRASTS"]} == {16}
    assert {row["bases"] for row in saved["ALT_CONTRASTS"]} == {4}
    assert not any(row["floored_ticks"] for row in saved["FLOOR_COUNTS"])
    with pytest.raises(SystemExit):
        controls.main(["final", "--tier", "REDUCED", "--output", str(tmp_path)])


def test_pilot_draws_only_the_excluded_role(tmp_path, monkeypatch, saved):
    roles, draw = set(), controls.draw

    def record(role, first, stop):
        roles.add(role)
        return draw(role, first, stop)

    monkeypatch.setattr(controls, "draw", record)
    controls.main(["pilot", "--bases", "2", "--output", str(tmp_path)])
    assert roles == {"PILOT"} and set(saved) == {"PILOT_COST", "PILOT_TIERS"}
    tiers = saved["PILOT_TIERS"]
    assert all(list(row) == ["tier", "cal", "hold", "alt", "projected_seconds"] for row in tiers)
    assert {row["tier"]: (row["cal"], row["hold"], row["alt"]) for row in tiers} == controls.TIERS

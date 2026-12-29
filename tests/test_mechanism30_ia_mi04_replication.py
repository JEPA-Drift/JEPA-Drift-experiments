"""MI04-R checks: independent role keys and the signed within-base law interaction first, then the rest."""
import json

import numpy as np
import pytest

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi04 as mi04
from experiments import mechanism30_ia_mi04_replication as rep

LAWS, ARMS = rep.PRIMARY.laws, rep.PRIMARY.arms
FIRST8, SPHERE = LAWS.index("UNIFORM_FIRST8"), LAWS.index("UNIFORM_SPHERE26")
WEIGHTED, ISO = ARMS.index("GMIX26_WEIGHTED"), ARMS.index("GMIX26_ISO")


def interaction_row(alarms, endpoint):
    """CAL_A interaction row of one endpoint from crafted first alarms."""
    shifts = rep.dense_shifts("PILOT", "GEOMETRY", alarms.shape[-1])
    groups = rep.strata(rep.PRIMARY, shifts)
    *_, rows = rep.paired_tables(rep.PRIMARY, alarms, np.zeros(alarms.shape[1:]), shifts, groups)
    return next(row for row in rows if (row["calibration"], row["endpoint"]) == ("CAL_A", endpoint))


def test_role_keys_are_disjoint_and_streams_reproducible():
    keys = {rep.spawn_key(phase, role) for phase in rep.PHASES for role in rep.ROLE_CODES}
    assert len(keys) == len(rep.PHASES) * len(rep.ROLE_CODES)
    assert rep.SEED_ROOT not in (mi02.SEED_ROOT, mi04.SEED_ROOT)
    primary, coordinate = (
        {*block.calibrations, block.hold, block.alt, block.geometry} for block in (rep.PRIMARY, rep.COORDINATE))
    assert len(primary) == 5 and len(coordinate) == 4 and not primary & coordinate
    assert not {rep.SHARE.alt, rep.SHARE.geometry} & (primary | coordinate)
    starts = {tuple(rep.generator("PILOT", role, 0).standard_normal(4)) for role in rep.ROLE_CODES}
    assert len(starts) == len(rep.ROLE_CODES)
    np.testing.assert_array_equal(rep.draw("PILOT", "ALT", 1, 3)[0], rep.draw("PILOT", "ALT", 0, 2)[1])


@pytest.mark.parametrize("endpoint, change", [("L64", 36.0), ("L125", 66.5), ("USEFUL", -0.5)])
def test_interaction_averages_signs_within_base_first(endpoint, change):
    alarms = np.full((2, 2, 2, 2, 2), np.inf)
    alarms[:, FIRST8, WEIGHTED, :, 0] = 81.0
    alarms[:, SPHERE, WEIGHTED, 0, 0] = 90.0
    alarms[:, SPHERE, WEIGHTED, 1, 0] = 80.0
    row = interaction_row(alarms, endpoint)
    assert row["standing"] == ("PRIMARY" if endpoint == "L64" else "SECONDARY")
    assert (row["bases"], row["sum"], row["sum_squares"]) == (2, change, change ** 2)
    assert row["mean_difference"] == pytest.approx(change / 2)
    assert row["standard_error"] == pytest.approx(abs(change) / 2)


def test_interaction_matches_a_direct_loop():
    alarms = np.random.default_rng(0).choice([70.0, 81.0, 100.0, 144.0, 145.0, np.inf], size=(2, 2, 2, 2, 7))
    loss = np.vectorize(lambda tick: tick - 80.0 if 81.0 <= tick <= 144.0 else 64.0)(alarms[0])
    direct = []
    for base in range(7):
        change = [loss[law, WEIGHTED, :, base].mean() - loss[law, ISO, :, base].mean() for law in (SPHERE, FIRST8)]
        direct.append(change[0] - change[1])
    row = interaction_row(alarms, "L64")
    assert row["mean_difference"] == pytest.approx(np.mean(direct))
    assert row["standard_error"] == pytest.approx(np.std(direct, ddof=1) / np.sqrt(7))


def test_shift_families_have_half_norm_and_declared_support():
    dense = rep.dense_shifts("PILOT", "GEOMETRY", 6)
    single = rep.coordinate_shifts("PILOT", "COORD_GEOMETRY", 6)
    curve = rep.share_shifts("PILOT", "SHARE_GEOMETRY", 6)
    for shifts in (dense, single, curve):
        share = (shifts[..., :8] ** 2).sum(axis=-1) / 0.25
        np.testing.assert_allclose(np.linalg.norm(shifts, axis=-1), 0.5)
        np.testing.assert_allclose(rep.expected_gap(shifts), -2.03268435 + 3.71552975 * share, atol=2e-7)
    assert not dense[FIRST8, :, 8:].any() and dense[SPHERE, :, 8:].all()
    assert ((single != 0.0).sum(axis=-1) == 1).all()
    kept = (curve[..., :8] ** 2).sum(axis=-1) / 0.25
    np.testing.assert_allclose(kept, np.repeat([[0.0], [8 / 26], [0.5], [0.8], [1.0]], 6, axis=1), atol=1e-12)
    np.testing.assert_allclose(curve[4, :, :8] * np.sqrt(0.5), curve[2, :, :8])
    assert np.ptp((dense[SPHERE, :, :8] ** 2).sum(axis=-1)) > 0.0


def test_scan_matches_accepted_scores_and_reads_tick_144():
    rows = rep.draw("PILOT", "ALT", 0, 3)
    scores, fixed = rep.scan(rows, rep.COORDINATE.arms)
    accepted = mi04.scan_scores(rows)[[mi04.SCANS.index(arm) for arm in rep.COORDINATE.arms]]
    np.testing.assert_allclose(scores, accepted, rtol=1e-12, atol=1e-12)
    square = rows[:, 80:144].sum(axis=1) ** 2
    direct = mi04.gaussian_log_lr(square, np.array(64), mi04.PRIORS["WEIGHTED"])
    np.testing.assert_allclose(fixed[rep.COORDINATE.arms.index("GMIX26_WEIGHTED")], direct, atol=1e-9)
    assert (fixed <= scores[..., 143]).all()
    rows[0, 100, 0] = np.inf
    scores, fixed = rep.scan(rows, rep.COORDINATE.arms)
    assert np.isnan(scores[:, 0, 64:]).all() and np.isnan(fixed[:, 0]).all()
    assert np.isfinite(scores[:, 1:, 64:]).all()


def test_calibration_is_strict_at_the_declared_rank():
    for n, rank in ((2048, 1947), (8192, 7784), (16384, 15566)):
        assert mi02.strict_cutoff(np.arange(1.0, n + 1.0), 0.05)[0] == rank
    maxima = np.stack([np.arange(19.0), np.ones(19)], axis=1)
    cutoffs, table = rep.calibrate(maxima, ARMS, "CAL_B")
    assert cutoffs.tolist() == [18.0, 1.0] and not (maxima > cutoffs).any()
    assert [(row["arm"], row["calibration"], row["rank"]) for row in table] == [(arm, "CAL_B", 19) for arm in ARMS]


@pytest.fixture
def tables(monkeypatch):
    """Tables captured in write order, with a stub file standing in for each CSV."""
    written = {}

    def record(output, name, table):
        written[name] = table
        (output / f"{name}.csv").write_text(name)

    monkeypatch.setattr(mi02, "save", record)
    return written


def test_pilot_projects_every_tier_and_keeps_no_scores(tables, tmp_path):
    rep.main(["pilot", "--bases", "24", "--output", str(tmp_path)])
    rows, primary = tables["PILOT_TIERS"], tables["PILOT_TIERS_PRIMARY_ONLY"]
    assert list(rows[0]) == ["tier", "cal", "hold", "alt", "projected_seconds"]
    assert {row["tier"]: (row["cal"], row["hold"], row["alt"]) for row in rows} == rep.TIERS
    assert all(0.0 < short["projected_seconds"] < row["projected_seconds"] for short, row in zip(primary, rows))
    names = {"PILOT_COST.csv", "PILOT_TIERS.csv", "PILOT_TIERS_PRIMARY_ONLY.csv"}
    assert {path.name for path in tmp_path.iterdir()} == names


def test_final_finishes_primary_before_the_coordinate_block(tables, monkeypatch, tmp_path):
    monkeypatch.setitem(rep.PHASES, "FINAL", 99)
    monkeypatch.setitem(rep.TIERS, "REDUCED", (24, 24, 6))
    for kind, count in zip(rep.KINDS, (24, 24, 6)):
        monkeypatch.setitem(rep.EXTENSION, kind, count)
    rep.main(["final", "--tier", "REDUCED", "--output", str(tmp_path)])
    primary = json.loads((tmp_path / "MANIFEST_PRIMARY.json").read_text())
    assert {"DESIGN.json", "PRIMARY_HOLD_CONTRASTS.csv", "PRIMARY_ALT_INTERACTION.csv"} <= set(primary)
    assert not any(name.startswith(("COORDINATE", "SHARE")) for name in primary)
    for name in ("PRIMARY", "COORDINATE", "SHARE"):
        for row in tables[f"{name}_ALT_PARTITION"]:
            assert sum(row[key] for key in ("prealarm", "useful", "late", "miss", "invalid")) == row["bases"]
        assert all(row["exceed_with_earlier_alarm"] <= row["exceed"] for row in tables[f"{name}_ALT_FIXED144"])
    sizes = {row["stratum"]: row["bases"] for row in tables["COORDINATE_ALT_PARTITION"]}
    assert sizes["ALL"] == 6 == sizes["J_LE_8"] + sizes["J_GT_8"]


def test_primary_only_route_uses_the_fair_writer(tmp_path):
    counts = dict.fromkeys(rep.KINDS, 24)
    rep.evaluate(tmp_path, "PILOT", counts, counts, primary_only=True)
    assert (tmp_path / "PRIMARY_ALT_INTERACTION.csv").is_file() and (tmp_path / "MANIFEST.json").is_file()
    assert not list(tmp_path.glob("COORDINATE*")) and not list(tmp_path.glob("SHARE*"))

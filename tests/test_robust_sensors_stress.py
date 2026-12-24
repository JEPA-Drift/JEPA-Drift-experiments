"""IA-R2S stress: pure delivery, frozen original-support cutoffs, matched draws and aggregate tables."""
import json

import numpy as np
import pandas as pd
import pytest

from experiments import audit_shape_transport as ia1
from experiments import robust_sensors_run as run
from experiments import robust_sensors_stress as stress

ALL_CASES = (*stress.ORIGINAL, *stress.ADDED)
FROZEN = {(arm, *setting): 1. for arm in run.ACCESS for setting in stress.SETTINGS}


def synthetic_paths():
    latent = np.random.default_rng(5).standard_normal((2, ia1.LENGTH, 2))
    latent.setflags(write=False)
    return ia1.ShapePaths(latent, np.ones(latent.shape), np.zeros(ia1.LENGTH))


def no_hits(target_keys, n):
    """First-hit cells with no alarm for every target, case and arm."""
    return {(target, case, arm): np.full((len(stress.SETTINGS), n), -1)
            for target in target_keys for case in ALL_CASES for arm in run.ACCESS}


def test_added_support_is_the_declared_five_cases():
    assert stress.ADDED == {"SCALE_X1_5_DAY1": ("SCALE", 1.5, 1), "SCALE_X1_5_DAY126": ("SCALE", 1.5, 126),
                            "SCALE_X2_DAY1": ("SCALE", 2., 1), "OFFSET_PLUS_0_12_DAY126": ("OFFSET", .12, 126),
                            "OFFSET_MINUS_0_12_DAY126": ("OFFSET", -.12, 126)}


@pytest.mark.parametrize("case", stress.ADDED)
def test_delivery_start_amplitude_and_immutability(case):
    kind, amplitude, day = stress.ADDED[case]
    latent = synthetic_paths().latent
    before, changed = latent.copy(), np.arange(1, ia1.LENGTH + 1) >= day
    out = stress.deliver(latent, kind, amplitude, day, .7)
    moved = latent[:, changed, 1]
    np.testing.assert_array_equal(out[:, changed, 1], moved * amplitude if kind == "SCALE" else moved + amplitude * .7)
    np.testing.assert_array_equal(out[:, ~changed], latent[:, ~changed])
    np.testing.assert_array_equal(out[..., 0], latent[..., 0])
    np.testing.assert_array_equal(latent, before)
    assert not np.shares_memory(out, latent)


def test_delivery_matches_the_pilot_map_on_original_support():
    paths, reference = synthetic_paths(), ia1.FitReference(np.zeros(2), np.array([.9, .7]), np.ones(2), {})
    assert tuple(stress.ORIGINAL) == run.STRATA
    for case in run.STRATA[1:]:
        np.testing.assert_array_equal(stress.deliver(paths.latent, *stress.ORIGINAL[case], reference.scale[1]),
                                      ia1.deliver(paths, case, reference))


@pytest.mark.parametrize("kind, day", [("SCALE", 0), ("OFFSET", ia1.LENGTH + 1), ("DRIFT", 1)])
def test_delivery_rejects_bad_nuisances(kind, day):
    with pytest.raises(ValueError):
        stress.deliver(synthetic_paths().latent, kind, 2., day, 1.)


def test_signed_draws_are_shared_by_all_cases(monkeypatch):
    key, fitted = stress.world(3)
    original, added, seen = ia1.deliver, stress.deliver, []
    monkeypatch.setattr(ia1, "deliver", lambda p, *rest: seen.append(p.latent.tobytes()) or original(p, *rest))
    monkeypatch.setattr(stress, "deliver", lambda x, *rest: seen.append(x.tobytes()) or added(x, *rest))
    cells = stress.evaluate(key, "ALT", 2, fitted, lambda arm, case, w: w[:, -1], stress.targets())
    assert len(seen) == 2 * len(ALL_CASES) and len(set(seen)) == 2
    assert set(cells) == set(no_hits(ia1.SIDES, 2)) and all(v.shape == (2,) for v in cells.values())


def test_worst_risk_separates_the_supports():
    hold = no_hits((None,), 8)
    hold[None, "CLEAN", "SIGN_FIT"][:, 0] = 100
    hold[None, "SCALE_X2_DAY1", "SIGN_FIT"][:, :3] = 65
    rows, worst = stress.risk_rows(8, FROZEN, hold)
    found = {row["support"]: (row["events"], row["worst_cases"]) for row in worst if row["arm"] == "SIGN_FIT"}
    assert found == {"ORIGINAL": (1, "CLEAN"), "ADDED": (3, "SCALE_X2_DAY1")}
    assert len(rows) == len(FROZEN) * len(ALL_CASES) and len(worst) == 2 * len(FROZEN)


def test_direction_outcomes_and_conditional_delay():
    alt = no_hits(ia1.SIDES, 4)
    alt[1, "CLEAN", "SIGN_FIT"][:] = [130, 126, 300, 100]
    alt[-1, "CLEAN", "SIGN_FIT"][:] = [-1, 250, -1, 100]
    rows = {row["direction"]: row for row in stress.power_rows(4, FROZEN, alt)
            if (row["arm"], row["case"]) == ("SIGN_FIT", "CLEAN")}
    counts = {d: tuple(row[c] for c in ("useful", "pre_onset", "late", "none")) for d, row in rows.items()}
    assert counts == {"BOTH": (3, 2, 1, 2), "PLUS": (2, 1, 1, 0), "MINUS": (1, 1, 0, 2)}
    assert [rows[d]["mean_useful_delay"] for d in ("PLUS", "MINUS")] == [3, 125]
    assert rows["BOTH"]["recall_estimate"] == 3 / 8 and rows["BOTH"]["loss_estimate"] == 94.5


def test_cli_tables_and_calibration_support(tmp_path, monkeypatch):
    fit_cutoffs, added_cohort, log = run.fit_cutoffs, stress.added_cohort, []
    monkeypatch.setattr(run, "fit_cutoffs", lambda maxima: log.append(tuple(maxima)) or fit_cutoffs(maxima))
    monkeypatch.setattr(stress, "added_cohort",
                        lambda key, role, *rest: log.append(role) or added_cohort(key, role, *rest))
    argv = ["--namespace", "3", "--out", str(tmp_path / "r2s"), "--n-cal", "40", "--n-hold", "4", "--n-alt", "3"]
    assert stress.main(argv) == 0
    assert log == [run.STRATA] * len(run.ACCESS) + ["HOLD", "ALT"]
    names = ("CUTOFFS", "RISK", "RISK_WORST", "POWER")
    assert {p.name for p in (tmp_path / "r2s").iterdir()} == {f"{name}.csv" for name in names} | {"DESIGN.json"}
    cutoffs, risk, worst, power = (pd.read_csv(tmp_path / "r2s" / f"{name}.csv", float_precision="round_trip")
                                   for name in names)
    assert set(cutoffs["stratum"]) == set(run.STRATA) and set(cutoffs["alpha"]) == set(stress.ALPHAS)
    composite = risk[risk["profile"] == "COMPOSITE"].groupby(["arm", "alpha"])["threshold"]
    assert (composite.nunique() == 1).all()
    assert (composite.first() == cutoffs.groupby(["arm", "alpha"])["cutoff"].max()).all()
    keys = ["arm", "alpha", "profile", "support"]
    assert (risk.groupby(keys)["risk"].max() == worst.set_index(keys)["risk"].sort_index()).all()
    assert (power[["useful", "pre_onset", "late", "none"]].sum(axis=1) == power["n_paths"]).all()
    assert json.loads((tmp_path / "r2s" / "DESIGN.json").read_text())["namespace"] == 3
    with pytest.raises(SystemExit):
        stress.main(argv)

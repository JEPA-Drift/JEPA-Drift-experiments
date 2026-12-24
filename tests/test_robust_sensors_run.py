"""IA-R1B runner checks: strict cutoffs, pair-end cadence, role keys and the aggregate export."""
import numpy as np
import pandas as pd
import pytest

from experiments import robust_sensors_run as run


def test_strict_cutoffs_and_inactive_days():
    cuts = run.fit_cutoffs({s: np.arange(1., 40.) + i for i, s in enumerate(run.STRATA)})
    assert [cuts[a][0] for a in run.ALPHAS] == [40, 39, 38, 37]
    assert all(np.isinf(v) for v in cuts[.01][1].values())
    per = cuts[.05][1]
    assert [run.threshold(per, p, run.STRATA[1]) for p in run.PROFILES] == [38., 41., 39.]
    w = np.full((1, run.ia1.LENGTH), np.nan)
    w[:, 64::2] = 0.
    w[0, 126] = 38.
    assert run.checked(run.r1.PAIRS, w) is w
    assert [int(run.first_hit(w, t)[0]) for t in (37.5, 38., np.inf)] == [127, -1, -1]
    dense, infinite = w.copy(), w.copy()
    dense[0, 65], infinite[0, 64] = 0., np.inf
    for bad in (dense, infinite, np.full_like(w, np.nan)):
        with pytest.raises(ValueError):
            run.checked(run.r1.PAIRS, bad)


def test_reduced_pilot_exports_aggregates_with_disjoint_role_keys(tmp_path, monkeypatch):
    draws, original = [], run.ia1.innovations

    def recorded(role, replicates, *args, namespace):
        draws.extend((namespace, role, r) for r in replicates)
        return original(role, replicates, *args, namespace=namespace)

    monkeypatch.setattr(run.ia1, "innovations", recorded)
    out = tmp_path / "pilot"
    assert run.main(["--output", str(out), "--namespace", "7", "--rho0", "0.4", "--n-cal", "20", "--n-hold", "4",
                     "--n-alt", "2"]) == 0
    assert len(draws) == len(set(draws)) == 1 + 20 + 4 + 2 and len({key for key, _, _ in draws}) == 1
    cut, risk, power, cost = (pd.read_csv(out / f"{t}.csv", float_precision="round_trip")
                              for t in ("CUTOFFS", "RISK", "POWER", "COST"))
    arms = len(run.ACCESS)
    assert (len(cut), len(risk), len(power), len(cost)) == (arms * 16, arms * 48, arms * 96, 6)
    unattainable = risk[risk["alpha"] == .01]
    assert np.isinf(unattainable["threshold"]).all() and (unattainable["events"] == 0).all()
    assert np.isfinite(risk.loc[risk["alpha"] == .05, "threshold"]).all()
    assert (power[["useful_plus", "useful_minus", "pre_onset", "late", "none"]].sum(axis=1) == 4).all()
    known = risk["profile"] == "NUISANCE_KNOWN"
    assert (risk.loc[known | risk["arm"].isin(run.r1.DIAGNOSTIC_ARMS), "interpretation"] == "DIAGNOSTIC").all()

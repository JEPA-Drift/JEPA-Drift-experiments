"""Targeted checks of the MI01 analytic generator; no data, no Monte Carlo."""
import importlib.util
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.integrate import quad
from scipy.special import beta as beta_fn

PATH = Path(__file__).resolve().parents[1] / "experiments" / "mechanism30_ia_mi01.py"
SPEC = importlib.util.spec_from_file_location("mechanism30_ia_mi01", PATH)
mi01 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mi01)


@pytest.fixture(scope="module")
def power():
    return mi01.power_table()


@pytest.mark.parametrize("d", [1, 4, 8, 20])
@pytest.mark.parametrize("lam", [2.0, 16.0, 1500.0])
def test_beta_mixture_matches_angular_quadrature(d, lam):
    a, b = d / 2, (mi01.D - d) / 2
    val, _ = quad(lambda t: mi01.radial_power(d, lam * math.sin(t) ** 2) * 2 * math.sin(t) ** (2 * a - 1)
                  * math.cos(t) ** (2 * b - 1), 0, math.pi / 2, epsabs=1e-12, limit=400)
    r, w = mi01.retention_rule(d)
    assert w @ r == pytest.approx(d / mi01.D, abs=1e-12)
    assert mi01.mixture_power(d, lam) == pytest.approx(val / beta_fn(a, b), abs=1e-7)


def test_minimum_n_inverts_power(power):
    first = power.drop_duplicates(["arm", "d", "I"]).set_index(["arm", "d", "I"])["n80_min"].to_dict()
    assert [first["signed_oracle", 1, i] for i in mi01.INFOS] == [99, 25]
    assert [first["radial_r1", 1, i] for i in mi01.INFOS] == [126, 32]
    fns = {(arm, d): fn for arm, d, _, fn in mi01.arms()}
    for (arm, d, info), n in first.items():
        assert fns[arm, d](2 * n * info) >= mi01.POWER > fns[arm, d](2 * (n - 1) * info)


def test_crossover_ties_full_radius_and_is_absent_elsewhere(power):
    fixed = power["arm"].isin(["radial_r1", "radial_r_mean"]) & (power["d"] < mi01.D)
    assert power.loc[~fixed, ["r_cross_at_n", "r_cross_at_power80"]].isna().to_numpy().all()
    for row in power[fixed].itertuples():
        lam = 2 * row.n * row.I
        assert 0 < row.r_cross_at_n < 1 and 0 < row.r_cross_at_power80 < 1
        tie = mi01.radial_power(row.d, row.r_cross_at_n * lam)
        assert tie == pytest.approx(mi01.radial_power(mi01.D, lam), abs=1e-9)


def test_beta_mixture_never_beats_full_radius(power):
    cell = power.pivot_table(index=["I", "n"], columns=["arm", "d"], values="power")
    for d in mi01.DIMS[:-1]:
        assert (cell["radial_beta", d] < cell["radial_r1", mi01.D]).all()
    assert np.allclose(cell["radial_beta", mi01.D], cell["radial_r1", mi01.D], rtol=0, atol=1e-12)


def test_envelope_bounds_an_achievable_rule():
    env = mi01.envelope_table()
    signed = env[env["arm"] == "signed_oracle"]
    assert signed["useful_max"].tolist() == pytest.approx([0.4088, 0.6388, 0.8817, 0.9907], abs=1e-4)
    assert signed["useful_max_kl"].tolist()[2:] == [1.0, 1.0]
    assert (env["useful_max"] <= env["useful_max_kl"]).all()
    for row in signed.itertuples():
        m = np.arange(1, row.h + 1)  # one look at episode tick m: T = nu + m - 1 or no alarm, null risk alpha
        useful = mi01.signed_power(2 * m * row.I)
        for c, bound in ((row.h, row.loss_h_min), (row.c, row.loss_c_min)):
            assert (m * useful + c * (1 - useful)).min() > bound


def test_main_writes_round_trip_outputs(tmp_path):
    mi01.main(["--out", str(tmp_path)])
    back = pd.read_csv(tmp_path / "mi01_power.csv", float_precision="round_trip")
    pd.testing.assert_frame_equal(back, mi01.power_table(), check_exact=True)
    for name in ("mi01_envelope.csv", "mi01_power.png", "mi01_power.pdf"):
        assert (tmp_path / name).stat().st_size > 0

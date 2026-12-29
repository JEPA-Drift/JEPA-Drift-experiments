"""MI06: exact moments, reflection ordering with singular covariances, center bias and the held-out probe."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

PATH = Path(__file__).resolve().parents[1] / "experiments" / "mechanism30_ia_mi06.py"
_spec = importlib.util.spec_from_file_location("mechanism30_ia_mi06", PATH)
mi06 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mi06)

NODES, WEIGHTS = np.polynomial.hermite_e.hermegauss(20)
WEIGHTS = WEIGHTS / WEIGHTS.sum()
VIEWS = (None, -1.0, 0.0, 0.1, 0.3)


def mean(values):
    return float(WEIGHTS @ values)


@pytest.mark.parametrize("code", sorted(mi06.CODES))
@pytest.mark.parametrize("score", sorted(mi06.SCORES))
@pytest.mark.parametrize("e", VIEWS)
def test_closed_moments_match_quadrature_of_the_feature(code, score, e):
    f, s = mi06.feature(code, NODES, e), mi06.SCORES[score](NODES)
    m = mean(f)
    assert mi06.moments(code, score, e) == pytest.approx((m, mean((f - m) ** 2), mean((f - m) * s)), abs=1e-9)
    assert mi06.SCORE_INFO[score] == pytest.approx(mean(s * s))


def test_stated_access_values():
    def j(code, score, e=None):
        _, var, cov = mi06.moments(code, score, e)
        return mi06.local_access(cov, var)

    a = mi06.A
    assert j("linear_quadratic", "location") == pytest.approx(1 / (1 + 2 * a**2))
    assert j("linear_quadratic", "location", 0.0) == pytest.approx(1.0)
    assert j("linear_quadratic", "location", -1 / (2 * a)) == 0.0
    assert [j("cubic", "location", e) for e in (0.0, 0.1, 0.3)] == pytest.approx(
        [9 / 15, 9.3636 / 15.5436, 12.5316 / 20.1516])
    assert j("quadratic", "log_scale") == pytest.approx(2.0)
    assert j("quadratic", "log_scale", 0.0) == 0.0
    assert [j("cubic", "log_scale", e) for e in (0.0, 0.1, 0.3)] == pytest.approx([0.0, 0.36 / 15.5436, 3.24 / 20.1516])


def test_center_bias_sign_and_what_an_intercept_leaves():
    h = 1e-4
    assert (mi06.CODES["cubic"](h) - mi06.CODES["cubic"](-h)) / (2 * h) == pytest.approx(0.0, abs=1e-7)
    assert (mean((NODES + h) ** 3) - mean((NODES - h) ** 3)) / (2 * h) == pytest.approx(3.0, abs=1e-6)
    for code, slope in (("cubic", 3.0), ("linear_quadratic", 1.0)):
        for e in (-1e-3, 1e-3):
            assert mean(mi06.feature(code, NODES, e)) / e == pytest.approx(-slope, abs=2e-3)
    e, sigma = 0.3, 1.5
    f = mi06.feature("cubic", NODES, e)
    refit = f - mean(f)
    odd, even = (refit - refit[::-1]) / 2, (refit + refit[::-1]) / 2
    assert odd == pytest.approx(NODES**3 + 6 * e**2 * NODES, abs=1e-9)
    assert even == pytest.approx(-3 * e * (NODES**2 - 1), abs=1e-9)
    shifted = mean(mi06.feature("cubic", sigma * NODES, e)) - mean(f)
    assert shifted == pytest.approx(-3 * e * (sigma**2 - 1))


def test_reflection_ordering_with_singular_covariances():
    rng = np.random.default_rng(np.random.SeedSequence([mi06.ROOT_SEED, 2]))
    for _ in range(50):
        B = rng.standard_normal((5, 4))
        L, M, u = B @ rng.standard_normal((4, 2)), B @ rng.standard_normal((4, 3)), rng.standard_normal(2)
        b, C_odd, C_even = L @ u, L @ L.T, M @ M.T
        j_odd, j_raw = mi06.local_access(b, C_odd), mi06.local_access(b, C_odd + C_even)
        assert j_odd == pytest.approx(u @ u)
        assert j_raw <= j_odd + 1e-9
    d = np.array([1.0, 2.0])
    assert mi06.local_access(d, 1.5 * np.outer(d, d)) == pytest.approx(2 / 3)
    assert mi06.local_access(d, np.outer(d, d)) == pytest.approx(1.0)
    with pytest.raises(ValueError, match="range"):
        mi06.local_access([0.0, 1.0], np.diag([1.0, 0.0]))
    with pytest.raises(ValueError, match="semidefinite"):
        mi06.local_access([1.0, 0.0], np.diag([1.0, -1.0]))


def test_held_out_probe_is_a_reproducible_lower_bound(tmp_path):
    rows = mi06.run(n_fit=4000, n_hold=20000)
    assert len(rows) == 24 and (rows["deff"] == 1.0).all()
    assert (rows["v_probe_exact"] <= rows["j_exact"] + 1e-12).all()
    assert (rows["j_exact"] <= rows["score_info"] + 1e-12).all()
    assert ((rows["v_hold"] - rows["v_probe_exact"]).abs() <= 5 * rows["se_hold"]).all()
    assert not np.isin(mi06.draw(mi06.FIT, 4000), mi06.draw(mi06.HOLD, 20000)).any()
    for name in ("a.csv", "b.csv"):
        mi06.main(["--out", str(tmp_path / name)])
    first = (tmp_path / "a.csv").read_bytes()
    assert first == (tmp_path / "b.csv").read_bytes() and first.count(b"\n") == 25

"""MI06 local access and reflection: exact Gaussian references and a held-out linear probe.

Synthetic only: X = Z ~ N(0, 1), true center c = 0, frozen center c + e. Run from the repository root with
`python -m experiments.mechanism30_ia_mi06 [--out PATH]`. Proofs are in results/mechanism30_ia/mi06/NOTE.md."""
from jepadrift.pipelines import save_fair_csv

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT_SEED = 3006
FIT, HOLD = 0, 1
N_FIT, N_HOLD = 20000, 100000
DEFF = 1.0
Z95 = 1.959963984540054
A = 0.5
CENTER_ERRORS = (0.0, 0.1, 0.3)
OUT = Path(__file__).resolve().parents[1] / "results" / "mechanism30_ia" / "mi06" / "local_access.csv"

CODES = {
    "linear_quadratic": lambda x: x + A * (x * x - 1.0),
    "quadratic": lambda x: x * x - 1.0,
    "cubic": lambda x: x * x * x,
}
SCORES = {"location": lambda x: x, "log_scale": lambda x: x * x - 1.0}
SCORE_INFO = {"location": 1.0, "log_scale": 2.0}


def feature(code, x, e=None):
    """Raw code (e None) or its odd part [phi(x) - phi(2 e - x)] / 2 about the frozen center e (c = 0)."""
    phi = CODES[code]
    return phi(x) if e is None else 0.5 * (phi(x) - phi(2.0 * e - x))


def hermite(code, e=None):
    """Exact coefficients (h0, h1, h2, h3) of feature(code, ., e) on 1, x, x^2 - 1, x^3 - 3 x."""
    if code == "cubic":
        return (0.0, 3.0, 0.0, 1.0) if e is None else (-3.0 * e - 4.0 * e**3, 3.0 + 6.0 * e**2, -3.0 * e, 1.0)
    lin, quad = {"linear_quadratic": (1.0, A), "quadratic": (0.0, 1.0)}[code]
    if e is None:
        return 0.0, lin, quad, 0.0
    gain = lin + 2.0 * quad * e
    return -gain * e, gain, 0.0, 0.0


def moments(code, score, e=None):
    """Exact mean, variance and covariance with the score, by Hermite orthogonality (squared norms 1, 1, 2, 6)."""
    h0, h1, h2, h3 = hermite(code, e)
    cov = h1 if score == "location" else 2.0 * h2
    return h0 + 0.0, h1**2 + 2.0 * h2**2 + 6.0 * h3**2, cov + 0.0


def local_access(b, C, rtol=1e-12):
    """J = b' C^+ b for a positive-semidefinite C; ValueError if C is indefinite or b leaves range(C)."""
    b, C = np.atleast_1d(np.asarray(b, float)), np.atleast_2d(np.asarray(C, float))
    w, U = np.linalg.eigh(C)
    top = max(float(w[-1]), 0.0)
    if w[0] < -1e-10 * top:
        raise ValueError("C must be positive semidefinite")
    keep, p = w > rtol * top, U.T @ b
    if np.any(np.abs(p[~keep]) > 1e-8 * np.linalg.norm(b)):
        raise ValueError("b must lie in range(C), as every covariance with a square-integrable score does")
    return float(np.sum(p[keep] ** 2 / w[keep]))


def draw(role, n):
    """n independent bases of one role."""
    return np.random.default_rng(np.random.SeedSequence([ROOT_SEED, role])).standard_normal(n)


def fit_probe(f, s):
    """Intercept and slope maximizing the FIT mean of 2 g s - g^2 (least squares); slope 0 if f is constant."""
    df = f - f.mean()
    var = float(np.mean(df * df))
    slope = float(np.mean(df * s)) / var if var > 1e-20 else 0.0
    return float(s.mean()) - slope * float(f.mean()), slope


def evaluate(code, score, e, x_fit, x_hold):
    """One row: exact references, the FIT probe, and its HOLD value with a standard error conditional on the probe."""
    mean, var, cov = moments(code, score, e)
    intercept, slope = fit_probe(feature(code, x_fit, e), SCORES[score](x_fit))
    g, s = intercept + slope * feature(code, x_hold, e), SCORES[score](x_hold)
    v = 2.0 * g * s - g * g
    v_hold, se = float(v.mean()), math.sqrt(DEFF * float(v.var(ddof=1)) / len(v))
    v_probe = 2.0 * slope * cov - (intercept + slope * mean) ** 2 - slope**2 * var
    return {"code": code, "view": "raw" if e is None else "odd", "e": math.nan if e is None else e, "score": score,
            "score_info": SCORE_INFO[score], "mean_exact": mean, "var_exact": var, "cov_exact": cov,
            "j_exact": local_access(cov, var), "j_no_intercept_exact": local_access(cov, var + mean**2),
            "intercept": intercept, "slope": slope, "v_probe_exact": v_probe, "v_hold": v_hold, "se_hold": se,
            "lo95": v_hold - Z95 * se, "hi95": v_hold + Z95 * se, "n_fit": len(x_fit), "n_hold": len(x_hold),
            "deff": DEFF, "root_seed": ROOT_SEED}


def run(n_fit=N_FIT, n_hold=N_HOLD):
    """All codes, scores and views on one FIT and one HOLD sample shared by every row."""
    x_fit, x_hold = draw(FIT, n_fit), draw(HOLD, n_hold)
    return pd.DataFrame([evaluate(code, score, e, x_fit, x_hold)
                         for code in CODES for score in SCORES for e in (None, *CENTER_ERRORS)])


def main(argv=None):
    ap = argparse.ArgumentParser(description="MI06 local access: exact references and held-out linear probe.")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    save_fair_csv(run(), args.out)


if __name__ == "__main__":
    main()

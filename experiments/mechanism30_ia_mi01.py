"""MI01 finite-episode Gaussian calculations (docs/sections/mechanism30_ia_theory.md): analytic only, no data input.
`python experiments/mechanism30_ia_mi01.py --out DIR` writes mi01_power.csv, mi01_envelope.csv, mi01_power.{png,pdf}."""
import argparse
import math
import sys
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from jepadrift.pipelines import save_fair_csv

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.special import roots_jacobi, xlogy
from scipy.stats import chi2, ncx2, norm

D, DIMS, INFOS, HORIZONS = 26, (1, 4, 8, 20, 26), (0.03125, 0.125), (32, 64)
ALPHA, POWER, PENALTY, NODES = 0.05, 0.8, 64, 200
LABELS = {"radial_r1": "radial, r = 1", "radial_r_mean": "radial, r = d/D (illustration)",
          "radial_beta": "radial, Beta mixture over r"}


def signed_power(lam):
    """One-sided Neyman-Pearson power for a known shift at total noncentrality lam = 2 n I."""
    return norm.cdf(norm.ppf(ALPHA) + np.sqrt(lam))


def radial_power(d, lam):
    """Power of n ||mean||^2 in d whitened coordinates at retained noncentrality lam = 2 n I_A."""
    return ncx2.sf(chi2.isf(ALPHA, d), d, lam)


@lru_cache(maxsize=None)
def retention_rule(d):
    """Gauss-Jacobi nodes and weights of r ~ Beta(d/2, (D-d)/2); a point mass at one when d = D."""
    if d == D:
        return np.ones(1), np.ones(1)
    x, w = roots_jacobi(NODES, (D - d) / 2 - 1, d / 2 - 1)
    return (1 + x) / 2, w / w.sum()


def mixture_power(d, lam):
    """Radial power averaged over r (not the power at E[r]), at total noncentrality lam."""
    r, w = retention_rule(d)
    return radial_power(d, np.multiply.outer(lam, r)) @ w


def solve_lam(power, target):
    """Real noncentrality at which an increasing power function reaches target in (ALPHA, 1); nothing is rounded."""
    hi = 1.0
    while power(hi) < target:
        hi *= 2
    return brentq(lambda lam: power(lam) - target, 1e-12, hi, xtol=1e-12, rtol=1e-14)


def crossover_r(d, lam):
    """Retention r* at which the d-radius ties the full radius at total noncentrality lam; NaN if there is none."""
    if d == D or lam <= 0:
        return math.nan
    return solve_lam(lambda x: radial_power(d, x), radial_power(D, lam)) / lam


def arms():
    """(name, d, r, power as a function of the total noncentrality 2 n I); r is NaN where it is random."""
    out = [("signed_oracle", 1, 1.0, signed_power)]
    for d in DIMS:
        out += [("radial_r1", d, 1.0, lambda lam, d=d: radial_power(d, lam)),
                ("radial_r_mean", d, d / D, lambda lam, d=d: radial_power(d, lam * d / D)),
                ("radial_beta", d, 1.0 if d == D else math.nan, lambda lam, d=d: mixture_power(d, lam))]
    return out


def power_table():
    """Fixed-sample power at n = h, minimum n at POWER and the crossover retentions against the full radius."""
    lam_full, rows = solve_lam(lambda x: radial_power(D, x), POWER), []
    for arm, d, r, power in arms():
        lam80 = solve_lam(power, POWER)
        fixed = arm in ("radial_r1", "radial_r_mean") and d < D
        cross80 = solve_lam(lambda x: radial_power(d, x), POWER) / lam_full if fixed else math.nan
        for info in INFOS:
            for n in HORIZONS:
                rows.append({"arm": arm, "D": D, "d": d, "r": r, "I": info, "n": n, "alpha": ALPHA,
                             "power": float(power(2 * n * info)), "n80_real": lam80 / (2 * info),
                             "n80_min": math.ceil(lam80 / (2 * info)),
                             "r_cross_at_n": crossover_r(d, 2 * n * info) if fixed else math.nan,
                             "r_cross_at_power80": cross80})
    return pd.DataFrame(rows)


def kl_bound(budget):
    """Largest p >= ALPHA with kl(p || ALPHA) <= budget; one (vacuous) once budget >= log(1 / ALPHA)."""
    if budget >= math.log(1 / ALPHA):
        return 1.0
    return brentq(lambda p: xlogy(p, p / ALPHA) + xlogy(1 - p, (1 - p) / (1 - ALPHA)) - budget, ALPHA, 1.0)


def envelope_table():
    """Upper bounds on P1(A_j) summed into lower bounds on E[L_h] and E[L_c]; the r = d/D illustration is left out."""
    rows = []
    for arm, d, r, power in arms():
        if arm == "radial_r_mean" or (arm == "radial_beta" and d == D):
            continue
        for info in INFOS:
            for h in HORIZONS:
                beta = power(2 * info * np.arange(1, h + 1))
                loss = h - float(beta[:-1].sum())
                rows.append({"arm": arm, "D": D, "d": d, "r": r, "I": info, "h": h, "alpha": ALPHA,
                             "useful_max": float(beta[-1]), "useful_max_kl": kl_bound(h * info),
                             "loss_h_min": loss, "c": PENALTY,
                             "loss_c_min": loss + (PENALTY - h) * (1 - float(beta[-1]))})
    return pd.DataFrame(rows)


def draw(csv_path, out):
    """The labelled power figure, drawn from the reported CSV and nothing else."""
    table = pd.read_csv(csv_path, float_precision="round_trip")
    fig, axes = plt.subplots(2, 2, figsize=(9, 6.5), sharex=True, sharey=True, constrained_layout=True)
    for ax, (info, n) in zip(axes.flat, [(i, n) for i in INFOS for n in HORIZONS]):
        cell = table[(table["I"] == info) & (table["n"] == n)]
        for (arm, label), marker in zip(LABELS.items(), "os^"):
            part = cell[cell["arm"] == arm].sort_values("d")
            ax.plot(part["d"], part["power"], marker=marker, label=label)
        full = cell[(cell["arm"] == "radial_r1") & (cell["d"] == D)]["power"].item()
        ax.axhline(full, color="0.4", ls="--", lw=1, label=f"full radius, D = {D}")
        ax.axhline(cell[cell["arm"] == "signed_oracle"]["power"].item(), color="k", ls=":", label="signed oracle")
        ax.set(title=f"I = {info:g} per tick, n = {n}", ylim=(0, 1.02), xticks=DIMS)
    for ax in axes[1]:
        ax.set_xlabel("retained dimension d")
    for ax in axes[:, 0]:
        ax.set_ylabel(f"fixed-sample power, alpha = {ALPHA:g}")
    axes[0, 0].legend(fontsize=8, loc="upper right")
    fig.savefig(out / "mi01_power.png", dpi=200, metadata={"Software": None})
    fig.savefig(out / "mi01_power.pdf", metadata={"CreationDate": None})
    plt.close(fig)


def main(argv=None):
    ap = argparse.ArgumentParser(description="MI01 finite-episode Gaussian power and loss envelopes (analytic).")
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "results" / "mechanism30_ia")
    out = ap.parse_args(argv).out
    out.mkdir(parents=True, exist_ok=True)
    save_fair_csv(power_table(), out / "mi01_power.csv")
    save_fair_csv(envelope_table(), out / "mi01_envelope.csv")
    draw(out / "mi01_power.csv", out)


if __name__ == "__main__":
    main()

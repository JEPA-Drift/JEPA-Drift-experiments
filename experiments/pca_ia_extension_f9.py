"""F9 L4 tail-correlation transfer: sign, clipped, angular and marginal angular products on one FIT tail pair.

All four arms score a one-dimensional product stream of the FIT tail pair u, the last two FIT-whitened
coordinates, on the same paths. Each stream is standardized on the centred FIT rows alone and scanned from
day BURN + 1. Each arm has one strict composite CAL cutoff over three null strata; cohorts are per source.

Known limitations:
- Risk, recall and capped loss are empirical readings on one cohort per source. No interval, no
  anytime-valid guarantee and no transfer beyond the two public sources is claimed.
- SIGN_PRODUCT is exactly invariant under positive per-axis rescaling of u and ANGULAR_PRODUCT under a
  common positive scale only. ANGULAR_PRODUCT_MARGINAL has no exact scale invariance: the predictable_scale
  anchor u_1 = 1, its EWMA state and its floor are not scale-equivariant. No arm is claimed invariant
  under NUISANCE_VOL_AXIS; its HOLD risk is a reading, not a bound.
- Only the two declared mixing coefficients m on the FIT tail pair from the onset are in the design,
  Y' = sqrt(1-m^2)*Y + m*X on the standardized FIT tail pair. The realized correlation equals m only under
  standardized unit marginal variances and vanishing initial tail correlation; otherwise m is a declared
  mixing coefficient, not an attained correlation. Location offsets, other mixing coefficients, other axes
  and changes before the onset are outside it.
- Each arm is read at its own attained HOLD risk; no arm is selected.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_angular_financial import null_reading, stratified_cutoff
from experiments.pca_ia_financial_risk import SOURCES, portable_draw
from experiments.pca_ia_l4_location_transfer import BURN, COHORTS
from experiments.pca_ia_matched_transfer import (
    ALPHA, LENGTH, ONSET, _checked_adapter, _first, _public_d1_inputs,
)
from experiments.pca_ia_risk_transport import fit_geometry, predictable_scale
from experiments.pca_ia_robust_financial import CAP
from experiments.pca_info_online import masked_scan
from jepadrift.pipelines import save_fair_csv

L4_PIN = "142a92936c1df4deff34928c82aa478c57d91a66"
NAMESPACE, CLIP = 2026122012, 8.
ARMS = ("SIGN_PRODUCT", "CLIPPED_PRODUCT", "ANGULAR_PRODUCT", "ANGULAR_PRODUCT_MARGINAL")
REFERENCE = "ANGULAR_PRODUCT"
CAL_STRATA = ("CLEAN", "NUISANCE_VOL_COMMON", "NUISANCE_VOL_AXIS")
TARGETS = {"CORRELATION_WEAK": .30, "CORRELATION_STRONG": .60}
PRODUCTS = {"SIGN_PRODUCT": "SIGN(U0)*SIGN(U1)", "CLIPPED_PRODUCT": "CLIP8(U0)*CLIP8(U1)",
            "ANGULAR_PRODUCT": "ANGULAR_CROSS_PRODUCT(U)",
            "ANGULAR_PRODUCT_MARGINAL": "ANGULAR_CROSS_PRODUCT(PREDICTABLE_SCALE(U))"}
RHO_CONSTRUCTION = ("V=POST@B_LAST;U0=(POST@B_PENULT)/SQRT(VAR_PENULT)*SQRT(VAR_LAST);"
                    "POST+=(RHO*U0+(SQRT(1-RHO^2)-1)*V)*B_LAST;FROM_ONSET")
MIXING_DEFINITION = "Y' = sqrt(1-m^2)*Y + m*X on the standardized FIT tail pair, from the onset"
MIXING_ASSUMPTIONS = ("standardized unit marginal variances and vanishing initial tail correlation; the realized "
                      "correlation equals m only under these assumptions, otherwise m is a declared mixing "
                      "coefficient, not an attained correlation")


def global_volatility_break(paths):
    """Apply the declared diffuse 1.5-fold variance increase from the first changed day."""
    changed = paths.copy()
    changed[:, ONSET - 1:] *= np.sqrt(1.5)
    return changed


def angular_cross_product(pair):
    """Return the bounded tail product after removing the common two-axis radius."""
    scale = np.abs(pair).max(axis=-1, keepdims=True)
    unit = np.divide(pair, scale, where=scale > 0, out=np.zeros_like(pair, dtype=float))
    denominator = np.square(unit).sum(axis=-1)
    numerator = 2 * unit[..., 0] * unit[..., 1]
    return np.divide(numerator, denominator, where=denominator > 0, out=np.zeros_like(numerator))


def tail_axis_break(paths, axis):
    """Double one FIT tail coordinate from the first changed day."""
    changed = paths.copy()
    post = changed[:, ONSET - 1:]
    post += (post @ axis)[..., None] * axis
    return changed


def correlation_target(base, basis, variance, rho):
    """Variance-preserving invertible change of the FIT tail-pair correlation to rho from the onset."""
    if not abs(rho) < 1:
        raise ValueError("rho must lie strictly inside (-1, 1)")
    changed = base.copy()
    post = changed[:, ONSET - 1:]
    v = post @ basis[:, -1]
    u0 = ((post @ basis[:, -2]) / np.sqrt(variance[-2])) * np.sqrt(variance[-1])
    post += (rho * u0 + (np.sqrt(1 - rho ** 2) - 1) * v)[..., None] * basis[:, -1]
    return changed


def stratum_reading(base, basis, variance, name):
    """Deterministic null or target reading of common base paths, changed from day ONSET."""
    if name == "CLEAN":
        return base
    if name == "NUISANCE_VOL_COMMON":
        return null_reading(base, basis, variance, "NUISANCE_VOL")
    if name == "NUISANCE_VOL_AXIS":
        return tail_axis_break(base, basis[:, -1])
    if name in TARGETS:
        return correlation_target(base, basis, variance, TARGETS[name])
    raise ValueError(f"unknown F9 reading {name!r}")


def tail_pair(paths, basis, variance):
    """FIT tail pair (paths @ basis[:, -2:]) / sqrt(variance[-2:]), shaped (base, time, 2)."""
    return (np.asarray(paths, dtype=float) @ basis[:, -2:]) / np.sqrt(variance[-2:])


def products(pair):
    """Raw product stream per arm from one FIT tail pair."""
    sign, clipped = np.sign(pair), np.clip(pair, -CLIP, CLIP)
    return {"SIGN_PRODUCT": sign[..., 0] * sign[..., 1],
            "CLIPPED_PRODUCT": clipped[..., 0] * clipped[..., 1],
            "ANGULAR_PRODUCT": angular_cross_product(pair),
            "ANGULAR_PRODUCT_MARGINAL": angular_cross_product(predictable_scale(pair)[0])}


def correlation_scorer(centred_fit, basis, variance):
    """Scorer of FIT-standardized product streams scanned from day BURN + 1, earlier days at -inf."""
    fitted = products(tail_pair(np.asarray(centred_fit, dtype=float)[None], basis, variance))
    moments = {}
    for arm in ARMS:
        mean, sd = fitted[arm].mean(), fitted[arm].std()
        if not sd > 0 or not np.isclose(((fitted[arm] - mean) / sd).var(), 1.):
            raise ValueError(f"{arm}: the FIT stream has no unit-variance standardization")
        moments[arm] = mean, sd

    def score(paths):
        streams = products(tail_pair(paths, basis, variance))
        out = {}
        for arm, (mean, sd) in moments.items():
            stream = (streams[arm] - mean) / sd
            full = masked_scan(stream[:, BURN:, None], np.ones_like(stream[:, BURN:, None], dtype=bool),
                               2 * np.log(LENGTH / ALPHA) / LENGTH)[0]
            out[arm] = np.pad(full, ((0, 0), (BURN, 0)), constant_values=-np.inf)
        return out

    return score


def pilot(source, fit, counts=COHORTS, *, namespace=NAMESPACE):
    """Calibrate one strict composite cutoff per arm on CAL_STRATA, then read HOLD strata and ALT targets."""
    center, basis, variance = fit_geometry(fit)
    draw = portable_draw(source, fit - center, basis, variance, namespace=namespace)
    score = correlation_scorer(fit - center, basis, variance)
    n_cal, n_hold, n_alt = counts

    def read(paths, names):
        return {name: score(stratum_reading(paths, basis, variance, name)) for name in names}

    cal = draw("CAL", n_cal)
    _checked_adapter(score, cal[:2])
    by_cal = read(cal, CAL_STRATA)
    cohorts = (("CAL", by_cal), ("HOLD", read(draw("HOLD", n_hold), CAL_STRATA)),
               ("ALT", read(draw("ALT", n_alt), TARGETS)))
    thresholds, cutoffs = [], {}
    for arm in ARMS:
        spec = stratified_cutoff({name: scores[arm].max(axis=1) for name, scores in by_cal.items()},
                                 CAL_STRATA, ALPHA)
        cutoffs[arm] = spec["threshold"]
        thresholds.append(dict(source=source, arm=arm, alpha=ALPHA, n_cal=n_cal, **spec))
    records = []
    for role, by_reading in cohorts:
        for name, scores in by_reading.items():
            days = {arm: _first(scores[arm], cutoffs[arm], strict=True) for arm in ARMS}
            found = {arm: (day >= ONSET) & (day < ONSET + CAP) for arm, day in days.items()}
            losses = {arm: np.where(found[arm], day - ONSET + 1, CAP) for arm, day in days.items()}
            for arm, day in days.items():
                early = (day > 0) & (day < ONSET)
                extra = {}
                if role == "ALT":
                    extra = dict(rho=TARGETS[name], n_found=int(found[arm].sum()), recall=found[arm].mean(),
                                 capped_loss_days=losses[arm].mean(),
                                 loss_diff_vs_angular=(losses[arm] - losses[REFERENCE]).mean(),
                                 recall_diff_vs_angular=(found[arm].astype(float) - found[REFERENCE]).mean())
                records.append(dict(source=source, arm=arm, role=role, reading=name, alpha=ALPHA,
                                    n_base=len(day), n_paths=len(day), n_alarms=int((day > 0).sum()),
                                    alarm_rate=(day > 0).mean(), n_prealarms=int(early.sum()),
                                    prealarm_rate=early.mean(), **extra))
    return pd.DataFrame(records), pd.DataFrame(thresholds)


def contract():
    """Public aggregate F9 contract."""
    n_cal, n_hold, n_alt = COHORTS
    return dict(l4_pin=L4_PIN, namespace=NAMESPACE, arms="+".join(ARMS), reference_arm=REFERENCE,
                products="+".join(f"{arm}={PRODUCTS[arm]}" for arm in ARMS), product_pair="LAST_TWO_FIT_WHITENED",
                product_clip=CLIP, stream_standardization="CENTRED_FIT_MEAN_SD", burn_days=BURN,
                first_scored_day=BURN + 1, length=LENGTH, onset=ONSET, loss_cap_days=CAP, n_cal=n_cal,
                n_hold=n_hold, n_alt=n_alt, alpha=ALPHA, cal_strata="+".join(CAL_STRATA),
                cutoff_rule="STRICT_MAX_OVER_CAL_STRATA", nuisance_vol_common="NUISANCE_VOL_1.5_FOLD_VARIANCE",
                nuisance_vol_axis="TAIL_AXIS_BREAK_LAST_FIT_PC_DOUBLED", targets="+".join(TARGETS),
                mixing_rho_weak=TARGETS["CORRELATION_WEAK"], mixing_rho_strong=TARGETS["CORRELATION_STRONG"],
                mixing_definition=MIXING_DEFINITION, mixing_assumptions=MIXING_ASSUMPTIONS,
                mixing_target_kind="DECLARED_TRANSFORM", rho_construction=RHO_CONSTRUCTION,
                arm_selection="NONE", independence="PER_SOURCE")


def main(argv=None):
    """Write the F9 per-source readings, thresholds and contract."""
    parser = argparse.ArgumentParser(description="F9 L4 tail-correlation transfer of four product arms.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--d1", type=Path, default=Path("data/derived/d1_etf4"))
    args = parser.parse_args(argv)
    _, _, fit = _public_d1_inputs(args.d1)
    args.out.mkdir(parents=True, exist_ok=True)
    for source in SOURCES:
        rows, thresholds = pilot(source, fit)
        save_fair_csv(rows, args.out / f"f9_correlation_{source.lower()}.csv")
        save_fair_csv(thresholds, args.out / f"f9_thresholds_{source.lower()}.csv")
    save_fair_csv(pd.DataFrame([contract()]), args.out / "f9_contract.csv")


if __name__ == "__main__":
    main()

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_angular_financial import null_reading, stratified_cutoff
from experiments.pca_ia_financial_risk import SOURCES, portable_draw
from experiments.pca_ia_l4_signed import epoch_log_wealth, predictable_projections, signed_log_factors
from experiments.pca_ia_l4_student import STUDENT_DELTA, STUDENT_NU, student_shift_log_factors
from experiments.pca_ia_matched_transfer import LENGTH, ONSET, _checked_adapter, _first, _public_d1_inputs, paired_paths, pca_scores
from experiments.pca_ia_risk_transport import HUBER, fit_geometry, predictable_scale
from experiments.pca_ia_robust_financial import ALPHAS, CAP
from jepadrift.pipelines import save_fair_csv

L4_PIN = "4e9d3a4dd3ae475c6f485cf85fb4dba590e9ca4e"
STUDENT_PIN = "cdaa6608fe52f03bcc53f4c59713e81a7341bf12"
NAMESPACE, BURN = 2026122003, 32
STUDENT_NAMESPACE = 2026122005
OFFSET_NAMESPACE, OFFSET_SIZE = 2026122006, .12
COHORTS = (256, 512, 64)
CAL_STRATA = ("CLEAN", "NUISANCE_VOL", "NUISANCE_SHAPE")


def location_scores(paths, basis, variance, *, student_transfer=False):
    """Score common FIT axes after a fixed burn; the scoring clocks start together."""
    paths = np.asarray(paths, dtype=float)
    if paths.ndim != 3 or paths.shape[1] <= BURN or paths.shape[2] != len(variance):
        raise ValueError("location scores need (base, time>burn, FIT channels)")
    z = (paths @ basis) / np.sqrt(variance)
    huber, _ = predictable_scale(z)
    scaled, _ = predictable_projections(z)
    size = z.shape[-1]
    reference = pca_scores(np.clip(huber[:, BURN:], -HUBER, HUBER), np.eye(size), np.ones(size), arms=("FULL",))
    scores = {
        "HUBER_FULL": reference["FULL"],
        "L4_SIGN": epoch_log_wealth(signed_log_factors(z[:, BURN:], stake=.15)),
        "L4_SOFT_ADAPTIVE": epoch_log_wealth(signed_log_factors(scaled[:, BURN:], soft=.15)),
    }
    if student_transfer:
        scores["L4_STUDENT7"] = epoch_log_wealth(student_shift_log_factors(z[:, BURN:]))
    return {arm: np.pad(v, ((0, 0), (BURN, 0)), constant_values=-np.inf) for arm, v in scores.items()}


def pilot(source, fit, n_cal=256, n_hold=512, n_alt=64, *, student_transfer=False, offset_calibration=False):
    """Evaluate the pinned L4 location scores and Huber with empirical CAL thresholds."""
    center, basis, variance = fit_geometry(fit)
    student_transfer = student_transfer or offset_calibration
    namespace = STUDENT_NAMESPACE if student_transfer else NAMESPACE
    tail = np.sqrt(variance[-1]) * basis[:, -1]
    offsets = {}
    if offset_calibration:
        namespace = OFFSET_NAMESPACE
        offsets = {"CENTER_OFFSET_PLUS": OFFSET_SIZE, "CENTER_OFFSET_MINUS": -OFFSET_SIZE}
    draw = portable_draw(source, fit - center, basis, variance, namespace=namespace)

    def score(paths):
        return location_scores(paths, basis, variance, student_transfer=student_transfer)

    def reading(paths, nuisance):
        if nuisance in offsets:
            return paths + offsets[nuisance] * tail
        return null_reading(paths, basis, variance, nuisance)

    cal, hold = draw("CAL", n_cal), draw("HOLD", n_hold)
    _checked_adapter(score, cal[:2])
    cal_scores = {key: score(reading(cal, key)) for key in (*CAL_STRATA, *offsets)}
    hold_scores = {key: score(reading(hold, key)) for key in (*cal_scores, "NUISANCE_CORRELATION")}
    rng = np.random.default_rng(np.random.SeedSequence(namespace, spawn_key=(SOURCES.index(source), 100)))
    if not offset_calibration:
        hold_scores["CENTER_OFFSET"] = score(hold + OFFSET_SIZE * tail)
    hold_scores["MEAN_ZERO_SKEW"] = score(hold + .85 * (rng.exponential(size=hold.shape[:2]) - 1)[..., None] * tail)
    alt = draw("ALT", n_alt)
    alternatives = {}
    settings = {("HEAD", .05), ("TAIL", .05), ("DIFFUSE", .05), ("TAIL", .125)}
    for nuisance in ("CLEAN", "NUISANCE_CORRELATION", *offsets):
        wanted = settings if nuisance == "CLEAN" else {("TAIL", .05)}
        base = reading(alt, nuisance)
        for kind, support, j, signs, paths in paired_paths(base, basis, variance):
            if kind == "MEAN" and (support, j) in wanted:
                flat = score(paths.reshape(-1, LENGTH, fit.shape[1]))
                alternatives[nuisance, support, j] = {arm: v.reshape(len(signs), n_alt, LENGTH) for arm, v in flat.items()}
    records, thresholds = [], []
    composite = ("COMPOSITE_CAL", CAL_STRATA)
    modes = (composite,) if student_transfer else (("CLEAN_CAL", ("CLEAN",)), composite)
    if offset_calibration:
        modes += (("OFFSET_COMPOSITE_CAL", (*CAL_STRATA, *offsets)),)
    alphas = (.05,) if student_transfer else ALPHAS
    for mode, strata in modes:
        for alpha in alphas:
            cuts = {}
            for arm in cal_scores["CLEAN"]:
                maxima = {key: paths[arm].max(axis=1) for key, paths in cal_scores.items()}
                spec = stratified_cutoff(maxima, strata, alpha)
                cuts[arm] = spec["threshold"]
                thresholds.append(dict(source=source, mode=mode, alpha=alpha, arm=arm, n_cal=n_cal, **spec))
            for role, cohorts in (("CAL", cal_scores), ("HOLD", hold_scores)):
                for nuisance, scores in cohorts.items():
                    for arm, values in scores.items():
                        days = _first(values, cuts[arm], strict=True)
                        records.append(dict(source=source, mode=mode, alpha=alpha, arm=arm, role=role,
                                            nuisance=nuisance, n_base=len(days), calibrated=nuisance in strata,
                                            alarm_rate=(days > 0).mean(), prealarm_rate=((days > 0) & (days < ONSET)).mean()))
            for (nuisance, support, j), scores in alternatives.items():
                days = {arm: _first(v, cuts[arm], strict=True) for arm, v in scores.items()}
                found = {arm: (day >= ONSET) & (day < ONSET + CAP) for arm, day in days.items()}
                losses = {arm: np.where(found[arm], day - ONSET + 1, CAP) for arm, day in days.items()}
                for arm, day in days.items():
                    paired = (losses[arm] - losses["HUBER_FULL"]).mean(axis=0)
                    extra = {}
                    if student_transfer:
                        extra["loss_diff_vs_sign"] = (losses[arm] - losses["L4_SIGN"]).mean()
                    records.append(dict(source=source, mode=mode, alpha=alpha, arm=arm, role="ALT", nuisance=nuisance,
                                        support=support, j_proxy=j, n_base=n_alt, n_signs=day.shape[0],
                                        recall=found[arm].mean(), capped_loss_days=losses[arm].mean(),
                                        alarm_rate=(day > 0).mean(), prealarm_rate=((day > 0) & (day < ONSET)).mean(),
                                        loss_diff_vs_huber=paired.mean(), **extra))
    return pd.DataFrame(records), pd.DataFrame(thresholds)


def main():
    parser = argparse.ArgumentParser(description="Transfer fixed L4 signed location scores to public ETF-4 simulations.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--d1", type=Path, default=Path("data/derived/d1_etf4"))
    variants = parser.add_mutually_exclusive_group()
    variants.add_argument("--student-transfer", action="store_true")
    variants.add_argument("--offset-calibration", action="store_true")
    args = parser.parse_args()
    _, _, fit = _public_d1_inputs(args.d1)
    args.out.mkdir(parents=True, exist_ok=True)
    prefix = "f4_student" if args.student_transfer else "f2"
    if args.offset_calibration:
        prefix = "f5_offset"
    for source in SOURCES:
        rows, thresholds = pilot(source, fit, *COHORTS, student_transfer=args.student_transfer,
                                 offset_calibration=args.offset_calibration)
        save_fair_csv(rows, args.out / f"{prefix}_location_{source.lower()}.csv")
        save_fair_csv(thresholds, args.out / f"{prefix}_thresholds_{source.lower()}.csv")
    contract = dict(l4_pin=L4_PIN, namespace=NAMESPACE, burn_days=BURN, length=LENGTH,
                    onset=ONSET, loss_cap_days=CAP, n_cal=COHORTS[0], n_hold=COHORTS[1], n_alt=COHORTS[2])
    if args.student_transfer or args.offset_calibration:
        contract.update(student_pin=STUDENT_PIN, namespace=STUDENT_NAMESPACE,
                        student_nu=STUDENT_NU, student_delta=STUDENT_DELTA)
    if args.offset_calibration:
        contract.update(namespace=OFFSET_NAMESPACE, center_offset_size=OFFSET_SIZE, center_offset_axis="LAST_FIT_PC")
    save_fair_csv(pd.DataFrame([contract]), args.out / f"{prefix}_contract.csv")


if __name__ == "__main__":
    main()

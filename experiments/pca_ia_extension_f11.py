"""F11b classical two-window and two-segment contrasts against a permanent FIT centre offset on one day-65 clock.

MOSUM_16 and MOSUM_32 compare the means of two adjacent windows of length L of the FIT-standardized coordinates
on every FIT axis, scaled by sqrt(L / 2). CUSUM_SPLIT scans every admissible split 32 <= k <= t - 16 of days
1..t, scaled by sqrt(k (t - k) / t), with prefix sums built once per batch of paths. A constant offset present
from day 1 cancels exactly in both. The new arms share one coordinate set and one aggregation, the maximum over
all FIT axes of the absolute standardized contrast, followed by a running maximum from day 65. There is no clip,
no robust extension and no predictable-scale normalization. HUBER_FIXED is the F5 score reused read-only as the
control, set to -inf before day 65, so that every arm shares the first scored day and one strict composite CAL
cutoff per arm.

Known limitations:
- Contrasts are descriptive: no ARL and no anytime-valid or fixed-level guarantee. Eichinger and Kirch 2018
  (doi:10.3150/16-BEJ887) and Goesmann, Kley and Dette 2021 (doi:10.1111/jtsa.12555) are inspiration only; their
  guarantees do not transfer to GARCH-t or stationary-bootstrap paths, overlapping windows, FIT-only
  standardization or a running maximum over axes.
- Days 1..64 are initialization history for the control's scale state and the contrasts; they are never scored.
- A level change enters a MOSUM window contrast for 2L - 1 days only; the running maximum keeps its peak.
- SLOW_DRIFT is a target-like alternative, not a null; its pre-onset alarms are alarm cost, never false positives.
- OFFSET_CHANGE_MIDCOURSE moves a constant offset at the onset and is read as target-like.
- Each source has one cohort, no pooling and no intervals. A low recall is a result; nothing is tuned to raise it.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from experiments.pca_ia_angular_financial import null_reading, stratified_cutoff
from experiments.pca_ia_financial_risk import SOURCES, portable_draw
from experiments.pca_ia_l4_location_transfer import L4_PIN, OFFSET_SIZE, location_scores
from experiments.pca_ia_matched_transfer import (
    ALPHA, LENGTH, ONSET, _checked_adapter, _first, _public_d1_inputs, paired_paths,
)
from experiments.pca_ia_risk_transport import fit_geometry
from experiments.pca_ia_robust_financial import CAP
from jepadrift.pipelines import save_fair_csv

L4_PORT_PIN, L4_PORT = "142a9293", "tail_axis_break"
NAMESPACE, COHORTS = 2026122015, (256, 512, 96)
INIT_DAYS = 64
FIRST_SCORED = INIT_DAYS + 1
WINDOWS = (16, 32)
MOSUMS = tuple(f"MOSUM_{m}" for m in WINDOWS)
SPLIT = "CUSUM_SPLIT"
SPLIT_HEAD, SPLIT_TAIL = 32, 16
SPLIT_BATCH = 8
CONTRASTS = (*MOSUMS, SPLIT)
REFERENCES = ("HUBER_FIXED",)
ARMS = (*CONTRASTS, *REFERENCES)
FAMILY = {**dict.fromkeys(CONTRASTS, "CONTRAST"), **dict.fromkeys(REFERENCES, "CONTROL")}
COORDINATES = "FIT_STANDARDIZED_ALL_AXES"
AGGREGATION = "MAX_OVER_AXES_OF_ABS_STANDARDIZED_CONTRAST"
OFFSETS = {"CENTER_OFFSET_PLUS": OFFSET_SIZE, "CENTER_OFFSET_MINUS": -OFFSET_SIZE}
STRATA = ("CLEAN", *OFFSETS, "NUISANCE_VOL_COMMON", "NUISANCE_VOL_AXIS")
ALT_SUPPORT, DRIFT_SUPPORT = "TAIL", "LAST_FIT_PC"
LOCATIONS = {.05: "LOCATION_J005", .125: "LOCATION_J125"}
TARGETS = {**dict.fromkeys(LOCATIONS.values(), "TARGET"), "SLOW_DRIFT": "TARGET_LIKE",
           "OFFSET_CHANGE_MIDCOURSE": "TARGET_LIKE_UNIDENTIFIED"}


def tail_axis_break(paths, axis):
    """Double one FIT tail coordinate from the first changed day."""
    changed = paths.copy()
    post = changed[:, ONSET - 1:]
    post += (post @ axis)[..., None] * axis
    return changed


def window_contrast(z, m):
    """Unclipped D_t = mean(z, days t-m+1..t) - mean(z, days t-2m+1..t-m) per axis; zero before day 2m."""
    z = np.asarray(z, dtype=float)
    if z.ndim != 3 or m < 1 or 2 * m > z.shape[1]:
        raise ValueError("a window contrast needs (base, time >= 2m, axes) and m >= 1")
    means = np.lib.stride_tricks.sliding_window_view(z, m, axis=1).mean(axis=-1)
    contrast = np.zeros_like(z)
    contrast[:, 2 * m - 1:] = means[:, m:] - means[:, :-m]
    return contrast


def whitened(paths, basis, variance):
    """z = (paths @ basis) / sqrt(variance) on every FIT axis, FIT-standardized as in ``location_scores``."""
    paths = np.asarray(paths, dtype=float)
    if paths.ndim != 3 or paths.shape[1] <= INIT_DAYS or paths.shape[2] != len(variance):
        raise ValueError("contrast scores need (base, time > initialization days, FIT channels)")
    return (paths @ basis) / np.sqrt(variance)


def mosum_statistic(z, m):
    """sqrt(m / 2) |D_t| per axis with D_t the unclipped window contrast; zero before day 2m."""
    return np.sqrt(m / 2) * np.abs(window_contrast(z, m))


def admissible_splits(length):
    """Mask over days t = 1..length (rows) and splits k = 0..length (columns): True iff 32 <= k <= t - 16."""
    days, splits = np.arange(1, length + 1)[:, None], np.arange(length + 1)[None, :]
    return (splits >= SPLIT_HEAD) & (splits <= days - SPLIT_TAIL)


def split_statistic(z, batch=SPLIT_BATCH):
    """Max over admissible k and axes of sqrt(k (t - k) / t) |mean(z_1..k) - mean(z_k+1..t)|, -inf before day 65.

    Prefix sums are built once per batch of paths; days and splits are vectorized and paths are never looped.
    """
    z = np.asarray(z, dtype=float)
    if z.ndim != 3 or z.shape[1] <= INIT_DAYS or batch < 1:
        raise ValueError("a split scan needs (base, time > initialization days, axes) and batch >= 1")
    n, length, _ = z.shape
    last = length - SPLIT_TAIL
    days = np.arange(FIRST_SCORED, length + 1, dtype=float)[:, None]
    splits = np.arange(SPLIT_HEAD, last + 1, dtype=float)[None, :]
    allowed = admissible_splits(length)[FIRST_SCORED - 1:, SPLIT_HEAD:last + 1]
    rest = np.where(allowed, days - splits, 1.)
    weight = np.where(allowed, np.sqrt(splits * rest / days), 0.)[..., None]
    head, tail, blocked = 1. / splits[..., None], 1. / rest[..., None], ~allowed[..., None]
    stat = np.full((n, length), -np.inf)
    for lo in range(0, n, batch):
        prefix = np.cumsum(z[lo:lo + batch], axis=1)
        left, total = prefix[:, None, SPLIT_HEAD - 1:last], prefix[:, FIRST_SCORED - 1:, None]
        values = total - left
        values *= tail
        np.subtract(left * head, values, out=values)
        np.abs(values, out=values)
        values *= weight
        np.copyto(values, -np.inf, where=blocked)
        stat[lo:lo + batch, FIRST_SCORED - 1:] = values.max(axis=(2, 3))
    return stat


def split_temporary_mib(length=LENGTH, axes=4, batch=SPLIT_BATCH):
    """MiB of the one (batch, scored days, splits, axes) float64 temporary that ``split_statistic`` holds."""
    return batch * (length - INIT_DAYS) * (length - SPLIT_TAIL - SPLIT_HEAD + 1) * axes * 8 / 2 ** 20


def whitened_scores(z, windows=WINDOWS):
    """Running maximum from day 65 of the maximum over axes of every unclipped classical contrast."""
    z = np.asarray(z, dtype=float)
    if z.ndim != 3 or z.shape[1] <= INIT_DAYS:
        raise ValueError("contrast scores need (base, time > initialization days, axes)")
    if not windows or any(m < 1 or 2 * m > FIRST_SCORED for m in windows):
        raise ValueError(f"windows need 1 <= m and 2m <= {FIRST_SCORED}")
    levels = {f"MOSUM_{m}": mosum_statistic(z, m).max(axis=-1) for m in windows}
    for level in levels.values():
        level[:, :INIT_DAYS] = -np.inf
    levels[SPLIT] = split_statistic(z)
    return {arm: np.maximum.accumulate(level, axis=1) for arm, level in levels.items()}


def contrast_scores(paths, basis, variance, windows=WINDOWS):
    """MOSUM and CUSUM_SPLIT scores of the FIT-standardized coordinates on every FIT axis."""
    return whitened_scores(whitened(paths, basis, variance), windows)


def reference_scores(paths, basis, variance):
    """F5 FIXED Huber control, reused read-only and -inf on the initialization days 1..64."""
    fixed = location_scores(paths, basis, variance, student_transfer=True)["HUBER_FULL"]
    return {"HUBER_FIXED": np.where(np.arange(np.shape(paths)[1]) < INIT_DAYS, -np.inf, fixed)}


def f11_scores(paths, basis, variance):
    """Every F11b arm on the same input paths and the same day clock."""
    return contrast_scores(paths, basis, variance) | reference_scores(paths, basis, variance)


def stratum_reading(base, basis, variance, stratum):
    """Deterministic CAL or HOLD reading of common base paths for one declared stratum."""
    if stratum == "CLEAN":
        return base
    if stratum in OFFSETS:
        return base + OFFSETS[stratum] * np.sqrt(variance[-1]) * basis[:, -1]
    if stratum == "NUISANCE_VOL_COMMON":
        return null_reading(base, basis, variance, "NUISANCE_VOL")
    if stratum == "NUISANCE_VOL_AXIS":
        return tail_axis_break(base, basis[:, -1])
    raise ValueError(f"unknown F11 stratum {stratum!r}")


def target_paths(base, basis, variance):
    """Yield (target, support, J proxy, signed flat paths) for location shifts, slow drift and offset change."""
    for kind, support, j, _, pair in paired_paths(base, basis, variance):
        if (kind, support) == ("MEAN", ALT_SUPPORT) and j in LOCATIONS:
            yield LOCATIONS[j], support, j, pair.reshape(-1, *base.shape[1:])
    tail = OFFSET_SIZE * np.sqrt(variance[-1]) * basis[:, -1]
    days = np.arange(base.shape[1])[:, None]
    shifts = {"SLOW_DRIFT": np.minimum(days, ONSET - 1) / (ONSET - 1) * tail,
              "OFFSET_CHANGE_MIDCOURSE": np.where(days < ONSET - 1, 1., -1.) * tail}
    for name, shift in shifts.items():
        yield name, DRIFT_SUPPORT, np.nan, np.concatenate((base + shift, base - shift))


def pilot(source, fit, counts=COHORTS, *, namespace=NAMESPACE):
    """Calibrate every arm on the five CAL strata, then read HOLD strata and ALT targets on separate draws."""
    center, basis, variance = fit_geometry(fit)
    draw = portable_draw(source, fit - center, basis, variance, namespace=namespace)
    n_cal, n_hold, n_alt = counts

    def score(paths):
        return f11_scores(paths, basis, variance)

    cal, hold = draw("CAL", n_cal), draw("HOLD", n_hold)
    _checked_adapter(score, cal[:2])
    by_cal = {stratum: score(stratum_reading(cal, basis, variance, stratum)) for stratum in STRATA}
    by_hold = {stratum: score(stratum_reading(hold, basis, variance, stratum)) for stratum in STRATA}
    by_alt, labels = {}, {}
    for target, support, j, paths in target_paths(draw("ALT", n_alt), basis, variance):
        by_alt[target], labels[target] = score(paths), dict(alt_support=support, j_proxy=j)
    specs, thresholds = {}, []
    for arm in ARMS:
        maxima = {stratum: scores[arm].max(axis=1) for stratum, scores in by_cal.items()}
        specs[arm] = stratified_cutoff(maxima, STRATA, ALPHA)
        thresholds.append(dict(source=source, arm=arm, family=FAMILY[arm], alpha=ALPHA, n_cal=n_cal,
                               **specs[arm]))
    records = []
    for role, cohorts in (("CAL", by_cal), ("HOLD", by_hold), ("ALT", by_alt)):
        for reading, scores in cohorts.items():
            for arm in ARMS:
                cut = specs[arm]["threshold"]
                day = _first(scores[arm], cut, strict=True)
                early = (day > 0) & (day < ONSET)
                row = dict(source=source, arm=arm, family=FAMILY[arm], role=role, reading=reading, alpha=ALPHA,
                           threshold=cut, binding_stratum=specs[arm]["binding_stratum"], n_paths=len(day),
                           n_alarms=int((day > 0).sum()), alarm_rate=(day > 0).mean(),
                           n_prealarms=int(early.sum()), prealarm_rate=early.mean())
                if role == "ALT":
                    found = (day >= ONSET) & (day < ONSET + CAP)
                    loss = np.where(found, day - ONSET + 1, CAP)
                    row.update(target_class=TARGETS[reading], **labels[reading], n_base=n_alt,
                               n_signs=len(day) // n_alt, n_found=int(found.sum()), recall=found.mean(),
                               capped_loss_days=loss.mean())
                else:
                    row.update(n_base=len(day), attained_risk=(day > 0).mean())
                records.append(row)
    return pd.DataFrame(records), pd.DataFrame(thresholds)


def contract():
    """Public aggregate F11b contract: clock, cohorts, arms, split rule, batch, strata, targets and independence."""
    n_cal, n_hold, n_alt = COHORTS
    return dict(l4_pin=L4_PIN, l4_port_pin=L4_PORT_PIN, l4_port=L4_PORT, namespace=NAMESPACE,
                initialization_days=f"1..{INIT_DAYS}", first_scored_day=FIRST_SCORED, length=LENGTH, onset=ONSET,
                loss_cap_days=CAP, n_cal=n_cal, n_hold=n_hold, n_alt=n_alt, alpha=ALPHA, arms="+".join(ARMS),
                contrast_arms="+".join(CONTRASTS), control_arm="+".join(REFERENCES),
                coordinates=COORDINATES, aggregation=AGGREGATION, contrast_clip="NONE", contrast_normalization="NONE",
                windows="+".join(map(str, WINDOWS)), mosum_factor="SQRT_L_OVER_2",
                split_rule=f"{SPLIT_HEAD}<=k<=t-{SPLIT_TAIL}", split_first_day=SPLIT_HEAD + SPLIT_TAIL,
                split_factor="SQRT_K_TIMES_T_MINUS_K_OVER_T", split_batch=SPLIT_BATCH,
                split_temporary_mib_4_axes=round(split_temporary_mib(), 1), cal_strata="+".join(STRATA),
                calibration="STRICT_COMPOSITE_CAL_MAX", cutoff_reset="NONE", alt_targets="+".join(TARGETS),
                j_proxies="+".join(map(str, LOCATIONS)), alt_support=ALT_SUPPORT, center_offset_size=OFFSET_SIZE,
                center_offset_axis=DRIFT_SUPPORT, midcourse_change_day=ONSET,
                reference_mask="NEG_INF_BEFORE_FIRST_SCORED_DAY", guarantee="NONE_DESCRIPTIVE",
                arm_selection="NONE", independence="PER_SOURCE")


def main(argv=None):
    """Write per-source F11b contrast and threshold tables and the shared contract."""
    parser = argparse.ArgumentParser(description="F11b classical two-window contrasts on the shared day-65 clock.")
    parser.add_argument("out", type=Path)
    parser.add_argument("--d1", type=Path, default=Path("data/derived/d1_etf4"))
    args = parser.parse_args(argv)
    _, _, fit = _public_d1_inputs(args.d1)
    args.out.mkdir(parents=True, exist_ok=True)
    for source in SOURCES:
        rows, thresholds = pilot(source, fit)
        save_fair_csv(rows, args.out / f"f11b_contrast_{source.lower()}.csv")
        save_fair_csv(thresholds, args.out / f"f11b_thresholds_{source.lower()}.csv")
    save_fair_csv(pd.DataFrame([contract()]), args.out / "f11b_contract.csv")


if __name__ == "__main__":
    main()

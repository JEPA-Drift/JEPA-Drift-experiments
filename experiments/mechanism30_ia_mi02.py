"""MI02 reference contrast: unchanged LR-JS scores on nested widths 20 and 8 of fresh standard normal paths."""
import argparse
import hashlib
import json
import math
import time
from fractions import Fraction
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import beta, t as student

from experiments.pca_info_online import cp_bounds, tango_interval
from jepadrift.monitors import bridge_scores as kernel
from jepadrift.pipelines import save_fair_csv

SEED_ROOT, WORLD, DRAW = 202612293002, 0, 0
ROLE_CODES = dict(PILOT=1, CAL=2, HOLD=3, ALT=4)
DIMENSION, HORIZON, BATCH = 26, 180, 64
ONSET, DURATION, SHIFT = 81, 64, 0.5
CHANGED = slice(ONSET - 1, ONSET - 1 + DURATION)
SIGNS = (1.0, -1.0)
LOSS_CAP = float(DURATION)
ARMS = dict(PCA8=8, PCA20=20, AXIS1=1)
NAMES = tuple(ARMS)
CONTRASTS = (("PCA20", "PCA8"), ("PCA8", "AXIS1"), ("PCA20", "AXIS1"))
ALPHAS, PRIMARY_ALPHA = (0.025, 0.05, 0.10), 0.05
MARGIN, SPARSE, DEFF = 0.01, 10, 1.0
TIERS = dict(
    PREFERRED=(16384, 16384, 1024), SECOND=(8192, 8192, 512), THIRD=(2048, 4096, 256),
    DESCRIPTIVE_PILOT=(512, 1024, 128))
READINGS = ("gain", "zero_gain", "capped", "cosine", "projection", "projection_square", "off_axis_norm", "capital")
NOTES = dict(
    law="Synthetic law modeled on I05: independent N(0, I_26) ticks, known centre 0 and scale 1, no native fit",
    reference_axis="AXIS1 is told the shifted axis and has no James-Stein shrinkage: not a pure angle cost",
    conditioning="HOLD and ALT results are conditional on one CAL draw; the Beta range describes redrawing CAL",
    risk_interval="Asymptotic Tango score intervals, pointwise; no joint or finite-sample claim",
    loss="L64 is T-80 for a useful alarm and 64 otherwise; it is not a conditional delay or a run length",
    readings="Dependent changed ticks of every valid ALT path regardless of alarms; descriptive, no standard error",
    deferred="Metric and shrinkage ablations, radial benchmark and estimated covariance: UNMEASURED")


def generator(role, base):
    """Isolated PCG64 stream of one base in one role, shared by every arm."""
    key = WORLD, ROLE_CODES[role], DRAW, base
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(SEED_ROOT, spawn_key=key)))


def draw(role, first, stop):
    """(bases, 180, 26) standard normal ticks."""
    return np.stack([generator(role, base).standard_normal((HORIZON, DIMENSION)) for base in range(first, stop)])


def batches(first, stop):
    """Half-open base ranges of at most BATCH bases."""
    return [(low, min(low + BATCH, stop)) for low in range(first, stop, BATCH)]


def signed_copies(rows):
    """(2, bases, 180, 26) copies shifted by plus and minus one half on the first axis at ticks 81 to 144."""
    copies = np.repeat(rows[None], len(SIGNS), axis=0)
    for copy, sign in zip(copies, SIGNS):
        copy[:, CHANGED, 0] += sign * SHIFT
    return copies


def score_paths(rows):
    """(paths, ticks) reference scores: minus infinity before tick 65, a NaN row for an invalid path."""
    width = rows.shape[2]
    try:
        scores, valid = kernel.lr_js_scores(rows, centre=np.zeros(width), scale=np.ones(width), metric="diagonal")
    except ValueError:
        if len(rows) == 1:
            return np.full(rows.shape[:2], np.nan)
        return np.concatenate([score_paths(row[None]) for row in rows])
    return np.where(valid, scores, -np.inf)


def null_maxima(role, first, stop):
    """(bases, arms) whole-path maxima over eligible ticks and windows, NaN for an invalid path."""
    parts = []
    for low, high in batches(first, stop):
        rows = draw(role, low, high)
        parts.append(np.stack([score_paths(rows[..., :width]).max(axis=1) for width in ARMS.values()], axis=1))
    return np.concatenate(parts)


def strict_cutoff(maxima, alpha):
    """(cutoff, k) with k = floor(alpha (n + 1)) and ascending rank n + 1 - k; plus infinity when k is zero."""
    if np.isnan(maxima).any():
        raise RuntimeError("CAL_INVALID_PATHS")
    k = math.floor(Fraction(str(alpha)) * (len(maxima) + 1))
    return (float(np.sort(maxima)[len(maxima) - k]) if k else math.inf), k


def calibrate(maxima):
    """((alphas, arms) cutoffs, table) from one CAL scoring reused at every alpha."""
    cutoffs, table, n = np.empty((len(ALPHAS), len(ARMS))), [], len(maxima)
    for row, alpha in enumerate(ALPHAS):
        for column, (name, width) in enumerate(ARMS.items()):
            cutoff, k = strict_cutoff(maxima[:, column], alpha)
            cutoffs[row, column] = cutoff
            low, high = beta.ppf((0.025, 0.975), k, n + 1 - k) if k else (math.nan, math.nan)
            table.append(dict(
                arm=name, width=width, alpha=alpha, n_cal=n, k=k, rank=n + 1 - k, cutoff=cutoff,
                status="ATTAINABLE" if k else "UNATTAINABLE_NONTRIVIAL_CONTROL", marginal_bound=k / (n + 1),
                recalibration_beta_low=low, recalibration_beta_high=high))
    return cutoffs, table


def risk_contrast(one, two):
    """Paired null-risk difference of two arms from their alarm indicators, NaN marking an invalid path."""
    valid = ~(np.isnan(one) | np.isnan(two))
    first, second = one[valid] > 0.0, two[valid] > 0.0
    n, b, c = int(valid.sum()), int((first & ~second).sum()), int((~first & second).sum())
    both, invalid = int((first & second).sum()), len(valid) - n
    row = dict(
        n=n, invalid=invalid, both=both, a_only=b, b_only=c, neither=n - both - b - c,
        p_a=float(first.mean()), p_b=float(second.mean()), difference=(b - c) / n)
    limits = (math.nan,) * 4
    if not invalid:
        try:
            limits = (*tango_interval(b, c, n, 0.05), *tango_interval(b, c, n, 0.025))
        except (ArithmeticError, ValueError):
            pass
    low90, high90, low95, high95 = limits
    if math.isnan(low90):
        reading = "UNAVAILABLE_EQUIVALENCE_UNESTABLISHED"
    elif -MARGIN < low90 and high90 < MARGIN:
        reading = "EQUIVALENT_WITHIN_MARGIN"
    else:
        reading = "MISMATCH" if low90 > MARGIN or high90 < -MARGIN else "EQUIVALENCE_UNESTABLISHED"
    return dict(
        row, low90=low90, high90=high90, low95=low95, high95=high95, reading=reading,
        discordance="NONE" if b + c == 0 else "SPARSE" if b + c < SPARSE else "OK")


def hold_tables(maxima, cutoffs):
    """(attained risk per arm, paired risk contrasts) at every frozen cutoff."""
    risks, contrasts = [], []
    for alpha, row in zip(ALPHAS, cutoffs):
        alarmed = np.where(np.isnan(maxima), np.nan, maxima > row)
        for name, column in zip(NAMES, alarmed.T):
            valid = column[~np.isnan(column)]
            count, n = int(valid.sum()), len(valid)
            low, high = cp_bounds(count, n, 0.025)
            risks.append(dict(
                arm=name, alpha=alpha, n=n, invalid=len(column) - n, alarmed=count, attained_risk=count / n,
                fixed_cutoff_low95=low, fixed_cutoff_high95=high))
        for one, two in CONTRASTS:
            pair = alarmed[:, NAMES.index(one)], alarmed[:, NAMES.index(two)]
            contrasts.append(dict(arm_a=one, arm_b=two, alpha=alpha, **risk_contrast(*pair)))
    return risks, contrasts


def first_alarms(scores, cutoff):
    """One-based first tick strictly above the cutoff, infinity for none and NaN for an invalid path."""
    crossed = scores > cutoff
    ticks = np.where(crossed.any(axis=1), crossed.argmax(axis=1) + 1.0, np.inf)
    return np.where(np.isnan(scores).any(axis=1), np.nan, ticks)


def partition(alarms):
    """Complete partition of first alarms as boolean masks."""
    return dict(
        prealarm=alarms < ONSET, useful=(alarms >= ONSET) & (alarms < ONSET + DURATION),
        late=(alarms >= ONSET + DURATION) & (alarms <= HORIZON), miss=np.isposinf(alarms), invalid=np.isnan(alarms))


def endpoints(alarms):
    """L64 losses and useful indicators, NaN for an invalid path."""
    masks = partition(alarms)
    loss = np.where(masks["useful"], alarms - ONSET + 1.0, LOSS_CAP)
    values = dict(L64=loss, USEFUL=masks["useful"])
    return {name: np.where(masks["invalid"], np.nan, value) for name, value in values.items()}


def paired_mean(change):
    """Mean, standard error and pointwise 95% t interval with one sign-averaged value per independent base."""
    n, mean = len(change), float(np.mean(change))
    error = math.sqrt(DEFF * float(np.var(change, ddof=1)) / n)
    half = float(student.ppf(0.975, n - 1)) * error
    status = "INVALID_PATHS_PRESENT" if math.isnan(mean) else "OK" if error > 0.0 else "ZERO_VARIANCE"
    return dict(
        bases=n, deff=DEFF, mean_difference=mean, standard_error=error, low95=mean - half, high95=mean + half,
        status=status)


def alternative_tables(alarms):
    """(partition per sign, paired contrasts) of (alphas, arms, signs, bases) first alarms."""
    outcomes, contrasts = [], []
    for alpha, block in zip(ALPHAS, alarms):
        values = endpoints(block)
        for column, name in enumerate(NAMES):
            for side, sign in enumerate(SIGNS):
                counts = {key: int(mask.sum()) for key, mask in partition(block[column, side]).items()}
                means = {f"mean_{key}": float(value[column, side].mean()) for key, value in values.items()}
                outcomes.append(dict(arm=name, alpha=alpha, sign=sign, bases=block.shape[-1], **counts, **means))
        for one, two in CONTRASTS:
            for endpoint, value in values.items():
                change = (value[NAMES.index(one)] - value[NAMES.index(two)]).mean(axis=0)
                contrasts.append(dict(arm_a=one, arm_b=two, alpha=alpha, endpoint=endpoint, **paired_mean(change)))
    return outcomes, contrasts


def window_readings(rows, signs):
    """(readings, paths, 64, windows) replay of the reference bank on changed ticks, oriented by the true sign."""
    windows, excess = np.array(kernel.WINDOWS), rows.shape[2] - 2.0
    capital = np.zeros((len(rows), len(windows)))
    readings = np.zeros((len(READINGS), len(rows), DURATION, len(windows)))
    for tick in range(kernel.SCORE_START - 1, CHANGED.stop):
        means = np.stack([rows[:, max(0, tick - window):tick].mean(axis=1) for window in windows], axis=1)
        tilt = kernel._tilt(means, rows[:, tick - kernel.MEMORY:tick], "diagonal")
        counts = np.minimum(tick, windows)
        capital = np.maximum(0.0, capital + kernel._increments(rows[:, tick], means, tilt, counts[:, None]))
        if tick < CHANGED.start:
            continue
        power, length = np.sum(means * tilt, axis=-1), np.linalg.norm(tilt, axis=-1)
        gain = 1.0 - excess / np.maximum(counts * power, excess) if excess > 0.0 else np.ones_like(power)
        cosine = np.divide(signs[:, None] * tilt[..., 0], length, out=np.zeros_like(length), where=length > 0.0)
        projection = signs[:, None] * means[..., 0]
        readings[:, :, tick - CHANGED.start] = (
            gain, gain == 0.0, gain * np.sqrt(power) > kernel.CAP, cosine, projection, projection ** 2,
            np.linalg.norm(means[..., 1:], axis=-1), capital)
    return readings


def reading_totals(readings):
    """(selections, 1 + readings, windows) counts and sums over all windows and over selected positive gains."""
    capital = readings[READINGS.index("capital")]
    chosen = np.arange(capital.shape[-1]) == capital.argmax(axis=-1)[..., None]
    chosen &= (capital > 0.0) & (readings[READINGS.index("gain")] > 0.0)
    masks = np.ones_like(chosen), chosen
    return np.stack([np.concatenate([mask[None], readings * mask]).sum(axis=(1, 2)) for mask in masks])


def reading_table(totals, cutoffs):
    """Mean readings by arm, selection and window with the mean capital margin to each arm's cutoff."""
    table = []
    for name, cutoff, total in zip(NAMES, cutoffs, totals):
        for selection, block in zip(("ALL_WINDOWS", "SELECTED_POSITIVE_GAIN"), total):
            for window, (count, *sums) in zip(kernel.WINDOWS, block.T):
                means = {key: value / count if count else math.nan for key, value in zip(READINGS, sums)}
                square = means.pop("projection_square")
                table.append(dict(
                    arm=name, window=window, selection=selection, path_ticks=int(count), **means,
                    projection_sd=math.sqrt(max(square - means["projection"] ** 2, 0.0)),
                    margin_to_cutoff=means["capital"] - cutoff))
    return table


def alternative(role, first, stop, cutoffs):
    """((alphas, arms, signs, bases) first alarms, reading totals) of the sign-paired changed paths."""
    alarms = np.empty((len(ALPHAS), len(ARMS), len(SIGNS), stop - first))
    totals = np.zeros((len(ARMS), 2, 1 + len(READINGS), len(kernel.WINDOWS)))
    for low, high in batches(first, stop):
        rows = signed_copies(draw(role, low, high)).reshape(-1, HORIZON, DIMENSION)
        signs = np.repeat(SIGNS, high - low)
        for column, width in enumerate(ARMS.values()):
            scores = score_paths(rows[..., :width])
            for row, cutoff in enumerate(cutoffs[:, column]):
                ticks = first_alarms(scores, cutoff).reshape(len(SIGNS), -1)
                alarms[row, column, :, low - first:high - first] = ticks
            valid = ~np.isnan(scores).any(axis=1)
            totals[column] += reading_totals(window_readings(rows[valid, :, :width], signs[valid]))
    return alarms, totals


def save(output, name, table):
    """Write one aggregate table with the FAIR CSV writer."""
    save_fair_csv(pd.DataFrame(table), output / f"{name}.csv")


def write_design(output, counts):
    """Freeze counts, seeds, clock, endpoints and code digests before the first final draw."""
    tier = next((name for name, sizes in TIERS.items() if sizes == tuple(counts.values())), "UNLISTED")
    sources = dict(adapter=__file__, kernel=kernel.__file__)
    record = dict(
        schema="MI02_REFERENCE_V1", counts=counts, tier=tier, batch=BATCH, arms=ARMS, contrasts=CONTRASTS, notes=NOTES,
        seeds=dict(
            generator="PCG64", root=SEED_ROOT, spawn_key="(world, role code, calibration draw, base)", world=WORLD,
            calibration_draw=DRAW, role_codes=ROLE_CODES, bases="0 to count-1 in every final role",
            training_draw="NONE", initialization="NONE"),
        clock=dict(first_score=kernel.SCORE_START, horizon=HORIZON, onset=ONSET, duration=DURATION, shift=SHIFT),
        score=dict(metric="diagonal", windows=kernel.WINDOWS, memory=kernel.MEMORY, cap=kernel.CAP),
        primary=dict(alpha=PRIMARY_ALPHA, contrast=CONTRASTS[0], endpoint="L64"), alphas=ALPHAS,
        equivalence=dict(margin=MARGIN, interval=0.90, sparse_below=SPARSE), deff=DEFF,
        alternative_interval="Pointwise 95% paired t interval on sign-averaged bases", numpy=np.__version__,
        sha256={name: hashlib.sha256(Path(path).read_bytes()).hexdigest() for name, path in sources.items()})
    with open(output / "DESIGN.json", "x") as stream:
        json.dump(record, stream, indent=2, sort_keys=True, allow_nan=False)


def final(output, cal, hold, alt):
    """Freeze the design, calibrate once, then score HOLD and ALT at the saved cutoffs."""
    write_design(output, dict(CAL=cal, HOLD=hold, ALT=alt))
    clock = [time.perf_counter()]
    cutoffs, table = calibrate(null_maxima("CAL", 0, cal))
    save(output, "CALIBRATION", table)
    clock.append(time.perf_counter())
    risks, contrasts = hold_tables(null_maxima("HOLD", 0, hold), cutoffs)
    save(output, "HOLD_RISK", risks)
    save(output, "HOLD_CONTRASTS", contrasts)
    clock.append(time.perf_counter())
    alarms, totals = alternative("ALT", 0, alt, cutoffs)
    outcomes, contrasts = alternative_tables(alarms)
    save(output, "ALT_PARTITION", outcomes)
    save(output, "ALT_CONTRASTS", contrasts)
    save(output, "ALT_READINGS", reading_table(totals, cutoffs[ALPHAS.index(PRIMARY_ALPHA)]))
    clock.append(time.perf_counter())
    stages = zip(("CAL", "HOLD", "ALT"), (cal, hold, alt), np.diff(clock))
    save(output, "STAGE_COST", [dict(role=role, bases=count, seconds=seconds) for role, count, seconds in stages])


def pilot(output, bases):
    """Time the exact implementation on the excluded PILOT role; every score is discarded unread."""
    begun = time.perf_counter()
    null_maxima("PILOT", 0, bases)
    middle = time.perf_counter()
    alternative("PILOT", bases, 2 * bases, np.zeros((len(ALPHAS), len(ARMS))))
    null, changed = (middle - begun) / bases, (time.perf_counter() - middle) / bases
    save(output, "PILOT_COST", [
        dict(stage="NULL_BASE", bases=bases, seconds_per_base=null),
        dict(stage="ALT_BASE_BOTH_SIGNS_WITH_READINGS", bases=bases, seconds_per_base=changed)])
    save(output, "PILOT_TIERS", [
        dict(tier=tier, cal=cal, hold=hold, alt=alt, projected_seconds=(cal + hold) * null + alt * changed)
        for tier, (cal, hold, alt) in TIERS.items()])


def main(argv=None):
    """Command-line entry point with a timing-only pilot and a final run of explicit counts."""
    parser = argparse.ArgumentParser(description="MI02 synthetic LR-JS contrast of nested widths 20 and 8.")
    modes = parser.add_subparsers(dest="mode", required=True)
    timing = modes.add_parser("pilot", help="time a small nonfinal chunk on its own role")
    timing.add_argument("--bases", type=int, default=BATCH, help="null bases and changed bases to time")
    scored = modes.add_parser("final", help="calibrate and score the final roles once")
    for name in ("cal", "hold", "alt"):
        scored.add_argument(f"--{name}", type=int, required=True, help=f"independent {name.upper()} bases")
    for entry in (timing, scored):
        entry.add_argument("--output", type=Path, required=True, help="new or empty output directory")
    options = vars(parser.parse_args(argv))
    mode, output = options.pop("mode"), options.pop("output")
    if min(options.values()) < 2:
        parser.error("every count must be at least 2")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error("--output must be a new or empty directory")
    (pilot if mode == "pilot" else final)(output, **options)


if __name__ == "__main__":
    main()

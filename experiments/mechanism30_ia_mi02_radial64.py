"""MI02 extension: sequential 64-row radial control against diagonal LR-JS at nested widths 20 and 8."""
import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy.stats import beta

from experiments import mechanism30_ia_mi02 as reference
from experiments import pca_info_online as intervals
from jepadrift.monitors import bridge_scores as kernel

PARENT = "c8ba9c8040a5a57c86821f0fd08dce64d6f87989"
SEED_ROOT, WORLD, DRAW = 202612293064, 1, 0
ROLE_CODES = dict(PILOT=11, CAL=12, HOLD=13, ALT=14)
RADIAL_WINDOW = 64
ARMS = dict(JS8=("JS", 8), JS20=("JS", 20), RADIAL8=("RADIAL", 8), RADIAL20=("RADIAL", 20))
NAMES = tuple(ARMS)
PAIRS = dict(
    RADIAL20_MINUS_RADIAL8=("RADIAL20", "RADIAL8"), JS20_MINUS_JS8=("JS20", "JS8"),
    RADIAL8_MINUS_JS8=("RADIAL8", "JS8"), RADIAL20_MINUS_JS20=("RADIAL20", "JS20"))
INTERACTION = ("RADIAL20_MINUS_RADIAL8", "JS20_MINUS_JS8")
LEVELS = dict(minus_two=-2, minus_one=-1, zero=0, plus_one=1, plus_two=2)
MISS_LOSS = 125.0
TIERS = dict(PREFERRED=(16384, 16384, 1024), INTERMEDIATE=(8192, 8192, 512), REDUCED=(2048, 4096, 256))
NOTES = dict(
    law="Synthetic law modeled on I05: independent N(0, I_26) ticks, known centre 0 and scale 1, no native fit",
    radial="Q_t is the squared norm of the inclusive 64-row sum over 64: one fixed window, no Page recursion",
    estimator="LR-JS means and metric use strictly past rows; the arms differ in more than one component",
    conditioning="HOLD and ALT intervals are conditional on one CAL draw; the Beta range describes redrawing CAL",
    risk="Pointwise asymptotic Tango intervals; the interaction has a paired t interval and no equivalence test",
    loss="Nonuseful first alarms and misses cost 64 (L64) or 125 (L125); neither is a conditional delay",
    excluded="PILOT bases time the code only; no I05 or earlier MI02 seed is used",
    unmeasured="Known-time chi-square power, multi-window radial scores, metric and shrinkage ablations")


def generator(role, base):
    """Isolated PCG64 stream of one base in one role, shared by every arm."""
    key = WORLD, ROLE_CODES[role], DRAW, base
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(SEED_ROOT, spawn_key=key)))


def draw(role, first, stop):
    """(bases, 180, 26) standard normal ticks."""
    shape = reference.HORIZON, reference.DIMENSION
    return np.stack([generator(role, base).standard_normal(shape) for base in range(first, stop)])


def radial_scores(rows):
    """(paths, ticks) Q_t over rows t-63 to t: minus infinity before tick 65, a NaN row for an invalid path."""
    first = kernel.SCORE_START - RADIAL_WINDOW
    scores = np.full(rows.shape[:2], -np.inf)
    with np.errstate(over="ignore", invalid="ignore"):
        totals = sliding_window_view(rows[:, first:], RADIAL_WINDOW, axis=1).sum(axis=-1)
        scores[:, kernel.SCORE_START - 1:] = np.sum(totals ** 2, axis=-1) / RADIAL_WINDOW
    finite = np.isfinite(rows).all(axis=(1, 2)) & np.isfinite(scores[:, kernel.SCORE_START - 1:]).all(axis=1)
    scores[~finite] = np.nan
    return scores


SCORERS = dict(JS=reference.score_paths, RADIAL=radial_scores)


def score_arms(rows):
    """(arms, paths, ticks) scores of every arm on its nested leading coordinates of common paths."""
    return np.stack([SCORERS[family](rows[..., :width]) for family, width in ARMS.values()])


def null_maxima(role, first, stop):
    """(bases, arms) whole-path maxima over eligible ticks and windows, NaN for an invalid path."""
    spans = reference.batches(first, stop)
    return np.concatenate([score_arms(draw(role, low, high)).max(axis=2).T for low, high in spans])


def alternative(role, first, stop, cutoffs):
    """(alphas, arms, signs, bases) first alarms of the sign-paired changed paths."""
    signs = len(reference.SIGNS)
    alarms = np.empty((len(cutoffs), len(ARMS), signs, stop - first))
    for low, high in reference.batches(first, stop):
        rows = reference.signed_copies(draw(role, low, high))
        for column, scores in enumerate(score_arms(rows.reshape(-1, *rows.shape[2:]))):
            for row, cutoff in enumerate(cutoffs[:, column]):
                ticks = reference.first_alarms(scores, cutoff).reshape(signs, -1)
                alarms[row, column, :, low - first:high - first] = ticks
    return alarms


def calibrate(maxima):
    """((alphas, arms) cutoffs, table) from one CAL scoring reused at every alpha."""
    cutoffs, table, n = np.empty((len(reference.ALPHAS), len(ARMS))), [], len(maxima)
    for row, alpha in enumerate(reference.ALPHAS):
        for column, (name, (family, width)) in enumerate(ARMS.items()):
            cutoff, k = reference.strict_cutoff(maxima[:, column], alpha)
            cutoffs[row, column] = cutoff
            low, high = beta.ppf((0.025, 0.975), k, n + 1 - k) if k else (math.nan, math.nan)
            table.append(dict(
                arm=name, family=family, width=width, alpha=alpha, n_cal=n, k=k, rank=n + 1 - k, cutoff=cutoff,
                status="ATTAINABLE" if k else "UNATTAINABLE_NONTRIVIAL_CONTROL", marginal_bound=k / (n + 1),
                recalibration_beta_low=low, recalibration_beta_high=high))
    return cutoffs, table


def paired_changes(values):
    """Paired differences along the leading arm axis, with the radial minus JS interaction of width 20 minus 8."""
    changes = {name: values[NAMES.index(one)] - values[NAMES.index(two)] for name, (one, two) in PAIRS.items()}
    return dict(changes, INTERACTION=changes[INTERACTION[0]] - changes[INTERACTION[1]])


def hold_tables(maxima, cutoffs):
    """(risk per arm, paired risk contrasts, paired risk interaction) at every frozen cutoff."""
    risks, contrasts, interactions = [], [], []
    for alpha, row in zip(reference.ALPHAS, cutoffs):
        alarmed = np.where(np.isnan(maxima), np.nan, maxima > row).T
        for name, column in zip(NAMES, alarmed):
            valid = column[~np.isnan(column)]
            count, n = int(valid.sum()), len(valid)
            low, high = intervals.cp_bounds(count, n, 0.025)
            risks.append(dict(
                arm=name, alpha=alpha, n=n, invalid=len(column) - n, alarmed=count, attained_risk=count / n,
                fixed_cutoff_low95=low, fixed_cutoff_high95=high))
        for name, (one, two) in PAIRS.items():
            pair = alarmed[NAMES.index(one)], alarmed[NAMES.index(two)]
            contrasts.append(dict(contrast=name, arm_a=one, arm_b=two, alpha=alpha, **reference.risk_contrast(*pair)))
        change = paired_changes(alarmed)["INTERACTION"]
        counts = {f"count_{label}": int((change == value).sum()) for label, value in LEVELS.items()}
        interactions.append(dict(
            contrast="INTERACTION", alpha=alpha, invalid=int(np.isnan(change).sum()), **counts,
            **reference.paired_mean(change)))
    return risks, contrasts, interactions


def endpoints(alarms):
    """L64 and L125 losses and useful indicators, NaN for an invalid path."""
    values = reference.endpoints(alarms)
    return dict(values, L125=np.where(values["USEFUL"] == 0.0, MISS_LOSS, values["L64"]))


def alternative_tables(alarms):
    """(partition per arm and sign, paired contrasts) of (alphas, arms, signs, bases) first alarms."""
    outcomes, contrasts = [], []
    for alpha, block in zip(reference.ALPHAS, alarms):
        values, masks = endpoints(block), reference.partition(block)
        for column, name in enumerate(NAMES):
            for side, sign in enumerate(reference.SIGNS):
                counts = {key: int(mask[column, side].sum()) for key, mask in masks.items()}
                means = {f"mean_{key}": float(value[column, side].mean()) for key, value in values.items()}
                outcomes.append(dict(arm=name, alpha=alpha, sign=sign, bases=block.shape[-1], **counts, **means))
        for endpoint, value in values.items():
            for name, change in paired_changes(value).items():
                row = reference.paired_mean(change.mean(axis=0))
                contrasts.append(dict(contrast=name, alpha=alpha, endpoint=endpoint, **row))
    return outcomes, contrasts


def digest(path):
    """SHA256 of one file."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(output, name, record):
    """Write one new JSON record, refusing to replace an existing one."""
    with open(output / f"{name}.json", "x") as stream:
        json.dump(record, stream, indent=2, sort_keys=True, allow_nan=False)


def write_design(output, tier, counts):
    """Freeze tier, counts, seeds, clock, endpoints and code digests before the first draw."""
    modules = dict(reference=reference, kernel=kernel, intervals=intervals)
    sources = dict({name: module.__file__ for name, module in modules.items()}, adapter=__file__)
    write_json(output, "DESIGN", dict(
        schema="MI02_RADIAL64_V1", parent=PARENT, tier=tier, counts=counts, strata=1, native_fits=0,
        batch=reference.BATCH, arms=ARMS, pairs=PAIRS, interaction=INTERACTION, notes=NOTES,
        seeds=dict(
            generator="PCG64", root=SEED_ROOT, spawn_key="(world, role code, calibration draw, base)", world=WORLD,
            calibration_draw=DRAW, role_codes=ROLE_CODES, bases="0 to count-1 in every final role"),
        clock=dict(
            first_score=kernel.SCORE_START, horizon=reference.HORIZON, onset=reference.ONSET,
            duration=reference.DURATION, shift=reference.SHIFT, signs=reference.SIGNS, restart="NONE"),
        js=dict(metric="diagonal", windows=kernel.WINDOWS, memory=kernel.MEMORY, cap=kernel.CAP),
        radial=dict(window=RADIAL_WINDOW, includes_current_row=True),
        primary=dict(alpha=reference.PRIMARY_ALPHA, contrasts=(INTERACTION[0], "INTERACTION"), endpoint="L64"),
        secondary_endpoints=("L125", "USEFUL"), miss_losses=dict(L64=reference.LOSS_CAP, L125=MISS_LOSS),
        alphas=reference.ALPHAS, cutoff="strict >, ascending rank n+1-floor(alpha(n+1)), infinity when k=0",
        equivalence=dict(margin=reference.MARGIN, interval=0.90, sparse_below=reference.SPARSE),
        alternative_interval="Pointwise 95% paired t interval on sign-averaged bases", deff=reference.DEFF,
        numpy=np.__version__, sha256={name: digest(path) for name, path in sources.items()}))


def write_manifest(output):
    """Digest every file of a completed run; its absence marks an incomplete run."""
    write_json(output, "MANIFEST", {path.name: digest(path) for path in sorted(output.iterdir()) if path.is_file()})


def final(output, tier):
    """Freeze the design, calibrate once, then score HOLD and ALT at the saved cutoffs."""
    cal, hold, alt = TIERS[tier]
    write_design(output, tier, dict(CAL=cal, HOLD=hold, ALT=alt))
    clock = [time.perf_counter()]
    cutoffs, table = calibrate(null_maxima("CAL", 0, cal))
    reference.save(output, "CALIBRATION", table)
    clock.append(time.perf_counter())
    tables = hold_tables(null_maxima("HOLD", 0, hold), cutoffs)
    for name, table in zip(("HOLD_RISK", "HOLD_CONTRASTS", "HOLD_INTERACTION"), tables):
        reference.save(output, name, table)
    clock.append(time.perf_counter())
    tables = alternative_tables(alternative("ALT", 0, alt, cutoffs))
    for name, table in zip(("ALT_PARTITION", "ALT_CONTRASTS"), tables):
        reference.save(output, name, table)
    clock.append(time.perf_counter())
    stages = zip(("CAL", "HOLD", "ALT"), (cal, hold, alt), np.diff(clock))
    reference.save(output, "STAGE_COST", [dict(role=role, bases=n, seconds=cost) for role, n, cost in stages])
    write_manifest(output)


def pilot(output, bases):
    """Time the exact implementation on the excluded PILOT role; every score is discarded unread."""
    write_design(output, "PILOT", dict(PILOT_NULL=bases, PILOT_ALT=bases))
    begun = time.perf_counter()
    null_maxima("PILOT", 0, bases)
    middle = time.perf_counter()
    alternative("PILOT", bases, 2 * bases, np.zeros((len(reference.ALPHAS), len(ARMS))))
    null, changed = (middle - begun) / bases, (time.perf_counter() - middle) / bases
    reference.save(output, "PILOT_COST", [
        dict(stage="NULL_BASE", bases=bases, seconds_per_base=null),
        dict(stage="ALT_BASE_BOTH_SIGNS", bases=bases, seconds_per_base=changed)])
    reference.save(output, "PILOT_TIERS", [
        dict(tier=tier, cal=cal, hold=hold, alt=alt, projected_seconds=(cal + hold) * null + alt * changed)
        for tier, (cal, hold, alt) in TIERS.items()])
    write_manifest(output)


def main(argv=None):
    """Command-line entry point with a timing-only pilot and a final run of one frozen tier."""
    parser = argparse.ArgumentParser(description="MI02 sequential 64-row radial control against diagonal LR-JS.")
    modes = parser.add_subparsers(dest="mode", required=True)
    timing = modes.add_parser("pilot", help="time a small nonfinal chunk on its own role")
    timing.add_argument("--bases", type=int, required=True, help="null bases and changed bases to time")
    scored = modes.add_parser("final", help="calibrate and score exactly one frozen tier")
    scored.add_argument("--tier", choices=tuple(TIERS), required=True, help="count tier chosen from pilot cost")
    for entry in (timing, scored):
        entry.add_argument("--output", type=Path, required=True, help="new or empty output directory")
    options = parser.parse_args(argv)
    if options.mode == "pilot" and options.bases < 1:
        parser.error("--bases must be at least 1")
    options.output.mkdir(parents=True, exist_ok=True)
    if any(options.output.iterdir()):
        parser.error("--output must be a new or empty directory")
    if options.mode == "pilot":
        pilot(options.output, options.bases)
    else:
        final(options.output, options.tier)


if __name__ == "__main__":
    main()

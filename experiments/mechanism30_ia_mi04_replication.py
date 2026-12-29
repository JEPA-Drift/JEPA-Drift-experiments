"""MI04-R: fresh within-base law interaction of two prior allocations, then separate sparse extensions."""
import argparse
import hashlib
import itertools
import json
import math
import tempfile
import time
from pathlib import Path
from typing import Callable, NamedTuple

import numpy as np

from experiments import mechanism30_ia_mi02 as mi02
from experiments import mechanism30_ia_mi04 as mi04
from experiments import pca_info_online
from jepadrift.monitors import bridge_scores as kernel

PARENT = "1bbadcd4b846a8fb0be4ec076fbfec29085046b9"
SEED_ROOT, WORLD = 202612293104, 0
PHASES = dict(PILOT=1, FINAL=2)
ROLE_CODES = dict(
    CAL_A=1, CAL_B=2, HOLD=3, ALT=4, GEOMETRY=5, COORD_CAL=11, COORD_HOLD=12, COORD_ALT=13, COORD_GEOMETRY=14,
    SHARE_ALT=21, SHARE_GEOMETRY=22)
DIMENSION, SUBSPACE, HORIZON = mi04.DIMENSION, mi04.SUBSPACE, mi04.HORIZON
READ_TICK, LONG_CAP = mi02.ONSET + mi02.DURATION - 1, 125.0
KINDS = ("CAL", "HOLD", "ALT")
TIERS = dict(PREFERRED=(16384, 16384, 1024), INTERMEDIATE=(8192, 8192, 512), REDUCED=(2048, 4096, 256))
EXTENSION = dict(zip(KINDS, TIERS["REDUCED"]))
SHARES = {
    "FIXED_SHARE_0": 0.0, "FIXED_SHARE_8_OF_26": SUBSPACE / DIMENSION, "FIXED_SHARE_0.5": 0.5,
    "FIXED_SHARE_0.8": 0.8, "FIXED_SHARE_1": 1.0}
MIXTURES = mi04.CONTRASTS["PRIOR_ALLOCATION"]
STATISTICS = dict(
    GMIX26_WEIGHTED=lambda square, counts: mi04.gaussian_log_lr(square, counts, mi04.PRIORS["WEIGHTED"]),
    GMIX26_ISO=lambda square, counts: mi04.gaussian_log_lr(square, counts, mi04.PRIORS["ISO"]),
    COORDMAX26=lambda square, counts: square.max(axis=-1) / counts,
    RADIAL26=lambda square, counts: square.sum(axis=-1) / counts)
NOTES = dict(
    primary="D(UNIFORM_SPHERE26) - D(UNIFORM_FIRST8), D = weighted minus isotropic sign-averaged L64, CAL_A",
    orientation="Negative L64 or L125 D favours weighted; positive USEFUL D favours weighted",
    endpoints="L64 or L125 is T-80 for a first alarm in 81..144 and the cap otherwise; not a conditional delay",
    pairing="Signs, laws, arms and both CAL draws share bases; n is the number of independent ALT bases",
    calibration="CAL_A is primary; CAL_B is a precommitted sensitivity on the same HOLD and ALT, never pooled",
    conditioning="HOLD and ALT intervals are conditional on the cutoffs of one CAL draw",
    risk_interval="Asymptotic Tango score intervals, pointwise; no joint or finite-sample claim",
    fixed_readout="Window 64 at tick 144 on every ALT path regardless of alarms, against the whole-scan cutoff",
    shares="Fixed first-eight energy shares with uniform block directions; share 8/26 is not the full-sphere law",
    exclusions="None: invalid CAL stops the run; an invalid HOLD or ALT path is counted and voids its paired interval",
    stopping="One tier per run, no sample extension, no ALT tuning, no restart after an alarm")


class Block(NamedTuple):
    """One separable stage: its arms, laws, contrasts, stream roles and shift generator."""
    name: str
    arms: tuple
    laws: tuple
    contrasts: dict
    calibrations: tuple
    hold: str
    alt: str
    geometry: str
    shifts: Callable


def spawn_key(phase, role, *key):
    """Stream address (world, phase, role, key): phases and roles never share a stream."""
    return WORLD, PHASES[phase], ROLE_CODES[role], *key


def generator(phase, role, *key):
    """Isolated PCG64 stream under a root distinct from MI02 and MI04."""
    seeds = np.random.SeedSequence(SEED_ROOT, spawn_key=spawn_key(phase, role, *key))
    return np.random.Generator(np.random.PCG64(seeds))


def draw(phase, role, first, stop):
    """(bases, 180, 26) standard normal ticks shared by every arm, law and sign."""
    return np.stack([
        generator(phase, role, base).standard_normal((HORIZON, DIMENSION)) for base in range(first, stop)])


def unit(vector):
    """Vector scaled to norm one."""
    return vector / np.linalg.norm(vector)


def dense_shifts(phase, role, bases):
    """(2, bases, 26) independent uniform half-norm shifts on each law's named support."""
    shifts = np.zeros((len(mi04.LAWS), bases, DIMENSION))
    for shift, width in zip(shifts, mi04.LAWS.values()):
        for base in range(bases):
            shift[base, :width] = mi02.SHIFT * unit(generator(phase, role, width, base).standard_normal(width))
    return shifts


def coordinate_shifts(phase, role, bases):
    """(1, bases, 26) half-norm shifts of one uniformly selected coordinate per base."""
    shifts = np.zeros((1, bases, DIMENSION))
    for base in range(bases):
        shifts[0, base, generator(phase, role, base).integers(DIMENSION)] = mi02.SHIFT
    return shifts


def share_shifts(phase, role, bases):
    """(5, bases, 26) half-norm shifts of fixed first-eight energy share on block directions common across shares."""
    shifts = np.empty((len(SHARES), bases, DIMENSION))
    for base in range(bases):
        normal = generator(phase, role, base).standard_normal(DIMENSION)
        blocks = unit(normal[:SUBSPACE]), unit(normal[SUBSPACE:])
        for shift, share in zip(shifts, SHARES.values()):
            weights = math.sqrt(share), math.sqrt(1.0 - share)
            shift[base] = mi02.SHIFT * np.concatenate([w * block for w, block in zip(weights, blocks)])
    return shifts


PRIMARY = Block(
    "PRIMARY", MIXTURES, tuple(mi04.LAWS), dict(PRIOR_ALLOCATION=MIXTURES), ("CAL_A", "CAL_B"), "HOLD", "ALT",
    "GEOMETRY", dense_shifts)
COORDINATE = Block(
    "COORDINATE", (*MIXTURES, "COORDMAX26", "RADIAL26"), ("ONE_COORDINATE",),
    {name: mi04.CONTRASTS[name] for name in ("PRIOR_ALLOCATION", "SPARSE_COMPARATOR")}, ("COORD_CAL",),
    "COORD_HOLD", "COORD_ALT", "COORD_GEOMETRY", coordinate_shifts)
SHARE = Block(
    "SHARE", MIXTURES, tuple(SHARES), dict(PRIOR_ALLOCATION=MIXTURES), ("CAL_A",), "HOLD", "SHARE_ALT",
    "SHARE_GEOMETRY", share_shifts)
BLOCKS = (PRIMARY, COORDINATE, SHARE)


def scan(rows, arms):
    """((arms, paths, ticks) current-row-inclusive window maxima, (arms, paths) window-64 scores at tick 144)."""
    clock = np.arange(kernel.SCORE_START, HORIZON + 1)
    best = np.full((len(arms), len(rows), len(clock)), -np.inf)
    with np.errstate(over="ignore", invalid="ignore"):
        total = np.concatenate([np.zeros_like(rows[:, :1]), np.cumsum(rows, axis=1)], axis=1)
        for window in kernel.WINDOWS:
            counts = np.minimum(window, clock)
            square = (total[:, clock] - total[:, clock - counts]) ** 2
            values = np.stack([STATISTICS[arm](square, counts) for arm in arms])
            best = np.maximum(best, values)
            if window == mi02.DURATION:
                fixed = values[..., READ_TICK - kernel.SCORE_START].copy()
    invalid = ~np.isfinite(best).all(axis=(0, 2))
    best[:, invalid], fixed[:, invalid] = np.nan, np.nan
    scores = np.full((len(arms), len(rows), HORIZON), -np.inf)
    scores[..., kernel.SCORE_START - 1:] = best
    return scores, fixed


def null_maxima(phase, role, bases, arms):
    """(bases, arms) whole-path maxima over eligible ticks and windows, NaN for an invalid path."""
    return np.concatenate([
        scan(draw(phase, role, *span), arms)[0].max(axis=2).T for span in mi02.batches(0, bases)])


def calibrate(maxima, arms, role):
    """((arms,) strict cutoffs, table) by the MI04 rank rule, relabelled because MI04 names columns by position."""
    cutoffs, table = mi04.calibrate(maxima)
    return cutoffs, [{"calibration": role, **row, "arm": arm} for row, arm in zip(table, arms)]


def hold_tables(block, maxima, cutoffs):
    """(observed risk per calibration and arm, paired risk contrasts) at the frozen cutoffs."""
    risks, contrasts = [], []
    for calibration, row in zip(block.calibrations, cutoffs):
        alarmed = np.where(np.isnan(maxima), np.nan, maxima > row)
        for arm, column in zip(block.arms, alarmed.T):
            valid = column[~np.isnan(column)]
            count, n = int(valid.sum()), len(valid)
            low, high = mi02.cp_bounds(count, n, 0.025)
            risks.append(dict(
                calibration=calibration, arm=arm, alpha=mi04.ALPHA, n=n, invalid=len(column) - n, alarmed=count,
                observed_risk=count / n, fixed_cutoff_low95=low, fixed_cutoff_high95=high))
        for label, pair in block.contrasts.items():
            one, two = (alarmed[:, block.arms.index(arm)] for arm in pair)
            contrasts.append(dict(
                calibration=calibration, comparison=label, arm_a=pair[0], arm_b=pair[1], alpha=mi04.ALPHA,
                **mi02.risk_contrast(one, two)))
    return risks, contrasts


def alternative(phase, role, shifts, arms, cutoffs):
    """((calibrations, laws, arms, signs, bases) first alarms, (laws, arms, signs, bases) tick-144 scores)."""
    laws, bases, _ = shifts.shape
    fixed = np.empty((laws, len(arms), len(mi02.SIGNS), bases))
    alarms = np.empty((len(cutoffs), *fixed.shape))
    for low, high in mi02.batches(0, bases):
        rows, here = draw(phase, role, low, high), slice(low, high)
        for law in range(laws):
            copies = mi04.changed_paths(rows, shifts[law, here]).reshape(-1, HORIZON, DIMENSION)
            scores, reading = scan(copies, arms)
            fixed[law, :, :, here] = reading.reshape(len(arms), len(mi02.SIGNS), -1)
            for draw_index, arm in np.ndindex(cutoffs.shape):
                ticks = mi02.first_alarms(scores[arm], cutoffs[draw_index, arm])
                alarms[draw_index, law, arm, :, here] = ticks.reshape(len(mi02.SIGNS), -1)
    return alarms, fixed


def endpoints(alarms):
    """MI02 L64 and USEFUL with the L125 companion; an invalid path stays NaN in all three."""
    values = mi02.endpoints(alarms)
    return dict(values, L125=np.where(values["USEFUL"] == 0.0, LONG_CAP, values["L64"]))


def average(values):
    """Mean, or NaN for an empty stratum."""
    return float(np.mean(values)) if len(values) else math.nan


def summary(change):
    """MI02 paired t summary of one value per base with its sufficient sums."""
    sums = dict(sum=float(np.sum(change)), sum_squares=float(np.sum(change ** 2)))
    if len(change) < 2:
        empty = dict.fromkeys(("mean_difference", "standard_error", "low95", "high95"), math.nan)
        return dict(bases=len(change), deff=mi02.DEFF, **empty, status="TOO_FEW_BASES", **sums)
    return dict(mi02.paired_mean(change), **sums)


def law_interaction(block, averaged):
    """(calibrations, bases) D(sphere26) minus D(first8) from (calibrations, laws, arms, bases) sign averages."""
    weighted, isotropic = (averaged[:, :, block.arms.index(arm)] for arm in MIXTURES)
    sphere, first8 = (block.laws.index(law) for law in mi04.LAW_CONTRAST)
    allocation = weighted - isotropic
    return allocation[:, sphere] - allocation[:, first8]


def expected_gap(shifts):
    """Exact mean weighted-minus-isotropic window-64 score at tick 144 for each shift (..., 26)."""
    count = np.array(mi02.DURATION)
    square = count + (count * shifts) ** 2
    weighted, isotropic = (mi04.gaussian_log_lr(square, count, mi04.PRIORS[name]) for name in ("WEIGHTED", "ISO"))
    return weighted - isotropic


def strata(block, shifts):
    """{name: (base mask, design weight)}; only the coordinate block splits at coordinate eight."""
    everyone = {"ALL": (np.ones(shifts.shape[1], dtype=bool), 1.0)}
    if block.name != "COORDINATE":
        return everyone
    leading, share = shifts[0, :, :SUBSPACE].any(axis=1), SUBSPACE / DIMENSION
    return dict(everyone, J_LE_8=(leading, share), J_GT_8=(~leading, 1.0 - share))


def signed_tables(block, alarms, fixed, cutoffs, groups):
    """(exact first-alarm partitions, tick-144 readouts) per calibration, law, arm, sign and stratum."""
    values, masks, partitions, readouts = endpoints(alarms), mi02.partition(alarms), [], []
    for stratum, (members, design) in groups.items():
        for cell in np.ndindex(alarms.shape[:4]):
            index, law, arm, side = cell
            label = dict(
                calibration=block.calibrations[index], law=block.laws[law], arm=block.arms[arm],
                sign=mi02.SIGNS[side], stratum=stratum, bases=int(members.sum()),
                realized_weight=float(members.mean()), design_weight=design)
            partitions.append(dict(
                label, **{name: int(mask[cell][members].sum()) for name, mask in masks.items()},
                **{f"mean_{name}": average(value[cell][members]) for name, value in values.items()}))
            reading, earlier = fixed[cell[1:]][members], alarms[cell][members] < READ_TICK
            crossed = reading > cutoffs[index, arm]
            readouts.append(dict(
                label, tick=READ_TICK, window=mi02.DURATION, cutoff=cutoffs[index, arm],
                invalid=int(np.isnan(reading).sum()), mean_score=average(reading),
                sum_squares=float(np.sum(reading ** 2)), exceed=int(crossed.sum()),
                earlier_alarm=int(earlier.sum()), exceed_with_earlier_alarm=int((crossed & earlier).sum())))
    return partitions, readouts


def paired_tables(block, alarms, fixed, shifts, groups):
    """(arm contrasts, tick-144 gaps, law interactions), every row from one sign-averaged value per base."""
    averaged = {endpoint: value.mean(axis=3) for endpoint, value in endpoints(alarms).items()}
    weighted, isotropic = (fixed[:, block.arms.index(arm)].mean(axis=1) for arm in MIXTURES)
    observed, expected, energy = weighted - isotropic, expected_gap(shifts), shifts ** 2
    share = energy[..., :SUBSPACE].sum(axis=-1) / energy.sum(axis=-1)
    contrasts, gaps, interactions = [], [], []
    for (stratum, (members, design)), (law, name) in itertools.product(groups.items(), enumerate(block.laws)):
        label = dict(law=name, stratum=stratum, realized_weight=float(members.mean()), design_weight=design)
        residual = summary((observed - expected)[law, members])
        gaps.append(dict(
            label, mean_first8_share=average(share[law, members]), expected_gap=average(expected[law, members]),
            residual_mean=residual["mean_difference"], residual_standard_error=residual["standard_error"],
            **summary(observed[law, members])))
        for (endpoint, value), (index, calibration) in itertools.product(
                averaged.items(), enumerate(block.calibrations)):
            for comparison, (one, two) in block.contrasts.items():
                change = value[index, law, block.arms.index(one)] - value[index, law, block.arms.index(two)]
                contrasts.append(dict(
                    label, calibration=calibration, comparison=comparison, arm_a=one, arm_b=two, endpoint=endpoint,
                    **summary(change[members])))
    if block.name == "PRIMARY":
        for endpoint, value in averaged.items():
            for calibration, change in zip(block.calibrations, law_interaction(block, value)):
                sole = (calibration, endpoint) == ("CAL_A", "L64")
                interactions.append(dict(
                    estimand="D_SPHERE26_MINUS_D_FIRST8", calibration=calibration, endpoint=endpoint,
                    standing="PRIMARY" if sole else "SECONDARY", **summary(change)))
    return contrasts, gaps, interactions


class Clock:
    """Stage timer whose rows say how each cost scales with the design counts."""

    def __init__(self):
        self.rows, self.mark = [], time.perf_counter()

    def lap(self, block, stage, kind="FIXED", bases=0):
        """Charge the time since the previous lap to one stage."""
        now = time.perf_counter()
        self.rows.append(dict(block=block.name, stage=stage, kind=kind, bases=bases, seconds=now - self.mark))
        self.mark = now


def run_block(output, phase, block, counts, clock, cutoffs=None):
    """Calibrate and audit unless cutoffs are inherited, then score ALT; returns the (calibrations, arms) cutoffs."""
    if cutoffs is None:
        fitted = []
        for role in block.calibrations:
            fitted.append(calibrate(null_maxima(phase, role, counts["CAL"], block.arms), block.arms, role))
            clock.lap(block, role, "CAL", counts["CAL"])
        cutoffs = np.stack([values for values, _ in fitted])
        mi02.save(output, f"{block.name}_CALIBRATION", [row for _, table in fitted for row in table])
        clock.lap(block, "CALIBRATION_TABLE")
        maxima = null_maxima(phase, block.hold, counts["HOLD"], block.arms)
        clock.lap(block, block.hold, "HOLD", counts["HOLD"])
        for name, table in zip(("HOLD_RISK", "HOLD_CONTRASTS"), hold_tables(block, maxima, cutoffs)):
            mi02.save(output, f"{block.name}_{name}", table)
        clock.lap(block, "HOLD_TABLES")
    shifts = block.shifts(phase, block.geometry, counts["ALT"])
    alarms, fixed = alternative(phase, block.alt, shifts, block.arms, cutoffs)
    clock.lap(block, block.alt, "ALT", counts["ALT"])
    groups = strata(block, shifts)
    signed = signed_tables(block, alarms, fixed, cutoffs, groups)
    paired = paired_tables(block, alarms, fixed, shifts, groups)
    names = "PARTITION", "FIXED144", "CONTRASTS", "FIXED144_GAP", "INTERACTION"
    for name, table in zip(names, (*signed, *paired)):
        if table:
            mi02.save(output, f"{block.name}_ALT_{name}", table)
    clock.lap(block, "ALT_TABLES")
    return cutoffs


def digest(path):
    """SHA256 of one file."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(output, name, record):
    """Write one new JSON record, refusing to overwrite."""
    with open(output / f"{name}.json", "x") as stream:
        json.dump(record, stream, indent=2, sort_keys=True, allow_nan=False)


def write_manifest(output, name):
    """SHA256 of every file written so far."""
    files = [path for path in sorted(output.rglob("*")) if path.is_file()]
    write_json(output, name, {str(path.relative_to(output)): digest(path) for path in files})


def evaluate(output, phase, counts, extension, primary_only=False):
    """Write the complete primary block and its manifest first, then the extensions; returns the stage costs."""
    clock = Clock()
    cutoffs = run_block(output, phase, PRIMARY, counts, clock)
    write_manifest(output, "MANIFEST_PRIMARY")
    clock.lap(PRIMARY, "MANIFEST")
    if not primary_only:
        run_block(output, phase, COORDINATE, extension, clock)
        run_block(output, phase, SHARE, extension, clock, cutoffs[:1])
    mi02.save(output, "STAGE_COST", clock.rows)
    write_manifest(output, "MANIFEST")
    return clock.rows


def write_design(output, tier, counts, primary_only):
    """Freeze parent, code digests, counts, estimands, schedule and seeds before the first final draw."""
    sources = dict(
        adapter=__file__, mi04=mi04.__file__, mi02=mi02.__file__, kernel=kernel.__file__,
        intervals=pca_info_online.__file__)
    blocks = [dict(block._asdict(), shifts=block.shifts.__name__) for block in BLOCKS[:1 if primary_only else None]]
    write_json(output, "DESIGN", dict(
        schema="MI04_R_LAW_INTERACTION_V1", parent=PARENT, tier=tier, counts=counts, primary_only=primary_only,
        extension_counts=None if primary_only else EXTENSION, blocks=blocks, notes=NOTES, shares=SHARES,
        laws=mi04.LAWS, alpha=mi04.ALPHA, trace=mi04.BUDGET, batch=mi02.BATCH,
        priors={name: prior.tolist() for name, prior in mi04.PRIORS.items()},
        seeds=dict(
            generator="PCG64", root=SEED_ROOT, world=WORLD, phases=PHASES, roles=ROLE_CODES,
            innovation_key="(world, phase, role, base)", dense_geometry_key="(world, phase, role, law width, base)",
            bases="0 to count-1 in every role", training_draw="NONE", initialization="NONE"),
        clock=dict(
            first_score=kernel.SCORE_START, horizon=HORIZON, onset=mi02.ONSET, duration=mi02.DURATION,
            shift_norm=mi02.SHIFT, windows=kernel.WINDOWS, read_tick=READ_TICK, loss_caps=[mi02.LOSS_CAP, LONG_CAP]),
        equivalence=dict(margin=mi02.MARGIN, interval=0.90, sparse_below=mi02.SPARSE), deff=mi02.DEFF,
        alternative_interval="Pointwise 95% t interval on one sign-averaged value per base", numpy=np.__version__,
        sha256={name: digest(path) for name, path in sources.items()}))


def final(output, tier, primary_only=False):
    """Freeze the design, then evaluate exactly one tier."""
    counts = dict(zip(KINDS, TIERS[tier]))
    write_design(output, tier, counts, primary_only)
    evaluate(output, "FINAL", counts, EXTENSION, primary_only)


def project(costs, counts, primary_only=False):
    """Seconds for one tier: per-base costs scaled to its counts, table and manifest costs charged once."""
    total = 0.0
    for row in costs:
        primary = row["block"] == PRIMARY.name
        if primary or not primary_only:
            sizes = counts if primary else EXTENSION
            total += row["seconds"] * (sizes[row["kind"]] / row["bases"] if row["bases"] else 1.0)
    return total


def pilot(output, bases):
    """Time the complete default workload on the PILOT phase; its scores and tables are deleted unread."""
    counts = dict.fromkeys(KINDS, bases)
    with tempfile.TemporaryDirectory(dir=output) as scratch:
        costs = evaluate(Path(scratch), "PILOT", counts, counts)
    mi02.save(output, "PILOT_COST", costs)
    for name, primary_only in (("PILOT_TIERS", False), ("PILOT_TIERS_PRIMARY_ONLY", True)):
        mi02.save(output, name, [
            dict(tier=tier, cal=sizes[0], hold=sizes[1], alt=sizes[2],
                 projected_seconds=project(costs, dict(zip(KINDS, sizes)), primary_only))
            for tier, sizes in TIERS.items()])


def main(argv=None):
    """Command-line entry point with a timing-only pilot and one final tier."""
    parser = argparse.ArgumentParser(description="MI04-R synthetic within-base law interaction and sparse extension.")
    modes = parser.add_subparsers(dest="mode", required=True)
    timing = modes.add_parser("pilot", help="time the default workload on excluded streams")
    timing.add_argument("--bases", type=int, default=mi02.BATCH, help="bases per timed role")
    scored = modes.add_parser("final", help="evaluate exactly one tier once")
    scored.add_argument("--tier", choices=tuple(TIERS), required=True, help="primary tier fixed before evaluation")
    scored.add_argument("--primary-only", action="store_true", help="omit the coordinate and fixed-share blocks")
    for entry in (timing, scored):
        entry.add_argument("--output", type=Path, required=True, help="new or empty output directory")
    options = vars(parser.parse_args(argv))
    mode, output = options.pop("mode"), options.pop("output")
    if options.get("bases", 2) < 2:
        parser.error("--bases must be at least 2")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        parser.error("--output must be a new or empty directory")
    (pilot if mode == "pilot" else final)(output, **options)


if __name__ == "__main__":
    main()

"""MI05 nuisance calibration: one width-8 LR-JS score under three frozen cutoffs and a declared scale nuisance."""
import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
from scipy.stats import beta

from experiments import mechanism30_ia_mi02 as mi02
from experiments.pca_info_online import cp_bounds
from jepadrift.monitors import bridge_scores as kernel

SEED_ROOT, WORLD, DRAW = 202612293005, 0, 0
ROLE_CODES = dict(PILOT=1, CAL=2, HOLD=3, ALT=4, MIXTURE=5)
ALPHA, WIDTH, MULTIPLIER = mi02.PRIMARY_ALPHA, 8, 1.5
STRATA = ("CLEAN", "NUISANCE")
SCOPES = (*STRATA, "MARGINAL")
POLICIES = ("CLEAN_ONLY", "MIXTURE", "MAX_OF_STRATA")
PAIRS = (("CLEAN_ONLY", "MAX_OF_STRATA"), ("MIXTURE", "MAX_OF_STRATA"), ("CLEAN_ONLY", "MIXTURE"))
FAMILIES = dict(RAW_SHIFT="PRIMARY", SCALE_ADJUSTED_SHIFT="SECONDARY", TWIN="REFERENCE")
VARIANTS = ("RAW_PLUS", "RAW_MINUS", "SCALE_ADJUSTED_PLUS", "SCALE_ADJUSTED_MINUS", "TWIN")
RAW, ADJUSTED = mi02.SHIFT, MULTIPLIER * mi02.SHIFT
CELLS = ((0, RAW), (0, -RAW), (0, 0.0), (1, RAW), (1, -RAW), (1, ADJUSTED), (1, -ADJUSTED), (1, 0.0))
LAYOUT = np.array([[0, 1, 0, 1, 2], [3, 4, 5, 6, 7]])
NOTES = dict(
    law="Synthetic law modeled on I05: independent N(0, I_26) ticks, first 8 scored, known centre and scale",
    nuisance="All deviations times 1.5 on ticks 81 to 144, the target clock; the raw shift is added after scaling",
    risk="Finite-horizon alarm probability on the two declared nulls only; no general robustness or native-risk claim",
    marginal="Fixed equal weights on the two potential strata of each base; the base is the independent unit",
    mixture="One fair label per CAL base selects one stratum once; no policy sees a label on HOLD or ALT",
    composite="One numerical cutoff in both strata; the single-stratum Beta law is not applied to it",
    conditioning="HOLD and ALT results are conditional on one CAL draw",
    risk_interval="Clopper-Pearson by stratum, base t interval for the marginal, Tango score for paired contrasts",
    unchanged="On HOLD and TWIN paths useful and L64 are chance references for ticks 81 to 144, not detections",
    loss="L64 is T-80 for a useful alarm and 64 otherwise; it is not a conditional delay or a run length",
    information="Nominal Gaussian shift^2 / (2 multiplier^2) per tick for a known axis and scale; derived, not measured",
    pending="Past-only RMS normalization, context oracle, gain and cap readings, other alphas: UNMEASURED")


def generator(role, base):
    """Isolated PCG64 stream of one base in one role."""
    key = WORLD, ROLE_CODES[role], DRAW, base
    return np.random.Generator(np.random.PCG64(np.random.SeedSequence(SEED_ROOT, spawn_key=key)))


def draw(role, first, stop):
    """(bases, 180, 8) leading coordinates of the nested 26-dimensional standard normal ticks."""
    shape = mi02.HORIZON, mi02.DIMENSION
    return np.stack([generator(role, base).standard_normal(shape)[:, :WIDTH] for base in range(first, stop)])


def mixture_labels(count):
    """One fair stratum index per CAL base from a stream separate from every path draw."""
    return np.array([generator("MIXTURE", base).integers(2) for base in range(count)])


def null_paths(base):
    """(2, bases, 180, 8) potential clean and nuisance paths of the same bases."""
    paths = np.stack([base, base])
    paths[1][:, mi02.CHANGED] *= MULTIPLIER
    return paths


def changed_paths(base):
    """(8, bases, 180, 8) distinct cells: the nuisance scales first, then the shift is added on axis one."""
    strata = null_paths(base)
    paths = np.stack([strata[stratum] for stratum, _ in CELLS])
    for path, (_, amount) in zip(paths, CELLS):
        path[:, mi02.CHANGED, 0] += amount
    return paths


def score_cells(paths):
    """(cells, bases, ticks) unchanged reference scores; the scorer receives rows only."""
    return mi02.score_paths(paths.reshape(-1, *paths.shape[2:])).reshape(paths.shape[:3])


def null_maxima(role, first, stop):
    """(bases, strata) whole-path maxima over eligible ticks and windows, NaN for an invalid path."""
    spans = mi02.batches(first, stop)
    return np.concatenate([score_cells(null_paths(draw(role, *span))).max(axis=2).T for span in spans])


def cell_alarms(role, first, stop, cutoffs, build):
    """(policies, cells, bases) first alarms of one scoring read at every frozen cutoff."""
    parts = []
    for span in mi02.batches(first, stop):
        scores = score_cells(build(draw(role, *span)))
        flat = scores.reshape(-1, scores.shape[2])
        parts.append(np.stack([mi02.first_alarms(flat, cutoff).reshape(scores.shape[:2]) for cutoff in cutoffs]))
    return np.concatenate(parts, axis=2)


def fit(maxima, labels):
    """(policy cutoffs, component table, bound table) from one CAL scoring of both potential strata."""
    n = len(maxima)
    samples = dict(CLEAN=maxima[:, 0], NUISANCE=maxima[:, 1], MIXTURE=maxima[np.arange(n), labels])
    cuts = {name: mi02.strict_cutoff(sample, ALPHA) for name, sample in samples.items()}
    k, bound = cuts["CLEAN"][1], cuts["CLEAN"][1] / (n + 1)
    status = "ATTAINABLE" if k else "UNATTAINABLE_NONTRIVIAL_CONTROL"
    components = [
        dict(
            sample=name, alpha=ALPHA, n_cal=n, nuisance_paths=count, k=k, rank=n + 1 - k, cutoff=cuts[name][0],
            status=status)
        for name, count in zip(samples, (0, n, int(labels.sum())))]
    clean, noisy = cuts["CLEAN"][0], cuts["NUISANCE"][0]
    binding = "TIE" if clean == noisy else "CLEAN" if clean > noisy else "NUISANCE"
    cutoffs = np.array([clean, cuts["MIXTURE"][0], max(clean, noisy)])
    spread = tuple(beta.ppf((0.025, 0.975), k, n + 1 - k)) if k else (math.nan, math.nan)
    rank, derived, absent = (bound, "RANK"), (min(1.0, 2.0 * bound), "TWICE_MIXTURE_BOUND"), (math.nan, "NO_BOUND")
    laws = dict(
        CLEAN_ONLY=(rank, absent, absent), MIXTURE=(derived, derived, rank),
        MAX_OF_STRATA=(rank, rank, (bound, "MEAN_OF_STRATUM_BOUNDS")))
    exact = ("CLEAN_ONLY", "CLEAN"), ("MIXTURE", "MARGINAL")
    bounds = []
    for policy, cutoff in zip(POLICIES, cutoffs):
        for law, (value, basis) in zip(SCOPES, laws[policy]):
            low, high = spread if (policy, law) in exact else (math.nan, math.nan)
            bounds.append(dict(
                policy=policy, law=law, cutoff=cutoff, status=status, marginal_bound=value, basis=basis,
                binding_stratum=binding if policy == "MAX_OF_STRATA" else "NOT_APPLICABLE",
                recalibration_beta_low=low, recalibration_beta_high=high))
    return cutoffs, components, bounds


def with_marginal(values):
    """Append the equal-weight mean of both strata inside each base along the stratum axis."""
    return np.concatenate([values, values.mean(axis=1, keepdims=True)], axis=1)


def by_family(values):
    """(policies, scopes, families, bases) values with both signs averaged inside each base."""
    return np.stack([values[:, :, :2].mean(axis=2), values[:, :, 2:4].mean(axis=2), values[:, :, 4]], axis=2)


def estimate(values):
    """Mean, standard error and pointwise 95% t interval of one value per independent base."""
    row = mi02.paired_mean(values)
    return dict(mean=row.pop("mean_difference"), **row)


def partition_table(alarms, variants):
    """Complete first-alarm partition of (policies, strata, variants, bases) alarms by stratum and marginal."""
    table = []
    for policy, block in zip(POLICIES, alarms):
        for scope, picks in zip(SCOPES, ([0], [1], [0, 1])):
            for column, variant in enumerate(variants):
                ticks = block[picks, column]
                counts = {key: int(mask.sum()) for key, mask in mi02.partition(ticks).items()}
                table.append(dict(
                    policy=policy, stratum=scope, variant=variant, bases=ticks.shape[1], paths=ticks.size, **counts,
                    **{f"rate_{key}": count / ticks.size for key, count in counts.items()},
                    mean_L64=float(mi02.endpoints(ticks)["L64"].mean())))
    return table


def hold_tables(alarms):
    """(risk, stratum contrasts, marginal contrasts) of (policies, strata, bases) HOLD first alarms."""
    alarmed = with_marginal(np.where(np.isnan(alarms), np.nan, np.isfinite(alarms)))
    risks, contrasts, marginal = [], [], []
    for policy, block in zip(POLICIES, alarmed):
        for stratum, column in zip(STRATA, block):
            valid = column[~np.isnan(column)]
            count, n = int(valid.sum()), len(valid)
            low, high = cp_bounds(count, n, 0.025)
            risks.append(dict(
                policy=policy, stratum=stratum, bases=n, invalid=len(column) - n, attained_risk=count / n,
                fixed_cutoff_low95=low, fixed_cutoff_high95=high, interval="CLOPPER_PEARSON"))
        row = estimate(block[2])
        risks.append(dict(
            policy=policy, stratum="MARGINAL", bases=row["bases"], invalid=int(np.isnan(block[2]).sum()),
            attained_risk=row["mean"], fixed_cutoff_low95=row["low95"], fixed_cutoff_high95=row["high95"],
            interval="BASE_T"))
        contrasts.append(dict(
            contrast="STRATUM", a=f"{policy}:NUISANCE", b=f"{policy}:CLEAN", **mi02.risk_contrast(block[1], block[0])))
    for one, two in PAIRS:
        first, second = alarmed[POLICIES.index(one)], alarmed[POLICIES.index(two)]
        for index, stratum in enumerate(STRATA):
            contrasts.append(dict(
                contrast="POLICY", a=f"{one}:{stratum}", b=f"{two}:{stratum}",
                **mi02.risk_contrast(first[index], second[index])))
        marginal.append(dict(
            policy_a=one, policy_b=two, **mi02.paired_mean(first[2] - second[2]), equivalence="NOT_ASSESSED"))
    return risks, contrasts, marginal


def alternative_tables(alarms):
    """(estimates, paired contrasts) of (policies, strata, variants, bases) ALT first alarms, one value per base."""
    estimates, contrasts, twin = [], [], len(FAMILIES) - 1
    for endpoint, raw in mi02.endpoints(alarms).items():
        values = by_family(with_marginal(raw))
        for policy, block in zip(POLICIES, values):
            for scope, row in zip(SCOPES, block):
                for index, (family, role) in enumerate(FAMILIES.items()):
                    estimates.append(dict(
                        policy=policy, stratum=scope, family=family, role=role, endpoint=endpoint,
                        **estimate(row[index])))
                    if index != twin:
                        contrasts.append(dict(
                            contrast="CHANGED_MINUS_TWIN", a=policy, b=policy, stratum=scope, family=family, role=role,
                            endpoint=endpoint, **mi02.paired_mean(row[index] - row[twin])))
            for index, (family, role) in enumerate(FAMILIES.items()):
                contrasts.append(dict(
                    contrast="NUISANCE_MINUS_CLEAN", a=policy, b=policy, stratum="BOTH", family=family, role=role,
                    endpoint=endpoint, **mi02.paired_mean(block[1, index] - block[0, index])))
        for one, two in PAIRS:
            change = values[POLICIES.index(one)] - values[POLICIES.index(two)]
            for scope, row in zip(SCOPES, change):
                for index, (family, role) in enumerate(FAMILIES.items()):
                    contrasts.append(dict(
                        contrast="POLICY", a=one, b=two, stratum=scope, family=family, role=role, endpoint=endpoint,
                        **mi02.paired_mean(row[index])))
    return estimates, contrasts


def information_table():
    """Nominal Gaussian information per changed tick, derived from the declared shift and multiplier."""
    table = []
    for stratum, scale in zip(STRATA, (1.0, MULTIPLIER)):
        for family, shift in zip(FAMILIES, (RAW, RAW * scale, 0.0)):
            table.append(dict(
                stratum=stratum, family=family, role=FAMILIES[family], shift=shift, deviation_multiplier=scale,
                nominal_information=0.5 * (shift / scale) ** 2, status="DERIVED"))
    return table


def write_design(output, tier):
    """Freeze tier, seeds, clock, policies and code digests before the first final draw."""
    sources = dict(adapter=__file__, reference=mi02.__file__, kernel=kernel.__file__)
    record = dict(
        schema="MI05_NUISANCE_V1", tier=tier, counts=dict(zip(("CAL", "HOLD", "ALT"), mi02.TIERS[tier])),
        paths_per_base=dict(CAL=len(STRATA), HOLD=len(STRATA), ALT=len(CELLS)), batch=mi02.BATCH,
        policies=POLICIES, policy_pairs=PAIRS, families=FAMILIES, notes=NOTES,
        seeds=dict(
            generator="PCG64", root=SEED_ROOT, world=WORLD, calibration_draw=DRAW, role_codes=ROLE_CODES,
            spawn_key="(world, role code, calibration draw, base)", bases="0 to count-1 in every final role",
            mixture="MIXTURE stream of the same CAL base index", training_draw="NONE", initialization="NONE"),
        clock=dict(
            first_score=kernel.SCORE_START, horizon=mi02.HORIZON, onset=mi02.ONSET, duration=mi02.DURATION,
            nuisance_first=mi02.ONSET, nuisance_last=mi02.CHANGED.stop, reset="NONE"),
        change=dict(raw_shift=RAW, scale_adjusted_shift=ADJUSTED, multiplier=MULTIPLIER),
        score=dict(width=WIDTH, metric="diagonal", windows=kernel.WINDOWS, memory=kernel.MEMORY, cap=kernel.CAP),
        alpha=ALPHA, primary=dict(family="RAW_SHIFT", endpoint="L64"), deff=mi02.DEFF,
        equivalence=dict(margin=mi02.MARGIN, interval=0.90, sparse_below=mi02.SPARSE), numpy=np.__version__,
        sha256={name: hashlib.sha256(Path(path).read_bytes()).hexdigest() for name, path in sources.items()})
    with open(output / "DESIGN.json", "x") as stream:
        json.dump(record, stream, indent=2, sort_keys=True, allow_nan=False)


def final(output, tier):
    """Freeze the design, save every cutoff, then score HOLD and ALT once."""
    write_design(output, tier)
    cal, hold, alt = mi02.TIERS[tier]
    mi02.save(output, "INFORMATION", information_table())
    clock = [time.perf_counter()]
    cutoffs, components, bounds = fit(null_maxima("CAL", 0, cal), mixture_labels(cal))
    mi02.save(output, "CALIBRATION", components)
    mi02.save(output, "POLICY_BOUNDS", bounds)
    clock.append(time.perf_counter())
    alarms = cell_alarms("HOLD", 0, hold, cutoffs, null_paths)
    mi02.save(output, "HOLD_PARTITION", partition_table(alarms[:, :, None], ("UNCHANGED",)))
    for name, table in zip(("HOLD_RISK", "HOLD_CONTRASTS", "HOLD_MARGINAL_CONTRASTS"), hold_tables(alarms)):
        mi02.save(output, name, table)
    clock.append(time.perf_counter())
    alarms = cell_alarms("ALT", 0, alt, cutoffs, changed_paths)[:, LAYOUT]
    mi02.save(output, "ALT_PARTITION", partition_table(alarms, VARIANTS))
    for name, table in zip(("ALT_ESTIMATES", "ALT_CONTRASTS"), alternative_tables(alarms)):
        mi02.save(output, name, table)
    clock.append(time.perf_counter())
    stages = zip(("CAL", "HOLD", "ALT"), (cal, hold, alt), np.diff(clock))
    mi02.save(output, "STAGE_COST", [dict(role=role, bases=n, seconds=seconds) for role, n, seconds in stages])


def pilot(output, bases):
    """Time the exact scoring on the excluded PILOT role; every score is discarded unread."""
    begun = time.perf_counter()
    null_maxima("PILOT", 0, bases)
    middle = time.perf_counter()
    cell_alarms("PILOT", bases, 2 * bases, np.zeros(len(POLICIES)), changed_paths)
    null, changed = (middle - begun) / bases, (time.perf_counter() - middle) / bases
    mi02.save(output, "PILOT_COST", [
        dict(stage="NULL_BASE_BOTH_STRATA", bases=bases, seconds_per_base=null),
        dict(stage="ALT_BASE_EIGHT_CELLS", bases=bases, seconds_per_base=changed)])
    mi02.save(output, "PILOT_TIERS", [
        dict(tier=tier, cal=cal, hold=hold, alt=alt, projected_seconds=(cal + hold) * null + alt * changed)
        for tier, (cal, hold, alt) in mi02.TIERS.items()])


def main(argv=None):
    """Command-line entry point with a timing-only pilot and a final run of one fixed tier."""
    parser = argparse.ArgumentParser(description="MI05 synthetic calibration of one score under a scale nuisance.")
    modes = parser.add_subparsers(dest="mode", required=True)
    timing = modes.add_parser("pilot", help="time a small nonfinal chunk on its own role")
    timing.add_argument("--bases", type=int, default=mi02.BATCH, help="null bases and changed bases to time")
    scored = modes.add_parser("final", help="calibrate and score the final roles once")
    scored.add_argument("--tier", choices=tuple(mi02.TIERS), required=True, help="count tier chosen after the pilot")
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

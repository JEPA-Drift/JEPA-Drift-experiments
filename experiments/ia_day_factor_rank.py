"""IA-day C2: the C1 joint split under generated factor ranks 1 or 3 and separated or weak eigengaps at K20.

Designs: four populations share one orthonormal frame and every latent draw; only their spectrum differs.
Rank: the split point is 1 or 3, chosen by the larger eigenvalue ratio of the clean canonical FIT before any draw.
Blocks: LEADING and TRAILING are fitted axes of canonical rows, not the population factor and residual axes.
Access: methods read canonical rows and the frozen FIT. Rank, gap, targets, shifts and J are generator truth.
Covariance: it is constant in the null and under ALT; neither scale nuisance nor factor rotation is run here.
Order: SELECTION, NORM scales, CAL cutoffs, HOLD risk, then ALT; all designs finish a role before the next one.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import dataclass, replace
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import (
    CLEAN, K20, NORM_ROLE, RAW_FIXED, STRONG_J, CanonicalFit, Cell, Observed, Source, generator, read_only, root_seed)
from experiments.ia_day_joint import MIN_NORM, NORM_ALPHA, SIZES, null_cohort, readings
from experiments.ia_day_precondition import Operators, fit_operators
from experiments.ia_day_precondition_run import CUT, TRUTH_ACCESS, calibrate, spread
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, base_outcomes, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import (
    AMPLITUDE, DECAY, FIT_DAYS, FLOOR, MARKET_EIGENVALUE, SUPPORT, Population, deliver, make_population, retained_kl)
from experiments.pca_joint_channel_run import JOINT, PC1_AMPLITUDE, REFERENCE, RESTRICTED, pc1_pair
from experiments.pca_scale_invariant_run import KERNELS
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import gaussian_latent
from jepadrift.stats.intervals import wilson

SEED, NAMESPACE, J, STRATUM = 2026123001, 0x4332, STRONG_J, "CLEAN"
RANKS, GAPS = (1, 3), ("SEPARATED", "WEAK")
SEPARATED_VALUES, WEAK_RATIO = (MARKET_EIGENVALUE, 24.0, 18.0), 1.05
DESIGNS = MappingProxyType({f"RANK{rank}_{gap}": (rank, gap) for rank, gap in product(RANKS, GAPS)})
TARGETS, FACTOR_AXES = ("MARKET", "RESIDUAL", "MIXED"), "EACH_FACTOR_AXIS"
SPLIT, JOINT_RAW, BALANCED = ("LEADING_RAW", "TRAILING_RAW"), "JOINT_RAW", "JOINT_RAW_NORM_BALANCED"
MEMBERS = ("FULL_RAW", *SPLIT)
ARMS = MappingProxyType({
    "FULL_RAW": REFERENCE, **dict.fromkeys(SPLIT, RESTRICTED), JOINT_RAW: JOINT, BALANCED: JOINT})
CROSSINGS = ("NO_ALARM", "LEADING", "TRAILING", "BOTH")
CONTRASTS = (
    (BALANCED, "FULL_RAW"), (JOINT_RAW, "FULL_RAW"), (BALANCED, JOINT_RAW), *((BALANCED, member) for member in SPLIT))
DESIGN_PAIRS = (
    *((f"RANK{rank}_WEAK", f"RANK{rank}_SEPARATED") for rank in RANKS),
    *((f"RANK3_{gap}", f"RANK1_{gap}") for gap in GAPS))
NULLS = MappingProxyType({STRATUM: Cell("K20_CLEAN_NULL", K20, J, RAW_FIXED, CLEAN)})


@dataclass(frozen=True)
class Method:
    """Frozen FIT maps, FIT-selected split rank and NORM member scales of one design; no generator truth."""
    operators: Operators
    rank: int
    scales: MappingProxyType


def cohort_seed(seed):
    """128-bit seed of this comparison, which separates every C2 stream from the streams of other stages."""
    words = np.random.SeedSequence([seed, NAMESPACE]).generate_state(4)
    return int.from_bytes(words.astype("<u4").tobytes(), "little")


def spectrum(rank, gap, width):
    """(width,) decreasing eigenvalues: rank factors above the M2 residual decay; RANK1_SEPARATED is the M2 spectrum."""
    residual = FLOOR + AMPLITUDE * np.exp(-np.arange(width - rank) / DECAY)
    strong = np.array(SEPARATED_VALUES[:rank])
    weak = residual[0] * WEAK_RATIO ** np.arange(rank, 0, -1)
    return np.concatenate([strong if gap == "SEPARATED" else weak, residual])


def make_sources(seed, width=K20):
    """{design: Source} on one frame and one latent FIT panel."""
    root = cohort_seed(seed)
    V = make_population(root_seed(root, width, "FRAME", "NOISE"), width).vectors
    latent = gaussian_latent(FIT_DAYS, width, generator(root, width, "FIT", "NOISE"))
    sources = {}
    for name, (rank, gap) in DESIGNS.items():
        values = spectrum(rank, gap, width)
        population = Population(V, values, (V * values) @ V.T)
        panel = population.returns(latent)
        center, scale = panel.mean(axis=0), panel.std(axis=0)
        fit = CanonicalFit(*map(read_only, ((panel - center) / scale, center, scale)))
        sources[name] = Source(root, width, population, fit)
    return sources


def fitted_spectrum(operators):
    """(K,) decreasing Ledoit-Wolf eigenvalues of the canonical FIT rows, read back from the G0 whitener."""
    return 1.0 / np.sum(operators.fitted["G0"].whitener ** 2, axis=1)


def select_rank(values):
    """(rank, {candidate: ratio}): the candidate in RANKS with the largest ratio to the next eigenvalue."""
    ratios = {rank: float(values[rank - 1] / values[rank]) for rank in RANKS}
    return max(ratios, key=ratios.get), ratios


def make_method(fit):
    """Method of one clean FIT with unit member scales, to be replaced by its NORM scales."""
    operators = fit_operators(fit)
    rank, _ = select_rank(fitted_spectrum(operators))
    return Method(operators, rank, MappingProxyType(dict.fromkeys(SPLIT, 1.0)))


def blocks(rank):
    """{member: slice of fitted axes} of one split rank."""
    return dict(zip(MEMBERS, (slice(None), slice(0, rank), slice(rank, None))))


def leading_path(rows):
    """(B, LENGTH) maximum over axes of the C1 two-sign pair; one axis gives the C1 market member."""
    return np.maximum.reduce([pc1_pair(rows[..., axis:axis + 1]) for axis in range(rows.shape[2])])


def member_paths(method, observed, role, ledger, members=MEMBERS):
    """{member: (paths, LENGTH) path} from canonical rows and the frozen FIT only."""
    if observed.fit is not method.operators.fit:
        raise ValueError("the method was fitted on another FIT")
    rows, paths = method.operators.transform("STATIC_G0", observed.rows)[0], {}
    for member in members:
        kernel = leading_path if member == SPLIT[0] else KERNELS["RAW_LR_JS"]
        with timed(ledger, rows.shape[2], role, member, len(rows)):
            paths[member] = kernel(rows[..., blocks(method.rank)[member]])
    return paths


def score(method, role, ledger, observed):
    """({arm: path}, {joint: (2, paths, LENGTH) channels}); a joint path is the maximum of its scaled channels."""
    members = member_paths(method, observed, role, ledger)
    channels = {
        JOINT_RAW: np.stack([members[name] for name in SPLIT]),
        BALANCED: np.stack([members[name] / method.scales[name] for name in SPLIT])}
    return {**members, **{joint: pair.max(axis=0) for joint, pair in channels.items()}}, channels


def maxima(method, role, ledger, observed):
    """{(arm,): (paths,) epoch maxima} over the scored days."""
    return {(arm,): path_maxima(path) for arm, path in score(method, role, ledger, observed)[0].items()}


def read(method, cuts, role, ledger, observed):
    """C1 readings at frozen cutoffs: first-hit days per arm and member crossings at each first joint alarm."""
    return readings(*score(method, role, ledger, observed), cuts)


def with_norm_scales(source, method, n, ledger):
    """Method whose member scales are the strict cutoffs of each member alone at NORM_ALPHA on NORM bases."""
    def member_maxima(observed):
        paths = member_paths(method, observed, NORM_ROLE, ledger, SPLIT)
        return {(member,): path_maxima(path) for member, path in paths.items()}

    norm = null_cohort(source, NULLS, NORM_ROLE, n, member_maxima)
    scales = {member: strict_cutoff(norm[STRATUM, member], NORM_ALPHA)[0] for member in SPLIT}
    if not all(0.0 < scale < math.inf for scale in scales.values()):
        raise ValueError(f"members need positive finite NORM scales, got {scales}")
    return replace(method, scales=MappingProxyType(scales))


def shifts(source, rank, bases):
    """{target: (B, K) raw shifts of full Gaussian J} for a generated rank; MIXED puts half of J on each part."""
    market, residual = np.zeros((2, len(bases), source.width))
    for b, base in enumerate(bases):
        rng = generator(source.seed, source.width, "ALT", "TARGET", base)
        market[b, :rank] = rng.choice((-1.0, 1.0), rank) / math.sqrt(rank)
        support = rank + rng.choice(source.width - rank, SUPPORT, replace=False)
        residual[b, support] = rng.choice((-1.0, 1.0), SUPPORT) / math.sqrt(SUPPORT)
    loadings = (market, residual, math.sqrt(0.5) * (market + residual))
    return {target: math.sqrt(2.0 * J) * source.population.returns(loading)
            for target, loading in zip(TARGETS, loadings)}


def alternative(source, shift, bases):
    """Observed plus paths then minus paths on the ALT noise, whose latent rows every target and design shares."""
    key = source.seed, source.width, "ALT", "NOISE"
    latent = np.stack([gaussian_latent(LENGTH, source.width, generator(*key, base)) for base in bases])
    noise = source.population.returns(latent)
    rows = deliver(np.concatenate([noise, noise]), "CLEAN", np.concatenate([shift, -shift]))
    return Observed(read_only(source.fit.canonical(rows)), source.fit)


def alt_cohort(source, rank, n, reduce):
    """{(target, *key): (alphas, 2 signs, n)} of reduce(observed); rank is the generated one and sets shifts only."""
    parts, size = {}, BATCH_PATHS // 2
    for start in range(0, n, size):
        bases = range(start, min(start + size, n))
        for target, shift in shifts(source, rank, bases).items():
            for key, values in reduce(alternative(source, shift, bases)).items():
                parts.setdefault((target, *key), []).append(values.reshape(-1, 2, len(bases)))
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def block_shares(A, rank, sigma, delta):
    """{member: (B,) marginal KL of its rows of A over the KL of all rows}; the split shares need not add to one."""
    full = retained_kl(A, sigma, delta.T)
    return {member: retained_kl(A[axes], sigma, delta.T) / full for member, axes in blocks(rank).items()}


def frames(source, operators):
    """{frame: (K, K) map of raw rows}; FITTED minus POPULATION_CANONICAL is FIT error, the rest is a unit change."""
    population, unit = source.population, source.fit.scale
    values, vectors = np.linalg.eigh(population.sigma / np.outer(unit, unit))
    return dict(
        FITTED=operators.fitted["G0"].whitener / unit,
        POPULATION_CANONICAL=(vectors / np.sqrt(values)).T[::-1] / unit,
        POPULATION_SIGMA=(population.vectors / np.sqrt(population.values)).T)


def labels(name, method, arm):
    """Identity columns of one arm in one design; single-block members are diagnostics, not deployable arms."""
    return dict(design=name, selected_rank=method.rank, arm=arm, role=ARMS[arm],
                scales="NORM" if arm == BALANCED else "UNIT")


def selection_rows(methods):
    """One row per design from the clean FIT alone: the candidate eigenvalue ratios and the selected rank."""
    rows = []
    for name, method in methods.items():
        selected, ratios = select_rank(fitted_spectrum(method.operators))
        rows.append(dict(
            design=name, selected_rank=selected, **{f"ratio_rank{rank}": value for rank, value in ratios.items()},
            fit_days=len(method.operators.fit.rows), access="CLEAN_CANONICAL_FIT_ONLY"))
    return rows


def norm_rows(methods, n):
    """One row per design and split member with its frozen scale."""
    return [dict(design=name, selected_rank=method.rank, bank=BALANCED, member=member, scale=scale,
                 norm_alpha=NORM_ALPHA, n_norm=n)
            for name, method in methods.items() for member, scale in method.scales.items()]


def calibration_rows(methods, cuts, cal):
    """One row per design, arm and alpha: its single strict cutoff and its CAL exceedances."""
    return [dict(**labels(name, methods[name], arm), **record,
                 cal_events=quiet_risk(cal[name][STRATUM, arm], record["cutoff"])[0])
            for name, arms in cuts.items() for arm, records in arms.items() for record in records]


def hold_rows(methods, cuts, hold):
    """One row per design, arm and alpha: attained epoch risk, Wilson bounds and first-hit counts."""
    rows = []
    for name, arm in product(cuts, ARMS):
        for record, days in zip(cuts[name][arm], hold[name][STRATUM, arm, "DAY"]):
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            rows.append(dict(
                **labels(name, methods[name], arm), **{column: record[column] for column in CUT}, n_hold=n,
                events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                **day_counts(endpoint(days)[0])))
    return rows


def outcome_rows(methods, cuts, hits, risk):
    """One row per design, target, arm and alpha; intervals are over bases after averaging both signs."""
    rows = []
    for name, target, arm in product(cuts, TARGETS, ARMS):
        for record, days in zip(cuts[name][arm], hits[name][target, arm, "DAY"]):
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **labels(name, methods[name], arm), target=target, full_j=J,
                **{column: record[column] for column in CUT}, hold_risk=risk[name, arm, record["nominal_alpha"]],
                n_base=days.shape[1], n_paths=days.size, **day_counts(category),
                **{f"{outcome.lower()}_{column}": value for outcome, values in base_outcomes(days).items()
                   for column, value in mean_interval(values).items()},
                recall_plus=float(useful[0].mean()), recall_minus=float(useful[1].mean()),
                mean_useful_delay=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def gains(hits, target, pair, m):
    """{outcome: (n,) per-base difference of two arms} in one design at cutoff m, signs averaged first."""
    values, reference = (base_outcomes(hits[target, arm, "DAY"][m]) for arm in pair)
    return {outcome: values[outcome] - reference[outcome] for outcome in values}


def paired_rows(methods, cuts, hits, risk):
    """Per-base arm-minus-reference differences of CONTRASTS within each design at a common nominal alpha."""
    rows = []
    for name, target, pair in product(cuts, TARGETS, CONTRASTS):
        for m, record in enumerate(cuts[name][pair[0]]):
            alpha = record["nominal_alpha"]
            rows += [dict(
                design=name, selected_rank=methods[name].rank, target=target, arm=pair[0], reference=pair[1],
                nominal_alpha=alpha, attainable=record["attainable"], outcome=outcome, n_base=len(values),
                **mean_interval(values), arm_hold_risk=risk[name, pair[0], alpha],
                reference_hold_risk=risk[name, pair[1], alpha], status="EXPLORATORY_NOT_RISK_MATCHED")
                for outcome, values in gains(hits[name], target, pair, m).items()]
    return rows


def interaction_rows(cuts, hits):
    """Change of the balanced-minus-full gain between two designs, paired on their shared latent bases."""
    rows, pair = [], CONTRASTS[0]
    for (name, other), target in product(DESIGN_PAIRS, TARGETS):
        for m, record in enumerate(cuts[name][BALANCED]):
            gain, reference = (gains(hits[item], target, pair, m) for item in (name, other))
            rows += [dict(
                contrast=" MINUS ".join(pair), design=name, reference_design=other, target=target,
                nominal_alpha=record["nominal_alpha"], attainable=record["attainable"], outcome=outcome,
                n_base=len(values), **mean_interval(values - reference[outcome]), status="EXPLORATORY")
                for outcome, values in gain.items()]
    return rows


def crossing_rows(methods, cuts, hold, hits):
    """Member crossings at the first joint alarm per HOLD or ALT target: counts about alarms, not drift types."""
    rows = []
    for name, joint in product(cuts, (JOINT_RAW, BALANCED)):
        cells = [("HOLD", "NO_DRIFT", hold[name], STRATUM)]
        cells += [("ALT", target, hits[name], target) for target in TARGETS]
        for (cohort, target, values, key), (m, record) in product(cells, enumerate(cuts[name][joint])):
            codes = values[key, joint, "CROSSING"][m]
            useful = endpoint(values[key, joint, "DAY"][m])[0] == "USEFUL"
            row = dict(**labels(name, methods[name], joint), cohort=cohort, target=target,
                       **{column: record[column] for column in CUT}, n_paths=codes.size)
            for code, crossing in enumerate(CROSSINGS):
                row[f"crossing_{crossing.lower()}"] = int((codes == code).sum())
                row[f"useful_crossing_{crossing.lower()}"] = int(((codes == code) & useful).sum())
            rows.append(row)
    return rows


def geometry_rows(sources, methods, n):
    """Offline marginal J shares per design, frame, target and block of the selected split, for the n ALT shifts."""
    rows = []
    for name, source in sources.items():
        (rank, _), method, population = DESIGNS[name], methods[name], source.population
        deltas = {**shifts(source, rank, range(n)), FACTOR_AXES: population.returns(np.eye(source.width)[:rank])}
        for (frame, A), (target, delta) in product(frames(source, method.operators).items(), deltas.items()):
            shares = block_shares(A, method.rank, population.sigma, delta)
            excess = sum(shares[member] for member in SPLIT) - 1.0
            rows += [dict(
                design=name, generated_rank=rank, selected_rank=method.rank, frame=frame, target=target, block=block,
                n_shifts=len(delta), **spread("j_share", share), **spread("split_share_excess", excess),
                reading="MARGINAL_SHARES_NOT_ADDITIVE", access=TRUTH_ACCESS) for block, share in shares.items()]
    return rows


def run(sources, save, n_norm, n_cal, n_hold, n_alt):
    """Call save(name, rows) as each table completes; every design keeps its own rank, scales, cutoffs and risk."""
    ledger, methods = [], {name: make_method(source.fit) for name, source in sources.items()}
    save("SELECTION", selection_rows(methods))
    methods = {name: with_norm_scales(source, methods[name], n_norm, ledger) for name, source in sources.items()}
    save("NORM", norm_rows(methods, n_norm))
    cal = {name: null_cohort(source, NULLS, "CAL", n_cal, partial(maxima, methods[name], "CAL", ledger))
           for name, source in sources.items()}
    cuts = MappingProxyType({name: {arm: calibrate({STRATUM: values[STRATUM, arm]}) for arm in ARMS}
                             for name, values in cal.items()})
    save("CALIBRATION", calibration_rows(methods, cuts, cal))
    hold = {name: null_cohort(source, NULLS, "HOLD", n_hold, partial(read, methods[name], cuts[name], "HOLD", ledger))
            for name, source in sources.items()}
    held = hold_rows(methods, cuts, hold)
    save("HOLD", held)
    risk = {(row["design"], row["arm"], row["nominal_alpha"]): row["risk"] for row in held}
    hits = {name: alt_cohort(source, DESIGNS[name][0], n_alt, partial(read, methods[name], cuts[name], "ALT", ledger))
            for name, source in sources.items()}
    save("OUTCOMES", outcome_rows(methods, cuts, hits, risk))
    save("PAIRED", paired_rows(methods, cuts, hits, risk))
    save("INTERACTION", interaction_rows(cuts, hits))
    save("CROSSINGS", crossing_rows(methods, cuts, hold, hits))
    save("GEOMETRY", geometry_rows(sources, methods, n_alt))
    save("COST", cost_rows(ledger))


def design_record(seed, sizes):
    """JSON-ready plan of one run, written before any path is drawn."""
    root = cohort_seed(seed)
    return dict(
        stage="IA_DAY_C2_FACTOR_RANK", status="EXPLORATORY", seed=seed, namespace=NAMESPACE, dimension=K20,
        sizes=dict(sizes), batch_paths=BATCH_PATHS, numpy=np.__version__,
        designs={name: dict(rank=rank, gap=gap, eigenvalues=spectrum(rank, gap, K20).tolist())
                 for name, (rank, gap) in DESIGNS.items()},
        gaps="WEAK FACTORS RISE IN 5% STEPS ABOVE THE TOP RESIDUAL VALUE, SO STRENGTH AND GAP FALL TOGETHER",
        pairing="DESIGNS SHARE FRAME, LATENT FIT ROWS AND LATENT PATHS, SO THEY ARE NOT INDEPENDENT REPLICATES",
        role_roots={role: str(root_seed(root, K20, role, "NOISE")) for role in ("FIT", "NORM", "CAL", "HOLD", "ALT")},
        data=dict(source="SYNTHETIC_ONLY", dataset=None, noise="IID_GAUSSIAN",
                  covariance_change="NONE IN THE NULL OR UNDER ALT"),
        rank=dict(
            candidates=RANKS, rule="LARGER RATIO OF CONSECUTIVE CLEAN FIT EIGENVALUES, LW SHRUNK, CANONICAL UNITS",
            source="FIT ONLY, BEFORE NORM; THE GENERATED RANK IS NEVER READ BY A METHOD"),
        arms=dict(ARMS), contrasts=[" MINUS ".join(pair) for pair in CONTRASTS],
        members=dict(
            FULL_RAW="LR_JS PAGE MAXIMUM OVER WINDOWS ON ALL FITTED AXES",
            LEADING_RAW=f"MAXIMUM OVER THE SELECTED LEADING AXES OF THE C1 TWO-SIGN PAIR AT {PC1_AMPLITUDE:.6f}",
            TRAILING_RAW="LR_JS KERNEL ON THE REMAINING FITTED AXES"),
        scales=dict(role=NORM_ROLE, alpha=NORM_ALPHA, rule="STRICT NORM CUTOFF OF EACH MEMBER ALONE, PER DESIGN"),
        targets=dict(
            full_j=J, rule="0.5 D' SIGMA^-1 D = J FOR EVERY TARGET, BASE AND DESIGN",
            MARKET="ALL GENERATED FACTOR AXES, EQUAL WHITENED LOADINGS, RANDOM SIGNS",
            RESIDUAL=f"{SUPPORT} RANDOM NON-FACTOR AXES, EQUAL WHITENED LOADINGS, RANDOM SIGNS",
            MIXED="HALF OF J ON EACH OF THE TWO SHIFTS OF THE SAME BASE"),
        clock=dict(length=LENGTH, score_start=SCORE_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP,
                   hit="FIRST_STRICT_GT", onset_reset=False),
        calibration="ONE STRICT CAL CUTOFF PER DESIGN, ARM AND ALPHA ON THE EPOCH MAXIMUM; NO DESIGN IS POOLED",
        crossing="MEMBERS ABOVE THE JOINT CUTOFF ON ITS FIRST ALARM DAY; NOT IDENTIFICATION OF THE DRIFT TYPE",
        geometry="OFFLINE; SHARES ARE MARGINAL KL OF EACH BLOCK OVER THE FULL KL, MAY OVERLAP AND NEED NOT ADD UP",
        uncertainty="HOLD WILSON 95; ALT NORMAL 95 OVER BASES; CONDITIONAL ON ONE FRAME, FIT, SCALES AND CUTOFFS",
        not_run=("K97", "WEAK_J", "SCALE_NUISANCE", "ROTATING_FACTORS", "FIXED_RANK_SPLITS", "SEVERAL_FITS"))


def main(argv=None):
    """Command-line entry point: write the plan, then each aggregate table, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day factor rank and eigengap comparison at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0:
        parser.error("need a new output directory and a non-negative seed")
    if sizes["n_norm"] < MIN_NORM or sizes["n_alt"] < 2 or min(sizes.values()) < 1:
        parser.error(f"need at least {MIN_NORM} NORM bases, two ALT bases and positive counts")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run(make_sources(args.seed), save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""IA-day P5 panel: whole-vector block bootstrap of one synthetic donor against iid resampling of its rows, at K20.

Donor: one centred coordinatewise GARCH-t7 latent panel under its own seed and namespace, fixed for every comparison.
Rules: circular 16-day blocks keep lags inside a block; block length 1 keeps the row law and drops serial dependence.
FIT: a separate draw of the declared GARCH-t7 law; it never reads the donor and is common to both rules.
Order: block lengths and the design record precede every score; CAL cutoffs precede every HOLD or ALT draw.
Inference: bases are independent only given the donor, the FIT and the cutoffs; no between-donor error is estimated.
Limits: no native return is read, and no symmetry of the noise, conditional or marginal, is claimed.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from functools import partial
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import mean_interval
from experiments.ia_day_design import K20, NAMESPACE, RAW_FIXED, describe, generator, read_only
from experiments.ia_day_nuisance import NORMALIZER, RETAINED, effects, joined, score
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import (
    CONTROL, NULL_CELLS, SCENARIOS, calibrate, calibration_rows, hold_rows, labels, outcome_rows)
from experiments.ia_day_precondition_run import declared_cells as strong_cells
from experiments.ia_day_tail_transport import (
    CONVENTIONS, DYNAMICS, GARCH_T7, MEANING, RENAMED, World, hit_days, latent_rows, make_worlds, realize)
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, LR_FAMILIES, WINDOWS, cost_rows, path_maxima
from experiments.pca_info_direction_transfer import BLOCK_DAYS, block_resample
from experiments.pca_scale_invariant import RMS_WINDOW
from experiments.pca_scale_invariant_run import RMS_FLOOR, SIZES
from jepadrift.pipelines import save_fair_csv

SEED, DONOR_SEED, DONOR_NAMESPACE, DONOR_DAYS = 20270102, 20270103, 0x444E, 4096
BLOCK, IID = "CIRCULAR_BLOCK", "IID_ROWS"
BLOCKS = MappingProxyType({BLOCK: BLOCK_DAYS, IID: 1})
MONITORED, LAGS = ("CAL", "HOLD", "ALT"), (1, 4, 8, 15, 16, 32)
QUANTILES = (0.05, 0.25, 0.5, 0.75, 0.95)
CONTRAST, DONOR_LAW = "CIRCULAR_BLOCK_MINUS_IID_ROWS", "SYNTHETIC_COORDINATE_GARCH_T7"
CONDITIONAL = MappingProxyType(dict(design_effect=1.0, inference="CONDITIONAL_ON_ONE_DONOR_ONE_FIT_AND_CUTOFFS"))


@dataclass(frozen=True)
class DonorWorld(World):
    """P4 GARCH-t7 world, whose FIT is a draw of the declared law, with the fixed donor that both rules resample."""
    donor: np.ndarray
    donor_seed: int


def donor_rows(seed, width):
    """(DONOR_DAYS, width) read-only latent rows centred by column, in a namespace apart from every P0 stream."""
    rng = np.random.default_rng(np.random.SeedSequence([seed, DONOR_NAMESPACE], spawn_key=(width,)))
    rows, _ = latent_rows(GARCH_T7, DONOR_DAYS, width, rng)
    return read_only(rows - rows.mean(axis=0))


def make_world(seed, width, donor_seed=DONOR_SEED):
    """DonorWorld of one root seed; changing either seed leaves the panel of the other unchanged."""
    base = make_worlds(seed, width)[GARCH_T7]
    return DonorWorld(seed, width, base.population, base.fit, GARCH_T7, donor_rows(donor_seed, width), donor_seed)


def declared_cells(width=K20):
    """{scenario: cell}: the strong residual target, clean and with the random-quarter x2 step."""
    cells = strong_cells(width)
    return MappingProxyType({scenario: cells[scenario] for scenario in (CONTROL, RAW_FIXED)})


def resample(donor, rule, days, rng):
    """(days, K) whole donor rows: the M2 circular blocks of BLOCK_DAYS days, or independent uniform rows."""
    if rule == BLOCK:
        return block_resample(donor, days, rng)
    if rule != IID:
        raise ValueError(f"undeclared resampling rule {rule}")
    return donor[rng.integers(len(donor), size=days)]


def latent_paths(world, rule, role, bases):
    """(B, LENGTH, K) read-only resampled rows keyed by seed, width, role and base; FIT may not read the donor."""
    if role not in MONITORED:
        raise ValueError(f"role {role} may not resample the donor")
    key = (world.seed, world.width, role, "NOISE")
    return read_only(np.stack([resample(world.donor, rule, LENGTH, generator(*key, base)) for base in bases]))


def batches(n, size):
    """Consecutive base ranges of at most size bases that cover 0..n-1 once."""
    return [range(start, min(start + size, n)) for start in range(0, n, size)]


def null_cohort(world, rule, operators, cells, role, n, reduce, ledger):
    """{(stratum, arm): reduce(arm, path), bases last}; both strata share the resampled rows of every base."""
    parts = {}
    for bases in batches(n, BATCH_PATHS):
        latent = latent_paths(world, rule, role, bases)
        for stratum, scenario in NULL_CELLS.items():
            observed, _ = realize(world, cells[scenario], role, bases, latent)
            for arm, path in score(operators, observed, role, ledger).items():
                parts.setdefault((stratum, arm), []).append(reduce(arm, path))
    return joined(parts)


def alt_cohort(world, rule, operators, cells, n, cuts, ledger):
    """{(scenario, arm): hit days (alphas, 2 signs, n)}; scenarios and signs share rows, supports and targets."""
    hits = {}
    for bases in batches(n, BATCH_PATHS // 2):
        latent = latent_paths(world, rule, "ALT", bases)
        for scenario, cell in cells.items():
            observed, _ = realize(world, cell, "ALT", bases, latent)
            for arm, path in score(operators, observed, "ALT", ledger).items():
                hits.setdefault((scenario, arm), []).append(hit_days(cuts, arm, path).reshape(-1, 2, len(bases)))
    return joined(hits)


def digest(rows):
    """SHA-256 of the float64 bytes of one panel."""
    return hashlib.sha256(rows.tobytes()).hexdigest()


def source_rows(world):
    """Identity and covariance error of the donor and of the FIT panel, which are separate draws of one law."""
    fit, sigma = world.fit, world.population.sigma
    panels = (
        ("DONOR", world.donor_seed, DONOR_NAMESPACE, world.donor, world.population.returns(world.donor),
         "RESAMPLED BY CAL, HOLD AND ALT"),
        ("FIT", world.seed, NAMESPACE, fit.rows, fit.rows * fit.scale, "FROZEN CENTER, SCALES AND OPERATORS"))
    return [dict(
        source=name, law=CONVENTIONS[GARCH_T7], seed=seed, namespace=namespace, n_days=len(rows), sha256=digest(rows),
        use=use, covariance_reference="POPULATION_SIGMA",
        covariance_relative_error=float(np.linalg.norm(np.cov(raw, rowvar=False) - sigma) / np.linalg.norm(sigma)))
        for name, seed, namespace, rows, raw, use in panels]


def day_statistics(rows):
    """{statistic: (days,)} same-day cross-sectional summaries of rows (..., K), all days pooled."""
    center, sd = rows.mean(axis=-1, keepdims=True), rows.std(axis=-1, keepdims=True)
    table = dict(MEAN=center[..., 0], SD=sd[..., 0], KURTOSIS=np.mean(((rows - center) / sd) ** 4, axis=-1),
                 MAX_ABS=np.abs(rows).max(axis=-1))
    return {name: values.ravel() for name, values in table.items()}


def cross_section_rows(world, latent):
    """Quantiles over days of each same-day raw-return statistic, beside those of the donor days."""
    own, donor = (day_statistics(world.population.returns(rows)) for rows in (latent, world.donor))
    return [dict(
        statistic=name, space="RAW_RETURNS", n_base=len(latent), n_days=len(values), donor_days=len(donor[name]),
        **{f"{prefix}q{round(100 * q):02d}": float(np.quantile(sample, q))
           for prefix, sample in (("", values), ("donor_", donor[name])) for q in QUANTILES})
        for name, values in own.items()]


def square_products(rows, donor, lag):
    """(B,) mean lag product of squared rows, centred and scaled per coordinate by the donor moments."""
    square = donor ** 2
    excess = (rows ** 2 - square.mean(axis=0)) / square.std(axis=0)
    return np.mean(excess[:, lag:] * excess[:, :-lag], axis=(1, 2))


def donor_dependence(donor, lag):
    """Circular lag autocorrelation of the squared donor rows, averaged over coordinates."""
    return float(square_products(np.concatenate([donor, donor[:lag]])[None], donor, lag)[0])


def same_block_share(block, lag):
    """Share of day pairs at one lag, within an epoch, whose two days come from the same block."""
    index = np.arange(LENGTH) // block
    return float(np.mean(index[lag:] == index[:-lag]))


def square_dependence_rows(world, rule, latent):
    """Squared-return autocorrelation of one rule per space and lag, beside its exact expectation given the donor."""
    rows, returns = [], world.population.returns
    spaces = {"RAW_RETURNS": (returns(latent), returns(world.donor)), "LATENT": (latent, world.donor)}
    for (space, (paths, donor)), lag in product(spaces.items(), LAGS):
        share, reference = same_block_share(BLOCKS[rule], lag), donor_dependence(donor, lag)
        rows.append(dict(
            space=space, lag=lag, donor_autocorrelation=reference, same_block_share=share,
            expected_given_donor=share * reference, n_base=len(paths),
            **mean_interval(square_products(paths, donor, lag))))
    return rows


def paired_rows(cuts, hits, risk):
    """Per-base dynamic-minus-static differences under one rule, signs averaged first, beside both HOLD risks."""
    null, rows = {(row["arm"], row["nominal_alpha"], row["stratum"]): row["risk"] for row in risk}, []
    for scenario, (m, record) in product((CONTROL, RAW_FIXED), enumerate(cuts[RETAINED[0]])):
        alpha, stratum = record["nominal_alpha"], SCENARIOS[scenario]
        risks = {f"{arm.lower()}_hold_risk": null[arm, alpha, stratum] for arm in RETAINED}
        rows += [dict(
            scenario=scenario, null_stratum=stratum, contrast=NORMALIZER, nominal_alpha=alpha,
            attainable=record["attainable"], outcome=outcome, n_base=len(values), **mean_interval(values), **risks,
            comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY")
            for outcome, values in effects(hits, scenario, m)[NORMALIZER].items()]
    return rows


def resampling_rows(cuts, hits):
    """Per-base block-minus-iid differences of each arm and of the normalizer effect on one donor."""
    rows = []
    for scenario, (m, record) in product((CONTROL, RAW_FIXED), enumerate(cuts[BLOCK][RETAINED[0]])):
        block, iid = (effects(hits[rule], scenario, m) for rule in (BLOCK, IID))
        rows += [dict(
            donor=DONOR_LAW, contrast=CONTRAST, scenario=scenario, effect=effect,
            nominal_alpha=record["nominal_alpha"], attainable=record["attainable"], outcome=outcome,
            n_base=len(values), **mean_interval(values - iid[effect][outcome]), **CONDITIONAL,
            comparison="SAME_DONOR_FIT_SUPPORTS_AND_RAW_SHIFT_CUTOFFS_AND_RISKS_DIFFER", status="EXPLORATORY")
            for effect, group in block.items() for outcome, values in group.items()]
    return rows


def tag(rule, rows, **columns):
    """Rows of one rule with the donor and its frozen block length; Gaussian KL columns are named references."""
    return [dict(
        donor=DONOR_LAW, resampling=rule, block_length=BLOCKS[rule],
        **{RENAMED.get(name, name): value for name, value in row.items()}, **columns) for row in rows]


def run_panel(world, cells, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) per aggregate table; CALIBRATION covers both rules before any HOLD or ALT draw."""
    operators, ledgers = fit_operators(world.fit), {rule: [] for rule in BLOCKS}

    def export(table, rows_of, **columns):
        save(table, [row for rule in BLOCKS for row in tag(rule, rows_of(rule), **columns)])

    save("SOURCES", source_rows(world))
    latent = {rule: latent_paths(world, rule, "CAL", range(n_cal)) for rule in BLOCKS}
    export("CROSS_SECTION", lambda rule: cross_section_rows(world, latent[rule]))
    export("SQUARE_DEPENDENCE", lambda rule: square_dependence_rows(world, rule, latent[rule]),
           inference="CONDITIONAL_ON_ONE_DONOR")
    cal = {rule: null_cohort(world, rule, operators, cells, "CAL", n_cal, lambda arm, path: path_maxima(path),
                             ledgers[rule]) for rule in BLOCKS}
    cuts = MappingProxyType({rule: MappingProxyType({
        arm: calibrate({stratum: maxima[stratum, arm] for stratum in NULL_CELLS}) for arm in RETAINED})
        for rule, maxima in cal.items()})
    export("CALIBRATION", lambda rule: calibration_rows(cuts[rule], cal[rule]))
    hold = {rule: null_cohort(world, rule, operators, cells, "HOLD", n_hold, partial(hit_days, cuts[rule]),
                              ledgers[rule]) for rule in BLOCKS}
    risk = {rule: hold_rows(cuts[rule], hold[rule]) for rule in BLOCKS}
    export("HOLD", lambda rule: risk[rule], **CONDITIONAL)
    hits = {rule: alt_cohort(world, rule, operators, cells, n_alt, cuts[rule], ledgers[rule]) for rule in BLOCKS}
    export("OUTCOMES", lambda rule: outcome_rows(cells, cuts[rule], hits[rule], risk[rule]),
           j_meaning=MEANING[GARCH_T7], j_covariance="POPULATION_SIGMA_NOT_DONOR_COVARIANCE", **CONDITIONAL)
    export("PAIRED", lambda rule: paired_rows(cuts[rule], hits[rule], risk[rule]), **CONDITIONAL)
    save("RESAMPLING", resampling_rows(cuts, hits))
    export("COST", lambda rule: cost_rows(ledgers[rule]))


def design_record(world, cells, sizes):
    """JSON-ready plan of one run, written before any score: the P0 record plus donor, FIT, rules and limits."""
    base = describe(world.seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DAY_P5_DONOR_TRANSPORT", status="EXPLORATORY_PILOT", initial=cells[RAW_FIXED].name,
        sizes=dict(sizes), size_profile="PILOT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        numpy=np.__version__, arms={arm: labels(arm) for arm in RETAINED},
        data=dict(
            base["data"], noise="WHOLE ROWS OF ONE SYNTHETIC DONOR", law=CONVENTIONS[GARCH_T7],
            garch=DYNAMICS[GARCH_T7], order="RESAMPLED ROWS FIRST, THEN D, THEN THE SHIFT"),
        donor=dict(
            name=DONOR_LAW, seed=world.donor_seed, namespace=DONOR_NAMESPACE, days=len(world.donor),
            width=world.width, sha256=digest(world.donor), center="OWN COLUMN MEANS", scale="NOT RESCALED",
            draws=1, inputs="ITS OWN SEED ONLY; NO FIT, CAL, HOLD, ALT OR NATIVE ROW"),
        fit=dict(
            base["fit"], seed=world.seed, role="FIT", sha256=digest(world.fit.rows), draws=1,
            inputs="A SEPARATE DRAW OF THE DECLARED GARCH-T7 LAW; NEVER THE DONOR; COMMON TO BOTH RULES"),
        resampling=dict(
            block_lengths=dict(BLOCKS), blocks_per_path={rule: -(-LENGTH // block) for rule, block in BLOCKS.items()},
            frozen="DECLARED CONSTANTS, NEVER CHOSEN FROM CAL, HOLD OR ALT",
            unit="WHOLE K-VECTOR OF ONE DONOR DAY; CIRCULAR BLOCKS, LAST BLOCK TRUNCATED",
            pairing="RULES SHARE SUPPORTS, TARGETS AND ONE INDEX STREAM PER BASE; ROWS ARE NOT MATCHED BY DAY"),
        j=dict(
            meaning=MEANING[GARCH_T7], covariance="POPULATION SIGMA, NOT THE DONOR COVARIANCE OR D SIGMA D",
            use="SETS THE RAW SHIFT ONLY; NO DONOR OR GARCH PATH KL IS COMPUTED"),
        contrasts=dict(
            within_rule=NORMALIZER, between_rules=CONTRAST,
            reading="BOTH RULES HAVE THE SAME ROW LAW GIVEN THE DONOR; CUTOFFS AND ATTAINED RISKS DIFFER"),
        symmetry="NOT CLAIMED; THE DONOR ROW LAW AND THE CALIBRATION ARE EMPIRICAL",
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        normalizer=dict(window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, state="STRICTLY EARLIER ROWS, FIT-PADDED"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False),
        calibration=dict(
            base["calibration"], strata=tuple(NULL_CELLS), scope="ONE COMPOSITE CUTOFF PER RULE AND ARM",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT EVIDENCE OF CONTROL"),
        uncertainty=dict(
            CONDITIONAL, unit="INDEPENDENT KEYED BASE GIVEN THE DONOR, AFTER AVERAGING BOTH SIGNS",
            hold="WILSON 95 PER STRATUM", alt="NORMAL 95 OVER BASES",
            excluded="BETWEEN-DONOR, BETWEEN-FIT AND CUTOFF VARIABILITY"),
        diagnostics=dict(
            rows="ALL CLEAN CAL BASES", lags=LAGS, quantiles=QUANTILES, use="DESCRIPTIVE; SELECTS NOTHING",
            square_dependence="CENTRED AND SCALED BY DONOR MOMENTS, SO ITS EXPECTATION GIVEN THE DONOR IS EXACT"),
        blas_threads="ONE, REQUESTED BY ENVIRONMENT BEFORE NUMPY LOADS",
        not_run=("K97", "WEAK_J", "EQUAL_J", "OTHER_NUISANCES", "G1_ARMS", "OTHER_BLOCK_LENGTHS", "MORE_DONORS",
                 "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day synthetic donor transport panel at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1 or sizes["n_alt"] < 2:
        parser.error("need a new output directory, a non-negative seed, positive counts and at least two ALT bases")
    args.output.mkdir(parents=True)
    world, cells = make_world(args.seed, K20), declared_cells()
    metadata = json.dumps(design_record(world, cells, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_panel(world, cells, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""December 26 IA I16: R1 arms under a changed factor rank and a changed eigengap in three fresh K20 worlds."""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.dec26_ia_i01 import DIAGONAL, DIAGONAL_RULE, SELECTED_ARMS, score_arms
from experiments.dec26_ia_i01 import labels as arm_labels
from experiments.ia_day_attenuation import UNMATCHED, interval_columns
from experiments.ia_day_design import ALPHAS, K20, Source, generator, root_seed
from experiments.ia_day_factor_rank import (
    DESIGNS, J, cohort_seed, fitted_spectrum, make_sources, select_rank, shifts, spectrum)
from experiments.ia_day_precondition import Operators, fit_operators
from experiments.ia_day_precondition_run import CUT
from experiments.ia_day_score_risk import batch_size
from experiments.ia_day_variance_score import FORMULA, VARIANCE, outcomes
from experiments.pca_ia_continuous import quiet_risk, strict_cutoff
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, day_counts, path_maxima)
from experiments.pca_info_direction_transfer import FIT_DAYS, SUPPORT, deliver, first_hits
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import gaussian_latent
from jepadrift.stats.intervals import wilson

SEED, DENSE_NAMESPACE, WORLDS = 2026122616, 0x493136, (0, 1, 2)
SIZES = MappingProxyType(dict(n_cal=256, n_hold=512, n_alt=128))
SCORED = ("RANK1_SEPARATED", "RANK3_SEPARATED", "RANK3_WEAK")
DESIGN_PAIRS = MappingProxyType({
    "RANK_AT_SEPARATED_GAP": ("RANK3_SEPARATED", "RANK1_SEPARATED"),
    "GAP_AT_RANK_3": ("RANK3_WEAK", "RANK3_SEPARATED")})
TARGETS = MappingProxyType({
    "MARKET": "ALL GENERATED FACTOR AXES, EQUAL WHITENED LOADINGS, KEYED SIGNS; C2 MARKET RULE",
    "SPARSE": f"{SUPPORT} KEYED TRAILING AXES, EQUAL WHITENED LOADINGS, KEYED SIGNS; C2 RESIDUAL RULE",
    "DENSE": "EVERY TRAILING AXIS, EQUAL WHITENED LOADINGS, KEYED SIGNS; NO LEADING AXIS"})
PRIMARY, CONTRAST = ("CAPPED_LOSS", "USEFUL_RECALL"), (VARIANCE, DIAGONAL)
BACKGROUND, STRATUM, ORIGIN = "GAUSSIAN", "CLEAN", "SYNTHETIC_ONLY"


@dataclass(frozen=True)
class Panel:
    """One design of one world: its seed, its C2 source and the operators fitted on its own FIT panel."""
    world: int
    seed: int
    design: str
    source: Source
    operators: Operators


def world_seed(seed, world):
    """128-bit seed of one world, spawned from the study seed."""
    words = np.random.SeedSequence(seed, spawn_key=(world,)).generate_state(4)
    return int.from_bytes(words.astype("<u4").tobytes(), "little")


def seed_label(seed):
    """Hexadecimal text of a 128-bit seed, which a CSV reader cannot round to a float."""
    return f"0x{seed:032x}"


def make_panels(seed):
    """The scored designs of every world; designs of one world share its frame and latent FIT rows."""
    panels = []
    for world in WORLDS:
        own = world_seed(seed, world)
        sources = make_sources(own)
        panels += [Panel(world, own, name, sources[name], fit_operators(sources[name].fit)) for name in SCORED]
    return panels


def raw_noise(source, role, bases):
    """(B, LENGTH, K) raw CLEAN rows of keyed bases; designs of one world share the latent rows."""
    key = source.seed, source.width, role, "NOISE"
    latent = np.stack([gaussian_latent(LENGTH, source.width, generator(*key, base)) for base in bases])
    return source.population.returns(latent)


def dense_signs(seed, width, base):
    """(width,) independent signs of one ALT base in the DENSE namespace of one world seed."""
    sequence = np.random.SeedSequence([seed, DENSE_NAMESPACE], spawn_key=(base,))
    return np.random.default_rng(sequence).choice((-1.0, 1.0), width)


def target_shifts(panel, bases):
    """{target: (B, K) raw shifts of full Gaussian J}; the generated rank sets supports and reaches no score."""
    source, (rank, _) = panel.source, DESIGNS[panel.design]
    existing = shifts(source, rank, bases)
    loading = np.stack([dense_signs(panel.seed, source.width, base) for base in bases])
    loading[:, :rank] = 0.0
    dense = math.sqrt(2.0 * J) * source.population.returns(loading / math.sqrt(source.width - rank))
    return dict(MARKET=existing["MARKET"], SPARSE=existing["RESIDUAL"], DENSE=dense)


def score(panel, raw, role):
    """{arm: (paths, LENGTH) path} of the unchanged R1 arms from raw rows and the frozen FIT only."""
    return score_arms(panel.operators, raw, None, role, [], diagonal=True, oracle=False)[0]


def batches(role, n):
    """Yield bounded ranges of the n bases of one role."""
    size = batch_size(role)
    for start in range(0, n, size):
        yield range(start, min(start + size, n))


def null_cohort(panel, role, n, reduce):
    """{arm: reduce(arm, path), bases last} over CLEAN batches; no path is retained."""
    parts = {}
    for bases in batches(role, n):
        for arm, path in score(panel, raw_noise(panel.source, role, bases), role).items():
            parts.setdefault(arm, []).append(reduce(arm, path))
    return {arm: np.concatenate(values, axis=-1) for arm, values in parts.items()}


def alt_cohort(panel, n, cuts):
    """{(target, arm): first-hit days (alphas, 2 signs, n)}; targets and signs share the noise of each base."""
    parts = {}
    for bases in batches("ALT", n):
        noise = np.concatenate([raw_noise(panel.source, "ALT", bases)] * 2)
        for target, shift in target_shifts(panel, bases).items():
            raw = deliver(noise, STRATUM, np.concatenate([shift, -shift]))
            for arm, path in score(panel, raw, "ALT").items():
                days = first_hits(path, cuts[arm]).reshape(len(cuts[arm]), 2, -1)
                parts.setdefault((target, arm), []).append(days)
    return {key: np.concatenate(values, axis=-1) for key, values in parts.items()}


def cut_records(maxima):
    """One record per nominal alpha: strict CAL cutoff, its rank and the CAL maxima strictly above it."""
    records = []
    for alpha in ALPHAS:
        cutoff, rank = strict_cutoff(maxima, alpha)
        events, n = quiet_risk(maxima, cutoff)
        records.append(dict(
            nominal_alpha=alpha, cutoff=cutoff, attainable=rank <= n, rank_k=rank, n_cal=n, cal_events=events))
    return tuple(records)


def labels(panel):
    """Identity columns of one world and design."""
    rank, gap = DESIGNS[panel.design]
    return dict(
        world=panel.world, world_seed=seed_label(panel.seed), design=panel.design, population_rank=rank,
        population_gap=gap, background=BACKGROUND, stratum=STRATUM, source=ORIGIN)


def spectrum_row(panel):
    """Offline population boundary ratios beside the descriptive FIT-only rank and ratios of one design."""
    population = panel.source.population
    unit = np.sqrt(np.diag(population.sigma))
    canonical = np.linalg.eigvalsh(population.sigma / np.outer(unit, unit))[::-1]
    fit_rank, fitted = select_rank(fitted_spectrum(panel.operators))
    ratios = dict(
        population_ratio=select_rank(population.values)[1], population_canonical_ratio=select_rank(canonical)[1],
        fit_ratio=fitted)
    return dict(
        **labels(panel), **{f"{name}_rank{rank}": value for name, group in ratios.items()
                            for rank, value in group.items()},
        fit_rank=fit_rank, fit_days=len(panel.operators.fit.rows), fit_rank_use="DESCRIPTIVE_ONLY")


def calibration_rows(panel, cuts):
    """One CAL row per arm and alpha of one design."""
    return [dict(**labels(panel), arm=arm, **record) for arm, records in cuts.items() for record in records]


def hold_rows(panel, cuts, hold):
    """One HOLD row per arm and alpha: attained epoch risk, Wilson bounds and first-hit classes."""
    rows = []
    for arm, records in cuts.items():
        for record, days in zip(records, hold[arm]):
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            rows.append(dict(
                **labels(panel), arm=arm, **{name: record[name] for name in CUT}, n_hold=n, events=events,
                risk=events / n, wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(days)[0])))
    return rows


def attained(risk):
    """{(arm, alpha): HOLD row} of one design."""
    return {(row["arm"], row["nominal_alpha"]): row for row in risk}


def outcome_rows(panel, cuts, hits, risk):
    """One ALT row per target, arm and alpha beside its HOLD risk; intervals are over bases, signs averaged first."""
    null, rows = attained(risk), []
    for (target, arm), blocks in hits.items():
        for record, days in zip(cuts[arm], blocks):
            held = null[arm, record["nominal_alpha"]]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **labels(panel), target=target, full_j=J, arm=arm, **{name: record[name] for name in CUT},
                hold_risk=held["risk"], hold_wilson_lower=held["wilson_lower"],
                hold_wilson_upper=held["wilson_upper"], n_base=days.shape[1], n_paths=days.size,
                **day_counts(category),
                **interval_columns({name.lower(): values for name, values in outcomes(days).items()}),
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(panel, cuts, hits, risk):
    """Per-base shrunk-full minus diagonal differences per target and alpha, with both attained HOLD risks."""
    null, rows, (arm, reference) = attained(risk), [], CONTRAST
    for target, (m, record) in product(TARGETS, enumerate(cuts[arm])):
        alpha = record["nominal_alpha"]
        own, other = (outcomes(hits[target, name][m]) for name in CONTRAST)
        rows += [dict(
            **labels(panel), target=target, arm=arm, reference_arm=reference, nominal_alpha=alpha,
            attainable=record["attainable"], outcome=outcome, n_base=len(own[outcome]),
            **mean_interval(own[outcome] - other[outcome]), arm_hold_risk=null[arm, alpha]["risk"],
            reference_hold_risk=null[reference, alpha]["risk"], comparison=UNMATCHED, status="EXPLORATORY")
            for outcome in PRIMARY]
    return rows


def run_study(seed, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) as tables complete: cutoffs before any HOLD draw and HOLD risk before any ALT draw."""
    panels = make_panels(seed)
    save("SPECTRUM", [spectrum_row(panel) for panel in panels])
    cuts = []
    for panel in panels:
        cal = null_cohort(panel, "CAL", n_cal, lambda arm, path: path_maxima(path))
        cuts.append({arm: cut_records(maxima) for arm, maxima in cal.items()})
    save("CALIBRATION", [row for panel, own in zip(panels, cuts) for row in calibration_rows(panel, own)])
    risk = []
    for panel, own in zip(panels, cuts):
        hold = null_cohort(panel, "HOLD", n_hold, lambda arm, path: first_hits(path, own[arm]))
        risk.append(hold_rows(panel, own, hold))
    save("HOLD", [row for rows in risk for row in rows])
    tables = dict(OUTCOMES=[], PAIRED=[])
    for panel, own, held in zip(panels, cuts, risk):
        hits = alt_cohort(panel, n_alt, own)
        tables["OUTCOMES"] += outcome_rows(panel, own, hits, held)
        tables["PAIRED"] += paired_rows(panel, own, hits, held)
    for name, rows in tables.items():
        save(name, rows)


def design_record(seed, sizes):
    """JSON-ready plan of one run, written before any path is drawn."""
    seeds = {world: world_seed(seed, world) for world in WORLDS}
    return dict(
        stage="IA_DEC26_I16_RANK_EIGENGAP_PILOT", status="EXPLORATORY", seed=seed, width=K20, sizes=dict(sizes),
        size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS, numpy=np.__version__,
        worlds=[dict(
            world=world, seed=seed_label(own),
            role_roots={role: seed_label(root_seed(cohort_seed(own), K20, role, "NOISE"))
                        for role in ("FRAME", "FIT", "CAL", "HOLD", "ALT")}) for world, own in seeds.items()],
        world_key="SEEDSEQUENCE(SEED, SPAWN_KEY=(WORLD,)), FOUR LITTLE-ENDIAN 32-BIT WORDS; THEN THE C2 KEYS",
        data=dict(
            source=ORIGIN, background=BACKGROUND, stratum=STRATUM, covariance_change="NONE IN THE NULL OR UNDER ALT"),
        designs={name: dict(
            population_rank=DESIGNS[name][0], population_gap=DESIGNS[name][1],
            eigenvalues=spectrum(*DESIGNS[name], K20).tolist()) for name in SCORED},
        design_pairs={name: " VS ".join(pair) for name, pair in DESIGN_PAIRS.items()},
        gaps="WEAK FACTORS ARE SMALL AS WELL AS CLOSE TO THE RESIDUAL, SO STRENGTH AND GAP FALL TOGETHER",
        pairing="DESIGNS, TARGETS, SIGNS AND ARMS OF ONE WORLD SHARE LATENT ROWS; WORLDS SHARE NOTHING",
        fit=dict(days=FIT_DAYS, draws="ONE CLEAN FIT PER WORLD AND DESIGN", rank="DESCRIPTIVE; NO ARM READS IT"),
        formula=dict({name: rule for name, rule in FORMULA.items() if name != "oracle"}, diagonal=DIAGONAL_RULE),
        arms={arm: arm_labels(arm) for arm in SELECTED_ARMS}, contrast=" MINUS ".join(CONTRAST), primary=PRIMARY,
        targets=dict(
            TARGETS, full_j=J, strength="0.5 D' SIGMA^-1 D = J FOR EVERY TARGET, BASE AND DESIGN",
            signs="PLUS AND MINUS SHARE ONE ALT BASE", dense_namespace=DENSE_NAMESPACE,
            dense_key="SEEDSEQUENCE([WORLD SEED, DENSE NAMESPACE], SPAWN_KEY=(BASE,))"),
        clock=dict(
            length=LENGTH, score_start=SCORE_START, onset=ONSET, useful_last=USEFUL_LAST, loss_cap=LOSS_CAP,
            hit="FIRST_STRICT_GT", onset_reset=False),
        calibration=dict(
            alphas=ALPHAS, rule="STRICT CUTOFF OF CAL EPOCH MAXIMA PER WORLD, DESIGN AND ARM",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS", hold="WILSON 95, POINTWISE", alt="NORMAL 95 OVER BASES",
            paired="NORMAL 95 OVER BASES AT A COMMON NOMINAL ALPHA, NOT MATCHED RISK",
            scope="CONDITIONAL ON THE FRAME, FIT AND CUTOFFS OF ONE WORLD; NO POOLING, NO MULTIPLICITY CORRECTION"),
        selection="NONE; ONLY CAL SETS CUTOFFS, AND HOLD AND ALT SET NOTHING")


def main(argv=None):
    """Command-line entry point: write the plan, then the five aggregate tables, to a new or empty directory."""
    parser = argparse.ArgumentParser(description="IA I16 factor-rank and eigengap pilot of the R1 arms at K20.")
    parser.add_argument("--out-root", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes, root = {name: getattr(args, name) for name in SIZES}, args.out_root
    if args.seed < 0 or min(sizes.values()) < 2:
        parser.error("need seed >= 0 and at least two bases per role")
    if root.exists() and (not root.is_dir() or any(root.iterdir())):
        parser.error("--out-root must be a new or empty directory")
    root.mkdir(parents=True, exist_ok=True)
    metadata = json.dumps(design_record(args.seed, sizes), indent=2, sort_keys=True)
    (root / "DESIGN.json").write_text(metadata + "\n", encoding="utf-8")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), root / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_study(args.seed, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

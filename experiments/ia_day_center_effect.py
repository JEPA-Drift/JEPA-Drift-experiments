"""IA-day P7: a FIT centre taken before the RMS against one refitted on RMS-normalized rows, at two FIT lengths.

Operator: DYNAMIC_G0 of P1, that is v = (x - m0) / d0 over its past RMS R_t, then the map G0 of the static FIT rows v.
Arms: PRE_RMS_FIT_CENTER stops there; POST_RMS_FIT_CENTER also subtracts c1, the FIT mean of v / R, before G0;
POPULATION_CENTER replaces m0 by the true mean in the numerator only and is a privileged offline diagnostic.
Shared: at one FIT length the arms have the same d0, R_t, G0 and LR-JS bank, so only the reference differs.
Lengths: the short FIT is the prefix of the long one, so a length contrast also moves m0, d0, G0 and the RMS start.
Replay: as in P1, its first divisors are padded with whole-FIT mean squares and read no monitored day.
Order: the FIT tables, CAL cutoffs and HOLD risk are each written before the next role is drawn.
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
from experiments.ia_day_attenuation import SIZES, UNMATCHED, batches, declared_strata
from experiments.ia_day_design import K20, CanonicalFit, apply_method, describe, generator, make_source, read_only
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import Operators, fit_operators
from experiments.ia_day_precondition_run import CUT, NULL_CELLS, TRUTH_ACCESS, calibrate
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LR_FAMILIES, ONSET, WINDOWS, base_outcomes, cost_rows, day_counts, path_maxima, timed)
from experiments.pca_info_direction_transfer import FIT_DAYS, first_hits, retained_kl
from experiments.pca_scale_invariant import RMS_WINDOW
from experiments.pca_scale_invariant_run import KERNELS, RMS_FLOOR
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import gaussian_latent
from jepadrift.stats.intervals import wilson

SEED, FIT_LENGTHS = 2026123107, (512, FIT_DAYS)
OPERATOR, GEOMETRY = "DYNAMIC_G0", "G0"
RAW_ARM, POST_ARM, ORACLE_ARM = "PRE_RMS_FIT_CENTER", "POST_RMS_FIT_CENTER", "POPULATION_CENTER"
ARMS = MappingProxyType({
    RAW_ARM: ("FIT_MEAN_M0_OF_RAW_ROWS", "OBSERVED_ROWS_AND_FIT"),
    POST_ARM: ("M0_THEN_FIT_MEAN_C1_OF_RMS_NORMALIZED_ROWS", "OBSERVED_ROWS_AND_FIT"),
    ORACLE_ARM: ("TRUE_MEAN_OVER_THE_RMS_STATE_ABOUT_M0", "READS_THE_POPULATION_MEAN")})
EDGES = MappingProxyType({
    "POST_MINUS_PRE": (POST_ARM, RAW_ARM), "PRE_MINUS_POPULATION": (RAW_ARM, ORACLE_ARM),
    "POST_MINUS_POPULATION": (POST_ARM, ORACLE_ARM)})


def make_sources(seed, width=K20):
    """{FIT days: Source} on one population; each FIT is a prefix of the same clean draw, standardized by itself."""
    full = make_source(seed, width)
    panel = full.population.returns(gaussian_latent(FIT_DAYS, width, generator(seed, width, "FIT", "NOISE")))
    sources = {}
    for days in FIT_LENGTHS:
        center, scale = panel[:days].mean(axis=0), panel[:days].std(axis=0)
        fit = CanonicalFit(*map(read_only, ((panel[:days] - center) / scale, center, scale)))
        sources[days] = replace(full, fit=fit)
    return sources


@dataclass(frozen=True)
class Pipeline:
    """The P1 operators of one FIT, its transformed-row mean c1 and the true raw mean, which ORACLE_ARM alone reads.

    post_center is the (K,) mean c1 of the FIT rows after their causal RMS, in canonical units over that RMS.
    """
    operators: Operators
    post_center: np.ndarray
    population_center: np.ndarray

    def transform(self, arm, rows):
        """(arm rows, divisors), both (B, H, K), of canonical rows; no reference depends on these rows."""
        values, divisors = self.operators.transform(OPERATOR, rows)
        whitener, fit = self.operators.fitted[GEOMETRY].whitener, self.operators.fit
        if arm == POST_ARM:
            values = values - whitener @ self.post_center
        elif arm == ORACLE_ARM:
            values = values + ((fit.center - self.population_center) / fit.scale / divisors) @ whitener.T
        elif arm != RAW_ARM:
            raise ValueError(f"unknown arm {arm}")
        return values, divisors

    def path(self, arm, rows, fit):
        """(B, H) frozen RAW_LR_JS path of one arm; partial(path, arm) is a design method of (rows, fit)."""
        if fit is not self.operators.fit:
            raise ValueError("the pipeline was fitted on another FIT")
        return KERNELS["RAW_LR_JS"](self.transform(arm, rows)[0])


def make_pipeline(source):
    """Pipeline of one source: every fitted quantity comes from its FIT; the raw population mean is zero.

    The G0 fit does not carry c1, so c1 is the mean of the FIT rows over the divisors of the monitored operator.
    """
    operators, rows = fit_operators(source.fit), source.fit.rows
    replay = rows / operators.transform(OPERATOR, rows[None])[1][0]
    return Pipeline(operators, read_only(replay.mean(axis=0)), read_only(np.zeros(source.width)))


def labels(days, arm):
    """Identity columns of one FIT length and arm with its information access."""
    reference, access = ARMS[arm]
    return dict(fit_days=days, arm=arm, reference=reference, access=access, deployable=arm != ORACLE_ARM)


def center_rows(pipelines):
    """One row per FIT length, fitted mean and component; the three means live in different units."""
    rows = []
    for days, pipeline in pipelines.items():
        means = (
            ("M0_RAW_FIT_CENTER", "RAW_RETURN", "COORDINATE", pipeline.operators.fit.center),
            ("C1_POST_RMS_FIT_CENTER", "CANONICAL_OVER_PAST_RMS", "COORDINATE", pipeline.post_center),
            ("TRANSFORMED_FIT_ROW_MEAN", f"{GEOMETRY}_WHITENED", "FITTED_AXIS",
             pipeline.transform(RAW_ARM, pipeline.operators.fit.rows[None])[0][0].mean(axis=0)))
        rows += [dict(fit_days=days, operator=OPERATOR, quantity=quantity, unit=unit, index_kind=kind, index=i,
                      value=float(value))
                 for quantity, unit, kind, values in means for i, value in enumerate(values)]
    return rows


def fit_rows(sources, pipelines):
    """One row per FIT length and arm: G0 map facts, replay mean left by the arm and its reference error at R = 1.

    The error column reads the population: the daily Gaussian KL between the arm's raw reference and the true mean.
    """
    rows = []
    for days, pipeline in pipelines.items():
        fit, fitted = pipeline.operators.fit, pipeline.operators.fitted[GEOMETRY]
        references = {RAW_ARM: fit.center, POST_ARM: fit.center + fit.scale * pipeline.post_center,
                      ORACLE_ARM: pipeline.population_center}
        for arm, reference in references.items():
            left = pipeline.transform(arm, fit.rows[None])[0][0].mean(axis=0)
            error = (reference - pipeline.population_center)[:, None]
            rows.append(dict(
                **labels(days, arm), operator=OPERATOR, geometry=GEOMETRY, lw_shrinkage=float(fitted.shrinkage),
                fitted_condition=float(np.linalg.cond(fitted.whitener) ** 2),
                replay_mean_norm=float(np.linalg.norm(left)), replay_mean_max_abs=float(np.abs(left).max()),
                unit_rms_center_error_j=float(
                    retained_kl(np.eye(len(error)), sources[days].population.sigma, error)[0]),
                error_access=TRUTH_ACCESS))
    return rows


def score(days, pipeline, observed, role, ledger):
    """{arm: (paths, LENGTH) path} of every arm on the same observed rows."""
    paths = {}
    for arm in ARMS:
        with timed(ledger, observed.rows.shape[2], role, f"FIT{days}/{arm}", len(observed.rows)):
            paths[arm] = apply_method(partial(pipeline.path, arm), observed)
    return paths


def null_cohort(sources, pipelines, cells, role, n, reduce, ledger):
    """{(days, stratum, arm): reduce((days, arm), path), bases last}; lengths, strata and arms share every base."""
    parts = {}
    for days, source in sources.items():
        for stratum, observed, _ in batches(source, cells, role, n):
            for arm, path in score(days, pipelines[days], observed, role, ledger).items():
                parts.setdefault((days, stratum, arm), []).append(reduce((days, arm), path))
    return joined(parts)


def alt_cohort(sources, pipelines, cells, n, cuts, ledger):
    """({(days, stratum, arm): hit days (alphas, 2 signs, n)}, {(days, stratum): (n,) exact J from the onset})."""
    hits, energy = {}, {}
    for days, source in sources.items():
        for stratum, observed, truth in batches(source, cells, "ALT", n):
            energy.setdefault((days, stratum), []).append(truth.daily_j[:, ONSET - 1])
            for arm, path in score(days, pipelines[days], observed, "ALT", ledger).items():
                first = first_hits(path, cuts[days, arm]).reshape(len(cuts[days, arm]), 2, -1)
                hits.setdefault((days, stratum, arm), []).append(first)
    return joined(hits), joined(energy)


def calibration_rows(cuts, cal):
    """One CAL row per FIT length, arm and alpha with its stratum cutoffs and the exceedances of the binding one."""
    return [dict(**labels(*key), **record, **{
        f"cal_events_{stratum.lower()}": quiet_risk(cal[key[0], stratum, key[1]], record["cutoff"])[0]
        for stratum in NULL_CELLS}) for key, records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One HOLD row per FIT length, arm, alpha and stratum: attained epoch risk, Wilson bounds and hit classes."""
    rows = []
    for (days, arm), records in cuts.items():
        for m, record in enumerate(records):
            group = []
            for stratum in NULL_CELLS:
                first = hold[days, stratum, arm][m]
                events, n = int((first > 0).sum()), len(first)
                lower, upper = wilson(events, n)
                group.append(dict(
                    **labels(days, arm), stratum=stratum, **{name: record[name] for name in CUT}, n_hold=n,
                    events=events, risk=events / n, wilson_lower=lower, wilson_upper=upper,
                    **day_counts(endpoint(first)[0])))
            worst = max(row["risk"] for row in group)
            rows += [dict(row, max_stratum_risk=worst) for row in group]
    return rows


def held_risk(risk):
    """{(days, arm, alpha, stratum): HOLD row}."""
    return {(row["fit_days"], row["arm"], row["nominal_alpha"], row["stratum"]): row for row in risk}


def outcome_rows(cuts, hits, energy, risk):
    """One ALT row per FIT length, stratum, arm and alpha; intervals are over bases after averaging both signs."""
    null, rows = held_risk(risk), []
    for (days, stratum, arm), blocks in hits.items():
        for record, first in zip(cuts[days, arm], blocks):
            held = null[days, arm, record["nominal_alpha"], stratum]
            category, loss = endpoint(first)
            useful = category == "USEFUL"
            rows.append(dict(
                **labels(days, arm), stratum=stratum, **{name: record[name] for name in CUT},
                hold_risk=held["risk"], hold_wilson_lower=held["wilson_lower"],
                hold_wilson_upper=held["wilson_upper"], max_stratum_hold_risk=held["max_stratum_risk"],
                generator_j_mean=float(energy[days, stratum].mean()), n_base=first.shape[1], n_paths=first.size,
                **day_counts(category),
                **{f"{outcome.lower()}_{name}": value for outcome, values in base_outcomes(first).items()
                   for name, value in mean_interval(values).items()},
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def effects(hits, days, stratum, m):
    """{arm or edge: {outcome: (n,) values}} of one FIT length and alpha, signs averaged before any difference."""
    own = {arm: base_outcomes(hits[days, stratum, arm][m]) for arm in ARMS}
    return {**own, **{edge: {outcome: own[arm][outcome] - own[other][outcome] for outcome in own[arm]}
                      for edge, (arm, other) in EDGES.items()}}


def paired_rows(cuts, hits, risk):
    """(PAIRED, LENGTH_CONTRASTS) rows: arm edges at one FIT length, then every effect at the short minus long FIT."""
    null, (short, long), paired, contrasts = held_risk(risk), FIT_LENGTHS, [], []
    for stratum, (m, record) in product(NULL_CELLS, enumerate(cuts[short, RAW_ARM])):
        alpha, group = record["nominal_alpha"], {days: effects(hits, days, stratum, m) for days in FIT_LENGTHS}
        key = dict(stratum=stratum, nominal_alpha=alpha, attainable=record["attainable"])
        paired += [dict(
            fit_days=days, **key, edge=edge, arm=arm, reference_arm=other, outcome=outcome, n_base=len(values),
            **mean_interval(values), arm_hold_risk=null[days, arm, alpha, stratum]["risk"],
            reference_hold_risk=null[days, other, alpha, stratum]["risk"], privileged=other == ORACLE_ARM,
            comparison=UNMATCHED, status="EXPLORATORY")
            for days, (edge, (arm, other)) in product(FIT_LENGTHS, EDGES.items())
            for outcome, values in group[days][edge].items()]
        contrasts += [dict(
            **key, fit_days=short, reference_fit_days=long, effect=effect, outcome=outcome, n_base=len(values),
            **mean_interval(values - group[long][effect][outcome]),
            privileged=ORACLE_ARM in EDGES.get(effect, (effect,)), comparison=UNMATCHED, status="EXPLORATORY")
            for effect, own in group[short].items() for outcome, values in own.items()]
    return paired, contrasts


def run_study(sources, cells, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) as tables complete: FIT before CAL, CALIBRATION before HOLD and HOLD before ALT draws."""
    pipelines, ledger = {days: make_pipeline(source) for days, source in sources.items()}, []
    save("CENTERS", center_rows(pipelines))
    save("FIT", fit_rows(sources, pipelines))
    cal = null_cohort(sources, pipelines, cells, "CAL", n_cal, lambda key, path: path_maxima(path), ledger)
    cuts = MappingProxyType({
        (days, arm): calibrate({stratum: cal[days, stratum, arm] for stratum in NULL_CELLS})
        for days, arm in product(FIT_LENGTHS, ARMS)})
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold = null_cohort(
        sources, pipelines, cells, "HOLD", n_hold, lambda key, path: first_hits(path, cuts[key]), ledger)
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits, energy = alt_cohort(sources, pipelines, cells, n_alt, cuts, ledger)
    save("OUTCOMES", outcome_rows(cuts, hits, energy, risk))
    paired, contrasts = paired_rows(cuts, hits, risk)
    for name, rows in dict(PAIRED=paired, LENGTH_CONTRASTS=contrasts, COST=cost_rows(ledger)).items():
        save(name, rows)


def design_record(seed, cells, sizes):
    """JSON-ready plan of one run, written before any monitored path is drawn."""
    base = describe(seed, tuple(cells.values()))
    return dict(
        base, stage="IA_DAY_P7_NORMALIZED_CENTER", status="EXPLORATORY", initial=cells["QUARTER_X2"].name,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        numpy=np.__version__, arms={arm: dict(reference=reference, access=access, deployable=arm != ORACLE_ARM)
                                    for arm, (reference, access) in ARMS.items()},
        edges={edge: " MINUS ".join(pair) for edge, pair in EDGES.items()},
        fit=dict(base["fit"], days=FIT_LENGTHS, draws=1, nesting="THE SHORT FIT IS THE PREFIX OF THE LONG ONE",
                 updates=False, post_rms_center="C1 = FIT MEAN OF V / R, SUBTRACTED AFTER THE DIVISION, BEFORE G0"),
        operator=dict(
            arm=OPERATOR, window=RMS_WINDOW, mean_square_floor=RMS_FLOOR, state="STRICTLY EARLIER ROWS, FIT-PADDED",
            map="G0 OF THE STATIC CANONICAL FIT ROWS V; IT DOES NOT CARRY C1",
            shared="D0, RMS STATE, MAP AND BANK ARE THE SAME IN EVERY ARM OF ONE FIT LENGTH"),
        bank=dict(LR_FAMILIES["LR_JS"], windows=WINDOWS, score="MAX_OVER_WINDOWS_CALIBRATED_JOINTLY"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False),
        calibration=dict(
            base["calibration"], strata=tuple(NULL_CELLS), scope="ONE COMPOSITE CUTOFF PER FIT LENGTH, ARM AND ALPHA",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT EVIDENCE OF CONTROL"),
        uncertainty=dict(
            unit="INDEPENDENT KEYED BASE; SIGNS ARE AVERAGED; FIT LENGTHS, ARMS AND STRATA SHARE BASES",
            hold="WILSON 95 PER STRATUM", alt="NORMAL 95 OVER BASES",
            scope="CONDITIONAL ON ONE FRAME, ONE NESTED FIT DRAW AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        reading=dict(
            length="A LENGTH CONTRAST MOVES M0, D0, G0, C1 AND THE RMS START TOGETHER, NOT THE CENTRE ALONE",
            population="KNOWN MEAN, FITTED D0 AND G0, RMS STATE STILL ABOUT M0; OFFLINE DIAGNOSTIC ONLY",
            unit_rms_center_error_j="GAUSSIAN KL OF THE REFERENCE ERROR UNDER SIGMA WHEN EVERY DIVISOR IS ONE"),
        not_run=("K97", "WEAK_J", "EQUAL_J", "G1_MAP", "OTHER_NUISANCES", "SHRINKAGE_SWEEP", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then the aggregate tables, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day normalized-centre and FIT-length contrast at K20.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 1 or sizes["n_alt"] < 2:
        parser.error("need a new output directory, a non-negative seed, positive counts and at least two ALT bases")
    args.output.mkdir(parents=True)
    cells = declared_strata()
    metadata = json.dumps(design_record(args.seed, cells, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_study(make_sources(args.seed), cells, save, **sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

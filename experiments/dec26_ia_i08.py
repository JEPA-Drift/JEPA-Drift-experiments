"""IA-day I08: the E0 bounded factor about the true zero, a fitted centre and a predeclared biased centre.

Centres: every arm scores the same raw rows with the same FIT scale, whitening map and start bank; only the frozen
centre changes. The bias is BIAS_SD fitted SDs on the first raw coordinate, added to the same FIT mean.
Known centre: E0 applies, so the fixed-start product and the start mixture are test martingales with a Ville reading.
Other centres: a symmetric row is no longer symmetric about the centre, so E[F | past] = 1 is not available. The
threshold 1 / alpha is then an unqualified diagnostic. Page has an empirical reading only, at every centre.
Empirical: each centre and statistic has its own strict cutoff, the larger of its two null-stratum CAL cutoffs.
Order: DESIGN, CENTRES, CAL cutoffs, HOLD risk, then ALT. All readings are conditional on one FIT and its cutoffs.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from dataclasses import replace
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import endpoint, mean_interval
from experiments.ia_day_design import ALPHAS, K20, make_source, read_only
from experiments.ia_day_joint import null_cohort, strata_cells
from experiments.ia_day_precondition_run import NULL_CELLS, TRUTH_ACCESS
from experiments.pca_info_direction_run import base_outcomes, cost_rows, path_maxima
from experiments.pca_info_direction_transfer import fit_map, retained_kl
from jepadrift.pipelines import save_fair_csv

SEED, BIAS_SD = 2026122608, 0.5
SIZES = MappingProxyType(dict(n_cal=256, n_hold=512, n_alt=128))
CENTRES = KNOWN, ESTIMATED, BIASED = "KNOWN_ZERO", "FIT_MEAN", "FIT_MEAN_PLUS_HALF_SD"
CENTRE_CONTRASTS = ((ESTIMATED, KNOWN), (BIASED, KNOWN), (BIASED, ESTIMATED))
UNQUALIFIED = "UNQUALIFIED_INVERSE_ALPHA"
NO_GUARANTEE = "NO ANALYTIC GUARANTEE; SAME NUMERIC THRESHOLD 1 / ALPHA, DIAGNOSTIC ONLY"
CONDITIONING = "ONE_FRAME_ONE_FIT_AND_ITS_CAL_CUTOFFS"


def centre_offsets(seed):
    """{centre: (K20,) read-only centre in FIT SD units} from the one clean FIT panel, independent of all bases."""
    fit = make_source(e0.source_seed(seed), K20).fit
    mean = fit.center / fit.scale
    biased = mean.copy()
    biased[0] += BIAS_SD
    return MappingProxyType({KNOWN: read_only(np.zeros(K20)), ESTIMATED: read_only(mean), BIASED: read_only(biased)})


def centre_paths(whitener, offsets, observed, role, ledger):
    """{centre: {statistic: (paths, LENGTH) log path}} of the same rows, given about the known zero centre."""
    if observed.fit.center.any():
        raise ValueError("rows must be canonical about the known zero centre before another centre is subtracted")
    return {centre: e0.evidence_paths(whitener, replace(observed, rows=observed.rows - offset), role, ledger)
            for centre, offset in offsets.items()}


def of_centre(values, centre):
    """{(stratum, *key): values} of one centre from {(stratum, centre, *key): values}; base and sign axes are kept."""
    return {(stratum, *key): array for (stratum, name, *key), array in values.items() if name == centre}


def centre_readings(cuts, paths):
    """{(centre, statistic, E0 calibration): (alphas, paths) first days or -1} with the E0 hit rules."""
    return {(centre, *reading): days for centre, family in cuts.items()
            for reading, days in e0.readings(family, paths[centre]).items()}


def labels(centre, statistic, calibration):
    """Identity columns of one reading; only the known centre may carry e-process and Ville labels."""
    exact, inverse = centre == KNOWN and statistic in e0.E_PROCESSES, calibration == e0.VILLE
    own = dict(e0.labels(statistic, calibration), centre=centre, e_process=exact, analytic_validity=exact and inverse,
               conditioning=CONDITIONING)
    if statistic in e0.E_PROCESSES and not exact:
        own["kind"] = "SAME_FORMULA_WITHOUT_MARTINGALE_PROPERTY"
    if inverse and not exact:
        own.update(calibration=UNQUALIFIED, guarantee=NO_GUARANTEE)
    return own


def qualified(centre, row):
    """An E0 table row with the identity columns of its centre; a Ville bound is kept only where it is proved."""
    row = {"centre": centre, **row, **labels(centre, row["statistic"], row["calibration"])}
    if "ville_bound" in row and not row["analytic_validity"]:
        row["ville_bound"] = math.nan
    return row


def centre_rows(source, whitener, offsets):
    """One offline row per centre: its offset from the true zero and the Gaussian KL per day of that error."""
    rows = []
    for centre, offset in offsets.items():
        error = retained_kl(np.eye(K20), source.population.sigma, (offset * source.fit.scale)[:, None])[0]
        rows.append(dict(
            centre=centre, first_coordinate_offset_sd=float(offset[0]), max_abs_offset_sd=float(np.abs(offset).max()),
            whitened_offset_norm=float(np.linalg.norm(whitener @ offset)), generator_centre_error_j=float(error),
            conditioning="ONE_FRAME_ONE_FIT", access=TRUTH_ACCESS))
    return rows


def sign_columns(days):
    """Prealarm count, useful recall and mean capped loss of each sign of hit days shaped (2, n)."""
    category, loss = endpoint(days)
    out = {}
    for s, sign in enumerate(("plus", "minus")):
        out.update({f"early_{sign}": int((category[s] == "PRE_ONSET").sum()),
                    f"recall_{sign}": float((category[s] == "USEFUL").mean()),
                    f"capped_loss_{sign}": float(loss[s].mean())})
    return out


def outcome_table(cells, cuts, hits, information, risk):
    """E0 ALT rows of every centre with per-sign columns; risk holds the E0 HOLD rows of each centre."""
    rows = []
    for centre in CENTRES:
        own = of_centre(hits, centre)
        for row in e0.outcome_rows(cells, cuts[centre], own, information, risk[centre]):
            days = own[row["stratum"], row["statistic"], row["calibration"]][ALPHAS.index(row["nominal_alpha"])]
            rows.append(dict(qualified(centre, row), **sign_columns(days)))
    return rows


def paired_rows(cuts, hold, hits, risk):
    """Per-base centre-minus-reference differences of one statistic and rule: HOLD crossings, then ALT outcomes."""
    null = {(centre, row["stratum"], row["statistic"], row["calibration"], row["nominal_alpha"]): row["risk"]
            for centre, group in risk.items() for row in group}
    cohorts, rows = (("HOLD", hold, e0.crossings), ("ALT", hits, base_outcomes)), []
    for (role, values, outcomes), stratum, pair, reading in product(
            cohorts, NULL_CELLS, CENTRE_CONTRASTS, e0.READINGS):
        calibrations = [labels(centre, *reading)["calibration"] for centre in pair]
        for m, alpha in enumerate(ALPHAS):
            left, right = (outcomes(values[(stratum, centre, *reading)][m]) for centre in pair)
            risks = [null[(centre, stratum, *reading, alpha)] for centre in pair]
            rows += [dict(
                role=role, stratum=stratum, statistic=reading[0], centre=pair[0], calibration=calibrations[0],
                reference_centre=pair[1], reference_calibration=calibrations[1], nominal_alpha=alpha,
                attainable=all(cuts[centre][reading][m]["attainable"] for centre in pair), outcome=outcome,
                n_base=len(left[outcome]), **mean_interval(left[outcome] - right[outcome]),
                centre_hold_risk=risks[0], reference_hold_risk=risks[1], conditioning=CONDITIONING,
                comparison="COMMON_NOMINAL_ALPHA_NOT_MATCHED_RISK", status="EXPLORATORY") for outcome in left]
    return rows


def run_study(seed, save, sizes):
    """Save each table as it completes; cutoffs are fixed before HOLD is drawn and HOLD risk before ALT."""
    source, cells, ledger = e0.known_center_source(seed), strata_cells(K20), []
    whitener, offsets = read_only(fit_map(source.fit.rows).whitener), centre_offsets(seed)
    save("CENTRES", centre_rows(source, whitener, offsets))

    def maxima(observed):
        return {(centre, statistic): path_maxima(path)
                for centre, paths in centre_paths(whitener, offsets, observed, "CAL", ledger).items()
                for statistic, path in paths.items()}

    cal = null_cohort(source, cells, "CAL", sizes["n_cal"], maxima)
    cuts = MappingProxyType({centre: e0.cut_records(of_centre(cal, centre)) for centre in CENTRES})
    save("CALIBRATION", [dict(**labels(centre, *reading), **record) for centre, family in cuts.items()
                         for reading, records in family.items() for record in records])

    def read(role):
        return lambda observed: centre_readings(cuts, centre_paths(whitener, offsets, observed, role, ledger))

    hold = null_cohort(source, cells, "HOLD", sizes["n_hold"], read("HOLD"))
    risk = {centre: e0.hold_rows(cuts[centre], of_centre(hold, centre)) for centre in CENTRES}
    save("HOLD", [qualified(centre, row) for centre, group in risk.items() for row in group])
    hits, information = e0.alt_cohort(source, cells, sizes["n_alt"], read("ALT"))
    save("OUTCOMES", outcome_table(cells, cuts, hits, information, risk))
    save("PAIRED", paired_rows(cuts, hold, hits, risk))
    save("COST", cost_rows(ledger))


def design_record(seed, sizes):
    """JSON-ready plan: the E0 record with its analytic statements restricted to the known centre."""
    base = e0.design_record(seed, sizes)
    return dict(
        base, stage="IA_DAY_I08_FITTED_CENTRE", size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM",
        centres={
            KNOWN: "GENERATOR ZERO; THE ONLY CENTRE WITH AN ANALYTIC READING",
            ESTIMATED: "COLUMN MEAN OF THE CLEAN FIT PANEL, INDEPENDENT OF EVERY MONITORED BASE",
            BIASED: f"THE SAME FIT MEAN PLUS {BIAS_SD} FITTED SD ON THE FIRST RAW COORDINATE; PREDECLARED"},
        access=dict(base["access"], methods="ROWS (X - FROZEN CENTRE) / D0 AND THE FROZEN CLEAN FIT MAP"),
        fit=dict(base["fit"], center="ZERO, FIT MEAN OR BIASED FIT MEAN; ONE SCALE AND WHITENING MAP FOR ALL"),
        null=dict(
            base["null"], center="THE ROWS ARE SYMMETRIC ABOUT ZERO, SO ONLY THE KNOWN CENTRE KEEPS THE STATEMENT",
            conclusion=f"E[F | PAST] = 1 AND TEST MARTINGALES AT {KNOWN} ONLY; NOT CLAIMED AT THE OTHER CENTRES",
            strata="BOTH STRATA ARE EXACT AT THE KNOWN CENTRE ONLY"),
        statistics={
            e0.FIXED: f"PRODUCT OF F FROM DAY 65; TEST MARTINGALE AT {KNOWN} ONLY",
            e0.MIXTURE: f"WEIGHTED SUM OF THE START PRODUCTS, UNSTARTED MASS AT 1; TEST MARTINGALE AT {KNOWN} ONLY",
            e0.PAGE: "UNWEIGHTED MAXIMUM OF THE START PRODUCTS; NOT AN E-PROCESS, EMPIRICAL CUTOFF ONLY"},
        readings=[labels(centre, *reading) for centre, reading in product(CENTRES, e0.READINGS)],
        calibration=dict(
            base["calibration"], VILLE_INVERSE_ALPHA=f"FIRST DAY AT OR ABOVE 1 / ALPHA; {KNOWN} E-PROCESSES ONLY",
            UNQUALIFIED_INVERSE_ALPHA=NO_GUARANTEE,
            families="ONE STRICT CUTOFF PER CENTRE, STATISTIC AND ALPHA: THE MAXIMUM OF ITS TWO NULL CAL CUTOFFS"),
        risk="HOLD RISK IS THE CROSSING PROBABILITY ON DAYS 65..375, SAVED BEFORE ANY ALT PATH IS DRAWN",
        contrasts=[" MINUS ".join(pair) for pair in CENTRE_CONTRASTS],
        pairing="CENTRES, STATISTICS, STRATA AND SIGNS SHARE EACH BASE; CAL, HOLD AND ALT USE SEPARATE STREAMS",
        uncertainty=dict(base["uncertainty"], scope=CONDITIONING),
        not_run=("CONFIDENCE_BALL_CORRECTION", "RAW_TANH_PROJECTION", "SKEWNESS", "DEPENDENCE", "OTHER_BIASES"))


def main(argv=None):
    """Command-line entry point: write the plan, then each aggregate table, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day I08 fitted-centre stress of the E0 bounded factor.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or sizes["n_cal"] < 1 or min(sizes["n_hold"], sizes["n_alt"]) < 2:
        parser.error("need a new output directory, seed >= 0, a CAL base and at least two HOLD and ALT bases")
    args.output.mkdir(parents=True)
    metadata = json.dumps(design_record(args.seed, sizes), indent=2, sort_keys=True)
    (args.output / "DESIGN.json").write_text(metadata + "\n")

    def save(name, rows):
        save_fair_csv(pd.DataFrame(rows), args.output / f"{name}.csv")
        print(f"{name} saved", file=sys.stderr, flush=True)

    run_study(args.seed, save, sizes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

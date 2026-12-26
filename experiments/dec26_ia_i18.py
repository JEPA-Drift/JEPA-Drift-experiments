"""December 26 IA I18: six scale schedules read at R1 cutoffs frozen on CLEAN and the day-126 quarter step at K20."""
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
from experiments.dec26_ia_i01 import DIAGONAL, DIAGONAL_RULE, score_arms
from experiments.dec26_ia_i01 import SELECTED_ARMS as ARMS
from experiments.dec26_ia_i01 import labels as arm_labels
from experiments.ia_day_attenuation import UNMATCHED, interval_columns
from experiments.ia_day_design import CLEAN as UNSCALED
from experiments.ia_day_design import (
    ALPHAS, K20, RAMP_DAYS, RANDOM_DAY, STRONG_J, Nuisance, daily_j, describe, generator, make_source, nuisance_scale,
    root_seed)
from experiments.ia_day_nuisance import joined
from experiments.ia_day_precondition import fit_operators
from experiments.ia_day_precondition_run import CUT, TRUTH_ACCESS, calibrate
from experiments.ia_day_score_risk import batch_size
from experiments.ia_day_tail_transport import GAUSSIAN
from experiments.ia_day_variance_score import FORMULA, VARIANCE, outcomes
from experiments.pca_ia_continuous import quiet_risk
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import (
    BATCH_PATHS, LENGTH, LOSS_CAP, ONSET, USEFUL_LAST, day_counts, path_maxima)
from experiments.pca_info_direction_transfer import FIT_DAYS, deliver, first_hits, unit_targets
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import gaussian_latent
from jepadrift.stats.intervals import wilson

SEED, EARLY_STARTS, PULSE_DAYS = 2026122618, (70, 85), 40
SIZES = MappingProxyType(dict(n_cal=256, n_hold=512, n_alt=128))
CONTROL, STEP, BEFORE, AFTER = "CLEAN", "QUARTER_X2", "QUARTER_X2_END_BEFORE", "QUARTER_X2_END_AFTER"
STRATA = MappingProxyType({
    CONTROL: UNSCALED, STEP: Nuisance(), "ONE_X2": Nuisance("ONE"), "QUARTER_X2_RAMP": Nuisance(shape="RAMP"),
    BEFORE: Nuisance(day=RANDOM_DAY), AFTER: Nuisance(day=RANDOM_DAY)})
OFFSETS = MappingProxyType({BEFORE: 0, AFTER: PULSE_DAYS})
EARLY_RULE = f"KEYED UNIFORM INTEGER DAY {EARLY_STARTS[0]}..{EARLY_STARTS[1]}"
SUSTAINED = f"SUSTAINED THROUGH DAY {LENGTH}"
PULSE_END = f"SCALE 1 FROM START + {PULSE_DAYS}"
RULES = MappingProxyType({
    CONTROL: ("NONE", "NONE", "NONE"), STEP: ("STEP", f"DAY {ONSET}", SUSTAINED),
    "ONE_X2": ("STEP", f"DAY {ONSET}", SUSTAINED),
    "QUARTER_X2_RAMP": (f"SMOOTHSTEP_{RAMP_DAYS}_DAYS", f"DAY {ONSET}", SUSTAINED),
    BEFORE: ("PULSE", EARLY_RULE, PULSE_END),
    AFTER: ("PULSE", f"{EARLY_RULE} PLUS {PULSE_DAYS}, SAME DRAW AS {BEFORE}", PULSE_END)})
REFERENCES, COMPOSITE = (CONTROL, STEP), "MAX_OF_CLEAN_AND_QUARTER_X2_CAL"
ORIGIN, SCALE_UNITS = "SYNTHETIC_ONLY", "FACTOR_ON_RAW_STANDARD_DEVIATION"
SAME_CUTOFF, CROSSING = "SAME_ARM_SAME_FROZEN_CUTOFF_HOLD_RISK_NOT_MATCHED", "HOLD_CROSSING"
ROLE_OF = MappingProxyType({"CAPPED_LOSS": "ALT", "USEFUL_RECALL": "ALT", CROSSING: "HOLD"})
CONTRASTS = (
    *(("FULL_MINUS_DIAGONAL", (stratum, VARIANCE), (stratum, DIAGONAL)) for stratum in STRATA),
    *(("STRATUM_MINUS_QUARTER_X2", (stratum, arm), (STEP, arm))
      for stratum, arm in product(STRATA, ARMS) if stratum != STEP),
    *(("END_AFTER_MINUS_END_BEFORE", (AFTER, arm), (BEFORE, arm)) for arm in ARMS))


@dataclass(frozen=True)
class Draw:
    """Generator state of B keyed bases in one role, shared by every stratum; delta is None in null roles."""
    noise: np.ndarray
    order: np.ndarray
    early: np.ndarray
    delta: np.ndarray


def draw_bases(source, role, bases):
    """Draw of keyed bases: unscaled noise, coordinate order, early pulse start and raw shift by separate streams."""
    key, population = (source.seed, source.width, role), source.population
    latent = np.stack([gaussian_latent(LENGTH, source.width, generator(*key, "NOISE", base)) for base in bases])
    order = np.stack([generator(*key, "NUISANCE_SUPPORT", base).permutation(source.width) for base in bases])
    low, high = EARLY_STARTS
    early = np.array([generator(*key, "NUISANCE_DAY", base).integers(low, high + 1) for base in bases])
    delta = None
    if role == "ALT":
        delta = math.sqrt(STRONG_J) * unit_targets(root_seed(*key, "TARGET"), population, "RESIDUAL", bases)
    return Draw(population.returns(latent), order, early, delta)


def draws(source, role, n):
    """Yield the Draw of each bounded batch of the n bases of one role."""
    size = batch_size(role)
    for start in range(0, n, size):
        yield draw_bases(source, role, range(start, min(start + size, n)))


def scale_path(stratum, order, early):
    """(raw SD factors (B, LENGTH, K), support (B, K)) of one stratum; a pulse is back at 1 from start + 40 onward."""
    scale, support, first = nuisance_scale(STRATA[stratum], order, early + OFFSETS.get(stratum, 0))
    if stratum in OFFSETS:
        scale[np.arange(1, LENGTH + 1) >= first[:, None] + PULSE_DAYS] = 1.0
    return scale, support


def raw_rows(draw, stratum):
    """Raw returns of one stratum: scaled noise, then under ALT the unscaled shift of both signs from day 126."""
    rows = scale_path(stratum, draw.order, draw.early)[0] * draw.noise
    if draw.delta is None:
        return rows
    return deliver(np.concatenate([rows, rows]), CONTROL, np.concatenate([draw.delta, -draw.delta]))


def score(operators, raw, role):
    """{arm: (paths, LENGTH) path} of the unchanged R1 arms from raw returns and frozen FIT operators only."""
    return score_arms(operators, raw, None, role, [], diagonal=True, oracle=False)[0]


def cohort(source, operators, role, n, strata, reduce):
    """{(stratum, arm): reduce(arm, path), bases last}; strata share every base and no path is retained."""
    parts = {}
    for draw in draws(source, role, n):
        for stratum in strata:
            for arm, path in score(operators, raw_rows(draw, stratum), role).items():
                parts.setdefault((stratum, arm), []).append(reduce(arm, path))
    return joined(parts)


def frozen_cuts(cal):
    """Read-only {arm: one record per alpha}: the larger strict cutoff of the two reference CAL strata alone."""
    return MappingProxyType({arm: calibrate({name: cal[name, arm] for name in REFERENCES}) for arm in ARMS})


def labels(scenario):
    """Identity columns of one scenario, or of the composite of the two calibration references."""
    return dict(
        scenario=scenario, background=GAUSSIAN, source=ORIGIN, scale_units=SCALE_UNITS, calibration_scope=COMPOSITE,
        calibration_reference=scenario in (*REFERENCES, COMPOSITE))


def day_bounds(name, mask):
    """Earliest and latest first day on which a (bases, LENGTH) mask holds, empty if it never does."""
    days = mask.argmax(axis=1) + 1 if mask.any() else None
    return {f"{name}_{stat}": None if days is None else int(getattr(days, stat)()) for stat in ("min", "max")}


def schedule_rows():
    """One SCHEDULE row per stratum: support size, declared rules and day bounds read off the implemented scales."""
    order, rows = np.tile(np.arange(K20), (2, 1)), []
    for stratum, nuisance in STRATA.items():
        scale, support = scale_path(stratum, order, np.array(EARLY_STARTS))
        peak, (shape, start, end) = scale.max(axis=2), RULES[stratum]
        scaled = peak > 1.0
        rows.append(dict(
            **labels(stratum), roles="CAL+HOLD+ALT" if stratum in REFERENCES else "HOLD+ALT", support=nuisance.support,
            support_size=int(support[0].sum()), width=K20, sd_factor=nuisance.factor,
            variance_factor=nuisance.factor ** 2, shape=shape, start_rule=start, end_rule=end,
            **day_bounds("first_scaled_day", scaled),
            **day_bounds("first_full_scale_day", scaled & (peak == nuisance.factor)),
            **day_bounds("first_unscaled_day", np.logical_or.accumulate(scaled, axis=1) & ~scaled),
            first_shift_day=ONSET))
    return rows


def attained_j(population, draw, stratum):
    """{measure: (B,)} exact Gaussian KL of the fixed raw shift given the true scale path; reads generator truth."""
    path = daily_j(population, draw.delta, scale_path(stratum, draw.order, draw.early)[0])
    useful = path[:, ONSET - 1:USEFUL_LAST].sum(axis=1)
    return dict(
        useful_window_path_j=useful, share_of_unscaled=useful / (STRONG_J * (USEFUL_LAST - ONSET + 1)),
        onset_day_j=path[:, ONSET - 1], last_useful_day_j=path[:, USEFUL_LAST - 1])


def information_rows(source, n):
    """One offline row per stratum: attained Gaussian path information of the ALT bases on days 126..250."""
    parts = {stratum: {} for stratum in STRATA}
    for draw in draws(source, "ALT", n):
        for stratum, group in parts.items():
            for name, values in attained_j(source.population, draw, stratum).items():
                group.setdefault(name, []).append(values)
    return [dict(
        **labels(stratum), role="ALT", n_base=n, first_day=ONSET, last_day=USEFUL_LAST, unscaled_daily_j=STRONG_J,
        **interval_columns(joined(group)), use="OFFLINE_DIAGNOSTIC_ONLY", access=TRUTH_ACCESS)
        for stratum, group in parts.items()]


def calibration_rows(cuts, cal):
    """One CAL row per arm and alpha: both reference cutoffs, their maximum and the CAL maxima strictly above it."""
    return [dict(**labels(COMPOSITE), role="CAL", arm=arm, **record, **{
        f"cal_events_{name.lower()}": quiet_risk(cal[name, arm], record["cutoff"])[0] for name in REFERENCES})
        for arm, records in cuts.items() for record in records]


def hold_rows(cuts, hold):
    """One HOLD row per stratum, arm and alpha: attained epoch risk, pointwise Wilson bounds and hit classes."""
    rows = []
    for (stratum, arm), blocks in hold.items():
        for record, days in zip(cuts[arm], blocks):
            events, n = int((days > 0).sum()), len(days)
            lower, upper = wilson(events, n)
            rows.append(dict(
                **labels(stratum), role="HOLD", arm=arm, **{name: record[name] for name in CUT}, n_hold=n,
                events=events, risk=events / n, risk_minus_nominal=events / n - record["nominal_alpha"],
                wilson_lower=lower, wilson_upper=upper, **day_counts(endpoint(days)[0])))
    return rows


def attained_risk(risk):
    """{(stratum, arm, alpha): HOLD row}."""
    return {(row["scenario"], row["arm"], row["nominal_alpha"]): row for row in risk}


def outcome_rows(cuts, hits, risk):
    """One ALT row per stratum, arm and alpha beside its HOLD risk; both signs are averaged before any interval."""
    held, rows = attained_risk(risk), []
    for (stratum, arm), blocks in hits.items():
        for record, days in zip(cuts[arm], blocks):
            null = held[stratum, arm, record["nominal_alpha"]]
            category, loss = endpoint(days)
            useful = category == "USEFUL"
            rows.append(dict(
                **labels(stratum), role="ALT", arm=arm, **{name: record[name] for name in CUT}, hold_risk=null["risk"],
                hold_wilson_lower=null["wilson_lower"], hold_wilson_upper=null["wilson_upper"], n_base=days.shape[1],
                n_paths=days.size, **day_counts(category),
                **interval_columns({name.lower(): values for name, values in outcomes(days).items()}),
                mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def base_values(hold, hits, cell, m):
    """{outcome: per-base values} of one stratum and arm at one alpha: ALT signs averaged, HOLD crossing as 0 or 1."""
    return {**outcomes(hits[cell][m]), CROSSING: (hold[cell][m] > 0).astype(float)}


def paired_rows(cuts, hold, hits, risk):
    """Per-base arm, stratum and pulse-timing differences at one nominal alpha beside both cutoffs and HOLD risks."""
    held, rows = attained_risk(risk), []
    for (contrast, *cells), (m, alpha) in product(CONTRASTS, enumerate(ALPHAS)):
        (stratum, arm), (other, reference) = cells
        own, base = (base_values(hold, hits, cell, m) for cell in cells)
        records, risks = [cuts[name][m] for _, name in cells], [held[(*cell, alpha)]["risk"] for cell in cells]
        for outcome, role in ROLE_OF.items():
            if outcome == CROSSING and arm != reference:
                continue
            values = own[outcome] - base[outcome]
            rows.append(dict(
                **labels(stratum), role=role, contrast=contrast, arm=arm, reference_scenario=other,
                reference_arm=reference, nominal_alpha=alpha, attainable=all(row["attainable"] for row in records),
                cutoff=records[0]["cutoff"], reference_cutoff=records[1]["cutoff"], outcome=outcome,
                n_base=len(values), n_nonzero=int(np.count_nonzero(values)), **mean_interval(values),
                arm_hold_risk=risks[0], reference_hold_risk=risks[1],
                comparison=SAME_CUTOFF if arm == reference else UNMATCHED, status="EXPLORATORY"))
    return rows


def run_study(seed, save, n_cal, n_hold, n_alt):
    """Call save(name, rows) as tables complete: every cutoff before HOLD and every HOLD risk before any ALT draw."""
    source = make_source(seed, K20)
    operators = fit_operators(source.fit)
    save("SCHEDULE", schedule_rows())
    cal = cohort(source, operators, "CAL", n_cal, REFERENCES, lambda arm, path: path_maxima(path))
    cuts = frozen_cuts(cal)
    save("CALIBRATION", calibration_rows(cuts, cal))
    hold = cohort(source, operators, "HOLD", n_hold, STRATA, lambda arm, path: first_hits(path, cuts[arm]))
    risk = hold_rows(cuts, hold)
    save("HOLD", risk)
    hits = cohort(source, operators, "ALT", n_alt, STRATA,
                  lambda arm, path: first_hits(path, cuts[arm]).reshape(len(cuts[arm]), 2, -1))
    save("INFORMATION", information_rows(source, n_alt))
    save("OUTCOMES", outcome_rows(cuts, hits, risk))
    save("PAIRED", paired_rows(cuts, hold, hits, risk))


def design_record(seed, sizes):
    """JSON-ready plan of one run, written before any path is drawn."""
    base, roles = describe(seed, ()), ("FRAME", "FIT", "CAL", "HOLD", "ALT")
    return dict(
        stage="IA_DEC26_I18_OFF_DESIGN_SCALE_SCHEDULES", status="EXPLORATORY", seed=seed, width=K20, sizes=dict(sizes),
        size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS, numpy=np.__version__,
        data=dict(source=ORIGIN, background=GAUSSIAN, population=base["data"]["population"]),
        schedules=schedule_rows(),
        scale=dict(
            units=SCALE_UNITS, order="ZERO-MEAN RAW NOISE TIMES THE SCALE, THEN THE UNSCALED SHIFT IS ADDED",
            ramp=f"SMOOTHSTEP OF nuisance_scale, FULL SCALE ON DAY {ONSET + RAMP_DAYS - 1}",
            support="ONE KEYED COORDINATE ORDER PER BASE; THE SINGLE COORDINATE IS INSIDE THE QUARTER",
            pulses="EQUAL 40-DAY LENGTH; BOTH START BEFORE THE SHIFT AND ONLY END_AFTER OVERLAPS IT"),
        keys=dict(
            rule=base["key"], namespace=base["namespace"], codes=base["codes"],
            noise_roots={role: str(root_seed(seed, K20, role, "NOISE")) for role in roles},
            target_root=str(root_seed(seed, K20, "ALT", "TARGET")),
            pairing="STRATUM, SIGN AND ARM ARE ABSENT FROM EVERY KEY",
            streams="STARTS, SUPPORTS, TARGETS AND NOISE ARE DRAWN FROM SEPARATE STREAMS"),
        fit=dict(days=FIT_DAYS, draws="ONE CLEAN FIT, INDEPENDENT OF EVERY MONITORED BASE AND NEVER UPDATED"),
        score=dict(
            source="dec26_ia_i01.score_arms WITH DIAGONAL ON, ORACLE OFF AND NO LAW",
            access="RAW RETURNS AND FROZEN FIT OPERATORS; NO STRATUM, SUPPORT, START, SCALE OR SHIFT"),
        formula=dict({name: rule for name, rule in FORMULA.items() if name != "oracle"}, diagonal=DIAGONAL_RULE),
        arms={arm: arm_labels(arm) for arm in ARMS},
        target=dict(
            first_shift_day=ONSET, unscaled_daily_j=STRONG_J, signs="BOTH SHARE ONE BASE",
            raw_shift="SQRT(J) TIMES A KEYED RESIDUAL UNIT TARGET, THE SAME IN EVERY STRATUM",
            information="EXACT GAUSSIAN KL GIVEN THE TRUE SCALE PATH, OFFLINE; NOT EQUALIZED, IT MAY RISE OR FALL"),
        clock=dict(base["clock"], alarm_start=SCORE_START, hit="FIRST_STRICT_GT", onset_reset=False),
        loss=f"DAY - {ONSET - 1} ON DAYS {ONSET}..{USEFUL_LAST}, ELSE {LOSS_CAP}",
        calibration=dict(
            alphas=ALPHAS, references=REFERENCES, scope=COMPOSITE, tuning="NONE ON THE FOUR OFF-DESIGN STRATA",
            rule="PER ARM AND ALPHA, THE LARGER STRICT CUTOFF OF THE TWO CAL STRATA, WHICH SHARE BASES",
            unattainable="INFINITE CUTOFF, ALL MISS; ITS ZERO RISK IS NOT A SIGN OF CONTROL"),
        contrasts=[dict(contrast=name, cell=own, reference=other) for name, own, other in CONTRASTS],
        uncertainty=dict(
            unit="KEYED BASE AFTER AVERAGING BOTH SIGNS", hold="WILSON 95, POINTWISE", alt="NORMAL 95 OVER BASES",
            paired="NORMAL 95 OVER BASES AT A COMMON NOMINAL ALPHA, NOT MATCHED RISK",
            dependence="STRATA AND ARMS SHARE BASES; THEIR ROWS ARE NEVER POOLED AS INDEPENDENT TRIALS",
            scope="CONDITIONAL ON ONE FRAME, ONE FIT AND THE CUTOFFS; NO MULTIPLICITY CORRECTION"),
        reading=dict(
            useful="A USEFUL HIT MAY COME FROM THE SCALE; HOLD count_useful IS ITS SHIFT-FREE COUNT ON THE SAME DAYS",
            stratum="A LOWER LOSS AT A HIGHER HOLD CROSSING RATE IS NOT A GAIN AT MATCHED RISK"))


def main(argv=None):
    """Command-line entry point: write the plan, then the six aggregate tables, to a new or empty directory."""
    parser = argparse.ArgumentParser(description="IA I18 off-design scale schedules at frozen R1 cutoffs, K20.")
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

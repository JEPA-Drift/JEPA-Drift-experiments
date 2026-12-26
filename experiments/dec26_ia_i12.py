"""IA-day I12: one unit of start capital under three fixed schedules and two persistent shift onsets.

Null: the E0 null about the KNOWN zero center, so E[F | past] = 1 on every monitored day of the CLEAN Gaussian cell.
Capital: every schedule splits a total of exactly 1 over starts of the E0 grid; mass of a start not yet reached stays
at value 1. Each schedule is a test martingale, so Ville's inequality applies to the weak crossing of 1 / 0.05.
Access: schedules are constants; evidence reads canonical rows and the frozen FIT map, never the onset or the sign.
Onsets: days 89 and 217 are midway between adjacent starts. They are arguments here; the shared ONSET is not changed.
Order: DESIGN, SCHEDULES, HOLD risk, then ALT. Contrasts share the analytic bound, not the attained risk.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from itertools import product
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import mean_interval
from experiments.ia_day_design import K20, generator, read_only, root_seed
from experiments.ia_day_joint import strata_cells
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, LOSS_CAP
from experiments.pca_info_direction_transfer import fit_map, unit_targets
from jepadrift.monitors.eprocess import first_alarm
from jepadrift.pipelines import save_fair_csv
from jepadrift.sim import gaussian_latent
from jepadrift.stats.intervals import wilson

SEED, ALPHA, DECAY = 2026122612, 0.05, 0.85
THRESHOLD = 1.0 / ALPHA
SIZES = MappingProxyType(dict(n_hold=1024, n_alt=256))
ONSETS = EARLY_ONSET, LATE_ONSET = 89, 217
CLASSES, OUTCOMES = ("EARLY", "USEFUL", "LATE", "MISSED"), ("CAPPED_LOSS", "USEFUL_RECALL")
FIXED, UNIFORM, GEOMETRIC = "FIXED_DAY_65", "UNIFORM_16", "GEOMETRIC_16"
CONTRASTS = ((GEOMETRIC, UNIFORM), (FIXED, UNIFORM))


def geometric_weights(n, decay):
    """(n,) weights proportional to decay^j; the last one absorbs rounding so that math.fsum gives exactly 1."""
    raw = [decay ** j for j in range(n)]
    total = math.fsum(raw)
    head = [value / total for value in raw[:-1]]
    return (*head, 1.0 - math.fsum(head))


SCHEDULES = MappingProxyType({
    FIXED: (1.0,), UNIFORM: e0.START_WEIGHTS, GEOMETRIC: geometric_weights(e0.N_STARTS, DECAY)})


def schedule_paths(increments):
    """{schedule: (B, LENGTH) log capital} of the same log factors; weights sit on the first E0 grid starts."""
    if np.ndim(increments) != 2 or np.shape(increments)[1] != LENGTH:
        raise ValueError(f"need (paths, {LENGTH}) log factors")
    products = e0.start_products(increments, e0.START_DAYS)
    return {name: e0.log_mixture(products[:len(weights)], weights) for name, weights in SCHEDULES.items()}


def evidence(whitener, rows):
    """schedule_paths of canonical rows under the frozen FIT map; the E0 factor is computed once per path."""
    return schedule_paths(e0.log_factor(rows @ whitener.T))


def first_days(path):
    """(B,) one-based day of the first weak crossing of 1 / ALPHA, or -1."""
    index = first_alarm(path, THRESHOLD)
    return np.where(index < 0, -1, index + 1)


def check_onset(onset):
    """The one-based onset, if it is a monitored integer day whose whole useful window fits in the epoch."""
    if type(onset) is not int or not SCORE_START <= onset <= LENGTH - LOSS_CAP + 1:
        raise ValueError(f"onset must be an integer day in {SCORE_START}..{LENGTH - LOSS_CAP + 1}, got {onset!r}")
    return onset


def onset_endpoint(days, onset):
    """(category, capped loss): USEFUL on onset..onset + 124 with loss day - onset + 1; any other path costs 125."""
    days, onset = np.asarray(days), check_onset(onset)
    if not np.issubdtype(days.dtype, np.integer) or ((days != -1) & ((days < SCORE_START) | (days > LENGTH))).any():
        raise ValueError(f"first-hit days must be -1 or integers in {SCORE_START}..{LENGTH}")
    delay = days - onset + 1
    category = np.select([days == -1, delay < 1, delay <= LOSS_CAP], ["MISSED", "EARLY", "USEFUL"], "LATE")
    return category, np.where(category == "USEFUL", delay, LOSS_CAP)


def base_outcomes(days, onset):
    """{outcome: (n,) per-base value} after averaging the two signs of hit days shaped (2, n)."""
    category, loss = onset_endpoint(days, onset)
    return dict(zip(OUTCOMES, (loss.mean(axis=0), (category == "USEFUL").mean(axis=0))))


def raw_noise(source, role, bases):
    """(B, LENGTH, K) raw null returns of keyed bases; HOLD and ALT use the disjoint P0 role streams."""
    latent = [gaussian_latent(LENGTH, source.width, generator(source.seed, source.width, role, "NOISE", base))
              for base in bases]
    return source.population.returns(np.stack(latent))


def raw_shifts(source, cell, bases):
    """(B, K) raw residual shifts of the ALT target stream at the Gaussian reference J of the cell."""
    key = root_seed(source.seed, source.width, "ALT", "TARGET")
    return math.sqrt(cell.j) * unit_targets(key, source.population, "RESIDUAL", bases)


def alt_rows(source, noise, delta, onset):
    """(2B, LENGTH, K) canonical rows, all plus then all minus; the raw shift starts on the one-based onset."""
    rows = np.concatenate([noise, noise])
    rows[:, check_onset(onset) - 1:] += np.concatenate([delta, -delta])[:, None]
    return source.fit.canonical(rows)


def batches(n, size):
    """Consecutive ranges of at most size bases that cover range(n)."""
    return [range(start, min(start + size, n)) for start in range(0, n, size)]


def hold_days(source, whitener, n):
    """{schedule: (n,) first days} of the HOLD null cohort."""
    parts = {}
    for bases in batches(n, BATCH_PATHS):
        rows = source.fit.canonical(raw_noise(source, "HOLD", bases))
        for name, path in evidence(whitener, rows).items():
            parts.setdefault(name, []).append(first_days(path))
    return {name: np.concatenate(values) for name, values in parts.items()}


def alt_days(source, cell, whitener, n):
    """{(onset, schedule): (2 signs, n) first days}; onsets, signs and schedules share noise and target per base."""
    parts = {}
    for bases in batches(n, BATCH_PATHS // 2):
        noise, delta = raw_noise(source, "ALT", bases), raw_shifts(source, cell, bases)
        for onset in ONSETS:
            for name, path in evidence(whitener, alt_rows(source, noise, delta, onset)).items():
                parts.setdefault((onset, name), []).append(first_days(path).reshape(2, -1))
    return {key: np.concatenate(values, axis=1) for key, values in parts.items()}


def schedule_rows():
    """One row per schedule and start: its weight and the mass started up to and including that day."""
    return [dict(schedule=name, start_index=j, start_day=e0.START_DAYS[j], weight=weight,
                 started_mass=math.fsum(weights[:j + 1]), total_capital=math.fsum(weights))
            for name, weights in SCHEDULES.items() for j, weight in enumerate(weights)]


def hold_rows(hold):
    """One row per schedule: HOLD crossings on days 65..375 with the Wilson interval and the analytic bound."""
    rows = []
    for name, days in hold.items():
        events, n = int((days > 0).sum()), len(days)
        lower, upper = wilson(events, n)
        rows.append(dict(
            schedule=name, analytic_bound=ALPHA, threshold=THRESHOLD, n_hold=n, events=events, risk=events / n,
            wilson_lower=lower, wilson_upper=upper))
    return rows


def outcome_rows(cell, hits, risk):
    """One ALT row per onset and schedule: signed first-hit classes and base-level intervals."""
    null, rows = {row["schedule"]: row for row in risk}, []
    for (onset, name), days in hits.items():
        category, loss = onset_endpoint(days, onset)
        useful = category == "USEFUL"
        rows.append(dict(
            onset=onset, useful_last=onset + LOSS_CAP - 1, schedule=name, reference_j=cell.j, analytic_bound=ALPHA,
            **{f"hold_{column}": null[name][column] for column in ("risk", "wilson_lower", "wilson_upper")},
            n_base=days.shape[1], n_paths=days.size,
            **{f"{sign}_{label.lower()}": int((values == label).sum())
               for sign, values in (("count", category), ("plus", category[0]), ("minus", category[1]))
               for label in CLASSES},
            **{f"{outcome.lower()}_{column}": value for outcome, base in base_outcomes(days, onset).items()
               for column, value in mean_interval(base).items()},
            mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def paired_rows(hits, risk):
    """Per-base schedule effects at each onset, then the late-minus-early change of the GEOMETRIC effect."""
    null, rows = {row["schedule"]: row["risk"] for row in risk}, []
    base = {key: base_outcomes(days, key[0]) for key, days in hits.items()}
    for (own, other), outcome in product(CONTRASTS, OUTCOMES):
        label = f"{own}_MINUS_{other}"
        effect = {onset: base[onset, own][outcome] - base[onset, other][outcome] for onset in ONSETS}
        entries = [(label, str(onset), values) for onset, values in effect.items()]
        if own == GEOMETRIC:
            entries.append((f"LATE_MINUS_EARLY_OF_{label}", f"{LATE_ONSET}_MINUS_{EARLY_ONSET}",
                            effect[LATE_ONSET] - effect[EARLY_ONSET]))
        rows += [dict(
            contrast=contrast, onset=onset, outcome=outcome, n_base=len(values), **mean_interval(values),
            analytic_bound=ALPHA, hold_risk=null[own], reference_hold_risk=null[other],
            comparison="COMMON_ANALYTIC_BOUND_NOT_MATCHED_RISK", status="EXPLORATORY")
            for contrast, onset, values in entries]
    return rows


def run_study(seed, save, sizes):
    """Save each table as it completes; HOLD risk is saved before any ALT path is drawn."""
    source, cell = e0.known_center_source(seed), strata_cells(K20)["CLEAN"]
    whitener = read_only(fit_map(source.fit.rows).whitener)
    save("SCHEDULES", schedule_rows())
    risk = hold_rows(hold_days(source, whitener, sizes["n_hold"]))
    save("HOLD", risk)
    hits = alt_days(source, cell, whitener, sizes["n_alt"])
    save("OUTCOMES", outcome_rows(cell, hits, risk))
    save("PAIRED", paired_rows(hits, risk))


def design_record(seed, sizes):
    """JSON-ready plan: the E0 source, FIT, factor and null records with the I12 schedules, onsets and endpoints."""
    parent, cell = e0.design_record(seed, sizes), strata_cells(K20)["CLEAN"]
    kept = ("numpy", "dimension", "namespace", "source_namespace", "key", "codes", "access", "data", "fit", "target",
            "factor")
    return dict(
        {name: parent[name] for name in kept}, stage="IA_DAY_I12_ONSET_SENSITIVITY", status="EXPLORATORY", seed=seed,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        role_roots={role: parent["role_roots"][role] for role in ("FIT", "HOLD", "ALT")},
        cell=dict(name=cell.name, stratum="CLEAN", target=cell.target, reference_j=cell.j),
        null={name: text for name, text in parent["null"].items() if name != "strata"},
        schedules={name: dict(starts=e0.START_DAYS[:len(weights)], weights=weights, total_capital=math.fsum(weights))
                   for name, weights in SCHEDULES.items()},
        schedule_rule=dict(
            geometric=f"WEIGHT J PROPORTIONAL TO {DECAY}^J, J = 0..15; THE LAST WEIGHT ABSORBS ROUNDING",
            unstarted="MASS OF A START NOT YET REACHED STAYS AT VALUE 1 UNTIL ITS FIRST FACTOR",
            access="CONSTANTS; NO ONSET, SIGN, OUTCOME OR DATA ROLE SETS THEM"),
        test=dict(alpha=ALPHA, threshold=THRESHOLD, hit="FIRST DAY AT OR ABOVE 1 / ALPHA",
                  guarantee=e0.GUARANTEES[e0.VILLE], calibration="NONE; NO CAL PATH IS DRAWN"),
        clock=dict(base="ONE_BASED_DAYS, INDEX = DAY - 1", first_day=SCORE_START, last_day=LENGTH, onset_reset=False,
                   onsets=ONSETS, useful_windows=[(onset, onset + LOSS_CAP - 1) for onset in ONSETS]),
        endpoints=dict(
            classes="EARLY BEFORE THE ONSET, USEFUL IN ITS 125-DAY WINDOW, LATE AFTER IT, MISSED WITHOUT A HIT",
            capped_loss="DAY - ONSET + 1 FOR A USEFUL FIRST HIT, ELSE 125; ALL PATHS",
            mean_delay_given_useful="THE SAME DELAY AVERAGED OVER USEFUL FIRST HITS ONLY"),
        alternative="PERSISTENT RAW SHIFT FROM THE ONSET; ONSETS, SIGNS AND SCHEDULES SHARE NOISE AND TARGET PER BASE",
        contrasts=[" MINUS ".join(pair) for pair in CONTRASTS] + [
            f"DAY {LATE_ONSET} MINUS DAY {EARLY_ONSET} OF {GEOMETRIC} MINUS {UNIFORM}"],
        uncertainty=dict(
            hold="WILSON 95 PER SCHEDULE, POINTWISE", alt="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS",
            paired="NORMAL 95 OVER PER-BASE DIFFERENCES, NO MULTIPLICITY CORRECTION",
            scope="CONDITIONAL ON ONE FRAME AND ONE FIT; COMMON ANALYTIC BOUND, NOT MATCHED ATTAINED RISK"),
        not_run=("OTHER_SCHEDULES", "OTHER_ONSETS", "EMPIRICAL_CAL", "SCALE_STEP", "K97", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then each aggregate table, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day I12 onset sensitivity of fixed start-capital schedules.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=SEED)
    for name, default in SIZES.items():
        parser.add_argument(f"--{name.replace('_', '-')}", type=int, default=default)
    args = parser.parse_args(argv)
    sizes = {name: getattr(args, name) for name in SIZES}
    if args.output.exists() or args.seed < 0 or min(sizes.values()) < 2:
        parser.error("need a new output directory, seed >= 0 and at least two HOLD and ALT bases")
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

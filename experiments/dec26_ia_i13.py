"""IA-day I13: a first-only product against repeated alarms with a refractory period and a summable budget.

Null: the E0 null about the KNOWN zero center, so E[F | past] = 1 on every monitored day of the CLEAN Gaussian cell.
First only: unit capital on day 65, the weak crossing of 1 / 0.05, then no further monitoring.
Repeated: cycle j starts with unit capital and alarms at the weak crossing of 1 / alpha_j, alpha_j = 0.05 * 2^-j.
The next 16 days add nothing to the product; cycle j + 1 applies its first factor on alarm day + 17.
Access: cycle starts follow past alarms only. The factor direction reads the full past, refractory days included.
Alternative: two finite signed shifts, days 100..163 and 245..308. No policy reads an onset, an offset or a sign.
Order: DESIGN, HOLD, then ALT. Paired differences compare whole rules, first thresholds included, not the reset.
"""
import os

for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[_var] = "1"

import argparse
import json
import math
import sys
from pathlib import Path
from types import MappingProxyType

import numpy as np
import pandas as pd

from experiments import dec26_ia_i12 as i12
from experiments import ia_day_evidence as e0
from experiments.audit_shape_runner import mean_interval
from experiments.ia_day_design import K20, read_only
from experiments.ia_day_joint import strata_cells
from experiments.pca_info_direction import SCORE_START
from experiments.pca_info_direction_run import BATCH_PATHS, LENGTH, LOSS_CAP
from experiments.pca_info_direction_transfer import fit_map
from jepadrift.pipelines import save_fair_csv
from jepadrift.stats.intervals import wilson

SEED, ALPHA, REFRACTORY = 2026122613, i12.ALPHA, 16
SIZES = MappingProxyType(dict(n_hold=1024, n_alt=256))
MONITOR_DAYS = LENGTH - SCORE_START + 1
MAX_CYCLES = 1 + (LENGTH - SCORE_START) // (REFRACTORY + 1)
POLICIES = FIRST_ONLY, REPEATED = "FIRST_ONLY", "REPEATED_REFRACTORY_16"
EPISODE_DAYS, EPISODES = 64, MappingProxyType({"EPISODE_1": (100, 163), "EPISODE_2": (245, 308)})
FIRST_ONSET = EPISODES["EPISODE_1"][0]
PERIODS = MappingProxyType({
    "PRELUDE": (SCORE_START, 99), "EPISODE_1": EPISODES["EPISODE_1"], "BETWEEN": (164, 244),
    "EPISODE_2": EPISODES["EPISODE_2"], "AFTER": (309, LENGTH)})
SCOPES = MappingProxyType({
    "TOTAL": tuple(PERIODS), "OFF_EPISODE": ("PRELUDE", "BETWEEN", "AFTER"), "WITHIN_EPISODE": tuple(EPISODES),
    **{period: (period,) for period in PERIODS}})
COMPARISON = "WHOLE_RULES_INCLUDING_FIRST_THRESHOLDS_40_AND_20_NOT_THE_RESET_ALONE"


def cycle_alpha(cycle):
    """Level 0.05 * 2^-j of the one-based cycle j; the levels of all cycles sum to 0.05."""
    return np.ldexp(ALPHA, -np.asarray(cycle))


FIRST_ALPHA = MappingProxyType({FIRST_ONLY: ALPHA, REPEATED: float(cycle_alpha(1))})


def repeated_alarms(increments):
    """(B, LENGTH) alarm flags of the repeated product; only past alarms and REFRACTORY set the cycle starts."""
    alarms, n = np.zeros(increments.shape, dtype=bool), len(increments)
    capital, cycle, start = np.zeros(n), np.ones(n, dtype=int), np.full(n, SCORE_START)
    for day in range(SCORE_START, LENGTH + 1):
        active = day >= start
        capital = np.where(active, capital + increments[:, day - 1], 0.0)
        hit = active & (capital >= np.log(1.0 / cycle_alpha(cycle)))
        alarms[:, day - 1] = hit
        start = np.where(hit, day + REFRACTORY + 1, start)
        cycle = cycle + hit
    return alarms


def policy_alarms(increments):
    """{policy: (B, LENGTH) alarm flags} of one shared log factor stream; index = day - 1."""
    if np.ndim(increments) != 2 or np.shape(increments)[1] != LENGTH or np.isnan(increments).any():
        raise ValueError(f"need (paths, {LENGTH}) log factors without NaN")
    first = i12.first_days(e0.start_products(increments, (SCORE_START,))[0])
    return {FIRST_ONLY: first[:, None] == np.arange(1, LENGTH + 1), REPEATED: repeated_alarms(increments)}


def evidence(whitener, rows):
    """policy_alarms of canonical rows under the frozen FIT map; the E0 factor also reads refractory rows."""
    return policy_alarms(e0.log_factor(rows @ whitener.T))


def first_days(alarms):
    """One-based position of the first alarm on the last axis, or -1."""
    return np.where(alarms.any(axis=-1), alarms.argmax(axis=-1) + 1, -1)


def window(alarms, days):
    """Alarm flags on the inclusive one-based (first, last) days."""
    return alarms[..., days[0] - 1:days[1]]


def scope_counts(alarms, scope):
    """Alarm counts per path over the periods of one scope."""
    return sum(window(alarms, PERIODS[period]).sum(axis=-1) for period in SCOPES[scope])


def episode_endpoint(alarms, episode):
    """(hit, capped loss) per path: the first alarm inside the episode costs day - onset + 1, no such alarm 64."""
    first = first_days(window(alarms, EPISODES[episode]))
    return first > 0, np.where(first > 0, first, EPISODE_DAYS)


def base_outcomes(alarms):
    """{(scope, outcome): (n,) per-base value} after averaging the two signs of flags shaped (2, n, LENGTH)."""
    out = {("TOTAL", "ALARMS"): scope_counts(alarms, "TOTAL").mean(axis=0)}
    for episode in EPISODES:
        hit, loss = episode_endpoint(alarms, episode)
        out[episode, "RECALL"], out[episode, "CAPPED_LOSS"] = hit.mean(axis=0), loss.mean(axis=0)
    return out


def episodic_rows(source, noise, delta):
    """(2B, LENGTH, K) canonical rows, all plus then all minus; the raw shift is present on episode days only."""
    rows, signed = np.concatenate([noise, noise]), np.concatenate([delta, -delta])
    for onset, offset in EPISODES.values():
        rows[:, onset - 1:offset] += signed[:, None]
    return source.fit.canonical(rows)


def hold_alarms(source, whitener, n):
    """{policy: (n, LENGTH) alarm flags} of the HOLD null cohort."""
    parts = [evidence(whitener, source.fit.canonical(i12.raw_noise(source, "HOLD", bases)))
             for bases in i12.batches(n, BATCH_PATHS)]
    return {policy: np.concatenate([part[policy] for part in parts]) for policy in POLICIES}


def alt_alarms(source, cell, whitener, n):
    """{policy: (2 signs, n, LENGTH) alarm flags}; signs, episodes and policies share noise and target per base."""
    parts = []
    for bases in i12.batches(n, BATCH_PATHS // 2):
        noise, delta = i12.raw_noise(source, "ALT", bases), i12.raw_shifts(source, cell, bases)
        alarms = evidence(whitener, episodic_rows(source, noise, delta))
        parts.append({policy: flags.reshape(2, -1, LENGTH) for policy, flags in alarms.items()})
    return {policy: np.concatenate([part[policy] for part in parts], axis=1) for policy in POLICIES}


def prefixed(name, values):
    """mean_interval of per-base values with prefixed column names."""
    return {f"{name}_{column}": value for column, value in mean_interval(values).items()}


def proportion(name, hits):
    """Event count, rate and Wilson interval of (n,) independent flags with prefixed column names."""
    events, n = int(hits.sum()), len(hits)
    lower, upper = wilson(events, n)
    return {f"{name}_events": events, f"{name}_risk": events / n, f"{name}_wilson_lower": lower,
            f"{name}_wilson_upper": upper}


def hold_rows(hold):
    """One row per policy: HOLD crossing risks, descriptive burden and right-censored days to the first alarm."""
    rows, left = [], np.minimum(REFRACTORY, LENGTH - np.arange(1, LENGTH + 1))
    for policy, alarms in hold.items():
        counts, first = alarms.sum(axis=1), first_days(alarms)
        rows.append(dict(
            policy=policy, first_threshold=1.0 / FIRST_ALPHA[policy], any_alarm_bound=FIRST_ALPHA[policy],
            n_hold=len(alarms), **proportion("any_alarm", counts >= 1), **proportion("two_or_more", counts >= 2),
            total_alarms=int(counts.sum()), **prefixed("mean_alarms", counts), max_alarms=int(counts.max()),
            refractory_days_withheld=int((alarms @ left).sum()) if policy == REPEATED else 0,
            first_length_censored_paths=int((first < 0).sum()),
            **prefixed("censored_first_length", np.where(first > 0, first - SCORE_START + 1, MONITOR_DAYS)),
            censored_first_length_reading="RIGHT_CENSORED_AT_DAY_375_NOT_AN_ARL"))
    return rows


def first_hit_rows(alt):
    """One ALT row per policy: the first alarm of the epoch read against the first onset only, days 100..224."""
    rows = []
    for policy, alarms in alt.items():
        days = first_days(alarms)
        category, loss = i12.onset_endpoint(days, FIRST_ONSET)
        useful = category == "USEFUL"
        rows.append(dict(
            policy=policy, onset=FIRST_ONSET, useful_last=FIRST_ONSET + LOSS_CAP - 1, n_base=days.shape[1],
            n_paths=days.size,
            **{f"{sign}_{label.lower()}": int((values == label).sum())
               for sign, values in (("count", category), ("plus", category[0]), ("minus", category[1]))
               for label in i12.CLASSES},
            **prefixed("capped_loss", loss.mean(axis=0)), **prefixed("useful_recall", useful.mean(axis=0)),
            mean_delay_given_useful=float(loss[useful].mean()) if useful.any() else math.nan))
    return rows


def burden_rows(alt):
    """One ALT row per policy and scope with every first and later alarm; means are per path, signs averaged."""
    rows = []
    for policy, alarms in alt.items():
        first = alarms & (np.cumsum(alarms, axis=-1) == 1)
        for scope, periods in SCOPES.items():
            counts = scope_counts(alarms, scope)
            total, leading = int(counts.sum()), int(scope_counts(first, scope).sum())
            rows.append(dict(
                policy=policy, scope=scope, days=sum(PERIODS[p][1] - PERIODS[p][0] + 1 for p in periods),
                n_base=counts.shape[1], n_paths=counts.size, alarms=total, alarms_plus=int(counts[0].sum()),
                alarms_minus=int(counts[1].sum()), first_alarms=leading, later_alarms=total - leading,
                paths_with_alarm=int((counts > 0).sum()), **prefixed("mean_alarms", counts.mean(axis=0))))
    return rows


def episode_rows(alt):
    """One ALT row per policy and episode: recall before the offset, capped loss and delay among hits."""
    rows = []
    for policy, alarms in alt.items():
        base = base_outcomes(alarms)
        for episode, (onset, offset) in EPISODES.items():
            hit, loss = episode_endpoint(alarms, episode)
            rows.append(dict(
                policy=policy, episode=episode, onset=onset, offset=offset, n_base=hit.shape[1], n_paths=hit.size,
                hits=int(hit.sum()), hits_plus=int(hit[0].sum()), hits_minus=int(hit[1].sum()),
                **prefixed("recall", base[episode, "RECALL"]), **prefixed("capped_loss", base[episode, "CAPPED_LOSS"]),
                capped_loss_plus=float(loss[0].mean()), capped_loss_minus=float(loss[1].mean()),
                mean_delay_given_hit=float(loss[hit].mean()) if hit.any() else math.nan))
    return rows


def paired_rows(alt):
    """Per-base repeated-minus-first-only differences of the overall burden and of each episode outcome."""
    own, other = base_outcomes(alt[REPEATED]), base_outcomes(alt[FIRST_ONLY])
    return [dict(
        contrast=f"{REPEATED}_MINUS_{FIRST_ONLY}", scope=scope, outcome=outcome, n_base=len(values),
        **mean_interval(values - other[scope, outcome]), comparison=COMPARISON, status="EXPLORATORY")
        for (scope, outcome), values in own.items()]


def run_study(seed, save, sizes):
    """Save each table as it completes; HOLD is saved before any ALT path is drawn."""
    source, cell = e0.known_center_source(seed), strata_cells(K20)["CLEAN"]
    whitener = read_only(fit_map(source.fit.rows).whitener)
    save("HOLD", hold_rows(hold_alarms(source, whitener, sizes["n_hold"])))
    alt = alt_alarms(source, cell, whitener, sizes["n_alt"])
    save("FIRST_HIT", first_hit_rows(alt))
    save("BURDEN", burden_rows(alt))
    save("EPISODES", episode_rows(alt))
    save("PAIRED", paired_rows(alt))


def design_record(seed, sizes):
    """JSON-ready plan: the E0 source, FIT, factor and null records with the I13 policies, budget and episodes."""
    parent, cell = e0.design_record(seed, sizes), strata_cells(K20)["CLEAN"]
    kept = ("numpy", "dimension", "namespace", "source_namespace", "key", "codes", "access", "data", "fit", "target",
            "factor")
    null = {name: text for name, text in parent["null"].items() if name != "strata"}
    spent = math.fsum(float(cycle_alpha(j)) for j in range(1, MAX_CYCLES + 1))
    return dict(
        {name: parent[name] for name in kept}, stage="IA_DAY_I13_REPEATED_ALARMS", status="EXPLORATORY", seed=seed,
        sizes=dict(sizes), size_profile="DEFAULT" if sizes == dict(SIZES) else "CUSTOM", batch_paths=BATCH_PATHS,
        role_roots={role: parent["role_roots"][role] for role in ("FIT", "HOLD", "ALT")},
        cell=dict(name=cell.name, stratum="CLEAN", target=cell.target, reference_j=cell.j),
        null=dict(null, conclusion="E[F | PAST] = 1 ON EVERY DAY UNDER THE GLOBAL NULL; A CYCLE PRODUCT IS A TEST "
                                   "MARTINGALE FROM ITS PREDICTABLE START"),
        first_only=dict(
            start_day=SCORE_START, alpha=ALPHA, threshold=1.0 / ALPHA,
            rule="UNIT CAPITAL ON DAY 65; FIRST DAY AT OR ABOVE 1 / ALPHA, THEN STOPPED FOREVER"),
        repeated=dict(
            start_day=SCORE_START, refractory_days=REFRACTORY, first_factor_after_alarm=REFRACTORY + 1,
            alpha_rule="ALPHA_J = 0.05 * 2^-J FOR CYCLE J = 1, 2, ...", first_threshold=1.0 / FIRST_ALPHA[REPEATED],
            max_cycles=MAX_CYCLES, max_spent_alpha=spent, hit="FIRST DAY OF THE CYCLE AT OR ABOVE 1 / ALPHA_J",
            refractory="16 DAYS AFTER AN ALARM ADD NO FACTOR; THE DIRECTION STILL READS THEIR ROWS",
            reset="UNIT CAPITAL AFTER AN ALARM ONLY; A ZERO FACTOR RUINS THE REST OF ITS CYCLE",
            starts="SET BY PAST ALARMS AND THE FIXED REFRACTORY PERIOD, NEVER BY AN ONSET, OFFSET OR REGIME LABEL"),
        budget=dict(
            total_alpha=ALPHA, any_alarm_bound=FIRST_ALPHA[REPEATED],
            cycle="CONDITIONAL SYMMETRY GIVES MEAN-ONE FACTORS UNDER THE GLOBAL NULL, SO GIVEN ITS PREDICTABLE START "
                  "CYCLE J CROSSES WITH PROBABILITY AT MOST ALPHA_J",
            total="THE ALPHA_J SUM TO AT MOST 0.05 OVER ALL CYCLES",
            sharper="ANY HOLD ALARM IMPLIES A FIRST-CYCLE CROSSING, SO P(ANY ALARM) <= ALPHA_1 = 0.025",
            not_claimed="NO REPEATED-MONITORING ARL GUARANTEE; NO GENERAL GUARANTEE UNDER THE INJECTED ALTERNATIVE; "
                        "A GENERIC TAIL BUDGET UNDER REPEATED TRUE NULL PERIODS IS OUTSIDE THE EXPERIMENT"),
        alternative=dict(
            episodes=dict(EPISODES), days=EPISODE_DAYS, periods=dict(PERIODS),
            rule="SAME SIGNED RAW SHIFT ON BOTH INCLUSIVE INTERVALS, ADDED BEFORE CANONICAL CONVERSION",
            pairing="SIGNS, EPISODES AND POLICIES SHARE RAW NOISE AND TARGET PER BASE"),
        clock=dict(base="ONE_BASED_DAYS, INDEX = DAY - 1", first_day=SCORE_START, last_day=LENGTH, onset_reset=False),
        endpoints=dict(
            hold="P(ANY ALARM), P(TWO OR MORE) AND A DESCRIPTIVE NULL ALARM COUNT PER BASE",
            first_length="MIN(FIRST ALARM DAY, 375) - 64 MONITORED DAYS, RIGHT-CENSORED AT DAY 375; NOT AN ARL",
            refractory_days_withheld="MONITORED DAYS WITHOUT ACCUMULATION, NOT A COUNT OF SUPPRESSED ALARMS",
            first_hit="FIRST ALARM OF THE EPOCH: EARLY BEFORE DAY 100, USEFUL 100..224, LATE AFTER, MISSED; CAP 125",
            episode="FIRST ALARM INSIDE THE 64-DAY EPISODE: DAY - ONSET + 1; CAPPED LOSS 64 WITHOUT ONE",
            mean_delay_given_hit="THE SAME DELAY AVERAGED OVER EPISODE HITS ONLY",
            burden="EVERY FIRST AND LATER ALARM BY PERIOD; A PREALARM STAYS IN THE PRELUDE"),
        contrast=dict(name=f"{REPEATED} MINUS {FIRST_ONLY}", reading=COMPARISON),
        uncertainty=dict(
            hold="WILSON 95 FOR PROBABILITIES, NORMAL 95 OVER BASES FOR MEANS, POINTWISE",
            alt="NORMAL 95 OVER BASES AFTER AVERAGING BOTH SIGNS; PAIRED WITHOUT MULTIPLICITY CORRECTION",
            scope="CONDITIONAL ON ONE FRAME AND ONE FIT; ATTAINED RISKS ARE NOT MATCHED"),
        not_run=("OTHER_REFRACTORY_PERIODS", "OTHER_BUDGETS", "ONSET_RESET", "EMPIRICAL_CAL", "K97", "NATIVE_DATA"))


def main(argv=None):
    """Command-line entry point: write the plan, then each aggregate table, to a new directory."""
    parser = argparse.ArgumentParser(description="IA-day I13 repeated alarms with a fixed refractory period.")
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
